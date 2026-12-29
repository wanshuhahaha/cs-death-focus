@echo off
setlocal
cd /d "%~dp0"

set "PYCMD="

rem Prefer a known real Python installation over the Microsoft Store stub.
if exist "F:\anaconda\python.exe" set "PYCMD=F:\anaconda\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"

if not defined PYCMD (
    where py >nul 2>nul && set "PYCMD=py -3"
)

rem Reject the Microsoft Store python alias: it fails this import test.
if not defined PYCMD (
    where python >nul 2>nul && python -c "import sys" >nul 2>&1 && set "PYCMD=python"
)

if not defined PYCMD (
    echo [ERROR] Real Python 3 not found. Please install it from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo Starting CS death-to-Douyin listener. Keep this window open.
%PYCMD% douyin_on_death.py %*
pause
endlocal
