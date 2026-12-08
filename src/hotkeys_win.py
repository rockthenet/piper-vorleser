"""Systemweite Hotkeys ueber die Windows RegisterHotKey-API.

Anders als ein reiner Tastatur-Hook konsumiert RegisterHotKey die Kombination,
bevor sie im Vordergrundprogramm ankommt. Das ist wichtig, wenn die Ziel-App
(z. B. OpenCode) den Hotkey selbst interpretiert und dadurch die Markierung
verliert.

Faellt die Registrierung fehl (z. B. weil ein anderes Programm den Hotkey
belegt), kann die App weiterhin auf die pynput-Variante zurueckfallen.
"""

from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes.wintypes import DWORD, HWND, MSG, UINT
from typing import Callable, FrozenSet, Optional

from hotkeys import parse_combo

log = logging.getLogger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_APP_REBIND = 0x8001

_MOD_VK = {"alt": 0x12, "ctrl": 0x11, "shift": 0x10, "win": 0x5B}

_SPECIAL_VK = {
    "esc": 0x1B, "enter": 0x0D, "tab": 0x09, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "insert": 0x2D,
    "home": 0x24, "end": 0x23, "page_up": 0x21, "page_down": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "caps_lock": 0x14, "pause": 0x13, "menu": 0x5D,
    "print_screen": 0x2C, "scroll_lock": 0x91, "num_lock": 0x90,
    "+": 0xBB, "-": 0xBD, ".": 0xBE, ",": 0xBC, ";": 0xBA, "/": 0xBF,
}

user32.RegisterHotKey.argtypes = [HWND, ctypes.c_int, UINT, UINT]
user32.RegisterHotKey.restype = ctypes.c_int
user32.UnregisterHotKey.argtypes = [HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), HWND, UINT, UINT]
user32.PostThreadMessageW.argtypes = [DWORD, UINT, ctypes.c_ulonglong, ctypes.c_ulonglong]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def _vk(name: str) -> Optional[int]:
    if name in _SPECIAL_VK:
        return _SPECIAL_VK[name]
    if len(name) == 1 and name.isalnum():
        return ord(name.upper())
    if name.startswith("f") and name[1:].isdigit():
        number = int(name[1:])
        if 1 <= number <= 24:
            return 0x6F + number
    return None


def combo_to_vk(combo: FrozenSet[str]) -> Optional[tuple[int, int]]:
    """(mods, vk) aus einem geparsten Hotkey machen, sonst None."""
    mods = 0
    keys: list[int] = []
    for name in combo:
        if name in ("alt", "ctrl", "shift", "win"):
            mods |= {"alt": MOD_ALT, "ctrl": MOD_CONTROL,
                     "shift": MOD_SHIFT, "win": MOD_WIN}[name]
            continue
        vk = _vk(name)
        if vk is None:
            return None
        keys.append(vk)
    if len(keys) != 1:
        return None
    return mods, keys[0]


def _wait_until_released(combo: FrozenSet[str], timeout: float = 2.0) -> None:
    """Warten, bis alle Tasten der Kombination physisch los sind."""
    vks: list[int] = []
    for name in combo:
        vk = _vk(name) or _MOD_VK.get(name)
        if vk is not None:
            vks.append(vk)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if all(not (user32.GetAsyncKeyState(vk) & 0x8000) for vk in vks):
            return
        time.sleep(0.02)


class GlobalHotkeyManager:
    """Kompatibel zu HotkeyManager: start/stop/set_bindings."""

    def __init__(
        self,
        primary: str,
        stop: str,
        on_primary: Callable[[], None],
        on_stop: Callable[[], None],
    ) -> None:
        self._primary = primary
        self._stop = stop
        self._on_primary = on_primary
        self._on_stop = on_stop
        self._ready = threading.Event()
        self._registered_ok = False
        self._thread_id = 0
        self._lock = threading.RLock()
        self._thread = threading.Thread(target=self._run, name="hotkeys-win", daemon=True)

    @property
    def available(self) -> bool:
        return self._registered_ok

    def start(self) -> None:
        self._thread.start()
        if not self._ready.wait(timeout=5):
            log.warning("RegisterHotKey-Thread wurde nicht bereit")
        if not self._registered_ok:
            log.warning("Systemweite Hotkeys nicht verfuegbar")

    def stop(self) -> None:
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                log.debug("WM_QUIT fehlgeschlagen", exc_info=True)

    def set_bindings(self, primary: str, stop: str) -> None:
        with self._lock:
            self._primary = primary
            self._stop = stop
        if self._thread_id:
            try:
                user32.PostThreadMessageW(self._thread_id, WM_APP_REBIND, 0, 0)
            except Exception:
                log.debug("Rebind fehlgeschlagen", exc_info=True)
        log.info("Hotkeys neu: vorlesen=%r, stopp=%r", primary, stop)

    # ---------------------------------------------------------------- intern

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        try:
            self._register_all()
        finally:
            self._ready.set()
        if not self._registered_ok:
            return

        msg = MSG()
        while True:
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result <= 0:
                break
            if msg.message == WM_HOTKEY:
                self._hotkey(int(msg.wParam))
            elif msg.message == WM_APP_REBIND:
                self._register_all()

    def _register_all(self) -> None:
        # Alte Registrierungen entfernen (Ids 1 und 2).
        for hotkey_id in (1, 2):
            user32.UnregisterHotKey(None, hotkey_id)

        ok = False
        with self._lock:
            bindings = (("primary", self._primary, 1), ("stop", self._stop, 2))
        for action, value, hotkey_id in bindings:
            parsed = combo_to_vk(parse_combo(value))
            if parsed is None:
                log.warning("Hotkey %r wird von RegisterHotKey nicht unterstuetzt", value)
                continue
            mods, vk = parsed
            if user32.RegisterHotKey(None, hotkey_id, mods | MOD_NOREPEAT, vk):
                log.info("Systemweiter Hotkey %s: %s", action, value)
                ok = True
            else:
                log.warning("Hotkey %s konnte nicht registriert werden: %s", action, value)
        self._registered_ok = ok

    def _hotkey(self, hotkey_id: int) -> None:
        with self._lock:
            if hotkey_id == 1:
                combo, callback = parse_combo(self._primary), self._on_primary
            elif hotkey_id == 2:
                combo, callback = parse_combo(self._stop), self._on_stop
            else:
                return

        if hotkey_id == 1:
            # Erst die Modifier loslassen, sonst wird aus Strg+C ein Alt+Strg+C.
            _wait_until_released(combo)

        threading.Thread(
            target=_safe_call, args=(callback,), daemon=True
        ).start()


def _safe_call(callback: Callable[[], None]) -> None:
    try:
        callback()
    except Exception:
        log.exception("Hotkey-Callback fehlgeschlagen")
