"""Wire format for the STM32-DAQ UDP protocol.

One data packet is a little-endian header followed by frame-major, unsigned
16-bit samples. Versions 1-4 use a 28-byte header; versions 5 and 6 use a
32-byte header that appends ``sync_tick``. Version 6 also appends a trailer of
40 little-endian ``uint16`` DIO words (one per frame, bit N = DIOn/PE n) after
the analog payload. The decoder reads ``version``/``header_len`` and keeps
accepting the legacy layouts.

Control replies (``HELLO``) are line-oriented ASCII.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

MAGIC = b"DAQ1"
HEADER_FMT_V4 = "<4sBBHIIIHHHH"
HEADER_FMT_V5 = "<4sBBHIIIHHHHI"
HEADER_LEN_V4 = struct.calcsize(HEADER_FMT_V4)
HEADER_LEN_V5 = struct.calcsize(HEADER_FMT_V5)
HEADER_LEN = HEADER_LEN_V5
PROTOCOL_VERSION = 6
DIO_BITS = 16
CONTROL_PORT = 5000
DATA_PORT = 5001
FRAMES_V4 = 40

# flags: bit 0 streaming, bit 1 sync_tick valid, bits 2-3 clock role.
FLAG_STREAMING = 0x0001
FLAG_TICK_VALID = 0x0002
ROLE_SHIFT = 2
ROLE_NAMES = ("standalone", "master", "slave")

assert HEADER_LEN_V4 == 28
assert HEADER_LEN_V5 == 32


class ProtocolError(ValueError):
    """Raised when a packet or control reply does not match the protocol."""


def _build_crc_table() -> tuple[int, ...]:
    table = []
    for index in range(256):
        crc = index << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else (crc << 1) & 0xFFFF
        table.append(crc)
    return tuple(table)


_CRC_TABLE = _build_crc_table()


def crc16_ccitt(data: bytes | bytearray | memoryview) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xorout."""
    crc = 0xFFFF
    for byte in data:
        crc = ((crc << 8) ^ _CRC_TABLE[((crc >> 8) ^ byte) & 0xFF]) & 0xFFFF
    return crc


@dataclass(frozen=True)
class PacketHeader:
    magic: bytes
    version: int
    header_len: int
    flags: int
    sequence: int
    timestamp_ms: int
    sample_rate_hz: int
    channels: int
    frames: int
    payload_bytes: int
    crc16: int
    sync_tick: int | None = None

    @property
    def streaming(self) -> bool:
        return bool(self.flags & FLAG_STREAMING)

    @property
    def tick_valid(self) -> bool:
        return bool(self.flags & FLAG_TICK_VALID)

    @property
    def sync_role(self) -> int:
        return (self.flags >> ROLE_SHIFT) & 0x3

    @property
    def role_name(self) -> str:
        role = self.sync_role
        return ROLE_NAMES[role] if role < len(ROLE_NAMES) else "unknown"


def parse_header(data: bytes, offset: int = 0) -> PacketHeader:
    if len(data) - offset < 8:
        raise ProtocolError("short header")
    header_len = data[offset + 5]
    fmt = HEADER_FMT_V5 if header_len >= HEADER_LEN_V5 else HEADER_FMT_V4
    size = struct.calcsize(fmt)
    if len(data) - offset < size:
        raise ProtocolError("short header")
    fields = struct.unpack_from(fmt, data, offset)
    if header_len >= HEADER_LEN_V5:
        return PacketHeader(*fields)
    return PacketHeader(*fields, sync_tick=None)


def build_header(
    *,
    version: int,
    sequence: int,
    timestamp_ms: int,
    sample_rate_hz: int,
    channels: int,
    frames: int,
    payload_bytes: int,
    crc16: int,
    flags: int | None = None,
    header_len: int | None = None,
    sync_tick: int | None = None,
) -> bytes:
    if header_len is None:
        header_len = HEADER_LEN_V5 if version >= 5 else HEADER_LEN_V4
    if flags is None:
        flags = FLAG_STREAMING | (FLAG_TICK_VALID if version >= 5 else 0)
    values = (
        MAGIC,
        version,
        header_len,
        flags,
        sequence,
        timestamp_ms,
        sample_rate_hz,
        channels,
        frames,
        payload_bytes,
        crc16,
    )
    if header_len >= HEADER_LEN_V5:
        return struct.pack(HEADER_FMT_V5, *values, 0 if sync_tick is None else sync_tick)
    return struct.pack(HEADER_FMT_V4, *values)


def decode_packet(data: bytes, *, validate_crc: bool = True) -> tuple[PacketHeader, bytes]:
    """Validate and split one datagram into (header, payload)."""
    header = parse_header(data)
    if header.magic != MAGIC:
        raise ProtocolError("bad magic")
    if header.version < 1 or header.version > PROTOCOL_VERSION:
        raise ProtocolError("unknown version")
    expected_len = HEADER_LEN_V5 if header.version >= 5 else HEADER_LEN_V4
    if header.header_len != expected_len:
        raise ProtocolError("bad header length")
    if header.frames == 0 or header.channels == 0:
        raise ProtocolError("empty packet")
    expected_analog = header.frames * header.channels * 2
    expected_payload = expected_analog + (header.frames * 2 if header.version >= 6 else 0)
    if header.payload_bytes != expected_payload:
        raise ProtocolError("payload size mismatch")
    end = header.header_len + header.payload_bytes
    if len(data) < end:
        raise ProtocolError("short payload")
    if len(data) > end:
        raise ProtocolError("trailing bytes")
    payload = bytes(data[header.header_len:end])
    if validate_crc and crc16_ccitt(payload) != header.crc16:
        raise ProtocolError("crc mismatch")
    return header, payload


