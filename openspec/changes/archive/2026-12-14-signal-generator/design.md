# Design

## Context

See `proposal.md` — Why. Today `sig_gen.c` starts the DAC's hardware triangle and
TIM6 at 1 MHz; the DAC and TIM6 are configured in `DAQBoard.ioc`
(`DAC_TRIGGER_T6_TRGO`, `TriangleWaveGeneration`, TIM6 period 71). PA4 is the only
free analog output: DAC1_OUT2 is PA5, which the `.ioc` uses as ADC1_IN5 (A6), so
the second channel is intentionally not built.

The DAC reference is VDDA (nominally 3.3 V). The output buffer does not reach the
rails: earlier bench work measured 61-4043 counts, so settings near 0 or 4095
clip. The generator must not claim more than the buffer can deliver.

## Goals / Non-Goals

**Goals:**

- A useful, repeatable stimulus for loopback, skew, filter and calibration work.
- No CPU cost while running: the DAC is fed by DMA from a timer.
- Safe defaults: off at boot, no output until explicitly enabled.
- One command grammar shared by the serial console and the UDP control plane.
- Preserve the existing 1 count/µs ramp for `tools/adc_skew.py`.

**Non-Goals:**

- Arbitrary waveform upload, sweeps, AM/FM or external modulation.
- A second analog output (PA5 belongs to A6).
- Audio-band THD specifications; the tests bound frequency, resolution and
  dropouts, not distortion.
- Using the DAC's hardware noise/triangle generators; one table path keeps the
  waveform set consistent.

## Decisions

### D1. Table + TIM6 + DMA, not a DAC hardware waveform

The F7 DAC can generate a triangle and noise in hardware but not a sine, square
or arbitrary shape. A RAM table clocked by TIM6 through DMA covers every waveform
with zero ISR load. The DAC is reconfigured from triangle generation to
`DAC_WAVE_GENERATION_NONE`, triggered by TIM6 TRGO.

CubeMX 6.18 does not load a DAC1 DMA request from this `.ioc`: adding
`Dma.DAC1` in any of the accepted spellings is dropped on import, so the request
cannot be generated. The `.ioc` therefore owns the DAC channel and trigger, and
`sig_gen.c` initializes DMA1 Stream 5 channel 7 itself (`HAL_DMA_Init` plus
`__HAL_LINKDMA`) and clears any wave-generation bits left by the generated
channel setup. This keeps the generated code stable across CubeMX runs.

Rejected: a timer ISR writing the DAC per sample (CPU cost and jitter) and the
hardware triangle only (cannot meet the feature).

### D2. Fixed 256-point table, frequency by sample rate

The table holds one period. The output frequency is `f = Fs / N`, with
`Fs = 72 MHz / ((PSC+1)(ARR+1))` and `N = 256` by default. Keeping N fixed makes
the table independent of frequency and lets a frequency change be a TIM6 reload
only, with no buffer rewrite and no phase discontinuity.

At `f ≤ 3.9 kHz`, `Fs = 256·f ≤ 1 MHz`, which is at or below the DAC update
limit. Above that, `N` is reduced: `N = max(32, 1 000 000 / f)`, so 10 kHz uses
100 points at 1 MSPS. The table is rebuilt only when the frequency crosses into a
different N; within a range only TIM6 changes.

Rejected: a DDS phase accumulator (needs an ISR or a much larger table) and a
fixed `Fs` with multiple cycles per table (coarse frequency steps).

### D3. Integer sine table, computed shapes

A 256-entry `int16` sine table (2047 full scale) lives in flash. Every waveform
is produced as `value = offset + (amplitude * shape[i]) / 2047` with 32-bit
integer math:

- `sine`: scaled sine table;
- `triangle` and `ramp`: piecewise linear, 1 count/µs at the default;
- `square`: half-period high, half-period low;
- `saw`: linear from -2047 to +2047;
- `dc`: constant, no DMA.

This avoids `sinf`, libm and floating point in the fill loop and makes the result
deterministic.

### D4. Stop, rewrite, restart on a parameter change

The DMA reads the table asynchronously. Amplitude, offset, waveform or table
length changes rewrite the buffer, so the generator stops the DAC DMA, fills the
buffer, recomputes the timer and restarts. The output glitches for one update
period; the stream and acquisition are untouched. A frequency change within the
same `N` only writes TIM6 and is glitch-free.

