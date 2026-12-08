"""End-to-End-Smoke-Test der gebauten Exe (Windows).

Startet PiperTray.exe, simuliert eine Textauswahl via Clipboard-Watcher,
sendet Alt+R und danach Alt+Q und prueft das Log auf die erwarteten
Aktionen. Die Exe wird am Ende wieder beendet.

Aufruf: .venv\\Scripts\\python.exe tools\\smoke_test.py
"""

from __future__ import annotations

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

    print("Starte Exe …")
    proc = subprocess.Popen([str(EXE)])
    stop_watcher = threading.Event()

    def watch_clipboard() -> None:
        while not stop_watcher.is_set():
            try:
                value = pyperclip.paste()
                if value.startswith("__piper_tray_"):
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
        print("Modelle geladen. Sende Alt+R …")
        keyboard.press(Key.alt_l)
        keyboard.press("r")
        keyboard.release("r")
        keyboard.release(Key.alt_l)

        if not wait_for_phrase(
            "Wiedergabe gestartet", start_char=len(before), timeout=20
        ):
            print("FEHLER: Keine Wiedergabe im Log")
            return 1
        icon_speaking = wait_for_phrase(
            "Tray-Icon: spricht", start_char=len(before), timeout=5
        )
        print(f"Orange Sprech-Icon aktiv: {icon_speaking}. Sende Alt+Q …")
        keyboard.press(Key.alt_l)
        keyboard.press("q")
        keyboard.release("q")
        keyboard.release(Key.alt_l)
        time.sleep(0.8)
        ok = icon_speaking and wait_for_phrase(
            "Tray-Icon: bereit", start_char=len(before), timeout=5
        )
        print(f"Zurueck auf weisses Icon: {ok}")
    finally:
        stop_watcher.set()
        proc.terminate()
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
