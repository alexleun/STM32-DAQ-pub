"""Command interpreter shared by the console pane and, where sensible, the CLI.

Keeping one implementation means a command typed in the window behaves exactly
like the same command in a terminal, including its error messages.
"""
from __future__ import annotations

import time
from typing import Callable

from .client import DaqClient, DaqError
from .session import Session, SessionError

HELP_TEXT = """\
help                      this list
info                      board identity, rate and channel names
status                    stream counters and recording state
rate <hz>                 set trigger rate (10000/5000/2000/1000)
sync status               clock role, tick, latch epoch and offsets
sync role <r>             set standalone, master or slave
sync arm                  pulse SYNC on the master and latch the tick
sync rate <hz>            set or label the shared clock rate
sig [args]                PA4 signal generator: status, on, off, wave,
                          freq, amp, offset, reset
dio [args]                16-bit DIO: status, dir, out, set, clr, read,
                          pull, reset (16-bit hex masks)
stream start|stop         start or stop sample streaming
capture [start] [secs]    start a recording, optionally auto-stop
capture stop              stop the recording
mark <text>               add a marker to the current recording
stop                      stop streaming and any recording"""


class Interpreter:
    def __init__(
        self,
        client: DaqClient,
        session: Session,
        *,
        schedule: Callable[[float, Callable[[], None]], None] | None = None,
        on_change: Callable[[], None] | None = None,
    ) -> None:
        self.client = client
        self.session = session
        self.schedule = schedule
        self.on_change = on_change
        self._streaming = False
        self._clock: dict | None = None

    @property
    def streaming(self) -> bool:
        return self._streaming

    # -- entry point -------------------------------------------------------

    def execute(self, line: str) -> str:
        text = line.strip()
        if not text:
            return ""
        parts = text.split()
        command = parts[0].lower()

        try:
            if command == "help":
                return HELP_TEXT
            if command == "info":
                return self._info()
            if command == "status":
                return self._status()
            if command == "rate":
                return self._rate(parts[1:])
            if command == "sig":
                return self._sig(parts[1:])
            if command == "dio":
                return self._dio(parts[1:])
            if command == "sync":
                return self._sync(parts[1:])
            if command == "stream":
                return self._stream(parts[1:])
            if command == "capture":
                return self._capture(parts[1:])
            if command == "mark":
                return self._mark(text[4:].strip())
            if command == "stop":
                return self._stop_all()
        except DaqError as exc:
            text = str(exc)
            return text if text.startswith("ERR") else f"ERR {text}"
        except SessionError as exc:
            text = str(exc)
            return text if text.startswith("ERR") else f"ERR {text}"

        return f"ERR unknown command '{parts[0]}' (type help)"

    # -- commands ----------------------------------------------------------

    def _info(self) -> str:
        device = self.client.device
        if device is None:
            device = self.client.hello()
        lines = [
            f"device   : {device.name} fw={device.firmware} proto={device.proto}",
            f"board    : {device.board}  channels={device.channels} frames={device.frames}",
            f"rate     : {device.rate_hz} Hz",
            f"clock    : {getattr(device, 'clock_role', 'standalone')}",
            "channels : " + ", ".join(device.names),
        ]
        return "\n".join(lines)

    def _status(self) -> str:
        stats = self.client.snapshot()
        recording = "on" if self.session.recording else "off"
        line = (
            f"stream={'on' if self._streaming else 'off'} packets={stats.packets} "
            f"frames={stats.frames} pps={stats.pps:.1f} invalid={stats.invalid} "
            f"lost={stats.lost} gap={stats.sync_gaps} "
            f"missing={stats.missing_frames} unknown={stats.timeline_unknown} "
            f"rate={stats.rate_hz} port={self.client.data_port} "
            f"recording={recording}"
        )
        if self.session.recording:
            line += f" elapsed={self.session.elapsed_s:.3f}s folder={self.session.folder}"
        return line

    def _rate(self, arguments: list[str]) -> str:
        if not arguments:
            stats = self.client.snapshot()
            return f"OK rate {stats.rate_hz} Hz"
        try:
            requested = int(arguments[0])
        except ValueError:
            return "ERR rate expects 10000, 5000, 2000 or 1000"
        reply = self.client.set_rate(requested)
        self._changed()
        return reply

    def _sig(self, arguments: list[str]) -> str:
        return self.client.sig(" ".join(arguments))

    def _dio(self, arguments: list[str]) -> str:
        return self.client.dio(" ".join(arguments))

    def _sync(self, arguments: list[str]) -> str:
        action = arguments[0].lower() if arguments else "status"
        if action == "status":
            fields = self.client.sync_status()
            order = ("role", "tick", "latched", "epoch", "armed", "rate", "meas", "lost")
            return " ".join(f"{key}={fields[key]}" for key in order if key in fields)
        if action == "role":
            if len(arguments) < 2:
                return "ERR sync role expects standalone, master or slave"
            reply = self.client.sync_role(arguments[1])
            self._clock = None
            self._changed()
            return reply
        if action == "arm":
            before = self.client.sync_status()
            reply = self.client.sync_arm()
            self._clock = None
            deadline = time.monotonic() + 0.5
            after = before
            while time.monotonic() < deadline:
                after = self.client.sync_status()
                try:
                    if int(after.get("epoch", "0")) > int(before.get("epoch", "0")):
                        break
                except ValueError:
                    break
                time.sleep(0.02)
            role = after.get("role", "standalone")
            latched = after.get("latched", "no")
            fresh = latched.isdigit()
            self._clock = {
                "role": role,
                "master": self.client.board if role == "master" else None,
                "armed": fresh,
                "latched_tick": int(latched) if fresh else None,
                "offset_ticks": 0 if role == "master" else None,
            }
            return reply
        if action == "rate":
            if len(arguments) < 2:
                return "ERR sync rate expects 10000, 5000, 2000 or 1000"
            try:
                hz = int(arguments[1])
            except ValueError:
                return "ERR sync rate expects 10000, 5000, 2000 or 1000"
            reply = self.client.sync_rate(hz)
            self._changed()
            return reply
        return "ERR sync expects status, role, arm or rate"

    def _stream(self, arguments: list[str]) -> str:
        action = arguments[0].lower() if arguments else ""
        if action == "start":
            reply = self.client.start()
            self._streaming = True
            self._changed()
            return reply
        if action == "stop":
            reply = self.client.stop()
            self._streaming = False
            self._changed()
            return reply
        return "ERR stream expects start or stop"

    def _capture(self, arguments: list[str]) -> str:
        if arguments and arguments[0].lower() == "stop":
            return self._stop_capture()

        seconds = 0.0
        if arguments and arguments[0].lower() == "start":
            arguments = arguments[1:]
        if arguments:
            try:
                seconds = float(arguments[0])
            except ValueError:
                return "ERR capture expects an optional duration in seconds"
            if seconds < 0:
                return "ERR capture duration must be positive"

        if not self._streaming:
            self.client.start()
            self._streaming = True

        folder = self.session.start(clock=self._clock)
        if seconds > 0:
            if self.schedule is None:
                self._stop_capture()
                return "ERR auto-stop unsupported in this front end"
            self.schedule(seconds, self._scheduled_stop)
        self._changed()
        return f"OK capture {folder}"

    def _scheduled_stop(self) -> None:
        try:
            if self.session.recording:
                self._stop_capture()
        except SessionError:
            pass

    def _stop_capture(self) -> str:
        if not self.session.recording:
            return "ERR capture is not running"
        summary = self.session.stop()
        counts = summary.get("counts", {})
        self._changed()
        return (
            f"OK capture stopped: {counts.get('blocks', 0)} blocks, "
            f"{summary.get('duration_s', 0.0):.2f} s"
        )

    def _mark(self, text: str) -> str:
        if not text:
            return "ERR mark expects text"
        when = self.session.mark(text)
        self._changed()
        return f"OK mark {when:.3f}s {text}"

    def _stop_all(self) -> str:
        messages = []
        if self.session.recording:
            messages.append(self._stop_capture())
        if self._streaming:
            messages.append(self.client.stop())
            self._streaming = False
        self._changed()
        return "; ".join(messages) if messages else "OK already stopped"

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()
