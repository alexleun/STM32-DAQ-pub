# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Eleven-channel 12-bit sampling at a fixed trigger rate`
- TO: `### Requirement: Fifteen-channel 12-bit sampling at a fixed trigger rate`

## MODIFIED Requirements

### Requirement: Fifteen-channel 12-bit sampling at a fixed trigger rate

The system SHALL sample fifteen external channels on every trigger event: A0
(PA3), A1 (PC0), A2 (PC3), A6 (PA5), A7 (PA6), A8 (PB1), VREFINT and temperature
from ADC1; A3 (PF3), A4 (PF5), A5 (PF10), A9 (PC2), A10 (PF4), A11 (PF6), A12
(PF7), A13 (PF8) and A14 (PF9) from ADC3. Samples SHALL be unsigned 12-bit in the
order A0-A14, VREFINT, temperature at a 10 kHz trigger, published in 40-frame
blocks.

#### Scenario: Nominal acquisition rate

- **WHEN** acquisition is running with the 10 kHz trigger active
- **THEN** the diagnostic output reports approximately 10,000 frames per second
- **AND** the VREFINT channel reports a stable raw value in the range 1300-1700

#### Scenario: Fixed channel order

- **WHEN** one frame is decoded from the sample stream
- **THEN** its seventeen values are in the order A0-A14, VREFINT, temperature

#### Scenario: ADC3 channels sample on the same trigger

- **WHEN** acquisition is running with the 10 kHz trigger active
- **THEN** all ADC3 channels are converted on the same trigger event as ADC1, and
  the skew between the two converters is at most 5 µs

#### Scenario: Expanded channel maps one-to-one

- **WHEN** A9, A10 and A11 are each held at a different known level
- **THEN** each channel reports its own level and no two of them carry the same
  signal

#### Scenario: Scan still fits the trigger period

- **WHEN** acquisition runs continuously for at least 60 seconds with all
  seventeen channels enabled
- **THEN** no ADC synchronisation fault is reported and the block rate matches
  the trigger rate divided by 40
