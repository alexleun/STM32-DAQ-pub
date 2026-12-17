STM32-DAQ host application @VERSION@
================================

This folder contains:

  STM32-DAQ.exe    window (channel list, trend, values, console)
  daq.exe          command line (info/check/monitor/capture/rate)

Quick start
-----------

1. Connect the board directly with one Ethernet cable.
2. Set the wired adapter to 192.168.1.106 / 255.255.255.0.
3. Run STM32-DAQ.exe, type the board address (default 192.168.1.50), Connect.
4. If no data arrives, open Scan > Network check: it shows the firewall command
   and the adapter state.

No board at hand? Press "Demo" in the window: a loopback simulator starts.

Recordings are written to Documents\STM32-DAQ\captures as a folder with
data.csv, meta.json and events.log. Keep meta.json with the CSV: it carries the
channel names, units, firmware and time anchor.

The full manual is docs\HOST_APP.md in this folder.
