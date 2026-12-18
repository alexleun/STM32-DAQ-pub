from __future__ import annotations

import csv
import socket
from pathlib import Path

import pytest

from stm32daq import __version__, cli, protocol as p
from stm32daq.sim import Simulator


@pytest.fixture()
def sim():
    simulator = Simulator(control_port=0).start()
    try:
        yield simulator
    finally:
        simulator.stop()


def base_args(sim: Simulator) -> list[str]:
    return ["--board", "127.0.0.1", "--port", str(sim.control_port)]


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert f"daq {__version__}" in capsys.readouterr().out


def test_info(sim: Simulator, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["info", *base_args(sim)]) == 0
    out = capsys.readouterr().out
    assert "channels=17" in out
    assert "A14" in out
    assert "rate=10000" in out
    assert "stream=" in out
    assert "tx=" in out
    assert "port=" in out


def test_check(sim: Simulator, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["check", *base_args(sim), "--seconds", "0.5"]) == 0
    out = capsys.readouterr().out
    assert "channels 17" in out
    assert "invalid 0" in out
    assert "VDDA estimate" in out


def test_rate(sim: Simulator, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["rate", *base_args(sim), "--hz", "5000"]) == 0
    assert "OK RATE 5000" in capsys.readouterr().out


def test_sig(sim: Simulator, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["sig", *base_args(sim), "wave", "triangle"]) == 0
    assert "wave=triangle" in capsys.readouterr().out
    assert cli.main(["sig", *base_args(sim)]) == 0
    assert "SIG state=off" in capsys.readouterr().out
    assert cli.main(["sig", *base_args(sim), "freq", "0.5"]) == 1


def test_dio(sim: Simulator, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["dio", *base_args(sim)]) == 0
    assert "DIO dir=0000 out=0000 in=0000 pull=down" in capsys.readouterr().out
    assert cli.main(["dio", *base_args(sim), "dir", "0001"]) == 0
    assert "OK DIO dir=0001" in capsys.readouterr().out
    assert cli.main(["dio", *base_args(sim), "out", "0001"]) == 0
    assert "out=0001 in=0001" in capsys.readouterr().out
    assert cli.main(["dio", *base_args(sim), "read"]) == 0
    assert "DIO in=0001" in capsys.readouterr().out
    assert cli.main(["dio", *base_args(sim), "out", "10000"]) == 1
    assert "ERR DIO" in capsys.readouterr().err


def test_capture_channels(sim: Simulator, tmp_path: Path) -> None:
    code = cli.main(
        [
            "capture",
            *base_args(sim),
            "--seconds",
            "0.5",
            "--out",
            str(tmp_path),
            "--channels",
            "A0,A2",
        ]
    )
    assert code == 0
    folder = next(path for path in tmp_path.iterdir() if path.is_dir())
    with open(folder / "data.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["time_s", "sequence", "frame", "tick", "A0", "A2", "DIO"]
    assert len(rows) > 1


def test_capture_writes_session(
    sim: Simulator, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(
        [
            "capture",
            *base_args(sim),
            "--seconds",
            "1",
            "--out",
            str(tmp_path),
            "--run-name",
            "cli-test",
        ]
    )
    assert code == 0
    folders = [path for path in tmp_path.iterdir() if path.is_dir()]
    assert len(folders) == 1
    assert (folders[0] / "data.csv").exists()
    assert (folders[0] / "meta.json").exists()
    out = capsys.readouterr().out
    assert "blocks" in out


def test_capture_without_board_fails(
    sim: Simulator, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = cli.main(
        ["capture", "--board", "127.0.0.1", "--port", "1", "--seconds", "1", "--out", str(tmp_path)]
    )
    assert code == 1
    assert "ERR" in capsys.readouterr().err


def test_ui_reports_missing_gui(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    def missing() -> None:
        raise ImportError("PySide6 not installed")

    monkeypatch.setattr(cli, "_load_gui", missing)
    assert cli.main(["ui"]) == 2
    assert "GUI not installed" in capsys.readouterr().err


def test_parse_matches_receiver_header(sim: Simulator) -> None:
    """The CLI's protocol module and the board agree on the header layout."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(2.0)
        sock.sendto(p.encode_command("HELLO"), ("127.0.0.1", sim.control_port))
        reply = sock.recvfrom(4096)[0].decode()
    info = p.parse_hello(reply)
    assert info.channels == 17
