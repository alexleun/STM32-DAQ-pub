# Proposal

## Why

The board is now a capable stand-alone DAQ, but the host side is four separate
scripts (`udp_receiver.py`, `adc_check.py`, `adc_skew.py`, `stream_lifecycle.py`).
They are fine for bench checks and useless on site: no window, no live view, no
recording controls, no diagnostics when Windows blocks the data path, and no
self-describing capture.

The product target is a notebook running Windows 11 plus one DAQ board on an
isolated Ethernet cable, with no DHCP, no server, no Docker and no internet. That
needs a single portable application that an operator can run, plus a CLI for
debugging and CI. This change builds the v0.1 beta of that host application so it
can be used on real site work and reveal the functions still missing.

## What Changes

- Add a **`host/`** Python package (`stm32daq`) with a shared core: protocol
  codec, UDP client, session/recorder, command interpreter.
- Add a **desktop GUI** (PySide6 + pyqtgraph): connect/scan, channel list, live
  trend, numeric panel, record controls, console pane, status bar.
- Add a **CLI** entry point (`daq`) with `info`, `check`, `monitor`, `capture`,
  `rate` and `ui` subcommands, standard-library only.
- Add a **session recording format**: full-rate CSV plus a `meta.json` sidecar
  that records the `HELLO` reply, firmware, rate, wall-clock anchor and operator
  notes, so a capture is interpretable without the app.
- Add **network diagnostics** for the two on-site failure modes: inbound UDP
  blocked by Windows Firewall, and an adapter left on DHCP/APIPA. Includes an
  adapter list, a static-IP helper and a `HELLO` scan of the /24.
- Add a **demo/simulator mode** that answers the control plane on loopback and
  emits generated packets, for development, CI and README screenshots.
- Add **PyInstaller packaging** producing a portable Windows folder with a GUI
  exe and a CLI exe, and a Windows CI job that runs host tests and builds the
  artifact.
- Design, but do not implement, the **`.daq` block-log sink** for the next phase.

Not in this change: database/TimescaleDB, history browsing, multi-board
synchronisation, calibration editing, alarms and reports, firmware changes,
firmware update over the app.

## Capabilities

### New Capabilities

- `daq-host-app`: the operator application — board discovery and connection,
  live trend and numeric view, recording controls, command console, network
  diagnostics, and demo mode.
- `daq-capture-session`: the on-disk capture contract — session folder layout,
  CSV schema, `meta.json` contents, wall-clock anchoring, and crash-safe
  lifecycle, with the `.daq` sink reserved for a later phase.

### Modified Capabilities

None. The firmware, its acquisition behaviour, status UI and UDP protocol are
unchanged; the host consumes the existing discovery and streaming interfaces.

## Impact

- **New code**: `host/stm32daq/*`, `host/stm32daq/gui/*`, `host/tests/*`,
  `host/packaging/*`.
- **Dependencies**: Python 3.11+; GUI extra `PySide6`, `pyqtgraph`, `numpy`
  (optional, CLI stays stdlib-only); `pytest` for tests; PyInstaller for the
  build.
- **Platform**: Windows 11 x64 is the supported target; the core stays portable
  so tests run anywhere.
- **Unchanged**: firmware sources, `CMakeLists.txt` (the glob covers only
  `App/`, `Core/`, `Drivers/`), build/flash scripts, OpenSpec specs for the
  board.
- **Docs**: new `docs/HOST_APP.md` quickstart (static IP, firewall, first
  capture) and a README section for the public repository.
- **Risk**: an unsigned exe triggers SmartScreen and firewall prompts; the app
  detects both and guides the operator rather than failing silently.
