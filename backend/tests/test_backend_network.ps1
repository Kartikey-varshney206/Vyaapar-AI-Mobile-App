$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path $PSScriptRoot -Parent) 'show_backend_connections.ps1') -Library
$script:passed = 0
function Assert-True([bool]$Condition, [string]$Message) { if (-not $Condition) { throw $Message } }
function Test-Case([string]$Name, [scriptblock]$Body) { & $Body; $script:passed++; Write-Host "PASS: $Name" }
function Adapter($Index, $Name, $Description, $Medium, $Hardware, $Status = 'Up') {
    [pscustomobject]@{ifIndex=$Index; Name=$Name; InterfaceDescription=$Description; NdisPhysicalMedium=$Medium; HardwareInterface=$Hardware; Status=$Status}
}
function Address($Index, $IP, $State = 'Preferred') {
    [pscustomobject]@{InterfaceIndex=$Index; IPAddress=$IP; AddressState=$State}
}
$adapters = @(
    (Adapter 1 'Sans fil' 'Intel Wireless' 9 $true),
    (Adapter 2 'Cable LAN' 'Realtek PCIe GbE' 14 $true),
    (Adapter 3 'Localized AP name' 'Microsoft Wi-Fi Direct Virtual Adapter' 0 $false),
    (Adapter 4 'VPN interface' 'Tailscale Tunnel' 0 $true),
    (Adapter 5 'VM network' 'Hyper-V Virtual Ethernet Adapter' 14 $true),
    (Adapter 6 'Phone USB' 'Remote NDIS Compatible Device' 0 $true),
    (Adapter 7 'Bluetooth' 'Bluetooth Network Adapter' 0 $true),
    (Adapter 8 'Disconnected Wi-Fi' 'Intel Wireless' 9 $true 'Disconnected'),
    (Adapter 9 'WAN' 'WAN Miniport (IP)' 14 $true)
)
$addresses = @(
    (Address 1 '192.168.43.22'), (Address 2 '192.0.2.10'),
    (Address 3 '192.168.137.1'), (Address 4 '100.64.0.4'),
    (Address 5 '192.168.56.1'), (Address 6 '192.168.201.10'),
    (Address 7 '192.168.14.2'), (Address 8 '192.168.1.23'), (Address 9 '10.64.0.1'),
    (Address 1 '169.254.3.4'), (Address 1 '127.0.0.1'), (Address 1 '0.0.0.0'),
    (Address 1 '224.0.0.1'), (Address 1 'fe80::1'), (Address 1 'invalid'),
    (Address 1 '192.168.43.23' 'Tentative'), (Address 1 '192.168.43.22')
)
Test-Case 'Supports Wi-Fi, laptop hotspot, Ethernet and USB tether together' {
    $r = @(Select-VyapaarBackendEndpoints $adapters $addresses)
    Assert-True ($r.Count -eq 4) 'Expected exactly four usable URLs'
    Assert-True ($r.Kind -contains 'Wi-Fi') 'Wi-Fi missing'
    Assert-True ($r.Kind -contains 'Laptop hotspot') 'Wi-Fi Direct mobile hotspot missing'
    Assert-True ($r.Kind -contains 'Ethernet / LAN') 'Ethernet missing'
    Assert-True ($r.Kind -contains 'USB tether / Ethernet') 'USB tether missing'
}
Test-Case 'Excludes loopback, APIPA, invalid, tentative, disconnected, VPN and VM addresses' {
    $r = @(Select-VyapaarBackendEndpoints $adapters $addresses)
    Assert-True (($r.IPAddress -join ',') -eq '192.168.43.22,192.168.137.1,192.0.2.10,192.168.201.10') 'Invalid interface or duplicate leaked into URLs'
}
Test-Case 'Localized adapter alias is not used to identify Wi-Fi' {
    $r = @(Select-VyapaarBackendEndpoints $adapters @((Address 1 '192.168.43.22')))
    Assert-True ($r[0].Kind -eq 'Wi-Fi' -and $r[0].Alias -eq 'Sans fil') 'Localized Wi-Fi was not recognized'
}
Test-Case 'New DHCP subnet replaces old addresses with no cached fixed IP' {
    $r = @(Select-VyapaarBackendEndpoints $adapters @((Address 1 '192.168.123.77')))
    Assert-True ($r.Count -eq 1 -and $r[0].Url -eq 'http://192.168.123.77:8000/') 'DHCP change not reflected'
}
Test-Case 'Ethernet works without a Wi-Fi adapter or a default-route assumption' {
    $r = @(Select-VyapaarBackendEndpoints @($adapters[1]) @((Address 2 '192.0.2.10')))
    Assert-True ($r.Count -eq 1 -and $r[0].Kind -eq 'Ethernet / LAN') 'Ethernet-only configuration failed'
}
Test-Case 'Offline or unassigned networks return no fabricated URL' {
    $r = @(Select-VyapaarBackendEndpoints @() @())
    Assert-True ($r.Count -eq 0) 'Offline network fabricated a URL'
    $r = @(Select-VyapaarBackendEndpoints $adapters @((Address 1 '169.254.3.4')))
    Assert-True ($r.Count -eq 0) 'Unassigned Wi-Fi exposed an APIPA URL'
}
Test-Case 'Port parameter is reflected in generated URLs' {
    $r = @(Select-VyapaarBackendEndpoints $adapters @((Address 1 '192.168.43.22')) -Port 8123)
    Assert-True ($r[0].Url -eq 'http://192.168.43.22:8123/') 'Custom port was ignored'
}
Test-Case 'Windows profile is reported without changing its classification' {
    $profiles = @([pscustomobject]@{InterfaceIndex=2; NetworkCategory='Public'})
    $r = @(Select-VyapaarBackendEndpoints $adapters @((Address 2 '192.0.2.10')) $profiles)
    Assert-True ($r[0].Profile -eq 'Public') 'Existing network profile not reported'
}
Write-Host "All $script:passed network selection checks passed. No network settings or services changed."
