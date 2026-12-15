@echo off
rem Double-click me on Windows. Starts PlateWatch and the plates desk and opens them in the browser.
rem The first run sets up Python 3.12 and the packages (a few minutes, needs internet).
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
title Plates desk demo

set "UV="
where uv >nul 2>nul && set "UV=uv"

if exist ".venv\Scripts\python.exe" goto deps
echo Setting up Python 3.12 (one time)
if defined UV (
  uv venv --python 3.12 .venv
) else (
  py -3.12 -m venv .venv
)
if errorlevel 1 goto nopython

:deps
fc /b requirements-lock.txt .venv\.lock-stamp >nul 2>nul
if not errorlevel 1 goto run
echo Installing packages (one time, a few minutes)
if defined UV (
  uv pip install --python .venv\Scripts\python.exe -r requirements-lock.txt
) else (
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements-lock.txt
)
if errorlevel 1 goto failed
copy /y requirements-lock.txt .venv\.lock-stamp >nul

:run
".venv\Scripts\python.exe" run_demo.py %*
set CODE=%errorlevel%
if not "%CODE%"=="0" pause
exit /b %CODE%

:nopython
echo.
echo Python 3.12 was not found. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo or install uv (https://docs.astral.sh/uv/), then double-click Start Demo again.
pause
exit /b 1

:failed
echo.
echo Setup failed. The messages above say why. Check the internet connection and try again.
pause
exit /b 1
