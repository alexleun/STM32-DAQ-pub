# Build (if needed), flash and capture serial output in one step.
#
#   .\scripts\run.ps1
#   .\scripts\run.ps1 -Config Release -Seconds 10
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Config = 'Debug',

    [int]$Seconds = 8,

    [string]$Port = '',

    [string]$BoardIp = ''
)

$ErrorActionPreference = 'Stop'

& "$PSScriptRoot\flash.ps1" -Config $Config -BoardIp $BoardIp

Write-Host ""
Write-Host "Waiting for the target to boot ..."
Start-Sleep -Seconds 1

& "$PSScriptRoot\monitor.ps1" -Port $Port -Seconds $Seconds
