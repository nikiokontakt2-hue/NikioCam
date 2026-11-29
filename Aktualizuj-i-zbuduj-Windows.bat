@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_mode.ps1 -Mode Windows -Update
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" echo Build failed or deferred: %CODE%
pause
exit /b %CODE%
