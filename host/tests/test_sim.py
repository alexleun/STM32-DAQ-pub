from __future__ import annotations

import socket
import time

import pytest

from stm32daq import protocol as p
from stm32daq.sim import Simulator


@pytest.fixture()
def sim():
    simulator = Simulator(control_port=0).start()
    try:
        yield simulator
    finally:
        simulator.stop()


@pytest.fixture()
def data_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", p.DATA_PORT))
    sock.settimeout(2.0)
    try:
        yield sock
    finally:
        sock.close()


def command(sock: socket.socket, sim: Simulator, text: str, timeout: float = 2.0) -> str:
    sock.sendto(p.encode_command(text), ("127.0.0.1", sim.control_port))
    sock.settimeout(timeout)
    data, _ = sock.recvfrom(4096)
    return data.decode("ascii", errors="replace").strip()


def receive_packet(sock: socket.socket, timeout: float = 2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sock.settimeout(max(0.01, deadline - time.monotonic()))
        try:
            data, _ = sock.recvfrom(4096)
        except socket.timeout:
            break
        if data.startswith(p.MAGIC):
            return p.decode_packet(data)
    return None


def test_hello_lists_seventeen_channels(sim: Simulator) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        info = p.parse_hello(command(control, sim, "HELLO"))

    assert info.proto == 6
    assert info.channels == 17
    assert info.frames == 40
    assert info.rate_hz == 10000
    assert info.names == p.LAYOUTS[4]
    assert info.dio_bits == 16


def test_stream_start_stop(sim: Simulator, data_socket: socket.socket) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "START").startswith("OK START")

        header, _ = receive_packet(data_socket)
        assert header is not None
        assert header.channels == 17 and header.frames == 40
        assert header.sample_rate_hz == 10000

        assert command(control, sim, "STOP") == "OK STOP"

    time.sleep(0.05)
    drained = 0
    while receive_packet(data_socket, timeout=0.3) is not None:
        drained += 1
    assert drained <= 8  # a catch-up burst may still be in flight after STOP


def test_rate_change_applies_to_packets(sim: Simulator, data_socket: socket.socket) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "RATE 5000") == "OK RATE 5000"
        assert command(control, sim, "START").startswith("OK START")

        header, _ = receive_packet(data_socket)
        assert header is not None
        assert header.sample_rate_hz == 5000

        assert command(control, sim, "RATE 10000") == "ERR RATE BUSY"
        assert command(control, sim, "STOP") == "OK STOP"


def test_invalid_start_port(sim: Simulator) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "START 0") == "ERR PORT"
        assert command(control, sim, "START 70000") == "ERR PORT"


def test_unknown_command(sim: Simulator) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "WAT") == "ERR UNKNOWN"


def test_sig_commands(sim: Simulator) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "SIG").startswith("SIG state=off")
        assert "wave=triangle" in command(control, sim, "SIG WAVE triangle")
        assert command(control, sim, "SIG FREQ 500").startswith("OK SIG")
        assert command(control, sim, "SIG AMP 1200").startswith("OK SIG")
        assert "state=on" in command(control, sim, "SIG ON")
        assert command(control, sim, "SIG FREQ 0.5").startswith("ERR SIG")
        assert "wave=sine" in command(control, sim, "SIG RESET")
        assert "state=off" in command(control, sim, "SIG")


def test_dio_commands(sim: Simulator) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
        control.bind(("127.0.0.1", 0))
        assert command(control, sim, "DIO") == "DIO dir=0000 out=0000 in=0000 pull=down"
        assert command(control, sim, "DIO OUT 1") == (
            "OK DIO dir=0000 out=0001 in=0000 pull=down"
        )
        assert command(control, sim, "DIO DIR 0001") == (
            "OK DIO dir=0001 out=0001 in=0001 pull=down"
        )
        assert command(control, sim, "DIO READ") == "DIO in=0001"
        assert command(control, sim, "DIO SET 4") == (
            "OK DIO dir=0001 out=0005 in=0001 pull=down"
        )
        assert command(control, sim, "DIO CLR 1") == (
            "OK DIO dir=0001 out=0004 in=0000 pull=down"
        )
        assert command(control, sim, "DIO PULL up") == (
            "OK DIO dir=0001 out=0004 in=fffe pull=up"
        )
        sim.set_dio_inputs(0x0002, 0x0002)
        assert command(control, sim, "DIO PULL down") == (
            "OK DIO dir=0001 out=0004 in=0002 pull=down"
        )
        assert command(control, sim, "DIO OUT 10000") == "ERR DIO"
        assert command(control, sim, "DIO DIR xyz") == "ERR DIO"
        assert command(control, sim, "DIO PULL maybe") == "ERR DIO"
        assert command(control, sim, "DIO STATUS extra") == "ERR DIO"
        assert command(control, sim, "DIO") == "DIO dir=0001 out=0004 in=0002 pull=down"
        assert command(control, sim, "DIO RESET") == (
            "OK DIO dir=0000 out=0000 in=0002 pull=down"
        )
        sim.set_dio_inputs(0, 0)
        assert command(control, sim, "DIO") == "DIO dir=0000 out=0000 in=0000 pull=down"

