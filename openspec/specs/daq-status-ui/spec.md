# daq-status-ui Specification

## Purpose
Defines how the board shows that it is alive and what it is doing: LED
semantics for heartbeat, acquisition, link/stream, and fault states, plus a
serial status display and a small interactive command interface.

## Requirements

### Requirement: LED system heartbeat

LD1 SHALL blink at 1 Hz (500 ms on, 500 ms off) while the main scheduler is
running. The heartbeat SHALL be driven by a non-blocking timer based on the
system tick, not by a blocking delay.

#### Scenario: Normal heartbeat

- **WHEN** the firmware is running and the main loop is not blocked
- **THEN** LD1 visibly blinks at approximately 1 Hz

#### Scenario: Heartbeat stops on a hard fault

- **WHEN** the main scheduler stops running
- **THEN** LD1 stops blinking

### Requirement: LED acquisition activity

LD2 SHALL blink at approximately 2 Hz while acquisition is producing blocks and
SHALL be off when acquisition is stopped, failed, or not initialized.

#### Scenario: Acquisition active

- **WHEN** acquisition is running normally
- **THEN** LD2 blinks at approximately 2 Hz

#### Scenario: Acquisition stopped

- **WHEN** acquisition is not running
- **THEN** LD2 is off

### Requirement: LED link and stream state

LD3 SHALL indicate network state: off when the Ethernet link is down, 1 Hz
blinking when the link is up but no UDP stream is active, and continuously on
while a stream is active.

#### Scenario: Link down

- **WHEN** the Ethernet cable is disconnected
- **THEN** LD3 is off

#### Scenario: Link up, not streaming

- **WHEN** the cable is connected but no host has started a stream
- **THEN** LD3 blinks at approximately 1 Hz

#### Scenario: Streaming

- **WHEN** a UDP stream is active
- **THEN** LD3 is continuously on

### Requirement: Fault indication

When acquisition, DMA, or critical initialization fails, all three LEDs SHALL
blink together at approximately 5 Hz, and the serial console SHALL print a fault
message naming the failed subsystem at least once per second. Normal LED
patterns SHALL be suspended while the fault state is active.

#### Scenario: Acquisition initialization failure

- **WHEN** ADC, timer, or DMA initialization fails
- **THEN** all LEDs blink at approximately 5 Hz
- **AND** the serial console repeatedly reports the failing subsystem

### Requirement: Boot banner and periodic status

The board SHALL print a boot banner over USART3 that includes the board name,
MCU, clock, IP address, acquisition configuration, and UDP ports. It SHALL print
a compact status line at least every 2 seconds containing uptime, acquisition
rate, block count, drop count, DMA error count, link state, stream state, packet
count, and skip count.

#### Scenario: Boot banner

- **WHEN** the board resets and the serial console is open at 115200 8N1
- **THEN** a banner identifies the board, clock, IP, acquisition setup, and ports

#### Scenario: Periodic status

- **WHEN** the board is running
- **THEN** a compact status line appears at least every 2 seconds with the
  required fields

### Requirement: Interactive serial command interface

The board SHALL accept newline-terminated commands over USART3, case
insensitively, without blocking acquisition. Input SHALL be limited to a fixed
maximum length and SHALL tolerate backspace. Unknown commands SHALL produce an
error that includes a `help` hint.

#### Scenario: Help

- **WHEN** the user sends `help`
- **THEN** the board lists the supported commands

#### Scenario: Unknown command

- **WHEN** the user sends an unrecognized command
- **THEN** the board prints an error and a `help` hint
- **AND** the current state is unchanged

#### Scenario: Line editing

- **WHEN** the user types characters and uses backspace before pressing Enter
- **THEN** the edited line is parsed as the command

### Requirement: Core console commands

The board SHALL provide `help`, `status`, `ui compact`, `ui dashboard`, and
`reset`. `status` SHALL print a detailed snapshot, `reset` SHALL clear
acquisition and stream counters, and the `ui` command SHALL select the display
mode.

#### Scenario: Status snapshot

- **WHEN** the user sends `status`
- **THEN** the board prints detailed acquisition, network, and stream counters

#### Scenario: Display mode command

- **WHEN** the user sends `ui dashboard` or `ui compact`
- **THEN** the board switches to that display mode and acknowledges it

#### Scenario: Reset counters

- **WHEN** the user sends `reset`
- **THEN** the acquisition and stream counters restart from zero

