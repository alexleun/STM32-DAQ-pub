# daq-host-app Specification

## Purpose

Defines the operator-facing host application: discovering and connecting to DAQ
boards, viewing live signals, recording captures, diagnosing the network path,
and running the same commands from a window or a terminal.

## Requirements

### Requirement: Board discovery and connection

The application SHALL discover boards by sending `HELLO` to every address in the
configured /24 on the control port and listing each board that answers with its
address, firmware, channel count and rate. It SHALL open a live session only
against a board the operator selects or enters, and SHALL report an unreachable
board as a network condition, not as a data fault.

#### Scenario: Scan finds a board

- **WHEN** the operator scans the LAN with a board connected and powered
- **THEN** the device list shows that board's address, firmware, channel count and
  rate
- **AND** selecting it opens a live session

#### Scenario: Scan finds nothing

- **WHEN** no board answers the scan
- **THEN** the application reports that no board was found
- **AND** it still accepts a manually entered address

#### Scenario: Board disappears during a session

- **WHEN** sample packets stop arriving during a live session and later resume
- **THEN** the application shows the interruption and resumes displaying data
  without requiring a restart

### Requirement: Live signal view

The application SHALL plot the selected channels as a scrolling time series with
a per-channel colour and current value, and SHALL keep the interface responsive at
the full acquisition rate. Display downsampling SHALL preserve each pixel's sample
extremes so short transients are not hidden.

#### Scenario: Full channel count at full rate

- **WHEN** a session receives 17 channels at 10 kSPS each
- **THEN** the trend updates continuously and the window remains responsive to
  input

#### Scenario: Operator pauses and zooms

- **WHEN** the operator pauses the trend and zooms into a time range
- **THEN** the displayed samples are those already received, and acquisition and
  recording continue unaffected

#### Scenario: Channel hidden

- **WHEN** the operator clears a channel from the list
- **THEN** that channel is removed from the trend and numeric panel
- **AND** the stream and any recording are unchanged

### Requirement: Recording control

The application SHALL record the full-rate stream to a session while showing
elapsed time and projected size, SHALL accept an operator note and free-text
markers during the run, and SHALL refuse a second concurrent recording.

#### Scenario: Record a run

- **WHEN** the operator starts a recording, enters a run name and stops it after
  a period
- **THEN** a complete session exists on disk with data for the recorded interval

#### Scenario: Marker during a run

- **WHEN** the operator adds a marker while recording
- **THEN** the marker text and its capture-relative time are written to the
  session event log

#### Scenario: Second recording refused

- **WHEN** the operator starts a recording while one is active
- **THEN** the request is refused and the active recording continues

### Requirement: Command console

The graphical application SHALL provide an in-window console that runs the same
commands as the command-line interface, SHALL echo each command and its reply, and
SHALL remain usable while acquisition is running.

#### Scenario: Change rate from the console

- **WHEN** the operator enters `rate 5000` in the console while not streaming
- **THEN** the console shows the accepted rate and subsequent packets report
  5000 Hz

#### Scenario: Unknown command

- **WHEN** the operator enters an unrecognized command
- **THEN** the console shows an error and the session state is unchanged

### Requirement: Network diagnostics

The application SHALL distinguish a board that is unreachable, a board that
acknowledges control commands but delivers no sample packets, and a host adapter
without an address on the board's subnet, and SHALL present the corrective step
for each. It SHALL list host adapters with IPv4 address and link state and SHALL
set a static address on a selected adapter after elevation.

#### Scenario: Inbound data blocked

- **WHEN** `START` is acknowledged but no sample packet arrives within a short
  timeout
- **THEN** the application reports that inbound data is blocked and shows the
  firewall guidance for the running executable

#### Scenario: Adapter without a usable address

- **WHEN** the chosen adapter has an APIPA or out-of-subnet address
- **THEN** the application reports the mismatch and offers to set an address on the
  board's subnet

#### Scenario: Healthy path

- **WHEN** the board is reachable and packets arrive
- **THEN** no diagnostic warning is shown

### Requirement: Demo mode

The application SHALL offer a demo mode that needs no board: it SHALL answer the
control plane on loopback and emit valid protocol packets carrying generated
signals, so the interface can be exercised and tested without hardware.

#### Scenario: Start the demo

