@echo off
REM Main API: current Wi-Fi/hotspot/Ethernet, port 8000. Public tunnel: two Collection tools only.
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_collection_services.ps1" -Provider Cloudflare -Configure
if errorlevel 1 echo Collection launcher ended with an error. Read the output above before retrying.
pause
endlocal
