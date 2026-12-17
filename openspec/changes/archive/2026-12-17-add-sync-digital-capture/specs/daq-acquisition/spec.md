# Spec Delta

## ADDED Requirements

### Requirement: Synchronous digital sampling on every trigger

On each accepted acquisition trigger (TIM2 or shared CLK edge), the firmware
SHALL sample the 16 GPIOE pin levels (DIO0-DIO15) at the trigger instant and
store one 16-bit word per frame in the 40-frame block. Bit N SHALL be DIO<N>
(PE<N>); the word SHALL reflect the physical pin levels including output
readback and SHALL align with the analog frame at the same index. Digital
sampling SHALL NOT change the trigger rate, ADC timing or drop accounting.

#### Scenario: Block carries digital frames

- **WHEN** a protocol v6 stream is active
- **THEN** each 40-frame block contains 40 DIO words aligned with the analog frame indices

#### Scenario: Digital transition appears in the stream

- **WHEN** an input bit changes at a known trigger (for example PE8 looped from PE0)
- **THEN** the block's DIO word for that frame reflects the new pin level

#### Scenario: Outputs and input pulls are sampled

- **WHEN** a line is configured as an output or an input with pull-up
- **THEN** the sampled DIO bit reflects the physical pin level produced by that configuration

#### Scenario: Sampling does not disturb analog timing

- **WHEN** a 60-second capture runs with digital sampling enabled
- **THEN** the block rate stays at the configured trigger rate divided by 40
- **AND** board drops and DMA errors remain zero

#### Scenario: Slave role samples DIO from CLK edges

- **WHEN** a board is in slave role and triggers from the shared clock bus
- **THEN** every published block carries DIO samples for its 40 CLK-triggered frames
