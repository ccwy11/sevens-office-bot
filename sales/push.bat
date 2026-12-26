@echo off
REM Push your morning fixes (status=manual rows) to Neon
cd /d %~dp0
set PYTHONIOENCODING=utf-8
set PY=python
if exist "%~dp0..\.venv\Scripts\python.exe" set PY="%~dp0..\.venv\Scripts\python.exe"
%PY% push.py
pause
