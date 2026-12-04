# Flash the firmware.
#
# Primary path : STM32_Programmer_CLI over SWD (ST-LINK).
# Fallback path: copy the .bin to the NUCLEO's MBED drive (E: by default).
#
#   .\scripts\flash.ps1
#   .\scripts\flash.ps1 -Config Release
#   .\scripts\flash.ps1 -MbedOnly
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Config = 'Debug',

    [string]$Drive = 'E:',

    [string]$BoardIp = '',

    [string]$StlinkSn = '',

    [switch]$MbedOnly
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

$BuildDir = Join-Path $ProjectRoot "build\$Config"
$elf      = Join-Path $BuildDir 'STM32_DAQ.elf'
$bin      = Join-Path $BuildDir 'STM32_DAQ.bin'

if ($BoardIp) {
    Write-Host "Rebuilding for board IP $BoardIp ..."
    & "$PSScriptRoot\build.ps1" -Config $Config -BoardIp $BoardIp
}
elseif (-not (Test-Path $elf)) {
    Write-Host "Firmware not built yet; building $Config ..."
    & "$PSScriptRoot\build.ps1" -Config $Config
}

function Invoke-MbedFlash {
    $driveRoot = "$Drive\"
    $mbedMarker = Join-Path $driveRoot 'MBED.HTM'

    if (-not (Test-Path $mbedMarker)) {
        throw "MBED drive not found at $Drive. Connect CN1 (ST-LINK USB) and check the drive letter."
    }

    $failFile = Join-Path $driveRoot 'FAIL.TXT'
    if (Test-Path $failFile) { Remove-Item $failFile -Force }

    Write-Host "Copying $bin to $Drive (MBED drag-and-drop) ..."
    Copy-Item $bin (Join-Path $driveRoot 'STM32-DAQ.bin') -Force

    # The ST-LINK unmounts/remounts the volume while programming.
    Start-Sleep -Seconds 2
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline -and -not (Test-Path $mbedMarker)) {
        Start-Sleep -Milliseconds 250
    }

    if (-not (Test-Path $mbedMarker)) {
        throw "MBED drive did not come back at $Drive after programming."
    }

    if (Test-Path $failFile) {
        $reason = Get-Content $failFile -Raw
        throw "MBED programming failed:`n$reason"
    }

    Write-Host "Flashed via MBED drive: $Drive"
}

if (-not $MbedOnly) {
    $upgrade = Get-Process -ErrorAction SilentlyContinue |
               Where-Object { $_.MainWindowTitle -like '*STLinkUpgrade*' }
    if ($upgrade) {
        Write-Warning "STLinkUpgrade is open. It owns the ST-LINK and blocks all other tools; close it first."
    }

    Write-Host "Trying SWD programming via ST-LINK ..."
    $programmerArgs = @(
        '-c', 'port=SWD', 'mode=UR', 'reset=HWrst'
    )
    if ($StlinkSn) {
        $programmerArgs += "sn=$StlinkSn"
        Write-Host "Using ST-LINK SN $StlinkSn"
    }
    $programmerArgs += @('-w', $elf, '-v', '-rst')
    $ErrorActionPreference = 'Continue'
    & $env:STM32_CUBE_PROGRAMMER_CLI @programmerArgs
    $swdExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'

    if ($swdExit -eq 0) {
        Write-Host "Flashed via SWD (STM32CubeProgrammer)."
        return
    }

    Write-Warning "STM32CubeProgrammer failed; trying OpenOCD ..."
    $elfTcl = $elf.Replace('\', '/')
    $ErrorActionPreference = 'Continue'
    & $env:STM32_OPENOCD -s $env:STM32_OPENOCD_SCRIPTS -f (Join-Path $ProjectRoot 'openocd.cfg') `
        -c "program `"$elfTcl`" verify" -c "reset run" -c "exit"
    $ocdExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'

    if ($ocdExit -eq 0) {
        Write-Host "Flashed via SWD (OpenOCD)."
        return
    }

    Write-Warning "SWD programming failed (is the target powered and is JP1/IDD fitted?)."
    if ($StlinkSn) {
        throw "SWD programming failed for ST-LINK $StlinkSn. To use the matching MBED drive, run: flash.cmd -MbedOnly -Drive <letter>"
    }
    Write-Warning "Falling back to the MBED drag-and-drop interface."
}

Invoke-MbedFlash
