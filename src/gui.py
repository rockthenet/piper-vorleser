"""Alle Tk-Oberflaechen laufen in einem einzigen Hintergrund-Thread.

Es gibt keine sichtbare Hauptfenster im Normalbetrieb: nur das Tray-Icon,
die kleine Lese-Pille und das optionale Einstellungsfenster.
"""

from __future__ import annotations

import io
import logging
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING, Any, Callable, Dict, List

from hotkeys import normalize_key
from models import list_models, voices_for
from pynput import keyboard as pynput_keyboard
from PIL import Image, ImageDraw, ImageFont
from version import VERSION

if TYPE_CHECKING:
    from app import AppController

log = logging.getLogger(__name__)

_BG = "#20242c"
_FG = "#f2f4f8"
_ACCENT = "#7ee787"

_CAPTURE_MODIFIERS = ("ctrl", "alt", "shift", "win")


def _format_hotkey(modifiers: set[str], key_name: str) -> str:
    parts = [mod for mod in _CAPTURE_MODIFIERS if mod in modifiers]
    parts.append(key_name)
    return "+".join(parts)


def _pill_window(root: tk.Tk) -> tk.Toplevel:
    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.withdraw()
    return win


_PILL_KEY = "#010203"  # Farbe, die das Tk-Fenster transparent macht


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype("segoeui.ttf", size)
    except Exception:
        return ImageFont.load_default()


