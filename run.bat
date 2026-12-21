@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python.exe -c "import PIL, PySide6" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py %*
if errorlevel 1 pause
