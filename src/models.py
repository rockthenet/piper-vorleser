"""Voice-Modelle: Erkennung, Download, Standardbelegung."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict, List

log = logging.getLogger(__name__)

DEFAULT_VOICES: Dict[str, str] = {
    "de": "de_DE-thorsten-medium",
    "en": "en_US-kristin-medium",
}


def _download_voice_func():
    """Kompatibel zu piper_tts (>=1.9) und alter piper-API."""
    try:
        from piper_tts.download_voices import download_voice
    except ImportError:
        from piper.download_voices import download_voice  # type: ignore
    return download_voice


def list_models(directory: Path) -> List[Dict[str, object]]:
    """Gibt alle im Modelverzeichnis gefundenen Stimmen zurueck."""
    result: List[Dict[str, object]] = []
    if not directory.exists():
        return result
    for model in sorted(directory.glob("*.onnx")):
        name = model.stem
        lang = "de" if name.startswith("de") else "en" if name.startswith("en") else "?"
        result.append(
            {
                "name": name,
                "lang": lang,
                "path": model,
                "size_mb": round(model.stat().st_size / (1024 * 1024), 1),
            }
        )
    return result


def has_model(directory: Path, name: str) -> bool:
    return bool(name) and (directory / f"{name}.onnx").exists()


def download_voice(
    name: str,
    directory: Path,
    on_status: Callable[[str], None] | None = None,
) -> str:
    """Laedt ein Piper-Voice (onnx + onnx.json) herunter. Gibt den evtl. umbenannten Namen zurueck."""
    if on_status:
        on_status(f"Lade {name} …")
    directory.mkdir(parents=True, exist_ok=True)
    func = _download_voice_func()
    current = func(name, directory)
    if on_status:
        on_status(f"{current} bereit")
    return current


def download_defaults(
    directory: Path, on_status: Callable[[str], None] | None = None
) -> List[str]:
    """Laedt DE- und EN-Standardstimme (idempotent)."""
    downloaded: List[str] = []
    for name in DEFAULT_VOICES.values():
        if has_model(directory, name):
            if on_status:
                on_status(f"{name} ist bereits vorhanden")
            downloaded.append(name)
            continue
        try:
            downloaded.append(download_voice(name, directory, on_status))
        except Exception as exc:
            log.exception("Download von %s fehlgeschlagen", name)
            if on_status:
                on_status(f"Download {name} fehlgeschlagen: {exc}")
    return downloaded