- **WHEN** the operator selects demo mode
- **THEN** the application connects to the simulator, shows generated channels and
  can record them

#### Scenario: Demo honours control commands

- **WHEN** a rate change or stop command is issued against the demo
- **THEN** the simulator obeys it and the application reflects the change

### Requirement: Stream health indication

The application SHALL display sample rate, packet rate, invalid packet count,
board drop count, link state, VREF and temperature. It SHALL raise a visible
warning when recording cannot keep up and blocks are lost.

#### Scenario: Healthy stream

- **WHEN** packets arrive at the expected rate with valid checksums
- **THEN** the status area shows zero invalid packets and zero drops

#### Scenario: Recorder falls behind

- **WHEN** the recorder cannot write fast enough and loses queued blocks
- **THEN** the application shows a warning with the number of lost blocks and the
  recording continues

### Requirement: Headless command-line interface

The host package SHALL provide a command-line interface with subcommands for
identity, channel check, monitoring, capture, rate selection and opening the
graphical application. Each command SHALL return a non-zero exit status on failure
and SHALL work without the graphical dependencies installed.

#### Scenario: Capture succeeds

- **WHEN** the operator runs a capture against a healthy board for a fixed
  duration
- **THEN** the command writes a session and exits with status zero

#### Scenario: Capture fails

- **WHEN** no valid packets arrive during a capture
- **THEN** the command reports the failure and exits with a non-zero status

#### Scenario: GUI dependencies absent

- **WHEN** the graphical toolkit is not installed
- **THEN** the non-graphical subcommands still run; only the command that opens the
  window reports the missing dependency

### Requirement: Channel display labels

The application SHALL allow the operator to assign a free-text display label to
any channel. The label SHALL replace the channel name in the channel list, the
numeric panel and the trend legend, and SHALL persist across restarts, keyed to
the canonical channel name. Captured data SHALL continue to use the canonical
channel names.

#### Scenario: Label a channel

- **WHEN** the operator double-clicks a channel name and enters a label
- **THEN** that label appears in the channel list, the numeric panel and the
  trend legend

#### Scenario: Label survives a restart

- **WHEN** the application is closed and reopened and the same board is connected
- **THEN** the saved label is applied to the same canonical channel

#### Scenario: Capture remains canonical

- **WHEN** a labelled channel is recorded
- **THEN** the CSV header and the session metadata still use the canonical
  channel name

### Requirement: Temperature in engineering units

The application SHALL display the internal temperature channel in degrees
Celsius, derived from its raw count and a VDDA estimate based on the VREFINT
reading, using the datasheet-typical sensor transfer (0.76 V at 25 °C,
2.5 mV/°C). It SHALL allow the operator to set a constant offset that is
persisted and applied to every temperature readout.

#### Scenario: Room-temperature reading

- **WHEN** the board is at room temperature
- **THEN** the temperature readout is a plausible Celsius value rather than a
  raw ADC count

#### Scenario: Operator trims the offset

- **WHEN** the operator sets a temperature offset of +1.5 °C
- **THEN** all temperature readouts increase by 1.5 °C and the offset is kept for
  the next run

### Requirement: Restorable panels

The application SHALL provide a menu that hides and restores the channel list,
the value panel and the console. Hiding a panel SHALL NOT stop acquisition or an
active recording.

#### Scenario: Restore a closed panel

- **WHEN** the operator closes the value panel and then selects it in the View
  menu
- **THEN** the panel is shown again

#### Scenario: Hide a panel while recording

- **WHEN** the operator hides a panel during an active recording
- **THEN** the capture continues and the data stream is unaffected

### Requirement: Per-channel display conversion

The application SHALL allow the operator to set a linear display conversion for
any channel: a scale in engineering units per count, a zero offset, a unit
string and a decimal precision. The converted value SHALL replace the default
voltage in the channel list and the numeric panel and SHALL be persisted per
canonical channel. The trend SHALL remain in ADC counts so channels with
different units can share one plot.

#### Scenario: Sensor with its own scale

- **WHEN** the operator sets a channel to `scale = 0.0061 bar/count`,
  `offset = -2.0 bar`, unit `bar`
- **THEN** the channel list and value panel show the converted value in bar

#### Scenario: Conversion survives a restart

- **WHEN** the application is reopened and the board reconnects
- **THEN** the saved conversion is applied to the same canonical channel

