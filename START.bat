@echo off
title Dropout Algo Starter
cd /d "%~dp0"

python --version >nul 2>nul
if errorlevel 1 (
  echo Python nahi mila. Apne aap install kar rahe hain...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  echo.
  echo Python install ho gaya. Ye window band karo aur START.bat DOBARA double-click karo.
  echo Agar error aaya to python.org se install karo, "Add Python to PATH" tick karke.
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

python main.py
pause
