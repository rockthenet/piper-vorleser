"""Windows-Autostart ueber die Registry (ohne pywin32)."""

from __future__ import annotations

import sys
from pathlib import Path

from paths import APP_ID, RUN_KEY, is_frozen

try:
    import winreg  # type: ignore
except ImportError:  # pragma: no cover - nur auf Windows vorhanden
    winreg = None  # type: ignore

_RUN_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command() -> str:
    """Kommandozeile, die beim Login gestartet werden soll."""
    if is_frozen():
        return f'"{Path(sys.executable).resolve()}" --minimized'
    script = Path(__file__).resolve().parent / "main.py"
    return f'"{Path(sys.executable).resolve()}" "{script}" --minimized'


def is_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_PATH) as key:
            value, _ = winreg.QueryValueEx(key, RUN_KEY)
            return bool(value)
    except OSError:
        return False


def set_enabled(enabled: bool) -> tuple[bool, str]:
    """Setzt den Autostart. Gibt (Erfolg, Meldung) zurueck."""
    if winreg is None:
        return False, "Autostart ist nur unter Windows verfuegbar."
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_PATH, 0, winreg.KEY_WRITE) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_KEY, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, RUN_KEY)
                except FileNotFoundError:
                    pass
        return True, "Autostart aktiviert." if enabled else "Autostart deaktiviert."
    except OSError as exc:
        return False, f"Autostart konnte nicht geaendert werden: {exc}"


def app_id() -> str:
    return APP_ID
