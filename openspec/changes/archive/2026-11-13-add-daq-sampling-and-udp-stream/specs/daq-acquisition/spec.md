# Spec Delta

## Purpose

Defines deterministic multi-channel analog acquisition on the NUCLEO-F746ZG: a
timer-triggered ADC scan, DMA double buffering, a bounded queue, and diagnostics
that make sampling health observable without a debugger.

## ADDED Requirements

### Requirement: Five-channel 12-bit sampling at a fixed trigger rate

The system SHALL sample five channels on every trigger event: A0 (PA3), A1 (PC0),
A2 (PC3), the internal voltage reference (VREFINT), and the internal temperature
sensor. Samples SHALL be unsigned 12-bit values, right-aligned, in a fixed order
(A0, A1, A2, VREFINT, temperature), and the trigger rate SHALL be 10 kHz, giving
each channel 10 kSPS.

#### Scenario: Nominal acquisition rate

- **WHEN** acquisition is running with the 10 kHz trigger active
- **THEN** the diagnostic output reports approximately 10,000 frames per second
- **AND** the VREFINT channel reports a stable raw value in the range 1300-1700

#### Scenario: Fixed channel order

- **WHEN** one frame is decoded from the sample stream
- **THEN** its five values are in the order A0, A1, A2, VREFINT, temperature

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
