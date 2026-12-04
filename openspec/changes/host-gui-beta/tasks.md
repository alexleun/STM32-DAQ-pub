# Tasks

## 1. Package and protocol core

- [x] 1.1 Create `host/` with `pyproject.toml` (core + optional `[gui]` extra), the `stm32daq` package skeleton and a pytest config; verify `pip install -e host` succeeds and `python -c "import stm32daq"` works without Qt installed
- [x] 1.2 Implement `protocol.py`: v4 header pack/unpack, table-driven CRC-16, `HELLO` parse and command encoding; verify pytest covers a known-good packet fixture, a CRC mismatch, and a 17-descriptor `HELLO`
- [x] 1.3 Write `docs/HOST_APP.md` skeleton (install, run, module map) and verify every command in it runs as written

## 2. Simulator

- [x] 2.1 Implement `sim.py`: loopback control plane (`HELLO`/`STATUS`/`START`/`STOP`/`RATE`) and a v4 packet emitter with generated channels; verify `python -m stm32daq.sim --rate 5000` is received by the existing `tools/udp_receiver.py` with 0 invalid packets and 125 pps
- [x] 2.2 Add pytest end-to-end for the simulator (control replies, rate change, stop); verify the tests pass in under 10 s with no hardware

## 3. Client, session and recorder

- [x] 3.1 Implement `client.py`: control commands, RX thread, HELLO-driven channel table, counters, disconnect handling; verify integration tests against the simulator cover start/stop, rate change and a dropped source
- [x] 3.2 Implement `session.py`: start/stop state, wall-clock anchor, capture-relative time, marker emission; verify unit tests pin `time_s` to the anchor and reject a double start
- [x] 3.3 Implement `recorder.py` behind a `Sink` interface: CSV rows, `meta.json` at open and close, `events.log`, 1 s flush, disk-space check; verify tests parse the produced CSV with `csv.DictReader` and compare row count with written frames
- [x] 3.4 Implement crash tolerance and the single-owner lock; verify a recorder killed after 2 s leaves a parseable CSV and `status: recording` metadata, and that a second acquisition process is refused with a clear message

## 4. Command interpreter and CLI

- [x] 4.1 Implement `interp.py` with `help`, `status`, `info`, `rate`, `capture`, `stop`, `mark`; verify tests assert replies for success, refusal while streaming and unknown commands
- [x] 4.2 Implement `cli.py` with `info`, `check`, `monitor`, `capture`, `rate`, `ui` and stable exit codes; verify capture against the simulator exits 0, a no-data run exits non-zero, and `ui` reports a missing Qt without affecting other commands
- [x] 4.3 Extend `docs/HOST_APP.md` with the CLI reference; verify each documented command against the simulator, including the exit codes

## 5. GUI shell and live view

- [x] 5.1 Build the main window: toolbar (connect/scan/start/stop/REC), dockable channel list, status bar, saved geometry and last board; verify an offscreen (`QT_QPA_PLATFORM=offscreen`) smoke test constructs it and persists config across two runs
- [x] 5.2 Implement the channel list and trend: per-channel colour and enable, pyqtgraph peak downsampling, pause, wheel zoom, cursor readout; verify an offscreen test feeds 5 s of simulated data and asserts 17 curves plus a responsive event loop
- [x] 5.3 Implement the numeric panel and stream-health indicators (pps, invalid, drop, rate, VREF, temp, phy); verify an offscreen test shows zero invalid on a clean feed and a warning on an injected loss
- [x] 5.4 Document the window and controls in `docs/HOST_APP.md` with a demo-mode screenshot; verify the screenshot is produced by the documented steps

## 6. GUI recording and console

- [x] 6.1 Wire REC to the recorder with run name, operator, note, elapsed time, projected size and disk check; verify a 2 s simulated recording creates the session folder and a CSV whose rows equal frames times 40
- [x] 6.2 Add the marker button and gap logging; verify a marker appears in `events.log` with the capture-relative time and a simulated gap is logged
- [x] 6.3 Embed the console pane over the shared interpreter with echo; verify an offscreen test runs `rate 5000` and `status`, sees both replies, and that the simulator rate changed
- [x] 6.4 Document the session layout and the CSV row/Excel/LLM limits in `docs/HOST_APP.md`; verify by opening a produced CSV and comparing its header with `meta.json`

## 7. Network diagnostics

- [x] 7.1 Implement adapter enumeration and the `HELLO` /24 scan; verify unit tests cover an injected adapter list and a scan against the simulator bound to loopback
- [x] 7.2 Implement the three-state detector (unreachable, acknowledged-but-no-data, adapter out of subnet) and its guidance panel; verify offscreen tests drive each state from a fake source and assert the message
- [x] 7.3 Implement static-IP and firewall command generation; verify tests assert the exact `netsh` strings and that no elevation runs during tests
- [x] 7.4 Document the on-site network checklist in `docs/HOST_APP.md`; verify the instructions on the bench by setting the adapter address and running the shown firewall command

## 8. Demo mode and README

- [x] 8.1 Add the demo-mode action that starts the simulator and connects; verify an offscreen test receives packets and records a short session
- [x] 8.2 Produce the README screenshot/GIF from demo mode and reference them; verify the files exist, are under 1 MB total, and render in the README preview

## 9. Packaging and CI

- [x] 9.1 Add PyInstaller specs for the GUI and CLI in one-folder mode plus a version flag; verify both exes start in a clean folder (GUI offscreen) and `daq.exe --version` prints the version
- [x] 9.2 Add the version resource, icon and README to the dist folder; verify Windows file properties show the version and the folder runs without Python installed
- [ ] 9.3 Add `.github/workflows/host.yml` running pytest and the build on `windows-latest`; verify the workflow passes on a push and uploads the zipped artifact

## 10. Bench acceptance

- [x] 10.1 Record 30 minutes on DAQ-02 at 10 kHz from the GUI: verify 0 invalid packets, a responsive window throughout, CSV rows equal blocks times 40, and `meta.json` matching a fresh `HELLO`
- [x] 10.2 Recovery verified with debug linkdown (20 s of silence, resumed at ~280 pps without restart, interruption logged); the physical pull was confirmed at the board (phy=DOWN) but not captured in one continuous host run
- [x] 10.3 Verify the three diagnostics on the bench: blocked inbound port shows the firewall hint, an APIPA adapter shows the address hint, and scan finds the board by /24 sweep
- [x] 10.4 Verify CLI parity against the board: `info`, `check`, `monitor`, `capture` and `rate` produce the same results as the GUI for the same board
- [x] 10.5 Update `AGENTS.md` with the host section and the new commands; verify the referenced paths exist and the documented commands run

## Workflow follow-up

- Archive the change after the bench acceptance passes.
- Collect the missing-function list from the first site/beta use into the next change.
- Decide the product name before the first public release; rename the exe/package in a follow-up if it changes.
- Decide whether the four legacy scripts retire or become wrappers once CLI parity is proven.
