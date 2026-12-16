# Spec Delta

## ADDED Requirements

### Requirement: Per-board clock role and arming

The application SHALL let the operator select `standalone`, `master` or `slave`
for each connected board and SHALL provide an `Arm sync` action that commands the
master to emit the alignment pulse and then reads every board's latched trigger
count. It SHALL compute and display each board's tick offset to the master and
SHALL report the arm as failed if a board did not latch a new value.

#### Scenario: Two boards are armed

- **WHEN** the operator sets one board to master and the other to slave, then
  presses `Arm sync`
- **THEN** the application shows `sync ok` and the slave's offset in ticks
- **AND** each board's role is visible in its tab or status line

#### Scenario: A board is not ready

- **WHEN** a board is still standalone or did not latch the pulse
- **THEN** `Arm sync` reports which board failed and does not claim alignment
- **AND** the other boards keep their current state

### Requirement: Shared clock status and loss indication

The application SHALL show the clock role, current trigger count and last
computed offset for the active board, and SHALL warn when a slave reports
`FAULT: SYNC CLOCK`. The warning SHALL apply only to that board and SHALL NOT
stop the other sessions.

#### Scenario: Slave loses the clock

- **WHEN** a slave stops receiving the clock during multi-board capture
- **THEN** its tab and status show a clock fault
- **AND** the master and other boards continue streaming and recording

#### Scenario: Tick is visible

- **WHEN** a version 5 block arrives
- **THEN** the status area shows the block's `sync_tick` and the board's offset
  relative to the master
