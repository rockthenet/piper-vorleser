"""WAV-Wiedergabe ueber die Windows-Sound-API (stdlib, keine Extra-Abhaengigkeit).

Streaming: ``play_blocking`` spielt einen Chunk synchron (Aufruf kehrt erst
nach dem letzten Sample zurueck) – die Pipeline in ``streaming.py`` stellt
damit den naechsten Chunk ohne Timer-/Dauerschaetzung direkt im Anschluss
bereit. Stoppen aus einem anderen Thread geht jederzeit per ``SND_PURGE``.

Hinweis: ``winsound`` unterstuetzt ``SND_MEMORY`` nicht zusammen mit
``SND_ASYNC`` – deshalb wird das WAV in eine (chunk-eindeutige) temporaere
Datei geschrieben und aus der Datei gespielt.
"""

from __future__ import annotations

import io
import logging
import os
import tempfile
import threading
import wave
from pathlib import Path

log = logging.getLogger(__name__)

try:
    import winsound  # type: ignore
except ImportError:  # pragma: no cover - nur auf Windows vorhanden
    winsound = None  # type: ignore


def wav_duration(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate() or 22050
            return frames / float(rate)
    except Exception:
        return 0.0


class AudioPlayer:
    def __init__(self) -> None:
        self._counter = 0
        self._counter_lock = threading.Lock()

    def play_blocking(self, wav_data: bytes) -> float:
        """Spielt einen Chunk und wartet, bis er zu Ende ist (oder gestoppt wird).

        Gibt die Dauer des Chunks zurueck. Wirft bei Wiedergabefehlern –
        der Abbruch per ``stop()`` aus einem anderen Thread zaehlt nicht als
        Fehler des Aufrufers (``streaming.py`` blendet ihn bei gesetztem
        Cancel-Event aus).
        """
        duration = wav_duration(wav_data)
        if winsound is None:
            log.warning("Keine Windows-Sound-API verfuegbar – Wiedergabe simuliert")
            return duration

        with self._counter_lock:
            self._counter += 1
            number = self._counter
        path = Path(tempfile.gettempdir()) / (
            f"piper_tray_{os.getpid()}_{threading.get_ident()}_{number}.wav"
        )
        try:
            path.write_bytes(wav_data)
            # Synchron: blockiert bis zum Chunk-Ende. stop() (SND_PURGE aus
            # einem anderen Thread) beendet die Wiedergabe sofort.
            winsound.PlaySound(str(path), winsound.SND_FILENAME)
        finally:
            self._remove_file(path)
        return duration

    def play(self, wav_data: bytes) -> float:
        """Kompatibilitaet: spielt einen Chunk blockierend (s. play_blocking)."""
        return self.play_blocking(wav_data)

    def stop(self) -> None:
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                log.debug("SND_PURGE fehlgeschlagen", exc_info=True)
        # Die Temp-Datei des laufenden Chunks loescht play_blocking selbst,
        # sobald PlaySound nach dem Purge zurueckkehrt.

    @staticmethod
    def _remove_file(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.debug("Temporaere WAV konnte nicht geloescht werden", exc_info=True)
