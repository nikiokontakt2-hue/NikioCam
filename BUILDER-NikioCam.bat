@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\watch_builder.ps1 %*
if errorlevel 1 pause
