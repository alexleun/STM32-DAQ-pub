#!/usr/bin/env python3
"""Measure the sample-instant skew between two ADC channels.

Both channels must be driven by the SAME smooth waveform into A2 and A3: a
sine or triangle, 0-3.3 V, around 100 Hz. At 100 Hz a 12-bit sample changes by
about 2.5 counts per microsecond, which is enough to resolve a few microseconds
by interpolating the threshold crossing; a slower signal (5 Hz changes only
0.06 counts/us) or a square wave (a single-sample step cannot be interpolated)
will not work.

The tool finds rising threshold crossings on each channel, interpolates the
crossing time between the two samples that straddle it, pairs the crossings,
and reports the mean time difference.

Because both channels are sampled on the same trigger, the difference is the
skew between the ADC1 and ADC3 sample instants.

Usage:
  python tools/adc_skew.py --board 192.168.1.51 --seconds 10
  python tools/adc_skew.py --board 192.168.1.51 --seconds 10 --ref A2 --test A3
  python tools/adc_skew.py --board 192.168.1.51 --no-setup   # external generator

By default the tool enables the board's 122.07 Hz triangle skew preset on PA4
(1 count/us) and turns it off again on exit, so PA4 must be wired to both channels
under test. Use --no-setup when an external generator drives A2/A3.

Exit code is 0 when the measured |skew| is at most --limit-us.
"""
from __future__ import annotations

import argparse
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
    5: ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"],
    6: ["A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10",
        "A11", "A12", "A13", "A14", "VREF", "TEMP"],
}


def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
    return crc


def configure_skew(board: tuple[str, int]) -> bool:
    """Ask the board for the 122.07 Hz triangle skew preset. False if unsupported."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.7)
    try:
        for text in ("SIG WAVE TRIANGLE", "SIG FREQ 122.07", "SIG AMP 2047",
                     "SIG OFFSET 2048", "SIG ON"):
            sock.sendto(text.encode("ascii"), board)
            try:
                reply = sock.recvfrom(1024)[0].decode("ascii", errors="replace")
            except socket.timeout:
                reply = ""
            if reply.startswith("ERR"):
                print(f"warning: {text}: {reply.strip()}", file=sys.stderr)
                return False
        return True
    finally:
        sock.close()


def stop_signal(board: tuple[str, int]) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.5)
    try:
        sock.sendto(b"SIG OFF", board)
        try:
            sock.recvfrom(1024)
        except socket.timeout:
            pass
    finally:
        sock.close()


def capture(board: tuple[str, int], data_port: int, seconds: float,
            ref_name: str, test_name: str):
    """Return (frame_times_ms, ref_samples, test_samples, sample_period_ms)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("", data_port))
    sock.settimeout(1.0)
    sock.sendto(
        b"START\n"
        if data_port == 5001
        else f"START {data_port}\n".encode("ascii"),
        board,
    )

    times: list[float] = []
    ref: list[int] = []
    test: list[int] = []
    period_ms = 0.0
    layout = None
    ref_idx = test_idx = 0
    start = time.monotonic()

    try:
        while time.monotonic() - start < seconds:
            try:
                data, _ = sock.recvfrom(2048)
            except socket.timeout:
                continue
            if len(data) < 8 or not data.startswith(MAGIC):
                continue
            version = data[4]
            header_len = data[5]
            pkt_layout = LAYOUTS.get(version)
            expected_header = HEADER_LEN_V5 if version >= 5 else HEADER_LEN_V4
            if pkt_layout is None or header_len != expected_header or len(data) < header_len:
                continue
            fmt = HEADER_FMT_V5 if header_len >= HEADER_LEN_V5 else HEADER_FMT_V4
            fields = struct.unpack(fmt, data[:header_len])
            (_magic, version, header_len, _flags, _seq, ts, rate,
             channels, nframes, payload_bytes, crc) = fields[:11]
            if channels != len(pkt_layout):
                continue
            if len(data) != header_len + payload_bytes:
                continue
            payload = data[header_len:header_len + payload_bytes]
            analog_bytes = nframes * channels * 2
            expected_payload = analog_bytes + (nframes * 2 if version >= 6 else 0)
            if payload_bytes != expected_payload or crc16_ccitt(payload) != crc:
                continue
            if layout is None:
                layout = pkt_layout
                if ref_name not in layout or test_name not in layout:
                    raise SystemExit(
                        f"error: {ref_name}/{test_name} not in layout {layout}")
                ref_idx = layout.index(ref_name)
                test_idx = layout.index(test_name)
                period_ms = 1000.0 / rate
            frame_struct = struct.Struct(f"<{channels}H")
            for idx in range(nframes):
                values = frame_struct.unpack_from(payload, idx * frame_struct.size)
                times.append(ts + idx * period_ms)
                ref.append(values[ref_idx])
                test.append(values[test_idx])
    finally:
        try:
            sock.sendto(b"STOP\n", board)
        except OSError:
            pass
        sock.close()

    return times, ref, test, period_ms


def find_edges(times: list[float], values: list[int], threshold: float,
               gap_ms: float) -> list[float]:
    """Interpolated rising-edge times; breaks the series at discontinuities."""
    edges: list[float] = []
    for i in range(len(values) - 1):
        step = times[i + 1] - times[i]
        if step <= 0 or step > gap_ms:   # packet loss / new segment
            continue
        lo, hi = values[i], values[i + 1]
        if lo >= threshold or hi < threshold:
            continue
        frac = (threshold - lo) / (hi - lo)
        edges.append(times[i] + frac * step)
    return edges


