# daq-signal-generator Specification

## Purpose

Provides a controllable analog test signal from the board itself, so loopback,
skew, filter and calibration checks need no external generator.

## Requirements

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

### Requirement: Selectable frequency

The generator SHALL accept a frequency from **1 Hz to 10 kHz** with 0.1 Hz
resolution and SHALL produce the nearest achievable frequency within 1 % of the
request. Frequencies outside the range SHALL be refused without changing the
current output.

#### Scenario: Frequency is applied
- **WHEN** the operator sets 1000.0 Hz
- **THEN** the measured period on PA4 is 1.000 ms within 1 %

#### Scenario: Range is enforced
- **WHEN** the operator sets 0.5 Hz or 20 kHz
- **THEN** the board replies with an error
- **AND** the previous frequency remains active

### Requirement: Amplitude and offset

The generator SHALL accept a peak amplitude of 0-2047 DAC counts and an offset of
0-4095 counts, and SHALL refuse a setting whose peak would leave the 0-4095
range. Amplitude and offset SHALL also be readable and writable in volts using
the nominal 3.3 V reference. A sine or triangle SHALL not be clipped by the
requested settings.

#### Scenario: Full-scale guard
- **WHEN** the operator sets amplitude 2000 with offset 3000
- **THEN** the board refuses the setting with an error naming the range
- **AND** the previous amplitude and offset remain active

#### Scenario: Volts are equivalent
- **WHEN** the operator sets 1.0 V amplitude and 1.65 V offset
- **THEN** the resulting counts match the nominal 3.3 V scale
- **AND** the status reply reports both counts and volts

### Requirement: On, off and reset behavior

`SIG ON` SHALL start the output, `SIG OFF` SHALL stop the DAC and drive PA4 to
0 V, and `SIG RESET` SHALL restore sine at 1 kHz, half-scale amplitude and
mid-scale offset while leaving the output off. The generator SHALL keep running
independently of streaming and SHALL stop on an acquisition fault or a reset.

#### Scenario: Output stops cleanly
- **WHEN** the operator sends `SIG OFF`
- **THEN** PA4 settles at 0 V
- **AND** the status reply reports `state=off`

#### Scenario: Reset restores defaults
- **WHEN** the operator sends `SIG RESET`
- **THEN** the stored waveform is sine at 1 kHz with a 1 V peak and 1.65 V offset
- **AND** the output remains off until `SIG ON`

### Requirement: Generator control commands

The board SHALL accept `SIG`, `SIG ON|OFF`, `SIG WAVE <name>`, `SIG FREQ <hz>`,
`SIG AMP <counts>`, `SIG OFFSET <counts>` and `SIG RESET` on both the UDP control
plane and the serial console. `SIG` without arguments SHALL return the current
waveform, frequency, amplitude, offset and on/off state. Invalid arguments SHALL
return an error and leave the output unchanged.

#### Scenario: Status query
- **WHEN** the operator sends `SIG`
- **THEN** the reply contains `state=`, `wave=`, `freq=`, `amp=` and `offset=`

#### Scenario: Invalid waveform
- **WHEN** the operator sends `SIG WAVE noise`
- **THEN** the board replies with an error listing the supported waveforms
- **AND** the current waveform continues

### Requirement: Signal quality and update limit

The generator SHALL update the DAC at no more than 1 MSPS and SHALL use at least
64 points per period for frequencies at or below 3.9 kHz. Above that frequency it
SHALL use at least 32 points per period up to 10 kHz. The output SHALL be
monotonic within one count for `dc` and SHALL not produce gaps longer than one
update period while running.

#### Scenario: Sine is resolved
- **WHEN** the generator runs a 1 kHz sine
- **THEN** each period contains at least 64 distinct DAC updates

#### Scenario: High frequency degrades gracefully
- **WHEN** the generator runs a 10 kHz sine
- **THEN** each period contains at least 32 updates
- **AND** the output remains periodic and free of dropouts
