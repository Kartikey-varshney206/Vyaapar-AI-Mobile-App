param([switch]$NoWait)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. (Join-Path $PSScriptRoot 'show_backend_connections.ps1') -Library

$stateDir = Join-Path $PSScriptRoot 'state'
$null = New-Item -ItemType Directory -Force $stateDir
$python = (Get-Command python.exe -ErrorAction Stop).Source
$cloudflared = Join-Path $PSScriptRoot 'tools\cloudflared.exe'
if (-not (Test-Path -LiteralPath $cloudflared)) {
    $installed = Get-Command cloudflared.exe -ErrorAction SilentlyContinue
    if ($installed) { $cloudflared = $installed.Source }
}

function Read-State([string]$name) {
    $path = Join-Path $stateDir $name
    if (Test-Path -LiteralPath $path) {
        try { return Get-Content -LiteralPath $path -Raw | ConvertFrom-Json }
        catch { return $null }
    }
}

function Read-TunnelUrl([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { return }
    $log = Get-Content -LiteralPath $path -TotalCount 60 -ErrorAction SilentlyContinue | Out-String
    $match = [regex]::Match($log, '\|\s*(https://[a-z0-9-]+\.trycloudflare\.com)\s*\|')
    if ($match.Success) { return $match.Groups[1].Value }
}

function Get-Status([string]$url, [string]$json = '') {
    $response = $null
    try {
        $request = [Net.HttpWebRequest]::Create($url)
        if ($request.RequestUri.IsLoopback) { $request.Proxy = $null }
        $request.AllowAutoRedirect = $false
        $request.Timeout = 4000
        $request.ReadWriteTimeout = 4000
        if ($json) {
            $request.Method = 'POST'
            $request.ContentType = 'application/json'
            $data = [Text.Encoding]::UTF8.GetBytes($json)
            $request.ContentLength = $data.Length
            $stream = $request.GetRequestStream()
            try { $stream.Write($data, 0, $data.Length) } finally { $stream.Dispose() }
        }
        $response = $request.GetResponse()
        return [int]$response.StatusCode
    } catch [Net.WebException] {
        $response = $_.Exception.Response
        if ($response) { return [int]$response.StatusCode }
        return 0
    } finally {
        if ($response) { $response.Dispose() }
    }
}

function Test-Web([string]$origin) {
    return (Get-Status "$origin/") -eq 200 -and
        (Get-Status "$origin/portal.js") -eq 200 -and
        (Get-Status "$origin/api/dashboard") -eq 401 -and
        (Get-Status "$origin/api/health") -eq 404
}

function Test-Collection([string]$origin) {
    return (Get-Status "$origin/api/health") -eq 404 -and
        (Get-Status "$origin/api/collection-tools/get_collection_context" '{"customer_id":"probe","invoice_id":"probe"}') -eq 401 -and
        (Get-Status "$origin/api/collection-tools/record_collection_outcome" '{"customer_id":"probe","invoice_id":"probe","outcome":"CALLBACK_REQUESTED"}') -eq 401
}

function Start-LocalService([int]$port, [string]$entry, [string]$bind, [string]$label, [scriptblock]$check) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count) {
        foreach ($listener in $listeners) {
            $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
            if ($processInfo.CommandLine -notmatch ('\buvicorn\s+' + [regex]::Escape($entry) + '\b') -or $listener.LocalAddress -ne $bind) {
                throw "Port $port is in use by another listener. Its process was left alone."
            }
        }
        if (-not (& $check)) { throw "$label is listening but did not pass its health check." }
        Write-Host "$label already running on port $port."
        return
    }

    $server = Start-Process -FilePath $python -ArgumentList "-B -m uvicorn $entry --host $bind --port $port" `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $stateDir "launcher-$port.stdout.log") `
        -RedirectStandardError (Join-Path $stateDir "launcher-$port.stderr.log")
    for ($attempt = 0; $attempt -lt 15; $attempt++) {
        if (& $check) { Write-Host "$label started on port $port."; return }
        if ($server.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $server.HasExited) { Stop-Process -InputObject $server -ErrorAction SilentlyContinue }
    throw "$label failed to start. See backend\state\launcher-$port.stderr.log."
}