def measure_ramp(times: list[float], ref: list[int], test: list[int],
                 period_ms: float, min_slope: float = 2.0) -> list[float]:
    """Return per-sample skew estimates in microseconds for a linear ramp.

    For a ramp of slope s (counts per sample) the later channel reads
    s * (skew / period) higher, so skew = (test - ref) / s * period.
    Samples near the ramp peaks (slope too small) are skipped.
    """
    estimates: list[float] = []
    for i in range(len(ref) - 1):
        step = times[i + 1] - times[i]
        if step <= 0 or step > period_ms * 1.5:
            continue
        slope = ref[i + 1] - ref[i]
        if abs(slope) < min_slope:
            continue
        delta = test[i] - ref[i]
        estimates.append((delta / slope) * period_ms * 1000.0)
    return estimates


def pair_edges(ref_edges: list[float], test_edges: list[float],
               max_gap_ms: float = 2.0) -> list[float]:
    """Return (ref - test) in milliseconds for each paired edge."""
    deltas: list[float] = []
    j = 0
    for t_ref in ref_edges:
        while (j + 1 < len(test_edges)
               and abs(test_edges[j + 1] - t_ref) <= abs(test_edges[j] - t_ref)):
            j += 1
        if abs(test_edges[j] - t_ref) < max_gap_ms:
            deltas.append(t_ref - test_edges[j])
    return deltas


def summarise(deltas_ms: list[float]) -> tuple[int, float, float, float]:
    """Return (n, mean_us, std_us, 95% confidence half-width in us)."""
    n = len(deltas_ms)
    if n == 0:
        return 0, 0.0, 0.0, 0.0
    vals = [d * 1000.0 for d in deltas_ms]
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / max(n - 1, 1)
    std = var ** 0.5
    ci95 = 1.96 * std / (n ** 0.5) if n > 1 else 0.0
    return n, mean, std, ci95


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure sample-instant skew between two channels")
    parser.add_argument("--board", default="192.168.1.51")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")
    parser.add_argument("--seconds", type=float, default=10.0, help="capture duration")
    parser.add_argument("--ref", default="A2", help="reference channel name")
    parser.add_argument("--test", default="A3", help="channel under test")
    parser.add_argument("--mode", choices=("ramp", "edges"), default="ramp",
                        help="ramp: linear ramp/triangle (direct reading); "
                             "edges: sine or triangle via threshold crossings")
    parser.add_argument("--no-setup", action="store_true",
                        help="do not enable the board ramp; use an external signal")
    parser.add_argument("--limit-us", type=float, default=5.0, help="pass/fail bound")
    args = parser.parse_args()

    configured = False
    if not args.no_setup:
        print("enabling PA4 triangle skew preset (122.07 Hz, 1 count/us) ...")
        configured = configure_skew((args.board, args.port))

    print(f"capturing {args.seconds:.0f} s from {args.board} "
          f"({args.ref} vs {args.test}) ...")
    try:
        times, ref_vals, test_vals, period_ms = capture(
            (args.board, args.port), args.data_port, args.seconds, args.ref, args.test)
    finally:
        if configured:
            stop_signal((args.board, args.port))

    if not times:
        print("FAIL: no data", file=sys.stderr)
        return 1

    span = times[-1] - times[0]

    if args.mode == "ramp":
        estimates = measure_ramp(times, ref_vals, test_vals, period_ms)
        if len(estimates) < 100:
            print("FAIL: too few ramp samples; is a linear ramp reaching both "
                  "channels?", file=sys.stderr)
            return 1
        n = len(estimates)
        mean = sum(estimates) / n
        var = sum((e - mean) ** 2 for e in estimates) / max(n - 1, 1)
        std = var ** 0.5
        ci95 = 1.96 * std / (n ** 0.5)
        print(f"frames {len(times)} ({span / 1000.0:.1f} s), "
              f"ramp samples {n}, sample period {period_ms * 1000:.0f} us")
        print()
        print(f"skew         : {mean:+.3f} us  (std {std:.2f}, 95% CI +/-{ci95:.3f})")
        print(f"positive     : {args.test} samples later than {args.ref}")
        lower, upper = mean - ci95, mean + ci95
        ok = abs(mean) + ci95 <= args.limit_us
        print(f"verdict      : {'PASS' if ok else 'FAIL'} "
              f"({lower:+.2f} .. {upper:+.2f} us vs limit +/-{args.limit_us:.1f})")
        return 0 if ok else 1

    peak = max(max(ref_vals), max(test_vals))
    threshold = (min(min(ref_vals), min(test_vals)) + peak) / 2.0
    gap_ms = period_ms * 1.5 if period_ms else 0.3

    ref_edges = find_edges(times, ref_vals, threshold, gap_ms)
    test_edges = find_edges(times, test_vals, threshold, gap_ms)
    print(f"frames {len(times)} ({span / 1000.0:.1f} s), threshold {threshold:.0f}, "
          f"edges {args.ref}={len(ref_edges)} {args.test}={len(test_edges)}")

    if len(ref_edges) < 10 or len(test_edges) < 10:
        print("FAIL: too few edges; drive both channels with the same square wave",
              file=sys.stderr)
        return 1

    deltas = pair_edges(ref_edges, test_edges)
    n, mean, std, ci95 = summarise(deltas)
    if n < 10:
        print("FAIL: could not pair edges; are both channels on the same signal?",
              file=sys.stderr)
        return 1

    print()
    print(f"paired edges : {n}")
    print(f"skew         : {mean:+.2f} us  (std {std:.2f}, 95% CI +/-{ci95:.2f})")
    print(f"positive     : {args.ref} crosses later than {args.test}")
    print(f"limit        : |{mean:.2f}| <= {args.limit_us:.1f} us")

    upper = abs(mean) + ci95
    ok = upper <= args.limit_us
    print(f"verdict      : {'PASS' if ok else 'FAIL'} "
          f"(|mean| + 95% CI = {upper:.2f} us)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
