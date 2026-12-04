"""Qt front end for the STM32-DAQ host application."""
from __future__ import annotations


def run(**kwargs) -> int:
    from .app import run as _run

    return _run(**kwargs)
