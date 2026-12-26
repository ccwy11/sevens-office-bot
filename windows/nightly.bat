@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
set LOGS=C:\CODE\1.sevens_data\logs
if not exist "%LOGS%" mkdir "%LOGS%"
.venv\Scripts\python.exe -u -m operations.nightly %1 >> "%LOGS%\%1.log" 2>&1
exit /b %ERRORLEVEL%
