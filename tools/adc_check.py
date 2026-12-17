#!/usr/bin/env python3
"""Measure the STM32-DAQ analog inputs per channel.

Usage:
  python tools/adc_check.py --board 192.168.1.51 --seconds 3
  python tools/adc_check.py --board 192.168.1.51 --seconds 3 --label "A0->GND"

Streams the normal data plane for a few seconds and reports per-channel
min/average/max, peak-to-peak and standard deviation. Full scale is VREF+,
which is VDDA on the NUCLEO-144, so VDDA ~= 1.21 V * 4095 / VREFINT_raw and
each channel is raw * VDDA / 4095. That makes the check independent of the
exact 3.3 V rail.

Accepts protocol versions 1 to 6; versions 1-3 use fewer channels, versions
4/5 use 17 analog channels, and version 6 adds a DIO trailer that this analog
tool ignores after validating it. The layout is selected from the packet
header.
"""
from __future__ import annotations

import argparse
import math
import socket
import struct
import sys
import time

MAGIC = b"DAQ1"
HEADER_FMT_V4 = "<4sBBHIIIHHHH"
HEADER_FMT_V5 = "<4sBBHIIIHHHHI"
HEADER_LEN_V4 = struct.calcsize(HEADER_FMT_V4)
HEADER_LEN_V5 = struct.calcsize(HEADER_FMT_V5)
LAYOUTS = {
    1: ("A0", "A1", "A2", "VREF", "TEMP"),
    2: ("A0", "A1", "A2", "A3", "A4", "A5", "VREF", "TEMP"),
    3: ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "VREF", "TEMP"),
    4: ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"),
    5: ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"),
    6: ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"),
}


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def query_hello(sock, board, timeout: float = 1.0):
    """Ask the board what it is. Returns (identity_line, channel_names) or None.

    The board answers HELLO with an identity line, one "CH <i> <name> <unit> <uv>"
    line per channel and CHEND. Older firmware ignores HELLO, so callers fall
    back to the built-in LAYOUTS table.
    """
    try:
        sock.sendto(b"HELLO\n", board)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, _ = sock.recvfrom(2048)
            except socket.timeout:
                return None
            if not data.startswith(b"HELLO"):
                continue
            lines = data.decode(errors="replace").splitlines()
            names = []
            for line in lines:
                parts = line.split()
                if len(parts) >= 3 and parts[0] == "CH" and parts[1].isdigit():
                    names.append(parts[2])
            return lines[0], (names or None)
    except OSError:
        return None
    return None


class Accum:
    def __init__(self) -> None:
        self.min = 0xFFFF
        self.max = 0
        self.sum = 0
        self.sumsq = 0
        self.count = 0

    def add(self, value: int) -> None:
        self.min = min(self.min, value)
        self.max = max(self.max, value)
        self.sum += value
        self.sumsq += value * value
        self.count += 1

    @property
    def avg(self) -> float:
        return self.sum / self.count if self.count else 0.0

    @property
    def std(self) -> float:
        if self.count < 2:
            return 0.0
        mean = self.avg
        return math.sqrt(max(self.sumsq / self.count - mean * mean, 0.0))


