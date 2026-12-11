@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run Install Relay.cmd first.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m relay.desktop
