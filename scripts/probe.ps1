# Inspect the connected ST-LINK probe and serial ports.
# Useful first step when flashing/debugging does not work.
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

Write-Host "=== ST-LINK probes ==="
$ErrorActionPreference = 'Continue'
& $env:STM32_CUBE_PROGRAMMER_CLI -l
$ErrorActionPreference = 'Stop'

Write-Host ""
Write-Host "=== Virtual COM ports ==="
[System.IO.Ports.SerialPort]::GetPortNames() | ForEach-Object { Write-Host $_ }

Write-Host ""
Write-Host "=== MBED drives ==="
Get-Volume | Where-Object { $_.DriveType -eq 'Removable' } |
    Format-Table DriveLetter, FileSystemLabel, FileSystem, Size, SizeRemaining -AutoSize

Write-Host ""
Write-Host "=== Conflicting GUI tools ==="
$upgrade = Get-Process -ErrorAction SilentlyContinue |
           Where-Object { $_.MainWindowTitle -like '*STLinkUpgrade*' }
if ($upgrade) {
    Write-Warning "STLinkUpgrade is open ($($upgrade.MainWindowTitle)); it owns the ST-LINK. Close it."
} else {
    Write-Host "None."
}
