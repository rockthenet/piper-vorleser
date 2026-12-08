"""Zentrale Pfade und Konstanten fuer Piper Vorleser."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_ID = "PiperTray"
APP_NAME = "Piper Vorleser"
RUN_KEY = "PiperTray"


def is_frozen() -> bool:
    """True, wenn das Programm als PyInstaller-Exe laeuft."""
    return bool(getattr(sys, "frozen", False))


def appdata_dir() -> Path:
    """Benutzerdatenverzeichnis (%APPDATA%\\PiperTray)."""
    base = os.environ.get("APPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Roaming")
    path = Path(base) / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    """Ort der .onnx-Modelle.

    Reihenfolge:
    1. Umgebungsvariable PIPER_TRAY_MODELS
    2. Ein 'models'-Ordner direkt neben der Exe (portable Komplett-Installation)
    3. %APPDATA%\\PiperTray\\models (Standard, wird beim Download angelegt)
    """
    override = os.environ.get("PIPER_TRAY_MODELS")
    if override:
        path = Path(override).expanduser()
    elif is_frozen():
        portable = Path(sys.executable).resolve().parent / "models"
        path = portable if portable.exists() else appdata_dir() / "models"
    else:
        path = appdata_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return appdata_dir() / "config.json"


def log_path() -> Path:
    return appdata_dir() / "app.log"


def resource_path(name: str) -> Path:
    """Pfad zu gebuendelten Ressourcen (Icon etc.)."""
    if is_frozen():
        root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        root = Path(__file__).resolve().parent.parent
    return root / "resources" / name