#### Scenario: Reset to the default

- **WHEN** the operator clears a channel's conversion
- **THEN** the channel shows the scale and unit reported by the board

### Requirement: Persistent channel visibility

The application SHALL persist which channels are hidden separately for each board
address. A channel hidden on one board SHALL stay hidden for that board after a
restart and SHALL remain in its channel list; other boards SHALL be unaffected.
**View → Show all channels** SHALL make every channel visible on the active board.
Hiding SHALL NOT stop acquisition or recording.

#### Scenario: Hide unused channels

- **WHEN** the operator unchecks three channels on `192.168.1.51` and reconnects
  later
- **THEN** those three remain unchecked on `192.168.1.51` and are absent from its
  trend and value panel

#### Scenario: Restore all channels

- **WHEN** the operator selects the restore action on the active board
- **THEN** every channel of that board is visible again
- **AND** the other boards' selections are unchanged

#### Scenario: Two boards keep separate views

- **WHEN** the operator hides A0 on `192.168.1.51` and switches to
  `192.168.1.50`
- **THEN** A0 is still visible on `192.168.1.50`
- **AND** returning to `192.168.1.51` shows A0 hidden

### Requirement: Resizable console

The application SHALL provide a draggable divider between the trend and the
console, SHALL persist the chosen console height, and SHALL still allow the
console to be hidden and restored from the View menu.

#### Scenario: Resize the console

- **WHEN** the operator drags the divider upward
- **THEN** the console grows and the trend shrinks
- **AND** the next start uses the same height

#### Scenario: Collapse and restore

- **WHEN** the operator hides the console from the View menu
- **THEN** the trend expands; selecting Console restores the previous height

### Requirement: Multiple board sessions

The application SHALL connect to several boards at once, assigning each its own
local UDP data port and session, and SHALL provide one selectable view per board
with independent stream, recording and status. A board that disconnects SHALL NOT
interrupt the other sessions.

#### Scenario: Connect two boards

- **WHEN** the operator connects `192.168.1.50` and `192.168.1.51`
- **THEN** both appear in the device list and each can stream on its own port

#### Scenario: Record two boards

- **WHEN** recording is started on both boards
- **THEN** each board writes its own session folder with its own metadata

#### Scenario: One board drops

- **WHEN** one board stops answering during a two-board session
- **THEN** the other board keeps streaming and recording
- **AND** the lost board is shown as disconnected

### Requirement: Signal generator control from the window

The application SHALL provide a signal-generator dialog for the active board with
waveform, frequency, amplitude, offset and On/Off controls, and SHALL show the
resulting values in both DAC counts and nominal volts. The last-used settings
SHALL be remembered across restarts. The dialog SHALL report board errors without
closing, and changing the active tab SHALL retarget subsequent edits to that
board.

#### Scenario: Configure the output
- **WHEN** the operator selects `sine`, 1 kHz, 1 V peak and 1.65 V offset, then
  clicks On
- **THEN** the active board starts the signal and the dialog shows `state=on`
- **AND** PA4 carries the configured signal

#### Scenario: Invalid amplitude is refused
- **WHEN** the operator enters an amplitude and offset that exceed full scale
- **THEN** the dialog shows the board's error and stays open
- **AND** the previous output is unchanged

#### Scenario: Settings follow the active board
- **WHEN** the operator switches to another board's tab and reopens the dialog
- **THEN** the dialog reflects that board's current generator state
- **AND** edits apply only to that board

### Requirement: Per-board recording selection

The application SHALL provide a Log selection for each channel, independent of
the view selection and persisted per board address. A recording SHALL contain only
the channels selected for logging on that board, in `HELLO` order. Every channel
SHALL be selected by default, and a recording SHALL be refused when the active
board has no channel selected.

#### Scenario: Select channels to log

- **WHEN** the operator logs only A0 and A2 on a board and records a session
- **THEN** the CSV header contains A0 and A2 only
- **AND** the other channels remain visible in the live view

#### Scenario: View and log are independent

- **WHEN** the operator hides A1 from the view but leaves it selected for logging
- **THEN** A1 is absent from the trend and value panel
- **AND** its column is present in the recording

#### Scenario: No channel selected

- **WHEN** the operator starts a recording with every channel deselected for
  logging
