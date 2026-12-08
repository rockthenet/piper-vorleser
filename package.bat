@echo off
setlocal
cd /d "%~dp0"

echo === 0/3: Laufende PiperTray-Instanz beenden ===
taskkill /IM PiperTray.exe /F >nul 2>&1
if not errorlevel 1 ping -n 3 127.0.0.1 >nul 2>&1

echo === 1/3: Exe bauen ===
call build.bat || exit /b 1

set "RELEASE=%~dp0release\PiperTray"
echo.
echo === 2/3: Komplett-Ordner erstellen: %RELEASE% ===
if exist "%RELEASE%" rmdir /s /q "%RELEASE%"
mkdir "%RELEASE%" || exit /b 1
xcopy /E /I /Y /Q "dist\PiperTray\*" "%RELEASE%\" || exit /b 1

echo.
echo === 3/3: Voice-Modelle und Anleitung hineinkopieren ===
mkdir "%RELEASE%\models" || exit /b 1
xcopy /Y /Q "%APPDATA%\PiperTray\models\*.onnx*" "%RELEASE%\models\" || exit /b 1
copy /Y README.md "%RELEASE%\README.txt" >nul

> "%RELEASE%\START.bat" echo @echo off
>> "%RELEASE%\START.bat" echo start "" "%%~dp0PiperTray.exe"

echo.
echo ============================================================
echo FERTIG! Starten durch Doppelklick auf:
echo   %RELEASE%\PiperTray.exe
echo (oder START.bat)
echo.
echo Der Ordner ist komplett portable und kann kopiert/geteilt werden.
echo ============================================================
