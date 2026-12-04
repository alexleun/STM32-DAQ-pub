# Configure and build the firmware with CMake + Ninja.
#
#   .\scripts\build.ps1
#   .\scripts\build.ps1 -Config Release
#   .\scripts\build.ps1 -Clean
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Config = 'Debug',

    [switch]$Clean,

    [string]$BoardIp = ''
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

$BuildDir = Join-Path $ProjectRoot "build\$Config"

if ($Clean -and (Test-Path $BuildDir)) {
    Write-Host "Removing $BuildDir"
    Remove-Item $BuildDir -Recurse -Force
}

Write-Host "Configuring ($Config) ..."
$ipArgs = @()
if ($BoardIp) {
    $bytes = [System.Net.IPAddress]::Parse($BoardIp).GetAddressBytes()
    $ipInt = ([uint32]$bytes[0] * 16777216) + ([uint32]$bytes[1] * 65536) + ([uint32]$bytes[2] * 256) + [uint32]$bytes[3]
    $ipArgs += "-DDAQ_BOARD_IP=$ipInt"
    Write-Host "Board IP: $BoardIp"
}

$ErrorActionPreference = 'Continue'
& $env:STM32_CMAKE -S $ProjectRoot -B $BuildDir -G Ninja "-DCMAKE_BUILD_TYPE=$Config" @ipArgs
$configureExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($configureExit -ne 0) { throw "CMake configure failed ($configureExit)" }

Write-Host "Building ..."
$ErrorActionPreference = 'Continue'
& $env:STM32_CMAKE --build $BuildDir --parallel
$buildExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($buildExit -ne 0) { throw "Build failed ($buildExit)" }

$elf = Join-Path $BuildDir 'STM32_DAQ.elf'
Write-Host ""
Write-Host "Built: $elf"
