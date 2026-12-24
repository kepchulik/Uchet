@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
py -3.13 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto err
:deps
if exist ".venv\ready" goto run
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto err
echo OK>.venv\ready
:run
".venv\Scripts\python.exe" main.py
if not errorlevel 1 exit /b
:err
echo Check Python, Internet and the error above.
pause
