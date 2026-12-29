@echo off
setlocal
cd /d "%~dp0"

set "PYCMD="
if exist "F:\anaconda\python.exe" set "PYCMD=F:\anaconda\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYCMD=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PYCMD (
    where py >nul 2>nul && set "PYCMD=py -3"
)
if not defined PYCMD (
    where python >nul 2>nul && python -c "import sys" >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
    echo [ERROR] Real Python 3 not found.
    pause
    exit /b 1
)

echo Installing PyInstaller...
%PYCMD% -m pip install --upgrade pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller. Check your network.
    pause
    exit /b 1
)

echo Building single-file exe...
%PYCMD% -m PyInstaller --onefile --clean --name cs-douyin douyin_on_death.py
if errorlevel 1 (
    echo [ERROR] Build failed.
    pause
    exit /b 1
)

echo.
echo Done. The exe is in: dist\cs-douyin.exe
pause
endlocal
