"""Gibt die Lizenzmetadaten aller relevanten Abhaengigkeiten aus."""

from importlib.metadata import distributions

NAMES = [
    "piper-tts", "pystray", "Pillow", "pynput", "pyperclip", "langid",
    "onnxruntime", "numpy", "scipy", "uiautomation", "comtypes", "pyinstaller",
]


def main() -> None:
    installed = {}
    for dist in distributions():
        installed[dist.metadata["Name"].lower()] = dist
    for name in NAMES:
        dist = installed.get(name.lower())
        if dist is None:
            print(f"{name}: NICHT INSTALLIERT")
            continue
        license_text = dist.metadata.get("License") or "-"
        classifiers = [
            c for c in dist.metadata.get_all("Classifier", [])
            if "License" in c
        ]
        print(f"{name} {dist.version} | {license_text} | {classifiers}")


if __name__ == "__main__":
    main()
