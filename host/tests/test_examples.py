"""The examples/quickstart scripts run against the simulator."""
from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from stm32daq.sim import Simulator

REPO_ROOT = Path(__file__).resolve().parents[2]
HOST_DIR = REPO_ROOT / "host"
DEMO = REPO_ROOT / "examples" / "quickstart" / "demo.py"
RAW_UDP = REPO_ROOT / "examples" / "quickstart" / "raw_udp.py"


def run_example(script: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(HOST_DIR), env["PYTHONPATH"]] if env.get("PYTHONPATH") else [str(HOST_DIR)]
    )
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_quickstart_demo_with_simulator(tmp_path: Path) -> None:
    result = run_example(DEMO, "--seconds", "0.6", "--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    assert "using built-in simulator" in result.stdout
    assert "proto=6" in result.stdout
    assert "capture folder:" in result.stdout
    assert "tick" in result.stdout

    folders = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(folders) == 1
    folder = folders[0]
    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))
    assert header[:5] == ["time_s", "sequence", "frame", "tick", "A0"]
    assert header[-1] == "DIO"
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert meta["clock"]["role"] == "standalone"
    assert meta["dio"]["bits"] == 16
    assert "quickstart marker" in (folder / "events.log").read_text(encoding="utf-8")


def test_raw_udp_example_with_simulator() -> None:
    sim = Simulator(control_port=0).start()
    try:
        result = run_example(
            RAW_UDP,
            "--board", "127.0.0.1",
            "--control-port", str(sim.control_port),
        )
    finally:
        sim.stop()
    assert result.returncode == 0, result.stderr
    assert "packet: v6" in result.stdout
    assert "role=standalone" in result.stdout
    assert "tick" in result.stdout
    assert "DIO   :" in result.stdout
