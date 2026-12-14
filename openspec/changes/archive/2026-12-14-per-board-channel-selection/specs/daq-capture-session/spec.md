# Spec Delta

## MODIFIED Requirements

### Requirement: CSV data file

`data.csv` SHALL contain one header row and one row per sample frame, with columns
`time_s`, `sequence`, `frame`, followed by one column per **logged** channel in the
order reported by `HELLO`. `time_s` SHALL be seconds since capture start with
millisecond resolution, and samples SHALL be the raw integer counts. Rows SHALL be
written only for packets whose checksum is valid. A capture with every channel
logged SHALL contain all channel columns; a subset SHALL contain only the selected
columns.

#### Scenario: Header follows discovery

- **WHEN** the board reports 17 channels in a known order and all are logged
- **THEN** the CSV header lists those 17 channel names in that order after the
  three fixed columns

#### Scenario: Subset of channels

- **WHEN** only A0 and A2 are logged
- **THEN** the CSV header is `time_s, sequence, frame, A0, A2`
- **AND** every data row has exactly two channel values

#### Scenario: Invalid packet

- **WHEN** a packet fails checksum validation
- **THEN** none of its frames appear in the CSV

### Requirement: Session metadata

`meta.json` SHALL record the `HELLO` identity line and every channel descriptor,
each with a `logged` flag, the CSV column set, protocol version, sample rate,
board address, host adapter address, application version, operator, run note,
start time in ISO 8601 with UTC offset, and the board timestamp anchor. At close
it SHALL also record block count, duration, invalid and dropped counts, and a
completion status.

#### Scenario: Metadata matches the stream

- **WHEN** a session is opened after recording
- **THEN** the metadata lists every channel with its logged flag
- **AND** the `logged` channels match the CSV columns in `HELLO` order

#### Scenario: Logged selection is recorded

- **WHEN** a session logs a subset of the board's channels
- **THEN** `meta.json` records the selected column names
- **AND** the unselected descriptors are present with `logged=false`

#### Scenario: Close finalises metadata

- **WHEN** a recording is stopped normally
- **THEN** the metadata is rewritten with final counts and a completed status
