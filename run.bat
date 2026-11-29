@echo off
REM ---------------------------------------------------------------
REM  Jules Intel - double-click this file to start the application.
REM  Then open http://localhost:8000 in your browser.
REM ---------------------------------------------------------------
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First run: setting up Jules Intel. This takes a few minutes...
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
echo.
echo  Jules Intel is starting at http://localhost:8000   (close this window to stop)
echo.
start "" http://localhost:8000
".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
pause
