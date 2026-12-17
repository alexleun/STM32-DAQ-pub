# daq-streaming Specification

## Purpose
Defines how acquired samples leave the board: IPv4/UDP network identity, a control
plane for starting and stopping a stream, a self-describing binary packet format,
and loss-aware streaming diagnostics that a host can validate.

## Requirements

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

The board SHALL accept the case-insensitive IPv4/UDP commands `START`, `STOP`,
`STATUS`, `HELLO` (alias `INFO`), `RATE <hz>` and `START <port>` on port `5000`.
`START` streams to the sender, on port 5001 unless a port in 1024-65535 is given;
`STOP` ends the stream; `STATUS` summarises state; `HELLO` reports identity and
capabilities; `RATE` selects the trigger rate. Unknown commands return an error.

#### Scenario: Start streaming

- **WHEN** the host sends `START` to port 5000
- **THEN** the board replies with an acknowledgement containing the destination
  address and port 5001
- **AND** sample packets begin arriving at that destination

#### Scenario: Start with an explicit port

- **WHEN** the host sends `START 5002`
- **THEN** the board acknowledges port 5002
- **AND** sample packets arrive at the sender on port 5002

#### Scenario: Invalid data port is refused

- **WHEN** the host sends `START 0` or `START 70000`
- **THEN** the board replies with an error and does not change the stream

#### Scenario: Stop streaming

- **WHEN** the host sends `STOP` while streaming
- **THEN** the board acknowledges the command
- **AND** no new sample packets are sent after the acknowledgement

#### Scenario: Status query

- **WHEN** the host sends `STATUS`
- **THEN** the reply contains the streaming state, packet count, dropped and
  skipped packet count, channel count and the active sample rate

#### Scenario: Unknown command

- **WHEN** the host sends an unrecognized command
- **THEN** the board replies with an error indication
- **AND** the current streaming state is unchanged

#### Scenario: Rate change is accepted

- **WHEN** the host sends `RATE 5000` while not streaming
- **THEN** the board acknowledges with the accepted rate
- **AND** subsequent packets report a sample rate of 5000 Hz

#### Scenario: Rate change is refused while streaming

- **WHEN** the host sends `RATE 5000` during an active stream
- **THEN** the board replies with an error and the stream continues at the
  previous rate

#### Scenario: Unsupported rate is refused

- **WHEN** the host sends a rate outside the supported presets
- **THEN** the board replies with an error and the rate is unchanged

### Requirement: Self-describing binary sample packet

Each data packet SHALL begin with a little-endian header: magic `DAQ1`, version, header length, flags, sequence, board timestamp, sample rate, channel count, frame count, payload length and payload CRC-16. Version 4 headers SHALL be 28 bytes; version 5 headers SHALL be 32 bytes with a trailing `sync_tick`. Version 5 packets SHALL carry seventeen channels (A0-A14, VREFINT, temperature) as 40-frame blocks of unsigned 16-bit samples and SHALL fit one Ethernet frame.

#### Scenario: Host parses a packet

- **WHEN** the host receives a version 5 data packet
- **THEN** the magic is `DAQ1`, the header length is 32, the channel count is 17, the frame count is 40, the payload length equals frames × channels × 2, the payload CRC matches, and `sync_tick` is present

#### Scenario: Host accepts a legacy packet

- **WHEN** the host receives a version 1, 2, 3 or 4 data packet
- **THEN** the host decodes it with the channel count and frame count from the header and treats the tick as unavailable

#### Scenario: Sequence continuity

- **WHEN** the host receives a continuous stream without loss
- **THEN** each packet's sequence number is exactly one greater than the previous packet's sequence number, modulo 2^32

#### Scenario: Corrupt packet is rejected

- **WHEN** a packet has a bad magic, inconsistent length, unknown version, or bad payload CRC
- **THEN** the host counts it as invalid and does not add it to the capture

#### Scenario: Packet size fits one Ethernet frame

- **WHEN** a version 5 packet is transmitted
- **THEN** the UDP datagram is 1392 bytes, below the Ethernet MTU, and is not IP-fragmented

