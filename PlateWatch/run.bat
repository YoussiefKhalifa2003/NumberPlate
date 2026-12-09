@echo off
rem Start PlateWatch. The first run sets up its own Python environment in .venv
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up PlateWatch for the first time...
  python -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :fail
)
".venv\Scripts\python.exe" -m platewatch %*
goto :eof

:fail
echo.
echo Setup failed. Make sure Python 3.11 or newer is installed and on PATH.
pause
