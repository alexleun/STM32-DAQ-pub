"""UDP client for one DAQ board.

Control commands travel on the control port and are answered there; samples
arrive on the fixed data port. A receive thread decodes packets, keeps counters
and hands each block to subscribers, so the UI or a recorder never touches a
socket.
"""
from __future__ import annotations

import socket
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable

from . import protocol as p
from .timeline import TimelineTracker


class DaqError(RuntimeError):
    """Raised when the board cannot be reached or refuses a command."""


@dataclass(frozen=True)
class SampleBlock:
    sequence: int
    timestamp_ms: int
    sample_rate_hz: int
    channels: int
    frames: int
    values: tuple[tuple[int, ...], ...]
    payload: bytes
    sync_tick: int | None = None
    role: str = "standalone"
    dio: tuple[int, ...] | None = None


@dataclass(frozen=True)
class DioState:
    direction: int
    output: int
    pins: int
    pull: str


@dataclass(frozen=True)
class ClientStats:
    packets: int
    frames: int
    invalid: int
    lost: int
    pps: float
    rate_hz: int
    silent_s: float
    link_up: bool | None
    board_tx: int
    connected: bool
    fault: str = "none"
    sync_gaps: int = 0
    missing_frames: int = 0
    timeline_unknown: int = 0
    timeline_restarts: int = 0


BlockCallback = Callable[[SampleBlock], None]