### Requirement: Stream control commands

The board SHALL provide `stream start [ip] [port]` and `stream stop` on the
serial console. When the IP and port are omitted, `stream start` SHALL use
`192.168.1.106:5001`.

#### Scenario: Start from the console

- **WHEN** the user sends `stream start 192.168.1.106 5001`
- **THEN** the board starts streaming to that destination and acknowledges it

#### Scenario: Stop from the console

- **WHEN** the user sends `stream stop`
- **THEN** the board stops streaming and acknowledges it

### Requirement: Display modes and button control

The board SHALL support a default scrolling compact mode and an opt-in ANSI
dashboard mode that redraws a fixed multi-line status display. A short press of
the user button SHALL toggle between the modes; a long press of at least 2
seconds SHALL print the command help. Button handling SHALL be debounced and
non-blocking.

#### Scenario: Toggle display mode

- **WHEN** the user short-presses B1
- **THEN** the display switches between compact and dashboard modes
- **AND** the selection is acknowledged on the console

#### Scenario: Dashboard refresh

- **WHEN** dashboard mode is active
- **THEN** the display is cleared and redrawn with current counters at least
  every 2 seconds

#### Scenario: Long press

- **WHEN** the user holds B1 for at least 2 seconds
- **THEN** the board prints the command help

### Requirement: Status presentation does not disrupt acquisition

LED updates and command parsing SHALL run from the main loop using the system
tick, and SHALL NOT be called from DMA or Ethernet callbacks. Serial output MAY
block briefly while a line is transmitted but SHALL be bounded to one status
line or command response per update.

#### Scenario: Acquisition continues while printing

- **WHEN** a status line or command response is being printed
- **THEN** acquisition counters continue to advance and the drop counter does not
  grow solely because of the print

### Requirement: Signal generator console commands

The serial console help SHALL list the `sig` commands, and the periodic status
line SHALL include the generator state when it is on. A `sig` command with a bad
argument SHALL print an error naming the accepted values and SHALL leave the
output unchanged.

#### Scenario: Help lists the commands
- **WHEN** the operator types `help`
- **THEN** the output includes `sig on|off`, `sig wave`, `sig freq`, `sig amp`,
  `sig offset` and `sig reset`

#### Scenario: Generator state is visible
- **WHEN** the generator is on and a periodic status line is printed
- **THEN** the line includes the waveform and frequency

#### Scenario: Bad argument
- **WHEN** the operator types `sig freq 0`
- **THEN** the console prints an error with the accepted range
- **AND** the current output continues

### Requirement: Clock state on the console

The serial console SHALL accept `sync role <standalone|master|slave>`, `sync arm`, `sync status` and `sync rate <hz>` and SHALL include the clock role and current trigger count in the periodic status line when the role is not standalone. The boot banner SHALL report the configured role.

#### Scenario: Clock state is visible

- **WHEN** the board is in master or slave role and a status line is printed
- **THEN** the line includes `clock=master` or `clock=slave` and the current tick

#### Scenario: Clock loss is reported

- **WHEN** a slave detects missing CLK edges
- **THEN** the console prints `FAULT: SYNC CLOCK` at least once per second
- **AND** the LED fault pattern is active

### Requirement: Digital I/O console commands

The serial console SHALL accept the `DIO` command grammar shared with the UDP
control plane and print the same reply strings. `help` SHALL list the `dio`
commands and the detailed `status` output SHALL include the `DIO` status line.
A bad `DIO` argument SHALL print `ERR DIO` and leave the port unchanged.

#### Scenario: Help lists the digital I/O commands

- **WHEN** the operator types `help`
- **THEN** the output includes `dio status`, `dio dir`, `dio out`, `dio set`,
  `dio clr`, `dio read`, `dio pull` and `dio reset`

#### Scenario: Console command matches UDP

- **WHEN** the operator types `dio dir 0001` then `dio out 0001`
- **THEN** console output contains `OK DIO dir=0001 out=0001` and the current `in=` sample
- **AND** the same commands over UDP produce the same replies and pin levels

#### Scenario: Detailed status shows the port

- **WHEN** the operator types `status`
- **THEN** the printed snapshot includes a `dio` line with direction, output latch, pin sample and pull mode

#### Scenario: Bad argument is refused

- **WHEN** the operator types `dio pull maybe`
- **THEN** the console prints `ERR DIO`
- **AND** the port direction, latch and pull mode are unchanged
