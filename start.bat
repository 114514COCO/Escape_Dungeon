@echo off
rem ASCII only on purpose: cmd.exe reads .bat files in the system code page (e.g. cp950),
rem so non-ASCII text here can break the script on some Windows PCs.
setlocal
cd /d "%~dp0"
title Escape the Dungeon

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [ERROR] Python 3 was not found.
  echo         Install Python 3.9 or newer from https://www.python.org/downloads/
  echo         and tick "Add python.exe to PATH" in the installer, then run this file again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment ^(first run only^)...
  %PY% -m venv .venv
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    exit /b 1
  )
)
set "VPY=%~dp0.venv\Scripts\python.exe"

echo Installing packages ^(first run only^)...
"%VPY%" -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo [WARN] Installing requirements.txt failed, trying Flask only ^(gunicorn is not needed on Windows^)...
  "%VPY%" -m pip install -q Flask
  if errorlevel 1 (
    echo [ERROR] pip could not install Flask. Check your internet connection / proxy.
    pause
    exit /b 1
  )
)

echo.
echo Starting the game. A browser window will open automatically.
echo If it does not, read the "Open in Chrome:" line printed below.
echo Close this window to stop the game.
echo.
set "ESCAPE_OPEN_BROWSER=1"
"%VPY%" app.py
echo.
echo The server has stopped. See the message above for the reason.
pause
