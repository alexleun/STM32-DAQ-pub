# Proposal

## Why

Every channel currently displays with the same nominal scale (`811 uV/count`,
0-3.3 V). A real bench setup rarely works that way: a 4-20 mA sensor through a
shunt, a pressure transducer with a 0.5-4.5 V output, or a divider all need their
own conversion. The operator also cannot keep unused channels hidden across
sessions, and the console divider is not obviously adjustable.

## What Changes

- Add a **per-channel conversion** (scale, offset, unit, decimals) applied to the
  channel list and the numeric panel. Defaults come from `HELLO`. The trend stays
  in ADC counts because channels may carry different units.
- Persist **channel visibility**: unchecked channels stay hidden on the next
  connection; a menu action restores every channel to visible.
- Make the **console divider** draggable with its height saved, and keep the
  View toggle for collapsing it.
- Keep all of this display-only: CSV and `meta.json` remain raw counts with
  canonical channel names.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `daq-host-app`: adds per-channel display conversion, persistent channel
  visibility with a reset, and a resizable/collapsible console.

## Impact

- `host/stm32daq/gui/config.py` (formats, visibility, splitter size)
- `host/stm32daq/gui/{channels,numeric,main_window}.py`
- `host/stm32daq/units.py` (conversion helper)
- `host/tests`, `docs/HOST_APP.md`, screenshot
- No firmware, protocol or capture-format change.
