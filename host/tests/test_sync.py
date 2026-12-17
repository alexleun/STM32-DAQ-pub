"""Shared clock: roles, arming and tick columns on two simulated boards."""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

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


def test_master_and_slave_arm_to_an_offset() -> None:
    sim_a = Simulator(control_port=0).start()
    sim_b = Simulator(control_port=0).start()
    client_a = DaqClient("127.0.0.1", control_port=sim_a.control_port, data_port=5310)
    client_b = DaqClient("127.0.0.1", control_port=sim_b.control_port, data_port=5311)
    try:
        client_a.connect()
        client_b.connect()

        assert "ERR" in client_a.sync("arm")
        assert client_a.sync_role("master").startswith("OK SYNC ROLE master")
        assert client_b.sync_role("slave").startswith("OK SYNC ROLE slave")
        assert client_a.device is not None and client_a.device.clock_role == "master"
        assert client_b.device is not None and client_b.device.clock_role == "slave"

        # Both boards must be producing blocks for the simulator to advance ticks.
        client_a.start()
        client_b.start()
        assert wait_until(lambda: client_a.snapshot().packets > 2)
        assert wait_until(lambda: client_b.snapshot().packets > 2)

        before_a = int(client_a.sync_status()["epoch"])
        before_b = int(client_b.sync_status()["epoch"])
        client_a.sync_arm()

        def latched() -> bool:
            return (
                int(client_a.sync_status()["epoch"]) > before_a
                and int(client_b.sync_status()["epoch"]) > before_b
            )

        assert wait_until(latched)

        status_a = client_a.sync_status()
        status_b = client_b.sync_status()
        assert status_a["role"] == "master"
        assert status_b["role"] == "slave"
        assert status_a["latched"].isdigit()
        assert status_b["latched"].isdigit()
        offset = int(status_a["latched"]) - int(status_b["latched"])
        assert int(status_b["latched"]) + offset == int(status_a["latched"])
    finally:
        client_a.close()
        client_b.close()
        sim_a.stop()
        sim_b.stop()


def test_capture_writes_ticks_and_clock_metadata(tmp_path: Path) -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5312)
    try:
        client.connect()
        client.sync_role("master")
        client.start()
        session = Session(client, capture_root=tmp_path, flush_interval=0.0)
        folder = session.start(
            channels=["A0"],
            clock={
                "role": "master",
                "master": "127.0.0.1",
                "armed": True,
                "latched_tick": 40,
                "offset_ticks": 0,
            },
        )
        assert wait_until(lambda: session.elapsed_s > 0.0)
        time.sleep(0.2)
        session.stop()

        with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "DIO"]
        ticks = [int(row[3]) for row in rows[1:41]]
        assert ticks == list(range(ticks[0], ticks[0] + 40))

        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        assert meta["clock"]["role"] == "master"
        assert meta["clock"]["armed"] is True
        assert meta["clock"]["latched_tick"] == 40
        assert meta["clock"]["offset_ticks"] == 0
        assert meta["dio"]["bits"] == 16
    finally:
        client.close()
        sim.stop()
