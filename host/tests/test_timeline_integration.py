from __future__ import annotations

import csv
import json
import time
from dataclasses import replace
from pathlib import Path

from support import make_block, make_device

from stm32daq.client import ClientStats, DaqClient
from stm32daq.session import Session
from stm32daq.sim import Simulator


def wait_until(predicate, seconds: float = 3.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class StubClient:
    board = "127.0.0.1"
    control_port = 5000
    device = replace(make_device(), proto=6)

    def subscribe(self, callback) -> None:
        pass

    def unsubscribe(self, callback) -> None:
        pass

    def snapshot(self) -> ClientStats:
        return ClientStats(
            packets=0,
            frames=0,
            invalid=0,
            lost=0,
            pps=0.0,
            rate_hz=10000,
            silent_s=0.0,
            link_up=True,
            board_tx=0,
            connected=True,
        )


def test_client_local_sync_gap_does_not_increase_lost() -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5360)
    blocks = []
    try:
        client.connect()
        client.subscribe(blocks.append)
        client.start()
        assert wait_until(lambda: len(blocks) >= 2)
        sim.inject_sync_gap(2)
        assert wait_until(lambda: client.snapshot().sync_gaps >= 1)
        client.stop()
        stats = client.snapshot()
        assert stats.sync_gaps == 1
        assert stats.missing_frames == 80
        assert stats.lost == 0
        assert stats.timeline_unknown == 0
    finally:
        client.close()
        sim.stop()


def test_client_network_drop_reports_lost_and_timeline_gap() -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5361)
    blocks = []
    try:
        client.connect()
        client.subscribe(blocks.append)
        client.start()
        assert wait_until(lambda: len(blocks) >= 2)
        sim.drop_next_packets(2)
        assert wait_until(lambda: client.snapshot().lost >= 2)
        assert wait_until(lambda: client.snapshot().sync_gaps >= 1)
        client.stop()
        stats = client.snapshot()
        assert stats.lost == 2
        assert stats.sync_gaps == 1
        assert stats.missing_frames == 80
    finally:
        client.close()
        sim.stop()


def test_client_start_stop_resets_timeline_baseline() -> None:
    sim = Simulator(control_port=0).start()
    client = DaqClient("127.0.0.1", control_port=sim.control_port, data_port=5362)
    blocks = []
    try:
        client.connect()
        client.subscribe(blocks.append)
        client.start()
        assert wait_until(lambda: len(blocks) >= 2)
        client.stop()
        time.sleep(0.1)
        client.start()
        assert wait_until(lambda: len(blocks) >= 4)
        client.stop()
        stats = client.snapshot()
        assert stats.sync_gaps == 0
        assert stats.missing_frames == 0
        assert stats.timeline_unknown == 0
    finally:
        client.close()
        sim.stop()


def test_session_logs_timeline_gap_without_changing_lost_or_csv(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(channels=["A0"])
    session.ingest(make_block(sequence=0, timestamp_ms=1000, sync_tick=40))
    session.ingest(make_block(sequence=1, timestamp_ms=1012, sync_tick=160))
    summary = session.stop()

    counts = summary["counts"]
    assert counts["lost_packets"] == 0
    assert counts["sync_gaps"] == 1
    assert counts["missing_frames"] == 80
    assert counts["timeline_unknown"] == 0
    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "sync_tick gap 80 frames at tick 160" in events
    assert "sequence gap" not in events

    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "DIO"]
    assert len(rows) == 1 + 2 * 40
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["counts"]["sync_gaps"] == 1
    assert meta["counts"]["missing_frames"] == 80


def test_session_logs_unknown_and_restart_discontinuities(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(channels=["A0"])
    session.ingest(make_block(sequence=0, timestamp_ms=1000, sync_tick=40))
    session.ingest(make_block(sequence=1, timestamp_ms=1000, sync_tick=160))
    session.ingest(make_block(sequence=2, timestamp_ms=5000, sync_tick=200))
    session.ingest(make_block(sequence=0, timestamp_ms=4, sync_tick=40))
    summary = session.stop()

    counts = summary["counts"]
    assert counts["sync_gaps"] == 0
    assert counts["missing_frames"] == 0
    assert counts["timeline_unknown"] == 1
    assert counts["timeline_restarts"] == 1
    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "unknown sync_tick discontinuity" in events
    assert "sync_tick restart" in events


def test_v4_session_has_no_timeline_events(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(channels=["A0"])
    session.ingest(make_block(sequence=0, timestamp_ms=1000))
    session.ingest(make_block(sequence=1, timestamp_ms=1010))
    summary = session.stop()
    counts = summary["counts"]
    assert counts["sync_gaps"] == 0
    assert counts["missing_frames"] == 0
    assert counts["timeline_unknown"] == 0
    assert counts["timeline_restarts"] == 0
    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "sync_tick" not in events
