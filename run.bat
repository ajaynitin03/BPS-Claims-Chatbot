@echo off
rem Starts the app and opens it. Keep this window open while you use it.
title KC Academy and Simulator
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 (
    echo.
    echo The app did not start. Read the message above, then see SETUP.md.
    pause
    exit /b 1
)