function Start-PreviewTunnel([int]$port, [string]$label, [string[]]$knownUrls, [scriptblock]$check) {
    $origin = "http://127.0.0.1:$port"
    $target = '(?i)--url\s+"?' + [regex]::Escape($origin) + '/?(?:"|\s|$)'
    $existing = @(Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" | Where-Object { $_.CommandLine -match $target })
    $saved = Read-State "launcher-tunnel-$port.json"
    if ($existing.Count) {
        foreach ($candidate in @($saved.url) + $knownUrls | Select-Object -Unique) {
            if ($candidate -cmatch '^https://[a-z0-9-]+\.trycloudflare\.com$' -and (& $check $candidate)) {
                Write-Host "Reused the verified $label tunnel."
                return $candidate
            }
        }
        # A previous process may still be starting or the public route may be temporarily down.
        throw "A $label connector is already running for $origin, but its public link did not verify. No duplicate was started."
    }
    if (-not (Test-Path -LiteralPath $cloudflared)) {
        throw 'Cloudflared is missing. Restore backend\tools\cloudflared.exe or install cloudflared on PATH.'
    }
    $run = [Guid]::NewGuid().ToString('N').Substring(0, 8)
    $log = Join-Path $stateDir "launcher-tunnel-$port-$run.log"
    $connector = Start-Process -FilePath $cloudflared `
        -ArgumentList "tunnel --url $origin --protocol http2 --no-autoupdate --logfile `"$log`"" `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$log.stdout" -RedirectStandardError "$log.stderr"
    $issued = $null
    $verified = $false
    try {
        $deadline = (Get-Date).AddSeconds(60)
        while ((Get-Date) -lt $deadline -and -not $connector.HasExited) {
            if (-not $issued) { $issued = Read-TunnelUrl $log }
            if ($issued -and (& $check $issued)) {
                @{ url = $issued; process_id = $connector.Id } | ConvertTo-Json | Set-Content `
                    -LiteralPath (Join-Path $stateDir "launcher-tunnel-$port.json") -Encoding UTF8
                $verified = $true
                return $issued
            }
            Start-Sleep -Seconds 1
        }
        throw "$label did not pass its public HTTPS checks. See $log.stderr."
    } finally {
        if (-not $verified -and -not $connector.HasExited) { Stop-Process -InputObject $connector -ErrorAction SilentlyContinue }
    }
}

$startupLock = New-Object Threading.Mutex($false, 'Local\VyapaarAllServicesStartup')
$locked = $false
$issues = 0
try {
    try { $locked = $startupLock.WaitOne(0) }
    catch [Threading.AbandonedMutexException] { $locked = $true }
    if (-not $locked) { throw 'Another StartVyapaar launcher is already starting the services.' }

    $env:PYTHONDONTWRITEBYTECODE = '1'
    & $python -c 'import fastapi, uvicorn, httpx, openpyxl, pydantic; assert int(pydantic.VERSION.split(chr(46))[0]) >= 2'
    if ($LASTEXITCODE) {
        & $python -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
        if ($LASTEXITCODE) { throw 'Could not install the backend dependencies.' }
    }

    $androidReady = $false
    try {
        Start-LocalService 8000 'app.android_server:app' '0.0.0.0' 'Android backend' {
            $health = Get-VyapaarBackendHealth
            $health -and $health.android_roles
        }
        $androidReady = $true
    } catch { Write-Warning $_.Exception.Message; $issues++ }
    Show-VyapaarBackendConnections

    try {
        if ($androidReady) { $env:VYAPAAR_EXTERNAL_POST_CALL_MONITOR = '1' }
        Start-LocalService 8010 'app.clover_portal:app' '127.0.0.1' 'Clover web app' { Test-Web 'http://127.0.0.1:8010' }
        Write-Host 'Local web preview: http://localhost:8010/'
        $webUrl = Start-PreviewTunnel 8010 'Clover web' @(
            Read-TunnelUrl (Join-Path $stateDir 'clover-web-tunnel.log')
        ) ${function:Test-Web}
        Write-Host "Public web preview (browser): $webUrl/"
    } catch { Write-Warning $_.Exception.Message; $issues++ }

    try {
        Start-LocalService 8001 'app.main:collection_tool_app' '127.0.0.1' 'Collection tool gateway' {
            Test-Collection 'http://127.0.0.1:8001'
        }
        $runtime = Read-State 'collection_tool_runtime.json'
        $oldSetup = Read-State 'collection_tool_setup.json'
        $collectionUrl = Start-PreviewTunnel 8001 'Collection gateway' @(
            $runtime.url
            Read-TunnelUrl (Join-Path $stateDir 'collection-tunnel.log')
        ) ${function:Test-Collection}
        Write-Host "Collection HTTPS (ElevenLabs tools): $collectionUrl/"
        if (-not $androidReady) { throw 'Collection tool configuration needs a healthy Android backend on port 8000.' }
        if ($runtime.ready -and $runtime.url -eq $collectionUrl -and $oldSetup.url -eq $collectionUrl) {
            Write-Host 'Collection HTTPS was already configured and is reachable.'
        } else {
            & $python 'scripts\configure_collection_tools.py' '--url' $collectionUrl '--url-only' '--refresh-tool-secret'
            if ($LASTEXITCODE) { throw 'ElevenLabs could not update the Collection tool URLs. See the error above.' }
            & $python 'scripts\verify_collection_https.py' '--url' $collectionUrl '--enable-ready'
            if ($LASTEXITCODE) { throw 'Collection HTTPS verification failed. Check the gateway and ElevenLabs setup.' }
            Write-Host 'Collection HTTPS configured and verified.'
        }
    } catch { Write-Warning $_.Exception.Message; $issues++ }
} finally {
    if ($locked) { $startupLock.ReleaseMutex() }
    $startupLock.Dispose()
}

Write-Host ''
Write-Host 'Android uses the Wi-Fi or hotspot Backend URL above. Open the Cloudflare web link in a browser.'
Write-Host 'The services run in the background while Windows stays online. Reopen this launcher to see the current URLs and status.'
if (-not $NoWait -and -not $issues) { $null = Read-Host 'Press Enter to close this window' }
if ($issues) { exit 1 }
