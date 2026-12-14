from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from support import make_block, make_device

from stm32daq.client import ClientStats
from stm32daq.session import Session, SessionError


class StubClient:
    board = "127.0.0.1"
    control_port = 5000
    device = make_device()

    def __init__(self) -> None:
        self.callbacks = []

    def subscribe(self, callback) -> None:
        self.callbacks.append(callback)

    def unsubscribe(self, callback) -> None:
        self.callbacks.remove(callback)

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


def test_anchor_and_relative_time(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    session.start(run_name="anchor")

    session.ingest(make_block(sequence=10, timestamp_ms=5000))
    session.ingest(make_block(sequence=11, timestamp_ms=5500))

    assert session.time_s(5500) == 0.5
    assert session.elapsed_s == 0.5
    session.stop()


def test_double_start_is_refused(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    session.start()
    with pytest.raises(SessionError, match="already recording"):
        session.start()
    session.stop()


def test_stop_without_start_is_refused(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    with pytest.raises(SessionError, match="not recording"):
        session.stop()


def test_marker_and_gap_are_logged(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(run_name="events")

    session.ingest(make_block(sequence=100, timestamp_ms=1000))
    session.ingest(make_block(sequence=103, timestamp_ms=1012))  # two packets missing
    session.mark("valve opened")
    session.stop()

    events = (folder / "events.log").read_text(encoding="utf-8")
    assert "sequence gap 2 packets" in events
    assert "mark valve opened" in events


def test_metadata_records_channels_and_counts(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(run_name="meta", operator="alex", note="bench")

    session.ingest(make_block(sequence=1, timestamp_ms=1000))
    session.stop()

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "complete"
    assert meta["run"] == {"name": "meta", "operator": "alex", "note": "bench"}
    assert meta["t0_board_ms"] == 1000
    assert meta["counts"]["blocks"] == 1
    assert meta["csv"]["columns"][3] == "A0"
    assert len(meta["channels"]) == 17


def test_selected_channels_write_a_subset(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    folder = session.start(channels=["A0", "A2"])
    session.ingest(make_block(sequence=1, timestamp_ms=1000))
    session.stop()

    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["time_s", "sequence", "frame", "A0", "A2"]
    assert len(rows) == 41
    assert all(len(row) == 5 for row in rows[1:])

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["csv"]["indices"] == [0, 2]
    logged = [channel["name"] for channel in meta["channels"] if channel["logged"]]
    assert logged == ["A0", "A2"]
    assert len(meta["channels"]) == 17


def test_empty_or_unknown_selection_is_refused(tmp_path: Path) -> None:
    session = Session(StubClient(), capture_root=tmp_path, flush_interval=0.0)
    with pytest.raises(SessionError, match="at least one channel"):
        session.start(channels=[])
    with pytest.raises(SessionError, match="unknown channel"):
        session.start(channels=["A99"])
    assert not session.recording
    assert list(tmp_path.iterdir()) == []
