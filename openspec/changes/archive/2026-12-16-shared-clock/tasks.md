# Tasks

## 1. Hardware configuration

- [x] 1.1 In `DAQBoard.ioc`, set PA0 to `GPXTI0` rising with pull-down, PF14 to `GPXTI14` rising with pull-down, and enable the EXTI0 and EXTI15_10 interrupts at priority 3; the master configures TIM2 channel 1 as PWM and switches PA0 to AF1 at run time; regenerate with `cubemx.cmd` and verify `build.cmd` succeeds and a standalone board still reports `ACQ ~10kHz`, `drop=0`, `err=0` and a 10 s capture has 0 invalid packets
- [x] 1.2 Document the CLK (PA0), SYNC (PF14) and GND pins, their idle pull-down state and the 3.3 V logic level in `docs/PINOUT.md`; verify the header positions against the board silkscreen
- [x] 1.3 Remove PA0 from the UI button initialization and polling in `App/Src/ui.c` so PC13 is the only user button; verify a short press still toggles the display and a long press still prints help, and that a 10 kHz signal on PA0 does not create button events

  Bench 2026-12-16: short press toggled compact/dashboard while DAQ-01 was
  driving the 10 kHz clock on PA0 (no spurious button events); a 3 s hold
  printed the help list on COM4.

## 2. Firmware clock core

- [x] 2.1 Add `App/Src/clock_sync.c` and `App/Inc/clock_sync.h` with the role state, free-running 32-bit tick, master PWM start/stop and ARR/CCR update when the rate changes, slave EXTI trigger, SYNC pulse and latch, and the 10 ms loss check; verify the firmware builds and `sync status` reports the expected role and tick on a board in each role
- [x] 2.2 Wire the clock into acquisition: standalone and master keep the TIM2 ISR, slave role calls the same trigger function from the EXTI ISR, and the EXTI priority is 3; verify a slave wired to a master publishes blocks at 10 kHz with `dma_errors=0`
- [x] 2.3 Emit packet version 5 with the 32-byte header and trailing `sync_tick`, encoding the clock role in the flags; update `HELLO`/`STATUS` to report the role; verify a captured v5 datagram is 1392 bytes and consecutive blocks advance `sync_tick` by 40
- [x] 2.4 Implement `SYNC ROLE`, `SYNC ARM`, `SYNC STATUS` and `SYNC RATE` on both the UDP control plane and the serial console, including the stop/restart on a role change and the slave refusal of `RATE`; verify with `SYNC STATUS` on a master/slave pair and with `RATE` sent to a slave
- [x] 2.5 Add the `SYNC CLOCK` fault when a slave sees no edge for 10 ms (LED pattern, console message, no further blocks) and clear it only on reset; verify by disconnecting the CLK wire from a streaming slave while the master keeps streaming

  Bench 2026-12-16: with the master clock removed (master set standalone) the
  slave faulted within 10 ms (`FAULT: SYNC CLOCK` once per second, no blocks,
  `fault=sync-clock` in STATUS), only a reset cleared it, and the operator
  confirmed all three LEDs on DAQ-02 blink together in the fault pattern. The
  master stayed healthy and, in the earlier mixed run, kept streaming while
  the slave faulted.
- [x] 2.6 Update `docs/UDP_PROTOCOL.md` (v5 header, flags, SYNC commands), `docs/HOST_APP.md` and `docs/BOARDS.md` with the wiring, arming procedure and accuracy target; verify every documented example against a board

  Checked against the boards: HELLO/STATUS lines, `SYNC STATUS` format, the
  `ERR RATE (the master owns the rate)` refusal, `SYNC RATE` label, v5 1392-byte
  datagrams, wiring/arm procedure and the recorded skew.

## 3. Host and protocol

- [x] 3.1 Parse version 5 in `host/stm32daq/protocol.py`, expose `sync_tick` and the clock role on `SampleBlock`, keep v1-v4 decoding, and verify with pytest cases for the 32-byte header, tick, role bits and a legacy packet
- [x] 3.2 Add `sync_role`, `sync_arm` and `sync_status` to `DaqClient`, and simulate roles, ticks and arming in `host/stm32daq/sim.py`; verify with pytest that two simulated boards arm and report consistent offsets
- [x] 3.3 Record the clock block in `meta.json` and add the `tick` CSV column for v5 streams in the session/recorder; verify a two-board simulated recording produces both metadata files and tick columns that align after applying the offsets
- [x] 3.4 Add the clock role, `Arm sync`, offset display and clock-fault warning to the window and the `sync` commands to `interp.py`; verify with offscreen pytest and in demo mode
- [x] 3.5 Document multi-board sync in `docs/HOST_APP.md` (roles, arm, offsets, capture alignment, clock fault) and verify the steps against the two-board bench

  Bench 2026-12-16 with the window on both boards: Clock → Master/Slave,
  Arm sync reported offset +558 ticks (latched 5595 vs 5037), the status bar
  showed `clock=` / `offset=`, both recordings carried the `tick` column and
  the matching `clock` block in `meta.json`, and the overlay drew A2 for both
  boards.

## 4. Bench verification

- [x] 4.1 Wire DAQ-01 and DAQ-02 CLK/SYNC/GND, set master and slave roles, arm, and stream both for ten minutes; verify 0 invalid packets, two independent folders, block counts within one block and `sync_tick` equal for the last block of each board after applying the offset

  Bench 2026-12-16: armed at master=331974, slave=243960, offset=88014. Ten
  minutes: master 150,166 blocks and slave 150,165 blocks (difference 1 block),
  0 invalid and 0 lost on both, two folders. Aligned tick ranges master
  332080..6338719 and slave+offset 332135..6338734: the end differs by 15 ticks
  (1.5 ms, within a block); the start differs by 55 ticks because the two
  sessions were started sequentially. `meta.json` carries the clock block with
  offset 88014 on the slave.
- [x] 4.2 Feed PA4 from the master into A2 on both boards and measure the residual sample skew from the aligned captures; verify it is at most 5 µs and record the measured value in the docs

  Bench 2026-12-16: master PA4 100 Hz triangle into A2 on both boards, armed,
  ten-second aligned captures: mean -3.86 µs and -3.80 µs (slave samples
  earlier than the master), inside the 5 µs target. Recorded in `docs/BOARDS.md`.
- [x] 4.3 Run a mixed fleet with one v4 board standalone and one v5 master; verify the host decodes both, the v5 board reports ticks and the v4 board is marked as having no shared clock

  Bench 2026-12-16: DAQ-01 v5 master (`proto=5 clock=master`, blocks carry
  `sync_tick`, CSV has `tick`, meta offset 0) and DAQ-02 reflashed with the
  pre-shared-clock `d80c6f0` build (`proto=4`, blocks `sync_tick=None`,
  `role=standalone`, no `tick` column, meta clock `role=standalone` with null
  offset/master). `SYNC` on the v4 board returns `ERR UNKNOWN` and is handled.

## Workflow follow-up

- Archive the change after the two-board bench check, then sync the public repository.
