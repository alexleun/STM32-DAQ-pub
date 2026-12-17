# Spec Delta

## ADDED Requirements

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
