@echo off
setlocal
cd /d "%~dp0"
git pull --ff-only
if errorlevel 1 goto fail
if not exist "windows\receiver\.venv\Scripts\python.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -File windows\receiver\setup_windows.ps1
    if errorlevel 1 goto fail
)
powershell -NoProfile -ExecutionPolicy Bypass -File windows\receiver\build_exe.ps1
if errorlevel 1 goto fail
echo OK: windows\receiver\dist\NikioCam\NikioCam.exe
pause
exit /b 0
:fail
echo Blad budowania. Skopiuj komunikat. Poprzednie EXE pozostaje przy bledzie testu.
pause
exit /b 1
