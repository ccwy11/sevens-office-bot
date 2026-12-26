@echo off
REM Health check + log in to any expired portal. Writes nothing to Neon/CSV.
cd /d %~dp0
set PYTHONIOENCODING=utf-8
set PY=python
if exist "%~dp0..\.venv\Scripts\python.exe" set PY="%~dp0..\.venv\Scripts\python.exe"
%PY% check.py --login
pause
