# Feature roadmap / backlog

Working list of candidate features, recorded so they are not forgotten. Features
are developed one at a time; each behavior change gets an OpenSpec change before
implementation.

## Current baseline

- **v0.1.0** released publicly (firmware + host app): 17-channel 10 kSPS analog
  acquisition, UDP protocol v5, shared clock bus, 16-bit GPIOE digital I/O,
  PA4 signal generator, Windows host app/CLI, OpenSpec specs, wiki.
- **v0.2.0** released publicly: UDP protocol v6 with synchronous 16-bit DIO
  capture on every trigger, host `DIO` column/metadata and **Digital inputs**
  dock (firmware + host assets, wiki and release notes updated).
- **v0.2.1** released: protocol and host hardening follow-ups (strict v6
  length validation, host `sync_tick` discontinuity detection, checked console
  numeric input, split UDP counters, startup network fault persistence) and
  V6-01 alignment investigation; Protocol v6 wire format unchanged.
- **v0.2.2** released: host GUI waveform performance optimization (mirrored ring,
  peak downsampling, batched block handoff with metrics/benchmark), automatic
  recovery from blank manual trend views, any-same-LAN host IP support, Windows
  venv firewall helper fix, expanded `daq info` status and network
  troubleshooting guide; firmware and Protocol v6 unchanged from v0.2.1.

## Backlog (in suggested order)

### 1. Synchronous digital capture (protocol v6) — **done (released in v0.2.0)**

Capture the 16 GPIOE DIO input bits on every 10 kHz trigger and send them in
the same block as the analog samples, so digital states share the sample/tick
axis with analog waveforms. Host displays/logs digital channels alongside
analog (keeping v4/v5 decoding). Datagram grows from 1392 B to 1472 B, still
within one Ethernet frame (max UDP payload 1472 B). OpenSpec change:
`add-sync-digital-capture` (target v0.2.0).

### 2. Triggered capture / scope mode (host)

Threshold/edge trigger on an analog or digital channel, pre-trigger buffer,
single-shot/auto-stop capture in the host window, usable with the shared clock
for multi-board captures. No protocol change required.

### 3. Persistent board settings + HTTP/TCP configuration

Store rate, clock role, DIO boot defaults and board name in flash/RTC backup;
add a JSON status/config endpoint (HTTP or TCP) alongside UDP. Could later let
the board IP be configured over USB serial instead of build time.

### 4. `.daq` binary recorder + database/Parquet export

Record raw blocks in a compact binary log (faster/lossless for long sessions),
with export tools to CSV/SQLite/Parquet for analysis. Host-only feature.

### 5. DIO edge/counter/pulse features

Input capture/edge timestamps, pulse/frequency counters or PWM on selected DIO
lines, complementing synchronous DIO sampling.

## Notes

- Each selected item should become its own `openspec/changes/<name>/` change,
  be implemented and bench-verified, then archived with specs synced.
- Keep the public repo synced (sanitized docs/templates) after each archiving
  and update the wiki/release notes when behavior changes.
