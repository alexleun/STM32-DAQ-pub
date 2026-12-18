# DAQ board fleet

Two NUCLEO-F746ZG boards are on the isolated `192.168.1.0/24` LAN. The bench
host is `192.168.1.106/24` (wired NIC, static; Wi-Fi stays DHCP). Any other free
host address in `192.168.1.0/24`, such as `192.168.1.102`, also works.

| Label | Board IP | ST-LINK SN | COM | MBED drive | MAC (UID-derived) |
|---|---|---|---|---|---|
| **DAQ-01** | `192.168.1.50` | `<SN>` | `COM4` | `E:` | `02-xx-xx-xx-xx-xx` |
| **DAQ-02** | `192.168.1.51` | `<SN>` | `COM5` | `F:` | `02-xx-xx-xx-xx-xx` |

## Flashing a specific board

Build the firmware for the board's address, then select the probe by ST-LINK
serial number:

```bat
build.cmd -BoardIp 192.168.1.50
flash.cmd -StlinkSn <SN>

build.cmd -BoardIp 192.168.1.51
flash.cmd -StlinkSn <SN>
```

`flash.cmd -BoardIp 192.168.1.51 -StlinkSn <SN>` rebuilds and flashes in one
step. The MBED fallback needs the matching drive:

```bat
flash.cmd -BoardIp 192.168.1.51 -MbedOnly -Drive F:
```

## Monitoring

With two VCPs connected, auto-detection is ambiguous; pass the port explicitly:

```bat
monitor.cmd -Port COM4 -Seconds 10
monitor.cmd -Port COM5 -Seconds 10
```

`probe.cmd` lists both ST-LINK probes, COM ports, and MBED drives.

## Shared clock wiring

The two boards are wired CLK-to-CLK, SYNC-to-SYNC and GND-to-GND:

| Signal | Pin | Header | Direction |
|---|---|---|---|
| CLK | PA0 | Morpho, labelled `PA0` | master drives, slave listens |
| SYNC | PF14 | Arduino digital D4 (CN8) | master drives, slave listens |
| GND | adjacent GND | CN8 or Morpho GND | common |

All three wires are required. Without a common ground the slave sees noise and
can fault or trigger randomly. With the wires in place:

```text
SYNC ROLE master     # on DAQ-01
SYNC ROLE slave      # on DAQ-02
SYNC ARM             # after both are running
SYNC STATUS          # role/tick/latched/epoch per board
```

The host window does the same with **Clock → Master/Slave** and **Clock → Arm
sync**. The master keeps its own TIM2 trigger and drives a 10 kHz square wave on
PA0 from the same timer event; the slave triggers from the rising edge and no
longer starts TIM2. `RATE` on the master moves both the sample rate and the CLK
frequency; a slave refuses `RATE` and takes only `SYNC RATE <hz>` as a label.

Arming is one `SYNC` pulse from the master. Every board latches its own trigger
count at that edge and the host computes `offset = master_tick - slave_tick`.
The counters are never reset, so a missed pulse only fails that arm and a later
arm recovers.

Accuracy target: the residual sample-instant skew between boards is at most
5 µs, set by the difference between the master's timer-ISR latency and the
slave's EXTI latency. Measure it with PA4 fed into A2 on both boards (see
`tools/adc_skew.py`) and record the result here.

Bench measurement (2026-12-16): the master's PA4 drove a 100 Hz triangle into
both boards' A2, both boards were armed, and the aligned ticks were compared
over ten seconds. The slave sampled **3.8 µs earlier** than the master
(two runs: mean -3.86 and -3.80 µs over ~100k samples each; per-sample spread
is analog noise on the jumper wires, not jitter). That is inside the 5 µs
target. The sign matches the path: the master's TIM2 ISR is queued behind its
own EXTI0 handler, while the slave starts the sequence directly from EXTI0.

A slave that loses the CLK wire reports `FAULT: SYNC CLOCK`, stops streaming and
blinks all three LEDs. Reconnect the wire and reset the board to recover; a
standalone or master board is unaffected by the bus.

The SYNC pulse is 5 ms wide regardless of the trigger rate. Its rising edge is
on the armed trigger, which is what marks the common sample instant.

## Capturing

```bat
python tools\udp_receiver.py --board 192.168.1.50 --seconds 5
python tools\udp_receiver.py --board 192.168.1.51 --seconds 5
```

The receiver binds UDP 5001 by default. To capture both boards on one host at
the same time, give each its own port; the host application does this
automatically:

```bat
python tools\udp_receiver.py --board 192.168.1.50 --data-port 5001 --seconds 5
python tools\udp_receiver.py --board 192.168.1.51 --data-port 5002 --seconds 5
```

## MAC addresses

The MAC is built at runtime as `02` plus five bytes from the MCU's unique 96-bit
UID (locally administered, unicast). Do not hard-code one MAC for a fleet; two
boards sharing a MAC on the same LAN break ARP. If a board is replaced, its MAC
changes and the host ARP entry updates on the next exchange.
