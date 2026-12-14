# Tasks

## 1. Hardware configuration

- [x] 1.1 In `DAQBoard.ioc`, set DAC1_OUT1 to no wave generation with `DAC_TRIGGER_T6_TRGO`, enable the `DAC1` DMA request as DMA1 Stream 5 channel 7 in circular half-word mode, and leave TIM6 on TRGO update; regenerated with CubeMX and verified `build.cmd` succeeds, `MX_DAC_Init` has no triangle call, `hdma_dac1` is linked, and PA4 produces the configured signal
- [x] 1.2 Confirmed in `docs/PINOUT.md` that PA4 is the only signal output and PA5 remains ADC1_IN5 (A6); `HELLO` still reports the same 17 channels and pin map

## 2. Firmware signal generator

- [x] 2.1 Replaced the hardware triangle in `App/Src/sig_gen.c` with the sine table, waveform fills for sine/triangle/ramp/square/saw/dc, the amplitude/offset guard, and the TIM6 prescaler/autoreload logic for 1 Hz-10 kHz; the firmware builds and a PA4-to-A2 loopback shows every waveform at the commanded 1 kHz, 100 Hz and 1 Hz rates
- [x] 2.2 Implemented DMA start/stop with the CubeMX-generated `hdma_dac1` (circular, linked in the DAC MSP), `SIG ON`, `SIG OFF` and `SIG RESET`; `SIG OFF` reads about 61 counts on A2, the output buffer's lower limit, and reset leaves the output off
- [x] 2.3 Added `SigGen_Execute` for `SIG`, `SIG ON|OFF`, `SIG WAVE`, `SIG FREQ`, `SIG AMP`, `SIG OFFSET` and `SIG RESET`, called it from `net_udp.c` and `ui.c`, and kept `debug sig` as the ramp alias; the same commands work from the console and from UDP
- [x] 2.4 The generator stops on an acquisition fault and the compact status line carries `sig=<wave>/<hz>` or `sig=off`; `debug fault` while running left `SIG state=off` and the status line showed `sig=off`
- [x] 2.5 Updated `docs/UDP_PROTOCOL.md` (SIG grammar, replies and limits), `docs/HOST_APP.md` (menu, CLI, loopback) and `docs/PINOUT.md` (PA4/PA5, buffer range); the documented commands were checked against the board

## 3. Host and tools

- [x] 3.1 Added the `sig` command family to `host/stm32daq/interp.py`, `client.py` and the simulator, plus a `daq sig` CLI subcommand; pytest covers the interpreter, simulator, client and CLI
- [x] 3.2 Added `Tools -> Signal generator...` with waveform, frequency, amplitude, offset and On/Off, persisted the last-used values, and shows both counts and nominal volts; offscreen pytest and demo mode pass
- [x] 3.3 Updated `tools/adc_skew.py` to request the ramp preset explicitly and keep its threshold; with PA4 on both A2 and A3 it measured **-1.826 us** (std 11.08, 95% CI +/-0.069) over 10 s, PASS and consistent with the earlier -1.72/-1.83 us runs
- [x] 3.4 Documented the dialog, waveform table, limits and PA4 loopback in `docs/HOST_APP.md`, regenerated `docs/images/host-app.png` and added `docs/images/signal-generator.png`

## 4. Bench verification

- [x] 4.1 Verified PA4 for sine at 1 Hz, 100 Hz and 1 kHz and for triangle, ramp, square, saw and dc through the A2 loopback; the high-frequency path was verified by a 9.7 kHz sine aliasing to 330.16 Hz (9669.8 Hz actual, 0.31 % error) with a steady amplitude, and the 10-minute run showed no dropouts; the exact 10 kHz waveform was not scoped
- [x] 4.2 Wired PA4 to A2 and captured every waveform at 1 kHz; the ADC record reproduces the frequency within 0.1 % and the amplitude within 1 % of the command
- [x] 4.3 Verified the ramp preset has a 0.986 count/us rising slope (within 2 % of 1 count/us) and `adc_skew.py --mode ramp` reports -1.826 us with PA4 on both A2 and A3
- [x] 4.4 Left the generator running for ten minutes: A3 held 1000.82-1001.00 Hz with a steady ~1204-count peak and no DAC/DMA fault; the first capture included the previous ramp transition, the remaining nine were stable

## Workflow follow-up

- Archive the change after the bench check, then sync the public repository.
