# Design

## Context

See proposal.md. The board's UDP control plane already stores a destination
address and port (`s_dest_port`, default 5001); `START` currently resets it to
5001. The host `DaqClient` already takes a `data_port` parameter, so the client
side needs orchestration rather than a rewrite.

## Goals / Non-Goals

**Goals:**
- N boards on one LAN and one host, each with an independent stream and capture.
- No new packet format.
- A safe address-change workflow without losing the other board.

**Non-Goals:**
- Cross-board time alignment (still no shared clock).
- More than one simultaneous destination per board.
- Runtime IP persistence (still a build/flash setting in this change).

## Decisions

### D1. `START <port>` rather than the source port

The host sends `START 5002` from the control socket; the board streams to
`sender_ip:5002`. The data port is explicit in the reply and the host binds it
before sending `START`. Using the control socket's ephemeral port instead would
mix replies and samples on one socket and make the destination hard to document.

Ports outside 1024-65535 are refused (`ERR PORT`). `START` without an argument
keeps the old behaviour (5001). A new `START` from another host replaces the
destination, as today.

### D2. Host allocates 5001, 5002, ...

`DeviceManager` owns up to ten boards. Each `BoardSession` has:
`DaqClient(data_port=5001+i)`, `Session`, `Interpreter`, counters and recorder.
The first board keeps 5001 so existing scripts and captures still work. The lock
stays process-wide: one window, many UDP ports.

### D3. One tab per board

The window gets a device list/tab bar. Each tab owns a trend and a channel/value
view for that board; the toolbar Start/Stop/Record apply to the active tab. A
board that drops shows its own status and does not stop the others.

Alternative rejected for v1: overlaying all boards in one trend. Channels from
different boards have different rates and clocks; separate tabs are honest.

### D4. Firewall and capture paths

The Windows rule must allow UDP 5001-5010, not just 5001; the network dialog
generates the range. Captures stay one folder per board (the existing session
naming already includes the board address).

### D5. IP changes remain build-time

`flash.cmd -BoardIp 192.168.1.50` rebuilds and flashes, as documented. With two
probes attached, select the probe with `-StlinkSn`. A persistent, runtime-settable
IP is a separate firmware feature.

## Risks / Trade-offs

- [Firmware update required for multi-board] -> the host keeps working with
  boards that only support `START`, by falling back to 5001.
- [Port collisions with other software] -> the manager skips a port that cannot
  be bound and reports it.
- [More UI complexity] -> tabs with the current per-board widgets, not a new
  combined view.
- [Firewall blocks 5002+] -> network dialog emits a range rule.
