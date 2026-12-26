@echo off
REM ONE-TIME install on the office PC. Safe to run again.
cd /d %~dp0..
where python >nul 2>nul || (echo Python not found. Install Python 3.12 from python.org, tick "Add to PATH". & pause & exit /b 1)
if not exist .venv (
  echo Creating .venv ...
  python -m venv .venv || (echo Could not create .venv & pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt || (echo pip install FAILED & pause & exit /b 1)
.venv\Scripts\python.exe -m playwright install chromium
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo Created .env from .env.example - open it in Notepad and fill it in.
)
echo.
echo Install done. Next: fill in .env, then run windows\check_all.bat
pause
