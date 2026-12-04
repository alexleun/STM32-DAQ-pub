# Regenerate CubeMX-owned sources for the current DAQBoard.ioc.
#
#   .\scripts\cubemx.ps1 -DryRun    # show what would change
#   .\scripts\cubemx.ps1            # generate and sync
#
# The script runs CubeMX headlessly against a copy of the project (so USER CODE
# sections in Core/ and LWIP/ are preserved), then syncs Core/, LWIP/,
# Middlewares/, .mxproject and the .ioc back.
#
# NOTE: CubeMX 6.18 still opens a confirmation window even with -q. Watch the
# screen and click OK/Yes; the script waits for it (TimeoutSec, default 900 s)
# and prints a reminder every 20 s while waiting.
#
# Drivers/ is intentionally NOT synced. ADC1/TIM2/DMA2 are represented in the
# .ioc, so CubeMX keeps the ADC/TIM HAL modules and sources enabled; no manual
# restoration is needed.
param(
    [switch]$DryRun,
    [int]$TimeoutSec = 900
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

if (-not (Test-Path $env:STM32CUBEMX)) {
    throw "STM32CubeMX not found: $env:STM32CUBEMX"
}

$Work = Join-Path $ProjectRoot 'build\cubemx-sync'
$Gen  = Join-Path $Work 'DAQBoard'

if (Test-Path $Work) {
    Remove-Item $Work -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $Gen | Out-Null

Copy-Item (Join-Path $ProjectRoot 'DAQBoard.ioc') $Gen -Force
Copy-Item (Join-Path $ProjectRoot 'Core')        $Gen -Recurse
Copy-Item (Join-Path $ProjectRoot 'LWIP')        $Gen -Recurse
Copy-Item (Join-Path $ProjectRoot '.mxproject')  $Gen -Force

$script = @"
config load $Gen\DAQBoard.ioc
project toolchain CMake
project path $Work
project name DAQBoard
project generate
exit
"@
Set-Content (Join-Path $Work 'gen.txt') $script -Encoding ASCII

Write-Host "Running STM32CubeMX headless ..."
Start-Process -FilePath $env:STM32CUBEMX -ArgumentList @('-q', (Join-Path $Work 'gen.txt')) | Out-Null

$deadline = (Get-Date).AddSeconds($TimeoutSec)
$ready = $false
$lastHint = Get-Date
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
    if ((Test-Path (Join-Path $Gen 'CMakeLists.txt')) -and
        (Test-Path (Join-Path $Gen 'Core\Src\main.c')) -and
        (Test-Path (Join-Path $Gen 'LWIP\App\lwip.c'))) {
        $ready = $true
        break
    }
    if (((Get-Date) - $lastHint).TotalSeconds -ge 20) {
        $lastHint = Get-Date
        Write-Host "  ...waiting: if a STM32CubeMX window is open asking for confirmation, click OK/Yes."
    }
}

if (-not $ready) {
    throw ("CubeMX did not finish within $TimeoutSec s. A confirmation dialog may be " +
           "waiting for a click, or CubeMX failed. Inspect $Work and the CubeMX window.")
}

# Let the last files settle.
Start-Sleep -Seconds 2

$main = Get-Content (Join-Path $Gen 'Core\Src\main.c') -Raw
if (($main -notmatch 'App_Init') -or ($main -notmatch 'MX_LWIP_Init')) {
    throw "Generated main.c lost the application USER CODE (App_Init/MX_LWIP_Init). Aborting sync."
}

function Get-TreeHashes {
    param([string]$Root)
    $map = @{}
    if (Test-Path $Root) {
        Get-ChildItem $Root -Recurse -File | ForEach-Object {
            $rel = $_.FullName.Substring($Root.Length).TrimStart('\')
            $map[$rel] = (Get-FileHash $_.FullName -Algorithm SHA256).Hash
        }
    }
    return $map
}

$syncDirs = @('Core', 'LWIP', 'Middlewares')
$syncFiles = @('.mxproject', 'DAQBoard.ioc')

if ($DryRun) {
    $changes = New-Object System.Collections.Generic.List[string]

    foreach ($dir in $syncDirs) {
        $old = Get-TreeHashes (Join-Path $ProjectRoot $dir)
        $new = Get-TreeHashes (Join-Path $Gen $dir)
        foreach ($key in $new.Keys) {
            if (-not $old.ContainsKey($key)) {
                $changes.Add("ADD $dir\$key")
            } elseif ($old[$key] -ne $new[$key]) {
                $changes.Add("CHG $dir\$key")
            }
        }
        foreach ($key in $old.Keys) {
            if (-not $new.ContainsKey($key)) {
                $changes.Add("DEL $dir\$key")
            }
        }
    }

    foreach ($file in $syncFiles) {
        $oldPath = Join-Path $ProjectRoot $file
        $newPath = Join-Path $Gen $file
        if (-not (Test-Path $oldPath)) {
            $changes.Add("ADD $file")
        } elseif ((Get-FileHash $oldPath).Hash -ne (Get-FileHash $newPath).Hash) {
            $changes.Add("CHG $file")
        }
    }

    Write-Host ""
    Write-Host "Dry run: $($changes.Count) path(s) would change"
    $changes | Select-Object -First 40 | ForEach-Object { Write-Host "  $_" }
    if ($changes.Count -gt 40) {
        Write-Host "  ... $($changes.Count - 40) more"
    }
    return
}

foreach ($dir in $syncDirs) {
    $dst = Join-Path $ProjectRoot $dir
    if (Test-Path $dst) {
        Remove-Item $dst -Recurse -Force
    }
    Copy-Item (Join-Path $Gen $dir) $dst -Recurse
}

foreach ($file in $syncFiles) {
    Copy-Item (Join-Path $Gen $file) (Join-Path $ProjectRoot $file) -Force
}

Write-Host ""
Write-Host "CubeMX sync complete."
Write-Host "  Core/, LWIP/, Middlewares/, .mxproject and DAQBoard.ioc updated."
Write-Host "  Drivers/ left untouched."
Write-Host "  Re-run build.cmd, then flash.cmd and monitor.cmd."
