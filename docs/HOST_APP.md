# Host application

The host side of the STM32-DAQ: a desktop window for bench and site use, and a
command-line interface for scripting and diagnostics. Both run on top of one
core library, so a command behaves the same in the window and in a terminal.

The application is under active development (beta). This document is extended as
each capability lands.

## Install

Core only (no Qt, enough for the CLI and the tests):

```bat
python -m pip install -e host
python -c "import stm32daq; print(stm32daq.__version__)"
```

Window build:

```bat
python -m pip install -e "host[gui]"
```

Tests:

```bat
python -m pytest host\tests
```

## Portable build

```bat
python host\packaging\build.py
```

Output is `dist\STM32-DAQ-<version>-win64\` plus a ZIP. The folder contains
`STM32-DAQ.exe` (window), `daq.exe` (CLI), `README.txt` and `docs\`; it needs no
Python installation on the target machine.

The window is a one-folder build so it starts without unpacking to a temporary
directory; the CLI is a single file because it is small and used occasionally.

## Module map

| Module | Responsibility |
|---|---|
| `stm32daq.protocol` | Packet header, CRC-16, frame decode, `HELLO` parse, command encoding |
| `stm32daq.client` | UDP control socket, receive thread, counters, device table |
| `stm32daq.session` | Capture state, wall-clock anchor, capture-relative time, markers |
| `stm32daq.recorder` | Session files behind a sink interface: CSV, `meta.json`, `events.log` |
| `stm32daq.interp` | Command interpreter shared by the console pane and the CLI |
| `stm32daq.sim` | Loopback simulator that speaks the board protocol |
| `stm32daq.netcheck` | Adapter diagnostics, `/24` scan, command generation |
| `stm32daq.cli` | `daq` entry point |
| `stm32daq.gui` | PySide6 window (imported only by `daq ui`) |

To write your own program with these modules, see
[PROGRAMMING_GUIDE.md](PROGRAMMING_GUIDE.md) and the runnable
[examples/quickstart](../examples/quickstart/README.md) demo.

## Test without hardware

The simulator speaks the same protocol on loopback:

```bat
python -m stm32daq.sim --rate 5000 --duration 30
```

In a second terminal, point any command at it:

```bat
daq info --board 127.0.0.1
```

## CLI reference

All commands accept `--board`, `--port` and `--data-port`.

| Command | Purpose |
|---|---|
| `daq info` | identity, firmware, channel list, link and stream state |
| `daq check --seconds N` | per-channel min/avg/max/std and ratiometric volts |
| `daq monitor [--seconds N]` | live packet/frame counters every 2 s |
| `daq capture --seconds N` | record a session; `--out`, `--run-name`, `--operator`, `--note`, `--channels A0,A2` |
| `daq rate --hz N` | set the trigger rate (10000/5000/2000/1000) |
| `daq sync [status|role <r>|arm|rate <hz>]` | shared clock role, arming and latch |
| `daq sig [args]` | control the PA4 signal generator (`on`, `off`, `wave`, `freq`, `amp`, `offset`, `reset`) |
| `daq dio [args]` | control the 16-bit digital I/O port (`status`, `dir`, `out`, `set`, `clr`, `read`, `pull`, `reset`) |
| `daq ui` | open the window |

Examples:

```bat
daq info --board 192.168.1.51
daq check --board 192.168.1.51 --seconds 3
daq capture --board 192.168.1.51 --seconds 60 --out D:\runs --run-name pump-test
daq capture --board 192.168.1.51 --seconds 60 --channels A0,A2 --out D:\runs
daq rate --board 192.168.1.51 --hz 5000
daq sig --board 192.168.1.51 wave sine freq 1000 amp 1200 on
daq dio --board 192.168.1.51
daq dio --board 192.168.1.51 dir 0001
daq dio --board 192.168.1.51 out 0001
daq dio --board 192.168.1.51 read
```

Exit codes: `0` success, `1` board unreachable or data invalid, `2` the window
was requested but the GUI dependencies are missing. `daq capture` takes the same
single-owner lock as the window, so a running window and a capture cannot fight
over the data ports. To capture a second board to a second folder, give it its
own port: `daq capture --board 192.168.1.51 --data-port 5002`. Run both captures
from one process (the window) or one after the other; the lock is process-wide.

## Window

![Host application](images/host-app.png)

The window has four parts: the channel list, the trend, the numeric values and
the console. A tab above the trend holds one tab per connected board. The
toolbar carries the board address, scan/connect, stream control, recording and
markers; the View and Tools menus control panels and the temperature offset.

| Control | Behaviour |
|---|---|
| Board address | typed or filled by Scan; remembered between runs |
| Scan | lists boards answering `HELLO` on the local /24, with firmware, channels and rate |
| Connect | opens a session and reads the channel table from the board |
| Disconnect | closes the active board only; other boards keep streaming |
| Demo | starts the loopback simulator and connects to it (no hardware) |
| Start / Stop | starts or stops the sample stream |
| Record | starts a session; the same button stops it and shows the elapsed time and projected size |
| Marker | enabled while recording; writes a free-text marker into `events.log` with its capture-relative time |
| Pause | freezes the trend; acquisition and recording continue |
| Channel name | double-click a name to set a display label (see below) |
| View menu | shows or restores the channel list, value panel, Digital inputs dock and console |
| View → Layout | Tabs, Grid or Overlay; Grid columns and Overlay channel |
| View → Show all channels | makes every channel of the active board visible again |
| Channel View checkbox | shows or hides a channel in the trend and value panel for this board |
| Channel Log checkbox | includes or excludes a channel from new recordings on this board |
| Tools → Channel scaling | per-channel scale, offset, unit and decimals |
| Tools → Temperature offset | trims the internal temperature readout |
| Tools → Signal generator | PA4 waveform, frequency, amplitude, offset and on/off |
| Tools → Digital I/O | GPIOE PE0-PE15 direction, output latch, pin levels and pull mode |

The trend draws the last 5 s with per-pixel min/max downsampling, so short
transients are not lost. The display buffer keeps the full-resolution samples
for the ring (50,000 frames by default); only the points handed to the plot are
reduced. See [GUI_PERFORMANCE.md](GUI_PERFORMANCE.md) for the benchmark method
and measurements. The mouse wheel zooms, dragging pans, and the cursor
line reports the nearest sample of the first visible channel. If a manual
zoom/pan leaves the current view outside the steady stream (no live points
visible), following automatically re-engages; Pause/Unpause also returns to the
latest 5 s. The Y axis is fixed at 0-4095 counts (12-bit full scale) so the
display does not rescale on every frame; zoom it manually for a closer look.

The **View** checkbox hides a channel from the trend and value panel of the
active board only; the stream, recording and other boards are unaffected. The
choice is remembered per board address. **View → Show all channels** clears the
hidden set for the active board only.

The **Log** checkbox is independent of **View**: it selects which channels new
recordings contain. All channels are logged by default. A channel can be hidden
from the view but still logged, or visible but not logged. The selection is also
remembered per board address, so two boards can log different sets.

**View → Layout** chooses how connected boards share the trend area:

| Mode | Behaviour |
|---|---|
| **Tabs** | one board at a time; the tab bar selects it |
| **Grid** | one pane per board, auto or 1-8 columns; drag row/column dividers; click a pane header to make it active |
| **Overlay** | one selected canonical channel from every board in one plot, with a board color/dash and legend |

Grid and Overlay update every pane while another board is active; the channel
list and value panel follow the active pane. Grid columns and the overlay channel
are saved. Until shared-clock is applied, overlaid boards each start at their own
first block, so Grid is the sample-honest comparison; the overlay view says so.

![Grid layout](images/host-app-grid.png)

**Channel labels** are display-only: double-click a channel name, enter e.g.
`Pump inlet`, and the label replaces the name in the list, the value panel and
the trend legend. Labels are saved per canonical channel and restored on the next
connection. The CSV and `meta.json` still use `A0…A14`, so captures remain
comparable across sessions.

**Channel scaling** turns a raw count into engineering units with a linear
conversion: `value = raw × scale + offset`. Open `Tools → Channel scaling`, then
edit scale (units per count), offset, unit and decimals per channel; `Default`
restores the board's nominal `811 µV/count` scale. For example a 4-20 mA sensor
on a 250 Ω shunt (0.040 counts/mA) is `scale = 0.040`, `offset = 4`, unit `mA`.
The conversion applies to the channel list and value panel and is saved per
canonical channel. The trend stays in ADC counts because channels may carry
different units, and captures remain raw counts.

**Temperature** is shown in °C, derived from the internal sensor count and a
VDDA estimate from VREFINT (`0.76 V at 25 °C`, `2.5 mV/°C`). The die sensor is
uncalibrated; `Tools → Temperature offset` adds a constant trim after you compare
it with a reference thermometer. The offset is saved in the config.

**Signal generator** drives PA4 (DAC1_OUT1) with a test waveform, independently
of acquisition and streaming. Open `Tools → Signal generator`, choose `sine`,
`triangle`, `ramp`, `square`, `saw` or `dc`, set 1 Hz-10 kHz, peak amplitude and
offset, then tick **Output on** and press **Apply**. The dialog shows the same
values in nominal volts and reports the board's error if a setting is refused.
The last-used values are remembered, but the output is **not** started
automatically: the board is off after reset.

PA4 is the only analog output. DAC1_OUT2 is PA5, which is A6 on this board. The
output buffer cannot reach the rails, so settings near the extremes clip (about
61-4043 counts at 3.3 V). Keep the signal around mid-scale for clean loopback.

Loopback check: wire **PA4 to A2**, set a 1 kHz sine with 1 V peak and 1.65 V
offset, and run `daq check --board 192.168.1.51 --seconds 3`; A2 should report a
1 kHz, roughly 1 V-peak signal. The same output is used by
`tools/adc_skew.py`: by default it enables the 122.07 Hz triangle skew preset on
PA4, measures
A2 against A3, and turns it off on exit; pass `--no-setup` when an external
generator drives the channels.

The console accepts the same commands: `sig`, `sig on|off`, `sig wave <name>`,
`sig freq <hz>`, `sig amp <counts>`, `sig offset <counts>` and `sig reset`.

![Signal generator](images/signal-generator.png)

**Digital I/O** exposes GPIOE PE0-PE15 as DIO0-DIO15, independently of the
analog stream. Open `Tools → Digital I/O` (modeless, so you can switch board
tabs while it stays open; it follows the active board and shows that board's
state). Each of the 16 rows has an **In/Out** direction selector, an **Output**
latch checkbox and a **Pin** level indicator; choose the input **Pull**
(`down`, `up` or `none`), then **Apply** to write the output latch before the
direction mask. **Read** samples the physical pins, **Reset** returns all
lines to inputs with pull-down and latch zero, and **Close** dismisses the
dialog. Board errors stay in the dialog and refresh the displayed state. The
port is 3.3 V CMOS only and off (high impedance inputs) after reset; the
header pin map is in [PINOUT.md](PINOUT.md#digital-io-port-dio0-dio15).

The active board's DIO configuration is also shown in the main window status
bar as `dio dir=.... out=.... in=.... pull=....` (updated every 2 s and
immediately after a dialog change).

**Digital inputs** is a separate dock showing the synchronous v6 stream's
D0-D15 state and the 4-digit hex DIO word from the latest frame for the active
board. It updates live while streaming, follows board tab changes, is
restorable from **View**, and reports that synchronous capture is unavailable
for legacy v4/v5 streams. Digital samples are captured on every 10 kHz trigger
with the analog samples; see [UDP_PROTOCOL.md](UDP_PROTOCOL.md).

The console accepts `dio`, `dio dir <mask>`, `dio out <mask>`,
`dio set <mask>`, `dio clr <mask>`, `dio read`, `dio pull <down|up|none>` and
`dio reset`; masks are 16-bit hexadecimal.

![Digital I/O](images/digital-io.png)

Closing a panel with its `[x]` only hides it; the **View** menu brings back
Channels, Values and Console. The console is a splitter pane at the bottom: drag
its divider to resize, and the chosen height is saved. Hiding it from View
restores the previous height.

The console at the bottom runs the same commands as the CLI (`help`, `status`,
`info`, `rate`, `sig`, `sync`, `dio`, `capture`, `mark`, `stop`), so anything
you can type in a terminal also works in the window.

## Two or more boards

One window can capture several boards at once. Each board gets its own tab, its
own local UDP data port, its own stream, recording and console history; a board
that drops does not disturb the others.

1. Give every board a unique address at build time (see
   [Two-board fleet](../README.md#two-board-fleet)):

   ```bat
   flash.cmd -BoardIp 192.168.1.50
   flash.cmd -BoardIp 192.168.1.51 -StlinkSn <SN>
   ```

   `-StlinkSn` selects the probe when two are attached; `probe.cmd` lists them.

2. Type the first address and press **Connect**, then the second address and
   **Connect** again. The first board streams to local UDP 5001, the second to
   5002, and so on up to 5010.

3. Select a tab; **Start**, **Stop**, **Record** and **Marker** apply to that
   board only. Each tab keeps its own trend history, so switching back shows the
   last seconds of that board instead of an empty plot. The View and Log
   checkboxes are also per board: hide channels on one board without changing
   the other, and give each board its own recording set. Use **View → Layout →
   Grid** to see the boards side by side, or **Overlay** to compare one channel.

4. **Disconnect** closes only the active board. **Connect** on a new address adds
   a tab and keeps the existing ones.

Allow inbound UDP 5001-5010 in Windows Firewall, not just 5001; the network
dialog produces the range rule. Firmware built before `START <port>` only
understands port 5001, so it can only be the first board.

### Shared clock (sample-aligned boards)

Two boards that are wired CLK/SYNC/GND (see
[BOARDS.md](BOARDS.md#shared-clock-wiring)) can sample on the same instants, not
merely at the same rate. The window exposes this under **Clock**:

1. Select a board's tab and choose **Clock → Master**; on the other choose
   **Clock → Slave**. A role change stops that board's stream and restarts
   acquisition with counters reset, so do it before a run.
2. Press **Clock → Arm sync**. The host commands the master to pulse SYNC at its
   next trigger, then reads every board's latched trigger count and computes
   `offset = master_tick - slave_tick`.
3. The status bar shows `clock=<role> tick=<n>` for the active board and
   `offset=<n>` in ticks once armed. A board that does not latch a fresh value is
   named in the error line and no offset is claimed for it.

The overlay uses each board's own capture-relative time until the offset is
applied. With an arm the captures are sample-aligned: every v5/v6 CSV row
carries a `tick` column, and adding the board's `offset_ticks` from `meta.json`
maps a slave row onto the master's sample axis. `meta.json` records a `clock`
object with the role, master address, armed flag, latched tick and offset.

A slave that loses the clock shows a red `clock=` chip, its tab gains a `!`, and
the console reports `FAULT: SYNC CLOCK`. Only that board stops; the master and
any other boards keep streaming and recording. Reconnect the wire and reset the
board to clear the fault.

**Clock limits:** the offset is a 32-bit count that wraps after about 119 hours
at 10 kHz; alignment is modulo 2^32. A board reset clears its tick, so re-arm
after any reset. Roles are stored in an RTC backup register and survive a reset;
set `Standalone` to take a board off the bus.

Regenerate the screenshot above with the demo board:

```bat
python host\scripts\screenshot.py docs\images\host-app.png
python host\scripts\screenshot_grid.py docs\images\host-app-grid.png
python host\scripts\screenshot_signal.py docs\images\signal-generator.png
python host\scripts\screenshot_dio.py docs\images\digital-io.png
```

## Recording

`Record` asks for a run name, operator and note, then writes the session folder
described above. The CSV contains only the analog channels whose **Log** box is
ticked for that board, in the order reported by `HELLO`; the View selection
does not affect the file. All analog channels are logged by default, and a
recording is refused if none is selected. For protocol v6 streams, a `DIO`
column is appended after the selected analog columns with the frame's 16-bit
DIO word as four lowercase hex digits; `meta.json` adds a `dio` descriptor
(`bits=16`, pins `PE0-PE15`, column `DIO`, encoding `hex4`). Legacy v4/v5
captures have no `DIO` column or `dio` metadata. The status bar shows
`REC <elapsed> ~<projected MB>` using the logged channel count. Recording needs
at least 100 MB free, checked before the session is created. `meta.json` lists
every channel with a `logged` flag and records the CSV column set.

### CSV limits

With all 17 analog channels logged at 10 kSPS the CSV grows by about 1.1 MB/s,
or 600,000 rows per minute; the v6 `DIO` column adds only five characters per
row, and deselected channels reduce the row width:

| Tool | Practical limit | Consequence |
|---|---|---|
| Excel | 1,048,576 rows | about 1.7 minutes at 10 kHz |
| pandas / Python | memory bound | read in chunks or with `dtype=np.uint16` |
| LLM context | far smaller | use `meta.json` plus a decimated summary |

`meta.json` is the data dictionary: channel names, units, scale, firmware and
the wall-clock anchor. Keep it with the CSV; without it the numbers lose their
meaning. The full-rate CSV is the record, not the analysis file.

## Network check

`Scan` opens the network dialog: adapter list with IPv4 address and network,
board scan, static-IP command, and the firewall rule for the running executable.

On-site checklist:

1. Connect the board directly with one Ethernet cable; no DHCP is present.
2. Set the wired adapter to a static address in the board's `/24`, for example
   `192.168.1.106/24` or `192.168.1.102/24` (the dialog can generate and run
   the `netsh` command with elevation for the address you enter). Any free host
   address in the board subnet works; it need not be `.106`. The host binds all
   interfaces and the board streams to the source IP of the GUI's `START`
   command.
3. Allow inbound UDP 5001-5010 for the application. If the Windows prompt was
   dismissed, the dialog shows the exact command to run as administrator; the
   range is what lets several boards stream to one host.
4. Scan; the board appears as `192.168.1.51` (or its configured address).
5. Connect and Start; the status bar shows `phy=up` and a packet rate.

If `Connect` fails with no reply, check from that PC that `ping <board-ip>`
works and that the board address field matches the board. Also check Windows
Firewall/security software and VPN/route settings; `Scan` opens the network
diagnostic dialog with adapter, subnet and firewall guidance.

If Connect/Start works but no waveform or `pps=0` appears, close the GUI and
run these on that host:

```bat
daq info --board 192.168.1.50
daq monitor --board 192.168.1.50 --seconds 3
```

- `status` shows the board's own counters and the port it was told to send to.
- If `stream=off`, the Start command did not reach the board (click **Start** in
  the GUI or run `daq monitor`, which sends `START` itself).
- If `stream=on` and `tx` keeps increasing, the board is transmitting. Check
  that the firewall rule applies to the real Python process image, UDP local
  ports `5001-5010`, all profiles, and that security software or a VPN is not
  blocking inbound UDP. The `Scan` network dialog shows the exact rule for the
  running executable. On Windows a `.venv\Scripts\python.exe` is a redirector;
  the actual process image is the base interpreter (for example
  `C:\Python311\python.exe`, also shown by `sys._base_executable`).
- If `tx` stays zero or `udp_send_fail`/`link_unavailable` increases, check the
  board link and destination; if the stream was started from the serial console
  without an address, it uses the compiled default `192.168.1.106:5001` — pass
  `stream start 192.168.1.102 5001` or use the GUI Start button.
- `daq monitor` should report about `pps=250` packets/s; `silent` means no valid
  packets are reaching the host data port.

The dialog separates the three common failures: no reply at all, control
answered but no data (firewall), and no host adapter on the board's subnet
(DHCP/APIPA). See
[NETWORK_TROUBLESHOOTING.md](NETWORK_TROUBLESHOOTING.md) for the full checklist,
including the Windows venv Python redirector firewall case where the rule must
target the base interpreter rather than `.venv\Scripts\python.exe`.

## Status bar

| Field | Meaning |
|---|---|
| `pps` | packets received per second |
| `lost` | sequence gaps seen by the host (UDP packet loss; semantics unchanged) |
| `gap` | acquisition timeline discontinuities detected from `sync_tick`; `+?N` shows unknown discontinuities (hover for missing frames/restarts) |
| `invalid` | packets that failed the header, length or CRC check; turns red |
| `skip` | the board's legacy total transmit-skip counter from `STATUS` |
| `rate` | sample rate reported in the packet header |
| `clock` | clock role and trigger tick; turns red on `SYNC CLOCK` |
| `offset` | this board's tick offset to the master after an arm |
| `dio` | active board's DIO direction, output latch, live pin sample and pull mode (configuration plane; the **Digital inputs** dock shows synchronous v6 samples) |
| `phy` | link state reported by the board (`up`/`down`) |
| `vref` | VREFINT raw count, used for the VDDA and temperature estimate |
| `temp` | internal die temperature in °C (see the offset above) |
| `rec` | recording state, elapsed time and projected size |

The board still does not report its receive-ring drop counter over `STATUS`, so
the host cannot label a local gap as specifically a ring drop versus a TX skip;
the `sync_tick` gap detector does surface the resulting acquisition timeline
discontinuity in the `gap` field, `events.log` and `meta.json` counts. The host
distinguishes confident forward gaps, explicit restarts and unknown
discontinuities; 32-bit `sync_tick` wraparound is handled separately. A small
future firmware change can add `drop=` to `STATUS` for finer local classification.

## Capture location

Recordings default to `Documents\STM32-DAQ\captures`, one folder per run:

```text
2026-12-02_140512_192.168.1.51\
  data.csv      one row per frame, full rate, logged channels only
  meta.json     HELLO identity, all channels with logged flags, CSV columns, rate, operator, anchors
  events.log    start/stop, rate changes, markers, sequence gaps and sync_tick timeline events
```

`meta.json` is the data dictionary: channel names, units and scale live there, so
a CSV stays interpretable without the application that wrote it.

## On-site network

The board expects a static address on a direct Ethernet cable, for example
`192.168.1.51/24` with the notebook at `192.168.1.106/24`. No DHCP server, no
gateway and no internet are required.
