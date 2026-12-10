"""Engineering-unit conversions for display.

The STM32F7 die-temperature sensor is uncalibrated in this firmware: it is a
raw ADC count. Use the datasheet-typical transfer function and let the operator
trim the result with a constant offset.
"""
from __future__ import annotations

V25_VOLTS = 0.76          # typical sensor voltage at 25 C
SLOPE_V_PER_C = 0.0025    # typical slope, 2.5 mV/C
VREFINT_MV = 1210.0       # typical VREFINT value


def vdda_from_vref(vref_raw: int, vref_mv: float = VREFINT_MV) -> float:
    """Estimate VDDA from the VREFINT reading (ratiometric)."""
    if vref_raw <= 0:
        return 0.0
    return (vref_mv / 1000.0) * 4095.0 / float(vref_raw)


def temperature_c(raw: int, vdda: float, offset_c: float = 0.0) -> float:
    """Die temperature from a raw sensor count and the estimated VDDA."""
    if vdda <= 0.0:
        return 0.0
    volts = float(raw) * vdda / 4095.0
    return 25.0 + (V25_VOLTS - volts) / SLOPE_V_PER_C + offset_c
