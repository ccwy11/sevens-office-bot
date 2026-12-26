@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
echo Complete the verification yourself and close the account sidebar.
echo When both outlets are available return here and press Enter.
.venv\Scripts\python.exe -m operations.verify_panda
pause
