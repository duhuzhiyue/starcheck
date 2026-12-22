@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
    python -m starcheck.gui
    if errorlevel 1 pause
    exit /b 0
)
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m starcheck.gui
    if errorlevel 1 pause
    exit /b 0
)
echo Python 3.10+ was not found.
echo Please install Python from https://www.python.org/downloads/
echo and check "Add python.exe to PATH".
pause
exit /b 1
