@echo off
setlocal
cd /d "%~dp0"
git pull --ff-only
if errorlevel 1 goto fail
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_android_package.ps1
if errorlevel 1 goto fail
echo APK ready in release.
pause
exit /b 0
:fail
echo Build failed. Copy the error from this window.
pause
exit /b 1
