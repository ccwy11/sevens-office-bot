@echo off
cd /d "%~dp0.."
powershell -NoProfile -File windows\schedule_production.ps1
pause
