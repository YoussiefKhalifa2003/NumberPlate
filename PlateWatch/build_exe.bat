@echo off
rem Build dist\PlateWatch.exe (one file, opens the browser, close its window to stop)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto :fail
)
".venv\Scripts\python.exe" -m pip install --quiet -r requirements-dev.txt || goto :fail
".venv\Scripts\python.exe" -m pytest -q tests || goto :fail
".venv\Scripts\python.exe" tools\make_icon.py || goto :fail
".venv\Scripts\pyinstaller.exe" --noconfirm --clean PlateWatch.spec || goto :fail
echo.
echo Built: %cd%\dist\PlateWatch.exe
goto :eof

:fail
echo.
echo Build failed - see the messages above.
pause
