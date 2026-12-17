@echo off
REM Vyapaar AI: works with current Wi-Fi, phone hotspot, or Ethernet addresses.
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_backend.ps1"
if errorlevel 1 echo Backend launcher ended with an error. Read the output above before retrying.
pause
endlocal