def unpack_frames(payload: bytes, channels: int, frames: int) -> tuple[tuple[int, ...], ...]:
    frame_struct = struct.Struct(f"<{channels}H")
    return tuple(
        frame_struct.unpack_from(payload, index * frame_struct.size) for index in range(frames)
    )


def unpack_dio_frames(payload: bytes, channels: int, frames: int) -> tuple[int, ...]:
    """Unpack the version 6 DIO trailer (one 16-bit word per frame)."""
    offset = frames * channels * 2
    if len(payload) < offset + frames * 2:
        raise ProtocolError("short DIO trailer")
    return tuple(struct.unpack_from(f"<{frames}H", payload, offset))


def build_packet(
    *,
    sequence: int,
    timestamp_ms: int,
    sample_rate_hz: int,
    values: tuple[tuple[int, ...], ...] | list[tuple[int, ...]],
    version: int = PROTOCOL_VERSION,
    flags: int | None = None,
    sync_tick: int | None = None,
    dio: tuple[int, ...] | list[int] | None = None,
) -> bytes:
    """Build one data packet from frame tuples (used by the simulator and tests)."""
    if not values:
        raise ProtocolError("at least one frame required")
    channels = len(values[0])
    frames = len(values)
    payload = b"".join(struct.pack(f"<{channels}H", *frame) for frame in values)
    if version >= 6:
        if dio is None:
            words = [0] * frames
        else:
            words = [int(word) & 0xFFFF for word in dio]
            if len(words) != frames:
                raise ProtocolError("DIO trailer must have one word per frame")
        payload += struct.pack(f"<{frames}H", *words)
    elif dio is not None:
        raise ProtocolError("DIO trailer requires protocol v6")
    if sync_tick is None and version >= 5:
        sync_tick = sequence * frames + frames - 1
    header = build_header(
        version=version,
        flags=flags,
        sequence=sequence,
        timestamp_ms=timestamp_ms,
        sample_rate_hz=sample_rate_hz,
        channels=channels,
        frames=frames,
        payload_bytes=len(payload),
        crc16=crc16_ccitt(payload),
        sync_tick=sync_tick,
    )
    return header + payload


@dataclass(frozen=True)
class ChannelDesc:
    index: int
    name: str
    unit: str
    scale_uv: int


@dataclass(frozen=True)
class DeviceInfo:
    identity: str
    name: str
    firmware: str
    proto: int
    channels: int
    frames: int
    rate_hz: int
    board: str
    uptime_s: int
    descriptors: tuple[ChannelDesc, ...]
    clock_role: str = "standalone"
    dio_bits: int = 0

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(desc.name for desc in self.descriptors)

    @property
    def units(self) -> tuple[str, ...]:
        return tuple(desc.unit for desc in self.descriptors)


def parse_hello(text: str) -> DeviceInfo:
    """Parse a HELLO datagram (identity line, CH lines, CHEND)."""
    lines = [line for line in text.strip().splitlines() if line.strip()]
    if not lines or not lines[0].startswith("HELLO "):
        raise ProtocolError("not a HELLO reply")

    tokens = lines[0].split()
    fields: dict[str, str] = {}
    for token in tokens[1:]:
        if "=" in token:
            key, value = token.split("=", 1)
            fields[key] = value

    descriptors: list[ChannelDesc] = []
    for line in lines[1:]:
        parts = line.split()
        if parts and parts[0] == "CHEND":
            break
        if len(parts) < 4 or parts[0] != "CH" or not parts[1].isdigit():
            continue
        scale = int(parts[4]) if len(parts) > 4 and parts[4].lstrip("-").isdigit() else 0
        descriptors.append(ChannelDesc(int(parts[1]), parts[2], parts[3], scale))

    try:
        return DeviceInfo(
            identity=lines[0],
            name=tokens[1] if len(tokens) > 1 else "",
            firmware=fields.get("fw", ""),
            proto=int(fields.get("proto", "0")),
            channels=int(fields.get("ch", str(len(descriptors)))),
            frames=int(fields.get("frames", "0")),
            rate_hz=int(fields.get("rate", "0")),
            board=fields.get("board", ""),
            uptime_s=int(fields.get("up", "0").rstrip("s") or 0),
            descriptors=tuple(descriptors),
            clock_role=fields.get("clock", "standalone"),
            dio_bits=int(fields.get("dio", "0")),
        )
    except ValueError as exc:
        raise ProtocolError(f"malformed HELLO field: {exc}") from exc


def encode_command(text: str) -> bytes:
    return (text.strip() + "\n").encode("ascii")


# Layout tables for firmware that predates HELLO, and as a cross-check for the
# descriptor count in a HELLO reply.
LAYOUTS: dict[int, tuple[str, ...]] = {
    1: ("A0", "A1", "A2", "VREF", "TEMP"),
    2: ("A0", "A1", "A2", "A3", "A4", "A5", "VREF", "TEMP"),
    3: ("A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "VREF", "TEMP"),
    4: (
        "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
        "A9", "A10", "A11", "A12", "A13", "A14", "VREF", "TEMP",
    ),
}
LAYOUTS[5] = LAYOUTS[4]
LAYOUTS[6] = LAYOUTS[4]

RATE_PRESETS = (10000, 5000, 2000, 1000)
