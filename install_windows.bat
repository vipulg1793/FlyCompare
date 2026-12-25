@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   FlyCompare - Windows Installation Script
echo ============================================

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not found in PATH. Please install Python 3.12+ first.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Creating virtual environment in .venv...
    python -m venv .venv
)

echo Upgrading pip and installing dependencies...
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

if not exist ".env" (
    echo Creating .env from .env.example...
    copy .env.example .env >nul
)

echo Running Django migrations...
python manage.py makemigrations
python manage.py migrate

echo Seeding reference airports...
python manage.py seed_airports

echo.
echo [DONE] Installation complete!
echo Edit .env to configure your PostgreSQL credentials and live API keys (IGNAV_API_KEY, KTEMIA_API_KEY, AVIATIONSTACK_API_KEY).
echo Run start_flycompare.bat to launch the website.
pause
