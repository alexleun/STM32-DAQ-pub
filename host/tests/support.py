from __future__ import annotations

from datetime import datetime

from stm32daq.client import SampleBlock
from stm32daq.protocol import ChannelDesc, DeviceInfo, LAYOUTS


def make_device(
    channels: int = 17,
    frames: int = 40,
    rate_hz: int = 10000,
    board: str = "127.0.0.1",
) -> DeviceInfo:
    names = LAYOUTS[4][:channels]
    descriptors = tuple(
        ChannelDesc(
            index=index,
            name=name,
            unit="raw" if name == "TEMP" else "V",
            scale_uv=0 if name == "TEMP" else 811,
        )
        for index, name in enumerate(names)
    )
    return DeviceInfo(
        identity="HELLO test fw=1.0.0 proto=4 ch=17 frames=40 rate=10000 "
        "board=127.0.0.1 up=1s",
        name="test",
        firmware="1.0.0",
        proto=4,
        channels=channels,
        frames=frames,
        rate_hz=rate_hz,
        board=board,
        uptime_s=1,
        descriptors=descriptors,
    )


def make_block(
    sequence: int = 0,
    timestamp_ms: int = 1000,
    rate_hz: int = 10000,
    frames: int = 40,
    channels: int = 17,
    sync_tick: int | None = None,
    role: str = "standalone",
) -> SampleBlock:
    values = tuple(
        tuple((sequence * 100 + row * 7 + channel) % 4096 for channel in range(channels))
        for row in range(frames)
    )
    return SampleBlock(
        sequence=sequence,
        timestamp_ms=timestamp_ms,
        sample_rate_hz=rate_hz,
        channels=channels,
        frames=frames,
        values=values,
        payload=b"",
        sync_tick=sync_tick,
        role=role,
    )


def sample_meta(device: DeviceInfo | None = None, board: str = "192.168.1.51") -> dict:
    device = device or make_device()
    return {
        "board": {
            "address": board,
            "identity": device.identity,
            "firmware": device.firmware,
            "proto": device.proto,
            "channels": device.channels,
            "frames": device.frames,
            "rate_hz": device.rate_hz,
        },
        "channels": [
            {
                "index": desc.index,
                "name": desc.name,
                "unit": desc.unit,
                "scale_uv": desc.scale_uv,
            }
            for desc in device.descriptors
        ],
        "host": {"address": "192.168.1.106"},
        "run": {"name": "test", "operator": "bench", "note": ""},
        "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "t0_board_ms": None,
        "status": "recording",
        "csv": {"columns": ["time_s", "sequence", "frame", *device.names]},
        "counts": {},
    }
