# Spec Delta

## ADDED Requirements

### Requirement: Clock state on the console

The serial console SHALL accept `sync role <standalone|master|slave>`,
`sync arm`, `sync status` and `sync rate <hz>` and SHALL include the clock role
and current trigger count in the periodic status line when the role is not
standalone. The boot banner SHALL report the configured role.

#### Scenario: Clock state is visible

- **WHEN** the board is in master or slave role and a status line is printed
- **THEN** the line includes `clock=master` or `clock=slave` and the current tick

#### Scenario: Clock loss is reported

- **WHEN** a slave detects missing CLK edges
- **THEN** the console prints `FAULT: SYNC CLOCK` at least once per second
- **AND** the LED fault pattern is active
