@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0backend\start_backend.ps1" -AndroidRoles
if errorlevel 1 pause
endlocal