#### Scenario: Tick identifies the last frame

- **WHEN** a version 5 block of 40 frames is received
- **THEN** `sync_tick` is the trigger count of its last frame
- **AND** its first frame's tick is `sync_tick - 39`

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
packets, and can write a CSV capture. The tool SHALL take the channel count,
frame count and channel labels from the packet header and SHALL accept versions
1 to 5. It SHALL send `STOP` on exit and return a non-zero exit code when no
valid packets arrive or validation fails.

#### Scenario: Successful capture

- **WHEN** the tool is run against a running board for a fixed duration
- **THEN** it reports a non-zero packet rate, the channel count from the packet
  header, and no invalid packets
- **AND** it writes a CSV file with one column per channel when requested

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

### Requirement: Channel metadata and capability reporting

`HELLO` SHALL return, in one datagram, the device name, firmware revision,
protocol version, channel count, frame count, sample rate and one descriptor line
per channel giving its index, name, unit and nominal scale. The descriptor set
SHALL describe the same channels and order that the data packets carry.

#### Scenario: Host discovers the channel set

- **WHEN** the host sends `HELLO`
- **THEN** the reply states the channel count and lists one descriptor per channel
  in data order, each with a name and a unit

#### Scenario: Descriptors match the data

- **WHEN** a capture is decoded using the `HELLO` descriptors
- **THEN** the number of descriptors equals the header channel count and the names
  line up with the frames in the payload

### Requirement: Host tools use reported metadata

The host capture and channel-check tools SHALL query `HELLO` before streaming and
SHALL use the reported channel names when they are available, falling back to a
built-in layout table when the device does not answer `HELLO`.

#### Scenario: Metadata is used when available

- **WHEN** the tool runs against a board that answers `HELLO`
- **THEN** its per-channel output uses the reported names rather than the built-in
  table

#### Scenario: Older firmware still works

- **WHEN** the tool runs against a board that does not answer `HELLO`
- **THEN** it falls back to the layout implied by the packet version and still
  decodes the stream

### Requirement: Generator commands do not disturb the stream

The UDP control plane SHALL accept the `SIG` commands while a stream is active,
and changing the generator SHALL NOT stop, restart or renumber the sample
stream. An invalid generator command SHALL leave the stream and the output
unchanged.

#### Scenario: Change frequency while streaming
- **WHEN** the host starts a stream and then sends `SIG FREQ 500`
- **THEN** the board acknowledges the change
- **AND** sample packets continue with an unbroken sequence

#### Scenario: Invalid command while streaming
- **WHEN** the host sends `SIG WAVE noise` during a stream
- **THEN** the board replies with an error
- **AND** the stream and the generated signal are unchanged

### Requirement: Digital I/O commands on the UDP control plane

The UDP control plane on port 5000 SHALL accept the `DIO` commands defined by
`daq-digital-io` and return the specified reply to the sender. `DIO` commands
SHALL be accepted on both an idle board and an active stream. Changing
direction, output latch or pull SHALL NOT stop, restart or renumber the sample
stream, and an invalid `DIO` command SHALL leave the stream and digital outputs
unchanged.

#### Scenario: Change an output while streaming

- **WHEN** the host starts a stream and then sends `DIO DIR 0001` and `DIO OUT 0001`
- **THEN** the board acknowledges both commands
- **AND** sample packets continue with an unbroken sequence and zero invalid packets

#### Scenario: Read inputs while streaming

- **WHEN** the host sends `DIO READ` during an active stream
- **THEN** the board replies with the current pin sample
- **AND** `STATUS` shows streaming still active with increasing packet count

#### Scenario: Invalid DIO command while streaming

- **WHEN** the host sends `DIO OUT 10000` during a stream
- **THEN** the board replies `ERR DIO`
- **AND** the stream and the previous digital output state are unchanged

### Requirement: Protocol version 6 packet layout

