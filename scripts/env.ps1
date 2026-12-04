# Toolchain discovery for STM32CubeIDE's bundled tools.
# Dot-source this from other scripts:  . "$PSScriptRoot\env.ps1"
#
# Nothing is installed system-wide; everything comes from the STM32CubeIDE
# installation that is already present on this PC.

$ErrorActionPreference = 'Stop'

$IdeRoot = if ($env:STM32CUBEIDE_ROOT) {
    $env:STM32CUBEIDE_ROOT
} else {
    # Search the usual install roots so the project survives a disk change.
    $roots = @(
        'C:\ST\STM32CubeIDE_2.2.0\STM32CubeIDE',
        'D:\ST\STM32CubeIDE_2.2.0\STM32CubeIDE',
        'C:\Program Files\STMicroelectronics\STM32CubeIDE\STM32CubeIDE',
        'D:\Program Files\STMicroelectronics\STM32CubeIDE\STM32CubeIDE'
    )
    $found = $roots | Where-Object { Test-Path (Join-Path $_ 'plugins') } | Select-Object -First 1
    if (-not $found) {
        throw ("STM32CubeIDE not found. Set STM32CUBEIDE_ROOT. Tried: " + ($roots -join ', '))
    }
    $found
}

$PluginsDir = Join-Path $IdeRoot 'plugins'
if (-not (Test-Path $PluginsDir)) {
    throw "STM32CubeIDE plugins directory not found: $PluginsDir. Set STM32CUBEIDE_ROOT and retry."
}

function Find-StPlugin {
    param([Parameter(Mandatory)][string]$Pattern)

    $plugin = Get-ChildItem -Path $PluginsDir -Directory -Filter $Pattern -ErrorAction SilentlyContinue |
              Sort-Object Name -Descending |
              Select-Object -First 1

    if (-not $plugin) {
        throw "Required STM32CubeIDE plugin not found: $Pattern"
    }
    return $plugin.FullName
}

$GccPlugin      = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.*'
$CmakePlugin    = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.cmake.win32_*'
$NinjaPlugin    = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.ninja.win32_*'
$MakePlugin     = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.make.win32_*'
$OpenOcdPlugin  = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.openocd.win32_*'
$CubeProgPlugin = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.cubeprogrammer.win32_*'
$GdbServerPlugin = Find-StPlugin 'com.st.stm32cube.ide.mcu.externaltools.stlink-gdb-server.win32_*'
$OpenOcdScriptsPlugin = Find-StPlugin 'com.st.stm32cube.ide.mcu.debug.openocd_*'

$GccBin        = Join-Path $GccPlugin 'tools\bin'
$CmakeBin      = Join-Path $CmakePlugin 'tools\bin'
$NinjaBin      = Join-Path $NinjaPlugin 'tools\bin'
$MakeBin       = Join-Path $MakePlugin 'tools\bin'
$OpenOcdBin    = Join-Path $OpenOcdPlugin 'tools\bin'
$CubeProgBin   = Join-Path $CubeProgPlugin 'tools\bin'

$env:STM32_GCC_BIN               = $GccBin
$env:STM32_CMAKE                 = Join-Path $CmakeBin 'cmake.exe'
$env:STM32_NINJA                 = Join-Path $NinjaBin 'ninja.exe'
$env:STM32_OPENOCD               = Join-Path $OpenOcdBin 'openocd.exe'
$env:STM32_CUBE_PROGRAMMER_CLI   = Join-Path $CubeProgBin 'STM32_Programmer_CLI.exe'
$env:STM32_GDB_SERVER            = Join-Path $GdbServerPlugin 'tools\bin\ST-LINK_gdbserver.exe'
$env:STM32_GDB                   = Join-Path $GccBin 'arm-none-eabi-gdb.exe'
$env:STM32_OPENOCD_SCRIPTS       = Join-Path $OpenOcdScriptsPlugin 'resources\openocd\st_scripts'
$env:STM32CUBEMX = if ($env:STM32CUBEMX) {
    $env:STM32CUBEMX
} else {
    # Standalone CubeMX; a per-user install lands under LOCALAPPDATA.
    $mxRoots = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\STM32CubeMX\STM32CubeMX.exe'),
        'C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeMX\STM32CubeMX.exe',
        'D:\Program Files\STMicroelectronics\STM32Cube\STM32CubeMX\STM32CubeMX.exe'
    )
    $mxRoots | Where-Object { Test-Path $_ } | Select-Object -First 1
}
$env:STM32CUBE_FW_F7             = if ($env:STM32CUBE_FW_F7) { $env:STM32CUBE_FW_F7 } else {
    (Join-Path $env:USERPROFILE 'STM32Cube\Repository\STM32Cube_FW_F7_V1.17.4')
}

# Put the bundled tools first so they win over anything else on PATH.
$env:PATH = @($GccBin, $CmakeBin, $NinjaBin, $MakeBin, $OpenOcdBin, $CubeProgBin, $env:PATH) -join ';'

foreach ($tool in @($env:STM32_CMAKE, $env:STM32_NINJA, $env:STM32_CUBE_PROGRAMMER_CLI, $env:STM32_GDB_SERVER)) {
    if (-not (Test-Path $tool)) {
        throw "Expected tool not found: $tool"
    }
}

$ProjectRoot = Split-Path -Parent $PSScriptRoot
