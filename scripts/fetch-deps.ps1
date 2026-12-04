# fetch-deps.ps1 - copy the STM32CubeF7 libraries from your own ST installation.
#
# The repository does not redistribute STMicroelectronics' HAL, CMSIS, BSP or
# LwIP sources. This script copies them from the STM32CubeF7 package that
# STM32CubeIDE / STM32CubeMX installed on this machine.
#
# Only the HAL modules used by this firmware are copied; the package also ships
# template files and modules that do not compile with this project's
# stm32f7xx_hal_conf.h.
#
# Usage:
#   fetch-deps.cmd
#   powershell -ExecutionPolicy Bypass -File scripts\fetch-deps.ps1

$ErrorActionPreference = 'Stop'

$ProjectRoot = Split-Path -Parent $PSScriptRoot

# HAL modules compiled by CMakeLists.txt (the set a CubeMX project enables).
$HalSources = @(
    'stm32f7xx_hal.c',
    'stm32f7xx_hal_adc.c',
    'stm32f7xx_hal_adc_ex.c',
    'stm32f7xx_hal_cortex.c',
    'stm32f7xx_hal_dac.c',
    'stm32f7xx_hal_dac_ex.c',
    'stm32f7xx_hal_dma.c',
    'stm32f7xx_hal_dma_ex.c',
    'stm32f7xx_hal_eth.c',
    'stm32f7xx_hal_exti.c',
    'stm32f7xx_hal_flash.c',
    'stm32f7xx_hal_flash_ex.c',
    'stm32f7xx_hal_gpio.c',
    'stm32f7xx_hal_i2c.c',
    'stm32f7xx_hal_i2c_ex.c',
    'stm32f7xx_hal_pcd.c',
    'stm32f7xx_hal_pcd_ex.c',
    'stm32f7xx_hal_pwr.c',
    'stm32f7xx_hal_pwr_ex.c',
    'stm32f7xx_hal_rcc.c',
    'stm32f7xx_hal_rcc_ex.c',
    'stm32f7xx_hal_tim.c',
    'stm32f7xx_hal_tim_ex.c',
    'stm32f7xx_hal_uart.c',
    'stm32f7xx_hal_uart_ex.c',
    'stm32f7xx_ll_usb.c'
)

function Find-Package {
    $candidates = @()

    if ($env:STM32CUBE_FW_F7) {
        $candidates += $env:STM32CUBE_FW_F7
    }

    $repository = Join-Path $env:USERPROFILE 'STM32Cube\Repository'
    if (Test-Path $repository) {
        $candidates += Get-ChildItem $repository -Directory -Filter 'STM32Cube_FW_F7_*' |
            Sort-Object Name -Descending |
            ForEach-Object { $_.FullName }
    }

    $candidates += @(
        (Join-Path $env:LOCALAPPDATA 'STM32Cube\Repository\STM32Cube_FW_F7_V1.17.4'),
        'C:\Program Files\STMicroelectronics\STM32Cube\Repository\STM32Cube_FW_F7_V1.17.4',
        'D:\Program Files\STMicroelectronics\STM32Cube\Repository\STM32Cube_FW_F7_V1.17.4'
    )

    foreach ($candidate in $candidates) {
        if (-not $candidate) { continue }
        if (Test-Path (Join-Path $candidate 'Drivers\STM32F7xx_HAL_Driver')) {
            return $candidate
        }
    }
    return $null
}

function Copy-Tree([string]$From, [string]$To) {
    if (Test-Path $To) { Remove-Item -Path $To -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $To | Out-Null
    Copy-Item -Path (Join-Path $From '*') -Destination $To -Recurse -Force
}

$package = Find-Package
if (-not $package) {
    throw @'
STM32CubeF7 package not found.

Install it once (STM32CubeIDE or STM32CubeMX can download it), or set
STM32CUBE_FW_F7 to the package folder, for example:

  set STM32CUBE_FW_F7=C:\Users\<you>\STM32Cube\Repository\STM32Cube_FW_F7_V1.17.4
'@
}

Write-Host "Using STM32CubeF7 package: $package"

# HAL: all headers and license, but only the modules this project uses.
$halSource = Join-Path $package 'Drivers\STM32F7xx_HAL_Driver'
$halTarget = Join-Path $ProjectRoot 'Drivers\STM32F7xx_HAL_Driver'
if (Test-Path $halTarget) { Remove-Item -Path $halTarget -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $halTarget 'Src') | Out-Null
Copy-Item (Join-Path $halSource 'Inc') -Destination $halTarget -Recurse -Force
Copy-Item (Join-Path $halSource 'LICENSE.txt') -Destination $halTarget -Force
foreach ($file in $HalSources) {
    $source = Join-Path $halSource "Src\$file"
    if (-not (Test-Path $source)) { throw "Package is missing HAL source $file" }
    Copy-Item $source -Destination (Join-Path $halTarget 'Src') -Force
}
Write-Host '  copied Drivers\STM32F7xx_HAL_Driver (selected modules)'

Copy-Tree (Join-Path $package 'Drivers\CMSIS') (Join-Path $ProjectRoot 'Drivers\CMSIS')
Write-Host '  copied Drivers\CMSIS'

Copy-Tree (Join-Path $package 'Drivers\BSP\Components\lan8742') (Join-Path $ProjectRoot 'Drivers\BSP\Components\lan8742')
Write-Host '  copied Drivers\BSP\Components\lan8742'

Copy-Tree (Join-Path $package 'Middlewares\Third_Party\LwIP') (Join-Path $ProjectRoot 'Middlewares\Third_Party\LwIP')
Write-Host '  copied Middlewares\Third_Party\LwIP'

Write-Host 'Done. Drivers/ and Middlewares/ are local only and ignored by git.'
