@echo off
setlocal
cd /d "%~dp0"
set PYTHONPATH=
set PYTHONHOME=
set PYTHONNOUSERSITE=1
if not exist ".venv-py313\Scripts\python.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1"
    if errorlevel 1 goto failed
)
".venv-py313\Scripts\python.exe" -E -s check_environment.py
if errorlevel 1 goto failed
".venv-py313\Scripts\python.exe" -E -s main.py
if errorlevel 1 goto failed
exit /b 0
:failed
pause
exit /b 1
