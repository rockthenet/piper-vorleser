"""Voice-Katalog, Erkennung, Download und Standardbelegung."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Dict, List, Optional
from urllib.request import Request, urlopen

from paths import appdata_dir

log = logging.getLogger(__name__)

DEFAULT_VOICES: Dict[str, str] = {
    "de": "de_DE-kerstin-medium",
    "en": "en_US-kristin-medium",
}

# Alle zur Auswahl stehenden Stimmen. 'engine' entscheidet, welche Engine sie
# synthetisiert (piper = onnx-Datei, kokoro = eigenes Modellverzeichnis).
VOICE_CATALOG: Dict[str, Dict[str, str]] = {
    # ---------------------------- Deutsch (Piper) ----------------------------
    "de_DE-kerstin-medium": {
        "engine": "piper", "lang": "de", "label": "Kerstin – weiblich, ruhig (Standard)",
        "license": "MIT / CC0", "quality": "medium",
    },
    "de_DE-thorsten-medium": {
        "engine": "piper", "lang": "de", "label": "Thorsten – männlich, klar",
        "license": "MIT / CC0", "quality": "medium",
    },
    "de_DE-thorsten-high": {
        "engine": "piper", "lang": "de", "label": "Thorsten High – männlich, hochwertig",
        "license": "MIT / CC0", "quality": "high",
    },
    "de_DE-thorsten_emotional-medium": {
        "engine": "piper", "lang": "de", "label": "Thorsten Emotional – männlich, expressiv",
        "license": "MIT / CC0", "quality": "medium",
    },
    "de_DE-mls-medium": {
        "engine": "piper", "lang": "de", "label": "MLS – 236 Sprecher, viel Auswahl",
        "license": "MIT / CC BY 4.0", "quality": "medium",
    },
    "de_DE-ramona-low": {
        "engine": "piper", "lang": "de", "label": "Ramona – weiblich",
        "license": "MIT / M-AILABS BSD-artig", "quality": "low",
    },
    "de_DE-eva_k-x_low": {
        "engine": "piper", "lang": "de", "label": "Eva K – weiblich, sehr sparsam",
        "license": "MIT / M-AILABS BSD-artig", "quality": "x-low",
    },
    "de_DE-karlsson-low": {
        "engine": "piper", "lang": "de", "label": "Karlsson – männlich",
        "license": "MIT / M-AILABS BSD-artig", "quality": "low",
    },
    "de_DE-pavoque-low": {
        "engine": "piper", "lang": "de", "label": "Pavoque – männlich",
        "license": "MIT", "quality": "low",
    },
    # ---------------------------- Deutsch (Kokoro) ---------------------------
    "kokoro-df-kerstin": {
        "engine": "kokoro", "lang": "de", "label": "Kokoro Kerstin – weiblich, warm",
        "license": "Apache 2.0 / CC0", "quality": "kokoro",
        "base": "https://huggingface.co/crane-local-ai/Kokoro-82M-v1.0-German-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/df_kerstin.bin",
        "voice": "df_kerstin",
        "model": "model.onnx",
    },
    "kokoro-df-victoria": {
        "engine": "kokoro", "lang": "de", "label": "Kokoro Victoria – weiblich, synthetisch",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/Benjamin-Wegener/kokoro-german-victoria-onnx-int8/resolve/main/",
        "files": "model.int8.onnx|voices.bin|tokens.txt",
        "voice": "df_victoria",
        "model": "model.int8.onnx",
    },
    "kokoro-dm-martin": {
        "engine": "kokoro", "lang": "de", "label": "Kokoro Martin – männlich, ruhig",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/miro-dietiker/kokoro-de-martin/resolve/main/",
        "archive": "kokoro-de-martin.tar.bz2",
        "files": "model.onnx|voices.bin|tokens.txt",
        "voice": "dm_martin",
        "model": "model.onnx",
    },
    # ------------------------------ Englisch --------------------------------
    "en_US-kristin-medium": {
        "engine": "piper", "lang": "en", "label": "Kristin – weiblich (Standard)",
        "license": "MIT / Public Domain", "quality": "medium",
    },
    "en_US-amy-medium": {
        "engine": "piper", "lang": "en", "label": "Amy – weiblich",
        "license": "MIT / CC BY 4.0", "quality": "medium",
    },
    "en_US-libritts_r-medium": {
        "engine": "piper", "lang": "en", "label": "LibriTTS-R – weiblich",
        "license": "MIT / CC BY 4.0", "quality": "medium",
    },
    "en_GB-cori-medium": {
        "engine": "piper", "lang": "en", "label": "Cori – britisch, weiblich",
        "license": "MIT / Public Domain", "quality": "medium",
    },
    "en_US-lessac-medium": {
        "engine": "piper", "lang": "en", "label": "Lessac – männlich (Forschungslizenz!)",
        "license": "MIT / Blizzard research-only", "quality": "medium",
    },
    # ---------------------------- Englisch (Kokoro) --------------------------
    # Standard-Bundle Kokoro-82M v1.0 (ONNX-Export von onnx-community):
    # gleiches Format wie die DE-Finetunes oben (model.onnx + Voice-.bin),
    # wird beim ersten Laden einmalig heruntergeladen (~330 MB).
    "kokoro-af-heart": {
        "engine": "kokoro", "lang": "en", "label": "Kokoro Heart – weiblich, natürlich (US)",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/af_heart.bin",
        "voice": "af_heart", "kokoro_lang": "en-us",
        "model": "model.onnx",
    },
    "kokoro-af-bella": {
        "engine": "kokoro", "lang": "en", "label": "Kokoro Bella – weiblich, expressiv (US)",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/af_bella.bin",
        "voice": "af_bella", "kokoro_lang": "en-us",
        "model": "model.onnx",
    },
    "kokoro-am-adam": {
        "engine": "kokoro", "lang": "en", "label": "Kokoro Adam – männlich, klar (US)",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/am_adam.bin",
        "voice": "am_adam", "kokoro_lang": "en-us",
        "model": "model.onnx",
    },
    "kokoro-bf-emma": {
        "engine": "kokoro", "lang": "en", "label": "Kokoro Emma – weiblich (GB)",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/bf_emma.bin",
        "voice": "bf_emma", "kokoro_lang": "en-gb",
        "model": "model.onnx",
    },
    "kokoro-bm-george": {
        "engine": "kokoro", "lang": "en", "label": "Kokoro George – männlich (GB)",
        "license": "Apache 2.0", "quality": "kokoro",
        "base": "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/",
        "files": "onnx/model.onnx|voices/bm_george.bin",
        "voice": "bm_george", "kokoro_lang": "en-gb",
        "model": "model.onnx",
    },
}


def voice_info(name: str) -> Optional[Dict[str, str]]:
    return VOICE_CATALOG.get(name)


def voices_for(lang: str) -> List[str]:
    return [name for name, info in VOICE_CATALOG.items() if info["lang"] == lang]


def is_kokoro(name: str) -> bool:
    info = voice_info(name)
    return bool(info and info["engine"] == "kokoro")


def _download_voice_func():
    """Kompatibel zu piper_tts (>=1.9) und alter piper-API."""
    try:
        from piper_tts.download_voices import download_voice
    except ImportError:
        from piper.download_voices import download_voice  # type: ignore
    return download_voice


def kokoro_dir(directory: Path, name: str) -> Path:
    return directory / name


def kokoro_model_name(name: str) -> str:
    """Dateiname des ONNX-Modells (unterschiedlich je nach Release)."""
    info = voice_info(name) or {}
    return str(info.get("model", "model.onnx"))


def has_model(directory: Path, name: str) -> bool:
    if not name:
        return False
    if is_kokoro(name):
        # Kokoro-Modelle liegen stabil im Benutzerprofil (portable Pfade mit
        # Leerzeichen können im gefrorenen Exe Probleme machen).
        targets = (kokoro_dir(directory, name), appdata_dir() / "models" / name)
        model_name = kokoro_model_name(name)
        return any(
            (target / model_name).exists() and (target / "voices.npz").exists()
            for target in targets
        )
    return (directory / f"{name}.onnx").exists()


def list_models(directory: Path) -> List[Dict[str, object]]:
    """Gibt alle installierten Stimmen zurueck (Piper + Kokoro)."""
    result: List[Dict[str, object]] = []
    if not directory.exists():
        return result
    for name, info in VOICE_CATALOG.items():
        if not has_model(directory, name):
            continue
        if is_kokoro(name):
            size = sum(
                f.stat().st_size for f in kokoro_dir(directory, name).iterdir()
                if f.is_file()
            )
        else:
            size = (directory / f"{name}.onnx").stat().st_size
        result.append(
            {
                "name": name,
                "lang": info["lang"],
                "engine": info["engine"],
                "label": info["label"],
                "size_mb": round(size / (1024 * 1024), 1),
            }
        )
    return result


def _download_file(url: str, target: Path, on_status: Callable[[str], None]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": "PiperTray-VoiceDownload"})
    with urlopen(request, timeout=180) as response:
        total = int(response.headers.get("Content-Length", 0))
        done = 0
        with open(target, "wb") as handle:
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                if total:
                    on_status(
                        f"{target.name}: {int(done / total * 100)} %"
                    )


def _download_kokoro(
    name: str, directory: Path, on_status: Callable[[str], None]
) -> str:
    import json
    import tarfile

    import numpy as np

    info = VOICE_CATALOG[name]
    # Immer ins Benutzerprofil: portable Pfade mit Leerzeichen können im
    # gefrorenen Exe beim Laden des ONNX-Modells Ärger machen.
    target = appdata_dir() / "models" / name
    target.mkdir(parents=True, exist_ok=True)
    wanted = {Path(item).name for item in info["files"].split("|")}

    archive_name = info.get("archive")
    if archive_name:
        archive_path = target / archive_name
        if not archive_path.exists() or archive_path.stat().st_size < 1024:
            _download_file(info["base"] + archive_name, archive_path, on_status)
        on_status(f"{name} wird entpackt …")
        with tarfile.open(archive_path, "r:bz2") as archive:
            for member in archive.getmembers():
                if Path(member.name).name in wanted and member.isfile():
                    member.name = Path(member.name).name
                    archive.extract(member, target, filter="data")
        archive_path.unlink(missing_ok=True)
    else:
        for relative in info["files"].split("|"):
            destination = target / Path(relative).name
            # 0-Byte-Dateien abgebrochener Downloads nicht als fertig ansehen.
            if not destination.exists() or destination.stat().st_size < 1024:
                _download_file(info["base"] + relative, destination, on_status)

    voice_file = next(
        (candidate for candidate in
         (target / f"{info['voice']}.bin", target / "voices.bin")
         if candidate.exists()),
        None,
    )
    if voice_file is None:
        raise FileNotFoundError(f"Keine Voice-Datei für {name} gefunden")

    npz_path = target / "voices.npz"
    if not npz_path.exists() or npz_path.stat().st_size < 1024:
        raw = np.fromfile(voice_file, dtype=np.float32)
        # Style-Packs sind [510, 1, 256] bzw. [510, 256]; kokoro-onnx
        # indiziert die erste Dimension und braucht dadurch [1, 256] pro Zeile.
        raw = raw.reshape(-1, 1, 256)
        np.savez(npz_path, **{info["voice"]: raw})

    tokens_file = target / "tokens.txt"
    vocab_path = target / "vocab.json"
    if tokens_file.exists() and not vocab_path.exists():
        vocab: dict[str, int] = {}
        for line in tokens_file.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                try:
                    vocab[parts[0]] = int(parts[1])
                except ValueError:
                    continue
        if vocab:
            vocab_path.write_text(
                json.dumps({"vocab": vocab}, ensure_ascii=False), encoding="utf-8"
            )
    on_status(f"{name} bereit")
    return name


def download_voice(
    name: str,
    directory: Path,
    on_status: Callable[[str], None] | None = None,
) -> str:
    """Laedt eine Stimme herunter und gibt ihren (evtl. korrigierten) Namen zurueck."""
    status = on_status or (lambda _text: None)
    directory.mkdir(parents=True, exist_ok=True)
    if is_kokoro(name):
        return _download_kokoro(name, directory, status)
    status(f"Lade {name} …")
    func = _download_voice_func()
    current = func(name, directory)
    status(f"{current} bereit")
    return current


def download_defaults(
    directory: Path, on_status: Callable[[str], None] | None = None
) -> List[str]:
    """Laedt DE- und EN-Standardstimme (idempotent)."""
    downloaded: List[str] = []
    for name in DEFAULT_VOICES.values():
        if has_model(directory, name):
            if on_status:
                on_status(f"{name} ist bereits vorhanden")
            downloaded.append(name)
            continue
        try:
            downloaded.append(download_voice(name, directory, on_status))
        except Exception as exc:
            log.exception("Download von %s fehlgeschlagen", name)
            if on_status:
                on_status(f"Download {name} fehlgeschlagen: {exc}")
    return downloaded
