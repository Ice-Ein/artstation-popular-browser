@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
title ArtStation Popular Browser V0.1 - Uninstall

set "AUTO=0"
set "REMOVE_DEPS=ask"
set "REMOVE_ALL=ask"

:parse
if "%~1"=="" goto parsed
if /i "%~1"=="--yes" (
    set "AUTO=1"
    shift
    goto parse
)
if /i "%~1"=="--deps" (
    set "REMOVE_DEPS=yes"
    shift
    goto parse
)
if /i "%~1"=="--all" (
    set "REMOVE_ALL=yes"
    set "AUTO=1"
    shift
    goto parse
)
shift
goto parse
:parsed

echo ============================================================
echo   ArtStation Popular Browser V0.1 - Uninstall
echo ============================================================
echo.
echo This tool is portable: it writes nothing to the Windows registry or system folders.
echo Local data created by the app:
echo   - data\cache            SQLite cache and cached cover/gallery images
echo   - data\msedge_profile   dedicated Edge profile, INCLUDING saved ArtStation login session
echo   - data\logs             application logs
echo   - data\settings.json    last-login summary (username/display name only)
echo.
echo Your normal Microsoft Edge profile, the source code and Python itself are NOT touched.
echo.

if "%AUTO%"=="0" (
    set "ANS= "
    set /p "ANS=Delete local app data (data\) now? [y/N]: "
    if /i not "!ANS!"=="y" (
        echo.
        echo Cancelled. Nothing was deleted.
        pause
        exit /b 0
    )
)

echo.
echo Stopping Edge processes started by this tool (dedicated profile msedge_profile) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*msedge_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>nul
ping -n 2 127.0.0.1 >nul

if exist "data" rmdir /s /q "data"
if exist "data" (
    echo [WARN] data\ could not be removed completely.
    echo        Please close the app window and any Edge window opened by this tool, then run uninstall.bat again.
) else (
    echo Local data removed.
)

rem Clean Python bytecode caches inside the program folder
for /d /r "%~dp0" %%D in (__pycache__) do @if exist "%%D" rd /s /q "%%D"

if "%REMOVE_DEPS%"=="ask" (
    if "%AUTO%"=="0" (
        set "ANS2= "
        set /p "ANS2=Also uninstall Python packages (playwright, PySide6, requests)? They may be used by other projects. [y/N]: "
        if /i "!ANS2!"=="y" (set "REMOVE_DEPS=yes") else (set "REMOVE_DEPS=no")
    ) else (
        set "REMOVE_DEPS=no"
    )
)

if /i "%REMOVE_DEPS%"=="yes" (
    echo.
    echo Uninstalling Python packages: playwright PySide6 requests ...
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
    if defined PY (
        call !PY! -m pip uninstall -y playwright PySide6 PySide6-Essentials PySide6-Addons PySide6-WebEngine PySide6-Pdf shiboken6 greenlet requests
    ) else (
        echo [WARN] Python was not found. Nothing to uninstall.
    )
)

if "%REMOVE_ALL%"=="ask" (
    if "%AUTO%"=="0" (
        set "ANS3= "
        set /p "ANS3=Remove the entire program folder (source code, scripts, README, screenshots)? [y/N]: "
        if /i "!ANS3!"=="y" (set "REMOVE_ALL=yes") else (set "REMOVE_ALL=no")
    ) else (
        set "REMOVE_ALL=no"
    )
)

if /i "%REMOVE_ALL%"=="yes" (
    echo.
    echo The program folder will be removed in a few seconds:
    echo   %CD%
    > "%TEMP%\asb_selfdelete.bat" (
        echo @echo off
        echo cd /d "%%TEMP%%"
        echo timeout /t 3 /nobreak ^>nul
        echo rmdir /s /q "%~dp0."
        echo del /f /q "%%~f0"
    )
    start "" /min "%TEMP%\asb_selfdelete.bat"
    echo Done. You can close this window.
    exit /b 0
)

echo.
echo Uninstall finished.
if "%AUTO%"=="0" pause
exit /b 0
