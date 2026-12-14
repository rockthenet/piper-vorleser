# Quellen, Referenzen und Lizenzen

Dieses Projekt ist vollständig Open Source. Hier steht alles, woher Code,
Modelle, Icons und Ideen kommen – und unter welchen Lizenzen sie stehen.

Dieses Projekt selbst steht unter **GPL-3.0-or-later** (siehe `LICENSE`).
Der Grund: Die TTS-Engine `piper-tts` ist GPL-3.0-or-later; damit das Gesamtwerk
legal verteilt werden kann, nutzt dieses Repo dieselbe Lizenz.

## Laufzeit-Abhängigkeiten

| Paket | Version | Lizenz | Quelle |
|---|---|---|---|
| piper-tts | 1.9.0 | GPL-3.0-or-later | https://github.com/OHF-Voice/piper1-gpl |
| pystray | 0.19.5 | LGPL-3.0 | https://github.com/moses-palmer/pystray |
| pynput | 1.8.2 | LGPL-3.0 | https://github.com/moses-palmer/pynput |
| Pillow | 13.0.0 | HPND (MIT-ähnlich) | https://python-pillow.org |
| pyperclip | 1.11.0 | BSD-3-Clause | https://github.com/asweigart/pyperclip |
| langid | 1.1.6 | BSD | https://github.com/saffsd/langid.py |
| onnxruntime | 1.32.0 | MIT | https://github.com/microsoft/onnxruntime |
| numpy | 2.5.5 | BSD-3-Clause | https://numpy.org |

## Build-Zeit

| Paket | Version | Lizenz | Quelle |
|---|---|---|---|
| PyInstaller | 6.22.3 | GPL-2.0-or-later mit Special Exception für erzeugte Programme | https://pyinstaller.org |

Die PyInstaller-Sondererlaubnis erlaubt es, die mit PyInstaller erzeugte `.exe`
auch unter einer anderen Lizenz zu verteilen. Wir verwenden hier trotzdem GPLv3
wegen `piper-tts`.

## Voice-Modelle

Die Modelle werden nicht ins Git-Repo eingecheckt (je ~63 MB), sondern beim
Paketieren in den Komplett-Ordner kopiert bzw. über das Einstellungsfenster
heruntergeladen. Quelle: https://huggingface.co/rhasspy/piper-voices
(Repository-Lizenz: MIT).

| Voice | Modelllizenz | Trainingsdaten | Quelle |
|---|---|---|---|
| `de_DE-kerstin-medium` (Standard) | MIT | OHF-Voice/voice-datasets, **CC0**; finetuned vom Hi-Fi-TTS-92-Basismodell (Cori Samuel, **CC BY 4.0**) | https://huggingface.co/rhasspy/piper-voices/blob/main/de/de_DE/kerstin/medium/MODEL_CARD |
| `de_DE-thorsten-medium` (alternativ) | MIT | Thorsten-Voice, **CC0** | https://huggingface.co/rhasspy/piper-voices/blob/main/de/de_DE/thorsten/medium/MODEL_CARD |
| `en_US-kristin-medium` | MIT | LibriVox, **Public Domain** | https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/kristin/medium/MODEL_CARD |

Zusaetzlich auswaehlbar (Piper): `de_DE-thorsten-high`, `de_DE-thorsten_emotional-medium`,
`de_DE-mls-medium` (CC BY 4.0, 236 Sprecher), `de_DE-ramona-low`, `de_DE-eva_k-x_low`,
`de_DE-karlsson-low`, `de_DE-pavoque-low`, `en_US-amy-medium`,
`en_US-libritts_r-medium`, `en_GB-cori-medium`, `en_US-lessac-medium`
(letzteres mit research-only Trainingsdaten – nur zur Vollstaendigkeit gelistet).

### Kokoro-82M (optionale zweite Engine)

| Voice | Lizenz | Quelle |
|---|---|---|
| `kokoro-df-kerstin` | Apache 2.0 / CC0 | https://huggingface.co/crane-local-ai/Kokoro-82M-v1.0-German-ONNX |
| `kokoro-df-victoria` | Apache 2.0 (synthetische Sprecherin) | https://huggingface.co/Benjamin-Wegener/kokoro-german-victoria-onnx-int8 (Basis: https://huggingface.co/kikiri-tts/kikiri-german-victoria) |
| `kokoro-dm-martin` | Apache 2.0 (synthetischer Sprecher) | https://huggingface.co/miro-dietiker/kokoro-de-martin (Basis: https://huggingface.co/kikiri-tts/kikiri-german-martin) |
| `kokoro-af-heart`, `kokoro-af-bella`, `kokoro-am-adam`, `kokoro-bf-emma`, `kokoro-bm-george` | Apache 2.0 | https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX (ONNX-Export des Kokoro-82M-Basismodells, Einzelstimmen als `.bin`) |
| Kokoro-Basismodell | Apache 2.0 | https://huggingface.co/hexgrad/Kokoro-82M |
| Trainings-Rezept `kikiri-tts` | Apache 2.0 | https://github.com/semidark/kokoro-deutsch |

`kokoro-onnx` (Apache 2.0 / MIT): https://github.com/thewh1teagle/kokoro-onnx

**Hinweis:** Die zuerst verwendete englische Stimme `en_US-lessac-medium` hat
ein MIT-modellifiziertes Modell, basiert aber auf dem Blizzard-2013-Datensatz
mit einer **reinen Forschungs Lizenz** (CSTR/University of Edinburgh). Sie wurde
deshalb bewusst durch `en_US-kristin-medium` ersetzt, damit die öffentliche
Distribution lizenzrechtlich sauber ist.
Quelle: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html

## Eingebettete Komponenten in der Exe

`piper_phonemize` bringt eSpeak NG mit (GPL-3.0):
https://github.com/espeak-ng/espeak-ng

## Icons

Die beiden SVGs in `resources/` (weiße Sprechblase, oranges Sende-Symbol) wurden
vom Nutzer bereitgestellt und liegen im Lucide-Icon-Stil (ISC-Lizenz):
https://lucide.dev/license

## Ideen und Vorbilder

- **cjpais/Handy** – https://github.com/cjpais/Handy – diente ausschließlich als
  UX-Vorbild für das schlanke Tray-Verhalten und die Overlay-Pille. Es wurde
  **kein Code** daraus übernommen. Die Tastenlogik ist bewusst anders (kein
  Push-to-Talk).
- **OHF-Voice/piper1-gpl** – https://github.com/OHF-Voice/piper1-gpl – TTS-Engine.
- **OpenCode** – https://github.com/opencode-ai/opencode – Entwicklungsumgebung.

## Agentische Erstellung (Transparenz)

Dieses Projekt wurde agentisch programmiert:

- **Modell:** Hy4 Flash (Tencent, via OpenRouter)
- **Harness / IDE:** OpenCode

Der komplette Quellverlauf ist in den Git-Commits dieses Repositories
nachvollziehbar. Es gibt keine versteckten generierten Binärdateien im Repo;
`release/`, `dist/`, `build/` und `.venv/` sind per `.gitignore` ausgeschlossen.
