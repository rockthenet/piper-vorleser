"""WAV-Wiedergabe ueber die Windows-Sound-API (stdlib, keine Extra-Abhaengigkeit).

Hinweis: winsound unterstuetzt SND_MEMORY nicht zusammen mit SND_ASYNC
("Cannot play asynchronously from memory"). Deshalb wird das WAV in eine
temporaere Datei geschrieben und asynchron daraus abgespielt. Die Datei wird
beim Stopp bzw. nach Ende der Wiedergabe geloescht.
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
        self._current: Path | None = None

    def play(self, wav_data: bytes) -> float:
        self.stop()
        duration = wav_duration(wav_data)
        if winsound is None:
            log.warning("Keine Windows-Sound-API verfuegbar – Wiedergabe simuliert")
            return duration

        path = Path(tempfile.gettempdir()) / (
            f"piper_tray_{os.getpid()}_{threading.get_ident()}.wav"
        )
        try:
            path.write_bytes(wav_data)
            winsound.PlaySound(
                str(path), winsound.SND_FILENAME | winsound.SND_ASYNC
            )
        except Exception:
            log.exception("PlaySound fehlgeschlagen")
            self._remove_file(path)
            return 0.0
        self._current = path
        return duration

    def stop(self) -> None:
        if winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                log.debug("SND_PURGE fehlgeschlagen", exc_info=True)
        if self._current is not None:
            self._remove_file(self._current)
            self._current = None

    @staticmethod
    def _remove_file(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            log.debug("Temporaere WAV konnte nicht geloescht werden", exc_info=True)