- **THEN** the request is refused with an explanatory message
- **AND** no session folder is created

#### Scenario: Two boards log different sets

- **WHEN** `192.168.1.50` logs all channels and `192.168.1.51` logs only A2 and A3
- **THEN** each session folder has its own CSV header and metadata
- **AND** one recording can be stopped without affecting the other

#### Scenario: Log selection survives a restart

- **WHEN** the application is reopened and the same board reconnects
- **THEN** its log selection is restored

### Requirement: Selectable multi-board layouts

The application SHALL provide **Tabs**, **Grid** and **Overlay** layouts for the connected boards. Grid SHALL show one pane per board in an automatic or operator-chosen 1..N column grid, with draggable row and column dividers, and SHALL scale beyond two boards. Selecting a pane SHALL make its board active for the channel list and value panel, and every pane SHALL keep updating while another board is active. The layout and column count SHALL persist.

#### Scenario: Two boards side by side

- **WHEN** two boards are connected and the operator selects Grid
- **THEN** both trends are visible at the same time
- **AND** no tab switch is needed to watch either board

#### Scenario: More than two boards

- **WHEN** five boards are connected and Grid uses three columns
- **THEN** the panes are arranged in two rows without overlap
- **AND** every pane has a readable board label

#### Scenario: Active pane

- **WHEN** the operator clicks the `.51` pane in Grid while `.50` was active
- **THEN** the channel list and value panel show `.51`
- **AND** both panes continue to update

#### Scenario: Layout persists

- **WHEN** the operator selects Grid with two columns and closes the window
- **THEN** the next start uses Grid with two columns when boards reconnect

### Requirement: Overlay comparison

In Overlay the application SHALL plot one selected canonical channel from every connected board in one trend, with a distinct colour/line style and legend entry per board. The channel selector SHALL list the active board's channels, and a board without that channel SHALL be omitted. The overlay SHALL use each board's own capture-relative time until a shared clock is applied and SHALL state that the boards are not sample-aligned. The selected overlay channel SHALL persist.

#### Scenario: Compare one channel

- **WHEN** the operator selects Overlay and A2 with two boards connected
- **THEN** two A2 curves appear with board-labelled legend entries

#### Scenario: Change the compared channel

- **WHEN** the operator changes the selector from A2 to A0
- **THEN** the curves and legend update to A0 for every board

#### Scenario: A board lacks the channel

- **WHEN** a board's channel list does not contain the selected name
- **THEN** it is omitted from the overlay without an error

#### Scenario: No false alignment claim

- **WHEN** boards are overlaid without a shared clock
- **THEN** the view states that each board starts at its own first block
- **AND** the operator can use Grid for a sample-honest comparison

### Requirement: Per-board clock role and arming

The application SHALL let the operator select `standalone`, `master` or `slave` for each connected board and SHALL provide an `Arm sync` action that commands the master to emit the alignment pulse and then reads every board's latched trigger count. It SHALL compute and display each board's tick offset to the master and SHALL report the arm as failed if a board did not latch a new value.

#### Scenario: Two boards are armed

- **WHEN** the operator sets one board to master and the other to slave, then presses `Arm sync`
- **THEN** the application shows `sync ok` and the slave's offset in ticks
- **AND** each board's role is visible in its tab or status line

#### Scenario: A board is not ready

- **WHEN** a board is still standalone or did not latch the pulse
- **THEN** `Arm sync` reports which board failed and does not claim alignment
- **AND** the other boards keep their current state

### Requirement: Shared clock status and loss indication

The application SHALL show the clock role, current trigger count and last computed offset for the active board, and SHALL warn when a slave reports `FAULT: SYNC CLOCK`. The warning SHALL apply only to that board and SHALL NOT stop the other sessions.

#### Scenario: Slave loses the clock

- **WHEN** a slave stops receiving the clock during multi-board capture
- **THEN** its tab and status show a clock fault
- **AND** the master and other boards continue streaming and recording

#### Scenario: Tick is visible

- **WHEN** a version 5 block arrives
- **THEN** the status area shows the block's `sync_tick` and the board's offset relative to the master

### Requirement: Digital I/O client and console commands

