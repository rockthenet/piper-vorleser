"""Anwendungslogik: verbindet Hotkeys, Auswahl, TTS, Audio, Tray und GUI."""

from __future__ import annotations

import logging
import subprocess
import threading
from typing import TYPE_CHECKING, Any, Dict

import autostart
import models
from audio import AudioPlayer
from config import ConfigStore, Settings
from gui import GuiManager
from hotkeys import HotkeyManager
from hotkeys_win import GlobalHotkeyManager
from language import detect_language
from paths import models_dir
from selection import capture_selection
from streaming import split_into_segments, stream_speech
from tts_engine import TTSEngine
from updater import latest_release, prepare_update, update_available

if TYPE_CHECKING:
    from tray_app import TrayApp

log = logging.getLogger(__name__)


class AppController:
    def __init__(self) -> None:
        self.settings: Settings = ConfigStore.load()
        self.models_dir = models_dir()
        self.tts = TTSEngine(self.models_dir)
        self.audio = AudioPlayer()

        self.gui: GuiManager | None = None
        self.hotkeys: HotkeyManager | None = None
        self.tray: "TrayApp | None" = None

        self._state_lock = threading.RLock()
        self._active = False  # Synthese oder Wiedergabe laeuft
        # Sitzungs-Token fuer Streaming: Jeder Stopp/Start erhoeht die
        # Generation, sodass alte Worker (Producer) keine Chunks mehr in eine
        # neue Sitzung mischen koennen. _cancel signalisiert dem Worker Abbruch.
        self._generation = 0
        self._cancel = threading.Event()
        self._cancel.set()  # keine Sitzung aktiv

    # ------------------------------------------------------------------ Start

    def start(self) -> None:
        self.gui = GuiManager(self)

        # Systemweiter Hotkey zuerst: wird vom OS konsumiert, bevor ihn die
        # Ziel-App (z. B. OpenCode) verarbeiten und die Markierung verlieren kann.
        global_hotkeys = GlobalHotkeyManager(
            self.settings.hotkey,
            self.settings.stop_hotkey,
            on_primary=self.read_selection,
            on_stop=self.stop,
        )
        global_hotkeys.start()
        if global_hotkeys.available:
            self.hotkeys = global_hotkeys
            log.info("Hotkey-Verarbeitung: Windows RegisterHotKey")
        else:
            global_hotkeys.stop()
            self.hotkeys = HotkeyManager(
                self.settings.hotkey,
                self.settings.stop_hotkey,
                on_primary=self.read_selection,
                on_stop=self.stop,
            )
            self.hotkeys.start()
            log.info("Hotkey-Verarbeitung: pynput-Fallback")

        threading.Thread(target=self._bootstrap, name="bootstrap", daemon=True).start()
        log.info("Piper Vorleser gestartet")

    def _bootstrap(self) -> None:
        # Autostart mit der gespeicherten Einstellung abgleichen.
        if autostart.is_enabled() != self.settings.autostart:
            ok, message = autostart.set_enabled(self.settings.autostart)
            log.info("Autostart-Sync: %s (%s)", ok, message)
        # Sprachmodell von langid einmal vorladen, damit der erste Aufruf
        # nicht spuerbar im Tray-Thread haengt.
        try:
            detect_language("This is a short English text for warmup.", "auto")
        except Exception:
            log.debug("langid-Warmup fehlgeschlagen", exc_info=True)
        self._load_models()

    def _load_models(self) -> None:
        for lang, name in (
            ("de", self.settings.voice_de),
            ("en", self.settings.voice_en),
        ):
            if not models.has_model(self.models_dir, name):
                self._notify(
                    f"{lang.upper()}-Stimme {name} wird heruntergeladen …"
                )
                try:
                    models.download_voice(name, self.models_dir, self._notify)
                except Exception as exc:
                    log.exception("Download %s fehlgeschlagen", name)
                    self._notify(f"{lang.upper()}-Stimme fehlt: {exc}")
                    continue
            try:
                self.tts.load(lang, name)
                self._notify(f"{lang.upper()}-Stimme bereit: {name}")
            except Exception as exc:
                log.exception("Stimme %s konnte nicht geladen werden", name)
                self._notify(f"{lang.upper()}-Stimme fehlt: {exc}")
        self._notify(f"Bereit · {', '.join(x.upper() for x in self.tts.loaded())}")

    # -------------------------------------------------------------- Vorlesen

    def read_selection(self) -> None:
        """Toggle: markierten Text vorlesen oder aktive Wiedergabe stoppen."""
        if self.gui is None:
            return
        with self._state_lock:
            if self._active:
                self._stop_locked()
                self.gui.hide()
                return
            self._set_active(True)

        text = capture_selection(self.settings.clipboard_delay)
        with self._state_lock:
            if not self._active:
                return  # waehrend des Erfassens gestoppt worden
        if not text:
            with self._state_lock:
                self._set_active(False)
            self.gui.toast("Keine Auswahl gefunden")
            return

        if len(text) > self.settings.max_chars:
            text = text[: int(self.settings.max_chars)] + " …"

        # Code-Switching: Jeder Satz bekommt seine eigene Sprache, statt den
        # ganzen Text mit einer Stimme zu lesen. Englische Saetze in einem
        # deutschen Text landen so bei der EN-Stimme (und umgekehrt).
        segments = split_into_segments(
            text, self.settings.language_mode, detect_language
        )
        if not (self.tts.has("de") or self.tts.has("en")):
            with self._state_lock:
                self._set_active(False)
            self.gui.toast("Keine Stimme geladen")
            return

        langs = sorted({lang for _chunk, lang in segments})
        log.info(
            "Vorlesen: %d Zeichen, %d Chunks (Streaming, Sprache: %s)",
            len(text),
            len(segments),
            "/".join(x.upper() for x in langs),
        )
        if self.settings.show_overlay:
            self.gui.loading(
                f"Bereite vor · {self.settings.speed:.2f}x · "
                f"{int(self.settings.volume * 100)}%"
            )

        cancelled = threading.Event()
        with self._state_lock:
            self._cancel = cancelled
            self._generation += 1
            generation = self._generation
        threading.Thread(
            target=self._speak_worker,
            args=(segments, cancelled, generation),
            name="speak",
            daemon=True,
        ).start()

    def _speak_worker(
        self,
        segments: list[tuple[str, str]],
        cancelled: threading.Event,
        generation: int,
    ) -> None:
        assert self.gui is not None
        speed = self.settings.speed
        volume = self.settings.volume
        langs_label = "/".join(
            sorted({lang.upper() for _chunk, lang in segments})
        )
        fallback_warned = False

        def _is_current() -> bool:
            with self._state_lock:
                return generation == self._generation and not cancelled.is_set()

        def _first_audio() -> None:
            if _is_current() and self.settings.show_overlay:
                self.gui.playing(
                    f"Vorlesen · {langs_label} · {speed:.2f}x · "
                    f"{int(volume * 100)}%"
                )

        def _synthesize(segment: tuple[str, str]) -> bytes:
            nonlocal fallback_warned
            chunk, lang = segment
            if not self.tts.has(lang):
                # Gewuenschte Stimme fehlt – lieber mit der anderen lesen
                # als abzubrechen (z. B. EN-Satz ohne geladene EN-Stimme).
                lang = "de" if self.tts.has("de") else "en"
                if not fallback_warned:
                    fallback_warned = True
                    log.warning(
                        "Stimme fuer Segment-Sprache fehlt – Fallback auf %s",
                        lang.upper(),
                    )
            return self.tts.synthesize(chunk, lang, speed, volume)

        try:
            # Producer synthetisiert im Hintergrund voraus, Consumer spielt
            # ab dem ersten Chunk – der Rest wird parallel nachproduziert.
            played = stream_speech(
                segments,
                _synthesize,
                self.audio.play_blocking,
                cancelled,
                on_first_audio=_first_audio,
            )
            log.info(
                "Vorlesen beendet: %d/%d Chunks gespielt", played, len(segments)
            )
        except Exception as exc:
            log.exception("Synthese/Wiedergabe fehlgeschlagen")
            if _is_current():
                self.gui.toast(f"Sprachfehler: {exc}")

        # Sitzung nur abschliessen, wenn es noch unsere ist (kein Stopp/Neustart
        # dazwischen) – sonst frisst ein alter Worker die neue Sitzung.
        with self._state_lock:
            is_current = generation == self._generation
            if is_current:
                self._generation += 1
                self._set_active(False)
        if is_current:
            self.gui.hide()

    def stop(self, *_args: Any) -> None:
        with self._state_lock:
            self._stop_locked()
        if self.gui is not None:
            self.gui.hide()

    def _stop_locked(self) -> None:
        # Generation erhoehen + Cancel setzen, *bevor* gepurgt wird: Der alte
        # Worker darf danach weder weitere Chunks spielen noch die (evtl.
        # sofort neue) Sitzung abschliessen/toasten.
        self._generation += 1
        self._cancel.set()
        self.audio.stop()
        self._set_active(False)

    def _set_active(self, active: bool) -> None:
        """Aktivzustand und Tray-Icon (weiss/orange) gemeinsam umschalten."""
        self._active = active
        if self.tray is not None:
            self.tray.set_active(active)

    # -------------------------------------------------------------- Einstellungen

    def open_settings(self, *_args: Any) -> None:
        if self.gui is not None:
            self.gui.open_settings()

    def suspend_hotkeys(self) -> None:
        """Hotkeys voruebergehend abmelden (waehrend der Aufnahme im GUI)."""
        if self.hotkeys is not None:
            self.hotkeys.set_bindings("", "")

    def resume_hotkeys(self) -> None:
        """Hotkeys mit den gespeicherten Belegungen wieder herstellen."""
        if self.hotkeys is not None:
            self.hotkeys.set_bindings(
                self.settings.hotkey, self.settings.stop_hotkey
            )

    def apply_settings(self, values: Dict[str, Any]) -> None:
        old = self.settings
        new = Settings.from_dict({**old.to_dict(), **values})
        ConfigStore.save(new)
        self.settings = new

        if self.hotkeys is not None:
            self.hotkeys.set_bindings(new.hotkey, new.stop_hotkey)

        ok, message = autostart.set_enabled(new.autostart)
        self._notify(message)

        if not new.show_overlay and self.gui is not None:
            self.gui.hide()

        if (
            new.voice_de != old.voice_de or new.voice_en != old.voice_en
        ):
            threading.Thread(
                target=self._reload_voices,
                args=(old.voice_de, old.voice_en, new.voice_de, new.voice_en),
                name="reload-voices",
                daemon=True,
            ).start()
        log.info("Einstellungen gespeichert: %s", new.to_dict())

    def _reload_voices(
        self, old_de: str, old_en: str, new_de: str, new_en: str
    ) -> None:
        for lang, old_name, new_name in (
            ("de", old_de, new_de),
            ("en", old_en, new_en),
        ):
            if old_name == new_name:
                continue

            # Ausgewählte, aber noch nicht installierte Stimme automatisch
            # nachladen. Die bisherige Stimme bleibt bis dahin aktiv.
            if not models.has_model(self.models_dir, new_name):
                self._notify(
                    f"{lang.upper()}-Stimme {new_name} wird heruntergeladen …"
                )
                try:
                    models.download_voice(
                        new_name, self.models_dir, self._notify
                    )
                except Exception as exc:
                    log.exception("Download %s fehlgeschlagen", new_name)
                    self._revert_voice(lang, old_name)
                    self._notify(
                        f"{new_name} konnte nicht heruntergeladen werden: {exc}"
                    )
                    continue

            try:
                self.tts.load(lang, new_name)
                self._notify(f"{lang.upper()}-Stimme geladen: {new_name}")
            except Exception as exc:
                log.exception("Stimmwechsel %s fehlgeschlagen", new_name)
                self._revert_voice(lang, old_name)
                self._notify(f"Stimme {new_name} nicht ladbar: {exc}")
            finally:
                if self.gui is not None:
                    self.gui.models_changed()

    def _revert_voice(self, lang: str, old_name: str) -> None:
        with self._state_lock:
            setattr(self.settings, f"voice_{lang}", old_name)
        ConfigStore.save(self.settings)

    def toggle_autostart(self) -> None:
        desired = not self.settings.autostart
        ok, message = autostart.set_enabled(desired)
        if ok:
            self.settings.autostart = desired
            ConfigStore.save(self.settings)
        self._notify(message)

    # ---------------------------------------------------------------- Update

    def check_update_async(self) -> None:
        threading.Thread(target=self._check_update, name="update-check", daemon=True).start()

    def _check_update(self) -> None:
        assert self.gui is not None
        try:
            release = latest_release()
            if update_available(release):
                self.gui.ask_update(str(release.get("tag_name", "")), release)
                self._notify(f"Update verfügbar: {release.get('tag_name')}")
            else:
                self.gui.update_status("Du nutzt die neueste Version.")
        except Exception as exc:
            log.exception("Update-Prüfung fehlgeschlagen")
            self.gui.update_status(f"Update-Prüfung fehlgeschlagen: {exc}")

    def perform_update_async(self, release: dict) -> None:
        threading.Thread(
            target=self._perform_update, args=(release,), name="update-install", daemon=True
        ).start()

    def _perform_update(self, release: dict) -> None:
        try:
            batch = prepare_update(release, self._notify)
            subprocess.Popen(["cmd", "/c", str(batch)])
            self.quit()
        except Exception as exc:
            log.exception("Update-Installation fehlgeschlagen")
            if self.gui is not None:
                self.gui.update_status(f"Update fehlgeschlagen: {exc}")

    def download_voice_async(self, lang: str) -> None:
        threading.Thread(
            target=self._download_voice_worker,
            args=(lang,),
            name="voice-download",
            daemon=True,
        ).start()

    def _download_voice_worker(self, lang: str) -> None:
        name = getattr(self.settings, f"voice_{lang}", "")
        if not name:
            return
        if models.has_model(self.models_dir, name):
            self._notify(f"{name} ist bereits installiert")
        else:
            try:
                models.download_voice(name, self.models_dir, self._notify)
            except Exception as exc:
                log.exception("Download %s fehlgeschlagen", name)
                self._notify(f"Download {name} fehlgeschlagen: {exc}")
                return
        try:
            self.tts.load(lang, name)
            self._notify(f"{lang.upper()}-Stimme aktiv: {name}")
        except Exception as exc:
            log.exception("Stimme %s konnte nicht geladen werden", name)
            self._notify(f"Stimme {name} konnte nicht geladen werden: {exc}")
        if self.gui is not None:
            self.gui.models_changed()

    def download_models_async(self) -> None:
        def work() -> None:
            names = dict.fromkeys(
                [
                    self.settings.voice_de,
                    self.settings.voice_en,
                    *models.DEFAULT_VOICES.values(),
                ]
            )
            for name in names:
                if not name:
                    continue
                if models.has_model(self.models_dir, name):
                    self._notify(f"{name} ist bereits vorhanden")
                    continue
                try:
                    models.download_voice(name, self.models_dir, self._notify)
                except Exception as exc:
                    log.exception("Download %s fehlgeschlagen", name)
                    self._notify(f"Download {name} fehlgeschlagen: {exc}")
            if self.gui is not None:
                self.gui.models_changed()
            self._load_models()

        threading.Thread(target=work, name="download", daemon=True).start()

    def show_status(self) -> None:
        voices = self.tts.loaded()
        state = "aktiv" if self._active else "bereit"
        text = (
            f"{state} · Stimmen: {', '.join(v.upper() for v in voices) or 'keine'} · "
            f"Hotkey: {self.settings.hotkey} · Stopp: {self.settings.stop_hotkey}"
        )
        self._notify(text)

    # ------------------------------------------------------------------ Ende

    def shutdown(self) -> None:
        self.stop()
        if self.hotkeys is not None:
            self.hotkeys.stop()
        log.info("Piper Vorleser beendet")

    def quit(self) -> None:
        self.stop()
        if self.tray is not None:
            self.tray.stop()

    def _notify(self, text: str) -> None:
        if self.gui is not None:
            self.gui.status(text)
        log.info("Status: %s", text)
