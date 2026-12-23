@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title ArtStation Popular Browser V0.1

set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY (
    call py -3 -c "import sys; assert sys.hexversion >= 0x30A0000" >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    call python -c "import sys; assert sys.hexversion >= 0x30A0000" >nul 2>nul && set "PY=python"
)
if not defined PY (
    call py -c "import sys; assert sys.hexversion >= 0x30A0000" >nul 2>nul && set "PY=py"
)
if not defined PY (
    echo [ERROR] Python 3.10+ was not found. Please run install.bat first.
    pause
    exit /b 1
)

call %PY% -c "import PySide6, playwright, requests" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Dependencies are missing. Please run install.bat first.
    pause
    exit /b 1
)

call %PY% main.py
if errorlevel 1 (
    echo.
    echo The app exited with an error. See data\logs\app.log for details.
    pause
)
endlocal
