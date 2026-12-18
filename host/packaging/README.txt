STM32-DAQ host application @VERSION@
================================

This folder contains:

  STM32-DAQ.exe    window (channel list, trend, values, console)
  daq.exe          command line (info/check/monitor/capture/rate)

Quick start
-----------

1. Connect the board directly with one Ethernet cable.
2. Set the wired adapter to any free address in 192.168.1.0/24, for example
   192.168.1.106 / 255.255.255.0 (or 192.168.1.102 / 255.255.255.0).
3. Run STM32-DAQ.exe, type the board address (default 192.168.1.50), Connect.
4. If no data arrives, open Scan > Network check: it shows the firewall command
   and the adapter state. On Windows venvs the rule must target the base
   python.exe (the dialog generates the correct path).

No board at hand? Press "Demo" in the window: a loopback simulator starts.

Recordings are written to Documents\STM32-DAQ\captures as a folder with
data.csv, meta.json and events.log. Keep meta.json with the CSV: it carries the
channel names, units, firmware and time anchor.

The full manual is docs\HOST_APP.md in this folder; network troubleshooting is
docs\NETWORK_TROUBLESHOOTING.md and GUI performance notes are
docs\GUI_PERFORMANCE.md.
