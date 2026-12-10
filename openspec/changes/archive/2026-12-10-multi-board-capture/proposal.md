# Proposal

## Why

Two boards on one bench cannot stream to the same host today: the firmware always
sends to host port 5001, and one application owns that port. The operator can
connect to one board at a time, which rules out simultaneous multi-point
measurements. The firmware IP is also compile-time, so changing a board's address
means a rebuild and flash.

## What Changes

- Firmware: `START` accepts an optional data port (`START <port>`, 1024-65535),
  defaults to 5001, and sends to the sender's address on that port. The reply
  names the chosen port. One destination per board, as today.
- Host: connect several boards at once, each with its own local data port,
  client and recorder; per-board stream, record and status; a device selector or
  tabs.
- Simulator and tools: honour `START <port>` so multi-board tests run without
  hardware.
- Docs: the flash-with-different-IP workflow (`flash.cmd -BoardIp`) and the
  firewall rule for the data-port range.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-streaming`: the control plane accepts an explicit data port on `START`.
- `daq-host-app`: supports multiple simultaneous board sessions.

## Impact

- `App/Src/net_udp.c`, `docs/UDP_PROTOCOL.md`
- `host/stm32daq/{client,session,sim,netcheck}.py`, GUI device management
- firewall guidance (UDP 5001-5010), tests, `docs/HOST_APP.md`
- No packet-format change; one board still has one destination.
