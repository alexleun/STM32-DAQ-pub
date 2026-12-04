# Configure the host Ethernet adapter for the isolated DAQ LAN.
# Must be run as Administrator (host-ip.cmd self-elevates).
#
#   .\scripts\host-ip.ps1
#   .\scripts\host-ip.ps1 -Ip 192.168.1.106 -PrefixLength 24
#   .\scripts\host-ip.ps1 -Remove
param(
    [string]$Ip = '192.168.1.106',
    [int]$PrefixLength = 24,
    [string]$InterfaceDescription = 'Realtek*',
    [string]$Gateway = '',
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    $argList = @(
        '-NoProfile', '-ExecutionPolicy', 'Bypass',
        '-File', $PSCommandPath,
        '-Ip', $Ip,
        '-PrefixLength', "$PrefixLength",
        '-InterfaceDescription', $InterfaceDescription
    )
    if ($Gateway) { $argList += @('-Gateway', $Gateway) }
    if ($Remove)  { $argList += '-Remove' }

    Start-Process powershell -Verb RunAs -ArgumentList $argList
    return
}

$adapter = Get-NetAdapter | Where-Object {
    ($_.InterfaceDescription -like $InterfaceDescription) -and ($_.Status -eq 'Up')
} | Select-Object -First 1

if (-not $adapter) {
    throw "No Up adapter matching '$InterfaceDescription'. Run Get-NetAdapter and pass -InterfaceDescription."
}

$ifIndex = $adapter.ifIndex
Write-Host "Adapter: $($adapter.Name)  ifIndex=$ifIndex  $($adapter.LinkSpeed)"

if ($Remove) {
    $existing = Get-NetIPAddress -InterfaceIndex $ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
                Where-Object { $_.IPAddress -eq $Ip }
    if ($existing) {
        Remove-NetIPAddress -InterfaceIndex $ifIndex -IPAddress $Ip -Confirm:$false
        Write-Host "Removed $Ip from ifIndex $ifIndex"
    } else {
        Write-Host "No static address $Ip on ifIndex $ifIndex"
    }
    return
}

$existing = Get-NetIPAddress -InterfaceIndex $ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -eq $Ip }

if (-not $existing) {
    if ($Gateway) {
        New-NetIPAddress -InterfaceIndex $ifIndex -IPAddress $Ip -PrefixLength $PrefixLength -DefaultGateway $Gateway | Out-Null
    } else {
        New-NetIPAddress -InterfaceIndex $ifIndex -IPAddress $Ip -PrefixLength $PrefixLength | Out-Null
    }
    Write-Host "Added $Ip/$PrefixLength to ifIndex $ifIndex"
} else {
    Write-Host "$Ip already configured on ifIndex $ifIndex"
}

Get-NetIPAddress -InterfaceIndex $ifIndex -AddressFamily IPv4 |
    Sort-Object IPAddress |
    Format-Table IPAddress, PrefixLength, AddressFamily, PrefixOrigin -AutoSize
