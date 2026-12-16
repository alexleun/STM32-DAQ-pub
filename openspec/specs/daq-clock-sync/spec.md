# daq-clock-sync Specification

## Purpose

Gives several DAQ boards one sample clock and one alignment event, so their
captures share a sample index and can be compared sample by sample.

## Requirements

### Requirement: Selectable clock role

Each board SHALL operate in one of three clock roles: `standalone` (the default,
its own 10 kHz trigger), `master` (drives the shared clock bus), or `slave`
(triggers from the shared clock bus). The role SHALL be selectable at run time
and SHALL be reported in `STATUS`, `HELLO` and the packet header. Changing the
role SHALL stop acquisition, reset the trigger counters, and restart acquisition
in the new role.

#### Scenario: Default role
- **WHEN** a board boots without a role command
- **THEN** `STATUS` reports `clock=standalone`
- **AND** the board triggers from its own timer as before

#### Scenario: Role change restarts acquisition
- **WHEN** the operator sends `SYNC ROLE master` while the board is streaming
- **THEN** the board stops the stream, stops and restarts acquisition in master
  role, and replies with the new role
- **AND** `STATUS` reports `clock=master`

#### Scenario: Invalid role is refused
- **WHEN** the operator sends `SYNC ROLE peer`
- **THEN** the board replies with an error and the role is unchanged

### Requirement: Master clock and alignment outputs

A master SHALL drive a continuous 10 kHz `CLK` square wave on PA0 and SHALL drive
a `SYNC` pulse on PF14 when armed. `CLK` SHALL be phase-locked to the master's
own trigger so its rising edge and the master's ADC sequence start from the same
timer event. Both outputs SHALL be 3.3 V push-pull. When the trigger rate is
changed, the `CLK` frequency SHALL follow the new rate.

#### Scenario: Clock is present
- **WHEN** a board is in master role and acquisition is running at 10 kHz
- **THEN** PA0 carries a 10 kHz square wave with a rising edge every 100 µs
- **AND** the master's own frames are published at 10 kHz

#### Scenario: Rate change follows
- **WHEN** the master receives `RATE 5000`
- **THEN** the CLK frequency changes to 5 kHz
- **AND** the slave boards' sample rate follows without a role change

### Requirement: Slave triggers from the shared clock

A slave SHALL configure PA0 as a rising-edge input and SHALL start one ADC
sequence on each `CLK` edge. It SHALL NOT use its own time base to trigger
acquisition. The slave SHALL count accepted edges in a free-running 32-bit
trigger counter.

#### Scenario: Slave follows the master
- **WHEN** a slave is wired to a master's CLK line and both are running
- **THEN** the slave publishes blocks at the master's rate
- **AND** its block count over ten minutes matches the master's within one block

#### Scenario: Standalone board ignores the bus
- **WHEN** a board is in standalone role and a clock signal is present on PA0
- **THEN** the board continues to trigger from its own timer and ignores the
  external edges

### Requirement: Shared sample tick in every block

Every published block SHALL carry the value of the trigger counter at its last
frame in the packet header. The counter SHALL increment once per trigger, SHALL
be free-running modulo 2^32, and SHALL NOT be reset by a `SYNC` pulse. A block's
first frame SHALL be `tick - frames + 1`.

#### Scenario: Tick advances with frames
- **WHEN** two consecutive blocks are received from one board
- **THEN** the second block's `sync_tick` is exactly 40 greater than the first
- **AND** the first frame of a block is identified by `sync_tick - 39`

#### Scenario: Tick survives a packet loss
- **WHEN** one datagram is lost and the next is received
- **THEN** its `sync_tick` jump equals the missing frame count
- **AND** the host can still place the block on the shared sample axis

### Requirement: Arming computes per-board tick offsets

`SYNC ARM` SHALL make the master emit one `SYNC` pulse at the next trigger and
latch its current trigger count. Every slave SHALL latch its own trigger count on
the `SYNC` rising edge. The latched values SHALL be readable with `SYNC STATUS`
until the next arm. A board that has not latched a new value SHALL report the
arm as failed.

#### Scenario: Two boards are aligned
- **WHEN** the host arms the master, then reads every board's latched tick
- **THEN** the master latched value is the reference
- **AND** each slave's offset is `master_tick - slave_tick`, so
  `master_tick = slave_tick + offset` for every subsequent block

#### Scenario: A slave missed the pulse
- **WHEN** a slave is not running when the master emits `SYNC`
- **THEN** its `SYNC STATUS` reports `latched=no`
- **AND** the host reports the arm as failed instead of using a stale offset

### Requirement: Clock loss is a visible fault

A slave SHALL detect the absence of `CLK` edges for 10 ms and SHALL enter the
acquisition-fault state with reason `SYNC CLOCK`. It SHALL stop publishing blocks
and show the fault pattern. A master or standalone board SHALL NOT fault because
of the bus.

#### Scenario: Cable is removed from a slave
- **WHEN** the CLK wire is disconnected from a running slave
- **THEN** the slave reports `FAULT: SYNC CLOCK`
- **AND** all three LEDs show the fault pattern
- **AND** the master keeps streaming

#### Scenario: Clock returns
- **WHEN** the CLK wire is reconnected to a faulted slave
- **THEN** the slave reports the fault until it is reset
- **AND** after reset it resumes in the configured role

### Requirement: Clock commands and status

The board SHALL accept `SYNC ROLE <standalone|master|slave>`, `SYNC ARM`,
`SYNC STATUS` and `SYNC RATE <hz>` on the UDP control plane and the serial
console. `SYNC STATUS` SHALL report the role, the current trigger count, the last
latched count, whether that latch is new, and the measured or configured rate.
`SYNC RATE` SHALL only set the rate label on a slave.

#### Scenario: Status is readable
- **WHEN** the host sends `SYNC STATUS` to a slave
- **THEN** the reply includes `role=slave`, `tick=`, `latched=`, `armed=` and
  `rate=`

#### Scenario: Slave refuses a rate change it does not own
- **WHEN** the host sends `RATE 5000` to a slave
- **THEN** the board replies with an error naming the master as the rate owner
- **AND** its trigger source is unchanged
