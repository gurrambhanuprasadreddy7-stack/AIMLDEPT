@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  py run.py %*
  exit /b %ERRORLEVEL%
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python run.py %*
  exit /b %ERRORLEVEL%
)

echo Python 3.10 or newer is required.
echo Install it from https://www.python.org/downloads/ and enable "Add Python to PATH".
pause
exit /b 1
