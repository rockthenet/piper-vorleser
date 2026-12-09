"""Update-Pruefung und Installation ueber GitHub Releases."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Callable, Optional
from urllib.request import Request, urlopen

from paths import is_frozen
from version import VERSION

REPO = "rockthenet/piper-vorleser"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"


def version_tuple(value: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", value.lstrip("v"))
    return tuple(int(part) for part in parts) or (0,)


def install_dir() -> Optional[Path]:
    if not is_frozen():
        return None
    return Path(sys.executable).resolve().parent


def latest_release() -> dict:
    request = Request(API_URL, headers={"User-Agent": "PiperTray-Updater"})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def update_available(release: dict) -> bool:
    tag = str(release.get("tag_name", ""))
    return bool(tag) and version_tuple(tag) > version_tuple(VERSION)


def release_asset(release: dict) -> Optional[dict]:
    for asset in release.get("assets", []):
        name = str(asset.get("name", ""))
        if name.lower().endswith(".zip") and "pipertray" in name.lower():
            return asset
    return None


def download_zip(url: str, target: Path, on_status: Callable[[str], None]) -> None:
    on_status("Update wird heruntergeladen …")
    request = Request(url, headers={"User-Agent": "PiperTray-Updater"})
    with urlopen(request, timeout=120) as response:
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
                        f"Update: {int(done / total * 100)} % heruntergeladen"
                    )
    on_status("Download abgeschlossen.")


def prepare_update(release: dict, on_status: Callable[[str], None]) -> Path:
    """Laedt das Release, entpackt es und schreibt ein Update-Batch. Gibt den Pfad zum Batch zurueck."""
    target_dir = install_dir()
    if target_dir is None:
        raise RuntimeError("Update ist nur in der installierten Exe moeglich")

    asset = release_asset(release)
    if asset is None:
        raise RuntimeError("Kein ZIP-Asset im Release gefunden")

    temp_root = Path(tempfile.gettempdir())
    zip_path = temp_root / "piper_tray_update.zip"
    new_dir = temp_root / "piper_tray_update_new"
    if new_dir.exists():
        shutil.rmtree(new_dir, ignore_errors=True)
    new_dir.mkdir(parents=True, exist_ok=True)

    download_zip(asset["browser_download_url"], zip_path, on_status)
    on_status("Update wird entpackt …")
    with zipfile.ZipFile(zip_path, "r") as archive:
        archive.extractall(new_dir)

    if not (new_dir / "PiperTray.exe").exists():
        raise RuntimeError("Update-Archiv enthaelt keine PiperTray.exe")

    bat = temp_root / "piper_tray_update.bat"
    bat.write_text(
        "@echo off\n"
        f'set "OLD={target_dir}"\n'
        f'set "NEW={new_dir}"\n'
        ":wait\n"
        'tasklist /FI "IMAGENAME eq PiperTray.exe" | find /I "PiperTray.exe" >nul\n'
        "if not errorlevel 1 (\n"
        "  ping -n 2 127.0.0.1 >nul\n"
        "  goto wait\n"
        ")\n"
        'rmdir /s /q "%OLD%"\n'
        'move /y "%NEW%" "%OLD%"\n'
        'start "" "%OLD%\\PiperTray.exe"\n'
        'del "%~f0"\n',
        encoding="utf-8",
    )
    on_status("Update bereit. Die Anwendung wird jetzt neu gestartet.")
    return bat
