@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv" (
  echo Bitte zuerst run.bat ausfuehren ^(venv wird erstellt^).
  exit /b 1
)
call .venv\Scripts\activate.bat || exit /b 1

python -m pip install -r requirements-dev.txt || exit /b 1
python tools\make_icon.py || exit /b 1

echo.
echo Baue PiperTray als Windows-Exe ...
pyinstaller --noconfirm --clean --onedir --windowed ^
  --name PiperTray ^
  --icon resources\icon.ico ^
  --add-data "resources;resources" ^
  --collect-all piper_tts ^
  --collect-all piper_phonemize ^
  --collect-all langid ^
  --collect-all kokoro_onnx ^
  --collect-all espeakng_loader ^
  --collect-all phonemizer ^
  --hidden-import=piper_tts.download_voices ^
  src\main.py

if errorlevel 1 (
  echo Build fehlgeschlagen.
  exit /b 1
)
echo.
echo Fertig: dist\PiperTray\PiperTray.exe
echo Die Voice-Modelle werden beim ersten Start unter %%APPDATA%%\PiperTray\models
echo ueber "Einstellungen -^> Standardstimmen herunterladen" installiert.
