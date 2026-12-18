@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0backend\start_all_services.ps1" %*
set "vyapaarExit=%ERRORLEVEL%"
if not "%vyapaarExit%"=="0" if "%~1"=="" pause
exit /b %vyapaarExit%
