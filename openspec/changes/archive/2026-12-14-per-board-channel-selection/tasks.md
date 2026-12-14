# Tasks

## 1. Capture core

- [x] 1.1 Added the per-board `board_channels` config and resolve each board's view/log maps (with the legacy `channel_visible` fallback, migrated once into an explicit per-board entry); the config round-trip test covers it
- [x] 1.2 Added `channels` to `Session.start` and a selected-index mask to `CsvSink`; the session test verifies `time_s, sequence, frame, A0, A2`, exactly two channel values per row, `csv.indices == [0, 2]`, and `logged` flags on all 17 descriptors
- [x] 1.3 An empty or unknown selection is refused before the folder is created (`select at least one channel to log` / `unknown channel`), and `channels=None` stays the all-channel default; both covered by tests

## 2. Window

- [x] 2.1 Added View and Log checkbox columns to `ChannelPanel` with independent signals; the active board's maps are applied on every tab switch, offscreen tests cover the columns
- [x] 2.2 `start_recording` passes the active board's log names, both selections persist per board, and **Show all channels** affects only the active board; the two-simulator test records different sets and checks both CSV headers
- [x] 2.3 Updated `docs/HOST_APP.md` and regenerated the screenshot; the image shows the View and Log columns with full channel names

## 3. CLI and docs

- [x] 3.1 Added `daq capture --channels`; the simulator test writes `time_s, sequence, frame, A0, A2`
- [x] 3.2 Documented the subset CSV, metadata flags, per-board selection and CLI option; checked against the simulator and the board

## 4. Bench verification

- [x] 4.1 `.50` logged all 17 channels and `.51` logged only A2/A3; the two independent folders had the expected headers and `meta.json` flagged A2/A3 only on `.51`
- [x] 4.2 Stopping `.50` left `.51` recording (elapsed time grew); closing and reopening the window restored `.51`'s hidden A1 and A2/A3-only log set, and `.50`'s hidden A0

## Workflow follow-up

- Archive the change and sync the public repository.
