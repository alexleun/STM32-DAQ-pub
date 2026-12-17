#!/usr/bin/env python3
"""STM32-DAQ quickstart demo.

Runs with no hardware (an in-process simulator) or against a real board:

    python examples/quickstart/demo.py
    python examples/quickstart/demo.py --board 192.168.1.50

The script connects, prints the HELLO identity, streams for a few seconds,
prints per-channel statistics, records a CSV + meta.json session and shows the
shared-clock fields carried by the v5 packets.
"""
from __future__ import annotations

import argparse
import csv
import json
import socket
import sys
import tempfile
import time
from pathlib import Path

try:
    from stm32daq.client import DaqClient, DaqError
    from stm32daq.session import Session
    from stm32daq.sim import Simulator
except ModuleNotFoundError:  # running straight from a clone without pip install
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "host"))
    from stm32daq.client import DaqClient, DaqError
    from stm32daq.session import Session
    from stm32daq.sim import Simulator


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("", 0))
        return sock.getsockname()[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", help="real board IPv4; omit to use the built-in simulator")
    parser.add_argument("--control-port", type=int, default=5000)
    parser.add_argument(
        "--data-port", type=int, default=0, help="local UDP data port (0 = pick a free one)"
    )
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument(
        "--out", default=str(Path(tempfile.gettempdir()) / "stm32daq-quickstart")
    )
    args = parser.parse_args()

    simulator = None
    if args.board:
        host = args.board
        control_port = args.control_port
        print(f"using board {host}:{control_port}")
    else:
        simulator = Simulator(host="127.0.0.1", control_port=0, board_name="demo-sim").start()
        host = "127.0.0.1"
        control_port = simulator.control_port
        print(f"using built-in simulator {host}:{control_port} (no hardware)")

    data_port = args.data_port or free_udp_port()
    client = DaqClient(host, control_port=control_port, data_port=data_port)
    session: Session | None = None
    try:
        # 1. HELLO: identity, channel list and the current clock role.
        info = client.connect()
        print()
        print("-- HELLO --")
        print(f"board    : {info.name} fw={info.firmware} proto={info.proto}")
        print(f"address  : {info.board}  clock={info.clock_role}")
        print(f"stream   : {info.channels} channels x {info.frames} frames at {info.rate_hz} Hz")
        print(f"names    : {', '.join(info.names)}")

        # 2. Subscribe before starting the stream; every SampleBlock has values,
        #    sync_tick and role.
        blocks = []
        client.subscribe(blocks.append)

        # 3. Record the session: data.csv + meta.json + events.log.
        session = Session(client, capture_root=args.out)
        folder = session.start(
            run_name="quickstart", operator="demo", note="examples/quickstart/demo.py"
        )
        print(f"recording: {folder}")

        # 4. START asks the board to stream 40-frame blocks to our data port.
        print(f"stream   : {client.start()} -> local udp/{data_port}")

        started = time.monotonic()
        while time.monotonic() - started < args.seconds:
            time.sleep(0.05)

        # 5. A marker is written to events.log with the capture-relative time.
        session.mark("quickstart marker")
        summary = session.stop()
        session = None
        client.stop()

        # 6. Summarise what arrived.
        frames = sum(block.frames for block in blocks)
        print()
        print(f"-- stream: {len(blocks)} blocks, {frames} frames --")
        if blocks:
            for name in ("A0", "A1", "A2", "VREF", "TEMP"):
                if name not in info.names:
                    continue
                index = info.names.index(name)
                column = [frame[index] for block in blocks for frame in block.values]
                print(
                    f"{name:>5}: min={min(column):4d} avg={sum(column) / len(column):7.1f} "
                    f"max={max(column):4d}"
                )
            first, last = blocks[0], blocks[-1]
            print(f"first frame: {first.values[0][:6]} ...")
            if last.sync_tick is not None:
                print(
                    f"tick       : block 0 ends at {first.sync_tick}, last block at "
                    f"{last.sync_tick} (role={last.role})"
                )
            else:
                print("tick       : not available (protocol before v5)")
            if last.dio is not None:
                print(f"dio        : first block 0x{first.dio[0]:04x}, last block 0x{last.dio[-1]:04x}")

        counts = summary.get("counts", {})
        print(
            f"recorded: blocks={counts.get('blocks', 0)} frames={counts.get('frames', 0)} "
            f"invalid={counts.get('invalid_packets', 0)} lost={counts.get('lost_packets', 0)}"
        )

        with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle))
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        print(f"csv header : {', '.join(header)}")
        print(f"clock meta : {meta['clock']}")
        print(f"events     : {(folder / 'events.log').read_text(encoding='utf-8').strip()}")
        print()
        print(f"capture folder: {folder}")
        return 0
    except DaqError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        if session is not None and session.recording:
            session.stop()
        client.close()
        if simulator is not None:
            simulator.stop()


if __name__ == "__main__":
    raise SystemExit(main())
