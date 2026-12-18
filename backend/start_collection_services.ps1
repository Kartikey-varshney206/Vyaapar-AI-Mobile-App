param([ValidateSet('Cloudflare','SSH')][string]$Provider = 'Cloudflare', [switch]$Configure)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. (Join-Path $PSScriptRoot 'show_backend_connections.ps1') -Library
Show-VyapaarBackendConnections
$stateDir = Join-Path $PSScriptRoot 'state'
New-Item -ItemType Directory -Force $stateDir | Out-Null
$python = (Get-Command python.exe).Source
$cloudflared = Join-Path $PSScriptRoot 'tools\cloudflared.exe'
$gateway = $null
$tunnel = $null
$mainProcess = $null
$url = $null
$log = Join-Path $stateDir 'collection-tunnel.log'
$stdout = Join-Path $stateDir 'collection-tunnel.stdout.log'
$stderr = Join-Path $stateDir 'collection-tunnel.stderr.log'
if ($Provider -eq 'Cloudflare' -and -not (Test-Path $cloudflared)) { throw 'Missing portable tools\cloudflared.exe; use -Provider SSH for the fallback.' }
Start-Transcript -Path (Join-Path $stateDir 'collection-launcher.log') -Append | Out-Null

function Stop-OrphanedCollectionServices {
    $processFile = Join-Path $stateDir 'collection-service-processes.json'
    $saved = $null
    if (Test-Path $processFile) {
        try { $saved = Get-Content $processFile -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}
    }

    $otherLaunchers = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='pwsh.exe'" -ErrorAction SilentlyContinue |
        Where-Object {
            $_.ProcessId -ne $PID -and (
                ($_.CommandLine -notmatch '(?i)(?:^|\s)-Command\s' -and $_.CommandLine -match '(?i)(?:^|\s)-File\s+["'']?[^"'']*start_collection_services\.ps1') -or
                ($saved -and $saved.launcher_pid -and [int]$_.ProcessId -eq [int]$saved.launcher_pid)
            )
        })
    if ($otherLaunchers.Count -gt 0) {
        $pids = ($otherLaunchers | ForEach-Object { $_.ProcessId }) -join ', '
        throw "Another Collection launcher is already running (PID $pids). Close that window first before starting another."
    }

    $stopped = $false
    $candidatePids = New-Object System.Collections.Generic.HashSet[int]
    if ($saved) {
        foreach ($k in @('gateway_pid', 'tunnel_pid')) {
            if ($saved.$k) { [void]$candidatePids.Add([int]$saved.$k) }
        }
    }
    foreach ($conn in @(Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue)) {
        [void]$candidatePids.Add([int]$conn.OwningProcess)
    }

    $procs = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
        ($candidatePids.Contains([int]$_.ProcessId) -and ($_.CommandLine -like '*app.main:collection_tool_app*' -or $_.CommandLine -like '*127.0.0.1:8001*')) -or
        ($_.Name -eq 'cloudflared.exe' -and $_.CommandLine -like '*127.0.0.1:8001*') -or
        ($_.Name -eq 'python.exe' -and $_.CommandLine -like '*app.main:collection_tool_app*--port 8001*')
    })
    foreach ($p in $procs) {
        try {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
            $stopped = $true
        } catch {}
    }
    if ($stopped) {
        Write-Host 'Stopped orphaned Collection gateway/tunnel from a previous closed window.'
        for ($i = 0; $i -lt 15; $i++) {
            if (@(Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue).Count -eq 0) { break }
            Start-Sleep -Milliseconds 200
        }
    }
}

Stop-OrphanedCollectionServices
if (@(Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue).Count -gt 0) { throw 'Port 8001 already in use by another application. Stop it before starting Collection services.' }

