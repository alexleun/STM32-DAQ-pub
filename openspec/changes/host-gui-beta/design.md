# Design

## Context

See proposal.md for motivation. Current host state: four independent scripts under
`tools/`, each opening its own socket, each with a copy of the header/CRC code, no
shared library. The firmware is unchanged by this work and already exposes
everything the host needs: `HELLO` (identity, 17 descriptors, rate), `STATUS`
(counters), `START`/`STOP`, `RATE`, and protocol v4 data packets.

Product constraints: Windows 11 x64 notebook, one board on a direct Ethernet
cable, no DHCP, no server, no internet. Distribution is a portable folder the
operator can unzip and run.

## Goals / Non-Goals

**Goals:**
- One core library behind a window and a terminal, so behaviour cannot drift.
- A live view that stays responsive at 17 channels x 10 kSPS.
- A capture that a person or an LLM can interpret from the files alone.
- Failure states that name the actual cause (firewall, APIPA, unplugged cable).
- A build that starts fast and needs no installer privileges.

**Non-Goals:**
- Behaviour change in firmware or protocol.
- Database, history browsing, multi-board alignment.
- Implemented `.daq` sink (designed here only).
- Auto-update, telemetry, code signing.

## Decisions

### D1. One package, three frontends

```text
                 +----------------------------+
                 |        stm32daq core       |
                 | protocol | client | session |
                 | recorder | interp | sim    |
                 +------+-----------+---------+
                        |           |
             +----------+           +-----------+
             |                                  |
     +-------v--------+                 +-------v--------+
     |  daq (console) |                 |  GUI (PySide6) |
     |  argparse      |                 |  widgets       |
     +----------------+                 +----------------+
```

The console pane in the GUI does not shell out; it calls the same interpreter
object the CLI uses. One implementation of `status`, `rate`, `capture`, and one
place to fix a bug. The CLI imports only the core, so a machine without Qt can
still run everything except the window.

Alternative rejected: GUI embedding a subprocess terminal. It doubles the code
paths, and terminal control codes leak into a text widget.

### D2. PySide6 + pyqtgraph

Qt gives native widgets, docking, DPI handling and `QNetworkInterface` for adapter
enumeration without another dependency; pyqtgraph gives fast plot updates with
built-in peak downsampling. Tkinter + matplotlib was rejected on the user's
experience and on cursor/zoom quality; a browser UI was rejected because the
product must run with no server and no internet.

Qt is used through the LGPL wheels, dynamically linked, which is compatible with
a public repository and a distributed exe.

### D3. Threading and queues

```text
 UDP socket
     |
     v
 [RX thread] -- decode, CRC --> +--------------+ --> [GUI timer 30 Hz] --> trend
     |                          | display ring |      (drop-oldest, 10 s)
     |                          +--------------+
     |
     +--> +----------------+ --> [recorder thread] --> CSV + events.log
          | record queue   |      (never silently drop: counts losses)
          +----------------+
```

- One RX thread per connected board; the GUI thread never touches the socket.
- Display ring: fixed capacity, drop-oldest, because a slow repaint must not
  delay the recorder.
- Record queue: bounded, but overflow is counted and surfaced; recording data is
  never discarded silently.
- GUI repaints on a 30 Hz timer, not per packet.
- The recorder flushes at most once per second, not per block, to keep disk I/O
  out of the hot path.

### D4. Display downsampling

At 10 kSPS and a 10 s window there are ~100k samples per channel across ~1900
pixels. pyqtgraph's peak mode keeps each pixel's min and max, so spikes survive;
index-based decimation would hide them. The raw display ring keeps the last 10 s
per channel (17 x 100k x 2 B = 3.4 MB), which is trivial.

### D5. CSV now, sink interface for later

v0.1 writes full-rate CSV: one row per frame, ~1.1 MB/s, ~4 GB/hour. That is
acceptable for beta runs of minutes and is the format beginners and LLM tools can
read. `meta.json` is the data dictionary that makes the CSV interpretable.

The recorder is written against a `Sink` interface (`open`, `write_block`,
`close`), so a later `BinarySink` or `SqliteSink` plugs in without touching the
client, interpreter or GUI.

Trade-off accepted: Excel stops at 1,048,576 rows (~1.7 min at 10 kHz), so the
GUI shows a projected row count before REC. A decimated export is a later
addition, not a second record.

### D6. Time anchoring without NTP

The board sends uptime milliseconds. At START the host records
`t0_wall = time.time()` and `t0_board` from the first accepted block. CSV
`time_s = (block_ts - t0_board) / 1000`; `meta.json` stores the ISO 8601 start
with UTC offset and both anchors. Reports get absolute time, plots get relative
time, and no clock sync is required on an isolated LAN.

Multi-board alignment remains unsolved: each board has its own HSE and no shared
trigger, so two captures can only be compared loosely by wall clock.

### D7. Session naming

`<YYYY-MM-DD_HHMMSS>_<board-address>` under the capture root (default
`Documents\STM32-DAQ\captures`). Collisions get `_2`, `_3`. Host local time is
used for the name, the ISO field keeps the offset, and no existing folder is ever
reused.

### D8. Network diagnostics

Three distinct states, each with its own message:

| Observation | Meaning | Action shown |
|---|---|---|
| No answer to `HELLO`, no ping | board unreachable | check cable/power, then adapter address |
| `START` acknowledged, no packets for 2 s | inbound blocked | firewall rule for this exe |
| Adapter APIPA/out-of-subnet | host not on the board's /24 | set static address |

