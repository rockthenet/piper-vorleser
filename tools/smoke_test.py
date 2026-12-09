"""End-to-End-Smoke-Test der gebauten Exe (Windows).

Startet PiperTray.exe, simuliert eine Textauswahl via Clipboard-Watcher,
sendet die in config.json eingestellten Hotkeys und prueft das Log auf die erwarteten
Aktionen. Die Exe wird am Ende wieder beendet.

Aufruf: .venv\\Scripts\\python.exe tools\\smoke_test.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pyperclip
from pynput.keyboard import Controller, Key, KeyCode

ROOT = Path(__file__).resolve().parent.parent
EXE = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else ROOT / "dist" / "PiperTray" / "PiperTray.exe"
)
LOG = Path(os.environ.get("APPDATA", "")) / "PiperTray" / "app.log"
TEXT = "Das ist ein deutscher Testsatz fuer den lokalen Vorleser."

_MODIFIER_KEYS = {"alt": Key.alt_l, "ctrl": Key.ctrl_l, "shift": Key.shift_l, "win": Key.cmd_l}
_SPECIAL_KEYS = {"space": Key.space, "esc": Key.esc, "enter": Key.enter, "tab": Key.tab}


def configured_hotkeys() -> tuple[str, str]:
    path = Path(os.environ.get("APPDATA", "")) / "PiperTray" / "config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("hotkey", "alt+r"), data.get("stop_hotkey", "alt+q")
    except Exception:
        return "alt+r", "alt+q"


def send_combo(keyboard: Controller, combo: str) -> None:
    # Evt. haengengebliebene Modifier loesen (z. B. nach abgebrochenen Tests).
    for modifier in (Key.alt_l, Key.ctrl_l, Key.shift_l):
        keyboard.release(modifier)
    tokens = [token.lower() for token in combo.replace(" ", "").split("+") if token]
    modifiers = [_MODIFIER_KEYS[t] for t in tokens[:-1] if t in _MODIFIER_KEYS]
    main = tokens[-1]
    key = _SPECIAL_KEYS.get(main)
    if key is None and len(main) == 1 and main.isalnum():
        key = KeyCode.from_vk(ord(main.upper()))
    if key is None:
        key = main
    for modifier in modifiers:
        keyboard.press(modifier)
    try:
        keyboard.press(key)
        time.sleep(0.05)  # RegisterHotKey sonst zu kurz
        keyboard.release(key)
    finally:
        for modifier in reversed(modifiers):
            keyboard.release(modifier)


def wait_for_phrase(phrase: str, start_char: int = 0, timeout: float = 20.0) -> bool:
    """Wartet, bis 'phrase' im *neuen* Logabschnitt auftaucht."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            content = LOG.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = ""
        new = content[start_char:]
        if any(phrase in line for line in new.splitlines()):
            return True
        time.sleep(0.2)
    return False


def main() -> int:
    if not EXE.exists():
        print(f"Exe fehlt: {EXE} – zuerst build.bat ausfuehren")
        return 1
    before = LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""

    # Für den Test immer Alt+R verwenden: manche vom Nutzer gewaehlten
    # Kombinationen (z. B. Ctrl+Shift+Space) sind Windows-reserviert und
    # reagieren nicht auf simuliertee Tastendruecke. Die echte config wird
    # danach wiederhergestellt.
    config_path = Path(os.environ.get("APPDATA", "")) / "PiperTray" / "config.json"
    original_config: bytes | None = None
    try:
        original_config = config_path.read_bytes()
        data = json.loads(original_config.decode("utf-8"))
        data["hotkey"] = "alt+r"
        data["stop_hotkey"] = "alt+q"
        config_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except Exception:
        original_config = None

    print("Starte Exe …")
    proc = subprocess.Popen([str(EXE)])
    stop_watcher = threading.Event()

    def watch_clipboard() -> None:
        while not stop_watcher.is_set():
            try:
                value = pyperclip.paste()
                if value.startswith("__piper_tray_") or value == "":
                    pyperclip.copy(TEXT)
            except Exception:
                pass
            time.sleep(0.02)

    watcher = threading.Thread(target=watch_clipboard, daemon=True)
    watcher.start()
    keyboard = Controller()
    ok = False
    try:
        if not wait_for_phrase("Status: Bereit", start_char=len(before), timeout=25):
            print("FEHLER: Modelle wurden nicht geladen")
            return 1
        primary, stop = configured_hotkeys()
        print(f"Modelle geladen. Sende {primary} …")
        send_combo(keyboard, primary)

        if not wait_for_phrase(
            "Wiedergabe gestartet", start_char=len(before), timeout=20
        ):
            print("FEHLER: Keine Wiedergabe im Log")
            return 1
        icon_speaking = wait_for_phrase(
            "Tray-Icon: spricht", start_char=len(before), timeout=5
        )
        print(f"Orange Sprech-Icon aktiv: {icon_speaking}. Sende {stop} …")
        send_combo(keyboard, stop)
        time.sleep(0.8)
        ok = icon_speaking and wait_for_phrase(
            "Tray-Icon: bereit", start_char=len(before), timeout=5
        )
        print(f"Zurueck auf weisses Icon: {ok}")
    finally:
        stop_watcher.set()
        proc.terminate()
        if original_config is not None:
            try:
                config_path.write_bytes(original_config)
            except Exception:
                print("WARNUNG: config.json konnte nicht wiederhergestellt werden")
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    content = LOG.read_text(encoding="utf-8", errors="replace")
    new_lines = content[len(before):].splitlines()
    print("\n--- Neue Logzeilen ---")
    for line in new_lines:
        print(line)
    print("--- Ende ---")
    print("ERFOLG" if ok else "FEHLGESCHLAGEN")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
