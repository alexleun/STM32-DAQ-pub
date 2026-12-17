#!/usr/bin/env python3
"""Read one sample block straight from the UDP wire, without the stm32daq package.

    python examples/quickstart/raw_udp.py --board 192.168.1.50
    python examples/quickstart/raw_udp.py --board 127.0.0.1   # a running simulator

Shows the v6 protocol directly: HELLO on UDP 5000, START <port>, decode the
32-byte header (or the legacy 28-byte v4 header), verify the CRC over the
analog payload + DIO trailer, and print the first frame and digital word. See
docs/UDP_PROTOCOL.md for the full wire format.
"""
from __future__ import annotations

import argparse
import socket
import struct
import sys
import time

MAGIC = b"DAQ1"
HEADER_V4 = struct.Struct("<4sBBHIIIHHHH")  # 28 bytes, protocol v1-v4
HEADER_V5 = struct.Struct("<4sBBHIIIHHHHI")  # 32 bytes, protocol v5 (adds sync_tick)
ROLES = ("standalone", "master", "slave")


def crc16_ccitt(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xorout."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("", 0))
        return sock.getsockname()[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--board", default="192.168.1.50")
    parser.add_argument("--control-port", type=int, default=5000)
    parser.add_argument("--data-port", type=int, default=0)
    args = parser.parse_args()

    data_port = args.data_port or free_udp_port()
    control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    control.settimeout(1.5)

    def ask(text: str) -> str:
        control.sendto((text + "\n").encode("ascii"), (args.board, args.control_port))
        return control.recvfrom(4096)[0].decode("ascii", errors="replace").strip()

    data = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    data.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    data.bind(("", data_port))
    data.settimeout(1.0)
    try:
        first_line = ask("HELLO").splitlines()[0]
        print(f"hello : {first_line}")
        print(f"start : {ask(f'START {data_port}')}")

        packet = None
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and packet is None:
            try:
                datagram, _ = data.recvfrom(2048)
            except socket.timeout:
                continue
            if len(datagram) < 8 or not datagram.startswith(MAGIC):
                continue
            fmt = HEADER_V5 if datagram[4] >= 5 else HEADER_V4
            fields = fmt.unpack_from(datagram)
            (magic, version, header_len, flags, sequence, timestamp_ms, rate,
             channels, frames, payload_bytes, crc) = fields[:11]
            sync_tick = fields[11] if len(fields) > 11 else None
            body = datagram[header_len:header_len + payload_bytes]
            analog_bytes = frames * channels * 2
            expected_payload = analog_bytes + (frames * 2 if version >= 6 else 0)
            if (len(datagram) != header_len + payload_bytes or
                    len(body) != payload_bytes or payload_bytes != expected_payload or
                    crc16_ccitt(body) != crc):
                continue
            dio = (
                struct.unpack_from(f"<{frames}H", body, analog_bytes)
                if version >= 6
                else None
            )
            packet = (version, flags, sequence, timestamp_ms, rate, channels,
                      frames, sync_tick, body, dio)

        if packet is None:
            print("error: no valid packet received", file=sys.stderr)
            return 1

        version, flags, sequence, timestamp_ms, rate, channels, frames, sync_tick, body, dio = packet
        role = ROLES[(flags >> 2) & 3] if (flags >> 2) & 3 < len(ROLES) else "unknown"
        print(f"packet: v{version} seq={sequence} ts={timestamp_ms}ms rate={rate}Hz "
              f"channels={channels} frames={frames}")
        print(f"flags : 0x{flags:04x} role={role} tick_valid={bool(flags & 2)}")
        if sync_tick is not None:
            print(f"tick  : {sync_tick} (last frame; first frame is {sync_tick - frames + 1})")
        frame = struct.Struct(f"<{channels}H")
        print(f"first : {frame.unpack_from(body, 0)}")
        print(f"last  : {frame.unpack_from(body, (frames - 1) * frame.size)}")
        if dio is not None:
            print(f"DIO   : first 0x{dio[0]:04x} last 0x{dio[-1]:04x} ({len(dio)} words)")
        return 0
    except (socket.timeout, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            print(f"stop  : {ask('STOP')}")
        except OSError:
            pass
        data.close()
        control.close()


if __name__ == "__main__":
    raise SystemExit(main())
