# Spec Delta

## ADDED Requirements

### Requirement: Live trend keeps full-resolution history with bounded render work

The host GUI SHALL keep every received sample in the per-board display buffer
up to its ring capacity while limiting each plotted curve to peak-preserving
min/max downsampling over the visible time window at roughly plot resolution.
Downsampled points SHALL retain the original sample timestamps and channel
min/max extremes. A wrapped ring SHALL provide the ordered history without
copying the full buffer, and redraws SHALL skip work when neither data nor
visibility changed.

#### Scenario: Wrapped history preserves newest samples

- **WHEN** more frames arrive than the configured ring capacity
- **THEN** the display buffer count equals capacity and ordered data contains the newest frames in time order
- **AND** the ordered view does not copy the full backing history

#### Scenario: Transients survive display downsampling

- **WHEN** a channel has more samples in the visible window than the plot can draw
- **THEN** the curve receives fewer points than the buffer while each bucket's min and max value with its original timestamp is present

#### Scenario: Hidden or unchanged channels avoid repeated work

- **WHEN** a channel is hidden or no new blocks have arrived since the last redraw
- **THEN** hidden/unchanged curves do not receive repeated `setData()` calls
- **AND** showing the channel or appending new data redraws it with the full-resolution history still in the buffer

### Requirement: Batched GUI handoff preserves every block

Block handoff from the UDP receiver thread to the Qt GUI thread SHALL preserve
every received block for an active board in arrival order, even when multiple
blocks are coalesced into one GUI callback. Batching SHALL NOT alter protocol
decoding, recording, or timeline-integrity monitoring.

#### Scenario: Multiple blocks arrive in one batch

- **WHEN** several blocks from one or more boards are delivered in one GUI callback
- **THEN** every block is appended to its board's trend buffer in order
- **AND** processed count, callback count, backlog, and per-block latency are recorded

#### Scenario: Two boards stream at full rate

- **WHEN** two boards deliver 250 blocks per second each
- **THEN** GUI block callbacks are batched instead of one Qt signal per block
- **AND** the backlog drains without dropping samples

### Requirement: GUI performance instrumentation and benchmark are available

The host SHALL expose lightweight always-on GUI performance metrics for actual
refresh rate, `TrendBuffer.ordered()`, per-channel and total `setData()`,
`TrendWidget.redraw()`, STATUS/DIO polling blocking, and block callback rate,
backlog, duration, and latency. A host benchmark SHALL measure one or two real
boards at configurable refresh intervals including 200, 100, and 50 ms and
report process CPU as a percentage of one core. The default refresh interval
SHALL remain 200 ms.

#### Scenario: Benchmark outputs JSON matrix

- **WHEN** the benchmark runs against one or two boards for a configured refresh interval
- **THEN** it writes JSON containing CPU usage, refresh FPS/interval, redraw/ordered/setData timings, polling time, and block handoff metrics
- **AND** it does not use the operator's live config or capture locks

#### Scenario: Refresh interval can be changed for measurement

- **WHEN** a benchmark or test sets the refresh interval
- **THEN** the GUI timer interval changes and metrics can be reset and snapshotted without changing recording or protocol behavior
