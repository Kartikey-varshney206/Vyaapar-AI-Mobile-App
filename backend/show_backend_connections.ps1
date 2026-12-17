param([int]$Port = 8000, [switch]$Library)

function Select-VyapaarBackendEndpoints {
    param([object[]]$Adapters, [object[]]$Addresses, [object[]]$Profiles = @(), [int]$Port = 8000)
    $seen = @{}
    $result = @()
    foreach ($address in $Addresses) {
        $ip = $null
        if (-not [Net.IPAddress]::TryParse([string]$address.IPAddress, [ref]$ip)) { continue }
        if ($ip.AddressFamily -ne [Net.Sockets.AddressFamily]::InterNetwork) { continue }
        $bytes = $ip.GetAddressBytes()
        if ($bytes[0] -eq 0 -or $bytes[0] -eq 127 -or $bytes[0] -ge 224 -or ($bytes[0] -eq 169 -and $bytes[1] -eq 254)) { continue }
        if ([string]$address.AddressState -ne 'Preferred') { continue }
        $adapter = @($Adapters | Where-Object { $_.ifIndex -eq $address.InterfaceIndex -and $_.Status -eq 'Up' }) | Select-Object -First 1
        if (-not $adapter) { continue }
        $description = [string]$adapter.InterfaceDescription
        # Retain Windows Mobile Hotspot's Wi-Fi Direct adapter, not generic VM/VPN interfaces.
        if ($description -match 'Tailscale|WireGuard|VPN|Loopback|Hyper-V|VirtualBox|VMware|WAN Miniport|Bluetooth|TAP-Windows|Tunnel') { continue }
        if ($description -match 'Wi-Fi Direct') { $kind = 'Laptop hotspot'; $priority = 1 }
        elseif ($adapter.NdisPhysicalMedium -eq 9 -or $description -match '802\.11|Wireless|Wi-Fi') { $kind = 'Wi-Fi'; $priority = 0 }
        elseif ($description -match 'Remote NDIS|RNDIS') { $kind = 'USB tether / Ethernet'; $priority = 3 }
        elseif ($adapter.HardwareInterface -or $adapter.NdisPhysicalMedium -eq 14) { $kind = 'Ethernet / LAN'; $priority = 2 }
        else { continue }
        $key = "$($address.InterfaceIndex):$ip"
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $profile = @($Profiles | Where-Object { $_.InterfaceIndex -eq $address.InterfaceIndex }) | Select-Object -First 1
        $category = if ($profile) { [string]$profile.NetworkCategory } else { 'Not classified' }
        $result += [pscustomobject]@{
            Kind = $kind; Alias = [string]$adapter.Name; InterfaceIndex = $address.InterfaceIndex
            IPAddress = $ip.ToString(); Url = "http://${ip}:$Port/"; Profile = $category; Priority = $priority
        }
    }
    $result | Sort-Object Priority, Alias, IPAddress
}

function Get-VyapaarBackendEndpoints {
    param([int]$Port = 8000)
    $adapters = @(Get-NetAdapter -IncludeHidden -ErrorAction Stop)
    $addresses = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop)
    $profiles = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue)
    Select-VyapaarBackendEndpoints -Adapters $adapters -Addresses $addresses -Profiles $profiles -Port $Port
}

function Get-VyapaarBackendHealth {
    param([string]$BaseUrl = 'http://127.0.0.1:8000', [int]$TimeoutMilliseconds = 2500)
    $response = $null
    $reader = $null
    try {
        $request = [Net.HttpWebRequest]::Create($BaseUrl.TrimEnd('/') + '/api/health')
        $request.Proxy = $null
        $request.Timeout = $TimeoutMilliseconds
        $request.ReadWriteTimeout = $TimeoutMilliseconds
        $request.KeepAlive = $false
        $response = $request.GetResponse()
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        $health = $reader.ReadToEnd() | ConvertFrom-Json
        if ($health.ok -and $health.source -and $health.integrations.collection_agent) { return $health }
    } catch { return $null }
    finally {
        if ($reader) { $reader.Dispose() }
        if ($response) { $response.Dispose() }
    }
    return $null
}

function Show-VyapaarBackendConnections {
    param([int]$Port = 8000)
    Write-Host ''
    Write-Host 'VYAPAAR AI - CURRENT PHONE CONNECTION ADDRESSES'
    try { $endpoints = @(Get-VyapaarBackendEndpoints -Port $Port) }
    catch { Write-Warning 'Could not enumerate adapters. Run ipconfig and use the IPv4 address of the network shared with your phone.'; $endpoints = @() }
    foreach ($endpoint in $endpoints) {
        Write-Host "[$($endpoint.Kind)] $($endpoint.Alias) (Windows profile: $($endpoint.Profile))"
        Write-Host "  Backend URL: $($endpoint.Url)"
    }
    if ($endpoints.Count -eq 0) { Write-Warning 'No usable connected Wi-Fi/hotspot/Ethernet IPv4 address yet. Connect the laptop and rerun show_backend_connections.bat.' }
    Write-Host 'Use the address for the network shared with the phone, not simply the default Internet adapter.'
    Write-Host 'Phone hotspot -> laptop joins it: use [Wi-Fi].'
    Write-Host 'Windows Mobile Hotspot -> phone joins laptop: use [Laptop hotspot].'
    Write-Host 'Both devices on the same Wi-Fi: use [Wi-Fi]. Ethernet needs a route from the phone.'
    Write-Host 'App: Profile -> Backend URL -> Save & test (or the login connection field).'
    Write-Host 'After a network/IP change, rerun show_backend_connections.bat and update the app URL.'
    Write-Host 'Do NOT use 0.0.0.0, localhost, or the Collection tool-only HTTPS URL in a physical phone app.'
    $health = Get-VyapaarBackendHealth -BaseUrl "http://127.0.0.1:$Port"
    if ($health) { Write-Host 'Local backend health: verified. This PC-only check does not prove phone access.' }
    else { Write-Host 'Local backend health: not verified yet. Start the backend if it is stopped.' }
    Write-Host "Phone browser check: chosen Backend URL + api/health (port $Port)."
    Write-Host 'Use trusted networks. Firewall/guest isolation can block devices; no firewall or DNS settings are changed.'
    Write-Host ''
}

if (-not $Library) { Show-VyapaarBackendConnections -Port $Port }
