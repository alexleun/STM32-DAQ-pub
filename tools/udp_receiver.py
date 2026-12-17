#!/usr/bin/env python3
"""Receive STM32-DAQ UDP sample packets and validate them.

Usage:
  python tools/udp_receiver.py --seconds 10
  python tools/udp_receiver.py --seconds 10 --csv capture.csv
  python tools/udp_receiver.py --board 192.168.1.51 --port 5000

The tool binds local UDP 5001, sends START to the board's control port 5000,
validates the DAQ1 packet header and CRC, reports rate/loss, optionally writes
a CSV, then sends STOP.

Protocol versions:
  1 = 5 channels  (A0, A1, A2, VREF, TEMP)
  2 = 8 channels  (A0..A5, VREF, TEMP)
  3 = 11 channels (A0..A8, VREF, TEMP)
  4/5 = 17 channels (A0..A14, VREF, TEMP), 5 adds sync_tick
  6 = 17 analog channels + 40-word DIO trailer (1472-byte datagram)
The channel count and labels come from the packet header; the layout must
match the version.
"""
from __future__ import annotations

import argparse
import csv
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
    1: ["A0", "A1", "A2", "VREF", "TEMP"],
    2: ["A0", "A1", "A2", "A3", "A4", "A5", "VREF", "TEMP"],
    3: ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "VREF", "TEMP"],
    4: ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"],
}
LAYOUTS[5] = LAYOUTS[4]
LAYOUTS[6] = LAYOUTS[4]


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Receive and validate STM32-DAQ UDP samples")
    parser.add_argument("--board", default="192.168.1.50", help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=5.0, help="capture duration")
    parser.add_argument("--csv", help="write frames to this CSV file")
    parser.add_argument("--timeout", type=float, default=3.0, help="no-data timeout")
    parser.add_argument("--no-hello", action="store_true",
                        help="skip the HELLO query and use the built-in layout")
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", args.data_port))
    sock.settimeout(1.0)

    board = (args.board, args.port)
    print(f"control -> {board[0]}:{board[1]}  data <- local :{args.data_port}")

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

    # Wait for the control acknowledgement, but tolerate data arriving first.
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            data, addr = sock.recvfrom(2048)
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

    packets = 0
    invalid = 0
    lost = 0
    frames = 0
    first_seq = None
    expected_seq = None
    first_ts = None
    last_ts = None
    prev_ts = None
    last_tick = None
    last_dio = None
    max_gap_ms = 0
    layout = None
    frame_struct = None
    vref_index = None
    vref_min = 0xFFFF
    vref_max = 0
    vref_sum = 0
    vref_count = 0
    version_seen = 0
    start = time.monotonic()
    last_data = start
    csv_file = None
    writer = None

    if args.csv:
        csv_file = open(args.csv, "w", newline="", encoding="utf-8")
        writer = csv.writer(csv_file)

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
            fmt = HEADER_FMT_V5 if header_len >= HEADER_LEN_V5 else HEADER_FMT_V4
            fields = struct.unpack(fmt, data[: struct.calcsize(fmt)])
            if header_len >= HEADER_LEN_V5:
                magic, version, header_len, flags, seq, ts, rate, channels, nframes, \
                    payload_bytes, crc, sync_tick = fields
            else:
                magic, version, header_len, flags, seq, ts, rate, channels, nframes, \
                    payload_bytes, crc = fields
                sync_tick = None

            base_layout = LAYOUTS.get(version)
            expected_header = HEADER_LEN_V5 if version >= 5 else HEADER_LEN_V4
            if (base_layout is None or header_len != expected_header or nframes == 0
                    or channels != len(base_layout)):
                invalid += 1
                continue
            if layout is None:
                if reported is not None and len(reported) == channels:
                    layout = tuple(reported)
                else:
                    layout = base_layout
                version_seen = version
                frame_struct = struct.Struct(f"<{channels}H")
                vref_index = layout.index("VREF")
                if writer:
                    header = ["timestamp_ms", "sequence", "frame", *layout]
                    if version >= 6:
                        header.append("DIO")
                    writer.writerow(header)
            elif version != version_seen or channels != len(layout):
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
            dio = (
                struct.unpack_from(f"<{nframes}H", payload, analog_bytes)
                if version >= 6
                else None
            )
            if dio is not None:
                last_dio = dio[-1]

            if first_seq is None:
                first_seq = seq
                expected_seq = seq
                first_ts = ts
            else:
                gap = (seq - expected_seq) & 0xFFFFFFFF
                if gap:
                    lost += gap
                expected_seq = (seq + 1) & 0xFFFFFFFF

            last_ts = ts
            last_tick = sync_tick
            last_data = time.monotonic()
            if prev_ts is not None:
                gap_ms = (ts - prev_ts) & 0xFFFFFFFF
                max_gap_ms = max(max_gap_ms, gap_ms)
            prev_ts = ts
            packets += 1
            frames += nframes

            for idx in range(nframes):
                values = frame_struct.unpack_from(payload, idx * frame_struct.size)
                vref = values[vref_index]
                vref_min = min(vref_min, vref)
                vref_max = max(vref_max, vref)
                vref_sum += vref
                vref_count += 1
                if writer:
                    row = [ts, seq, idx, *values]
                    if dio is not None:
                        row.append(f"{dio[idx]:04x}")
                    writer.writerow(row)
    finally:
        try:
            sock.sendto(b"STOP\n", board)
        except OSError:
            pass
        if csv_file:
            csv_file.close()
        sock.close()

    elapsed = max(time.monotonic() - start, 0.001)
    if packets == 0:
        print("FAIL: no valid DAQ packets received", file=sys.stderr)
        return 1

    channel_count = len(layout)
    data_span = (last_ts - first_ts) / 1000.0 if (first_ts is not None and last_ts is not None) else elapsed
    if data_span <= 0:
        data_span = elapsed
    pps = packets / data_span
    kframes = frames / data_span / 1000.0
    ksps_aggregate = (frames * channel_count) / data_span / 1000.0
    ksps_per_ch = ksps_aggregate / channel_count

    print()
    print(f"protocol     : v{version_seen}, {channel_count} channels ({', '.join(layout)})")
    print(f"metadata     : {'HELLO descriptors' if (hello and reported) else 'built-in layout'}")
    print(f"packets      : {packets}")
    print(f"frames       : {frames}")
    print(f"invalid      : {invalid}")
    print(f"lost (seq)   : {lost}")
    print(f"max ts gap   : {max_gap_ms} ms")
    if last_tick is not None:
        print(f"last tick    : {last_tick}")
    if last_dio is not None:
        print(f"last DIO     : {last_dio:04x}")
    print(f"packet rate  : {pps:.1f} pps")
    print(f"frame rate   : {kframes:.2f} kFrames/s")
    print(f"sample rate  : {ksps_aggregate:.1f} kSPS aggregate ({ksps_per_ch:.2f} kSPS/ch)")
    print(f"VREF raw     : min {vref_min}  avg {vref_sum / max(vref_count, 1):.1f}  max {vref_max}")
    if args.csv:
        print(f"CSV          : {args.csv}")

    if invalid:
        print(f"FAIL: {invalid} invalid packets", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
