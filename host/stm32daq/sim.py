"""A loopback stand-in for the DAQ board.

The simulator answers the same control commands as the firmware and emits real
v4 packets, so the window, the CLI and the tests can run with no hardware. It is
also what produces the screenshots and the demo mode.
"""
from __future__ import annotations

import argparse
import math
import select
import socket
import threading
import time
from dataclasses import dataclass

from . import protocol as p


@dataclass
class _State:
    streaming: bool = False
    dest: tuple[str, int] | None = None
    rate_hz: int = p.RATE_PRESETS[0]
    sequence: int = 0
    tx_packets: int = 0
    board_ms: int = 0
    sample_index: int = 0
    sig_wave: str = "sine"
    sig_freq_mhz: int = 1000000
    sig_amp: int = 1241
    sig_offset: int = 2048
    sig_on: bool = False


class Simulator:
    """UDP simulator bound to a control port, streaming to a fixed data port."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        control_port: int = p.CONTROL_PORT,
        data_port: int = p.DATA_PORT,
        rate_hz: int = p.RATE_PRESETS[0],
        frames: int = p.FRAMES_V4,
        channels: int = len(p.LAYOUTS[4]),
        board_name: str = "sim",
    ) -> None:
        self.host = host
        self.data_port = data_port
        self.frames = frames
        self.channels = channels
        self.board_name = board_name
        self._state = _State(rate_hz=rate_hz)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._started_at = time.monotonic()

        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind((host, control_port))
        self.control_port = self._socket.getsockname()[1]

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> "Simulator":
        if self._thread is not None:
            return self
        self._started_at = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="daq-sim", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._socket.close()

    def __enter__(self) -> "Simulator":
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.stop()

    # -- control plane -----------------------------------------------------

    @property
    def rate_hz(self) -> int:
        with self._lock:
            return self._state.rate_hz

    @property
    def streaming(self) -> bool:
        with self._lock:
            return self._state.streaming

    def hello_text(self) -> str:
        with self._lock:
            state = self._state
            lines = [
                f"HELLO {self.board_name} fw=sim-1.0 proto={p.PROTOCOL_VERSION} "
                f"ch={self.channels} frames={self.frames} rate={state.rate_hz} "
                f"board={self.host} up={int(time.monotonic() - self._started_at)}s"
            ]
            names = p.LAYOUTS.get(p.PROTOCOL_VERSION, p.LAYOUTS[4])
            for index in range(self.channels):
                name = names[index] if index < len(names) else f"CH{index}"
                unit = "raw" if name == "TEMP" else "V"
                scale = 0 if name == "TEMP" else 811
                lines.append(f"CH {index} {name} {unit} {scale}")
        lines.append("CHEND")
        return "\n".join(lines)

    def _handle(self, data: bytes, addr: tuple[str, int]) -> None:
        command = data.decode("ascii", errors="replace").strip()
        upper = command.upper()
        reply: str | None = None

        with self._lock:
            state = self._state
            if upper == "HELLO" or upper == "INFO":
                reply = None  # built outside the lock below
                hello = True
            else:
                hello = False
                if upper == "START" or upper.startswith("START "):
                    port = self.data_port
                    if upper.startswith("START "):
                        try:
                            requested = int(command[6:].strip())
                        except ValueError:
                            requested = 0
                        if 1024 <= requested <= 65535:
                            port = requested
                        else:
                            reply = "ERR PORT"
                    if reply is None:
                        state.dest = (addr[0], port)
                        state.streaming = True
                        reply = f"OK START {addr[0]}:{port}"
                elif upper == "STOP":
                    state.streaming = False
                    reply = "OK STOP"
                elif upper == "STATUS":
                    reply = (
                        f"STATUS link=up stream={'on' if state.streaming else 'off'} "
                        f"tx={state.tx_packets} skip=0 channels={self.channels} "
                        f"rate={state.rate_hz} "
                        f"port={state.dest[1] if state.dest else self.data_port}"
                    )
                elif upper.startswith("RATE "):
                    requested = command[5:].strip()
                    try:
                        rate = int(requested)
                    except ValueError:
                        rate = 0
                    if state.streaming:
                        reply = "ERR RATE BUSY"
                    elif rate not in p.RATE_PRESETS:
                        reply = "ERR RATE (10000, 5000, 2000, 1000)"
                    else:
                        state.rate_hz = rate
                        reply = f"OK RATE {rate}"
                elif upper == "SIG" or upper.startswith("SIG "):
                    reply = self._sig(command[3:].strip(), state)
                elif command:
                    reply = "ERR UNKNOWN"

        if hello:
            reply = self.hello_text()

        if reply is not None:
            self._socket.sendto(reply.encode("ascii"), addr)

    # -- signal generator --------------------------------------------------

    WAVES = ("sine", "triangle", "ramp", "square", "saw", "dc")

    def _sig_status(self, state: _State) -> str:
        return (
            f"SIG state={'on' if state.sig_on else 'off'} wave={state.sig_wave} "
            f"freq={state.sig_freq_mhz // 1000}.{state.sig_freq_mhz % 1000:03d} "
            f"amp={state.sig_amp} offset={state.sig_offset}"
        )

    def _sig(self, args: str, state: _State) -> str:
        parts = args.split()
        if not parts or parts[0].lower() == "status":
            return self._sig_status(state)

        command = parts[0].lower()
        if command == "on":
            state.sig_on = True
            return "OK " + self._sig_status(state)
        if command == "off":
            state.sig_on = False
            return "OK " + self._sig_status(state)
        if command == "reset":
            state.sig_wave = "sine"
            state.sig_freq_mhz = 1000000
            state.sig_amp = 1241
            state.sig_offset = 2048
            state.sig_on = False
            return "OK " + self._sig_status(state)
        if len(parts) != 2:
            return "ERR SIG expects on, off, wave, freq, amp, offset, reset or status"

        argument = parts[1]
        if command == "wave":
            if argument.lower() not in self.WAVES:
                return "ERR SIG wave expects sine, triangle, ramp, square, saw or dc"
            state.sig_wave = argument.lower()
        elif command == "freq":
            try:
                mhz = int(round(float(argument) * 1000.0))
            except ValueError:
                return "ERR SIG freq expects 1.000-10000.000 Hz"
            if not 1000 <= mhz <= 10_000_000:
                return "ERR SIG freq expects 1.000-10000.000 Hz"
            state.sig_freq_mhz = mhz
        elif command in ("amp", "offset"):
            try:
                value = int(argument)
            except ValueError:
                value = -1
            if command == "amp":
                if not 0 <= value <= 2047:
                    return "ERR SIG amp 0-2047 and offset +/- amp within 0-4095"
                if state.sig_offset + value > 4095 or state.sig_offset - value < 0:
                    return "ERR SIG amp 0-2047 and offset +/- amp within 0-4095"
                state.sig_amp = value
            else:
                if not 0 <= value <= 4095:
                    return "ERR SIG offset 0-4095 and offset +/- amp within 0-4095"
                if value + state.sig_amp > 4095 or value - state.sig_amp < 0:
                    return "ERR SIG offset 0-4095 and offset +/- amp within 0-4095"
                state.sig_offset = value
        else:
            return "ERR SIG expects on, off, wave, freq, amp, offset, reset or status"

        return "OK " + self._sig_status(state)

    # -- data plane --------------------------------------------------------

    def _value(self, channel: int, sample_index: int, seconds: float) -> int:
        if channel == 15:  # VREFINT: slow drift, not a fast alias
            return 1492 + int(2.0 * math.sin(seconds * 0.3))
        if channel == 16:  # temperature
            return 935 + int(1.5 * math.sin(seconds * 0.1))
        if channel == 0:  # triangle, easy to recognise in the trend
            fraction = (seconds * 0.2) % 1.0
            triangle = 4.0 * abs(fraction - 0.5) - 1.0
            return int(2048.0 + 1200.0 * triangle)
        frequency = 0.05 + 0.03 * channel
        amplitude = 400.0 + 60.0 * (channel % 8)
        value = 2048.0 + amplitude * math.sin(
            2.0 * math.pi * frequency * seconds + channel * 0.7
        )
        return int(min(4095.0, max(0.0, value)))

    def _build_block(self, state: _State) -> bytes:
        frames = []
        for _ in range(self.frames):
            seconds = state.sample_index / state.rate_hz
            frames.append(
                tuple(
                    self._value(channel, state.sample_index, seconds)
                    for channel in range(self.channels)
                )
            )
            state.sample_index += 1

        packet = p.build_packet(
            sequence=state.sequence,
            timestamp_ms=state.board_ms,
            sample_rate_hz=state.rate_hz,
            values=frames,
        )
        state.sequence += 1
        state.tx_packets += 1
        state.board_ms += round(self.frames * 1000.0 / state.rate_hz)
        return packet

    def _run(self) -> None:
        next_send = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            timeout = max(0.0, min(next_send - now, 0.05))
            try:
                readable, _, _ = select.select([self._socket], [], [], timeout)
            except OSError:
                break

            if readable:
                try:
                    data, addr = self._socket.recvfrom(2048)
                except OSError:
                    break
                self._handle(data, addr)

            with self._lock:
                state = self._state
                period = self.frames / state.rate_hz
                if not state.streaming or state.dest is None:
                    next_send = time.monotonic() + period
                    continue
                now = time.monotonic()
                if now < next_send:
                    continue
                # The simulator shares a process with the UI in demo mode, so it
                # may be scheduled late. Catch up rather than drifting, with a
                # bound so a long stall does not produce a huge burst.
                behind = int((now - next_send) / period) + 1
                catch_up = max(1, min(behind, 8))
                packets = []
                for _ in range(catch_up):
                    packets.append(self._build_block(state))
                dest = state.dest
                next_send += catch_up * period
                if next_send < now:
                    next_send = now + period

            for packet in packets:
                try:
                    self._socket.sendto(packet, dest)
                except OSError:
                    pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="STM32-DAQ protocol simulator")
    parser.add_argument("--host", default="127.0.0.1", help="bind address")
    parser.add_argument("--port", type=int, default=p.CONTROL_PORT, help="control port")
    parser.add_argument("--data-port", type=int, default=p.DATA_PORT, help="data port on the host")
    parser.add_argument("--rate", type=int, default=p.RATE_PRESETS[0], choices=p.RATE_PRESETS)
    parser.add_argument("--duration", type=float, default=0.0, help="run seconds, 0 = until Ctrl+C")
    args = parser.parse_args(argv)

    sim = Simulator(
        host=args.host,
        control_port=args.port,
        data_port=args.data_port,
        rate_hz=args.rate,
    ).start()
    print(f"simulator {args.host}:{sim.control_port} -> data :{args.data_port} rate={args.rate}")
    try:
        if args.duration > 0:
            time.sleep(args.duration)
        else:
            while True:
                time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        sim.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
