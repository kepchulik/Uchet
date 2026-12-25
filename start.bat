@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || exit /b 1
set "skript=main.py"
if /i "%~1"=="nastroyka" set "skript=nastroyka.py"
set "piton=.venv\Scripts\python.exe"
if exist "%piton%" goto proverka
py -3.13 -m venv .venv
if errorlevel 1 python -m venv .venv
if errorlevel 1 goto oshibka

:proverka
if not exist ".venv\requirements.txt" goto ustanovka
fc /b requirements.txt .venv\requirements.txt >nul
if not errorlevel 1 goto zapusk

:ustanovka
"%piton%" -m pip install -r requirements.txt
if errorlevel 1 goto oshibka
copy /y requirements.txt .venv\requirements.txt >nul

:zapusk
"%piton%" -X utf8 uchet\%skript%
set "kod=%errorlevel%"
if "%skript%"=="nastroyka.py" goto pauza
if "%kod%"=="0" exit /b 0
:pauza
pause
exit /b %kod%

:oshibka
echo Проверьте установку Python 3.13 и доступ к интернету для загрузки библиотек.
pause
exit /b 1