def _render_pill(text: str, loading: bool, phase: int, width: int, height: int) -> bytes:
    """Pille 4x gerendert und sauber heruntergerechnet (antialiasiert)."""
    scale = 4
    big = (width * scale, height * scale)
    layer = Image.new("RGBA", big, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    draw.rounded_rectangle(
        (2 * scale, 2 * scale, width * scale - 3 * scale, height * scale - 3 * scale),
        radius=20 * scale,
        fill="#ffffff",
        outline="#d0d0d0",
        width=scale,
    )

    for index in range(6):
        x = (22 + index * 14) * scale
        active = index == phase % 6
        color = "#3fb950" if active else "#d8f0dc"
        draw.ellipse((x, 19 * scale, x + 8 * scale, 27 * scale), fill=color)

    label = text + "." * (phase % 4) if loading else text
    draw.text(
        (116 * scale, height * scale // 2),
        label,
        anchor="lm",
        fill="#7a7a7a",
        font=_font(10 * scale),
    )

    close_x = (width - 28) * scale
    draw.ellipse(
        (close_x - 12 * scale, 11 * scale, close_x + 12 * scale, 35 * scale),
        fill="#ececec",
    )
    draw.text(
        (close_x, height * scale // 2),
        "×",
        anchor="mm",
        fill="#666666",
        font=_font(15 * scale),
    )

    # Auf die Transparenz-Key-Farbe legen, damit Tk weiche Kanten zeigt.
    base = Image.new("RGB", big, _PILL_KEY)
    base.paste(layer, mask=layer.getchannel("A"))
    small = base.resize((width, height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    small.save(buffer, format="PNG")
    return buffer.getvalue()


class _Pill:
    """Overlay im Handy-Stil, aber mit eigener Farbwelt und weichen Kanten."""

    _WIDTH = 340
    _HEIGHT = 46
    _TRANSPARENT = _PILL_KEY

    def __init__(self, root: tk.Tk, on_close: Callable[[], None]) -> None:
        self._on_close = on_close
        self.win = _pill_window(root)
        try:
            self.win.attributes("-transparentcolor", self._TRANSPARENT)
        except Exception:
            log.debug("Transparente Farbe nicht verfuegbar", exc_info=True)
        self.win.geometry(f"{self._WIDTH}x{self._HEIGHT}+0+0")

        self.canvas = tk.Canvas(
            self.win,
            width=self._WIDTH,
            height=self._HEIGHT,
            bg=self._TRANSPARENT,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self._image_item = self.canvas.create_image(0, 0, anchor="nw")
        # Unsichtbarer Klickbereich über dem ×-Button.
        self.canvas.create_rectangle(
            self._WIDTH - 42, 8, self._WIDTH - 14, 38,
            fill="", outline="", tags=("close",),
        )
        self.canvas.tag_bind("close", "<Button-1>", self._close_clicked)

        self._photo: tk.PhotoImage | None = None
        self._after: str | None = None
        self._phase = 0
        self._text = ""
        self._loading = False
        self._refresh_label()

    def _close_clicked(self, _event: object) -> None:
        self.hide()
        self._on_close()

    def show(self, text: str, loading: bool = False) -> None:
        self._text = text
        self._loading = loading
        self._refresh_label()
        self.win.deiconify()
        self.win.update_idletasks()
        screen_w = self.win.winfo_screenwidth()
        x = max(0, (screen_w - self._WIDTH) // 2)
        self.win.geometry(f"+{x}+16")
        self.win.lift()
        self.win.attributes("-topmost", True)
        self._start_pulse()

    def hide(self) -> None:
        self._stop_pulse()
        self.win.withdraw()

    def _refresh_label(self) -> None:
        data = _render_pill(
            self._text, self._loading, self._phase, self._WIDTH, self._HEIGHT
        )
        photo = tk.PhotoImage(data=data)
        self.canvas.itemconfigure(self._image_item, image=photo)
        # Referenz halten, sonst gibt Tk das Bild frei.
        self._photo = photo

    def _start_pulse(self) -> None:
        self._stop_pulse()
        self._phase = 0
        self._tick()

    def _tick(self) -> None:
        if not self.win.winfo_viewable():
            return
        self._refresh_label()
        self._phase += 1
        self._after = self.win.after(180 if self._loading else 260, self._tick)

    def _stop_pulse(self) -> None:
        if self._after is not None:
            try:
                self.win.after_cancel(self._after)
            except Exception:
                pass
            self._after = None


class _Toast:
    """Kurze Hinweismeldung rechts unten."""

    def __init__(self, root: tk.Tk) -> None:
        self.win = _pill_window(root)
        self.label = tk.Label(
            self.win, text="", fg=_FG, bg=_BG, font=("Segoe UI", 10),
            padx=12, pady=7,
        )
        self.label.pack()
        self._after: str | None = None

    def show(self, text: str) -> None:
        self.label.configure(text=text)
        self.win.deiconify()
        self.win.update_idletasks()
        w, h = self.win.winfo_width(), self.win.winfo_height()
        x = self.win.winfo_screenwidth() - w - 20
        y = self.win.winfo_screenheight() - h - 60
        self.win.geometry(f"+{x}+{y}")
        self.win.lift()
        self.win.attributes("-topmost", True)
        if self._after:
            self.win.after_cancel(self._after)
        self._after = self.win.after(2600, self.hide)

    def hide(self) -> None:
        if self._after:
            self.win.after_cancel(self._after)
            self._after = None
        self.win.withdraw()


class _SettingsWindow:
    def __init__(self, root: tk.Tk, controller: "AppController") -> None:
        self.controller = controller
        self.win = tk.Toplevel(root)
        self.win.title("Piper Vorleser – Einstellungen")
        self.win.resizable(False, False)
        self.win.withdraw()
        self.win.protocol("WM_DELETE_WINDOW", self.hide)

        self.hotkey = tk.StringVar()
        self.stop_hotkey = tk.StringVar()
        self.language_mode = tk.StringVar()
        self.voice_de = tk.StringVar()
        self.voice_en = tk.StringVar()
        self.speed = tk.DoubleVar(value=1.0)
        self.volume = tk.DoubleVar(value=1.0)
        self.autostart = tk.BooleanVar(value=False)
        self.show_overlay = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="")

        # Overlay und Geschwindigkeit werden sofort gespeichert (auch ohne
        # Klick auf "Speichern"), damit sich das Tool die Wahl wirklich merkt.
        self._auto_saving = False
        self._speed_after: str | None = None
        self._volume_after: str | None = None
        self._capture_kind: str | None = None
        self._capture_mods: set[str] = set()
        self._capture_listener: pynput_keyboard.Listener | None = None
        self._capture_old = ""
        self.show_overlay.trace_add("write", self._auto_save_toggles)
        self.autostart.trace_add("write", self._auto_save_toggles)
        self.speed.trace_add("write", self._on_speed_change)
        self.volume.trace_add("write", self._on_volume_change)

        main = ttk.Frame(self.win, padding=14)
        main.grid(row=0, column=0, sticky="nsew")

        row = 0
        ttk.Label(main, text="Hotkey zum Vorlesen", font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        row += 1
        ttk.Label(main, text="Vorlesen:").grid(row=row, column=0, sticky="w", pady=3)
        self.hotkey_entry = ttk.Entry(main, textvariable=self.hotkey, width=18)
        self.hotkey_entry.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        self.hotkey_entry.bind(
            "<Button-1>", lambda _event: self._start_capture("hotkey")
        )
        row += 1
        ttk.Label(main, text="Stopp:").grid(row=row, column=0, sticky="w", pady=3)
        self.stop_entry = ttk.Entry(main, textvariable=self.stop_hotkey, width=18)
        self.stop_entry.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        self.stop_entry.bind(
            "<Button-1>", lambda _event: self._start_capture("stop_hotkey")
        )
        row += 1
        ttk.Label(
            main, text="Ins Feld klicken und Tasten druecken (Esc = Abbruch)"
        ).grid(row=row, column=1, columnspan=2, sticky="w")
        row += 1

        ttk.Separator(main).grid(row=row, column=0, columnspan=3, sticky="ew", pady=10)
        row += 1
        ttk.Label(main, text="Sprache & Stimmen", font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        row += 1
        ttk.Label(main, text="Sprache:").grid(row=row, column=0, sticky="w", pady=3)
        ttk.Combobox(
            main, textvariable=self.language_mode, state="readonly", width=16,
            values=["auto", "de", "en"],
        ).grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        row += 1
        ttk.Label(main, text="Stimme DE:").grid(row=row, column=0, sticky="w", pady=3)
        self.de_combo = ttk.Combobox(main, textvariable=self.voice_de, width=28)
        self.de_combo.grid(row=row, column=1, sticky="w", pady=3)
        ttk.Button(main, text="laden", command=lambda: self._download("de")).grid(
            row=row, column=2, sticky="e", pady=3
        )
        row += 1
        ttk.Label(main, text="Stimme EN:").grid(row=row, column=0, sticky="w", pady=3)
        self.en_combo = ttk.Combobox(main, textvariable=self.voice_en, width=28)
        self.en_combo.grid(row=row, column=1, sticky="w", pady=3)
        ttk.Button(main, text="laden", command=lambda: self._download("en")).grid(
            row=row, column=2, sticky="e", pady=3
        )
        row += 1
        ttk.Label(
            main, text="Alle aufgeführten Stimmen sind auswählbar; bei Bedarf einzeln laden."
        ).grid(row=row, column=0, columnspan=3, sticky="w")
        row += 1

        ttk.Separator(main).grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        row += 1
        ttk.Label(main, text="Geschwindigkeit", font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        row += 1
        self.speed_label = ttk.Label(main, text="1.00x")
        self.speed_label.grid(row=row, column=2, sticky="e")
        ttk.Scale(
            main, from_=0.5, to_=2.0, orient="horizontal", length=210,
            variable=self.speed, command=self._on_speed,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)
        row += 1
        ttk.Label(main, text="langsamer ◀  ▶ schneller").grid(
            row=row, column=0, columnspan=2, sticky="w"
        )
        row += 1

        ttk.Label(main, text="Lautstärke", font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(6, 4)
        )
        row += 1
        self.volume_label = ttk.Label(main, text="100%")
        self.volume_label.grid(row=row, column=2, sticky="e")
        ttk.Scale(
            main, from_=0.5, to_=2.0, orient="horizontal", length=210,
            variable=self.volume, command=self._on_volume,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=2)
        row += 1
        ttk.Label(main, text="leiser ◀  ▶ lauter (über 100% kann clippen)").grid(
            row=row, column=0, columnspan=3, sticky="w"
        )
        row += 1

        ttk.Separator(main).grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        row += 1
        ttk.Checkbutton(
            main, text="Mit Windows starten", variable=self.autostart
        ).grid(row=row, column=0, columnspan=3, sticky="w", pady=2)
        row += 1
        ttk.Checkbutton(
            main, text="Overlay-Pille anzeigen", variable=self.show_overlay
        ).grid(row=row, column=0, columnspan=3, sticky="w", pady=2)
        row += 1

        ttk.Separator(main).grid(row=row, column=0, columnspan=3, sticky="ew", pady=8)
        row += 1
        ttk.Label(main, text="Update", font=("Segoe UI", 9, "bold")).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        row += 1
        ttk.Label(main, text=f"Installiert: v{VERSION}").grid(
            row=row, column=0, columnspan=2, sticky="w"
        )
        ttk.Button(
            main, text="Nach Update suchen",
            command=self.controller.check_update_async,
        ).grid(row=row, column=2, sticky="e")
        row += 1

        ttk.Label(main, textvariable=self.status, foreground="#3a7d44").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(8, 2)
        )
        row += 1
        buttons = ttk.Frame(main)
        buttons.grid(row=row, column=0, columnspan=3, sticky="e", pady=(4, 0))
        ttk.Button(buttons, text="Schließen", command=self.hide).pack(
            side="right", padx=(6, 0)
        )
        ttk.Button(buttons, text="Speichern", command=self._save).pack(side="right")

    # ------------------------------------------------------- Hotkey-Aufnahme

    def _start_capture(self, kind: str) -> None:
        """Feld anklicken → naechste Tastenkombination wird als Hotkey uebernommen."""
        if self._capture_kind is not None:
            return
        self._capture_kind = kind
        self._capture_mods = set()
        var = self.hotkey if kind == "hotkey" else self.stop_hotkey
        self._capture_old = var.get()
        var.set("Tasten drücken …")
        self.status.set("Tastenkombination drücken … (Esc bricht ab)")
        # Verhindern, dass der gerade zu aendernde Hotkey waehrend der
        # Aufnahme ausgeloest wird.
        self.controller.suspend_hotkeys()
        listener = pynput_keyboard.Listener(
            on_press=self._capture_press, on_release=self._capture_release
        )
        self._capture_listener = listener
        listener.start()

    def _capture_press(self, key: object) -> None:
        name = normalize_key(key)
        if name is None:
            return
        if name in _CAPTURE_MODIFIERS:
            self._capture_mods.add(name)
            return
        if name == "esc":
            self.win.after(0, lambda: self._finish_capture(None))
            return
        combo = _format_hotkey(self._capture_mods, name)
        self.win.after(0, lambda value=combo: self._finish_capture(value))

    def _capture_release(self, key: object) -> None:
        name = normalize_key(key)
        if name in _CAPTURE_MODIFIERS:
            self._capture_mods.discard(name)

    def _finish_capture(self, combo: str | None) -> None:
        kind = self._capture_kind
        if kind is None:
            return
        self._capture_kind = None
        listener = self._capture_listener
        self._capture_listener = None
        if listener is not None:
            try:
                listener.stop()
            except Exception:
                log.debug("Capture-Listener stop", exc_info=True)

        var = self.hotkey if kind == "hotkey" else self.stop_hotkey
        if combo:
            var.set(combo)
            self.status.set(f"Hotkey erkannt: {combo} – bitte speichern")
        else:
            var.set(self._capture_old)
            self.status.set("Hotkey-Aufnahme abgebrochen.")
        self.controller.resume_hotkeys()

    def _on_speed(self, value: str) -> None:
        self.speed_label.configure(text=f"{float(value):.2f}x")

    def _auto_save_toggles(self, *_args: object) -> None:
        if self._auto_saving:
            return
        self.controller.apply_settings(
            {
                "show_overlay": bool(self.show_overlay.get()),
                "autostart": bool(self.autostart.get()),
            }
        )

    def _on_speed_change(self, *_args: object) -> None:
        if self._auto_saving:
            return
        self._on_speed(str(self.speed.get()))
        if self._speed_after is not None:
            self.win.after_cancel(self._speed_after)
        self._speed_after = self.win.after(400, self._save_speed)

    def _save_speed(self) -> None:
        self._speed_after = None
        value = float(self.speed.get())
        self.controller.apply_settings({"speed": value})
        self.status.set(f"Geschwindigkeit gespeichert: {value:.2f}x")

    def _on_volume(self, value: str) -> None:
        self.volume_label.configure(text=f"{int(float(value) * 100)}%")

    def _on_volume_change(self, *_args: object) -> None:
        if self._auto_saving:
            return
        self._on_volume(str(self.volume.get()))
        if self._volume_after is not None:
            self.win.after_cancel(self._volume_after)
        self._volume_after = self.win.after(400, self._save_volume)

    def _save_volume(self) -> None:
        self._volume_after = None
        value = float(self.volume.get())
        self.controller.apply_settings({"volume": value})
        self.status.set(f"Lautstärke gespeichert: {int(value * 100)}%")

    def _voice_values(self, lang: str) -> List[str]:
        # Alle bekannten Stimmen anbieten – der Nutzer entscheidet selbst.
        return voices_for(lang)

    def _refresh(self, status: str = "") -> None:
        self._auto_saving = True
        try:
            s = self.controller.settings
            self.hotkey.set(s.hotkey)
            self.stop_hotkey.set(s.stop_hotkey)
            self.language_mode.set(s.language_mode)
            self.voice_de.set(s.voice_de)
            self.voice_en.set(s.voice_en)
            self.speed.set(s.speed)
            self.speed_label.configure(text=f"{s.speed:.2f}x")
            self.volume.set(s.volume)
            self.volume_label.configure(text=f"{int(s.volume * 100)}%")
            self.autostart.set(s.autostart)
            self.show_overlay.set(s.show_overlay)
            self.de_combo.configure(values=self._voice_values("de"))
            self.en_combo.configure(values=self._voice_values("en"))
            self.status.set(status)
        finally:
            self._auto_saving = False

    def show(self, status: str = "") -> None:
        self._refresh(status)
        self.win.deiconify()
        self.win.lift()
        self.win.focus_force()

    def hide(self) -> None:
        self.win.withdraw()

    def set_status(self, text: str) -> None:
        self.status.set(text)

    def update_status(self, text: str) -> None:
        self.status.set(text)

    def ask_update(self, version: str, release: dict) -> None:
        yes = messagebox.askyesno(
            "Update verfügbar",
            f"Version {version} ist auf GitHub verfügbar.\n"
            "Jetzt herunterladen und installieren?\n\n"
            "Die Anwendung wird dazu kurz beendet und neu gestartet.",
        )
        if yes:
            self.controller.perform_update_async(release)

    def models_changed(self) -> None:
        self.de_combo.configure(values=self._voice_values("de"))
        self.en_combo.configure(values=self._voice_values("en"))

    def _save(self) -> None:
        values: Dict[str, Any] = {
            "hotkey": self.hotkey.get().strip(),
            "stop_hotkey": self.stop_hotkey.get().strip(),
            "language_mode": self.language_mode.get(),
            "voice_de": self.voice_de.get().strip(),
            "voice_en": self.voice_en.get().strip(),
            "speed": float(self.speed.get()),
            "volume": float(self.volume.get()),
            "autostart": bool(self.autostart.get()),
            "show_overlay": bool(self.show_overlay.get()),
        }
        self.controller.apply_settings(values)
        self.status.set("Einstellungen gespeichert.")

    def _download(self, lang: str = "de") -> None:
        self.controller.download_voice_async(lang)


class GuiManager:
    """Steuert alle Tk-Fenster ueber eine Queue vom Haupt-/Tray-Thread aus."""

    def __init__(self, controller: "AppController") -> None:
        self.controller = controller
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="gui", daemon=True
        )
        self._thread.start()
        if not self._ready.wait(timeout=8):
            log.warning("GUI-Thread wurde nicht rechtzeitig bereit")

    # Oeffentliche API – jeder Thread darf diese aufrufen.
    def show(self, text: str) -> None:
        self._queue.put(("show", text))

    def loading(self, text: str) -> None:
        """Pille mit Lade-Animation, waehrend Piper den Text synthesiert."""
        self._queue.put(("loading", text))

    def playing(self, text: str) -> None:
        """Pille wechselt in den Vorlese-Zustand."""
        self._queue.put(("playing", text))

    def hide(self) -> None:
        self._queue.put(("hide", None))

    def toast(self, text: str) -> None:
        self._queue.put(("toast", text))

    def status(self, text: str) -> None:
        self._queue.put(("status", text))

    def update_status(self, text: str) -> None:
        self._queue.put(("update_status", text))

    def ask_update(self, version: str, release: dict) -> None:
        self._queue.put(("ask_update", (version, release)))

    def open_settings(self) -> None:
        self._queue.put(("settings", None))

    def models_changed(self) -> None:
        self._queue.put(("models_changed", None))

    def _run(self) -> None:
        root = tk.Tk()
        root.withdraw()
        root.title("Piper Vorleser")
        pill = _Pill(root, self.controller.stop)
        toast = _Toast(root)
        settings = _SettingsWindow(root, self.controller)
        self._pill, self._toast, self._settings = pill, toast, settings
        self._ready.set()

        def poll() -> None:
            while True:
                try:
                    kind, payload = self._queue.get_nowait()
                except queue.Empty:
                    break
                try:
                    if kind == "show":
                        pill.show(str(payload))
                    elif kind == "loading":
                        pill.show(str(payload), loading=True)
                    elif kind == "playing":
                        pill.show(str(payload), loading=False)
                    elif kind == "hide":
                        pill.hide()
                    elif kind == "toast":
                        toast.show(str(payload))
                    elif kind == "status":
                        settings.set_status(str(payload))
                    elif kind == "update_status":
                        settings.update_status(str(payload))
                    elif kind == "ask_update":
                        settings.ask_update(payload[0], payload[1])
                    elif kind == "settings":
                        settings.show()
                    elif kind == "models_changed":
                        settings.models_changed()
                except Exception:
                    log.exception("GUI-Befehl %s fehlgeschlagen", kind)
            root.after(60, poll)

        poll()
        root.mainloop()
