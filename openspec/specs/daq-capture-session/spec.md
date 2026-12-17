# daq-capture-session Specification

## Purpose

Defines what a capture on disk is: the session folder, the CSV data file, the
metadata that makes the capture interpretable without the application, and the
lifecycle guarantees that keep a capture usable after a crash.

## Requirements

### Requirement: Session folder

Each recording SHALL create a session folder under the configured capture root
named with the host start time and the board address, and SHALL contain
`data.csv`, `meta.json` and `events.log`. The folder SHALL be created before the
first block is written and SHALL never overwrite an existing session.

#### Scenario: New session

- **WHEN** a recording starts against `192.168.1.51` at 14:05:12 on 2 December
  2026
- **THEN** a folder named with that timestamp and address is created and contains
  the three session files

#### Scenario: Name collision

- **WHEN** a session folder with the same name already exists
- **THEN** a suffix is added and no existing file is overwritten

### Requirement: CSV data file

`data.csv` SHALL contain one header row and one row per sample frame: `time_s`, `sequence`, `frame`, then `tick` for version 5 streams, then one column per **logged** channel in `HELLO` order. `time_s` SHALL be seconds since capture start with millisecond resolution; samples SHALL be raw integer counts; rows SHALL be written only for packets whose checksum is valid. A capture with every channel logged SHALL contain all channel columns; a subset SHALL contain only the selected columns.

#### Scenario: Header follows discovery

- **WHEN** the board reports 17 channels in a known order and all are logged
- **THEN** the CSV header lists those 17 channel names in that order after the fixed columns, plus `tick` for a version 5 stream

#### Scenario: Subset of channels

- **WHEN** only A0 and A2 are logged
- **THEN** the CSV header contains those two channel columns after the fixed columns (and `tick` for a version 5 stream)
- **AND** every data row has two channel values

#### Scenario: Tick maps rows to the shared axis

- **WHEN** two version 5 captures from a master and a slave are read
- **THEN** each row carries the tick that identifies its sample instant
- **AND** adding the board's offset aligns the rows on one axis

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

### Requirement: Crash-tolerant lifecycle

The recorder SHALL flush written data at least once per second and SHALL leave
`data.csv` decodable when the process ends without closing. A session whose
metadata still reports a recording status SHALL be identifiable as incomplete.

#### Scenario: Process terminated while recording

- **WHEN** the recorder is killed during a run
- **THEN** the rows already flushed are readable and parse correctly
- **AND** the metadata identifies the session as incomplete

### Requirement: Event log

`events.log` SHALL record the recording start and stop, rate changes, operator
markers and detected sequence gaps, each with its capture-relative time and a text
description.

#### Scenario: Marker is recorded

- **WHEN** the operator adds a marker at 12.500 s
- **THEN** the event log contains a line at that time with the marker text

#### Scenario: Gap is recorded

- **WHEN** the sequence numbers show a gap during recording
- **THEN** the event log records the gap with its capture-relative time

### Requirement: Shared clock metadata

`meta.json` SHALL contain a `clock` object recording the board's role, the master board address, whether the session was armed, the latched tick at start, and the tick offset to the master. A standalone capture SHALL record `role=standalone` with a null offset. The metadata SHALL be sufficient to align the capture with another capture from the same armed session.

#### Scenario: Two aligned captures

- **WHEN** a master and an armed slave record the same session
- **THEN** both `meta.json` files name the same master and carry each board's offset
- **AND** a reader can map a slave row to the master's tick by adding the offset

#### Scenario: Standalone capture

- **WHEN** a board records without a shared clock
- **THEN** `meta.json` reports `role=standalone` and no offset
- **AND** the capture remains valid on its own

### Requirement: Digital samples in capture files

For protocol v6 recordings, each CSV row SHALL include a `DIO` column appended
after the selected analog channel columns. Its value SHALL be the frame's
16-bit DIO word written as four lowercase hexadecimal digits. `meta.json` SHALL
include a `dio` object with `bits=16`, pins `PE0-PE15`, column `DIO` and
encoding `hex4`. Version 4 and 5 recordings SHALL keep their existing columns
and SHALL NOT add a DIO column or `dio` metadata.

#### Scenario: Version 6 CSV header and rows

- **WHEN** a v6 session logs A0 and A2
- **THEN** the CSV header is `time_s, sequence, frame, tick, A0, A2, DIO`
- **AND** each row's `DIO` value matches the corresponding frame's 16-bit DIO word in four hex digits

#### Scenario: Metadata describes the digital column

- **WHEN** a v6 session closes
- **THEN** `meta.json` contains the `dio` object with bits, pins, column and encoding
- **AND** `csv.columns` includes `DIO`

#### Scenario: Digital logging is independent of analog selection

- **WHEN** the operator logs only A0 on a v6 board
- **THEN** the CSV contains A0 and DIO columns

#### Scenario: Legacy v5 capture is unchanged

- **WHEN** a v5 session is recorded
- **THEN** the CSV header has no `DIO` column and `meta.json` has no `dio` object

### Requirement: Capture metadata records acquisition timeline discontinuities

Session recordings SHALL record detected acquisition timeline discontinuities
in `events.log` and additive counts in `meta.json` (`sync_gaps`,
`missing_frames`, `timeline_unknown`, `timeline_restarts`). These SHALL be
separate from the existing `lost_packets` sequence-gap count. CSV columns and
rows SHALL remain unchanged for v4/v5/v6, and legacy recordings SHALL remain
readable.

#### Scenario: Confident timeline gap is logged

- **WHEN** a recording receives a block whose `sync_tick` has a confident forward gap
- **THEN** `events.log` contains a timeline gap event with the missing frame count and tick
- **AND** `meta.json` counts include the gap event and missing frames
- **AND** `lost_packets` is not used for that local gap

#### Scenario: Unknown discontinuity is logged

- **WHEN** a discontinuity cannot be classified confidently while recording
- **THEN** `events.log` records an unknown timeline discontinuity event
- **AND** `meta.json` counts include `timeline_unknown`

#### Scenario: Restart is logged without fabricated loss

- **WHEN** a recording observes an explicit restart/epoch re-anchor
- **THEN** `timeline_restarts` increases and no fabricated missing frames are added

#### Scenario: CSV format is preserved

- **WHEN** a v4, v5 or v6 session is recorded with timeline gap tracking active
- **THEN** the CSV header and rows remain the same format as before this change
- **AND** legacy v5 session tests still pass
