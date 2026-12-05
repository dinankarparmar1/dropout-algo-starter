@echo off
title Dropout Algo Starter
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python nahi mila. python.org se install karo aur "Add Python to PATH" tick karna.
  pause
  exit /b
)

if not exist venv (
  echo Pehli baar setup ho raha hai, 2-3 minute lagenge...
  python -m venv venv
)
call venv\Scripts\activate.bat
python -m pip install -q --disable-pip-version-check -r requirements.txt

if not exist .env python setup_wizard.py

python kite_login.py --if-needed
python main.py
pause
