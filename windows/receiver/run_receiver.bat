@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Brak srodowiska Python.
  echo Najpierw uruchom: powershell -ExecutionPolicy Bypass -File setup_windows.ps1
  pause
  exit /b 1
)
".venv\Scripts\python.exe" receiver.py
