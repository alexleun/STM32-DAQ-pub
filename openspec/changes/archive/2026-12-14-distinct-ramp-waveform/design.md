# Design

## Context

`App/Src/sig_gen.c` fills both `SIG_WAVE_TRIANGLE` and `SIG_WAVE_RAMP` with the
same symmetric triangle; `SIG_WAVE_SAW` is the only one-way ramp. The skew
preset (`SigGen_RampPreset`) selects `SIG_WAVE_RAMP` so `debug sig on` and
`tools/adc_skew.py` get the 1 count/µs rising edge.

## Goals / Non-Goals

**Goals:** distinct triangle, rising ramp and falling saw; keep the skew
measurement at 1 count/µs; keep the existing command names and table/DMA path.

**Non-Goals:** new waveform names, a protocol change, or a different skew
algorithm.

## Decisions

- `triangle`: symmetric, unchanged.
- `ramp`: `shape = -2047 + (4094 * i) / (n - 1)`, then flyback at the period
  boundary.
- `saw`: `shape = 2047 - (4094 * i) / (n - 1)`, then flyback at the boundary.
- The skew preset selects `triangle` at 122.07 Hz, 2047 amplitude and 2048
  offset. A symmetric triangle rises 4·A·f = 1 count/µs there, whereas a
  one-way ramp of the same amplitude would rise only 2·A·f = 0.5 count/µs.
- `SigGen_RampPreset` becomes `SigGen_SkewPreset`; `debug sig on` prints
  "triangle 122.07 Hz".
- `tools/adc_skew.py` requests `SIG WAVE TRIANGLE`; the `--mode ramp` option
  keeps its name because it still means "linear ramp/triangle".

## Risks / Trade-offs

- **Changed `ramp` output** → docs and the skew tool move to `triangle`; a
  release note in the commit and HOST_APP.
- **Existing scripts that assume `ramp` is the skew signal** → `debug sig on`
  and `adc_skew.py` are updated; direct `SIG WAVE RAMP` users now get a true
  ramp.
- **No protocol change** → host and simulator keep the same `SIG` grammar.
