# Read the ST-LINK virtual COM port (USART3).
#
#   .\scripts\monitor.ps1
#   .\scripts\monitor.ps1 -Seconds 30
#   .\scripts\monitor.ps1 -Port COM4 -Baud 115200
param(
    [string]$Port = '',
    [int]$Baud = 115200,
    [int]$Seconds = 15
)

$ErrorActionPreference = 'Stop'

# The ST-LINK VCP enumerates as COM4 on some boards and COM5 on others.
# If no port is supplied, find the ST-Link Virtual COM Port automatically.
if ([string]::IsNullOrWhiteSpace($Port)) {
    $vpcs = @(Get-CimInstance Win32_SerialPort -ErrorAction SilentlyContinue |
              Where-Object { $_.Description -match 'STLink Virtual COM Port' })
    if ($vpcs.Count -eq 1) {
        $Port = $vpcs[0].DeviceID
    } elseif ($vpcs.Count -gt 1) {
        $list = ($vpcs | ForEach-Object { $_.DeviceID }) -join ', '
        throw "Multiple ST-LINK VCPs found ($list). Pass -Port COMx to choose the board."
    }
}

if ([string]::IsNullOrWhiteSpace($Port)) {
    Write-Host "Available serial ports: $([System.IO.Ports.SerialPort]::GetPortNames() -join ', ')"
    throw "No ST-LINK virtual COM port found. Run probe.cmd and pass -Port COMx."
}

if (-not ([System.IO.Ports.SerialPort]::GetPortNames() -contains $Port)) {
    Write-Host "Available serial ports: $([System.IO.Ports.SerialPort]::GetPortNames() -join ', ')"
    throw "Port $Port not found. The NUCLEO ST-LINK VCP is usually COM4 or COM5."
}

$serial = New-Object System.IO.Ports.SerialPort($Port, $Baud, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$serial.NewLine = "`r`n"
$serial.ReadTimeout = 250
$serial.DtrEnable = $true

Write-Host "Listening on $Port @ $Baud (Ctrl+C to stop) ..."
$serial.Open()
$serial.DiscardInBuffer()

try {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ($Seconds -le 0 -or (Get-Date) -lt $deadline) {
        try {
            $text = $serial.ReadExisting()
            if ($text.Length -gt 0) {
                Write-Host -NoNewline $text
            } else {
                Start-Sleep -Milliseconds 20
            }
        } catch [System.TimeoutException] {
            # No data in this window; keep polling.
        }
    }
} finally {
    $serial.Close()
    Write-Host ""
    Write-Host "Closed $Port."
}
