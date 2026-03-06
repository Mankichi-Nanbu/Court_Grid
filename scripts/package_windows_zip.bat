@echo off
setlocal
cd /d "%~dp0\.."

if not exist "dist\CourtGridOverlay.exe" (
  echo dist\CourtGridOverlay.exe not found. Run scripts\build_windows_exe.bat first.
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\\CourtGridOverlay.exe' -DestinationPath 'dist\\CourtGridOverlay-win.zip' -Force"
if errorlevel 1 exit /b 1

echo Packaged: dist\CourtGridOverlay-win.zip
endlocal
