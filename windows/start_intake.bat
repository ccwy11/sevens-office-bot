@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
.venv\Scripts\python.exe -m operations.preflight --production || exit /b 1
if not exist intake\logs mkdir intake\logs
if exist intake\STOP del intake\STOP
:again
.venv\Scripts\python.exe -u intake\run.py >> intake\logs\intake.log 2>&1
if exist intake\STOP exit /b 0
timeout /t 30 /nobreak >nul
if not exist intake\STOP goto again
