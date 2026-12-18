# GUI Waveform Performance

This note records the live-trend bottleneck measurements and the optimizations
made in the PySide6 host application. The scope is display performance only:
Protocol v6, firmware, capture format, recording, and timeline-integrity checks
are unchanged.

## Benchmarks

`host/scripts/bench_gui_perf.py` runs the normal `MainWindow` event loop against
one or two real DAQ boards, warms up, resets the lightweight always-on metrics,
and writes one JSON report with:

- actual refresh rate, interval, and maximum gap from the GUI timer;
- `TrendBuffer.ordered()`, per-channel and total `curve.setData()`, and
  `TrendWidget.redraw()` durations;
- STATUS and DIO request blocking time on the Qt main thread;
- receiver-side blocks, GUI callback rate, backlog, callback duration, and
  block-to-GUI latency;
- process CPU time as a percentage of one core (not a normalized multi-core
  percentage).

```bat
python host\scripts\bench_gui_perf.py --boards 192.168.1.50 --seconds 8 --refresh-ms 200
python host\scripts\bench_gui_perf.py --boards 192.168.1.50 192.168.1.51 --seconds 8 --refresh-ms 50
python host\scripts\bench_gui_perf.py --boards 192.168.1.50 --seconds 8 --offscreen
```

The matrix below used 6 s measurements after a 1.5 s warmup, fixed 1280x800
window, DAQ-01 at `192.168.1.50`, and DAQ-02 at `192.168.1.51`.

## Offscreen matrix (before -> after)

The "before" tree was the v0.2.1 host GUI plus the instrumentation only. The
"after" tree has the optimizations described below. In both builds the default
layout is Tabs: with two boards connected, one board is rendered while both
boards are received and buffered.

| Boards | Refresh | CPU (% one core) | Refresh FPS | Tick mean | `ordered()` | `setData` total | `redraw()` | Block latency mean/max | Max backlog |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 200 ms | 102.7 -> **53.1** | 4.31 -> **4.92** | 28.78 -> **12.10 ms** | 0.686 -> **0.006 ms** | 15.60 -> **3.16 ms** | 27.18 -> **9.82 ms** | 293.9/485 -> **22.0/109 ms** | 67 -> **25** |
| 1 | 100 ms | 103.8 -> **90.7** | 4.36 -> **9.14** | 28.46 -> **12.06 ms** | 0.584 -> **0.010 ms** | 14.80 -> **3.29 ms** | 26.71 -> **10.06 ms** | 290.2/438 -> **30.0/79 ms** | 54 -> **22** |
| 1 | 50 ms | 103.5 -> **103.6** | 4.34 -> **15.58** | 28.39 -> **12.10 ms** | 0.607 -> **0.006 ms** | 14.95 -> **3.63 ms** | 26.72 -> **10.51 ms** | 292.0/437 -> **77.3/140 ms** | 52 -> **23** |
| 2 | 200 ms | 105.6 -> **66.8** | 3.44 -> **4.92** | 32.94 -> **13.68 ms** | 0.538 -> **0.006 ms** | 17.44 -> **4.11 ms** | 31.22 -> **11.84 ms** | 366.4/594 -> **30.3/94 ms** | 182 -> **51** |
| 2 | 100 ms | 105.0 -> **105.0** | 3.34 -> **9.05** | 32.97 -> **13.28 ms** | 0.682 -> **0.008 ms** | 17.50 -> **3.90 ms** | 31.14 -> **11.59 ms** | 375.6/579 -> **51.9/125 ms** | 167 -> **48** |
| 2 | 50 ms | 103.0 -> **105.2** | 3.96 -> **12.87** | 24.91 -> **13.63 ms** | 0.444 -> **0.006 ms** | 12.75 -> **4.23 ms** | 23.28 -> **11.88 ms** | 326.6/485 -> **88.6/141 ms** | 115 -> **53** |

At 100 ms and 50 ms the optimized GUI asks for 10 and 20 redraws per second.
With 17 curves it sustains about 9 and 13-16 frames per second and saturates one
core while doing so; that is a higher requested frame rate than the 4.3 fps the
old renderer could ever reach, not a slowdown. The default 200 ms interval now
uses roughly half the CPU and delivers blocks tens of milliseconds after receipt
instead of hundreds.

The 200 ms STATUS + DIO polling cost stayed at 2.3-4.2 ms per 2 s polling slot
(not per frame) on the LAN, so polling was not moved to a worker: it is not the
bottleneck and keeping it in the window tick preserves the existing control-path
behavior.

## Windows platform spot check (200 ms)

| Boards | CPU (% one core) | Refresh FPS | `redraw()` | Block latency mean/max | Max backlog |
|---|---:|---:|---:|---:|---:|
| 1 | 104.5 -> **59.1** | 4.24 -> **4.92** | 25.40 -> **10.53 ms** | 300.7/454 -> **25.4/94 ms** | 67 -> **24** |
| 2 | 104.9 -> **79.7** | 3.36 -> **4.92** | 30.75 -> **12.76 ms** | 380.4/656 -> **36.5/125 ms** | 205 -> **40** |

## What was optimized and why

1. **Mirrored ring buffer (`TrendBuffer`).** The backing arrays are doubled so a
   wrapped history is always a single ordered view; `ordered()` no longer
   concatenates and copies the full buffer every redraw. Full-resolution
   samples remain stored in the same 50,000-frame ring; each board uses about
   3.8 MB more host RAM for the mirror.
2. **Peak downsampling to plot resolution (`peak_downsample`).** Each redraw
   clips to the visible 5 s window and reduces it per channel to roughly one
   column per plot pixel (bounded to 600-1400 output points) using bucket
   min/max with the original sample timestamps. Transients are preserved while
   pyqtgraph no longer builds paths for up to 50,000 points per curve. The
   overlay view uses the same helper and skips unchanged frames.
3. **Skip redundant/hidden work.** A redraw is a no-op when neither the buffer
   version nor visibility changed. Hidden curves are cleared once and skipped
   until shown again. `set_visible()` no longer marks a redraw the next tick
   after hiding a curve.
4. **Batch block delivery without dropping samples.** Receiver callbacks still
   decode and publish every block in the UDP receive thread. A small batcher
   delivers queued blocks to the Qt thread every 10 ms as one signal, keeping
   every block in order. This drops GUI callback rate from about 250/500 Hz to
   about 52-62 Hz and avoids Qt event-queue pressure with two boards; the
   measured 2-board 200 ms CPU on the offscreen rig improved from 85.1%
   (optimized rendering, no batching) to 65.5-66.8% with batching.

The original architecture is preserved: dedicated UDP receiver thread, PySide6
signals, persistent pyqtgraph curves with `setData()`, NumPy float32 ring
buffers, and visible-window clipping.

## Regression tests

`host/tests/test_gui_trend.py` covers wrapped ring ordering without copying,
peak preservation with real timestamps, short-history full-copy behavior, full
buffer retention with downsampled drawing, hidden/redundant `setData()`
skipping, pause, visibility, and cursor readout.
`host/tests/test_gui_perf.py` covers metric reset/snapshot, refresh interval
changes, batched block delivery preserving every block in order, and per-block
latency accounting. Run the full host suite with:

```bat
python -m pytest host\tests
```
