@echo off
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  echo First run: setting up beysim, this takes a few minutes...
  py -3 -m venv venv || python -m venv venv || (echo Install Python 3.11 or newer from python.org, then run this again. & pause & exit /b 1)
  venv\Scripts\python -m pip install --upgrade pip >nul
  venv\Scripts\python -m pip install -r requirements.txt pywebview || (echo Setup failed. See the messages above. & pause & exit /b 1)
)
venv\Scripts\python beysim.py gui
