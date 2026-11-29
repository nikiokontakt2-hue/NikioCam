@echo off
setlocal
cd /d "%~dp0windows\receiver"
if not exist ".venv\Scripts\python.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -File setup_windows.ps1
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 goto fail
powershell -NoProfile -ExecutionPolicy Bypass -File build_exe.ps1
if errorlevel 1 goto fail
echo Receiver ready: windows\receiver\dist\NikioCam\NikioCam.exe
pause
exit /b 0
:fail
echo Build or tests failed. Copy the error from this window.
pause
exit /b 1
