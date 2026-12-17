# daq-acquisition Specification

## Purpose
Defines deterministic multi-channel analog acquisition on the NUCLEO-F746ZG: a
timer-triggered ADC scan, DMA double buffering, a bounded queue, and diagnostics
that make sampling health observable without a debugger.

## Requirements

### Requirement: Fifteen-channel 12-bit sampling at a fixed trigger rate

The system SHALL sample fifteen external channels on every trigger: A0-A14 (PA3, PC0, PC3, PF3, PF5, PF10, PA5, PA6, PB1, PC2, PF4, PF6, PF7, PF8, PF9), VREFINT and temperature, as unsigned 12-bit values in that order at a 10 kHz trigger, published in 40-frame blocks. Standalone and master roles SHALL trigger from the internal timer; slave role SHALL trigger from the shared `CLK` rising edge. Each accepted trigger SHALL increment a free-running 32-bit counter.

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

### Requirement: Double-buffered DMA block publication

The system SHALL use circular DMA to fill two frame blocks and SHALL publish a
block only when the DMA has completed writing that entire block. Each completed
block SHALL be published exactly once, and the half-transfer and full-transfer
events SHALL alternate without duplicating or skipping a block.

#### Scenario: Alternating half and full transfers

- **WHEN** DMA completes the first half of the circular buffer
- **THEN** exactly one block containing the first half is published
- **WHEN** DMA then completes the second half
- **THEN** exactly one block containing the second half is published

#### Scenario: Sustained sampling does not skip blocks

- **WHEN** acquisition runs continuously for at least 60 seconds
- **THEN** the number of published blocks matches the number expected from the
  trigger rate and block size within the allowed tolerance

### Requirement: Bounded block queue with explicit loss accounting

The system SHALL queue completed blocks in a fixed-capacity single-producer /
single-consumer ring buffer. Producing a block SHALL never block the DMA
interrupt. If the queue is full, the incoming block SHALL be discarded, the
previously queued blocks SHALL remain intact, and a drop counter SHALL be
incremented.

#### Scenario: Consumer stalls

- **WHEN** the consumer stops draining the queue for longer than the queue depth
  allows
- **THEN** sampling continues, the drop counter increases, and the system does not
  hang or reset

#### Scenario: Consumer keeps up

- **WHEN** the consumer drains at least as fast as blocks are produced
- **THEN** the drop counter remains unchanged after the initial startup period

### Requirement: Human-readable acquisition diagnostics

The system SHALL print an acquisition status line over USART3 at least every
2 seconds. The line SHALL include the measured frame rate, published block count,
dropped block count, and DMA/ADC error flags. Counters SHALL be monotonic except
when explicitly reset at startup.

#### Scenario: Status line is observable

- **WHEN** the board is running and the serial console is opened at 115200 8N1
- **THEN** a status line appears at least every 2 seconds with the required fields

#### Scenario: Loss is visible

- **WHEN** blocks are dropped because the consumer is too slow
- **THEN** the next status line reports a larger drop count than the previous line

### Requirement: Acquisition failure is safe and visible

If ADC, timer, or DMA initialization fails, the system SHALL NOT start acquisition
or claim that streaming is available. It SHALL report the failure on the serial
console, indicate the fault with at least one on-board LED, and remain in a
diagnostic loop.

#### Scenario: Initialization failure

- **WHEN** any acquisition initialization step returns an error
- **THEN** the serial console reports the failing subsystem
- **AND** the LEDs indicate a fault pattern
- **AND** no sample packets are transmitted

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
