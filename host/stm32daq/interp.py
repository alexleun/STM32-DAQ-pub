"""Command interpreter shared by the console pane and, where sensible, the CLI.

Keeping one implementation means a command typed in the window behaves exactly
like the same command in a terminal, including its error messages.
"""
from __future__ import annotations

from typing import Callable

from .client import DaqClient, DaqError
from .session import Session, SessionError

HELP_TEXT = """\
help                      this list
info                      board identity, rate and channel names
status                    stream counters and recording state
rate <hz>                 set trigger rate (10000/5000/2000/1000)
sig [args]                PA4 signal generator: status, on, off, wave,
                          freq, amp, offset, reset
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
            "channels : " + ", ".join(device.names),
        ]
        return "\n".join(lines)

    def _status(self) -> str:
        stats = self.client.snapshot()
        recording = "on" if self.session.recording else "off"
        line = (
            f"stream={'on' if self._streaming else 'off'} packets={stats.packets} "
            f"frames={stats.frames} pps={stats.pps:.1f} invalid={stats.invalid} "
            f"lost={stats.lost} rate={stats.rate_hz} port={self.client.data_port} "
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

        folder = self.session.start()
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
