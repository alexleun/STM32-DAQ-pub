# Remove all build output.
param(
    [switch]$All
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\env.ps1"

$BuildRoot = Join-Path $ProjectRoot 'build'
if (Test-Path $BuildRoot) {
    Remove-Item $BuildRoot -Recurse -Force
    Write-Host "Removed $BuildRoot"
} else {
    Write-Host "Nothing to clean."
}
