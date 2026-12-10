# DAQ board fleet

Two NUCLEO-F746ZG boards are on the isolated `192.168.1.0/24` LAN. The host is
`192.168.1.106/24` (wired NIC, static; Wi-Fi stays DHCP).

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
