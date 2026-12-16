# Tasks

## 1. Hardware configuration

- [x] 1.1 In `DAQBoard.ioc`, configure PE0-PE15 as `GPIO_Input` with pull-down and labels `DIO0`-`DIO15`; run `cubemx.cmd -DryRun`, then `cubemx.cmd` (click the confirmation dialog), and verify generated `Core/Src/main.c` initializes all 16 pins as inputs with pull-down and `build.cmd` succeeds

- [x] 1.2 Document DIO0-DIO15 (PE0-PE15), its header locations, 3.3 V CMOS electrical limit and boot-safe input state in `docs/PINOUT.md`; verify every listed pin against the board silkscreen/header and the NUCLEO-F746ZG pin map

- [x] 1.3 Update `AGENTS.md` (hardware facts, coding rules and CubeMX ownership) so the GPIOE port, safe default and `dio.c` runtime direction handling are recorded; verify the new facts match `DAQBoard.ioc` and `App/Src/dio.c`

## 2. Firmware digital I/O

- [x] 2.1 Add `App/Inc/dio.h` and `App/Src/dio.c` implementing the safe shadow state, `Dio_Init()` from `App_Init()`, `DIO` command parsing/validation (`DIO`, `STATUS`, `DIR`, `OUT`, `SET`, `CLR`, `READ`, `PULL`, `RESET`), exact reply strings, HAL GPIOE direction/pull reconfiguration, latch-before-direction ordering and IDR sampling; verify `build.cmd` succeeds with no warnings

- [x] 2.2 Route `DIO` commands from the UDP control plane in `App/Src/net_udp.c` to `Dio_Execute()` and send the reply; verify on the bench with a UDP script that `DIO` status reports the safe boot state, `DIO DIR`/`DIO OUT` update pin state, and invalid masks return `ERR DIO` without changing state

  Bench 2026-12-16 on DAQ-01 (.50): boot `DIO dir=0000 out=0000 in=0000
  pull=down`; `DIR 0001`/`OUT 0001` gave `in=0001`; `SET`/`CLR` changed the
  latch; invalid masks returned `ERR DIO` and left the state unchanged.

- [x] 2.3 Route `DIO` commands in the serial console in `App/Src/ui.c`, add the commands to `help` and the `DIO` status line to detailed `status`, and print `ERR DIO` on bad arguments; verify over the serial console that `help`, `dio ...`, `status` and a bad argument behave as specified

  Bench 2026-12-16 on COM5 (DAQ-02): `dio`, `dio dir 0001`, `dio out 0001`,
  `dio read`, `dio pull maybe` (`ERR DIO`), `dio reset`, `help` (lists all
  `dio` commands) and `status` (`dio    : dir=0000 out=0000 in=0000
  pull=down`) all matched the UDP replies.

- [x] 2.4 Document the `DIO` command table, reply formats, pull modes, reset behavior and electrical limits in `docs/UDP_PROTOCOL.md`; verify every documented example against the board or a host capture

  Verified on DAQ-01/DAQ-02: the `DIO OUT 0001` / `DIR 0001` / `READ` /
  `PULL up` / `OUT 10000` example sequence returns the documented replies.

## 3. Host core, simulator, console and CLI

- [x] 3.1 Add DIO methods and reply parsing to `host/stm32daq/client.py` (`DioState`, `DIO` raw command, status/read/dir/out/set/clear/pull/reset helpers, `DaqError` on `ERR DIO`); verify with new tests in `host/tests/test_dio.py` covering valid and invalid replies and mask bounds

- [x] 3.2 Model the 16-bit DIO port in `host/stm32daq/sim.py` (direction, output latch, pull mode, pin sample, external input injection, `ERR DIO` validation) and verify loopback, pull-up/down, injection and invalid commands in `host/tests/test_sim.py` and `host/tests/test_dio.py`

- [x] 3.3 Add the `dio` command to `host/stm32daq/interp.py` and `host/stm32daq/cli.py` (`daq dio --board <ip> ...`) using the board grammar and printing replies unchanged; verify with tests in `test_interp.py`, `test_cli.py` and `test_dio.py`, including headless operation without Qt

- [x] 3.4 Document the host API, console and CLI digital I/O commands in `docs/PROGRAMMING_GUIDE.md` and `docs/HOST_APP.md`; verify the programming-guide snippet against the simulator and the CLI command against a running board/simulator

## 4. Host window

