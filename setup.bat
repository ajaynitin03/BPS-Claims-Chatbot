@echo off
rem First-time setup: installs everything and builds the screens. Safe to run again.
title KC Academy and Simulator - setup
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" -Setup
if errorlevel 1 (
    echo.
    echo Setup did not finish. Read the message above, then see SETUP.md.
    pause
    exit /b 1
)
echo.
echo Setup finished.
echo   Double-click run.bat to start the app, and stop.bat to stop it.
pause
