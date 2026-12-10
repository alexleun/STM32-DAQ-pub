# Design

## Context

See proposal.md. `HELLO` gives each channel a name, unit and nominal scale
(`811 uV/count`). The recorder uses raw counts; the display currently applies the
nominal scale everywhere. Channel visibility and the console splitter are
transient.

## Goals / Non-Goals

**Goals:**
- A per-channel linear conversion that is easy to configure and survives restarts.
- Visibility that survives reconnects, with a one-click reset.
- A console height that is remembered.
- No change to the capture format.

**Non-Goals:**
- Polynomial or table-based sensor linearisation.
- Writing conversions into `meta.json` (a later decision).
- Per-channel trend axes.

## Decisions

### D1. Linear conversion, display-only

`ChannelFormat = {scale: float (units/count), offset: float (units), unit: str,
decimals: int}` and `value = raw * scale + offset`. Defaults are derived from the
board (`scale = scale_uv / 1e6`, `offset = 0`, unit from `HELLO`, decimals 3 for
volts, 0 for raw). Stored in `AppConfig.channel_formats` keyed by canonical name.

The trend keeps ADC counts: one Y axis for channels that may be bar, volts and
degrees is misleading. The numeric panel and channel list carry the units.

Alternative rejected: changing the descriptor scale at connect time. It would
change the CSV/meta semantics and make captures config-dependent.

### D2. Conversion editor

Tools → Channel scaling opens a table of the 17 channels with columns: channel,
scale, offset, unit, decimals. Each row has a "default" button; OK applies and
saves. A blank/invalid field falls back to the board default. Editing is not
inline in the main window, so the trend cannot be hit by a mistaken double-click.

### D3. Visibility keyed by canonical name

`AppConfig.channel_visible` stores a bool per canonical channel. The existing
checkbox writes through on toggle. A View → "Show all channels" action clears the
map. Hidden channels stay in the list (unchecked) so they can be restored.

### D4. Console splitter persisted

The vertical splitter already provides resizing and the View toggle. Save
`splitter.sizes()` in `AppConfig.splitter_sizes` when the window closes, and
restore it after the first layout. Hiding the console stores the last size and
restoring reapplies it.

## Risks / Trade-offs

- [Operator enters a wrong scale] -> defaults are one click away; captures are raw.
- [Formats keyed to a renamed firmware channel] -> keys are canonical `A0…A14`,
  which are stable; an unknown key is ignored.
- [Splitter restore fights a saved dock layout] -> apply sizes after `show()`
  and clamp to the available height.
