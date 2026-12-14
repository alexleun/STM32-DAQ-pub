# Tasks

## 1. Firmware

- [x] 1.1 Split the shape fills in `App/Src/sig_gen.c` so `triangle` is symmetric, `ramp` rises one way and `saw` falls one way; renamed the preset to `SigGen_SkewPreset`, selected `triangle` there, and updated the `debug sig on` message; `build.cmd` succeeds
- [x] 1.2 Flashed DAQ-01 and captured all three shapes on A2 at 1 kHz: triangle is balanced (1483 rising / 1485 falling samples), ramp is 2732 rising / 307 falling with one flyback per period, and saw is 311 rising / 2768 falling with one flyback per period

## 2. Host, tools and docs

- [x] 2.1 Changed `tools/adc_skew.py` to request `SIG WAVE TRIANGLE` and renamed the helpers; the tool enables the signal, captures and turns it off
- [x] 2.2 Updated `docs/UDP_PROTOCOL.md`, `docs/HOST_APP.md` and `AGENTS.md` to describe the three shapes and the triangle skew preset
- [x] 2.3 Host test suite passes (97 tests)

## 3. Bench verification

- [x] 3.1 `python tools/adc_skew.py --board 192.168.1.50 --seconds 10` passes at **-1.892 us** (std 12.16, 95% CI +/-0.075), consistent with -1.826 us and the earlier runs
- [x] 3.2 `SIG WAVE RAMP` and `SIG WAVE SAW` produce the expected one-way shapes at 1 kHz; `debug sig on` reports the triangle preset and `SIG` shows `wave=triangle freq=122.070 amp=2047`

## Workflow follow-up

- Archive the change and sync the public repository.
