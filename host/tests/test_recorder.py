from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from support import make_block, sample_meta

from stm32daq.recorder import CsvSink, RecorderError, check_free_space


def read_csv(folder: Path) -> list[list[str]]:
    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_csv_session_layout_and_counts(tmp_path: Path) -> None:
    sink = CsvSink(tmp_path, flush_interval=0.0)
    sink.open(sample_meta())
    sink.write(0.0, make_block(0))
    sink.write(0.004, make_block(1, timestamp_ms=1004))
    sink.event(0.5, "mark start")
    folder = sink.folder
    sink.close({"status": "complete", "counts": {"blocks": 2}})

    assert folder.parent == tmp_path
    assert (folder / "data.csv").exists()
    assert (folder / "meta.json").exists()
    assert (folder / "events.log").exists()

    rows = read_csv(folder)
    assert rows[0] == [
        "time_s", "sequence", "frame",
        "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
        "A9", "A10", "A11", "A12", "A13", "A14", "VREF", "TEMP",
    ]
    assert len(rows) == 1 + 80
    assert rows[1][0] == "0.0000"
    assert rows[1][1] == "0"
    assert rows[2][0] == "0.0001"  # 10 kHz step
    assert rows[41][1] == "1"

    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "complete"
    assert meta["counts"]["blocks"] == 2
    assert meta["channels"][16]["name"] == "TEMP"
    assert "mark start" in (folder / "events.log").read_text(encoding="utf-8")


def test_session_folder_collision(tmp_path: Path) -> None:
    first = CsvSink(tmp_path, flush_interval=0.0)
    first.open(sample_meta())
    first.write(0.0, make_block())
    first.close({"status": "complete"})
    second = CsvSink(tmp_path, flush_interval=0.0)
    second.open(sample_meta())
    second.close({"status": "complete"})

    assert first.folder != second.folder
    assert second.folder.name.endswith("_2")


def test_crash_leaves_parseable_csv(tmp_path: Path) -> None:
    tests_dir = Path(__file__).resolve().parent
    host_dir = tests_dir.parent
    script = f"""
import os, sys
sys.path.insert(0, {str(tests_dir)!r})
sys.path.insert(0, {str(host_dir)!r})
from pathlib import Path
from support import make_block, sample_meta
from stm32daq.recorder import CsvSink

sink = CsvSink(Path({str(tmp_path)!r}), flush_interval=0.0)
sink.open(sample_meta())
sink.write(0.0, make_block(0))
sink.write(0.004, make_block(1, timestamp_ms=1004))
os._exit(1)
"""
    script_path = tmp_path / "crash_writer.py"
    script_path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script_path)], capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 1, result.stderr

    folders = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(folders) == 1
    rows = read_csv(folders[0])
    assert len(rows) == 1 + 80
    meta = json.loads((folders[0] / "meta.json").read_text(encoding="utf-8"))
    assert meta["status"] == "recording"


def test_disk_space_guard(tmp_path: Path) -> None:
    with pytest.raises(RecorderError, match="free space"):
        check_free_space(tmp_path, minimum=10**15)
