from __future__ import annotations

import struct

import pytest

from stm32daq import protocol as p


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
    assert header.version == 5
    assert header.header_len == 32
    assert header.sequence == 7
    assert header.timestamp_ms == 123456
    assert header.sample_rate_hz == 10000
    assert header.channels == 17
    assert header.frames == 40
    assert header.payload_bytes == 1360
    assert header.streaming is True
    assert header.tick_valid is True
    assert header.sync_role == 0
    assert header.role_name == "standalone"
    assert header.sync_tick == 7 * 40 + 39
    assert p.unpack_frames(payload, 17, 40) == values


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


def test_parse_hello_rejects_other_text() -> None:
    with pytest.raises(p.ProtocolError):
        p.parse_hello("OK START 192.168.1.106:5001")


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
