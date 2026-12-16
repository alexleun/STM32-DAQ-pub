# Spec Delta

## ADDED Requirements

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
