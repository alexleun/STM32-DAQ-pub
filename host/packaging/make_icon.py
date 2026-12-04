"""Generate the application icon (no external dependencies).

Creates a small multi-size ICO with a dark background and a cyan waveform,
matching the application's trend view.
"""
from __future__ import annotations

import math
import struct
from pathlib import Path

SIZES = (16, 32, 48)

BACKGROUND = (10, 30, 52)
BORDER = (31, 111, 235)
TRACE = (79, 195, 247)


def pixel(size: int, x: int, y: int) -> tuple[int, int, int, int]:
    if x < 1 or y < 1 or x >= size - 1 or y >= size - 1:
        return (*BACKGROUND, 255)
    if x == 1 or y == 1 or x == size - 2 or y == size - 2:
        return (*BORDER, 255)

    inner = size - 4
    px = x - 2
    py = y - 2
    curve = inner / 2.0 - math.sin(px / inner * 2.0 * math.pi) * inner * 0.28
    if abs(py - curve) <= max(0.9, size / 32.0):
        return (*TRACE, 255)
    return (*BACKGROUND, 255)


def image_bytes(size: int) -> bytes:
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        size,
        size * 2,
        1,
        32,
        0,
        size * size * 4 + (size * size // 8),
        0,
        0,
        0,
        0,
    )
    pixels = bytearray()
    for y in range(size - 1, -1, -1):
        for x in range(size):
            red, green, blue, alpha = pixel(size, x, y)
            pixels += bytes((blue, green, red, alpha))
    mask = b"\x00" * (size * size // 8)
    return header + bytes(pixels) + mask


def build_ico(path: Path) -> None:
    images = [image_bytes(size) for size in SIZES]
    header = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    entries = bytearray()
    for size, data in zip(SIZES, images):
        entries += struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + bytes(entries) + b"".join(images))


if __name__ == "__main__":
    target = Path(__file__).with_name("stm32daq.ico")
    build_ico(target)
    print(f"wrote {target} ({target.stat().st_size} bytes)")
