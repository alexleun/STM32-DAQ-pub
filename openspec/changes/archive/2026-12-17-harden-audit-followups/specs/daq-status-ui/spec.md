# Spec Delta

## ADDED Requirements

### Requirement: Startup network initialization fault remains visible

If network initialization fails during application startup, the firmware SHALL
retain the `NET init` fault through UI initialization and SHALL keep showing it
in the fault indication and console/status output. ADC acquisition startup
SHALL proceed unchanged unless acquisition itself failed.

#### Scenario: Network initialization failure persists

- **WHEN** `Net_Init()` fails during startup and `UI_Init()` runs afterward
- **THEN** the UI fault indication and periodic fault output still report `NET init`
- **AND** acquisition continues to run if it started successfully

#### Scenario: Normal startup unaffected

- **WHEN** network initialization succeeds
- **THEN** startup behaves as before with no external fault

### Requirement: Console numeric arguments are validated before use

Serial console numeric arguments SHALL be parsed and range-checked before
narrowing or applying them. Invalid, negative, empty where required,
out-of-range, overflowing or trailing-junk values SHALL return an error and
SHALL NOT change active port, rate, stall, skip or clock settings. Supported
trigger rate presets SHALL remain unchanged.

#### Scenario: Invalid stream port is refused

- **WHEN** `stream start 192.168.1.106 70000` or a non-numeric port is entered
- **THEN** the console returns an error and the current stream destination port is unchanged

#### Scenario: Invalid debug duration is refused

- **WHEN** `debug stall` or `debug txskip` receives a negative, junk or out-of-range duration
- **THEN** the console returns an error and no stall or skip is activated

#### Scenario: Invalid sync rate label is refused

- **WHEN** `SYNC RATE` receives a malformed, zero where invalid, or overflowing value
- **THEN** the command returns an error and the prior rate label/settings are unchanged

#### Scenario: Valid numeric commands still work

- **WHEN** valid `stream start`, `debug stall/txskip`, `SYNC RATE` and `RATE` values are entered
- **THEN** they behave as before and the supported rate presets remain `10000`, `5000`, `2000`, `1000`

### Requirement: Checked numeric parsing helper is reused

The firmware SHALL use a common decimal-unsigned parsing routine for the new
console checks so empty, signed, non-digit, trailing-junk and overflow cases
are handled consistently across commands.

#### Scenario: Parser edge cases are consistent

- **WHEN** a numeric argument is empty, starts with `-` or `+`, contains trailing characters or exceeds `uint32_t`
- **THEN** each checked command rejects it with an error before narrowing
