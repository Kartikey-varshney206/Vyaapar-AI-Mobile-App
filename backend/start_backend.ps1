param([switch]$AndroidRoles)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. (Join-Path $PSScriptRoot 'show_backend_connections.ps1') -Library
Show-VyapaarBackendConnections

$listeners = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
if ($listeners.Count -gt 0) {
    $health = Get-VyapaarBackendHealth
    if ($health) {
        if ($AndroidRoles -and -not $health.android_roles) {
            throw 'Port 8000 is serving the older backend. Close its launcher, then run StartAndroidBackend.bat again.'
        }
        Write-Host 'Vyapaar AI is already running on port 8000. Reusing it; no second backend was started.'
        Write-Host 'Network changes do not require restarting this all-interface backend.'
        exit 0
    }
    throw 'Port 8000 is occupied but Vyapaar health did not verify. No process was stopped. Check the existing server before retrying.'
}

$python = (Get-Command python.exe -ErrorAction Stop).Source
# Existing installations start offline; do not contact pip on every network switch.
$previousErrorPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    & $python -c 'import fastapi,uvicorn,httpx,pydantic; assert int(pydantic.VERSION.split(chr(46))[0]) >= 2' 2>&1 | Out-Null
    $dependenciesMissing = $LASTEXITCODE -ne 0
} finally { $ErrorActionPreference = $previousErrorPreference }
if ($dependenciesMissing) {
    Write-Host 'Backend dependencies are missing. Installing requirements (Internet needed once).'
    & $python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Connect to the Internet, install requirements, then retry.' }
}
Write-Host 'Starting main API on all local interfaces, TCP 8000. Keep this window open.'
Write-Host 'Wi-Fi, phone hotspot and Ethernet use the same backend; only the app connection URL changes.'
$entryPoint = if ($AndroidRoles) { 'app.android_server:app' } else { 'app.main:app' }
& $python -m uvicorn $entryPoint --host 0.0.0.0 --port 8000
if ($LASTEXITCODE -ne 0) { throw 'Backend exited with an error. Read the startup output above.' }
