@echo off
cd /d "%~dp0.."
if not exist .git (
  echo This installation uses the reviewed SSH deployment. No update performed.
  exit /b 1
)
git pull --ff-only || exit /b 1
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || exit /b 1
.venv\Scripts\python.exe -m unittest discover -s tests || exit /b 1
echo Source updated. Restart only the verified active task after checking logs.
