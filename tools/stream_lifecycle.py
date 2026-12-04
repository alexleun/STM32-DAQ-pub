#!/usr/bin/env python3
"""Test the STM32-DAQ UDP stream lifecycle.

Tests:
  1. STOP stops the stream (at most one packet after the acknowledgement).
  2. A second host/source IP replaces the data destination (if configured).
  3. With --expect-refused, verifies START is refused while the board is in
     simulated link-down state (run `debug linkdown` on the serial CLI first).

Usage:
  python tools/stream_lifecycle.py --board 192.168.1.51
  python tools/stream_lifecycle.py --board 192.168.1.51 --expect-refused
  python tools/stream_lifecycle.py --board 192.168.1.51 --second-ip 192.168.1.107

For the destination-replacement test, add the second IP to the host NIC first:
  elevated: .\\scripts\\host-ip.ps1 -Ip 192.168.1.107
  remove:   elevated: .\\scripts\\host-ip.ps1 -Ip 192.168.1.107 -Remove
"""
from __future__ import annotations

import argparse
import socket
import struct
import sys
import time

MAGIC = b"DAQ1"
HEADER_FMT = "<4sBBHIIIHHHH"
HEADER_LEN = struct.calcsize(HEADER_FMT)
CONTROL_PORT = 5000
DATA_PORT = 5001


def is_data(payload: bytes) -> bool:
    return len(payload) >= HEADER_LEN and payload.startswith(MAGIC)


def bind(ip: str, port: int = DATA_PORT) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((ip, port))
    sock.settimeout(0.5)
    return sock


def send_cmd(sock: socket.socket, board: str, command: str) -> None:
    sock.sendto((command + "\n").encode("ascii"), (board, CONTROL_PORT))


def read_reply(sock: socket.socket, timeout: float = 2.0) -> str | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data, _ = sock.recvfrom(2048)
        except socket.timeout:
            continue
        if not is_data(data):
            return data.decode(errors="replace").strip()
    return None


def count_data(sock: socket.socket, seconds: float) -> tuple[int, int | None]:
    deadline = time.monotonic() + seconds
    count = 0
    last_seq = None
    while time.monotonic() < deadline:
        try:
            data, _ = sock.recvfrom(2048)
        except socket.timeout:
            continue
        if is_data(data):
            count += 1
            last_seq = struct.unpack(HEADER_FMT, data[:HEADER_LEN])[4]
    return count, last_seq


def main() -> int:
    parser = argparse.ArgumentParser(description="Test STM32-DAQ stream lifecycle")
    parser.add_argument("--board", default="192.168.1.50")
    parser.add_argument("--host-ip", default="192.168.1.106")
    parser.add_argument("--second-ip", default="192.168.1.107")
    parser.add_argument("--expect-refused", action="store_true")
    parser.add_argument("--no-replace", action="store_true")
    parser.add_argument("--before-stop", type=float, default=2.0)
    parser.add_argument("--after-stop", type=float, default=1.0)
    args = parser.parse_args()

    try:
        a = bind(args.host_ip)
    except OSError as exc:
        print(f"FAIL: cannot bind {args.host_ip}:{DATA_PORT}: {exc}", file=sys.stderr)
        return 1

    if args.expect_refused:
        send_cmd(a, args.board, "START")
        reply = read_reply(a, 3.0)
        a.close()
        print(f"START while simulated link-down -> {reply}")
        return 0 if (reply or "").startswith("ERR LINK DOWN") else 1

    send_cmd(a, args.board, "START")
    reply = read_reply(a)
    print(f"START -> {reply}")
    if not (reply or "").startswith("OK START"):
        a.close()
        return 1

    before, _ = count_data(a, args.before_stop)
    send_cmd(a, args.board, "STOP")
    stop_reply = read_reply(a)
    print(f"STOP  -> {stop_reply}")
    after, _ = count_data(a, args.after_stop)
    print(f"data packets before STOP: {before}")
    print(f"data packets after STOP : {after} (must be 0 or 1)")
    a.close()

    ok_stop = before > 0 and after <= 1
    ok_replace = None

    if not args.no_replace:
        try:
            b = bind(args.second_ip)
        except OSError:
            print(f"skip destination replacement: {args.second_ip}:{DATA_PORT} is not configured")
            b = None

        if b is not None:
            try:
                a2 = bind(args.host_ip)
                send_cmd(a2, args.board, "START")
                print(f"START(A) -> {read_reply(a2)}")
                a_before, _ = count_data(a2, 1.0)
                print(f"A packets before replacement: {a_before}")

                send_cmd(b, args.board, "START")
                print(f"START(B) -> {read_reply(b)}")
                b_after, _ = count_data(b, 2.0)
                a_after, _ = count_data(a2, 1.0)
                print(f"B packets after replacement : {b_after}")
                print(f"A packets after replacement : {a_after} (must be 0-2)")

                send_cmd(b, args.board, "STOP")
                print(f"STOP(B) -> {read_reply(b)}")

                ok_replace = b_after > 0 and a_after <= 2
                a2.close()
            finally:
                b.close()

    print()
    print(f"STOP test   : {'PASS' if ok_stop else 'FAIL'}")
    if ok_replace is None:
        print("REPLACE test: SKIP (second host IP not configured)")
    else:
        print(f"REPLACE test: {'PASS' if ok_replace else 'FAIL'}")
    return 0 if (ok_stop and (ok_replace is not False)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
