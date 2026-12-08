"""Textauswahl ueber die Zwischenablage abgreifen.

Eine eindeutige Markierung (Sentinel) wird vorher in die Clipboard geschrieben.
So koennen wir unterscheiden, ob der Nutzer tatsaechlich etwas markiert hat
oder ob nur der alte Clipboard-Inhalt wieder gelesen wurde. Die alte Clipboard
wird anschliessend wiederhergestellt.
"""

from __future__ import annotations

import logging
import time
import uuid

import pyperclip
from pynput.keyboard import Controller, Key

log = logging.getLogger(__name__)


def _send_copy() -> None:
    keyboard = Controller()
    keyboard.press(Key.ctrl)
    try:
        keyboard.press("c")
        keyboard.release("c")
    finally:
        keyboard.release(Key.ctrl)


def capture_selection(delay: float = 0.15) -> str:
    """Gibt den markierten Text zurueck oder '' wenn nichts markiert ist.

    Nach dem simulierten Strg+C wird die Zwischenablage kurz beobachtet,
    weil manche Programme (Browser, RDP, Terminals) mehr als 150 ms
    brauchen, bis der kopierte Text dort ankommt.
    """
    backup = ""
    try:
        try:
            backup = pyperclip.paste()
        except Exception:
            backup = ""
        sentinel = f"__piper_tray_{uuid.uuid4().hex}__"
        pyperclip.copy(sentinel)
        _send_copy()

        deadline = time.monotonic() + max(0.4, float(delay) * 4)
        result = ""
        while time.monotonic() < deadline:
            time.sleep(0.05)
            try:
                text = pyperclip.paste()
            except Exception:
                text = sentinel
            if text != sentinel:
                result = (text or "").strip()
                break
        log.info("Auswahl eingelesen: %d Zeichen", len(result))
        return result
    except Exception:
        log.exception("Zwischenablage konnte nicht gelesen werden")
        return ""
    finally:
        try:
            pyperclip.copy(backup)
        except Exception:
            log.debug("Clipboard konnte nicht wiederhergestellt werden", exc_info=True)
