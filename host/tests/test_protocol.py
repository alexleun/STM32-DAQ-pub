from __future__ import annotations

import struct
from pathlib import Path

import pytest

from stm32daq import protocol as p

FIXTURES = Path(__file__).parent / "fixtures"


def sample_hello(names: tuple[str, ...] = p.LAYOUTS[4]) -> str:
    lines = [
        "HELLO stm32-daq fw=1.0.0 proto=4 ch=17 frames=40 rate=10000 "
        "board=192.168.1.51 up=123s"
    ]
    for index, name in enumerate(names):
        unit = "raw" if name == "TEMP" else "V"
        scale = 0 if name == "TEMP" else 811
        lines.append(f"CH {index} {name} {unit} {scale}")
    lines.append("CHEND")
    return "\n".join(lines)


def make_values(channels: int = 17, frames: int = 40) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple((frame * channels + ch) % 4096 for ch in range(channels)) for frame in range(frames))


def test_crc_known_vector() -> None:
    assert p.crc16_ccitt(b"123456789") == 0x29B1


def test_packet_round_trip() -> None:
    values = make_values()
    packet = p.build_packet(sequence=7, timestamp_ms=123456, sample_rate_hz=10000, values=values)

    header, payload = p.decode_packet(packet)

    assert header.magic == b"DAQ1"
    assert header.version == 6
    assert header.header_len == 32
    assert header.sequence == 7
    assert header.timestamp_ms == 123456
    assert header.sample_rate_hz == 10000
    assert header.channels == 17
    assert header.frames == 40
    assert header.payload_bytes == 1440
    assert len(packet) == 1472
    assert header.streaming is True
    assert header.tick_valid is True
    assert header.sync_role == 0
    assert header.role_name == "standalone"
    assert header.sync_tick == 7 * 40 + 39
    assert p.unpack_frames(payload, 17, 40) == values
    assert p.unpack_dio_frames(payload, 17, 40) == (0,) * 40


def test_v6_dio_trailer_round_trip() -> None:
    values = make_values()
    dio = tuple((0x0100 | (index & 0xFF)) for index in range(40))
    packet = p.build_packet(
        sequence=8,
        timestamp_ms=2000,
        sample_rate_hz=10000,
        values=values,
        dio=dio,
    )
    header, payload = p.decode_packet(packet)

    assert header.version == 6
    assert header.payload_bytes == 1440
    assert len(packet) == 1472
    assert p.unpack_frames(payload, 17, 40) == values
    assert p.unpack_dio_frames(payload, 17, 40) == dio

    corrupt = bytearray(packet)
    corrupt[-1] ^= 0x01
    with pytest.raises(p.ProtocolError, match="crc"):
        p.decode_packet(bytes(corrupt))


def test_v5_packet_still_decodes() -> None:
    values = make_values()
    packet = p.build_packet(
        sequence=4,
        timestamp_ms=1500,
        sample_rate_hz=10000,
        values=values,
        version=5,
    )
    header, payload = p.decode_packet(packet)

    assert header.version == 5
    assert header.payload_bytes == 1360
    assert len(packet) == 1392
    assert p.unpack_frames(payload, 17, 40) == values


def test_v6_bad_trailer_length_is_rejected() -> None:
    header = p.build_header(
        version=6,
        sequence=0,
        timestamp_ms=0,
        sample_rate_hz=10000,
        channels=17,
        frames=40,
        payload_bytes=1360,
        crc16=0,
    )
    with pytest.raises(p.ProtocolError, match="payload size"):
        p.decode_packet(header + b"\x00" * 1360)


def test_legacy_v4_packet_still_decodes() -> None:
    values = make_values()
    packet = p.build_packet(
        sequence=3,
        timestamp_ms=1000,
        sample_rate_hz=10000,
        values=values,
        version=4,
    )

    header, _payload = p.decode_packet(packet)

    assert header.version == 4
    assert header.header_len == 28
    assert header.sync_tick is None
    assert header.tick_valid is False


def test_role_bits_follow_the_flags() -> None:
    values = make_values()
    for role, name in enumerate(p.ROLE_NAMES):
        flags = p.FLAG_STREAMING | p.FLAG_TICK_VALID | (role << p.ROLE_SHIFT)
        packet = p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=10000,
            values=values,
            flags=flags,
            sync_tick=40,
        )
        header, _payload = p.decode_packet(packet)
        assert header.sync_role == role
        assert header.role_name == name


def test_unknown_version_is_rejected() -> None:
    values = make_values()
    packet = bytearray(
        p.build_packet(sequence=0, timestamp_ms=0, sample_rate_hz=10000, values=values)
    )
    packet[4] = 9
    with pytest.raises(p.ProtocolError, match="version"):
        p.decode_packet(bytes(packet))


def test_crc_mismatch_is_rejected() -> None:
    packet = bytearray(
        p.build_packet(sequence=1, timestamp_ms=0, sample_rate_hz=10000, values=make_values())
    )
    packet[-1] ^= 0xFF

    with pytest.raises(p.ProtocolError, match="crc"):
        p.decode_packet(bytes(packet))


def test_short_packet_is_rejected() -> None:
    with pytest.raises(p.ProtocolError):
        p.decode_packet(b"DAQ1")


