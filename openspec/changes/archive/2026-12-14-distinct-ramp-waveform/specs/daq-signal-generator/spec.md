# Spec Delta

## MODIFIED Requirements

### Requirement: Waveform selection

The board SHALL generate one of `sine`, `triangle`, `ramp`, `square`, `saw` or
`dc` on DAC1_OUT1 (PA4). `triangle` SHALL be symmetric, `ramp` SHALL be a rising
one-way ramp, and `saw` SHALL be a falling one-way ramp. The skew preset SHALL be
a triangle at 122.07 Hz, 2047 amplitude and 2048 offset, preserving the
1 count/µs rising slope. The selected waveform SHALL be reported by the status
command.

#### Scenario: Default is off
- **WHEN** the board boots or resets
- **THEN** the generator is off and PA4 is at 0 V
- **AND** the status reply reports `state=off`

#### Scenario: Sine is selected
- **WHEN** the operator selects `sine` and switches the generator on
- **THEN** PA4 carries a sine wave at the configured frequency and amplitude

#### Scenario: Ramp slope is preserved
- **WHEN** the operator selects `triangle` at 122.07 Hz, 2047 amplitude and 2048
  offset (the skew preset)
- **THEN** the rising slope is 1 count per microsecond within 2 %
- **AND** the existing skew tool can use it without recalibration

#### Scenario: Ramp rises one way
- **WHEN** the operator selects `ramp`
- **THEN** the output rises linearly from low to high over one period
- **AND** it returns to low at the period boundary without a descending segment

#### Scenario: Saw falls one way
- **WHEN** the operator selects `saw`
- **THEN** the output falls linearly from high to low over one period
- **AND** it returns to high at the period boundary without a rising segment
