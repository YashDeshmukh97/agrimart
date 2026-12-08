@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "PS_SCRIPT=%SCRIPT_DIR%Agrimart-Launcher.ps1"

if not exist "%PS_SCRIPT%" (
    echo [ERROR] Could not locate launcher script: "%PS_SCRIPT%"
    pause
    exit /b 1
)

where powershell.exe >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Windows PowerShell 5.1 is required to run Agrimart.
    pause
    exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%PS_SCRIPT%" %*
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [Agrimart Launcher exited with code %EXIT_CODE%]
    if "%~1"=="" pause
)

exit /b %EXIT_CODE%
