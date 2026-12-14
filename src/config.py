"""Persistente Einstellungen (JSON in %APPDATA%)."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

from paths import config_path

DEFAULTS: Dict[str, Any] = {
    "hotkey": "alt+r",
    "stop_hotkey": "alt+q",
    "voice_de": "de_DE-kerstin-medium",
    "voice_en": "en_US-kristin-medium",
    "speed": 1.0,
    "volume": 1.0,
    "language_mode": "auto",  # auto | de | en
    "autostart": False,
    "show_overlay": True,
    "clipboard_delay": 0.15,
    # Dank Streaming (streaming.py) darf das gross sein: RAM bleibt durch die
    # begrenzte Chunk-Queue klein, der Start erfolgt nach dem ersten Chunk.
    "max_chars": 20000,
}


@dataclass
class Settings:
    hotkey: str = "alt+r"
    stop_hotkey: str = "alt+q"
    voice_de: str = "de_DE-thorsten-medium"
    voice_en: str = "en_US-lessac-medium"
    speed: float = 1.0
    volume: float = 1.0
    language_mode: str = "auto"
    autostart: bool = False
    show_overlay: bool = True
    clipboard_delay: float = 0.15
    max_chars: int = 20000

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Settings":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in known}
        for key, value in DEFAULTS.items():
            clean.setdefault(key, value)
        # Typen absichern – eine kaputte config.json darf das Tool nicht toeten.
        clean["speed"] = _clamped_float(clean.get("speed"), 0.5, 2.0, 1.0)
        clean["volume"] = _clamped_float(clean.get("volume"), 0.5, 2.0, 1.0)
        clean["clipboard_delay"] = _clamped_float(
            clean.get("clipboard_delay"), 0.02, 1.0, 0.15
        )
        clean["max_chars"] = int(_clamped_float(clean.get("max_chars"), 100, 20000, 20000))
        clean["language_mode"] = str(clean.get("language_mode", "auto")).lower()
        if clean["language_mode"] not in ("auto", "de", "en"):
            clean["language_mode"] = "auto"
        for key in ("hotkey", "stop_hotkey", "voice_de", "voice_en"):
            clean[key] = str(clean[key] or DEFAULTS[key])
        clean["autostart"] = bool(clean.get("autostart"))
        clean["show_overlay"] = bool(clean.get("show_overlay", True))
        return cls(**clean)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _clamped_float(value: Any, low: float, high: float, default: float) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return default


class ConfigStore:
    """Liest/schreibt die Einstellungen atomar und thread-sicher."""

    _lock = threading.RLock()

    @classmethod
    def load(cls) -> Settings:
        with cls._lock:
            path = config_path()
            if not path.exists():
                return Settings()
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return Settings.from_dict(data)
            except Exception:
                # Defekt -> Default, aber Datei stehen lassen damit nichts verloren geht.
                return Settings()

    @classmethod
    def save(cls, settings: Settings) -> None:
        with cls._lock:
            path = config_path()
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(settings.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(path)
