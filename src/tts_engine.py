"""Wrapper um Piper: zwei Modelle dauerhaft im RAM halten."""

from __future__ import annotations

import io
import logging
import threading
import wave
from pathlib import Path
from typing import Dict

from paths import models_dir

log = logging.getLogger(__name__)

try:  # piper-tts >= 1.9
    from piper_tts import PiperVoice, SynthesisConfig  # type: ignore
except ImportError:  # aeltere Version
    from piper import PiperVoice, SynthesisConfig  # type: ignore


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
        """Laedt ein Voice in den RAM. Bei Fehler bleibt der alte Voice erhalten."""
        if not voice_name:
            return False
        model = self.directory / f"{voice_name}.onnx"
        if not model.exists():
            raise FileNotFoundError(f"Modell nicht gefunden: {model}")
        log.info("Lade Piper-Stimme %s (%s)", voice_name, lang)
        voice = PiperVoice.load(str(model))
        with self._lock:
            self._voices[lang] = voice
        log.info("Stimme %s geladen", voice_name)
        return True

    def synthesize(
        self,
        text: str,
        lang: str,
        speed: float = 1.0,
        volume: float = 1.0,
    ) -> bytes:
        """Erzeugt ein PCM-WAV im Speicher.

        speed: 0.5 (langsam) .. 2.0 (schnell)
        volume: 0.5 (leise) .. 2.0 (laut; über 1 kann clippen)
        """
        with self._lock:
            voice = self._voices.get(lang)
        if voice is None:
            raise RuntimeError(f"Keine Stimme fuer '{lang}' geladen")
        # length_scale > 1 = langsamer. Hoehere "speed" -> kleinerer length_scale.
        length_scale = 1.0 / max(0.1, float(speed))
        volume = max(0.0, float(volume))
        if volume <= 1.0:
            # Piper normalisiert auf volle Amplitude → 100% ist digitales Maximum.
            config = SynthesisConfig(
                length_scale=length_scale, volume=volume, normalize_audio=True
            )
        else:
            # Darueber: Normierung aus und zusaetzlicher Gain. Das kann clippen,
            # ist aber der einzige Weg, ueber 100% hinaus "lauter" zu werden.
            config = SynthesisConfig(
                length_scale=length_scale,
                volume=2.8 * volume,
                normalize_audio=False,
            )
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=config)
        return buffer.getvalue()
