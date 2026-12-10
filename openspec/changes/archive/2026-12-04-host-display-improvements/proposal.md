# Proposal

## Why

The first beta window exposed four operator problems during bench testing: the
value panel crowded out the trend, channels could not be labelled for a specific
test, closing a panel removed it until restart, and the internal temperature was
shown as a raw count. These are display-level fixes that make the window usable
for real bench work without changing the data format.

## What Changes

- Allow a persistent **display label** per channel (double-click in the channel
  list), applied to the list, the numeric panel and the trend legend. Captured
  CSV and `meta.json` keep the canonical `A0…A14` names.
- Show the internal temperature channel in **degrees Celsius**, derived from the
  raw count and the VREFINT-ratiometric VDDA, with a persisted operator offset
  (Tools → Temperature offset) for fine trimming against a reference thermometer.
- Make closed panels **restorable**: a View menu toggles the channel list, the
  value panel and the console. The console becomes a splitter pane so it spans
  the full width without duplicating its title bar.
- Tighten the layout: one-column value panel with smaller fonts; wider trend.
- Dark, high-contrast trend background and palette for long bench sessions.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: adds channel display labels, temperature engineering units
  with an operator offset, and restorable panels.

## Impact

- `host/stm32daq/gui/{main_window,trend,channels,numeric,config}.py`,
  new `host/stm32daq/units.py`
- `host/tests` (units, aliases, panel restore, temperature)
- `docs/HOST_APP.md` and the window screenshot
- No change to the UDP protocol, capture format or firmware.
