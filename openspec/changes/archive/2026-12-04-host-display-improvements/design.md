# Design

## Context

See proposal.md. The window is a PySide6 front end over the shared `stm32daq`
core; channel names and units come from the board's `HELLO` reply and are used
verbatim by the recorder. The display changes must not alter that data contract.

## Goals / Non-Goals

**Goals:**
- Operator labels that survive restarts without touching captured data.
- A temperature readout in °C that can be trimmed on site.
- A layout that gives the trend more space and never loses a panel.
- A dark trend that stays readable for long sessions.

**Non-Goals:**
- Renaming channels in the CSV or `meta.json`.
- Calibrating the die sensor in firmware.
- Multi-board or protocol changes.

## Decisions

### D1. Labels are display aliases keyed by canonical name

Aliases live in `AppConfig.channel_names` as `{canonical: label}` and are applied
in the channel list, numeric panel and trend legend. The recorder keeps using
`DeviceInfo.names`, so a capture remains independent of a temporary label.

Alternative rejected: rewriting the descriptor names at connect time. It would
leak into the CSV/meta and make two captures from the same board incompatible.

### D2. Temperature conversion in the host

`units.temperature_c()` uses VDDA estimated from VREFINT
(`1.21 V × 4095 / vref_raw`) and the datasheet-typical transfer
`T = 25 + (0.76 V − Vsense) / 2.5 mV/°C`. The operator offset is stored in
`AppConfig.temp_offset_c` and exposed through Tools → Temperature offset.

The die sensor is uncalibrated; the offset is for aligning it with a reference
thermometer, not a substitute for a calibrated sensor.

### D3. Console as a splitter, panels as docks

The console moved from a bottom dock to a vertical splitter inside the central
widget. Qt splits a bottom dock around side docks, which duplicated the title
bar; a splitter gives one full-width pane and a draggable boundary. The View
menu still offers a Console toggle that shows/hides the pane.

Channels and Values remain docks; their `toggleViewAction()` entries in the View
menu make closing with `[x]` reversible.

### D4. One-column value panel and dark trend

The value panel is one column of compact rows (9 pt name, 10 pt value), capped at
280 px; this returns roughly 20% of the width to the trend. The trend uses a
near-black background with a high-contrast 17-colour palette and 1.5 px traces,
because thin warm colours are hard to see on white.

## Risks / Trade-offs

- [Aliases confuse two captures] -> CSV/meta keep canonical names; aliases are
  documented as display-only.
- [Die sensor is inaccurate] -> offset is operator-controlled, with the caveat
  documented; no pretence of calibration.
- [Saved window state references a missing dock] -> `View` always offers the
  actions; Qt restores the layout on start.
