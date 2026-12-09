"""Prueft, dass der Lautstärke-Regler die WAV-Amplitude beeinflusst."""

import array
import io
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from tts_engine import TTSEngine  # noqa: E402


def peak(data: bytes) -> int:
    with wave.open(io.BytesIO(data), "rb") as wav:
        samples = array.array("h")
        samples.frombytes(wav.readframes(wav.getnframes()))
    return max(abs(sample) for sample in samples)


def main() -> None:
    engine = TTSEngine()
    engine.load("de", "de_DE-kerstin-medium")
    text = "Das ist ein Lautstaerke Test."
    for volume in (0.5, 1.0, 1.3):
        wav = engine.synthesize(text, "de", 1.0, volume)
        print(f"volume={volume:.2f}: peak={peak(wav)}")


if __name__ == "__main__":
    main()
