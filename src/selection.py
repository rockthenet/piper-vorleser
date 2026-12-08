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
    """Gibt den markierten Text zurueck oder '' wenn nichts markiert ist."""
    try:
        try:
            backup = pyperclip.paste()
        except Exception:
            backup = ""
        sentinel = f"__piper_tray_{uuid.uuid4().hex}__"
        pyperclip.copy(sentinel)
        _send_copy()
        time.sleep(max(0.02, float(delay)))
        try:
            text = pyperclip.paste()
        except Exception:
            text = sentinel
        return "" if text == sentinel else (text or "").strip()
    except Exception:
        log.exception("Zwischenablage konnte nicht gelesen werden")
        return ""
    finally:
        try:
            pyperclip.copy(backup)
        except Exception:
            log.debug("Clipboard konnte nicht wiederhergestellt werden", exc_info=True)
