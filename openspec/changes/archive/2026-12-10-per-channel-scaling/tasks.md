# Tasks

## 1. Configuration model

- [x] 1.1 Add `channel_formats`, `channel_visible` and `splitter_sizes` to `AppConfig`; verify a save/load round-trip test covers all three

## 2. Conversion

- [x] 2.1 Add a `ChannelFormat` helper in `units.py` with the linear conversion and defaults from `HELLO`; verify unit tests cover default, custom scale/offset and decimals

- [x] 2.2 Apply formats to the channel list and numeric panel; verify a GUI test shows a converted value and unit for a configured channel

## 3. Editor

- [x] 3.1 Add Tools → Channel scaling with a per-channel table, default buttons and OK/Cancel; verify the dialog applies a value and persists it

## 4. Visibility

- [x] 4.1 Persist checkbox changes and add View → Show all channels; verify a test hides a channel, reloads the window and restores it, then shows all again

## 5. Console size

- [x] 5.1 Save and restore the splitter sizes on close/start; verify a test resizes the splitter, recreates the window and checks the size

## 6. Documentation and bench

- [x] 6.1 Document the conversion table, visibility reset and console divider in `docs/HOST_APP.md`, and regenerate the screenshot

- [x] 6.2 Bench check: A2 mapped as 4-20 mA (scale 16/4095, offset 4) tracked the PA4 ramp 4.24-19.80 mA exactly (raw 61-4043; the DAC buffer cannot reach the rails)

## Workflow follow-up

- Archive the change after the bench check.
