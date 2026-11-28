@echo off
setlocal
set "ADB=adb.exe"
where adb.exe >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" (
        set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
    ) else (
        echo ADB not found. Install Android SDK Platform-Tools or add adb.exe to PATH.
        exit /b 1
    )
)
"%ADB%" -d get-state
if errorlevel 1 (
    echo Connect one phone by USB and authorize USB debugging on the phone.
    exit /b 1
)
"%ADB%" -d forward tcp:18554 tcp:8554
if errorlevel 1 exit /b 1
echo Start streaming on the phone, then connect the receiver to:
echo rtsp://127.0.0.1:18554/
echo To remove: adb -d forward --remove tcp:18554
