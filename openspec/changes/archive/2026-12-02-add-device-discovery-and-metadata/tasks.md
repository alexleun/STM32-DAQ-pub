# Tasks

## 1. Firmware: channel descriptors

- [x] 1.1 Add a channel descriptor table (name, unit, nominal µV/count) for the 17 channels in `App/Src/acq.c` with an accessor in `acq.h`; verify the static assertion ties the table length to `ACQ_CHANNELS`
- [x] 1.2 Verify each name and unit against the packet order (A0-A14, VREFINT, temperature)

## 2. Firmware: rate control

- [x] 2.1 Add `Acq_GetRate()` returning the live trigger rate and use it for the packet header `sample_rate_hz` and the status line instead of `ACQ_TRIGGER_HZ`
- [x] 2.2 Add `Acq_SetRate(hz)` accepting 10000/5000/2000/1000: compute the TIM2 period from the timer clock, reject a period that would not fit the ADC scan, apply it with `__HAL_TIM_SET_AUTORELOAD`
- [x] 2.3 Verify the rate survives a stop/restart of streaming and is reported correctly

## 3. Control plane: HELLO and RATE

- [x] 3.1 Implement `HELLO` (alias `INFO`) returning the identity line, one `CH` line per channel and `CHEND`, into a bounded buffer
- [x] 3.2 Implement `RATE <hz>`: parse, refuse while streaming, refuse unsupported rates, reply `OK RATE <hz>` or `ERR`
- [x] 3.3 Add the rate to the `STATUS` reply and add a console `rate <hz>` command with the same rules

## 4. Host tools

- [x] 4.1 `tools/udp_receiver.py`: query `HELLO` before `START`, use the reported names, fall back to `LAYOUTS` when it does not answer, and print the device line
- [x] 4.2 `tools/adc_check.py`: same metadata handling, using the reported names for the per-channel report
- [x] 4.3 Verify against the current board (answers `HELLO`) and confirm the fallback path by disabling the query for one run

## 5. Documentation

- [x] 5.1 Update `docs/UDP_PROTOCOL.md` with the `HELLO` reply format and the `RATE` command
- [x] 5.2 Update `docs/DATASHEET.md` (remove limitation 5, document discovery and rate presets) and `AGENTS.md`

## 6. Hardware verification

- [x] 6.1 Build and flash; verify `HELLO` returns 17 descriptors and the identity line
- [x] 6.2 Verify `RATE 5000` then a capture shows 5000 Hz in the header and ~125 packets/s at 40 frames
- [x] 6.3 Verify `RATE 5000` during a stream is refused and the stream continues
- [x] 6.4 Verify `RATE 1234` is refused
- [x] 6.5 Restore 10000 Hz and run a 60-second regression: 0 invalid, 250 pps
- [x] 6.6 Verify the receiver prints the metadata names and the CSV header matches

## Workflow follow-up

- Archive the change after the hardware verification passes.