The host client SHALL expose methods to query DIO status, read pins, set
direction, write the output latch, set or clear masked bits, select the pull
mode and reset the port. It SHALL parse replies into direction, output, pin and
pull fields and raise an error when the board replies `ERR DIO`. The console
and CLI `dio` command SHALL use the board's `DIO` grammar and print replies
unchanged, without requiring the graphical toolkit.

#### Scenario: Configure and read from the client

- **WHEN** a script sets direction `0001`, writes output `0001` and reads pins on a board with DIO0 looped to DIO1
- **THEN** the client reports direction `0x0001`, output `0x0001` and pin sample `0x0003`

#### Scenario: Board rejects an invalid command

- **WHEN** a script sends an invalid mask through the client
- **THEN** the client raises an error carrying the board's `ERR DIO` reply
- **AND** the board state is unchanged

#### Scenario: Console and CLI share the grammar

- **WHEN** the operator runs `dio dir 00ff` in the console or `daq dio --board 192.168.1.50 dir 00ff` on the command line
- **THEN** both send the same UDP command and display the board's reply

#### Scenario: Headless use

- **WHEN** the graphical toolkit is not installed
- **THEN** the client, console and `daq dio` command still work

### Requirement: Digital I/O status in the main window

The main window status bar SHALL show the active board's DIO direction, output
latch, pin sample and pull mode, SHALL update it periodically and immediately
after a dialog change, and SHALL show `dio=-` when no board is active or the
board does not support DIO. Switching the active board SHALL switch the status
to that board's state.

#### Scenario: Status follows the active board

- **WHEN** the operator connects to a board and selects its tab
- **THEN** the status bar shows its `dio dir=... out=... in=... pull=...` state

#### Scenario: Status updates after a dialog change

- **WHEN** the operator changes DIO0 to an output high in the Digital I/O dialog and clicks Apply
- **THEN** the status bar immediately reflects the new direction and output latch

#### Scenario: No active board

- **WHEN** no board is connected
- **THEN** the status bar shows `dio=-`

### Requirement: Digital I/O dialog

The application SHALL provide a Digital I/O dialog for the active board showing
DIO0-DIO15 direction, output latch and pin level, with controls for pull mode,
reading pins and reset. Changes SHALL apply only to the active board, changing
the active board SHALL retarget the dialog, and a board error SHALL be reported
without closing the dialog or claiming a change.

#### Scenario: Configure an output from the window

- **WHEN** the operator marks DIO0 as output, sets its output high and clicks Apply
- **THEN** the board drives PE0 high and the dialog shows DIO0 output 1 and pin 1

#### Scenario: Read an external input

- **WHEN** PE8 is externally held high and the operator clicks Read
- **THEN** the dialog shows DIO8 pin level 1

#### Scenario: Follow the active board

- **WHEN** the operator switches to another board's tab while the dialog is open or reopens it
- **THEN** the dialog shows that board's DIO state
- **AND** subsequent edits apply only to that board

#### Scenario: Board error keeps the dialog open

- **WHEN** a command is refused by the board
- **THEN** the dialog shows the error and stays open
- **AND** the displayed state is refreshed from the board's unchanged state

### Requirement: Digital I/O in demo mode

The simulator SHALL model the 16-bit port's direction, output latch, pull mode
and pin sampling so demo mode and tests can exercise the `DIO` commands without
hardware. Output lines SHALL read back their driven latch value; undriven input
lines SHALL read 1 with pull-up and 0 with pull-down; tests SHALL be able to
inject external input levels.

#### Scenario: Loopback in the simulator

- **WHEN** DIO0 is configured as an output driving high and the simulator reads the pins
- **THEN** bit 0 is 1
- **AND** an input configured with pull-up reads 1 on its bit

#### Scenario: Simulator injects external inputs

- **WHEN** a test sets an external level on an input pin and reads the pins
- **THEN** the corresponding input bit reflects the injected level while output bits still reflect the latch

#### Scenario: Simulator rejects invalid commands

- **WHEN** the simulator receives an invalid `DIO` mask or pull value
- **THEN** it replies `ERR DIO` and leaves its port state unchanged

### Requirement: Digital samples in client and simulator

`SampleBlock` SHALL expose `dio` as a tuple of 16-bit integers, one per frame,
or `None` for version 1-5 packets. The client SHALL decode the v6 DIO trailer
alongside the analog values. The simulator SHALL emit protocol v6 packets with
one DIO word per frame reflecting its modeled pin state, including output
loopback and injected external inputs, so demo mode and tests can drive
synchronous digital data without hardware.

