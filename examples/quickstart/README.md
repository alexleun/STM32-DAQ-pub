# Quickstart demo

A small host-side Python demo for the STM32-DAQ. It runs with **no hardware**
(using the built-in simulator) or against a **real board**.

No extra dependencies are needed: the host package is standard-library only for
the CLI and API (see `host/pyproject.toml`). Either install it once:

```bat
python -m pip install -e host
```

or run the scripts straight from a clone (they add `host/` to `sys.path`).

## Run it

### Without hardware (simulator)

```bat
python examples\quickstart\demo.py
```

The script starts an in-process simulator, connects to it, records about two
seconds to a capture folder, and prints what it saw.

### Against a real board

```bat
python examples\quickstart\demo.py --board 192.168.1.50
```

The board streams to a free local UDP port chosen by the script, so it can run
while another capture tool is not using the same data port. Use
`--data-port 5001` to pin the port, `--seconds 5` to record longer, and
`--out D:\runs` to choose the capture folder (default: a folder under the
system temp directory).

### What the demo shows

1. `HELLO` - identity, channel names, rate and the current clock role.
2. Streaming - each received block (`SampleBlock`) has the 40 analog frames,
   its `sync_tick`, the board's `role` and, for protocol v6, the 40-frame
   `dio` tuple.
3. Recording - `Session` writes `data.csv` (with a `DIO` column for v6),
   `meta.json` and `events.log`; a marker is added to `events.log`.
4. Summary - per-channel min/avg/max, first frame counts, the tick range, DIO
   words if present, and the CSV header and `clock` metadata from the capture.

Example output (abridged, simulator):

```text
using built-in simulator 127.0.0.1:52341 (no hardware)

-- HELLO --
board    : demo-sim fw=sim-1.0 proto=6
address  : 127.0.0.1  clock=standalone
stream   : 17 channels x 40 frames at 10000 Hz
names    : A0, A1, ..., VREF, TEMP
recording: ...\stm32daq-quickstart\2026-12-16_151234_127.0.0.1
stream   : OK START 127.0.0.1:52342 -> local udp/52342

-- stream: 499 blocks, 19960 frames --
   A0: min= 846 avg= 2048.0 max= 3249
...
```

## Raw wire example

`raw_udp.py` talks to the UDP protocol directly, without the `stm32daq`
package: it sends `HELLO` and `START`, checks the magic and CRC-16, decodes the
v6 (or legacy v4/v5) header + DIO trailer and prints the first frame and DIO
words.

```bat
REM against a real board
python examples\quickstart\raw_udp.py --board 192.168.1.50

REM against a separate simulator process
start python -m stm32daq.sim --host 0.0.0.0 --port 5000
python examples\quickstart\raw_udp.py --board 127.0.0.1
```

## Next steps

- Programming guide: [../../docs/PROGRAMMING_GUIDE.md](../../docs/PROGRAMMING_GUIDE.md)
- Wire format: [../../docs/UDP_PROTOCOL.md](../../docs/UDP_PROTOCOL.md)
- Host application manual: [../../docs/HOST_APP.md](../../docs/HOST_APP.md)
