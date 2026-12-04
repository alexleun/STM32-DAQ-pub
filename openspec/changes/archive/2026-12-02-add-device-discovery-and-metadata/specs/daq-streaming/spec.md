# Spec Delta

## MODIFIED Requirements

### Requirement: UDP control plane

The board SHALL listen for IPv4/UDP commands on port `5000`: `START`, `STOP`,
`STATUS`, `HELLO` (alias `INFO`) and `RATE <hz>`, case-insensitive. `START`
streams to the sender on port 5001, `STOP` ends the stream, `STATUS` summarises
state, `HELLO` reports identity and capabilities, and `RATE` selects the trigger
rate. Unknown commands return an error.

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

## ADDED Requirements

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
