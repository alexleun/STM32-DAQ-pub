from __future__ import annotations

from pathlib import Path

from support import make_device

from stm32daq.client import ClientStats, DaqError
from stm32daq.interp import Interpreter
from stm32daq.session import Session


class StubClient:
    board = "127.0.0.1"
    control_port = 5000
    data_port = 5001
    device = make_device()

    def __init__(self) -> None:
        self.started = False
        self.rate = 10000
        self.hello_calls = 0
        self.callbacks = []
        self.sig_calls: list[str] = []
        self.dio_calls: list[str] = []

    def hello(self):
        self.hello_calls += 1
        return self.device

    def start(self) -> str:
        if self.started:
            return "OK START"
        self.started = True
        return "OK START 127.0.0.1:5001"

    def stop(self) -> str:
        self.started = False
        return "OK STOP"

    def set_rate(self, hz: int) -> str:
        if self.started:
            raise DaqError("ERR RATE BUSY")
        self.rate = hz
        return f"OK RATE {hz}"

    def sig(self, arguments: str = "") -> str:
        self.sig_calls.append(arguments)
        return "OK SIG state=off wave=sine freq=1000.000 amp=1241 offset=2048"

    def dio(self, arguments: str = "") -> str:
        self.dio_calls.append(arguments)
        if "10000" in arguments:
            raise DaqError("ERR DIO")
        if arguments in ("", "status"):
            return "DIO dir=0000 out=0000 in=0000 pull=down"
        return "OK DIO dir=0000 out=0000 in=0000 pull=down"

    def snapshot(self) -> ClientStats:
        return ClientStats(
            packets=10,
            frames=400,
            invalid=0,
            lost=0,
            pps=250.0,
            rate_hz=self.rate,
            silent_s=0.0,
            link_up=True,
            board_tx=10,
            connected=True,
        )

    def subscribe(self, callback) -> None:
        self.callbacks.append(callback)

    def unsubscribe(self, callback) -> None:
        self.callbacks.remove(callback)


def make_interpreter(tmp_path: Path, scheduled: list | None = None):
    client = StubClient()
    session = Session(client, capture_root=tmp_path, flush_interval=0.0)

    def schedule(seconds: float, callback) -> None:
        if scheduled is not None:
            scheduled.append((seconds, callback))

    return Interpreter(client, session, schedule=schedule), client, session


def test_help_lists_commands(tmp_path: Path) -> None:
    interp, _, _ = make_interpreter(tmp_path)
    assert "capture" in interp.execute("help")


def test_unknown_command(tmp_path: Path) -> None:
    interp, _, _ = make_interpreter(tmp_path)
    assert interp.execute("wat").startswith("ERR unknown")


def test_info_uses_device(tmp_path: Path) -> None:
    interp, client, _ = make_interpreter(tmp_path)
    text = interp.execute("info")
    assert "channels=17" in text
    assert "A14" in text
    assert client.hello_calls == 0  # cached discovery, no extra round trip


def test_rate_refused_while_streaming(tmp_path: Path) -> None:
    interp, client, _ = make_interpreter(tmp_path)
    assert interp.execute("stream start").startswith("OK START")
    assert "ERR RATE BUSY" in interp.execute("rate 5000")
    assert interp.execute("stream stop") == "OK STOP"
    assert interp.execute("rate 5000") == "OK RATE 5000"


def test_capture_start_stop_and_auto_stop(tmp_path: Path) -> None:
    scheduled: list = []
    interp, _, session = make_interpreter(tmp_path, scheduled)
    reply = interp.execute("capture 2")
    assert reply.startswith("OK capture")
    assert session.recording
    assert scheduled and scheduled[0][0] == 2.0

    scheduled[0][1]()
    assert not session.recording
    assert interp.execute("capture stop").startswith("ERR capture is not running")


def test_mark_requires_recording(tmp_path: Path) -> None:
    interp, _, _ = make_interpreter(tmp_path)
    assert interp.execute("mark hello").startswith("ERR not recording")


def test_status_mentions_stream_and_recording(tmp_path: Path) -> None:
    interp, _, _ = make_interpreter(tmp_path)
    text = interp.execute("status")
    assert "stream=off" in text
    assert "recording=off" in text
    assert "pps=" in text
    assert "gap=0" in text
    assert "lost=0" in text


def test_sig_forwards_arguments(tmp_path: Path) -> None:
    interp, client, _ = make_interpreter(tmp_path)
    reply = interp.execute("sig freq 500")
    assert reply.startswith("OK SIG")
    assert client.sig_calls == ["freq 500"]
    assert client.sig_calls != []
    assert "sig" in interp.execute("help")


def test_dio_forwards_arguments_and_errors(tmp_path: Path) -> None:
    interp, client, _ = make_interpreter(tmp_path)
    assert interp.execute("dio") == "DIO dir=0000 out=0000 in=0000 pull=down"
    assert interp.execute("dio dir 00ff").startswith("OK DIO")
    assert client.dio_calls == ["", "dir 00ff"]
    assert interp.execute("dio out 10000") == "ERR DIO"
    assert "dio" in interp.execute("help")
