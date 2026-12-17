# Spec Delta

## ADDED Requirements

### Requirement: Host detects acquisition timeline discontinuities from sync_tick

The host SHALL detect `sync_tick` discontinuities for v5/v6 streams without
changing Protocol v6. Confident forward gaps SHALL be reported as acquisition
timeline discontinuities, not automatically as UDP packet loss. The existing
`lost` counter SHALL keep its UDP sequence-gap meaning. `ClientStats` SHALL
expose `sync_gaps`, `missing_frames`, `timeline_unknown` and
`timeline_restarts`, and remain backward compatible with default values.

#### Scenario: Continuous stream produces no timeline gaps

- **WHEN** consecutive v6 blocks advance `sync_tick` by exactly `frames`
- **THEN** `sync_gaps`, `missing_frames`, `timeline_unknown` and `lost` do not increase

#### Scenario: Local gap is detected without changing lost

- **WHEN** a block is omitted while sequence stays continuous and `sync_tick` advances by `frames + N`
- **THEN** `sync_gaps` increases by one and `missing_frames` increases by `N`
- **AND** `lost` remains unchanged

#### Scenario: Network packet loss remains a lost error and timeline gap

- **WHEN** a packet is missing on the wire so both sequence and `sync_tick` advance
- **THEN** `lost` increases by the sequence gap and the timeline discontinuity is also detected

### Requirement: Timeline classification handles wrap, restarts and unknown cases

The detector SHALL handle 32-bit `sync_tick` wraparound separately from
acquisition restarts and re-anchors. Explicit timestamp/sequence/role restarts
SHALL re-anchor without inventing missing frames. When a discontinuity cannot
be confidently classified, the host SHALL report it as unknown rather than
silently resetting counters or fabricating a missing-frame count. Blocks
without a valid tick SHALL be excluded.

#### Scenario: 32-bit wraparound is continuous

- **WHEN** `sync_tick` crosses from `0xFFFFFFF0` to a post-wrap value with the expected frame step
- **THEN** no gap is reported

#### Scenario: Restart is handled separately

- **WHEN** timestamp, sequence or role evidence shows an explicit restart
- **THEN** the tracker re-anchors as a restart without inventing missing frames
- **AND** `lost` semantics are unchanged

#### Scenario: Unclassifiable discontinuity is reported as unknown

- **WHEN** `sync_tick` jumps but timestamp/sequence evidence contradicts a confident forward gap
- **THEN** `timeline_unknown` increases and an unknown event is reported rather than silently resetting counters

#### Scenario: Legacy v4 stream has no timeline detection

- **WHEN** the host receives v1-v4 blocks with no valid `sync_tick`
- **THEN** timeline gap counters remain zero and nothing is reported

### Requirement: Timeline gap state is visible in host interfaces

The CLI, console interpreter and main window SHALL expose the timeline gap
state for the active board without changing the existing `lost` display
semantics. The simulator SHALL be able to produce local gaps and network-loss
gaps in tests.

#### Scenario: CLI and console show gap state

- **WHEN** a client has detected timeline gaps or unknown discontinuities
- **THEN** status output exposes the new gap counters alongside the existing `lost` counter

#### Scenario: Simulator drives gap tests

- **WHEN** a test asks the simulator to omit blocks while keeping sequence continuous
- **THEN** the client detects a timeline gap with `lost` unchanged

#### Scenario: GUI status bar shows gap state

- **WHEN** the active board has timeline gaps
- **THEN** the main window status bar shows a gap indication separate from `lost`
