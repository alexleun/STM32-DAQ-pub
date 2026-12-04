# daq-acquisition Specification

## Purpose
Defines deterministic multi-channel analog acquisition on the NUCLEO-F746ZG: a
timer-triggered ADC scan, DMA double buffering, a bounded queue, and diagnostics
that make sampling health observable without a debugger.

## Requirements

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
