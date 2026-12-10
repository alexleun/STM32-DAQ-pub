# Tasks

## 1. Display labels

- [x] 1.1 Add `channel_names` to the app config, a double-click rename in the channel list, and apply the alias to the list, numeric panel and trend legend; verify `test_channel_alias_applies_to_all_views` and the config round-trip test pass

## 2. Temperature

- [x] 2.1 Add `units.py` with the VREF-ratiometric VDDA estimate and the sensor transfer function; verify `test_units.py` covers VDDA, a plausible room value and the offset

- [x] 2.2 Show TEMP in °C in the numeric panel, channel list and status bar, and add Tools → Temperature offset backed by `temp_offset_c`; verify the demo GUI test sees a `°C` readout

## 3. Panels and layout

- [x] 3.1 Add a View menu that restores the Channels and Values docks and toggles the console, and move the console into a vertical splitter; verify `test_sidebar_can_be_restored_after_closing` passes

- [x] 3.2 Make the value panel one column with compact fonts and cap its width, then verify the trend occupies the remaining width in the regenerated screenshot

## 4. Documentation

- [x] 4.1 Document labels, the View menu and the temperature offset in `docs/HOST_APP.md`; verify the screenshot and the described controls match the running window

## Workflow follow-up

- Archive the change after validation.