Implementation notes:

- Adapter list and flags come from `QNetworkInterface.allInterfaces()` (no extra
  dependency).
- Static address change is `netsh interface ipv4 set address ...`, launched via
  `ShellExecuteW(..., "runas", ...)` so Windows shows the UAC prompt. On refusal,
  the command is shown for manual use.
- Firewall guidance is the exact `netsh advfirewall firewall add rule` line for
  the running executable, copyable; the app does not add rules silently.
- Scan is a non-blocking sweep of `192.168.1.1-254` with `selectors`, 30-50 ms
  timeout, so it completes in about a second with one socket.

### D9. Packaging

PyInstaller one-folder, two entry points:

- `STM32-DAQ.exe` — windowed subsystem, PySide6 bundled;
- `daq.exe` — console subsystem, core only, no Qt bundled.

One-folder over one-file: no per-launch extraction to `%TEMP%` (which costs
seconds and triggers antivirus heuristics), and the folder maps cleanly to a ZIP
release. `--onedir` output is zipped with a short README. Config lives in
`%APPDATA%\STM32DAQ\`, logs in `%LOCALAPPDATA%\STM32DAQ\logs\`; nothing is
written next to the exe.

No UPX compression, version resource and icon included, so SmartScreen/AV
reputation is as good as an unsigned binary can be.

### D10. Simulator

`stm32daq.sim` binds the control port on loopback, answers `HELLO`/`STATUS`/
`START`/`STOP`/`RATE`, and emits real v4 packets at the selected rate with
generated signals (sine, triangle, slow drift, noise). It is used by the GUI demo
button, by `daq --sim` for CLI tests, and by pytest end-to-end tests. It gives the
public README a screenshot path that needs no hardware.

### D11. Interpreter and CLI

The interpreter is a small function table over a session object, returning text
(same strings as the UDP replies where they overlap). Commands: `help`, `status`,
`info`, `rate <hz>`, `capture [seconds]`, `stop`, `mark <text>`. The CLI
subcommands map to the same session calls; `capture` keeps the existing exit-code
contract (`0` valid, non-zero failure).

### D12. Single ownership of the data port

Only one process can usefully bind UDP 5001. The GUI takes a lock file in
`%APPDATA%`; a second launch reports the existing instance and exits. The CLI
`capture`/`monitor` take the same lock and refuse with a clear message if the GUI
owns it. Stale locks are detected by PID check.

### D13. Compatibility check

On connect, compare `HELLO` `proto` and channel count with what the decoder
supports. Mismatch is a warning banner, not a hard failure: the packet header
still carries version, channels and frames, so decoding falls back to the
built-in layout table.

### D14. Deferred: `.daq` block log (next phase)

Designed now so the sink interface and session metadata do not need rework:

```text
data.daq = repeated records:
  u32 payload_len      datagram length as received (28 + 1360)
  u32 host_ms          host monotonic receive time
  u32 board_ms         board timestamp from the header (redundant, for recovery)
  bytes datagram       verbatim header + payload
```

- ~347 kB/s (~1.2 GB/hour), roughly 3.3x smaller than CSV.
- Crash-safe by construction: readers walk `payload_len` from the start and
  discard a trailing partial record.
- Trivially convertible to CSV (`daq export --csv`) and directly ingestible by a
  future TimescaleDB importer.
- `meta.json` already carries everything a reader needs, so no format change to
  metadata is required.

## Risks / Trade-offs

- [Windows Firewall silently drops inbound] -> explicit three-state diagnostic,
  copyable rule, README section.
- [Unsigned exe triggers SmartScreen] -> documented "More info > Run anyway",
  no UPX, version resource; code signing deferred.
- [GUI stalls under 170k samples/s] -> RX/recorder threads, 30 Hz timer, peak
  downsampling; measured in acceptance.
- [CSV too large for long runs] -> projected size and disk-space check before
  REC; `.daq` next phase.
- [Two processes fight over port 5001] -> single-owner lock with stale-PID
  recovery.
- [Board IP is build-time fixed] -> scan plus manual entry now; a firmware
  feature to set the IP over USB serial is a separate follow-up change.
- [Qt dependency size] -> optional extra; CLI and tests install without it; the
  exe is ~80 MB.
- [Recorder loses blocks on a slow disk] -> bounded queue with counted losses and
  a visible warning.

## Migration Plan

Additive, no firmware change. `host/` is new and outside the CMake glob. The four
existing scripts stay in place until the CLI reaches parity (info/check/monitor/
capture/rate), then they either become thin wrappers or are removed in a follow-up
change; docs move to `docs/HOST_APP.md` and `AGENTS.md` gains a host section.

Rollback is deleting `host/` and the CI job; no board state or protocol changes.

## Open Questions

- Product/brand name for the public repository (affects exe names and the
  `stm32daq` package name, but not behaviour).
- Whether the old scripts are retired or kept as wrappers after CLI parity.
- Whether code signing is worth acquiring before the first public release.
- The host-app spec asks the status area to show the board's drop count, but the
  firmware `STATUS` reply does not carry the ring drop counter. The beta shows
  host-observed sequence loss (`lost`) and the board's transmit-skip counter
  (`skip`) instead. Either add `drop=` to the firmware reply in a follow-up, or
  amend the requirement when this change is reviewed.
