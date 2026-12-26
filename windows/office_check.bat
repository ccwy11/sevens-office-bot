@echo off
cd /d "%~dp0.."
set PYTHONUTF8=1
echo SEVENS office rehearsal
echo.
echo 1 - Pair your personal Telegram account
echo 2 - Verify Foodpanda in a browser
echo 3 - Check status and imported sales
echo 4 - Run regression checks
echo 5 - Exit
choice /c 12345 /n /m "Choose 1 to 5: "
if errorlevel 5 exit /b
if errorlevel 4 goto tests
if errorlevel 3 goto status
if errorlevel 2 goto panda
call windows\pair.bat
exit /b
:panda
call windows\verify_panda.bat
exit /b
:status
call windows\check_all.bat
exit /b
:tests
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe intake\tests\test_step1.py
pause
