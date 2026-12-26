@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
.venv\Scripts\python.exe -m operations.preflight %1
.venv\Scripts\python.exe office.py report
.venv\Scripts\python.exe -m pip check
pause
