# Spec Delta

## MODIFIED Requirements

### Requirement: Fifteen-channel 12-bit sampling at a fixed trigger rate

The system SHALL sample fifteen external channels on every trigger: A0-A14 (PA3,
PC0, PC3, PF3, PF5, PF10, PA5, PA6, PB1, PC2, PF4, PF6, PF7, PF8, PF9), VREFINT
and temperature, as unsigned 12-bit values in that order at a 10 kHz trigger,
published in 40-frame blocks. Standalone and master roles SHALL trigger from the
internal timer; slave role SHALL trigger from the shared `CLK` rising edge. Each
accepted trigger SHALL increment a free-running 32-bit counter.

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

#### Scenario: Slave is externally triggered

- **WHEN** a board is in slave role and a rising edge arrives on the shared CLK
  input
- **THEN** exactly one ADC sequence starts on that edge
- **AND** the internal timer is not used as a trigger source

#### Scenario: Trigger counter advances

- **WHEN** N accepted triggers have occurred since reset
- **THEN** the trigger counter equals N modulo 2^32