class DaqClient:
    def __init__(
        self,
        board: str = "192.168.1.50",
        *,
        control_port: int = p.CONTROL_PORT,
        data_port: int = p.DATA_PORT,
        timeout: float = 1.0,
        silent_timeout: float = 2.0,
        bind_address: str = "",
    ) -> None:
        self.board = board
        self.control_port = control_port
        self.data_port = data_port
        self.timeout = timeout
        self.silent_timeout = silent_timeout
        self.bind_address = bind_address
        self.device: p.DeviceInfo | None = None

        self._control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._control.bind((bind_address, 0))
        self._control.settimeout(timeout)

        self._data: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._closing = threading.Event()
        self._lock = threading.Lock()
        self._subscribers: list[BlockCallback] = []

        self._packets = 0
        self._frames = 0
        self._invalid = 0
        self._lost = 0
        self._expected_seq: int | None = None
        self._last_rate = 0
        self._last_packet_at: float | None = None
        self._recent: deque[float] = deque(maxlen=1024)
        self._last_status: dict[str, str] = {}
        self._timeline = TimelineTracker()

    # -- discovery ---------------------------------------------------------

    def hello(self) -> p.DeviceInfo:
        reply = self._request("HELLO")
        info = p.parse_hello(reply)
        self.device = info
        return info

    def connect(self) -> p.DeviceInfo:
        """Query HELLO and start the receive thread."""
        if self._thread is not None:
            return self.device or self.hello()

        info = self.hello()

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        try:
            sock.bind((self.bind_address, self.data_port))
        except OSError as exc:
            sock.close()
            raise DaqError(
                f"cannot bind UDP {self.data_port}: another capture may be running ({exc})"
            ) from exc
        sock.settimeout(0.5)
        self._data = sock

        self._closing.clear()
        self._thread = threading.Thread(target=self._rx_loop, name="daq-rx", daemon=True)
        self._thread.start()
        return info

    # -- control -----------------------------------------------------------

    def _request(self, command: str) -> str:
        try:
            self._control.sendto(p.encode_command(command), (self.board, self.control_port))
            data, _ = self._control.recvfrom(4096)
        except socket.timeout as exc:
            raise DaqError(f"no reply from {self.board}:{self.control_port}") from exc
        except OSError as exc:
            # Windows reports WSAECONNRESET when the ICMP port-unreachable from a
            # missing board arrives; from the operator's point of view that is
            # still "no reply".
            raise DaqError(
                f"no reply from {self.board}:{self.control_port} ({exc})"
            ) from exc
        return data.decode("ascii", errors="replace").strip()

    def start(self, data_port: int | None = None) -> str:
        port = self.data_port if data_port is None else int(data_port)
        reply = self._request(f"START {port}")
        if not reply.startswith("OK START") and port == p.DATA_PORT:
            # Firmware before the optional port only understands plain START.
            reply = self._request("START")
        if not reply.startswith("OK START"):
            raise DaqError(reply)
        with self._lock:
            self._expected_seq = None
            self._timeline.reset_baseline()
        return reply

    def stop(self) -> str:
        reply = self._request("STOP")
        with self._lock:
            self._timeline.reset_baseline()
        return reply

    def status(self) -> dict[str, str]:
        text = self._request("STATUS")
        fields: dict[str, str] = {}
        for token in text.split()[1:]:
            if "=" in token:
                key, value = token.split("=", 1)
                fields[key] = value
        with self._lock:
            self._last_status = fields
        return fields

    def set_rate(self, hz: int) -> str:
        reply = self._request(f"RATE {int(hz)}")
        if not reply.startswith("OK RATE"):
            raise DaqError(reply)
        return reply

    def sig(self, arguments: str = "") -> str:
        """Run a `SIG` subcommand ("" is the status query)."""
        arguments = arguments.strip()
        return self._request("SIG" if not arguments else f"SIG {arguments}")

    # -- shared clock ------------------------------------------------------

    def sync(self, arguments: str = "") -> str:
        """Run a `SYNC` subcommand ("" is the status query)."""
        arguments = arguments.strip()
        return self._request("SYNC" if not arguments else f"SYNC {arguments}")

    def sync_status(self) -> dict[str, str]:
        text = self.sync("status")
        fields: dict[str, str] = {}
        for token in text.split()[1:]:
            if "=" in token:
                key, value = token.split("=", 1)
                fields[key] = value
        return fields

    def sync_role(self, role: str) -> str:
        reply = self.sync(f"role {role}")
        if not reply.startswith("OK SYNC ROLE"):
            raise DaqError(reply)
        try:
            self.device = self.hello()
        except DaqError:
            pass
        return reply

    def sync_arm(self) -> str:
        reply = self.sync("arm")
        if not reply.startswith("OK SYNC ARM"):
            raise DaqError(reply)
        return reply

    def sync_rate(self, hz: int) -> str:
        reply = self.sync(f"rate {int(hz)}")
        if not reply.startswith("OK SYNC RATE"):
            raise DaqError(reply)
        return reply

    # -- digital I/O -------------------------------------------------------

    def dio(self, arguments: str = "") -> str:
        """Run a `DIO` subcommand ("" is the status query)."""
        arguments = str(arguments).strip()
        reply = self._request("DIO" if not arguments else f"DIO {arguments}")
        if reply.startswith("ERR"):
            raise DaqError(reply)
        return reply

    @staticmethod
    def _dio_fields(text: str) -> dict[str, str]:
        fields: dict[str, str] = {}
        for token in text.split()[1:]:
            if "=" in token:
                key, value = token.split("=", 1)
                fields[key] = value
        return fields

    def _dio_state(self, reply: str) -> DioState:
        fields = self._dio_fields(reply)
        try:
            return DioState(
                direction=int(fields["dir"], 16),
                output=int(fields["out"], 16),
                pins=int(fields["in"], 16),
                pull=fields["pull"],
            )
        except (KeyError, ValueError) as exc:
            raise DaqError(f"bad DIO reply: {reply}") from exc

    def dio_status(self) -> DioState:
        return self._dio_state(self.dio("status"))

    def dio_read(self) -> int:
        fields = self._dio_fields(self.dio("read"))
        try:
            return int(fields["in"], 16)
        except (KeyError, ValueError) as exc:
            raise DaqError("bad DIO READ reply") from exc

    def dio_dir(self, mask: int) -> DioState:
        return self._dio_state(self.dio(f"dir {int(mask):04x}"))

    def dio_out(self, mask: int) -> DioState:
        return self._dio_state(self.dio(f"out {int(mask):04x}"))

    def dio_set(self, mask: int) -> DioState:
        return self._dio_state(self.dio(f"set {int(mask):04x}"))

    def dio_clr(self, mask: int) -> DioState:
        return self._dio_state(self.dio(f"clr {int(mask):04x}"))

    def dio_pull(self, mode: str) -> DioState:
        return self._dio_state(self.dio(f"pull {mode}"))

    def dio_reset(self) -> DioState:
        return self._dio_state(self.dio("reset"))

    # -- receive -----------------------------------------------------------

    def subscribe(self, callback: BlockCallback) -> None:
        with self._lock:
            if callback not in self._subscribers:
                self._subscribers.append(callback)

    def unsubscribe(self, callback: BlockCallback) -> None:
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    def _rx_loop(self) -> None:
        assert self._data is not None
        while not self._closing.is_set():
            try:
                data, _ = self._data.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break

            now = time.monotonic()
            try:
                header, payload = p.decode_packet(data)
                values = p.unpack_frames(payload, header.channels, header.frames)
                dio = (
                    p.unpack_dio_frames(payload, header.channels, header.frames)
                    if header.version >= 6
                    else None
                )
            except p.ProtocolError:
                with self._lock:
                    self._invalid += 1
                continue

            block = SampleBlock(
                sequence=header.sequence,
                timestamp_ms=header.timestamp_ms,
                sample_rate_hz=header.sample_rate_hz,
                channels=header.channels,
                frames=header.frames,
                values=values,
                payload=payload,
                sync_tick=header.sync_tick,
                role=header.role_name,
                dio=dio,
            )

            with self._lock:
                previous = self._expected_seq
                if previous is None:
                    self._expected_seq = (header.sequence + 1) & 0xFFFFFFFF
                else:
                    gap = (header.sequence - previous) & 0xFFFFFFFF
                    if gap:
                        self._lost += gap
                    self._expected_seq = (header.sequence + 1) & 0xFFFFFFFF
                self._timeline.update(
                    sync_tick=header.sync_tick,
                    tick_valid=bool(header.tick_valid and header.sync_tick is not None),
                    frames=header.frames,
                    timestamp_ms=header.timestamp_ms,
                    sequence=header.sequence,
                    sample_rate_hz=header.sample_rate_hz,
                    role=header.role_name,
                )
                self._packets += 1
                self._frames += header.frames
                self._last_rate = header.sample_rate_hz
                self._last_packet_at = now
                self._recent.append(now)
                subscribers = tuple(self._subscribers)

            for callback in subscribers:
                try:
                    callback(block)
                except Exception:  # a bad subscriber must not kill the receive loop
                    continue

    # -- state -------------------------------------------------------------

    def snapshot(self) -> ClientStats:
        with self._lock:
            now = time.monotonic()
            silent = float("inf") if self._last_packet_at is None else now - self._last_packet_at
            if len(self._recent) >= 2:
                span = self._recent[-1] - self._recent[0]
                pps = (len(self._recent) - 1) / span if span > 0 else 0.0
            else:
                pps = 0.0
            link_value = self._last_status.get("link")
            return ClientStats(
                packets=self._packets,
                frames=self._frames,
                invalid=self._invalid,
                lost=self._lost,
                pps=pps,
                rate_hz=self._last_rate,
                silent_s=silent,
                link_up=None if link_value is None else link_value == "up",
                board_tx=int(self._last_status.get("tx", "0") or 0),
                connected=bool(
                    self._last_packet_at is not None and silent < self.silent_timeout
                ),
                fault=self._last_status.get("fault", "none"),
                sync_gaps=self._timeline.gap_events,
                missing_frames=self._timeline.missing_frames,
                timeline_unknown=self._timeline.unknown_events,
                timeline_restarts=self._timeline.restart_events,
            )

    def close(self) -> None:
        self._closing.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._data is not None:
            self._data.close()
            self._data = None
        self._control.close()

    def __enter__(self) -> "DaqClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