function Start-VyapaarMain {
    Start-Process -FilePath $python -ArgumentList '-m uvicorn app.android_server:app --host 0.0.0.0 --port 8000' -WorkingDirectory $PSScriptRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $stateDir 'collection-main.stdout.log') -RedirectStandardError (Join-Path $stateDir 'collection-main.stderr.log')
}
function Wait-VyapaarHealth {
    for ($i=0; $i -lt 30; $i++) {
        try {
            $h = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 3
            if ($h.ok -and $h.integrations.collection_agent -eq 'agent_collection_example') { return $h }
        } catch {}
        Start-Sleep -Seconds 1
    }
    throw 'Vyapaar main backend failed health verification; see state\collection-main.stderr.log'
}
function Read-IssuedUrl {
    $text = ''
    $files = if ($Provider -eq 'SSH') { @($stdout) } else { @($log, $stderr) }
    foreach ($f in $files) {
        if (Test-Path $f) {
            $stream = [IO.File]::Open($f, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
            $reader = New-Object IO.StreamReader($stream)
            try { $text += $reader.ReadToEnd() } finally { $reader.Dispose() }
        }
    }
    $pattern = if ($Provider -eq 'SSH') { 'tunneled with tls termination, (https://[a-z0-9-]+(?:\.app)?\.(?:lhr\.life|localhost\.run))' } else { '(https://[a-z0-9-]+\.trycloudflare\.com)' }
    $matches = [regex]::Matches($text, $pattern)
    if ($matches.Count -gt 0) { return $matches[$matches.Count - 1].Groups[1].Value }
    return $null
}
function Disable-CollectionRuntime {
    if ($url) { & $python 'scripts\set_collection_runtime.py' '--disable' '--url' $url }
    else { & $python 'scripts\set_collection_runtime.py' '--disable' }
    if ($LASTEXITCODE -ne 0) { throw 'Could not save disabled Collection readiness; resolve the state-file sharing lock before startup.' }
}
function Refresh-CollectionTools([string]$origin, [bool]$transportOnly) {
    if ($transportOnly) {
        & $python 'scripts\configure_collection_tools.py' '--url' $origin '--url-only'
    } else {
        & $python 'scripts\configure_collection_tools.py' '--url' $origin
    }
    if ($LASTEXITCODE -ne 0) { throw 'Collection tool configuration failed; do not place calls.' }
    & $python 'scripts\verify_collection_https.py' '--url' $origin '--enable-ready'
    if ($LASTEXITCODE -ne 0) { throw 'Collection public HTTPS/auth/context verification failed; calling remains disabled.' }
    [IO.File]::WriteAllText((Join-Path $stateDir 'collection-tunnel-url.txt'), $origin)
    @{gateway_pid=$gateway.Id; tunnel_pid=$tunnel.Id; url=$origin; launcher_pid=$PID; main_pid=$(if($mainProcess){$mainProcess.Id}else{$null}); provider=$Provider} | ConvertTo-Json | Set-Content (Join-Path $stateDir 'collection-service-processes.json') -Encoding UTF8
}
try {
    Disable-CollectionRuntime
    if (@(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue).Count -eq 0) { $mainProcess = Start-VyapaarMain }
    $main = Wait-VyapaarHealth
    if ($main.integrations.collection_live_status -notlike 'Fresh scoped*') { throw 'Restart the older main backend once to load the Collection transport repair; no unrelated process will be stopped automatically.' }
    foreach ($f in @($log, $stdout, $stderr)) { if (Test-Path $f) { Remove-Item $f } }
    $gateway = Start-Process -FilePath $python -ArgumentList '-m uvicorn app.main:collection_tool_app --host 127.0.0.1 --port 8001' -WorkingDirectory $PSScriptRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $stateDir 'collection-gateway.stdout.log') -RedirectStandardError (Join-Path $stateDir 'collection-gateway.stderr.log')
    if ($Provider -eq 'SSH') {
        $knownHosts = (Join-Path $stateDir 'collection-ssh-known-hosts').Replace('\','/')
        $tunnel = Start-Process -FilePath 'ssh.exe' -ArgumentList "-T -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=`"$knownHosts`" -o IdentityAgent=none -o IdentityFile=none -o IdentitiesOnly=yes -o PreferredAuthentications=none -R 80:127.0.0.1:8001 nokey@localhost.run" -WorkingDirectory $PSScriptRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    } else {
        $tunnel = Start-Process -FilePath $cloudflared -ArgumentList "tunnel --url http://127.0.0.1:8001 --protocol http2 --no-autoupdate --logfile `"$log`"" -WorkingDirectory $PSScriptRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    }
    @{gateway_pid=$gateway.Id; tunnel_pid=$tunnel.Id; url=$null; launcher_pid=$PID; main_pid=$(if($mainProcess){$mainProcess.Id}else{$null}); provider=$Provider} | ConvertTo-Json | Set-Content (Join-Path $stateDir 'collection-service-processes.json') -Encoding UTF8
    Write-Host 'Starting scoped Collection HTTPS. The main backend is NOT exposed by this tunnel.'
    $deadline = (Get-Date).AddMinutes(3)
    while ((Get-Date) -lt $deadline) {
        if ($gateway.HasExited) { throw 'Tool gateway stopped; check its stderr log.' }
        if ($tunnel.HasExited) { throw 'Tunnel provisioning stopped; check its stderr log. Cloudflare rate limiting can require the SSH fallback.' }
        $url = Read-IssuedUrl
        if ($url) { break }
        Start-Sleep -Seconds 1
    }
    if (-not $url) { throw 'No issued HTTPS origin within three minutes.' }
    Write-Host "Temporary Collection URL: $url"
    if ($Configure) { Refresh-CollectionTools $url $false }
    else { Write-Host 'Calling remains disabled. Restart with -Configure to verify/configure the tools.' }
    @{gateway_pid=$gateway.Id; tunnel_pid=$tunnel.Id; url=$url; launcher_pid=$PID; main_pid=$(if($mainProcess){$mainProcess.Id}else{$null}); provider=$Provider} | ConvertTo-Json | Set-Content (Join-Path $stateDir 'collection-service-processes.json') -Encoding UTF8
    Write-Host 'Keep this terminal and PC online. Voice quality still needs a user test call.'
    Write-Host 'Issued URL changes are detected here; only the two tool URLs refresh, without restarting main or erasing call sessions.'
    Write-Host 'After switching Wi-Fi/hotspot/Ethernet, run show_backend_connections.bat and update the phone Backend URL.'
    Write-Host 'Main listens on all interfaces; a local IP change alone does not require restarting it.'
    Write-Host 'Internet loss can interrupt Collection HTTPS. Fresh pre-call checks still block unavailable transport.'
    while (-not $tunnel.HasExited) {
        if ($gateway.HasExited) { throw 'Collection gateway exited.' }
        if ($mainProcess -and $mainProcess.HasExited) { throw 'The owned LAN backend exited.' }
        $latest = Read-IssuedUrl
        if ($latest -and $latest -ne $url) {
            Write-Host "The provider issued a new hostname: $latest"
            if ($Configure) { Refresh-CollectionTools $latest $true }
            $url = $latest
        }
        Start-Sleep -Seconds 2
    }
    Write-Warning 'Collection tunnel exited. New Collection calls will be blocked; LAN app features stay online.'
} finally {
    foreach ($process in @($tunnel, $gateway)) {
        if ($process -and -not $process.HasExited) { Stop-Process -Id $process.Id -ErrorAction SilentlyContinue }
    }
    Disable-CollectionRuntime
    # Keep the main LAN API online: a Collection transport failure must not kill
    # Supplier/Ledger/Boss/dashboard features. main_pid is saved for manual shutdown.
    Stop-Transcript -ErrorAction SilentlyContinue | Out-Null
}