Double-buffering would remove the glitch but adds a second table, a swap callback
and a synchronization rule for a feature whose settings change by hand. Deferred
until a sweep feature exists.

### D5. Off is PA4 at 0 V, and settings survive only as values

`SIG OFF` stops TIM6 and the DAC, then writes 0 to the channel; the pin is not
left floating. A reset returns to off. The host persists the last waveform,
frequency, amplitude and offset but does **not** auto-start on connect: the
board is off after reset and an output appearing on PA4 without an explicit On is
a safety surprise.

The generator keeps running if the host disconnects, which is what a bench
operator expects from a signal source. It stops on an acquisition fault or reset.

### D6. One parser, two transports

`SigGen_Execute(const char *args, char *reply, size_t len)` parses the `SIG`
subcommands and builds the reply. `ui.c` prints the reply; `net_udp.c` sends it.
The grammar is therefore identical on both paths and is testable on the host
against the simulator.

`debug sig on|off` remains as an alias for the ramp preset plus on/off, so
existing scripts keep working.

### D7. Ramp preset preserves the skew measurement

The old hardware triangle rose at 1 count/µs because TIM6 stepped one count every
microsecond. A table triangle with amplitude 2047 counts has a slope
`4·A·f = 1 count/µs` at `f = 122.07 Hz`. The default ramp settings are therefore
122.07 Hz, 2047 amplitude and 2048 offset. `tools/adc_skew.py --mode ramp` is
updated to request this preset explicitly; the measured skew values should match
the previous runs within a count.

### D8. Range and bounds

- Frequency 1 Hz-10 kHz, 0.1 Hz command resolution, nearest achievable within 1 %.
- Amplitude 0-2047 counts peak; offset 0-4095 counts; `offset ± amplitude` must
  stay inside 0-4095, otherwise the command is refused.
- Volts are `counts × 3.3 / 4095`, nominal only; the UI shows both.
- The output buffer cannot reach 0 or 4095 (bench: 61-4043); the docs state it
  and the tests measure at mid-scale settings rather than the rails.

### D9. UI and simulator

The window dialog sends one `SIG` command per change and shows the board's reply,
so it works against real hardware and the simulator. The simulator keeps a small
state dictionary and echoes the same status format. The dialog is per active
board and is reachable from the Tools menu; the CLI and console use the same
`Interpreter` method.

## Risks / Trade-offs

- **[Buffer change glitches]** → Accept one update of transient; document it.
  Frequency-only changes are glitch-free.
- **[Sine points at 10 kHz are coarse]** → 100 points at 10 kHz; above the DAC
  settling limit the amplitude droops. State the guaranteed point counts and the
  1 MSPS cap rather than promising THD.
- **[DAC cannot reach the rails]** → Guard the settings and document the measured
  61-4043 range; a mid-scale signal is the intended use.
- **[DMA stream conflict]** → DMA1 Stream 5 channel 7 is unused by the ADC
  streams (DMA2); verify in CubeMX before enabling.
- **[TIM6 is shared with the old triangle]** → The triangle mode is removed in
  the same change, so there is one owner of TIM6.
- **[A table rewrite while the DMA is stopped briefly drops the output]** →
  `SIG OFF` is the only way to fully silence it; a parameter edit is bounded to
  one update period.
- **[The generator can drive a pin the operator is probing]** → Off by default,
  status visible, and the menu action says "PA4 output"; do not auto-start.

## Migration Plan

1. Change the `.ioc` DAC to no wave generation with TIM6 TRGO; keep PA4 as
   DAC1_OUT1. Regenerate with `cubemx.cmd`. DMA1 Stream 5 is initialized in
   `sig_gen.c` because CubeMX does not import the DAC1 request.
2. Implement `sig_gen.c` and the `SIG` parser; keep `debug sig` as an alias.
3. Update the host interpreter, simulator and dialog; update `adc_skew.py`.
4. Bench: scope the waveform set and frequencies, loopback to A2, verify the ramp
   slope against the old tool.
5. Rollback: `SIG OFF` and reflash the previous firmware; no wiring changes.
