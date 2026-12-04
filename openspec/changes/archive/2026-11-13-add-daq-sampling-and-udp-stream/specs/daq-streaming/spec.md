# Spec Delta

## Purpose

Defines how acquired samples leave the board: IPv4/UDP network identity, a control
plane for starting and stopping a stream, a self-describing binary packet format,
and loss-aware streaming diagnostics that a host can validate.

## ADDED Requirements

### Requirement: Static network identity and link reporting

The board SHALL obtain the IPv4 address `192.168.1.50` with netmask
`255.255.255.0` and gateway `192.168.1.1`, using a locally administered MAC
address. It SHALL answer ICMP echo requests when the Ethernet link is up and SHALL
report link state changes on the serial console.

#### Scenario: Board is reachable

- **WHEN** the Ethernet cable is connected and the host runs `ping 192.168.1.50`
- **THEN** the board replies to the echo requests

#### Scenario: Link loss is reported

- **WHEN** the Ethernet cable is disconnected while the board is running
- **THEN** the serial console reports the link-down transition
- **AND** the board stops transmitting sample packets

### Requirement: UDP control plane

The board SHALL listen for IPv4/UDP commands on port `5000`. It SHALL accept the
case-insensitive commands `START`, `STOP`, and `STATUS`. `START` SHALL stream
sample packets to the command sender's IPv4 address on port `5001`; `STOP` SHALL
end the stream; `STATUS` SHALL return a text summary of stream state and counters.
Unknown commands SHALL receive an error response.

#### Scenario: Start streaming

- **WHEN** the host sends `START` to port 5000
- **THEN** the board replies with an acknowledgement containing the destination
  address and port 5001
- **AND** sample packets begin arriving at that destination

#### Scenario: Stop streaming

- **WHEN** the host sends `STOP` while streaming
- **THEN** the board acknowledges the command
- **AND** no new sample packets are sent after the acknowledgement

#### Scenario: Status query

- **WHEN** the host sends `STATUS`
- **THEN** the reply contains the streaming state, packet count, and dropped or
  skipped packet count

#### Scenario: Unknown command

- **WHEN** the host sends an unrecognized command
- **THEN** the board replies with an error indication
- **AND** the current streaming state is unchanged

### Requirement: Self-describing binary sample packet

Each data packet SHALL begin with a 28-byte little-endian header containing:
magic `DAQ1`, version, header length, flags, sequence number, board timestamp in
milliseconds, sample rate in Hz, channel count, frame count, payload length, a
CRC-16 of the payload, and reserved bytes. The payload SHALL contain interleaved
unsigned 16-bit samples in frame-major order (A0, A1, A2, VREFINT, temperature).
A packet SHALL fit within a single Ethernet frame without IP fragmentation.

#### Scenario: Host parses a packet

- **WHEN** the host receives a data packet
- **THEN** the magic is `DAQ1`, the version is 1, the channel count is 5, the
  payload length equals frames × channels × 2, and the payload CRC matches

#### Scenario: Sequence continuity

- **WHEN** the host receives a continuous stream without loss
- **THEN** each packet's sequence number is exactly one greater than the previous
  packet's sequence number, modulo 2^32

#### Scenario: Corrupt packet is rejected

- **WHEN** a packet has a bad magic, inconsistent length, or bad payload CRC
- **THEN** the host counts it as invalid and does not add it to the capture

### Requirement: Streaming never blocks acquisition

If the transmitter has no free buffer or no complete block is available, the board
SHALL skip that packet rather than block the acquisition path. It SHALL increment
a skip/drop counter and expose the counter in `STATUS` and in periodic serial
diagnostics. The board SHALL NOT transmit partially filled packets or fabricated
samples.

#### Scenario: Host stops reading

- **WHEN** the host stops receiving while acquisition continues
- **THEN** sampling and the acquisition counters continue to advance
- **AND** the packet skip/drop counter increases

#### Scenario: Host resumes reading

- **WHEN** the host resumes receiving after a stall
- **THEN** streaming resumes with current data
- **AND** the host can detect the sequence gap

### Requirement: Stream lifecycle is deterministic

At most one UDP destination SHALL be active. A new `START` SHALL replace the
previous destination. Streaming SHALL NOT begin before the Ethernet link is up,
and `STOP` SHALL take effect within one packet.

#### Scenario: Start before link is up

- **WHEN** the host sends `START` while the Ethernet link is down
- **THEN** the board reports that streaming is unavailable
- **AND** no sample packets are sent

#### Scenario: Replace destination

- **WHEN** a second host sends `START` during an active stream
- **THEN** the board stops sending to the previous destination
- **AND** sends subsequent packets to the new destination

### Requirement: Host capture tool validates the stream

The repository SHALL provide a host-side tool that sends `START`, receives and
validates packets, reports packet rate, sample rate, sequence gaps, and invalid
packets, and can write a CSV capture. It SHALL send `STOP` on exit and return a
non-zero exit code when no valid packets arrive or validation fails.

#### Scenario: Successful capture

- **WHEN** the tool is run against a running board for a fixed duration
- **THEN** it reports a non-zero packet rate, the expected channel count, and no
  invalid packets
- **AND** it writes a CSV file when requested

#### Scenario: No stream available

- **WHEN** the tool receives no valid packets within its timeout
- **THEN** it exits with a non-zero status and an explanatory message

### Requirement: Streaming diagnostics on the serial console

The periodic serial diagnostics SHALL include Ethernet link state, IPv4 address,
UDP streaming state, transmitted packet count, and skipped/dropped packet count.

#### Scenario: Streaming status is visible

- **WHEN** the board is streaming and the serial console is open
- **THEN** each periodic status line includes the stream state and packet counters

### Requirement: Per-board static IPv4 configuration

The board IPv4 address SHALL be selectable at build time without editing
CubeMX-generated code. The default SHALL be `192.168.1.50`. Building with a
different address SHALL make the board use that address and report it in the
boot banner and status display.

#### Scenario: Unique board address

- **WHEN** the firmware is built with `192.168.1.51` and flashed
- **THEN** the board responds at `192.168.1.51`
- **AND** the banner/status reports `192.168.1.51`

#### Scenario: Default address

- **WHEN** the firmware is built without an override
- **THEN** the board uses `192.168.1.50`

### Requirement: Unique per-device MAC address

The board SHALL derive a locally administered unicast MAC address from the
MCU's unique 96-bit UID. It SHALL NOT use the same fixed MAC on multiple boards
connected to the same LAN.

#### Scenario: Two boards on one LAN

- **WHEN** two boards are connected to the same switch
- **THEN** they use different MAC addresses
- **AND** each responds at its configured IPv4 address

### Requirement: Host static-IP helper for no-DHCP LANs

The repository SHALL provide a host-side helper that sets the wired Ethernet
adapter to a static address for the isolated DAQ LAN. It SHALL NOT change the
Wi-Fi adapter's DHCP configuration.

#### Scenario: Configure the host

- **WHEN** the helper is run as administrator with the default settings
- **THEN** the wired Ethernet adapter has `192.168.1.106/24`
- **AND** the Wi-Fi adapter remains on DHCP
