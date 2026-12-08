@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv" (
  echo Erstelle virtuelle Umgebung ...
  python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat || exit /b 1
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || exit /b 1
python tools\make_icon.py
echo.
echo Starte Piper Vorleser ... (Tray-Icon unten rechts)
python src\main.py %*
