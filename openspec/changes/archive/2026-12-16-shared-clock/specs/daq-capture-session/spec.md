# Spec Delta

## MODIFIED Requirements

### Requirement: CSV data file

`data.csv` SHALL contain one header row and one row per sample frame: `time_s`,
`sequence`, `frame`, then `tick` for version 5 streams, then one column per
**logged** channel in `HELLO` order. `time_s` SHALL be seconds since capture start
with millisecond resolution; samples SHALL be raw integer counts; rows SHALL be
written only for packets whose checksum is valid. A capture with every channel
logged SHALL contain all channel columns; a subset SHALL contain only the
selected columns.

#### Scenario: Header follows discovery

- **WHEN** the board reports 17 channels in a known order and all are logged
- **THEN** the CSV header lists those 17 channel names in that order after the
  fixed columns, plus `tick` for a version 5 stream

#### Scenario: Subset of channels

- **WHEN** only A0 and A2 are logged
- **THEN** the CSV header contains those two channel columns after the fixed
  columns (and `tick` for a version 5 stream)
- **AND** every data row has two channel values

#### Scenario: Tick maps rows to the shared axis

- **WHEN** two version 5 captures from a master and a slave are read
- **THEN** each row carries the tick that identifies its sample instant
- **AND** adding the board's offset aligns the rows on one axis

#### Scenario: Invalid packet

- **WHEN** a packet fails checksum validation
- **THEN** none of its frames appear in the CSV

## ADDED Requirements

### Requirement: Shared clock metadata

`meta.json` SHALL contain a `clock` object recording the board's role, the master
board address, whether the session was armed, the latched tick at start, and the
tick offset to the master. A standalone capture SHALL record `role=standalone`
with a null offset. The metadata SHALL be sufficient to align the capture with
another capture from the same armed session.

#### Scenario: Two aligned captures

- **WHEN** a master and an armed slave record the same session
- **THEN** both `meta.json` files name the same master and carry each board's
  offset
- **AND** a reader can map a slave row to the master's tick by adding the offset

#### Scenario: Standalone capture
- **WHEN** a board records without a shared clock
- **THEN** `meta.json` reports `role=standalone` and no offset
- **AND** the capture remains valid on its own
