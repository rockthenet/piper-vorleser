# Piper Vorleser

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

Ein schlankes Windows-Tray-Tool nach dem Vorbild von [Handy](https://github.com/cjpais/Handy) – nur umgekehrt: **Text-zu-Sprache statt Sprache-zu-Text**.

> **Transparenz:** Dieses Projekt wurde agentisch mit **Hy4 Flash** in **OpenCode** programmiert. Alle Quellen, Referenzen und Lizenzen stehen in [THIRD_PARTY.md](THIRD_PARTY.md). Das Projekt selbst ist unter **GPL-3.0-or-later** lizenziert.

Markierten Text kopieren, Hotkey drücken, Stimme geht los. Kein Fenster, kein Browser, alles lokal. Die Sprachausgabe kommt von [Piper](https://github.com/OHF-Voice/piper1-gpl), zwei Stimmen (DE + EN) bleiben dauerhaft im RAM – deshalb gibt es beim Vorlesen keine Ladezeit.

**Streaming bei langen Texten:** Der Text wird in Satz-Chunks geschnitten (~240 Zeichen). Abgespielt wird, sobald der erste Chunk synthetisiert ist – die folgenden Chunks produziert Piper parallel zur Wiedergabe nach (Producer/Consumer-Pipeline, `src/streaming.py`). Die Stimme setzt also nach ~1–2 s ein, statt erst nach der Synthese des kompletten Textes. Stopp geht jederzeit, auch mitten im Text.

**Code-Switching DE/EN:** Die Sprache wird pro Satz erkannt, nicht mehr für den ganzen Text. Gepackt wird nur innerhalb einer Sprache – ein englischer Satz in einem deutschen Text wird mit der EN-Stimme gelesen (und umgekehrt), kurze Einsprengsel erben die Umgebungs-Sprache. Für Anglizismen in deutschen Sätzen gibt es ein kleines Aussprache-Lexikon (`src/pronunciation.py`, z. B. „Deadline“ → „Dedlein“, „Upgrade“ → „Appgreid“), das die englische Aussprache mit der deutschen Stimme nachbildet. Bei `language_mode=de/en` bleibt alles bei einer Sprache.

**Technik-Tokens sprechbar machen:** Code-lastige Texte (OpenCode-/Chat-Output) enthalten Funktionsnamen, Domains und Kürzel, die sonst als Wortbrei gelesen werden. Vor der Synthese werden sie zerlegt (`src/spoken_text.py`): `tools.wmtk.shop` → „Tools Punkt W M T K Punkt Shop“, `ai_openrouter_reference_bytes()` → einzeln gesprochene Wortteile, `URL`/`PNG`/`HTTP` → buchstabiert, `*` → „Stern“, `…` → „und so weiter“. Normale Prosa und Datumsangaben bleiben unberührt.

> Aktuell Windows-only (wegen Tray-Hotkeys und `winsound`). Die Architektur ist so gebaut, dass spaeter eine echte Windows-GUI / ein Bedienfeld ergaenzt werden kann; das Einstellungsfenster ist bereits ein erster Schritt.

## Schnellstart – welche Datei starten?

Fertig installiert liegt alles in einem Ordner:

```
release\PiperTray\PiperTray.exe   <-- diese Datei doppelklicken
```

Alternativ `release\PiperTray\START.bat`. Der Ordner enthaelt zusaetzlich
`_internal\` (Python/Piper-Laufzeit) und `models\` (beide Stimmen). Er ist
portable: einfach den ganzen Ordner kopieren, auch auf einen anderen PC.

Den Komplett-Ordner erzeugt man mit:

```bat
package.bat
```

Das baut die Exe neu und kopiert Laufzeit, Modelle und Anleitung nach
`release\PiperTray\`.

Das Tray-Icon ist weiss (Sprechblase). Sobald Synthese/Wiedergabe laeuft,
wechselt es auf das orange Sende-Icon.

## Bedienung

| Aktion | Wirkung |
|---|---|
| Text markieren + `Alt+R` | liest den markierten Text vor, Sprache wird automatisch erkannt |
| `Alt+R` erneut druecken | stoppt die Wiedergabe sofort |
| `Alt+Q` | stoppt jederzeit |
| Tray-Icon anklicken | toggle Vorlesen/Stopp |
| Tray-Icon rechtsklick | Einstellungen, Status, Autostart, Beenden |

Wichtig: Es wird **nur kurz gedrueckt**, nicht gehalten (kein Push-to-Talk).
Der Vorlese-Hotkey loest beim Loslassen der Tastenkombination aus. Das ist
notwendig, weil sonst beim simulierten `Strg+C` noch `Alt` anliegen wuerde und
beim Zielprogramm `Alt+Strg+C` statt `Strg+C` ankäme. Der Stopp-Hotkey feuert
sofort beim Druecken.

Waehrend des Vorlesens erscheint eine kleine **Handy-artige Pille oben mittig**: heller Hintergrund, sechs pulsierende **grüne** Punkte (eigene Farbwelt, bewusst nicht Handy-Pink) und ein runder ×-Button zum sofortigen Stoppen. Das Overlay wird mit 4x-Auflösung gerendert und antialiasiert heruntergerechnet, damit die Ränder sauber sind. Daneben stehen Sprache, Geschwindigkeit und Lautstärke (z. B. `Vorlesen · DE · 1.16x · 130%`).

- Beim Vorbereiten laufen die Punkte schneller und der Text zeigt „Bereite vor …“
- Sobald die Stimme einsetzt, wechselt die Anzeige auf „Vorlesen · DE/EN“

Die Pille laesst sich in den Einstellungen dauerhaft abschalten; die Wahl wird sofort gespeichert. Genau wie Sprechgeschwindigkeit und Lautstärke – beide Slider merken sich ihren Wert automatisch (mit kurzer Verzoegerung). Die Zwischenablage wird nach dem Kopieren wiederhergestellt.

Falls der Tastaturfokus nicht bei der Markierung liegt (z. B. OpenCode: Output markieren, Fokus bleibt im Input-Feld), probiert das Tool nacheinander `Strg+C`, `Strg+Shift+C` und `Strg+Einfg`, bis die Zwischenablage wirklich den markierten Text enthaelt.

## Installation (Entwicklung)

```bat
run.bat
```

Das Skript erstellt `.venv`, installiert `requirements.txt`, erzeugt das Icon und startet `src/main.py`. Beim ersten Start sind noch keine Stimmen vorhanden:

1. Tray-Icon rechtsklick → **Einstellungen …**
2. **Standardstimmen herunterladen** klicken (ca. 60–120 MB, once)
3. Speichern

Danach werden beide Modelle beim Start in den RAM geladen. Der Pfad ist
`%APPDATA%\PiperTray\models`. Ueberschreibbar mit der Umgebungsvariable
`PIPER_TRAY_MODELS`.

Manuell geht das auch:

```bat
.venv\Scripts\python.exe -m piper_tts.download_voices de_DE-kerstin-medium en_US-kristin-medium --download-dir "%APPDATA%\PiperTray\models"
```

## Einstellungen

In `%APPDATA%\PiperTray\config.json` (oder ueber das Fenster):

| Feld | Default | Bedeutung |
|---|---|---|
| `hotkey` | `alt+r` | Vorlesen / Stopp (Toggle) |
| `stop_hotkey` | `alt+q` | reiner Stopp-Hotkey |
| `language_mode` | `auto` | `auto`, `de` oder `en` |
| `voice_de` / `voice_en` | `de_DE-kerstin-medium` / `en_US-kristin-medium` | Piper-Voice-Name (DE = ruhige Frauenstimme) |
| `volume` | `1.0` | Ausgabelautstärke 0.5–2.0 (über 1 kann clippen) |
| `speed` | `1.0` | 0.5 = langsam, 2.0 = schnell; intern `length_scale = 1/speed` |
| `autostart` | `false` | Registry-Eintrag unter `HKCU\...\Run` |
| `show_overlay` | `true` | Pille waehrend der Wiedergabe |
| `clipboard_delay` | `0.15` | Wartezeit nach dem simulierten Strg+C |
| `max_chars` | `20000` | Maximale Zeichen pro Aufruf (darüber wird abgeschnitten) – dank Streaming auch bei langen Texten sofort startklar, RAM bleibt klein |

Die beiden Hotkey-Felder im Einstellungsfenster muss man nicht mehr von Hand
tippen: **ins Feld klicken, gewünschte Tastenkombination drücken** – das Tool
erkennt sie automatisch. `Esc` bricht die Aufnahme ab. Danach auf **Speichern** klicken.

### Stimmen auswählen
Die Dropdowns listen **alle verfügbaren Stimmen** – Piper (DE: Kerstin, Thorsten,
Thorsten High/Emotional, MLS mit 236 Sprechern, Ramona, Eva K, Karlsson, Pavoque;
EN: Kristin, Amy, LibriTTS-R, Cori, Lessac) und optional Kokoro (DE: Kerstin, Victoria,
Martin; EN: Heart, Bella, Adam, Emma, George). Jede Stimme lässt sich über den **laden**-Button neben dem Feld einzeln
herunterladen; Piper-Modelle liegen als `.onnx`, Kokoro-Modelle in einem eigenen
Unterordner. Die Auswahl wird beim Speichern übernommen und beim nächsten Start
geladen.

> **Empfehlung Office-Laptop:** Kokoro für DE und EN wählen — klingt
> deutlich natürlicher als Piper, und die Kokoro-Synthese ist auf max.
> 4 CPU-Threads gedeckelt (mindestens ein Kern bleibt frei), sodass
> Office-Apps nebenbei nicht ausgebremst werden. Der erste Kokoro-Ladepunkt
> zieht einmalig ~330 MB Modell herunter.

> Hinweis: `en_US-lessac-medium` ist nur der Vollständigkeit halber gelistet und
> hat eine reine Forschungs lizenz im Trainingsdatensatz – für öffentliche
> Distribution nicht empfohlen.

### Auto-Update
Im Einstellungsfenster gibt es einen Button **Nach Update suchen**. Er fragt die
GitHub-Releases ab. Ist eine neuere Version vorhanden, kannst du den Download
bestätigen; das Tool lädt das aktuelle ZIP, entpackt es, beendet sich und startet
sich über ein kleines Update-Batch automatisch neu.

Hotkey-Schreibweise: `alt+r`, `ctrl+shift+r`, `f9`, `esc`. Der Hotkey wird
ueber die Windows-API `RegisterHotKey` **systemweit** registriert. Das bedeutet:
Das Betriebssystem fängt ihn ab, bevor ihn die aktive Anwendung sieht. Selbst
wenn OpenCode `Alt+R` intern anders verwenden wuerde, geht die Markierung
dadurch nicht verloren. Falls die Registrierung scheitert (Hotkey von einem
anderen Programm belegt), greift automatisch der pynput-Fallback.

Vorlesen loest beim **Loslassen** der Kombination aus, Stopp beim Druecken.
Der zweite Druck auf den Primaer-Hotkey stoppt.

## Exe bauen

```bat
build.bat
```

Ergebnis: `dist\PiperTray\PiperTray.exe` (onedir, `--windowed`, keine Konsole).
Die Voice-Dateien liegen bewusst *nicht* in der Exe, sondern im Benutzerprofil –
so bleibt das Paket klein und Modelle koennen einzeln aktualisiert werden.

Log bei Problemen: `%APPDATA%\PiperTray\app.log`.

### Release veroeffentlichen (GitHub Actions)

Ein Tag-Push auf `vX.YZ` (passend zu `VERSION` in `src/version.py`) startet
`.github/workflows/release-windows.yml`: Der Windows-Runner baut die Exe
(wie oben), stellt einen Release-Ordner mit den Standardstimmen
(Kerstin/Kristin) zusammen und haengt `PiperTray-vX.YZ.zip` (Exe an der
ZIP-Wurzel) ans GitHub-Release. Der In-App-Updater findet das Asset dort
automatisch. Manuell bauen geht weiterhin mit `build.bat`/`package.bat`.

## Aufbau

```
src/
  main.py        Einstieg, Logging, Tray-Loop
  app.py         Controller / Zustandsmaschine (Toggle, Stopp, Einstellungen)
  hotkeys.py     pynput, Hotkey-Parsing, Ausloesen beim Loslassen (Modifier frei)
  selection.py   Zwischenablage-Sentinel + simuliertes Strg+C
  language.py    langid + DE/EN-Heuristik als Fallback
  tts_engine.py  PiperVoice + SynthesisConfig, zwei Modelle im RAM
  streaming.py   Satz-Chunks (~240 Zeichen) mit Sprache pro Segment
                 (DE/EN-Code-Switching) + Producer/Consumer-Pipeline
                 (synthetisieren und abspielen laufen parallel, Abbruch-Token)
  pronunciation.py Anglizismen-Lexikon fuer deutsche Saetze (Deadline -> Dedlein …)
  spoken_text.py   Technik-Tokens sprechbar machen (Domains, snake_case,
                 Kürzel buchstabieren, Symbole benennen)
  audio.py       winsound synchron pro Chunk (blockiert bis Chunk-Ende),
                 Stopp jederzeit via SND_PURGE aus anderem Thread
  gui.py         Tk in einem Thread: Overlay-Pille, Toast, Einstellungen
  tray_app.py    pystray-Icon und Menue
  config.py      JSON-Einstellungen
  models.py      Voice-Erkennung und Download
  autostart.py   Registry
  paths.py       Pfade / Frozen-Erkennung
```

Tests (ohne pytest):

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Nach dem Build gibt es ausserdem einen echten End-to-End-Test der Exe. Er
startet das Programm, simuliert eine markierte Auswahl, sendet `Alt+R` und
`Alt+Q` und wertet das Log aus (dabei werden global Tastatureingaben
simuliert – also nicht während anderer Arbeit starten):

```bat
.venv\Scripts\python.exe tools\smoke_test.py
```

## Bekannte Grenzen

- Sehr kurze Auswahl (unter ~8 Zeichen) wird per Heuristik eingeordnet; bei Bedarf `language_mode` feststellen.
- Pro Chunk gibt es einen kurzen `winsound`-Stopp/Start; an Satz-Chunk-Grenzen (≈15 s) kann eine winzige Pause entstehen. Bewusst in Kauf genommen – dafür startet auch ein 20.000-Zeichen-Text nach dem ersten Chunk statt nach der Gesamtsynthese. (Früher: eine Gesamt-WAV + Timer-Schätzung des Endes.)
- Hotkeys funktionieren in Programmen mit Administratorrechten nur, wenn auch dieses Tool als Admin startet.
- Die Wiedergabe wird bei jedem neuen Vorlesen ersetzt (keine Warteschlange).
