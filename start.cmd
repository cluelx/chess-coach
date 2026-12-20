@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-source.ps1"
if errorlevel 1 (
  echo Startup failed. See the error above, then run start.cmd again to retry.
  pause
  exit /b 1
)