#### Scenario: Version 6 block exposes DIO

- **WHEN** the client receives a version 6 packet
- **THEN** `block.dio` has one entry per frame matching the packet trailer
- **AND** `block.values` still contains the 17 analog values per frame

#### Scenario: Legacy block has no DIO

- **WHEN** the client receives a version 4 or 5 packet
- **THEN** `block.dio` is `None`

#### Scenario: Simulator carries injected digital levels

- **WHEN** a test injects an external level on DIO8 in the simulator and receives a block
- **THEN** every `block.dio` word reflects that level on bit 8

#### Scenario: Simulator DIO output follows its latch

- **WHEN** the simulator's DIO port is configured as output and its latch changes
- **THEN** subsequent simulated frames carry the updated pin level

### Requirement: Digital inputs panel in the window

The main window SHALL provide a **Digital inputs** panel/dock for the active
board showing D0-D15 (DIO0-DIO15) and the 4-digit hexadecimal DIO word from the
latest frame, updating live while streaming. Switching the active board SHALL
show that board's latest digital state. For legacy v4/v5 streams the panel
SHALL state that synchronous digital capture is unavailable, and the panel
SHALL be restorable from the View menu.

#### Scenario: Live digital updates in demo mode

- **WHEN** a v6 stream is running in demo mode and the digital pin state changes
- **THEN** the Digital inputs panel updates D0-D15 and the hex DIO word from the latest block

#### Scenario: Panel follows the active board

- **WHEN** two boards have different DIO states and the operator switches tabs
- **THEN** the panel shows the newly active board's latest digital state

#### Scenario: Legacy stream is reported

- **WHEN** the active board streams protocol v5
- **THEN** the panel reports that synchronous digital capture is unavailable
- **AND** the analog trend, values and recording continue normally

#### Scenario: Panel is restorable

- **WHEN** the operator closes the Digital inputs dock and selects it in the View menu
- **THEN** the panel is shown again

### Requirement: Host detects acquisition timeline discontinuities from sync_tick

The host SHALL detect `sync_tick` discontinuities for v5/v6 streams without
changing Protocol v6. Confident forward gaps SHALL be reported as acquisition
timeline discontinuities, not automatically as UDP packet loss. The existing
`lost` counter SHALL keep its UDP sequence-gap meaning. `ClientStats` SHALL
expose `sync_gaps`, `missing_frames`, `timeline_unknown` and
`timeline_restarts`, and remain backward compatible with default values.

#### Scenario: Continuous stream produces no timeline gaps

- **WHEN** consecutive v6 blocks advance `sync_tick` by exactly `frames`
- **THEN** `sync_gaps`, `missing_frames`, `timeline_unknown` and `lost` do not increase

#### Scenario: Local gap is detected without changing lost

- **WHEN** a block is omitted while sequence stays continuous and `sync_tick` advances by `frames + N`
- **THEN** `sync_gaps` increases by one and `missing_frames` increases by `N`
- **AND** `lost` remains unchanged

#### Scenario: Network packet loss remains a lost error and timeline gap

- **WHEN** a packet is missing on the wire so both sequence and `sync_tick` advance
- **THEN** `lost` increases by the sequence gap and the timeline discontinuity is also detected

### Requirement: Timeline classification handles wrap, restarts and unknown cases

The detector SHALL handle 32-bit `sync_tick` wraparound separately from
acquisition restarts and re-anchors. Explicit timestamp/sequence/role restarts
SHALL re-anchor without inventing missing frames. When a discontinuity cannot
be confidently classified, the host SHALL report it as unknown rather than
silently resetting counters or fabricating a missing-frame count. Blocks
without a valid tick SHALL be excluded.

#### Scenario: 32-bit wraparound is continuous

- **WHEN** `sync_tick` crosses from `0xFFFFFFF0` to a post-wrap value with the expected frame step
- **THEN** no gap is reported

#### Scenario: Restart is handled separately

- **WHEN** timestamp, sequence or role evidence shows an explicit restart
- **THEN** the tracker re-anchors as a restart without inventing missing frames
- **AND** `lost` semantics are unchanged

#### Scenario: Unclassifiable discontinuity is reported as unknown

