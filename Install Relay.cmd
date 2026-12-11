@echo off
setlocal
cd /d "%~dp0"
echo Setting up Relay. Python 3.10 or newer and Git are required.
py -3 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install .
if errorlevel 1 goto failed
echo.
echo Relay is ready. Double-click Launch Relay.cmd to open it.
pause
exit /b 0
:failed
echo Setup failed. Check that Python, Git, and internet access are available.
pause
exit /b 1
