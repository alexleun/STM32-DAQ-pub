from __future__ import annotations

import csv
import json
import time

from stm32daq.client import DaqClient
from stm32daq.session import Session
from stm32daq.sim import Simulator


def wait_until(predicate, seconds: float = 3.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_client_decodes_v6_dio_and_simulator_pin_state() -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5340)
    blocks = []
    try:
        info = client.connect()
        assert info.proto == 6
        assert info.dio_bits == 16
        # DIO0 output high and DIO8 externally high; the simulator models both.
        client.dio_dir(0x0001)
        client.dio_out(0x0001)
        sim.set_dio_inputs(0x0100, 0x0100)
        client.subscribe(blocks.append)
        client.start()
        assert wait_until(lambda: len(blocks) >= 2)
        client.stop()
        block = blocks[0]
        assert block.dio is not None
        assert len(block.dio) == block.frames == 40
        for word in block.dio:
            assert word & 0x0101 == 0x0101
        assert client.snapshot().invalid == 0
    finally:
        client.close()
        sim.stop()


def test_client_legacy_v5_block_has_no_dio() -> None:
    sim = Simulator(control_port=0, protocol_version=5).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5341)
    blocks = []
    try:
        info = client.connect()
        assert info.proto == 5
        assert info.dio_bits == 0
        client.subscribe(blocks.append)
        client.start()
        assert wait_until(lambda: len(blocks) >= 1)
        client.stop()
        assert blocks[0].dio is None
        assert blocks[0].sync_tick is not None
    finally:
        client.close()
        sim.stop()


def test_v6_recording_writes_dio_column_and_metadata(tmp_path) -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5342)
    try:
        client.connect()
        sim.set_dio_inputs(0x0005, 0x0005)
        client.start()
        session = Session(client, capture_root=tmp_path, flush_interval=0.0)
        folder = session.start(channels=["A0"])
        assert wait_until(lambda: session.elapsed_s > 0.0)
        time.sleep(0.2)
        session.stop()

        with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "DIO"]
        assert len(rows) > 1
        dio_values = [row[-1] for row in rows[1:]]
        assert all(value == "0005" for value in dio_values)

        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["board"]["proto"] == 6
        assert meta["csv"]["columns"] == ["time_s", "sequence", "frame", "tick", "A0", "DIO"]
        assert meta["dio"] == {
            "bits": 16,
            "pins": "PE0-PE15",
            "column": "DIO",
            "encoding": "hex4",
        }
    finally:
        client.close()
        sim.stop()


def test_v5_recording_keeps_legacy_format(tmp_path) -> None:
    sim = Simulator(control_port=0, protocol_version=5).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5343)
    try:
        client.connect()
        client.start()
        session = Session(client, capture_root=tmp_path, flush_interval=0.0)
        folder = session.start(channels=["A0"])
        assert wait_until(lambda: session.elapsed_s > 0.0)
        time.sleep(0.1)
        session.stop()

        with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle))
        assert header == ["time_s", "sequence", "frame", "tick", "A0"]
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert "dio" not in meta
    finally:
        client.close()
        sim.stop()
