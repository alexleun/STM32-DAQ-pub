# Spec Delta

## ADDED Requirements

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
