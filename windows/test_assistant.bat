@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist C:\CODE\1.sevens_data\logs mkdir C:\CODE\1.sevens_data\logs
.venv\Scripts\python.exe -u office.py assistant >> C:\CODE\1.sevens_data\logs\assistant.log 2>&1
