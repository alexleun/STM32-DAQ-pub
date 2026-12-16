# Spec Delta

## ADDED Requirements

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
