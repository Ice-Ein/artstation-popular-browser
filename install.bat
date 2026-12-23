@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title ArtStation Popular Browser V0.1 - Install

echo ============================================================
echo   ArtStation Popular Browser V0.1 - Install dependencies
echo ============================================================
echo.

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
    echo [ERROR] Python 3.10+ was not found.
    echo         Please install Python 3.10 or newer from https://www.python.org/downloads/windows/
    echo         and tick "Add python.exe to PATH" during setup.
    pause
    exit /b 1
)

echo Using Python: %PY%
call %PY% --version
call %PY% -m pip --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] pip is not available for this Python. Please reinstall Python with pip enabled.
    pause
    exit /b 1
)

echo.
echo Installing dependencies (playwright / PySide6 / requests) ...
call %PY% -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo.
    echo [ERROR] Failed to install dependencies. Check your network and try again, or run manually:
    echo         %PY% -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    pause
    exit /b 1
)

echo.
echo Verifying dependencies ...
call %PY% -c "import PySide6, playwright, requests; print('PySide6', PySide6.__version__, '| playwright OK | requests', requests.__version__)"
if errorlevel 1 (
    echo [ERROR] Dependency verification failed. Please run install.bat again.
    pause
    exit /b 1
)

echo.
echo Checking Microsoft Edge ...
set "EDGE="
if exist "%ProgramW6432%\Microsoft\Edge\Application\msedge.exe" set "EDGE=%ProgramW6432%\Microsoft\Edge\Application\msedge.exe"
if not defined EDGE if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "EDGE=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if not defined EDGE if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "EDGE=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
if defined EDGE echo Found Edge: %EDGE%
if not defined EDGE echo [WARN] Microsoft Edge was not found in the default locations. This tool drives a real Edge window, so please install Edge first.

echo.
echo Done. Double-click start.bat to launch the app.
echo On first launch an Edge window managed by this tool will open (dedicated profile: data\msedge_profile).
echo.
pause
exit /b 0
