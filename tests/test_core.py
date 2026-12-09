"""Kleine Tests ohne externe Test-Abhaengigkeit (unittest)."""

from __future__ import annotations

import io
import sys
import time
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
        s = Settings.from_dict(
            {"speed": 99, "volume": 99, "clipboard_delay": -5}
        )
        self.assertEqual(s.speed, 2.0)
        self.assertEqual(s.volume, 2.0)
        self.assertEqual(s.clipboard_delay, 0.02)

    def test_unknown_keys_ignored(self) -> None:
        s = Settings.from_dict({"bogus": 1, "language_mode": "xx"})
        self.assertEqual(s.language_mode, "auto")


class TestUpdater(unittest.TestCase):
    def test_version_compare(self) -> None:
        from updater import update_available, version_tuple

        self.assertEqual(version_tuple("v0.03"), (0, 3))
        self.assertTrue(version_tuple("v0.04") > version_tuple("v0.03"))
        self.assertTrue(update_available({"tag_name": "v99.0"}))
        self.assertFalse(update_available({"tag_name": "v0.01"}))

    def test_release_asset(self) -> None:
        from updater import release_asset

        release = {
            "assets": [
                {"name": "source.tar.gz"},
                {"name": "PiperTray-v0.04.zip", "browser_download_url": "https://example.com/x"},
            ]
        }
        self.assertEqual(release_asset(release)["name"], "PiperTray-v0.04.zip")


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


class TestHotkeyCapture(unittest.TestCase):
    def test_format_combo(self) -> None:
        from gui import _format_hotkey

        self.assertEqual(_format_hotkey({"alt"}, "r"), "alt+r")
        self.assertEqual(
            _format_hotkey({"shift", "ctrl"}, "f9"), "ctrl+shift+f9"
        )


class TestSelection(unittest.TestCase):
    def test_capture_restores_clipboard(self) -> None:
        from unittest.mock import patch

        import pyperclip

        import selection

        pyperclip.copy("alter Inhalt")
        with patch.object(
            selection, "_send_copy", lambda chord="ctrl+c": pyperclip.copy("markierter Text")
        ):
            result = selection.capture_selection(0.02)
        self.assertEqual(result, "markierter Text")
        self.assertEqual(pyperclip.paste(), "alter Inhalt")

    def test_fallback_chord(self) -> None:
        from unittest.mock import patch

        import pyperclip

        import selection

        pyperclip.copy("alter Inhalt")
        used: list[str] = []

        def fake_copy(chord: str) -> None:
            used.append(chord)
            if chord == "ctrl+shift+c":
                pyperclip.copy("Text aus dem Output-Bereich")

        with patch.object(selection, "_send_copy", fake_copy):
            result = selection.capture_selection(0.02)
        self.assertEqual(result, "Text aus dem Output-Bereich")
        self.assertEqual(used[:2], ["ctrl+c", "ctrl+shift+c"])

    def test_no_selection(self) -> None:
        from unittest.mock import patch

        import selection

        with patch.object(selection, "_send_copy", lambda chord="ctrl+c": None):
            result = selection.capture_selection(0.02)
        self.assertEqual(result, "")


class TestHotkeys(unittest.TestCase):
    def test_parse_combo(self) -> None:
        from hotkeys import parse_combo

        self.assertEqual(parse_combo("Alt+R"), frozenset({"alt", "r"}))
        self.assertEqual(parse_combo("ctrl+shift+f9"), frozenset({"ctrl", "shift", "f9"}))
        self.assertEqual(parse_combo("escape"), frozenset({"esc"}))

    def test_trigger_on_release(self) -> None:
        try:
            from pynput.keyboard import Key, KeyCode

            from hotkeys import HotkeyManager
        except ImportError:
            self.skipTest("pynput nicht installiert")

        events: list[str] = []

        def wait_for(count: int) -> None:
            deadline = time.monotonic() + 2
            while len(events) < count and time.monotonic() < deadline:
                time.sleep(0.01)

        manager = HotkeyManager(
            "alt+r",
            "alt+q",
            on_primary=lambda: events.append("read"),
            on_stop=lambda: events.append("stop"),
        )
        # Der Primär-Hotkey feuert erst, wenn alle Tasten wieder los sind.
        # Sonst wäre beim simulierten Strg+C noch Alt gedrueckt.
        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="r"))
        self.assertEqual(events, [])
        manager._on_release(KeyCode(char="r"))
        self.assertEqual(events, [])
        manager._on_release(Key.alt_l)
        wait_for(1)
        self.assertEqual(events, ["read"])

        # Tastenauto-Wiederholung waehrend des Haltens darf nicht erneut feuern.
        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="r"))
        manager._on_press(KeyCode(char="r"))
        manager._on_release(KeyCode(char="r"))
        manager._on_release(Key.alt_l)
        wait_for(2)
        self.assertEqual(events, ["read", "read"])

        # Der Stopp-Hotkey feuert sofort beim Druecken.
        manager._on_press(Key.alt_l)
        manager._on_press(KeyCode(char="q"))
        wait_for(3)
        self.assertEqual(events[-1], "stop")


if __name__ == "__main__":
    unittest.main(verbosity=2)
