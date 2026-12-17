# Spec Delta

## ADDED Requirements

### Requirement: Digital samples in client and simulator

`SampleBlock` SHALL expose `dio` as a tuple of 16-bit integers, one per frame,
or `None` for version 1-5 packets. The client SHALL decode the v6 DIO trailer
alongside the analog values. The simulator SHALL emit protocol v6 packets with
one DIO word per frame reflecting its modeled pin state, including output
loopback and injected external inputs, so demo mode and tests can drive
synchronous digital data without hardware.

#### Scenario: Version 6 block exposes DIO

- **WHEN** the client receives a version 6 packet
- **THEN** `block.dio` has one entry per frame matching the packet trailer
- **AND** `block.values` still contains the 17 analog values per frame

#### Scenario: Legacy block has no DIO

- **WHEN** the client receives a version 4 or 5 packet
- **THEN** `block.dio` is `None`

#### Scenario: Simulator carries injected digital levels

- **WHEN** a test injects an external level on DIO8 in the simulator and receives a block
- **THEN** every `block.dio` word reflects that level on bit 8

#### Scenario: Simulator DIO output follows its latch

- **WHEN** the simulator's DIO port is configured as output and its latch changes
- **THEN** subsequent simulated frames carry the updated pin level

### Requirement: Digital inputs panel in the window

The main window SHALL provide a **Digital inputs** panel/dock for the active
board showing D0-D15 (DIO0-DIO15) and the 4-digit hexadecimal DIO word from the
latest frame, updating live while streaming. Switching the active board SHALL
show that board's latest digital state. For legacy v4/v5 streams the panel
SHALL state that synchronous digital capture is unavailable, and the panel
SHALL be restorable from the View menu.

#### Scenario: Live digital updates in demo mode

- **WHEN** a v6 stream is running in demo mode and the digital pin state changes
- **THEN** the Digital inputs panel updates D0-D15 and the hex DIO word from the latest block

#### Scenario: Panel follows the active board

- **WHEN** two boards have different DIO states and the operator switches tabs
- **THEN** the panel shows the newly active board's latest digital state

#### Scenario: Legacy stream is reported

- **WHEN** the active board streams protocol v5
- **THEN** the panel reports that synchronous digital capture is unavailable
- **AND** the analog trend, values and recording continue normally

#### Scenario: Panel is restorable

- **WHEN** the operator closes the Digital inputs dock and selects it in the View menu
- **THEN** the panel is shown again
