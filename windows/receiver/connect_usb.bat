@echo off
setlocal
set "ADB=adb.exe"
where adb.exe >nul 2>&1
if errorlevel 1 (
    if exist "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" (
        set "ADB=%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"
    ) else (
        echo Brak ADB. Zainstaluj Android SDK Platform-Tools lub dodaj adb.exe do PATH.
        exit /b 1
    )
)
"%ADB%" -d get-state
if errorlevel 1 (
    echo Podlacz jeden telefon i zezwol na debugowanie USB.
    exit /b 1
)
"%ADB%" -d forward --no-rebind tcp:18554 tcp:8554
if errorlevel 1 exit /b 1
echo Uruchom kamere w telefonie i polacz odbiornik z:
echo rtsp://127.0.0.1:18554/
echo Aby usunac przekierowanie: adb -d forward --remove tcp:18554