Protocol version 6 SHALL keep the 32-byte header and 40-frame/17-analog-channel
block, and SHALL append a 40-word (80-byte) little-endian DIO trailer after the
1360-byte analog payload. `payload_bytes` SHALL be 1440 and `crc16` SHALL cover
all 1440 payload bytes. Trailer word i SHALL be the DIO state of frame i, bit N
= DIO<N>/PE<N>. A v6 datagram SHALL be 1472 bytes, fitting one Ethernet frame
without fragmentation.

#### Scenario: Version 6 datagram shape

- **WHEN** the host receives a version 6 data packet
- **THEN** `version=6`, `header_len=32`, `channels=17`, `frames=40`,
  `payload_bytes=1440`, and the datagram is 1472 bytes

#### Scenario: CRC protects analog and digital data

- **WHEN** the host recomputes CRC-16/CCITT-FALSE over the 1440-byte payload
- **THEN** it matches `crc16`
- **AND** a corrupted byte in the DIO trailer is rejected as invalid

#### Scenario: Trailer follows frame order

- **WHEN** frame i of a block has DIO bit N set
- **THEN** trailer word i has bit N set and all other trailer indices correspond to their frames

### Requirement: Digital capability in HELLO

`HELLO` SHALL report protocol version 6 and a `dio=16` capability token while
keeping the channel count at 17 analog channels and the existing analog channel
descriptors unchanged. Older hosts that ignore unknown tokens SHALL still parse
the reply.

#### Scenario: Discovery advertises digital capture

- **WHEN** the host sends `HELLO` to a v6 board
- **THEN** the identity line contains `proto=6`, `ch=17` and `dio=16`
- **AND** the `CH` descriptors still list A0-A14, VREFINT and temperature only

### Requirement: Host and tools accept versions 1 to 6

The host library, UDP receiver, ADC check/skew tools and raw-UDP example SHALL
accept packet versions 1 to 6, validating the version-specific payload layout
and CRC. Versions 1 to 5 SHALL retain their existing layouts without a DIO
trailer; version 6 SHALL expose the 80-byte trailer. Unknown versions or
mismatched lengths SHALL be rejected, including both truncated and oversized
datagrams with trailing bytes; the accepted datagram length SHALL equal
`header_len + payload_bytes` exactly.

#### Scenario: Version 5 capture remains readable

- **WHEN** a version 5 packet is decoded
- **THEN** it is accepted with no DIO data and the existing channel layout

#### Scenario: Version 6 packet is decoded

- **WHEN** a version 6 packet is decoded
- **THEN** the decoder returns the analog frames and the 40-word DIO trailer

#### Scenario: Invalid trailer size is refused

- **WHEN** a version 6 packet declares 1360 payload bytes instead of 1440
- **THEN** the decoder rejects it as invalid

#### Scenario: Oversized datagram is refused

- **WHEN** a valid v4, v5 or v6 datagram has trailing bytes appended
- **THEN** the decoder rejects it as invalid

#### Scenario: Known-value binary fixtures decode

- **WHEN** a checked-in 1472-byte v6 fixture and legacy v5 fixture are decoded
- **THEN** their header fields, analog samples, DIO trailer and CRC match the known fixture values

### Requirement: UDP transmit outcome counters are separated

The firmware SHALL expose separate counters for simulated test skips, pbuf
allocation failures, UDP send failures and link-unavailable send attempts,
while preserving the existing legacy `skip` meaning. `link_unavailable` SHALL be
reported separately and SHALL NOT be added to legacy `skip` because that
behavior did not exist before. `STATUS` SHALL retain existing fields and add
optional breakdown fields without breaking existing hosts.

#### Scenario: Legacy skip total preserved

- **WHEN** simulated TX skip, pbuf allocation failure or UDP send failure occurs
- **THEN** the matching breakdown counter and legacy `skip` both increase
- **AND** the other breakdown counters do not change

#### Scenario: Link unavailable reported separately

- **WHEN** a stream is active but the link is down and a send attempt is refused
- **THEN** `link_unavailable` increases
- **AND** legacy `skip` is unchanged

#### Scenario: STATUS remains backward compatible

- **WHEN** a host sends `STATUS`
- **THEN** the reply still contains the existing fields including `skip`
- **AND** the new breakdown tokens are present and the reply is not truncated
