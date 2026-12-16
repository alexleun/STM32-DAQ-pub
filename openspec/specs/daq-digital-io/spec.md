# daq-digital-io Specification

## Purpose

Provides a 16-bit general-purpose digital I/O port on GPIOE, with per-line
direction and pull selection, safe defaults and one command grammar shared by
the UDP control plane and the serial console.

## Requirements

### Requirement: Sixteen-line digital port on GPIOE

The board SHALL expose GPIOE pins PE0-PE15 as a 16-bit digital port named
DIO0-DIO15, where mask bit N corresponds to pin PEn and DIO<N>. The lines SHALL
use 3.3 V CMOS levels and SHALL NOT share pins with the analog inputs, Ethernet,
USB, serial console, shared clock or PA4 generator.

#### Scenario: Pin-to-bit mapping

- **WHEN** the port is configured with direction mask `0001` and output latch `0001`
- **THEN** PE0 (DIO0) drives high and PE1-PE15 remain undriven inputs

#### Scenario: Port is independent of other functions

- **WHEN** the board is acquiring analog samples, streaming over UDP and running the PA4 generator while the digital port is used
- **THEN** the acquisition rate, sample sequence and generator output are unchanged

### Requirement: Safe default and reset state

On boot, on MCU reset and after `DIO RESET`, all 16 lines SHALL be inputs with
internal pull-downs, the 16-bit output latch SHALL be zero, and no pin SHALL
drive an external voltage. Direction, output latch and pull state SHALL NOT
persist across a reset.

#### Scenario: Boot is passive

- **WHEN** the board boots or resets
- **THEN** `DIO` reports `dir=0000 out=0000 pull=down`
- **AND** every PE0-PE15 pin is high impedance with a pull-down

#### Scenario: Reset restores the safe state

- **WHEN** outputs are configured and high and the host sends `DIO RESET`
- **THEN** the board replies `OK DIO dir=0000 out=0000 in=<sample> pull=down`
- **AND** every line is again an input with pull-down

### Requirement: Per-line direction and output latch

Each line SHALL be independently selectable as an input or push-pull output via
a 16-bit direction mask where 1 means output and 0 means input. A 16-bit output
latch SHALL hold the driven value for output lines; changing direction SHALL
NOT alter the latch, and switching a line to output SHALL drive its current
latch bit.

#### Scenario: Mixed input and output lines

- **WHEN** the host sends `DIO DIR 00ff`
- **THEN** DIO0-DIO7 become push-pull outputs and DIO8-DIO15 remain inputs

#### Scenario: Output latch survives a direction change

- **WHEN** DIO8 is an input, the host sends `DIO OUT 0100`, and then sends `DIO DIR 0100`
- **THEN** DIO8 immediately drives high and the other 15 lines are not driven by the board

#### Scenario: Output cannot be changed through an input pin

- **WHEN** DIO3 is an input and its latch bit is written high
- **THEN** PE3 stays high impedance and does not drive high until its direction becomes output

### Requirement: Output latch updates

`DIO OUT <mask>` SHALL replace all 16 output latch bits with the mask.
`DIO SET <mask>` SHALL set the masked latch bits to one and `DIO CLR <mask>`
SHALL clear the masked latch bits to zero, leaving all other latch bits
unchanged.

#### Scenario: Set and clear individual bits

- **WHEN** the latch is `0001` and the host sends `DIO SET 0004` then `DIO CLR 0001`
- **THEN** the latch becomes `0004` and output pins DIO0-DIO15 reflect that latch

#### Scenario: Write the whole latch

- **WHEN** the host sends `DIO OUT 00a5`
- **THEN** the 16-bit output latch becomes `00a5`

### Requirement: Input sampling and pull selection

`DIO READ` and the `in` field of a status reply SHALL return a fresh 16-bit
sample of all 16 physical pin levels, including output pins read back from the
pin. Input lines SHALL use a selectable internal pull-down, pull-up or no pull;
the default SHALL be pull-down. `DIO PULL` SHALL change input lines only and
SHALL NOT affect output lines.

#### Scenario: Read external input levels

- **WHEN** an input line is held at 3.3 V and another input line is held at 0 V
- **THEN** `DIO READ` reports 1 for the high line and 0 for the low line at the corresponding mask bits

#### Scenario: Output readback

- **WHEN** DIO4 is an output driving high
- **THEN** `DIO READ` reports bit 4 as 1

#### Scenario: Pull-up changes a floating input

- **WHEN** an input pin is undriven and the host sends `DIO PULL up`
- **THEN** `DIO READ` reports 1 on that input line
- **AND** after `DIO PULL down` it reports 0

#### Scenario: Pull mode applies only to inputs

- **WHEN** DIO0 is an output driving low and the host sends `DIO PULL up`
- **THEN** DIO0 remains driven low and reads 0

### Requirement: DIO command set and validation

The board SHALL accept the case-insensitive commands `DIO`, `DIO STATUS`,
`DIO DIR <mask>`, `DIO OUT <mask>`, `DIO SET <mask>`, `DIO CLR <mask>`,
`DIO READ`, `DIO PULL <down|up|none>` and `DIO RESET`. A mask SHALL be one to
four hexadecimal digits with an optional `0x` prefix. An invalid command or
argument SHALL return `ERR DIO` and SHALL leave direction, latch and pull
unchanged.

#### Scenario: Accepted mask forms

- **WHEN** the host sends `DIO OUT 1`, `DIO OUT 0x0001` or `DIO OUT FFFF`
- **THEN** the board accepts each command as the corresponding 16-bit mask

#### Scenario: Invalid mask or command is refused

- **WHEN** the host sends `DIO OUT 10000`, `DIO DIR xyz` or `DIO PULL maybe`
- **THEN** the board replies `ERR DIO`
- **AND** the port direction, output latch and pull mode are unchanged

### Requirement: DIO reply formats

`DIO` and `DIO STATUS` SHALL reply `DIO dir=<d> out=<o> in=<i> pull=<p>`.
`DIO READ` SHALL reply `DIO in=<i>`. An accepted state-changing command SHALL
reply `OK DIO dir=<d> out=<o> in=<i> pull=<p>`. Each of `<d>`, `<o>` and `<i>`
SHALL be four lowercase hexadecimal digits; `<p>` SHALL be `down`, `up` or
`none`.

#### Scenario: Status reply format

- **WHEN** the host sends `DIO` or `DIO STATUS`
- **THEN** the reply is `DIO dir=0000 out=0000 in=0000 pull=down` on a fresh board with no external drive

#### Scenario: Read reply format

- **WHEN** the host sends `DIO READ` with DIO0 driven high as an output
- **THEN** the reply is `DIO in=0001`

#### Scenario: State-change acknowledgement

- **WHEN** the host sends `DIO DIR 0001`
- **THEN** the reply is `OK DIO dir=0001 out=0000 in=<sample> pull=down` where `<sample>` is a four-digit hex pin sample
