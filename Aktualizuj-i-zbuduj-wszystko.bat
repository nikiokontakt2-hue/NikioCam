@echo off
setlocal
cd /d "%~dp0"
git pull --ff-only
if errorlevel 1 goto fail
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build_android_package.ps1
if errorlevel 1 goto fail
if not exist "windows\receiver\.venv\Scripts\python.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -File windows\receiver\setup_windows.ps1
    if errorlevel 1 goto fail
)
powershell -NoProfile -ExecutionPolicy Bypass -File windows\receiver\build_exe.ps1
if errorlevel 1 goto fail
echo APK: release
echo EXE: windows\receiver\dist\CamDroid\CamDroid.exe
echo OBS plugin remains unchanged.
pause
exit /b 0
:fail
echo Build failed. Copy the error from this window.
pause
exit /b 1
