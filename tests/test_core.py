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


class TestChunking(unittest.TestCase):
    def test_short_text_single_chunk(self) -> None:
        from streaming import split_into_chunks

        self.assertEqual(split_into_chunks("Guten Tag zusammen."), ["Guten Tag zusammen."])

    def test_empty(self) -> None:
        from streaming import split_into_chunks

        self.assertEqual(split_into_chunks(""), [])
        self.assertEqual(split_into_chunks("   \n\n  "), [])

    def test_long_text_no_word_loss_and_bounded(self) -> None:
        from streaming import split_into_chunks

        text = " ".join(
            "Das ist ein langer deutscher Satz mit einer gewissen Länge."
            for _ in range(30)
        )
        chunks = split_into_chunks(text)
        self.assertGreater(len(chunks), 3)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 400)
        self.assertEqual(" ".join(chunks).split(), text.split())

    def test_chunks_end_at_sentence_boundaries(self) -> None:
        from streaming import split_into_chunks

        text = " ".join(
            f"Satz Nummer {i} ist hier zu Ende." for i in range(20)
        )
        for chunk in split_into_chunks(text):
            self.assertTrue(chunk.endswith("."), chunk)

    def test_abbreviation_not_a_boundary(self) -> None:
        from streaming import split_into_chunks

        text = " ".join("Das gilt z. B. fuer alle Fälle hier." for _ in range(12))
        for chunk in split_into_chunks(text):
            self.assertFalse(chunk.endswith(" z."), chunk)
            self.assertFalse(chunk.endswith(" B."), chunk)

    def test_overlong_sentence_without_punctuation(self) -> None:
        from streaming import split_into_chunks

        text = " ".join(["wort"] * 300)
        chunks = split_into_chunks(text)
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk), 400)
        self.assertEqual(" ".join(chunks).split(), text.split())


class TestSegmentRouting(unittest.TestCase):
    def test_english_sentence_gets_en_segment(self) -> None:
        from language import detect_language
        from streaming import split_into_segments

        text = (
            "Wir besprechen heute den Stand des Projekts und die nächsten Schritte. "
            "This part is completely in English and should be read by the English voice. "
            "Danach geht es auf Deutsch weiter mit dem Ausblick auf nächste Woche."
        )
        segments = split_into_segments(text, "auto", detect_language)
        langs = {lang for _chunk, lang in segments}
        self.assertEqual(langs, {"de", "en"})
        en_text = " ".join(t for t, lang in segments if lang == "en")
        self.assertIn("English voice", en_text)
        # Kein Wort verloren (das Lexikon greift in diesem Beispiel nicht).
        self.assertEqual(" ".join(t for t, _l in segments).split(), text.split())

    def test_forced_mode_overrides_detection(self) -> None:
        from language import detect_language
        from streaming import split_into_segments

        segments = split_into_segments(
            "This is English text here now, please read it.", "de", detect_language
        )
        self.assertTrue(all(lang == "de" for _t, lang in segments))

    def test_short_fragment_inherits_surrounding_language(self) -> None:
        from language import detect_language
        from streaming import split_into_segments

        text = (
            "Das ist ein langer deutscher Vorspann mit vielen Wörtern "
            "und allem, was zum Projekt dazugehört. "
            "Thank you very much. "
            "Und danach geht der deutsche Text einfach wie bisher weiter."
        )
        segments = split_into_segments(text, "auto", detect_language)
        thank_you = [lang for t, lang in segments if "Thank you" in t]
        self.assertEqual(thank_you, ["de"])

    def test_pure_english_text_all_en(self) -> None:
        from language import detect_language
        from streaming import split_into_segments

        text = (
            "The quick brown fox jumps over the lazy dog and runs "
            "through the forest while the sun is shining brightly. "
            "It does not stop until it reaches the river bank far away."
        )
        segments = split_into_segments(text, "auto", detect_language)
        self.assertTrue(all(lang == "en" for _t, lang in segments))

    def test_anglicism_rewritten_in_de_but_not_en(self) -> None:
        from language import detect_language
        from streaming import split_into_segments

        de = split_into_segments(
            "Die Deadline für das Upgrade ist heute, danach machen wir das Update.",
            "de",
            detect_language,
        )
        de_text = " ".join(t for t, _l in de)
        self.assertIn("Dedlein", de_text)
        self.assertIn("Appgreid", de_text)
        self.assertNotIn("Deadline", de_text)

        en = split_into_segments(
            "Please update the deadline and upgrade the whole system today.",
            "en",
            detect_language,
        )
        en_text = " ".join(t for t, _l in en)
        self.assertIn("deadline", en_text)
        self.assertNotIn("Dedlein", en_text)


