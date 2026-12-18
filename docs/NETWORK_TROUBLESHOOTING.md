# Network Troubleshooting: Using the Host from Another PC

The host application can run on any PC in the board LAN. The host IP is not
fixed: the client binds all interfaces and the board sends samples to the source
IP of the UDP `START` command. This guide covers the common failures when
running `daq ui` on a second PC, including the Windows venv/firewall issue where
the board is reachable but no waveform arrives.

## Quick facts

- Board control UDP port: `5000`.
- Host data UDP ports: `5001-5010` (one port per connected board).
- Default board addresses: `192.168.1.50` (DAQ-01), `192.168.1.51` (DAQ-02).
- Host address: any free address in `192.168.1.0/24`, for example
  `192.168.1.102` or `192.168.1.106`. It does not have to be `.106`.
- The host and boards must be on the same `/24` subnet with no conflicting
  address or route (for example `192.160.1.102/24` is the wrong subnet for
  `192.168.1.50`).
- `daq.exe` is only a launcher; the process that owns the sockets is
  `python.exe`.

## Symptom 1: `daq ui` opens but Connect fails with "no reply"

This means the board did not answer UDP control port `5000`.

1. Check the PC address and mask:
   ```bat
   ipconfig
   ```
   The wired adapter must have an address such as `192.168.1.102/24`, not an
   APIPA `169.254.x.x` address or another subnet.
2. Ping the board:
   ```bat
   ping 192.168.1.50
   ```
   If ping fails, check the cable/switch, VPN, route metric and that the right
   Ethernet adapter has the static IP. `arp -a 192.168.1.50` should show the
   board MAC.
3. Check that the GUI **Board** field is the exact board address, and run:
   ```bat
   daq info --board 192.168.1.50
   ```
   If this also gets no reply, check Windows Firewall/security software/VPN for
   the Python process. The network dialog (**Scan** -> **Network check**) lists
   adapters, scans the LAN, generates the static-IP command for any address you
   enter, and shows the firewall rule for the running executable.
4. On Windows, verify the process path that actually owns the sockets (see the
   critical venv issue below).

## Symptom 2: Connect/Start works but `pps=0` and no waveform

Close the GUI first (it holds the capture lock), then run:

```bat
daq info --board 192.168.1.50
daq monitor --board 192.168.1.50 --seconds 3
```

A healthy `daq info` status looks like:

```text
status : link=up stream=off tx=26353 skip=0 test_skip=0 pbuf_alloc_fail=0 udp_send_fail=0 link_unavailable=0 rate=10000 port=5001 fault=none
```

Interpret the result:

| Observation | Meaning and action |
|---|---|
| `daq monitor` shows `pps≈250` | Data path works. The GUI was not streaming, was an old copy, or another process held port 5001. |
| `stream=off` | The `START` command did not reach or was not sent to the board. Click **Start** in the GUI, or run `daq monitor`, which sends `START` itself. |
| `stream=on`, `tx` increases, but `daq monitor` says `silent` | The board is transmitting; inbound data UDP is blocked or going to the wrong destination. Check the firewall rule path/ports/profile and board destination below. |
| `tx` stays zero, or `udp_send_fail` / `link_unavailable` increases | The board cannot transmit. Check the board link/cable and destination. |
| `stream=on`, `tx` increases, and the GUI console says `OK START 192.168.1.106:5001` | The board is sending to `.106`, not this PC. Click **Start** from this PC; the reply must show this PC's address. |

### Critical Windows venv firewall issue

On Windows, a virtual environment's `.venv\Scripts\python.exe` is a small
**redirector**. It launches the base interpreter, for example
`C:\Python311\python.exe` (or `C:\Python312\python.exe`). Windows Firewall
matches the **actual process image**, which is the base `python.exe`, not the
venv redirector. A rule created for `.venv\Scripts\python.exe` therefore
allows nothing and the board's data packets are dropped.

Detect it while `daq ui` is running:

```powershell
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -match 'python|daq' } |
  Select ProcessId,Name,ExecutablePath,CommandLine
```

A venv launch typically shows both processes:

```text
daq.exe    C:\...\STM32-DAQ\.venv\Scripts\daq.exe
python.exe C:\...\STM32-DAQ\.venv\Scripts\python.exe   (redirector)
python.exe C:\Python311\python.exe                     (actual process)
```

The firewall rule must target `C:\Python311\python.exe` (the base
interpreter, which is also what `sys._base_executable` reports inside the venv).

Run these in an **administrator** Command Prompt, replacing the Python path
with the one from the process list (`python -c "import sys;
print(sys._base_executable)"`):

```bat
netsh advfirewall firewall delete rule name="STM32-DAQ"
netsh advfirewall firewall add rule name="STM32-DAQ" dir=in action=allow program="C:\Python311\python.exe" enable=yes protocol=UDP localport=5001-5010 profile=any
```

Verify the rule:

```bat
netsh advfirewall firewall show rule name="STM32-DAQ" verbose
```

Check that `Enabled` is yes, direction is inbound, profiles are Domain, Private
and Public, protocol is UDP, local port is `5001-5010`, program is the base
`python.exe`, and action is allow. **No reboot is required**; close and reopen
`daq ui` (or run `daq monitor` with the GUI closed) to test.

The host's **Network check -> Firewall command** now uses
`sys._base_executable` on Windows, so it generates the correct base-interpreter
path automatically. If you have a rule from an older build pointing at
`.venv\Scripts\python.exe`, delete it and recreate it with the dialog or the
command above.

### Block rules and security software

A Windows Firewall **block** rule takes precedence over the allow rule. Check
for one:

```powershell
Get-NetFirewallRule -Direction Inbound -Action Block -Enabled True |
  Get-NetFirewallApplicationFilter |
  Where-Object { $_.Program -like '*python*' }
```

Also check third-party antivirus/firewall/VPN software and make sure the rule
applies to the active network profile (Domain/Private/Public; `profile=any`
covers all).

### Board destination and serial default

The board's UDP `START` handler copies the sender address from the control
packet into its stream destination. Starting from the GUI on `192.168.1.102`
therefore sends samples to `192.168.1.102:5001`.

If the stream is started from the board's **serial console** with plain
`stream start`, the firmware uses its compiled default destination
`192.168.1.106:5001`. Use either the GUI **Start** button, the UDP command
from the host, or:

```text
stream start 192.168.1.102 5001
```

The board's detailed serial `status` output also shows the active destination
address and port.

## Stable test sequence from another PC

1. Set the wired NIC to a free same-subnet address, e.g. `192.168.1.102/24`.
2. Confirm `ping 192.168.1.50`.
3. Add the firewall rule for the **base** Python executable from the process
   list, UDP `5001-5010`, all profiles (no reboot).
4. Launch the venv entry point:
   ```bat
   C:\...\STM32-DAQ\.venv\Scripts\daq.exe ui
   ```
   or simply `daq ui` after activating the venv.
5. Connect to `192.168.1.50`, click **Start**, and check the status bar shows
   `pps≈250` and `phy=up`.
6. If the waveform still does not display after packets arrive, check that the
   GUI copy includes the trend auto-follow recovery and latest host code
   (`docs/GUI_PERFORMANCE.md`).
