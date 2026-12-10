from __future__ import annotations

import pytest

from stm32daq import units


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