class TestAnglicisms(unittest.TestCase):
    def test_basic_and_capitalization(self) -> None:
        from pronunciation import apply_anglicism_lexicon

        self.assertEqual(
            apply_anglicism_lexicon("Die Deadline und das Upgrade sind da."),
            "Die Dedlein und das Appgreid sind da.",
        )

    def test_plural_s(self) -> None:
        from pronunciation import apply_anglicism_lexicon

        self.assertEqual(
            apply_anglicism_lexicon("Deadlines, Upgrades und Blogs"),
            "Dedleins, Appgreids und Bloggs",
        )

    def test_no_false_positives(self) -> None:
        from pronunciation import apply_anglicism_lexicon

        text = "Der Download startet und das Team ist online."
        self.assertEqual(apply_anglicism_lexicon(text), text)


class TestSpokenText(unittest.TestCase):
    def test_domain_de_and_en(self) -> None:
        from spoken_text import normalize_spoken_text

        self.assertEqual(
            normalize_spoken_text("tools.wmtk.shop", "de"),
            "tools Punkt W M T K Punkt shop",
        )
        self.assertEqual(
            normalize_spoken_text("tools.wmtk.shop", "en"),
            "tools dot W M T K dot shop",
        )

    def test_acronyms_spelled_including_plural(self) -> None:
        from spoken_text import normalize_spoken_text

        self.assertEqual(
            normalize_spoken_text("Die URLs und die ID sind falsch.", "de"),
            "Die U R L S und die I D sind falsch.",
        )
        self.assertIn("A P I S", normalize_spoken_text("Die APIs laufen.", "de"))

    def test_lowercase_acronyms_only_in_german(self) -> None:
        from spoken_text import normalize_spoken_text

        self.assertIn("H T T P S", normalize_spoken_text("per https senden", "de"))
        self.assertIn("P N G", normalize_spoken_text("data:image/png", "de"))
        # Im Englischen ist "it" ein normales Wort und bleibt unberuehrt.
        self.assertEqual(
            normalize_spoken_text("please read it now", "en"), "please read it now"
        )

    def test_snake_case_and_camelcase(self) -> None:
        from spoken_text import normalize_spoken_text

        out = normalize_spoken_text("ai_openrouter_reference_bytes()", "de")
        self.assertIn("openrouter reference bytes", out)
        self.assertNotIn("_", out)
        self.assertNotIn("()", out)
        self.assertEqual(normalize_spoken_text("OpenRouter", "de"), "Open Router")

    def test_symbols(self) -> None:
        from spoken_text import normalize_spoken_text

        self.assertIn(
            "Stern V M Punkt elestio Punkt app",
            normalize_spoken_text("wematik-laravel-*.vm.elestio.app", "de"),
        )
        self.assertIn("gleich", normalize_spoken_text("PNG_PREFIX=x", "de"))
        self.assertIn("equals", normalize_spoken_text("x=y", "en"))
        self.assertIn(
            "und so weiter", normalize_spoken_text("der Wert ist base64,…", "de")
        )
        self.assertIn(
            "and so on", normalize_spoken_text("the value is base64,…", "en")
        )

    def test_date_and_prose_untouched(self) -> None:
        from spoken_text import normalize_spoken_text

        self.assertEqual(
            normalize_spoken_text("Termin am 14.12.2026 um 10:30 Uhr.", "de"),
            "Termin am 14.12.2026 um 10:30 Uhr.",
        )
        self.assertEqual(
            normalize_spoken_text(
                "Der schnelle braune Fuchs springt über den faulen Hund.", "de"
            ),
            "Der schnelle braune Fuchs springt über den faulen Hund.",
        )


