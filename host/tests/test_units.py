from __future__ import annotations

import pytest

from stm32daq import units
from stm32daq.units import ChannelFormat, default_format, format_from_dict, format_to_dict


def test_vdda_from_vref() -> None:
    assert units.vdda_from_vref(1492) == pytest.approx(3.321, rel=1e-3)
    assert units.vdda_from_vref(0) == 0.0


def test_temperature_is_plausible_at_room_temperature() -> None:
    vdda = units.vdda_from_vref(1492)
    temperature = units.temperature_c(933, vdda)
    assert 20.0 < temperature < 35.0


def test_temperature_offset_applies() -> None:
    vdda = 3.32
    base = units.temperature_c(933, vdda)
    assert units.temperature_c(933, vdda, 2.5) == pytest.approx(base + 2.5)


def test_default_format_from_descriptor() -> None:
    fmt = default_format(811, "V")
    assert fmt.scale == pytest.approx(0.000811)
    assert fmt.text(1000) == "0.811 V"

    raw = default_format(0, "raw")
    assert raw.scale == 1.0
    assert raw.text(933) == "933 raw"


def test_custom_linear_format() -> None:
    fmt = ChannelFormat(0.0061, -2.0, "bar", 2)
    assert fmt.apply(1000) == pytest.approx(4.1)
    assert fmt.text(1000) == "4.10 bar"


def test_format_dict_round_trip() -> None:
    fmt = ChannelFormat(0.0061, -2.0, "bar", 2)
    assert format_from_dict(format_to_dict(fmt)) == fmt
    assert format_from_dict({}) is None
    assert format_from_dict({"scale": "nope"}) is None
