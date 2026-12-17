# Package prebuilt firmware binaries for a GitHub release.
#
#   build.cmd -BoardIp 192.168.1.50
#   .\scripts\package-firmware.ps1
#
# Output:
#   dist\STM32-DAQ-firmware-<version>\      (folder)
#   dist\STM32-DAQ-firmware-<version>.zip   (release asset)
param(
    [ValidateSet('Debug', 'Release')]
    [string]$Config = 'Debug',
    [string]$BoardIp = '192.168.1.50'
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BuildDir = Join-Path $ProjectRoot "build\$Config"

$init = Get-Content (Join-Path $ProjectRoot 'host\stm32daq\__init__.py') -Raw
if ($init -notmatch '(?m)^__version__\s*=\s*"([^"]+)"') {
    throw 'Cannot find __version__ in host\stm32daq\__init__.py'
}
$Version = $Matches[1]

$cache = Join-Path $BuildDir 'CMakeCache.txt'
if (Test-Path $cache) {
    $line = Select-String -Path $cache -Pattern '^DAQ_BOARD_IP:STRING=(\d+)$' | Select-Object -First 1
    if ($line) {
        $value = [int64]$line.Matches[0].Groups[1].Value
        $builtIp = '{0}.{1}.{2}.{3}' -f (($value -shr 24) -band 255), (($value -shr 16) -band 255), (($value -shr 8) -band 255), ($value -band 255)
        if ($builtIp -ne $BoardIp) {
            throw "Build output is for $builtIp, not $BoardIp. Rebuild with: build.cmd -Config $Config -BoardIp $BoardIp"
        }
    }
}

$artifacts = @('STM32_DAQ.bin', 'STM32_DAQ.hex', 'STM32_DAQ.elf')
foreach ($name in $artifacts) {
    $path = Join-Path $BuildDir $name
    if (-not (Test-Path $path)) {
        throw "Missing $path. Run: build.cmd -Config $Config -BoardIp $BoardIp"
    }
}

$ReleaseName = if ($BoardIp -eq '192.168.1.50') {
    "STM32-DAQ-firmware-$Version"
} else {
    "STM32-DAQ-firmware-$Version-$BoardIp"
}
$Dist = Join-Path $ProjectRoot 'dist'
$ReleaseDir = Join-Path $Dist $ReleaseName
$Archive = Join-Path $Dist "$ReleaseName.zip"
if (Test-Path $ReleaseDir) { Remove-Item $ReleaseDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

foreach ($name in $artifacts) {
    Copy-Item (Join-Path $BuildDir $name) (Join-Path $ReleaseDir $name)
}
foreach ($name in @('LICENSE', 'THIRD_PARTY_NOTICES.md')) {
    $source = Join-Path $ProjectRoot $name
    if (Test-Path $source) {
        Copy-Item $source (Join-Path $ReleaseDir $name)
    }
}

$readme = @"
STM32-DAQ firmware $Version
Board IPv4: $BoardIp

Files
-----
STM32_DAQ.bin   raw image for the NOD_F746ZG MBED drag-and-drop drive
STM32_DAQ.hex   Intel HEX for STM32CubeProgrammer / ST-LINK SWD
STM32_DAQ.elf   ELF with symbols for OpenOCD/GDB debugging
SHA256SUMS.txt  checksums of the images

Flash option A - MBED drag-and-drop
-----------------------------------
1. Connect the board by USB (CN1). A drive named NOD_F746ZG appears (E:, F:, ...).
2. Copy STM32_DAQ.bin to the root of that drive.
3. The board resets automatically; the drive disappears and reappears.

Flash option B - SWD with STM32CubeProgrammer
---------------------------------------------
  STM32_Programmer_CLI -c port=SWD -w STM32_DAQ.hex -v -rst

Verify
------
- Set the host wired NIC to 192.168.1.106/24, then ping $BoardIp.
- Serial console: 115200 8N1 on the ST-LINK COM port; expect the banner and
  status lines every 2 s.
- UDP control port 5000: sending ``DIO`` returns
  ``DIO dir=0000 out=0000 in=0000 pull=down``.
- UDP data port 5001: ~250 packets/s after START in the host app.

This image is built for board IPv4 $BoardIp. For another address, build from
source with: build.cmd -BoardIp <address>

Original project code is MIT-licensed (see LICENSE). The binary links ST HAL,
CMSIS, LAN8742 BSP and LwIP components; see THIRD_PARTY_NOTICES.md.
"@
$readme | Set-Content -Path (Join-Path $ReleaseDir 'README.txt') -Encoding ASCII

$lines = foreach ($name in @('STM32_DAQ.bin', 'STM32_DAQ.hex', 'STM32_DAQ.elf')) {
    $hash = (Get-FileHash (Join-Path $ReleaseDir $name) -Algorithm SHA256).Hash.ToLower()
    "$hash  $name"
}
$lines | Set-Content -Path (Join-Path $ReleaseDir 'SHA256SUMS.txt') -Encoding ASCII

if (Test-Path $Archive) { Remove-Item $Archive -Force }
Compress-Archive -Path $ReleaseDir -DestinationPath $Archive -Force
$sizeMb = (Get-Item $Archive).Length / 1024 / 1024
Write-Host "firmware folder: $ReleaseDir"
Write-Host ("firmware archive: $Archive ({0:N2} MB)" -f $sizeMb)
