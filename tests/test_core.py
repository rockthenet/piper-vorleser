"""Kleine Tests ohne externe Test-Abhaengigkeit (unittest)."""

from __future__ import annotations

import io
import sys
import unittest
import wave
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from config import Settings  # noqa: E402
from language import detect_language, heuristic  # noqa: E402


class TestLanguage(unittest.TestCase):
    def test_german(self) -> None:
        self.assertEqual(
            heuristic("Das ist ein kleiner Text mit Umlauten und schönen Wörtern."),
            "de",
        )

    def test_english(self) -> None:
        self.assertEqual(
            heuristic("This is a short text with the usual English words and phrases."),
            "en",
        )

    def test_mode_override(self) -> None:
        self.assertEqual(detect_language("anything", "de"), "de")
        self.assertEqual(detect_language("irgendwas", "en"), "en")

    def test_auto_short(self) -> None:
        self.assertEqual(detect_language("Guten Tag", "auto"), "de")


class TestConfig(unittest.TestCase):
    def test_defaults(self) -> None:
        s = Settings.from_dict({})
        self.assertEqual(s.hotkey, "alt+r")
        self.assertEqual(s.speed, 1.0)

    def test_clamping(self) -> None:
        s = Settings.from_dict({"speed": 99, "clipboard_delay": -5})
        self.assertEqual(s.speed, 2.0)
        self.assertEqual(s.clipboard_delay, 0.02)

    def test_unknown_keys_ignored(self) -> None:
        s = Settings.from_dict({"bogus": 1, "language_mode": "xx"})
        self.assertEqual(s.language_mode, "auto")


class TestAudio(unittest.TestCase):
    def test_wav_duration(self) -> None:
        from audio import wav_duration

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(1000)
            wav.writeframes(b"\x00\x00" * 500)
        self.assertAlmostEqual(wav_duration(buf.getvalue()), 0.5, places=2)


class TestSelection(unittest.TestCase):
    def test_capture_restores_clipboard(self) -> None:
        from unittest.mock import patch

        import pyperclip

        import selection

        pyperclip.copy("alter Inhalt")
        with patch.object(
            selection, "_send_copy", lambda: pyperclip.copy("markierter Text")
        ):
            result = selection.capture_selection(0.02)
        self.assertEqual(result, "markierter Text")
        self.assertEqual(pyperclip.paste(), "alter Inhalt")

    def test_no_selection(self) -> None:
        from unittest.mock import patch

        import selection

        with patch.object(selection, "_send_copy", lambda: None):
            result = selection.capture_selection(0.02)
        self.assertEqual(result, "")


class TestHotkeys(unittest.TestCase):
    def test_parse_combo(self) -> None:
        from hotkeys import parse_combo

        self.assertEqual(parse_combo("Alt+R"), frozenset({"alt", "r"}))
        self.assertEqual(parse_combo("ctrl+shift+f9"), frozenset({"ctrl", "shift", "f9"}))
        self.assertEqual(parse_combo("escape"), frozenset({"esc"}))

    def test_trigger_on_press(self) -> None:
        try:
            from pynput.keyboard import Key, KeyCode

            from hotkeys import HotkeyManager
        except ImportError:
            self.skipTest("pynput nicht installiert")

        events: list[str] = []
        manager = HotkeyManager(
            "alt+r",
            "alt+q",
            on_primary=lambda: events.append("read"),
            on_stop=lambda: events.append("stop"),
        )
        # Der Hotkey feuert beim Druecken – nicht erst beim Loslassen.
        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="r"))
        self.assertEqual(events, ["read"])
        manager._on_release(KeyCode(char="r"))
        manager._on_release(Key.alt_l)
        self.assertEqual(events, ["read"])

        # Tastenauto-Wiederholung waehrend des Haltens darf nicht erneut feuern.
        manager._on_press(KeyCode(char="r"))
        self.assertEqual(events, ["read"])
        manager._on_release(KeyCode(char="r"))
        manager._on_release(Key.alt_l)

        # Ein neuer, vollstaendiger Druck loest wieder aus (Toggle -> Stopp).
        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="r"))
        self.assertEqual(events, ["read", "read"])
        manager._on_release(KeyCode(char="r"))
        manager._on_release(Key.alt_l)

        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="q"))
        self.assertEqual(events[-1], "stop")


if __name__ == "__main__":
    unittest.main(verbosity=2)
