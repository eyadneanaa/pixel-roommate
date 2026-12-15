@echo off
rem Builds dist\PixelRoommate.exe (single file, no console window).
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment ^(winsdk needs Python 3.12 or older^)...
    py -3.12 -m venv .venv 2>nul || py -3.11 -m venv .venv 2>nul || py -3.10 -m venv .venv || goto :fail
)
set PY=.venv\Scripts\python.exe

%PY% -m pip install --upgrade -r requirements.txt || goto :fail
%PY% pixel_roommate.py --export-icon icon.ico || goto :fail
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name PixelRoommate --icon icon.ico ^
    --hidden-import winsdk.windows.media.control ^
    --hidden-import pycaw.pycaw ^
    pixel_roommate.py || goto :fail

echo.
echo Done: dist\PixelRoommate.exe
echo (config.json is created next to the exe on first run)
exit /b 0

:fail
echo Build failed.
exit /b 1
