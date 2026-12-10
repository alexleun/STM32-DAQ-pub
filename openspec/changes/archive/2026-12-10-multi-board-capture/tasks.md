# Tasks

## 1. Firmware

- [x] 1.1 Parse `START [<port>]` in `net_udp.c`, validate 1024-65535, store the destination port and name it in the reply; a single board streamed to 5001 and then to 5002 from two host sockets

- [x] 1.2 `docs/UDP_PROTOCOL.md` documents the optional port, `ERR PORT` and the `port=` field in `STATUS`; the examples were checked against the board

## 2. Simulator and tools

- [x] 2.1 `sim.py` accepts `START <port>` and `tools/udp_receiver.py` sends it; `test_two_boards_stream_to_two_ports` runs two simulated boards on 5001 and 5002

## 3. Host core

- [x] 3.1 `DaqClient.start()` requests its configured data port, keeps 5001 as the fallback for old firmware, and is verified against the simulator

- [x] 3.2 The window owns a board registry (`MainWindow.boards`) that allocates 5001..5010, connects several boards and keeps a `Session`, `Interpreter` and trend per board; `test_two_boards_record_independent_sessions` connects two simulators and records both

## 4. Window

- [x] 4.1 One tab per board with a device list, and the toolbar applies to the active board; `test_two_boards_get_tabs_and_stream_independently` switches tabs and sees both streams

- [x] 4.2 Each board has its own recording and status; `test_two_boards_record_independent_sessions` writes two independent folders and `test_disconnecting_one_board_leaves_the_other_running` keeps the other board streaming

## 5. Network guidance

- [x] 5.1 The firewall rule covers UDP 5001-5010 and the network dialog shows it; `test_commands_are_exact` checks the command text

## 6. Documentation

- [x] 6.1 `docs/HOST_APP.md` documents the two-board flash workflow (`flash.cmd -BoardIp`, `-StlinkSn` for probe selection), the tab bar, per-port capture and the 5001-5010 firewall range

## 7. Bench verification

- [x] 7.1 DAQ-01 `.50` and DAQ-02 `.51` streamed and recorded together for ten minutes: 150,044 / 150,059 blocks, 6,001,760 / 6,002,360 frames, **0 invalid and 0 lost** on both, 249.9 pps each, in two independent session folders

## Workflow follow-up

- Archive the change after the two-board bench check.
