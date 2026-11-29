@echo off
setlocal
cd /d "%~dp0"
:watch
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\watch_builder.ps1 %*
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="76" goto restart
if not "%CODE%"=="0" pause
exit /b %CODE%
:restart
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\watch_builder.ps1
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="76" goto restart
if not "%CODE%"=="0" pause
exit /b %CODE%