- [x] 4.1 Add `host/stm32daq/gui/dio.py` and a `Tools -> Digital I/O...` action in `host/stm32daq/gui/main_window.py`: show DIO0-DIO15 direction, output latch and pin level, pull selector, Read, Reset and Apply; apply changes only to the active board, retarget on board switch, and report board errors without closing or claiming a change; verify with offscreen tests in `host/tests/test_gui_dio.py`

- [x] 4.2 Document the Digital I/O dialog in `docs/HOST_APP.md` and keep the screenshot generator (`host/scripts/screenshot.py`) in sync if the menu or dialog image changes; verify the dialog in demo mode and confirm the screenshot generator runs

- [x] 4.3 Show the active board's DIO status (`dir`, `out`, `in`, `pull`) in the main window status bar, update it on polling and after dialog changes, and retarget it on board switch; verify with an offscreen status-bar test and refresh the main/grid screenshots

## 5. Bench verification and regression

- [x] 5.1 Flash the updated firmware and verify the boot/reset state: `DIO` reports `dir=0000 out=0000 pull=down`, no PE pin drives voltage, and `DIO RESET` restores that state after configuring outputs

  Bench 2026-12-16: both DAQ-01 (default build) and DAQ-02 (`-BoardIp
  192.168.1.51`) flashed via SWD. After reset both report `DIO dir=0000
  out=0000 in=0000 pull=down`; after `DIO OUT 0001`/`DIO DIR 0001`,
  `DIO RESET` returned `OK DIO dir=0000 out=0000 in=0000 pull=down`.

- [x] 5.2 Wire a loopback (DIO0 to DIO1 or DIO0 to DIO8), test `DIR`/`OUT`/`SET`/`CLR`/`READ` readback, apply 3.3 V and GND to input pins, test `PULL up|down|none` on a floating input, verify invalid commands leave the port unchanged, and confirm a real output drive level with a meter or LED/resistor

  Bench 2026-12-16 on DAQ-01 with PE0 (CN10-33) jumpered to PE8 (CN10-18):
  `PULL up` read `ffff` and `PULL down` `0000` on the floating inputs;
  DIO0 output high made DIO8's input bit read 1 (`DIO OUT 0001` ->
  `in=0101`, `DIO READ` -> `0101`) and driving it low cleared it (`in=0000`);
  with the roles reversed DIO8 output drove DIO0 (`DIO OUT 0100` ->
  `in=0101`). Invalid
  commands returned `ERR DIO` and left `dir=0100 out=0000` unchanged;
  `DIO RESET` returned the safe state. The external jumper readback confirms
  real pad drive high and low in both directions.

- [x] 5.3 Compare UDP and serial console replies for the same `DIO` commands, verify `help` lists the commands and detailed `status` shows the `DIO` line, and confirm bad serial arguments print `ERR DIO` with no state change

  Bench 2026-12-16 on COM5 (DAQ-02): UDP and serial returned identical lines
  for `DIO`, `DIO DIR 0001`, `DIO OUT 0001`, `DIO READ`, `DIO PULL maybe`
  (`ERR DIO`) and `DIO RESET`; `help` lists all `dio` forms and `status`
  prints `dio    : ...`.

- [x] 5.4 Stream for at least 10 seconds while toggling outputs, readings and pulls; verify zero invalid packets, no board drops and an unbroken sequence, then record the bench evidence in the task notes

  Bench 2026-12-16 on DAQ-02: 10 s stream while toggling `DIO OUT`/`DIR`/
  `PULL`/`READ` every 20 ms: 2,499 packets, 0 invalid, 0 sequence gaps
  (sequence 0..2498), board `STATUS tx=2499 skip=0`, serial `drop=0 err=0`,
  final state restored with `DIO RESET`.

- [x] 5.5 Run the full host regression suite (`python -m pytest host\tests`), the simulator examples and a demo-mode Digital I/O dialog check; verify all tests pass and existing analog, signal-generator, shared-clock and multi-board behavior is unchanged

  Session 2026-12-16: full `pytest host\tests` green (130 tests),
  `examples/quickstart/demo.py` and `raw_udp.py` pass, demo-mode
  `DioDialog` offscreen test passes; `raw_udp.py` also ran against live
  DAQ-01 streaming v5.

## Workflow follow-up

- Archive the change after the bench verification and review pass, then sync the public repository with sanitized board documentation and verify public CI.