def classify(avg: float, raw_max: int) -> str:
    if raw_max >= 0xFFFE:
        return "no data"
    if avg < 50.0:
        return "near GND"
    if avg > 4045.0:
        return "near VDDA"
    return "mid / floating"


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure STM32-DAQ analog inputs")
    parser.add_argument("--board", default="192.168.1.50", help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=3.0, help="capture duration")
    parser.add_argument("--timeout", type=float, default=3.0, help="no-data timeout")
    parser.add_argument("--vrefint-mv", type=float, default=1210.0,
                        help="VREFINT typical value in mV (STM32F7: 1210)")
    parser.add_argument("--label", default="", help="description of the wiring under test")
    parser.add_argument("--no-hello", action="store_true",
                        help="skip the HELLO query and use the built-in layout")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", args.data_port))
    sock.settimeout(1.0)

    board = (args.board, args.port)
    print(f"board {board[0]}:{board[1]}  data <- local :{args.data_port}")
    if args.label:
        print(f"test  {args.label}")

    hello = None if args.no_hello else query_hello(sock, board)
    reported = None
    if hello:
        identity, reported = hello
        print(f"device: {identity}")
    else:
        print("device: no HELLO reply, using the built-in layout")

    sock.sendto(
        b"START\n"
        if args.data_port == 5001
        else f"START {args.data_port}\n".encode("ascii"),
        board,
    )

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            data, _ = sock.recvfrom(2048)
        except socket.timeout:
            break
        if data.startswith(MAGIC):
            print("warning: data arrived before control acknowledgement")
            break
        print(f"board: {data.decode(errors='replace').strip()}")
        if data.startswith(b"ERR"):
            sock.close()
            return 1
        break

    names = None
    acc = []
    frame_struct = None
    packets = 0
    invalid = 0
    start = time.monotonic()
    last_data = start

    try:
        while time.monotonic() - start < args.seconds:
            try:
                data, _ = sock.recvfrom(2048)
            except socket.timeout:
                if time.monotonic() - last_data >= args.timeout:
                    print("error: no data from board", file=sys.stderr)
                    break
                continue

            if len(data) < 8 or not data.startswith(MAGIC):
                continue

            version = data[4]
            header_len = data[5]
            layout = LAYOUTS.get(version)
            expected_header = HEADER_LEN_V5 if version >= 5 else HEADER_LEN_V4
            if layout is None or header_len != expected_header or len(data) < header_len:
                invalid += 1
                continue
            fmt = HEADER_FMT_V5 if header_len >= HEADER_LEN_V5 else HEADER_FMT_V4
            fields = struct.unpack(fmt, data[:header_len])
            magic, version, header_len, flags, seq, ts, rate, channels, nframes, payload_bytes, crc = fields[:11]
            if nframes == 0 or channels != len(layout):
                invalid += 1
                continue
            if names is None:
                if reported is not None and len(reported) == channels:
                    names = tuple(reported)
                else:
                    names = layout
                acc = [Accum() for _ in names]
                frame_struct = struct.Struct(f"<{channels}H")
            elif channels != len(names):
                invalid += 1
                continue
            if len(data) != header_len + payload_bytes:
                invalid += 1
                continue

            payload = data[header_len:header_len + payload_bytes]
            analog_bytes = nframes * channels * 2
            expected_payload = analog_bytes + (nframes * 2 if version >= 6 else 0)
            if payload_bytes != expected_payload or crc16_ccitt(payload) != crc:
                invalid += 1
                continue

            packets += 1
            last_data = time.monotonic()
            for idx in range(nframes):
                values = frame_struct.unpack_from(payload, idx * frame_struct.size)
                for channel, value in enumerate(values):
                    acc[channel].add(value)
    finally:
        try:
            sock.sendto(b"STOP\n", board)
        except OSError:
            pass
        sock.close()

    if packets == 0:
        print("FAIL: no valid DAQ packets received", file=sys.stderr)
        return 1

    vref = acc[names.index("VREF")]
    vdda = (args.vrefint_mv / 1000.0) * 4095.0 / vref.avg if vref.avg > 0 else 0.0

    print()
    print(f"packets {packets}  frames {vref.count}  invalid {invalid}  channels {len(names)}")
    print(f"metadata {'HELLO descriptors' if (hello and reported) else 'built-in layout'}")
    print(f"VDDA estimate from VREFINT: {vdda:.3f} V "
          f"(VREF avg {vref.avg:.1f}, nominal {args.vrefint_mv:.0f} mV)")
    print()
    print(f"{'ch':<5} {'min':>6} {'avg':>8} {'max':>6} {'pp':>5} {'std':>6} {'volts':>8}  state")
    for name, a in zip(names, acc):
        volts = a.avg * vdda / 4095.0
        print(f"{name:<5} {a.min:>6} {a.avg:>8.1f} {a.max:>6} "
              f"{a.max - a.min:>5} {a.std:>6.1f} {volts:>8.3f}  {classify(a.avg, a.max)}")

    if invalid:
        print(f"\nFAIL: {invalid} invalid packets", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
