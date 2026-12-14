"""Wrapper um Piper und optional Kokoro: Stimmen dauerhaft im RAM halten."""

from __future__ import annotations

import io
import logging
import os
import threading
import wave
from pathlib import Path
from typing import Dict

from models import kokoro_dir, kokoro_model_name, voice_info
from paths import models_dir

log = logging.getLogger(__name__)

try:  # piper-tts >= 1.9
    from piper_tts import PiperVoice, SynthesisConfig  # type: ignore
except ImportError:  # aeltere Version
    from piper import PiperVoice, SynthesisConfig  # type: ignore


def kokoro_thread_limit() -> int:
    """Max. CPU-Threads fuer Kokoro – Office-Laptops sollen Luft behalten.

    Kokoro ist auch mit 2-4 Threads noch 2-6x schneller als die Wiedergabe,
    sodass die Streaming-Pipeline nie hungrig wird. Mindestens ein Kern
    bleibt fuer Vordergrund-Apps frei.
    """
    cpu_count = os.cpu_count() or 4
    return max(1, min(4, cpu_count - 1))


class _PiperSpeaker:
    def __init__(self, model_path: str) -> None:
        self.voice = PiperVoice.load(model_path)

    def synthesize(self, text: str, speed: float, volume: float) -> bytes:
        length_scale = 1.0 / max(0.1, float(speed))
        volume = max(0.0, float(volume))
        if volume <= 1.0:
            config = SynthesisConfig(
                length_scale=length_scale, volume=volume, normalize_audio=True
            )
        else:
            config = SynthesisConfig(
                length_scale=length_scale, volume=2.8 * volume, normalize_audio=False
            )
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            self.voice.synthesize_wav(text, wav_file, syn_config=config)
        return buffer.getvalue()


class _KokoroSpeaker:
    def __init__(self, directory: Path, name: str, target: Path | None = None) -> None:
        import numpy as np
        from kokoro_onnx import Kokoro  # type: ignore

        info = voice_info(name) or {}
        target = target or kokoro_dir(directory, name)
        self.voice_name = str(info.get("voice", "df_kerstin"))
        # Phonemizer-Sprache: explizit im Katalog (en-us/en-gb/de) oder aus
        # der Segment-Sprache abgeleitet. Vorher war "de" hartkodiert –
        # EN-Stimmen brauchen "en-us"/"en-gb", sonst spricht sie Deutsch.
        lang_fallback = {"de": "de", "en": "en-us"}.get(
            str(info.get("lang", "de")), "en-us"
        )
        self.lang = str(info.get("kokoro_lang", lang_fallback))
        model_file = target / kokoro_model_name(name)
        log.info(
            "Kokoro-Modellpfad: %s (vorhanden=%s)", model_file, model_file.exists()
        )
        import onnxruntime as rt

        threads = kokoro_thread_limit()
        log.info("Kokoro-Threads: %d (Office-Laptop-Deckel)", threads)
        session_options = rt.SessionOptions()
        session_options.intra_op_num_threads = threads
        session_options.inter_op_num_threads = 1
        session_options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
        session = rt.InferenceSession(
            str(model_file),
            sess_options=session_options,
            providers=["CPUExecutionProvider"],
        )
        vocab_path = target / "vocab.json"
        engine = Kokoro.from_session(
            session,
            str(target / "voices.npz"),
            vocab_config=str(vocab_path) if vocab_path.exists() else None,
        )
        # Style-Packs muessen [n, 1, 256] sein, damit kokoro-onnx beim
        # Indizieren einen 2D-Vektor an das Modell gibt.
        archive = np.load(str(target / "voices.npz"))
        styles: dict[str, object] = {}
        for key in archive.files:
            vector = np.asarray(archive[key], dtype=np.float32)
            if vector.ndim == 2:
                vector = vector[:, np.newaxis, :]
            styles[key] = vector
        engine.voices = styles  # type: ignore[assignment]
        self.engine = engine

    def synthesize(self, text: str, speed: float, volume: float) -> bytes:
        import numpy as np

        samples, sample_rate = self.engine.create(
            text,
            voice=self.voice_name,
            speed=max(0.5, min(2.0, float(speed))),
            lang=self.lang,
        )
        samples = np.clip(samples * max(0.0, float(volume)), -1.0, 1.0)
        pcm = (samples * 32767).astype("<i2").tobytes()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(pcm)
        return buffer.getvalue()


class TTSEngine:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or models_dir()
        self._voices: Dict[str, object] = {}
        self._lock = threading.RLock()

    def has(self, lang: str) -> bool:
        with self._lock:
            return lang in self._voices

    def loaded(self) -> list[str]:
        with self._lock:
            return sorted(self._voices)

    def load(self, lang: str, voice_name: str) -> bool:
        """Laedt eine Voice in den RAM. Bei Fehler bleibt der alte Voice erhalten."""
        if not voice_name:
            return False
        info = voice_info(voice_name) or {}
        engine = info.get("engine", "piper")
        log.info("Lade %s-Stimme %s (%s)", engine, voice_name, lang)
        if engine == "kokoro":
            target = kokoro_dir(self.directory, voice_name)
            model_name = kokoro_model_name(voice_name)
            if not (target / model_name).exists():
                # Portable Pfade mit Leerzeichen können im gefrorenen Exe
                # Probleme machen — dann das Benutzerprofil verwenden.
                from paths import appdata_dir

                fallback = appdata_dir() / "models" / voice_name
                if (fallback / model_name).exists():
                    target = fallback
            speaker = _KokoroSpeaker(self.directory, voice_name, target)
        else:
            model = self.directory / f"{voice_name}.onnx"
            if not model.exists():
                raise FileNotFoundError(f"Modell nicht gefunden: {model}")
            speaker = _PiperSpeaker(str(model))
        with self._lock:
            self._voices[lang] = speaker
        log.info("Stimme %s geladen", voice_name)
        return True

    def synthesize(
        self,
        text: str,
        lang: str,
        speed: float = 1.0,
        volume: float = 1.0,
    ) -> bytes:
        """Erzeugt ein PCM-WAV im Speicher."""
        with self._lock:
            speaker = self._voices.get(lang)
        if speaker is None:
            raise RuntimeError(f"Keine Stimme fuer '{lang}' geladen")
        return speaker.synthesize(text, speed, volume)  # type: ignore[attr-defined]
