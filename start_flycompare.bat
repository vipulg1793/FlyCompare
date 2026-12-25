@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found. Run install_windows.bat first.
    pause
    exit /b 1
)

echo Starting FlyCompare on http://127.0.0.1:8000/ ...
start "" http://127.0.0.1:8000/
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
pause
