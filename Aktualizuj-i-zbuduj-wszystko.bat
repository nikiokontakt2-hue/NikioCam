@echo off
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_all.ps1
if errorlevel 1 goto fail
echo APK: release
echo EXE: windows\receiver\dist\NikioCam\NikioCam.exe
pause
exit /b 0
:fail
echo Build failed. See release\build-*.log.
pause
exit /b 1
