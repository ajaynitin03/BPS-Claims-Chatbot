@echo off
rem Stops the app.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop.ps1"
ping -n 3 127.0.0.1 >nul
