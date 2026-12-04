# Spec Delta

## MODIFIED Requirements

### Requirement: Eleven-channel 12-bit sampling at a fixed trigger rate

The system SHALL sample eleven channels on every trigger event: A0 (PA3), A1
(PC0), A2 (PC3) and A6 (PA5), A7 (PA6), A8 (PB1) from ADC1; A3 (PF3), A4 (PF5)
and A5 (PF10) from ADC3; and the internal voltage reference (VREFINT) and
temperature sensor. Samples SHALL be unsigned 12-bit values, right-aligned, in a
fixed order (A0-A8, VREFINT, temperature), and the trigger rate SHALL be 10 kHz,
giving each channel 10 kSPS.

#### Scenario: Nominal acquisition rate

- **WHEN** acquisition is running with the 10 kHz trigger active
- **THEN** the diagnostic output reports approximately 10,000 frames per second
- **AND** the VREFINT channel reports a stable raw value in the range 1300-1700

#### Scenario: Fixed channel order

- **WHEN** one frame is decoded from the sample stream
- **THEN** its eleven values are in the order A0, A1, A2, A3, A4, A5, A6, A7, A8,
  VREFINT, temperature

#### Scenario: ADC3 channels sample on the same trigger

- **WHEN** acquisition is running with the 10 kHz trigger active
- **THEN** the ADC3 channels A3, A4, A5 are converted on the same trigger event
  as ADC1, and the skew between the two converters is at most 5 µs

#### Scenario: Expanded channel maps one-to-one

- **WHEN** A6, A7 and A8 are each held at a different known level
- **THEN** each channel reports its own level and no two of them carry the same
  signal

#### Scenario: Scan still fits the trigger period

- **WHEN** acquisition runs continuously for at least 60 seconds with all eleven
  channels enabled
- **THEN** no ADC synchronisation fault is reported and the block rate matches
  the trigger rate
