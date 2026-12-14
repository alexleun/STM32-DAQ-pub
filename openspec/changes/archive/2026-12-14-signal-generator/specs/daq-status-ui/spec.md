# Spec Delta

## ADDED Requirements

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