- **WHEN** `sync_tick` jumps but timestamp/sequence evidence contradicts a confident forward gap
- **THEN** `timeline_unknown` increases and an unknown event is reported rather than silently resetting counters

#### Scenario: Legacy v4 stream has no timeline detection

- **WHEN** the host receives v1-v4 blocks with no valid `sync_tick`
- **THEN** timeline gap counters remain zero and nothing is reported

### Requirement: Timeline gap state is visible in host interfaces

The CLI, console interpreter and main window SHALL expose the timeline gap
state for the active board without changing the existing `lost` display
semantics. The simulator SHALL be able to produce local gaps and network-loss
gaps in tests.

#### Scenario: CLI and console show gap state

- **WHEN** a client has detected timeline gaps or unknown discontinuities
- **THEN** status output exposes the new gap counters alongside the existing `lost` counter

#### Scenario: Simulator drives gap tests

- **WHEN** a test asks the simulator to omit blocks while keeping sequence continuous
- **THEN** the client detects a timeline gap with `lost` unchanged

#### Scenario: GUI status bar shows gap state

- **WHEN** the active board has timeline gaps
- **THEN** the main window status bar shows a gap indication separate from `lost`

### Requirement: Live trend keeps full-resolution history with bounded render work

The host GUI SHALL keep every received sample in the per-board display buffer
up to its ring capacity while limiting each plotted curve to peak-preserving
min/max downsampling over the visible time window at roughly plot resolution.
Downsampled points SHALL retain the original sample timestamps and channel
min/max extremes. A wrapped ring SHALL provide the ordered history without
copying the full buffer, and redraws SHALL skip work when neither data nor
visibility changed.

#### Scenario: Wrapped history preserves newest samples

- **WHEN** more frames arrive than the configured ring capacity
- **THEN** the display buffer count equals capacity and ordered data contains the newest frames in time order
- **AND** the ordered view does not copy the full backing history

#### Scenario: Transients survive display downsampling

- **WHEN** a channel has more samples in the visible window than the plot can draw
- **THEN** the curve receives fewer points than the buffer while each bucket's min and max value with its original timestamp is present

#### Scenario: Hidden or unchanged channels avoid repeated work

- **WHEN** a channel is hidden or no new blocks have arrived since the last redraw
- **THEN** hidden/unchanged curves do not receive repeated `setData()` calls
- **AND** showing the channel or appending new data redraws it with the full-resolution history still in the buffer

### Requirement: Batched GUI handoff preserves every block

Block handoff from the UDP receiver thread to the Qt GUI thread SHALL preserve
every received block for an active board in arrival order, even when multiple
blocks are coalesced into one GUI callback. Batching SHALL NOT alter protocol
decoding, recording, or timeline-integrity monitoring.

#### Scenario: Multiple blocks arrive in one batch

- **WHEN** several blocks from one or more boards are delivered in one GUI callback
- **THEN** every block is appended to its board's trend buffer in order
- **AND** processed count, callback count, backlog, and per-block latency are recorded

#### Scenario: Two boards stream at full rate

- **WHEN** two boards deliver 250 blocks per second each
- **THEN** GUI block callbacks are batched instead of one Qt signal per block
- **AND** the backlog drains without dropping samples

### Requirement: GUI performance instrumentation and benchmark are available

The host SHALL expose lightweight always-on GUI performance metrics for actual
refresh rate, `TrendBuffer.ordered()`, per-channel and total `setData()`,
`TrendWidget.redraw()`, STATUS/DIO polling blocking, and block callback rate,
backlog, duration, and latency. A host benchmark SHALL measure one or two real
boards at configurable refresh intervals including 200, 100, and 50 ms and
report process CPU as a percentage of one core. The default refresh interval
SHALL remain 200 ms.

#### Scenario: Benchmark outputs JSON matrix

- **WHEN** the benchmark runs against one or two boards for a configured refresh interval
- **THEN** it writes JSON containing CPU usage, refresh FPS/interval, redraw/ordered/setData timings, polling time, and block handoff metrics
- **AND** it does not use the operator's live config or capture locks

#### Scenario: Refresh interval can be changed for measurement

- **WHEN** a benchmark or test sets the refresh interval
- **THEN** the GUI timer interval changes and metrics can be reset and snapshotted without changing recording or protocol behavior
