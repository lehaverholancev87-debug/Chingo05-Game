@echo off
chcp 65001 >nul
cd /d "%~dp0"
set BOTOFFICE_BAT=1

rem Какой Python есть на компьютере: сначала py, потом python
set PY=
py -3 -c "" >nul 2>nul && set PY=py -3
if not defined PY python -c "" >nul 2>nul && set PY=python
if not exist .venv\Scripts\python.exe if not defined PY goto nopython

if not exist .venv\Scripts\python.exe %PY% -m venv .venv
if not exist .venv\Scripts\python.exe goto novenv
.venv\Scripts\python.exe -c "import PIL, PySide6" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py %*
if "%errorlevel%"=="0" exit /b 0

echo.
echo Игра закрылась с ошибкой. Попробуйте плоский офис: run.bat --2d
echo The game closed with an error. Try the flat office: run.bat --2d
pause
exit /b 1

:nopython
echo Не найден Python. Установите его и поставьте галочку "Add python.exe to PATH":
echo Python is not installed. Install it and tick "Add python.exe to PATH":
echo https://www.python.org/downloads/
pause
exit /b 1

:novenv
echo Не удалось создать папку .venv. Перенесите игру туда, где можно писать, например в "Документы".
echo Could not create the .venv folder. Move the game to a writable place, such as Documents.
pause
exit /b 1