class TestKokoroCatalog(unittest.TestCase):
    def test_en_kokoro_voices_exist(self) -> None:
        from models import voice_info, voices_for

        for name in (
            "kokoro-af-heart",
            "kokoro-af-bella",
            "kokoro-am-adam",
            "kokoro-bf-emma",
            "kokoro-bm-george",
        ):
            info = voice_info(name)
            self.assertIsNotNone(info, name)
            self.assertEqual(info["engine"], "kokoro")
            self.assertEqual(info["lang"], "en")
            self.assertIn(info["kokoro_lang"], ("en-us", "en-gb"))
            self.assertTrue(info["files"].endswith(".bin"), name)
            self.assertIn(name, voices_for("en"))

    def test_has_model_en_kokoro(self) -> None:
        import tempfile

        from models import has_model, kokoro_dir

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(has_model(root, "kokoro-af-heart"))
            voice_dir = kokoro_dir(root, "kokoro-af-heart")
            voice_dir.mkdir(parents=True)
            (voice_dir / "model.onnx").write_bytes(b"x" * 2048)
            (voice_dir / "voices.npz").write_bytes(b"x" * 2048)
            self.assertTrue(has_model(root, "kokoro-af-heart"))

    def test_thread_limit_bounds(self) -> None:
        try:
            from tts_engine import kokoro_thread_limit
        except ImportError:
            self.skipTest("piper-tts nicht installiert (lokal ohne Windows-Deps)")
        limit = kokoro_thread_limit()
        self.assertGreaterEqual(limit, 1)
        self.assertLessEqual(limit, 4)


class TestStreaming(unittest.TestCase):
    def test_order_and_first_chunk_before_last_synthesis(self) -> None:
        import threading

        from streaming import stream_speech

        events: list[str] = []
        lock = threading.Lock()

        def synth(text: str) -> bytes:
            with lock:
                events.append(f"synth:{text}")
            return text.encode()

        def play(wav: bytes) -> None:
            with lock:
                events.append(f"play:{wav.decode()}")

        first = []
        played = stream_speech(
            [str(i) for i in range(6)],
            synth,
            play,
            threading.Event(),
            on_first_audio=lambda: first.append(True),
        )
        self.assertEqual(played, 6)
        self.assertEqual(first, [True])  # genau einmal
        plays = [e for e in events if e.startswith("play:")]
        self.assertEqual(plays, [f"play:{i}" for i in range(6)])
        # Streaming-Beweis: Chunk 0 wird gespielt, bevor Chunk 5 synthetisiert ist.
        self.assertLess(events.index("play:0"), events.index("synth:5"))

    def test_cancel_stops_playback(self) -> None:
        import threading

        from streaming import stream_speech

        cancelled = threading.Event()
        played: list[bytes] = []

        def play(wav: bytes) -> None:
            played.append(wav)
            cancelled.set()  # Stopp waehrend der Wiedergabe simulieren

        result = stream_speech(
            [str(i) for i in range(10)],
            lambda t: t.encode(),
            play,
            cancelled,
        )
        self.assertEqual(result, 1)
        self.assertEqual(played, [b"0"])

    def test_synth_error_propagates_after_played_chunks(self) -> None:
        import threading

        from streaming import stream_speech

        played: list[bytes] = []

        def synth(text: str) -> bytes:
            if text == "1":
                raise RuntimeError("boom")
            return text.encode()

        with self.assertRaises(RuntimeError):
            stream_speech(
                ["0", "1", "2"],
                synth,
                lambda wav: played.append(wav),
                threading.Event(),
            )
        self.assertEqual(played, [b"0"])

    def test_play_error_during_cancel_is_swallowed(self) -> None:
        import threading

        from streaming import stream_speech

        cancelled = threading.Event()

        def play(wav: bytes) -> None:
            cancelled.set()  # z. B. SND_PURGE beim Stoppen
            raise RuntimeError("Failed to play sound")

        result = stream_speech(["0", "1"], lambda t: t.encode(), play, cancelled)
        self.assertEqual(result, 0)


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
