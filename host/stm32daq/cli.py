"""Command-line front end.

The CLI is deliberately usable without the GUI dependencies: it imports only the
core package until ``daq ui`` is asked to open the window.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import time
from typing import Callable

from . import __version__
from .client import ClientStats, DaqClient, DaqError
from .paths import resolve_capture_root
from .pidlock import LockError, PidLock
from .protocol import RATE_PRESETS
from .session import Session, SessionError

DEFAULT_BOARD = "192.168.1.50"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--board", default=DEFAULT_BOARD, help="board IPv4 address")
    parser.add_argument("--port", type=int, default=5000, help="UDP control port")
    parser.add_argument("--data-port", type=int, default=5001, help="local UDP data port")


def _client(args: argparse.Namespace) -> DaqClient:
    return DaqClient(args.board, control_port=args.port, data_port=args.data_port)


class _ChannelStats:
    __slots__ = ("low", "high", "total", "squares", "count")

    def __init__(self) -> None:
        self.low = 0xFFFF
        self.high = 0
        self.total = 0
        self.squares = 0
        self.count = 0

    def add(self, value: int) -> None:
        self.low = min(self.low, value)
        self.high = max(self.high, value)
        self.total += value
        self.squares += value * value
        self.count += 1

    @property
    def average(self) -> float:
        return self.total / self.count if self.count else 0.0

    @property
    def deviation(self) -> float:
        if self.count < 2:
            return 0.0
        mean = self.average
        return math.sqrt(max(self.squares / self.count - mean * mean, 0.0))

    @property
    def peak_to_peak(self) -> int:
        return self.high - self.low


def _classify(average: float) -> str:
    if average < 50.0:
        return "near GND"
    if average > 4045.0:
        return "near VDDA"
    return "mid / floating"


def _status_line(stats: ClientStats) -> str:
    return (
        f"pps={stats.pps:6.1f} frames={stats.frames:8d} invalid={stats.invalid:3d} "
        f"lost={stats.lost:4d} gap={stats.sync_gaps:3d} "
        f"missing={stats.missing_frames:6d} "
        f"unknown={stats.timeline_unknown:2d} rate={stats.rate_hz:5d} "
        f"{'link' if stats.connected else 'silent'}"
    )


# -- commands --------------------------------------------------------------


def cmd_info(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        device = client.hello()
        print(f"device : {device.name} fw={device.firmware} proto={device.proto}")
        print(
            f"board  : {device.board} channels={device.channels} "
            f"frames={device.frames} rate={device.rate_hz} Hz"
        )
        print("channels: " + ", ".join(device.names))
        try:
            fields = client.status()
            keys = (
                "link",
                "stream",
                "tx",
                "skip",
                "test_skip",
                "pbuf_alloc_fail",
                "udp_send_fail",
                "link_unavailable",
                "rate",
                "port",
                "fault",
            )
            status = " ".join(f"{key}={fields.get(key, '-')}" for key in keys)
            print(f"status : {status}")
        except DaqError:
            pass
        return 0
    finally:
        client.close()


def cmd_check(args: argparse.Namespace) -> int:
    client = _client(args)
    stats = [_ChannelStats() for _ in range(17)]
    blocks = 0
    try:
        with PidLock():
            device = client.connect()
            names = device.names
            stats = [_ChannelStats() for _ in names]
            client.start()

            def collect(block) -> None:
                nonlocal blocks
                if block.channels != len(stats):
                    return
                blocks += 1
                for frame in block.values:
                    for channel, value in enumerate(frame):
                        stats[channel].add(value)

            client.subscribe(collect)
            _wait(args.seconds)
            client.unsubscribe(collect)
            client.stop()
            snapshot = client.snapshot()
    finally:
        client.close()

    if blocks == 0:
        print("FAIL: no valid packets received", file=sys.stderr)
        return 1

    vref = stats[names.index("VREF")]
    vdda = (1.210 * 4095.0 / vref.average) if vref.average > 0 else 0.0
    print(
        f"packets {snapshot.packets} frames {snapshot.frames} "
        f"invalid {snapshot.invalid} lost {snapshot.lost} channels {len(names)}"
    )
    print(f"VDDA estimate from VREFINT: {vdda:.3f} V (VREF avg {vref.average:.1f})")
    print()
    print(f"{'ch':<5} {'min':>6} {'avg':>8} {'max':>6} {'pp':>6} {'std':>6} {'volts':>8}  state")
    for name, channel_stats in zip(names, stats):
        volts = channel_stats.average * vdda / 4095.0
        print(
            f"{name:<5} {channel_stats.low:>6} {channel_stats.average:>8.1f} "
            f"{channel_stats.high:>6} {channel_stats.peak_to_peak:>6} "
            f"{channel_stats.deviation:>6.1f} {volts:>8.3f}  {_classify(channel_stats.average)}"
        )
    return 0 if snapshot.invalid == 0 else 1


def cmd_monitor(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        with PidLock():
            client.connect()
            client.start()
            print(_status_line(client.snapshot()))
            deadline = time.monotonic() + args.seconds if args.seconds > 0 else None
            try:
                while deadline is None or time.monotonic() < deadline:
                    time.sleep(args.interval)
                    print(_status_line(client.snapshot()), flush=True)
            except KeyboardInterrupt:
                pass
            client.stop()
        return 0
    finally:
        client.close()


def cmd_capture(args: argparse.Namespace) -> int:
    client = _client(args)
    session: Session | None = None
    try:
        with PidLock():
            client.connect()
            session = Session(client, capture_root=resolve_capture_root(args.out))
            channels = (
                [name.strip() for name in args.channels.split(",") if name.strip()]
                if args.channels
                else None
            )
            folder = session.start(
                run_name=args.run_name,
                operator=args.operator,
                note=args.note,
                channels=channels,
            )
            client.start()
            print(f"capturing {args.seconds or 'until Ctrl+C'} s -> {folder}", flush=True)
            try:
                if args.seconds > 0:
                    time.sleep(args.seconds)
                else:
                    while True:
                        time.sleep(0.25)
            except KeyboardInterrupt:
                pass
            summary = session.stop()
            session = None
            client.stop()
    finally:
        if session is not None and session.recording:
            session.stop()
        client.close()

    counts = summary.get("counts", {})
    print(f"session : {folder}")
    print(f"blocks  : {counts.get('blocks', 0)}")
    print(f"frames  : {counts.get('frames', 0)}")
    print(f"invalid : {counts.get('invalid_packets', 0)}")
    print(f"lost    : {counts.get('lost_packets', 0)}")
    print(
        f"timeline: gaps={counts.get('sync_gaps', 0)} "
        f"missing_frames={counts.get('missing_frames', 0)} "
        f"unknown={counts.get('timeline_unknown', 0)} "
        f"restarts={counts.get('timeline_restarts', 0)}"
    )
    print(f"duration: {summary.get('duration_s', 0.0):.2f} s")

    if counts.get("blocks", 0) == 0:
        print("FAIL: no data recorded", file=sys.stderr)
        return 1
    return 0 if counts.get("invalid_packets", 0) == 0 else 1


def cmd_rate(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.set_rate(args.hz)
        print(reply)
        return 0
    finally:
        client.close()


def cmd_sync(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        arguments = list(args.arguments)
        action = arguments[0].lower() if arguments else "status"
        if action in ("role", "rate"):
            if len(arguments) < 2:
                print(f"ERR sync {action} needs a value", file=sys.stderr)
                return 1
            reply = (
                client.sync_role(arguments[1])
                if action == "role"
                else client.sync_rate(int(arguments[1]))
            )
            print(reply)
            return 0
        if action == "arm":
            print(client.sync_arm())
            return 0
        fields = client.sync_status()
        order = ("role", "tick", "latched", "epoch", "armed", "rate", "meas", "lost")
        print(" ".join(f"{key}={fields[key]}" for key in order if key in fields))
        return 0
    except (DaqError, ValueError) as exc:
        print(f"ERR sync: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def cmd_sig(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.sig(" ".join(args.arguments))
        print(reply)
        return 0 if not reply.startswith("ERR") else 1
    finally:
        client.close()


def cmd_dio(args: argparse.Namespace) -> int:
    client = _client(args)
    try:
        reply = client.dio(" ".join(args.arguments))
        print(reply)
        return 0
    except DaqError as exc:
        message = str(exc)
        print(message if message.startswith("ERR") else f"ERR {message}", file=sys.stderr)
        return 1
    finally:
        client.close()


def cmd_ui(args: argparse.Namespace) -> int:
    # In a packaged install the CLI deliberately does not carry Qt; if the
    # window executable sits beside it, hand the request over instead.
    if getattr(sys, "frozen", False):
        from pathlib import Path

        candidate = Path(sys.executable).with_name("STM32-DAQ.exe")
        if candidate.exists():
            command = [str(candidate)]
            if args.smoke > 0:
                command += ["--smoke", str(args.smoke)]
            subprocess.Popen(command)
            return 0

    try:
        run = _load_gui()
    except ImportError as exc:
        print(f"ERR GUI not installed: {exc}", file=sys.stderr)
        print('Install it with: python -m pip install -e "host[gui]"', file=sys.stderr)
        return 2
    return int(
        run(
            board=args.board,
            control_port=args.port,
            data_port=args.data_port,
            smoke_seconds=args.smoke,
        )
        or 0
    )


def _load_gui() -> Callable[..., int]:
    # import_module keeps PyInstaller from pulling Qt into the CLI executable:
    # only the window build imports the GUI package directly.
    from importlib import import_module

    return import_module("stm32daq.gui.app").run


def _wait(seconds: float) -> None:
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="daq", description="STM32-DAQ host tools")
    parser.add_argument("--version", action="version", version=f"daq {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    info = subparsers.add_parser("info", help="query board identity and channels")
    _add_common(info)
    info.set_defaults(func=cmd_info)

    check = subparsers.add_parser("check", help="per-channel statistics")
    _add_common(check)
    check.add_argument("--seconds", type=float, default=3.0)
    check.set_defaults(func=cmd_check)

    monitor = subparsers.add_parser("monitor", help="live counters")
    _add_common(monitor)
    monitor.add_argument("--seconds", type=float, default=0.0)
    monitor.add_argument("--interval", type=float, default=2.0)
    monitor.set_defaults(func=cmd_monitor)

    capture = subparsers.add_parser("capture", help="record a session")
    _add_common(capture)
    capture.add_argument("--seconds", type=float, default=0.0)
    capture.add_argument("--out", default=None, help="capture root folder")
    capture.add_argument("--channels", default=None, help="comma-separated channel names to log")
    capture.add_argument("--run-name", default="")
    capture.add_argument("--operator", default="")
    capture.add_argument("--note", default="")
    capture.set_defaults(func=cmd_capture)

    rate = subparsers.add_parser("rate", help="set the trigger rate")
    _add_common(rate)
    rate.add_argument("--hz", type=int, default=RATE_PRESETS[0], choices=RATE_PRESETS)
    rate.set_defaults(func=cmd_rate)

    sync = subparsers.add_parser("sync", help="shared clock: role, arm, status")
    _add_common(sync)
    sync.add_argument(
        "arguments",
        nargs="*",
        help="status, role <standalone|master|slave>, arm, rate <hz>",
    )
    sync.set_defaults(func=cmd_sync)

    sig = subparsers.add_parser("sig", help="control the PA4 signal generator")
    _add_common(sig)
    sig.add_argument(
        "arguments",
        nargs="*",
        help="on, off, wave <name>, freq <hz>, amp <counts>, offset <counts>, reset",
    )
    sig.set_defaults(func=cmd_sig)

    dio = subparsers.add_parser("dio", help="control the 16-bit digital I/O port")
    _add_common(dio)
    dio.add_argument(
        "arguments",
        nargs="*",
        help="status, dir <mask>, out <mask>, set <mask>, clr <mask>, read, pull <mode>, reset",
    )
    dio.set_defaults(func=cmd_dio)

    ui = subparsers.add_parser("ui", help="open the window")
    _add_common(ui)
    ui.add_argument("--smoke", type=float, default=0.0, help=argparse.SUPPRESS)
    ui.set_defaults(func=cmd_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except DaqError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except LockError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except SessionError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
