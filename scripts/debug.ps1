# Interactive debugging with OpenOCD + arm-none-eabi-gdb.
#
#   .\scripts\debug.ps1
#   .\scripts\debug.ps1 -Config Release
#
# OpenOCD exposes GDB on localhost:3333 and a telnet monitor on localhost:4444.
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Config = 'Debug',

    [int]$GdbPort = 3333,

    [switch]$NoBuild,

    [switch]$Batch
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

$BuildDir = Join-Path $ProjectRoot "build\$Config"
$elf      = Join-Path $BuildDir 'STM32_DAQ.elf'

if (-not (Test-Path $elf) -and -not $NoBuild) {
    & "$PSScriptRoot\build.ps1" -Config $Config
}
if (-not (Test-Path $elf)) {
    throw "ELF not found: $elf"
}

$logFile = Join-Path $BuildDir 'openocd.log'
$ocdArgs = @(
    '-s', $env:STM32_OPENOCD_SCRIPTS,
    '-f', (Join-Path $ProjectRoot 'openocd.cfg'),
    '-l', $logFile
)

Write-Host "Starting OpenOCD ..."
$ocd = Start-Process -FilePath $env:STM32_OPENOCD -ArgumentList $ocdArgs -PassThru -WindowStyle Hidden

# Wait until GDB can connect.
$connected = $false
$deadline = (Get-Date).AddSeconds(10)
while ((Get-Date) -lt $deadline) {
    try {
        $client = New-Object System.Net.Sockets.TcpClient('127.0.0.1', $GdbPort)
        $client.Close()
        $connected = $true
        break
    } catch {
        Start-Sleep -Milliseconds 200
    }
}

if (-not $connected) {
    if (Test-Path $logFile) { Get-Content $logFile | Select-Object -Last 30 }
    if ($ocd -and -not $ocd.HasExited) { Stop-Process -Id $ocd.Id -Force -ErrorAction SilentlyContinue }
    throw "OpenOCD did not open GDB port $GdbPort."
}

Write-Host "OpenOCD ready. Starting GDB (breakpoint at main) ..."
Write-Host "Useful: continue | next | step | bt | info registers | monitor reset halt"
try {
    $gdbArgs = @()
    if ($Batch) { $gdbArgs += '-batch' }
    $gdbArgs += $elf
    $gdbArgs += @(
        '-ex', 'set pagination off',
        '-ex', "target extended-remote localhost:$GdbPort",
        '-ex', 'monitor reset halt',
        '-ex', 'load',
        '-ex', 'break main',
        '-ex', 'monitor reset halt',
        '-ex', 'continue'
    )
    if ($Batch) {
        $gdbArgs += @('-ex', 'bt', '-ex', 'info registers pc')
    }

    $ErrorActionPreference = 'Continue'
    & $env:STM32_GDB @gdbArgs
} finally {
    $ErrorActionPreference = 'Stop'
    if ($ocd -and -not $ocd.HasExited) {
        Stop-Process -Id $ocd.Id -Force -ErrorAction SilentlyContinue
    }
}
