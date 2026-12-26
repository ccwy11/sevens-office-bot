@echo off
REM 21:00 scheduled job (no window, logs to logs\night.log)
cd /d %~dp0
if not exist logs mkdir logs
set PYTHONIOENCODING=utf-8
echo ===== %DATE% %TIME% ===== >> logs\night.log
set PYW=pythonw
if exist "%~dp0..\.venv\Scripts\pythonw.exe" set PYW="%~dp0..\.venv\Scripts\pythonw.exe"
%PYW% run_night.py >> logs\night.log 2>&1
