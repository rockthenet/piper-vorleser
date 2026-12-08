"""Zeigt die Overlay-Pille kurz und speichert einen Screenshot (Develop)."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import tkinter as tk
from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from gui import _Pill  # noqa: E402


def main() -> None:
    root = tk.Tk()
    root.withdraw()
    pill = _Pill(root, lambda: None)
    pill.show("Vorlesen · DE · 1.25x")

    def capture() -> None:
        path = Path(tempfile.gettempdir()) / "piper_pill_preview.png"
        ImageGrab.grab(bbox=(0, 0, 900, 150)).save(path)
        print(path)
        pill.hide()
        root.destroy()

    root.after(700, capture)
    root.mainloop()


if __name__ == "__main__":
    main()
