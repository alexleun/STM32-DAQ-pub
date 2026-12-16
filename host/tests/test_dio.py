from __future__ import annotations

import pytest

from stm32daq.client import DaqClient, DaqError
from stm32daq.sim import Simulator


@pytest.fixture()
def sim():
    simulator = Simulator(control_port=0).start()
    try:
        yield simulator
    finally:
        simulator.stop()


@pytest.fixture()
def client(sim: Simulator):
    daq = DaqClient("127.0.0.1", control_port=sim.control_port, timeout=1.0)
    try:
        yield daq
    finally:
        daq.close()


def test_empty_reply_is_reported() -> None:
    client = DaqClient("127.0.0.1", control_port=1, timeout=0.1)
    try:
        with pytest.raises(DaqError):
            client.dio_status()
    finally:
        client.close()


def test_status_and_output_control(client: DaqClient) -> None:
    state = client.dio_status()
    assert (state.direction, state.output, state.pins, state.pull) == (0, 0, 0, "down")

    state = client.dio_dir(0x0001)
    assert state.direction == 0x0001
    assert state.output == 0x0000
    assert state.pins == 0x0000

    state = client.dio_out(0x0001)
    assert (state.direction, state.output, state.pins) == (0x0001, 0x0001, 0x0001)

    state = client.dio_set(0x0004)
    assert state.output == 0x0005
    assert state.pins == 0x0001

    state = client.dio_clr(0x0001)
    assert state.output == 0x0004
    assert state.pins == 0x0000

    state = client.dio_pull("up")
    assert state.pull == "up"
    assert state.pins == 0xFFFE

    state = client.dio_dir(0x0000)
    assert state.pins == 0xFFFF

    state = client.dio_pull("none")
    assert state.pull == "none"
    assert state.pins == 0x0000

    state = client.dio_dir(0x00FF)
    assert state.direction == 0x00FF
    state = client.dio_reset()
    assert (state.direction, state.output, state.pins, state.pull) == (0, 0, 0, "down")


def test_loopback_readback(sim: Simulator, client: DaqClient) -> None:
    # DIO0 output high; DIO1 is externally held high (as if looped from DIO0).
    sim.set_dio_inputs(0x0002, 0x0002)
    client.dio_dir(0x0001)
    state = client.dio_out(0x0001)
    assert state.pins == 0x0003
    assert client.dio_read() == 0x0003

    sim.set_dio_inputs(0x0000, 0x0000)
    assert client.dio_read() == 0x0001


def test_invalid_command_raises_and_keeps_state(client: DaqClient) -> None:
    client.dio_dir(0x0001)
    client.dio_out(0x0001)
    with pytest.raises(DaqError, match="ERR DIO"):
        client.dio_dir(0x10000)
    with pytest.raises(DaqError, match="ERR DIO"):
        client.dio_out(-1)
    with pytest.raises(DaqError, match="ERR DIO"):
        client.dio_pull("maybe")
    with pytest.raises(DaqError, match="ERR DIO"):
        client.dio("out zzzz")
    state = client.dio_status()
    assert (state.direction, state.output, state.pull) == (0x0001, 0x0001, "down")