def test_bad_payload_size_is_rejected() -> None:
    header = p.build_header(
        version=4,
        sequence=1,
        timestamp_ms=0,
        sample_rate_hz=10000,
        channels=17,
        frames=40,
        payload_bytes=100,
        crc16=0,
    )
    with pytest.raises(p.ProtocolError):
        p.decode_packet(header + b"\x00" * 100)


def test_parse_hello() -> None:
    info = p.parse_hello(sample_hello())

    assert info.firmware == "1.0.0"
    assert info.proto == 4
    assert info.channels == 17
    assert info.frames == 40
    assert info.rate_hz == 10000
    assert info.board == "192.168.1.51"
    assert info.uptime_s == 123
    assert info.names == p.LAYOUTS[4]
    assert info.descriptors[0].scale_uv == 811
    assert info.descriptors[16].unit == "raw"
    assert info.descriptors[16].scale_uv == 0
    assert info.dio_bits == 0


def test_parse_hello_reports_dio_bits() -> None:
    text = (
        "HELLO stm32-daq fw=1.0.0 proto=6 ch=17 frames=40 rate=10000 dio=16 "
        "board=192.168.1.51 clock=standalone up=10s\n"
        + "\n".join(
            f"CH {i} {name} {'raw' if name == 'TEMP' else 'V'} {0 if name == 'TEMP' else 811}"
            for i, name in enumerate(p.LAYOUTS[4])
        )
        + "\nCHEND"
    )
    info = p.parse_hello(text)
    assert info.proto == 6
    assert info.channels == 17
    assert info.dio_bits == 16
    assert info.names == p.LAYOUTS[4]


def test_parse_hello_rejects_other_text() -> None:
    with pytest.raises(p.ProtocolError):
        p.parse_hello("OK START 192.168.1.106:5001")


def fixture_values(frames: int = 40, channels: int = 17) -> tuple[tuple[int, ...], ...]:
    return tuple(
        tuple((frame * channels + ch) * 7 + 3 & 0x0FFF for ch in range(channels))
        for frame in range(frames)
    )


def fixture_dio(frames: int = 40) -> tuple[int, ...]:
    return tuple((0x8001 ^ (frame * 0x0103)) & 0xFFFF for frame in range(frames))


def test_v6_golden_fixture_1472_bytes() -> None:
    raw = (FIXTURES / "v6_packet_1472.bin").read_bytes()
    assert len(raw) == 1472

    header, payload = p.decode_packet(raw)
    assert header.version == 6
    assert header.header_len == 32
    assert header.flags == p.FLAG_STREAMING | p.FLAG_TICK_VALID
    assert header.sequence == 0x10203040
    assert header.timestamp_ms == 0x01020304
    assert header.sample_rate_hz == 10000
    assert header.channels == 17
    assert header.frames == 40
    assert header.payload_bytes == 1440
    assert header.sync_tick == 0x11223344
    assert header.crc16 == 0x7BA1
    assert p.unpack_frames(payload, 17, 40) == fixture_values()
    assert p.unpack_dio_frames(payload, 17, 40) == fixture_dio()
    assert (
        p.build_packet(
            sequence=0x10203040,
            timestamp_ms=0x01020304,
            sample_rate_hz=10000,
            values=fixture_values(),
            version=6,
            flags=p.FLAG_STREAMING | p.FLAG_TICK_VALID,
            sync_tick=0x11223344,
            dio=fixture_dio(),
        )
        == raw
    )


def test_v5_golden_fixture_1392_bytes() -> None:
    raw = (FIXTURES / "v5_packet_1392.bin").read_bytes()
    assert len(raw) == 1392

    header, payload = p.decode_packet(raw)
    assert header.version == 5
    assert header.header_len == 32
    assert header.sequence == 0x10203040
    assert header.payload_bytes == 1360
    assert header.sync_tick == 0x0A0B0C0D
    assert header.crc16 == 0x79EE
    assert p.unpack_frames(payload, 17, 40) == fixture_values()
    assert (
        p.build_packet(
            sequence=0x10203040,
            timestamp_ms=0x01020304,
            sample_rate_hz=10000,
            values=fixture_values(),
            version=5,
            flags=p.FLAG_STREAMING | p.FLAG_TICK_VALID,
            sync_tick=0x0A0B0C0D,
        )
        == raw
    )


@pytest.mark.parametrize(
    "packet",
    [
        (FIXTURES / "v6_packet_1472.bin").read_bytes(),
        (FIXTURES / "v5_packet_1392.bin").read_bytes(),
        p.build_packet(
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=10000,
            values=make_values(),
            version=4,
        ),
    ],
    ids=["v6", "v5", "v4"],
)
def test_oversized_datagram_is_rejected(packet: bytes) -> None:
    with pytest.raises(p.ProtocolError, match="trailing bytes"):
        p.decode_packet(packet + b"\x00")


def test_truncated_payload_is_rejected() -> None:
    raw = (FIXTURES / "v6_packet_1472.bin").read_bytes()
    with pytest.raises(p.ProtocolError, match="short payload"):
        p.decode_packet(raw[:-1])


def test_layouts_match_header_counts() -> None:
    for version, names in p.LAYOUTS.items():
        header = p.build_header(
            version=version,
            sequence=0,
            timestamp_ms=0,
            sample_rate_hz=10000,
            channels=len(names),
            frames=64,
            payload_bytes=len(names) * 64 * 2,
            crc16=0,
        )
        assert struct.unpack_from("<H", header, 20)[0] == len(names)
