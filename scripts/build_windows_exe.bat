@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv" (
  python -m venv .venv
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install pyinstaller

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

pyinstaller --noconfirm --clean --windowed --onefile --name CourtGridOverlay overlay_court_app.py

if not exist "dist\CourtGridOverlay.exe" (
  echo Build failed: dist\CourtGridOverlay.exe not found
  exit /b 1
)

echo Built: dist\CourtGridOverlay.exe
endlocal
