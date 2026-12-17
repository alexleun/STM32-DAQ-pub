from __future__ import annotations

import time

import pytest

from stm32daq import protocol as p
from stm32daq.client import DaqClient, DaqError, SampleBlock
from stm32daq.sim import Simulator


@pytest.fixture()
def sim():
    simulator = Simulator(control_port=0).start()
    try:
        yield simulator
    finally:
        simulator.stop()


def wait_for_blocks(client: DaqClient, count: int = 3, timeout: float = 3.0) -> list[SampleBlock]:
    blocks: list[SampleBlock] = []
    client.subscribe(blocks.append)
    deadline = time.monotonic() + timeout
    try:
        while len(blocks) < count and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        client.unsubscribe(blocks.append)
    return blocks


def test_connect_reports_the_device(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port, bind_address="127.0.0.1")
    try:
        info = client.connect()
        assert info.channels == 17
        assert info.frames == 40
        assert info.names == p.LAYOUTS[4]
        assert client.device is info
    finally:
        client.close()


def test_start_stop_streams_blocks(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port, bind_address="127.0.0.1")
    try:
        client.connect()
        assert client.start().startswith("OK START")

        blocks = wait_for_blocks(client, 3)
        assert len(blocks) >= 3
        assert blocks[0].channels == 17
        assert blocks[0].frames == 40
        assert blocks[0].sample_rate_hz == 10000

        stats = client.snapshot()
        assert stats.packets >= 3
        assert stats.invalid == 0
        assert stats.rate_hz == 10000
        assert stats.connected

        assert client.stop() == "OK STOP"
    finally:
        client.close()


def test_rate_change_and_refusal(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port, bind_address="127.0.0.1")
    try:
        client.connect()
        assert client.set_rate(5000) == "OK RATE 5000"
        client.start()
        blocks = wait_for_blocks(client, 2)
        assert blocks and blocks[0].sample_rate_hz == 5000

        with pytest.raises(DaqError, match="BUSY"):
            client.set_rate(10000)
        client.stop()
    finally:
        client.close()


def test_status_fields(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port, bind_address="127.0.0.1")
    try:
        client.connect()
        fields = client.status()
        assert fields["channels"] == "17"
        assert fields["rate"] == "10000"
        assert fields["link"] == "up"
        assert fields["skip"] == "0"
        assert fields["test_skip"] == "0"
        assert fields["pbuf_alloc_fail"] == "0"
        assert fields["udp_send_fail"] == "0"
        assert fields["link_unavailable"] == "0"
    finally:
        client.close()


def test_unreachable_board_raises(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=1, timeout=0.2)
    try:
        with pytest.raises(DaqError, match="no reply"):
            client.connect()
    finally:
        client.close()


def test_dropped_source_is_visible(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port, bind_address="127.0.0.1", silent_timeout=0.3)
    try:
        client.connect()
        client.start()
        assert wait_for_blocks(client, 2)
        sim.stop()
        time.sleep(0.6)
        stats = client.snapshot()
        assert stats.silent_s >= 0.5
        assert not stats.connected
    finally:
        client.close()


def test_two_boards_stream_to_two_ports() -> None:
    sim_a = Simulator(control_port=0, data_port=5001).start()
    sim_b = Simulator(control_port=0, data_port=5002).start()
    client_a = DaqClient(
        "127.0.0.1", control_port=sim_a.control_port, data_port=5001,
        bind_address="127.0.0.1",
    )
    client_b = DaqClient(
        "127.0.0.1", control_port=sim_b.control_port, data_port=5002,
        bind_address="127.0.0.1",
    )
    try:
        client_a.connect()
        client_b.connect()
        client_a.start()
        client_b.start()
        assert wait_for_blocks(client_a, 2)
        assert wait_for_blocks(client_b, 2)
        assert client_a.snapshot().packets > 0
        assert client_b.snapshot().packets > 0
        assert client_a.snapshot().lost == 0
        assert client_b.snapshot().lost == 0
    finally:
        client_a.close()
        client_b.close()
        sim_a.stop()
        sim_b.stop()


def test_sig_round_trip(sim: Simulator) -> None:
    client = DaqClient("127.0.0.1", control_port=sim.control_port)
    try:
        reply = client.sig("WAVE triangle")
        assert reply.startswith("OK SIG")
        assert "wave=triangle" in client.sig()
        assert client.sig("FREQ 0.5").startswith("ERR SIG")
        assert "state=on" in client.sig("ON")
        assert "state=off" in client.sig("RESET")
    finally:
        client.close()
