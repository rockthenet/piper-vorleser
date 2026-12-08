"""Globale Hotkeys via pynput.

Der Primaer-Hotkey loest beim Loslassen der Kombination aus – nicht beim
Druecken. Das ist wichtig: Beim Druecken liegen die Modifier (z. B. Alt)
noch an. Wuerden wir dann Strg+C simulieren, kaeme beim Zielprogramm
Alt+Strg+C an und die Auswahl wuerde nie kopiert. Ein normaler kurzer
Tastendruck fuehlt sich trotzdem sofort an; es gibt kein Halten wie bei
Handy's Push-to-Talk. Der Stopp-Hotkey feuert bewusst schon beim Druecken.
"""

from __future__ import annotations

import logging
import threading
from typing import Callable, FrozenSet, Optional

from pynput import keyboard
from pynput.keyboard import KeyCode

log = logging.getLogger(__name__)

_MODIFIER_ALIASES = {
    "ctrl_l": "ctrl", "ctrl_r": "ctrl", "control": "ctrl",
    "alt_l": "alt", "alt_r": "alt", "alt_gr": "alt",
    "shift_l": "shift", "shift_r": "shift",
    "win_l": "win", "win_r": "win", "cmd": "win", "super": "win",
}
_NAME_ALIASES = {
    "escape": "esc", "return": "enter", "plus": "+", "space": "space",
}


def parse_combo(value: str) -> FrozenSet[str]:
    """'Alt+R' -> frozenset({'alt', 'r'})."""
    if not value:
        return frozenset()
    parts: list[str] = []
    for token in value.replace(" ", "").split("+"):
        if not token:
            parts.append("+")
            continue
        token = token.lower()
        token = _MODIFIER_ALIASES.get(token, token)
        token = _NAME_ALIASES.get(token, token)
        parts.append(token)
    return frozenset(parts)


def normalize_key(key: object) -> Optional[str]:
    """pynput-Key in einen vergleichbaren Namen uebersetzen."""
    if isinstance(key, KeyCode):
        if key.char and len(key.char) == 1:
            return key.char.lower()
        return None
    name = getattr(key, "name", None)
    if not name:
        return None
    name = name.lower()
    return _MODIFIER_ALIASES.get(name, _NAME_ALIASES.get(name, name))


class HotkeyManager:
    def __init__(
        self,
        primary: str,
        stop: str,
        on_primary: Callable[[], None],
        on_stop: Callable[[], None],
    ) -> None:
        self._on_primary = on_primary
        self._on_stop = on_stop
        self._lock = threading.RLock()
        self._pressed: set[str] = set()
        self._fired: set[str] = set()
        self._bindings: dict[str, FrozenSet[str]] = {}
        self.set_bindings(primary, stop)
        self._listener = keyboard.Listener(
            on_press=self._on_press, on_release=self._on_release
        )

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        try:
            self._listener.stop()
        except Exception:
            log.debug("Hotkey-Listener stop", exc_info=True)

    def set_bindings(self, primary: str, stop: str) -> None:
        with self._lock:
            self._bindings = {
                "primary": parse_combo(primary),
                "stop": parse_combo(stop),
            }
            self._fired.clear()
            self._pressed.clear()
        log.info("Hotkeys: vorlesen=%r, stopp=%r", primary, stop)

    def _on_press(self, key: object) -> None:
        name = normalize_key(key)
        callbacks: list[Callable[[], None]] = []
        with self._lock:
            if name is None:
                return
            self._pressed.add(name)
            for action in ("stop", "primary"):
                combo = self._bindings.get(action)
                if not combo or action in self._fired or not combo <= self._pressed:
                    continue
                self._fired.add(action)
                # Stopp sofort; Vorlesen erst, wenn die Modifier wieder los sind.
                if action == "stop":
                    callbacks.append(self._on_stop)
        for callback in callbacks:
            _dispatch(callback)

    def _on_release(self, key: object) -> None:
        name = normalize_key(key)
        callbacks: list[Callable[[], None]] = []
        with self._lock:
            if name is None:
                return
            self._pressed.discard(name)
            # Hotkey ausloesen und wieder scharf schalten, sobald alle Tasten los sind.
            for action in tuple(self._fired):
                combo = self._bindings.get(action)
                if combo and not (combo & self._pressed):
                    self._fired.discard(action)
                    if action == "primary":
                        callbacks.append(self._on_primary)
        for callback in callbacks:
            _dispatch(callback)


def _dispatch(callback: Callable[[], None]) -> None:
    """Callback ausserhalb des Hook-Threads ausfuehren.

    Der Hook-Thread muss sofort zurueckkehren, sonst bleibt das simulierte
    Strg+C im Low-Level-Keyboard-Hook haengen und kommt zu spaet an.
    """
    threading.Thread(target=_safe_call, args=(callback,), daemon=True).start()


def _safe_call(callback: Callable[[], None]) -> None:
    try:
        callback()
    except Exception:
        log.exception("Hotkey-Callback fehlgeschlagen")
