"""A loopback stand-in for the DAQ board.

The simulator answers the same control commands as the firmware and emits real
v4 packets, so the window, the CLI and the tests can run with no hardware. It is
also what produces the screenshots and the demo mode.
"""
from __future__ import annotations

import argparse
import math
import re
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
    role: str = "standalone"
    tick: int = 0
    latched: int | None = None
    epoch: int = 0
    arm_pending: bool = False
    arm_fired: bool = False
    nominal_rate: int = p.RATE_PRESETS[0]
    dio_dir: int = 0
    dio_out: int = 0
    dio_pull: str = "down"
    dio_ext_mask: int = 0
    dio_ext_value: int = 0
    drop_packets: int = 0


class _SyncBus:
    """Process-wide stand-in for the CLK/SYNC wire between simulated boards."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._listeners: list["Simulator"] = []

    def register(self, sim: "Simulator") -> None:
        with self._lock:
            if sim not in self._listeners:
                self._listeners.append(sim)

    def unregister(self, sim: "Simulator") -> None:
        with self._lock:
            if sim in self._listeners:
                self._listeners.remove(sim)

    def pulse(self) -> None:
        with self._lock:
            listeners = tuple(self._listeners)
        for sim in listeners:
            sim.receive_sync_pulse()


_SYNC_BUS = _SyncBus()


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
        protocol_version: int | None = None,
    ) -> None:
        self.host = host
        self.data_port = data_port
        self.frames = frames
        self.channels = channels
        self.board_name = board_name
        self.protocol_version = p.PROTOCOL_VERSION if protocol_version is None else int(protocol_version)
        self._state = _State(rate_hz=rate_hz)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._started_at = time.monotonic()

        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind((host, control_port))
        self.control_port = self._socket.getsockname()[1]
        _SYNC_BUS.register(self)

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
        _SYNC_BUS.unregister(self)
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

    @property
    def role(self) -> str:
        with self._lock:
            return self._state.role

    @property
    def tick(self) -> int:
        with self._lock:
            return self._state.tick

    def set_dio_inputs(self, mask: int, value: int = 0) -> None:
        """Inject external drivers on DIO input pins for tests."""
        with self._lock:
            self._state.dio_ext_mask = int(mask) & 0xFFFF
            self._state.dio_ext_value = int(value) & 0xFFFF

    def inject_sync_gap(self, blocks: int) -> None:
        """Test hook: advance tick/time as if ``blocks`` local blocks were omitted.

        Sequence numbers stay contiguous, modelling a local acquisition/ring/TX
        timeline gap that is invisible to the UDP sequence-gap counter.
        """
        blocks = int(blocks)
        if blocks <= 0:
            return
        with self._lock:
            state = self._state
            frames = blocks * self.frames
            state.tick = (state.tick + frames) & 0xFFFFFFFF
            state.sample_index += frames
            state.board_ms = (
                state.board_ms + round(frames * 1000.0 / state.rate_hz)
            ) & 0xFFFFFFFF

    def drop_next_packets(self, count: int) -> None:
        """Test hook: drop the next ``count`` packets on the wire.

        Sequence, tick and sample time still advance, modelling network loss.
        """
        with self._lock:
            self._state.drop_packets = max(0, int(count))

    def hello_text(self) -> str:
        with self._lock:
            state = self._state
            dio_cap = f"dio={p.DIO_BITS} " if self.protocol_version >= 6 else ""
            lines = [
                f"HELLO {self.board_name} fw=sim-1.0 proto={self.protocol_version} "
                f"ch={self.channels} frames={self.frames} rate={state.rate_hz} "
                f"{dio_cap}board={self.host} clock={state.role} "
                f"up={int(time.monotonic() - self._started_at)}s"
            ]
            names = p.LAYOUTS.get(self.protocol_version, p.LAYOUTS[4])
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
                        f"tx={state.tx_packets} skip=0 test_skip=0 "
                        f"pbuf_alloc_fail=0 udp_send_fail=0 link_unavailable=0 "
                        f"channels={self.channels} "
                        f"rate={state.rate_hz} "
                        f"port={state.dest[1] if state.dest else self.data_port} "
                        f"clock={state.role} tick={state.tick} fault=none"
                    )
                elif upper.startswith("RATE "):
                    requested = command[5:].strip()
                    try:
                        rate = int(requested)
                    except ValueError:
                        rate = 0
                    if state.role == "slave":
                        reply = "ERR RATE (the master owns the rate)"
                    elif state.streaming:
                        reply = "ERR RATE BUSY"
                    elif rate not in p.RATE_PRESETS:
                        reply = "ERR RATE (10000, 5000, 2000, 1000)"
                    else:
                        state.rate_hz = rate
                        state.nominal_rate = rate
                        reply = f"OK RATE {rate}"
                elif upper == "SYNC" or upper.startswith("SYNC "):
                    reply = self._sync(command[4:].strip(), state)
                elif upper == "SIG" or upper.startswith("SIG "):
                    reply = self._sig(command[3:].strip(), state)
                elif upper == "DIO" or upper.startswith("DIO "):
                    reply = self._dio(command[3:].strip(), state)
                elif command:
                    reply = "ERR UNKNOWN"

        if hello:
            reply = self.hello_text()

        if reply is not None:
            self._socket.sendto(reply.encode("ascii"), addr)

    # -- shared clock ------------------------------------------------------

    def receive_sync_pulse(self) -> None:
        with self._lock:
            state = self._state
            if state.role != "slave":
                return
            state.latched = state.tick
            state.epoch += 1

    def _sync_status(self, state: _State) -> str:
        latched = "no" if state.latched is None else str(state.latched)
        return (
            f"SYNC role={state.role} tick={state.tick} latched={latched} "
            f"epoch={state.epoch} armed={'yes' if state.epoch else 'no'} "
            f"rate={state.nominal_rate} meas={state.nominal_rate} lost=no"
        )

    def _sync(self, args: str, state: _State) -> str:
        parts = args.split()
        if not parts or parts[0].lower() == "status":
            return self._sync_status(state)

        command = parts[0].lower()
        if command == "role":
            if len(parts) != 2 or parts[1].lower() not in p.ROLE_NAMES:
                return "ERR SYNC ROLE (standalone|master|slave)"
            state.streaming = False
            state.role = parts[1].lower()
            state.tick = 0
            state.latched = None
            state.epoch = 0
            state.arm_pending = False
            return f"OK SYNC ROLE {state.role} counters reset"
        if command == "arm":
            if state.role != "master":
                return "ERR SYNC ARM (only the master can arm)"
            state.arm_pending = True
            return "OK SYNC ARM pending"
        if command == "rate":
            if len(parts) != 2:
                return "ERR SYNC RATE <hz>"
            try:
                hz = int(parts[1])
            except ValueError:
                return "ERR SYNC RATE (10000, 5000, 2000, 1000)"
            if state.role == "slave":
                state.nominal_rate = hz
                return f"OK SYNC RATE {hz} (slave label)"
            if state.streaming:
                return "ERR SYNC RATE BUSY"
            if hz not in p.RATE_PRESETS:
                return "ERR SYNC RATE (10000, 5000, 2000, 1000)"
            state.rate_hz = hz
            state.nominal_rate = hz
            return f"OK SYNC RATE {hz}"
        return "ERR SYNC (status|role|arm|rate)"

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

    # -- digital I/O -------------------------------------------------------

    @staticmethod
    def _dio_mask(text: str) -> int | None:
        if not re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{1,4}", text):
            return None
        return int(text, 16)

    @staticmethod
    def _dio_pins(state: _State) -> int:
        pins = 0
        for bit in range(16):
            mask = 1 << bit
            if state.dio_dir & mask:
                if state.dio_out & mask:
                    pins |= mask
            elif state.dio_ext_mask & mask:
                if state.dio_ext_value & mask:
                    pins |= mask
            elif state.dio_pull == "up":
                pins |= mask
        return pins

    def _dio_status(self, state: _State) -> str:
        return (
            f"DIO dir={state.dio_dir:04x} out={state.dio_out:04x} "
            f"in={self._dio_pins(state):04x} pull={state.dio_pull}"
        )

    def _dio(self, args: str, state: _State) -> str:
        parts = args.split()
        if not parts:
            return self._dio_status(state)

        command = parts[0].lower()
        if command == "status":
            return self._dio_status(state) if len(parts) == 1 else "ERR DIO"
        if command == "read":
            if len(parts) != 1:
                return "ERR DIO"
            return f"DIO in={self._dio_pins(state):04x}"
        if command == "reset":
            if len(parts) != 1:
                return "ERR DIO"
            state.dio_dir = 0
            state.dio_out = 0
            state.dio_pull = "down"
            return "OK " + self._dio_status(state)
        if len(parts) != 2:
            return "ERR DIO"

        argument = parts[1]
        if command in ("dir", "out", "set", "clr"):
            mask = self._dio_mask(argument)
            if mask is None:
                return "ERR DIO"
            if command == "dir":
                state.dio_dir = mask
            elif command == "out":
                state.dio_out = mask
            elif command == "set":
                state.dio_out |= mask
            else:
                state.dio_out &= (~mask) & 0xFFFF
        elif command == "pull":
            mode = argument.lower()
            if mode not in ("down", "up", "none"):
                return "ERR DIO"
            state.dio_pull = mode
        else:
            return "ERR DIO"
        return "OK " + self._dio_status(state)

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
        dio_frames = []
        for _ in range(self.frames):
            seconds = state.sample_index / state.rate_hz
            frames.append(
                tuple(
                    self._value(channel, state.sample_index, seconds)
                    for channel in range(self.channels)
                )
            )
            dio_frames.append(self._dio_pins(state))
            state.sample_index += 1

        state.tick += self.frames
        if state.arm_pending:
            state.arm_pending = False
            state.latched = state.tick
            state.epoch += 1
            state.arm_fired = True

        flags = (
            p.FLAG_STREAMING
            | (p.FLAG_TICK_VALID if self.protocol_version >= 5 else 0)
            | (p.ROLE_NAMES.index(state.role) << p.ROLE_SHIFT)
        )
        packet = p.build_packet(
            sequence=state.sequence,
            timestamp_ms=state.board_ms,
            sample_rate_hz=state.rate_hz,
            values=frames,
            version=self.protocol_version,
            flags=flags,
            sync_tick=state.tick if self.protocol_version >= 5 else None,
            dio=dio_frames if self.protocol_version >= 6 else None,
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
                    packet = self._build_block(state)
                    if state.drop_packets > 0:
                        state.drop_packets -= 1
                    else:
                        packets.append(packet)
                dest = state.dest
                fired = state.arm_fired
                state.arm_fired = False
                next_send += catch_up * period
                if next_send < now:
                    next_send = now + period

            if fired:
                _SYNC_BUS.pulse()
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
