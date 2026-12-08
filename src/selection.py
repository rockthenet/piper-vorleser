"""Textauswahl ueber die Zwischenablage abgreifen.

Eine eindeutige Markierung (Sentinel) wird vorher in die Clipboard geschrieben.
So koennen wir unterscheiden, ob der Nutzer tatsaechlich etwas markiert hat
oder ob nur der alte Clipboard-Inhalt wieder gelesen wurde. Die alte Clipboard
wird anschliessend wiederhergestellt.

Da der Tastaturfokus nicht immer bei der Markierung liegt (z. B. OpenCode:
Output markieren, Fokus bleibt im Input-Feld), werden mehrere Copy-Kombinationen
nacheinander probiert, bis sich die Zwischenablage wirklich aendert.
"""

from __future__ import annotations

import logging
import time
import uuid

import pyperclip
from pynput.keyboard import Controller, Key

log = logging.getLogger(__name__)

_COPY_CHORDS = ("ctrl+c", "ctrl+shift+c", "ctrl+insert")


def _send_copy(chord: str = "ctrl+c") -> None:
    keyboard = Controller()
    if chord == "ctrl+shift+c":
        modifiers: list[object] = [Key.ctrl, Key.shift]
        key: object = "c"
    elif chord == "ctrl+insert":
        modifiers = [Key.ctrl]
        key = Key.insert
    else:
        modifiers = [Key.ctrl]
        key = "c"

    for modifier in modifiers:
        keyboard.press(modifier)
    try:
        keyboard.press(key)
        keyboard.release(key)
    finally:
        for modifier in reversed(modifiers):
            keyboard.release(modifier)


def capture_selection(delay: float = 0.15) -> str:
    """Gibt den markierten Text zurueck oder '' wenn nichts markiert ist."""
    backup = ""
    try:
        try:
            backup = pyperclip.paste()
        except Exception:
            backup = ""

        sentinel = f"__piper_tray_{uuid.uuid4().hex}__"
        pyperclip.copy(sentinel)

        for chord in _COPY_CHORDS:
            _send_copy(chord)
            deadline = time.monotonic() + max(0.2, float(delay))
            while time.monotonic() < deadline:
                time.sleep(0.04)
                try:
                    text = pyperclip.paste()
                except Exception:
                    text = sentinel
                # Leere Zwischenstaende (z. B. wenn ein Programm die
                # Zwischenablage kurz leert) nicht als Auswahl werten.
                if text and text != sentinel:
                    result = text.strip()
                    log.info("Auswahl via %s eingelesen: %d Zeichen", chord, len(result))
                    return result

        log.info("Auswahl eingelesen: 0 Zeichen")
        return ""
    except Exception:
        log.exception("Zwischenablage konnte nicht gelesen werden")
        return ""
    finally:
        try:
            pyperclip.copy(backup)
        except Exception:
            log.debug("Clipboard konnte nicht wiederhergestellt werden", exc_info=True)
