"""Host-side acquisition timeline continuity for v5/v6 ``sync_tick`` values.

The UDP packet sequence number counts successfully transmitted packets; it does
not advance when the board drops an acquisition block or skips a transmission.
The 32-bit ``sync_tick`` does advance on every trigger, so a jump in it reveals
an acquisition timeline discontinuity. The host classifies each jump as a
confident forward gap, an explicit restart/epoch change, or an unknown
discontinuity using the board timestamp and sequence as corroborating
evidence. This is deliberately independent of the UDP ``lost`` counter.
"""
from __future__ import annotations

from dataclasses import dataclass

UINT32_MASK = 0xFFFFFFFF
_HALF_RANGE = 0x80000000


@dataclass(frozen=True)
class TimelineEvent:
    kind: str  # "gap", "restart" or "unknown"
    current_tick: int
    previous_tick: int | None = None
    expected_tick: int | None = None
    missing_frames: int = 0
    reason: str = ""


def describe_event(event: TimelineEvent) -> str:
    """Human-readable line for events.log and diagnostics."""
    if event.kind == "gap":
        return (
            f"sync_tick gap {event.missing_frames} frames at tick "
            f"{event.current_tick}"
        )
    if event.kind == "restart":
        return f"sync_tick restart at tick {event.current_tick}"
    return f"unknown sync_tick discontinuity at tick {event.current_tick}"


class TimelineTracker:
    """Classify ``sync_tick`` continuity across received v5/v6 blocks.

    Counters accumulate until the tracker is replaced; ``reset_baseline()``
    only clears the previous-block reference (used on stream start/stop).
    """

    def __init__(self) -> None:
        self.gap_events = 0
        self.missing_frames = 0
        self.unknown_events = 0
        self.restart_events = 0
        self._has_prev = False
        self._prev_tick = 0
        self._prev_timestamp_ms = 0
        self._prev_sequence = 0
        self._prev_rate_hz = 0
        self._prev_role = ""

    def reset_baseline(self) -> None:
        self._has_prev = False

    def _store(
        self,
        *,
        tick: int,
        timestamp_ms: int,
        sequence: int,
        sample_rate_hz: int,
        role: str,
    ) -> None:
        self._has_prev = True
        self._prev_tick = tick
        self._prev_timestamp_ms = timestamp_ms
        self._prev_sequence = sequence
        self._prev_rate_hz = sample_rate_hz
        self._prev_role = role

    def update(
        self,
        *,
        sync_tick: int | None,
        tick_valid: bool,
        frames: int,
        timestamp_ms: int,
        sequence: int,
        sample_rate_hz: int,
        role: str,
    ) -> TimelineEvent | None:
        """Analyze one block; return a discontinuity event or None."""
        if (not tick_valid) or (sync_tick is None) or (frames <= 0):
            # Legacy/no-tick blocks are outside timeline tracking.
            self._has_prev = False
            return None

        tick = int(sync_tick) & UINT32_MASK
        timestamp = int(timestamp_ms) & UINT32_MASK
        seq = int(sequence) & UINT32_MASK
        rate = int(sample_rate_hz)

        if not self._has_prev:
            self._store(
                tick=tick,
                timestamp_ms=timestamp,
                sequence=seq,
                sample_rate_hz=rate,
                role=role,
            )
            return None

        previous_tick = self._prev_tick
        seq_delta = (seq - self._prev_sequence) & UINT32_MASK
        ts_delta = (timestamp - self._prev_timestamp_ms) & UINT32_MASK
        seq_regressed = seq_delta > _HALF_RANGE
        ts_regressed = ts_delta > _HALF_RANGE
        role_changed = bool(self._prev_role) and (role != self._prev_role)

        if seq_regressed or ts_regressed or role_changed:
            self.restart_events += 1
            self._store(
                tick=tick,
                timestamp_ms=timestamp,
                sequence=seq,
                sample_rate_hz=rate,
                role=role,
            )
            reasons = []
            if seq_regressed:
                reasons.append("sequence reset")
            if ts_regressed:
                reasons.append("timestamp reset")
            if role_changed:
                reasons.append("role change")
            return TimelineEvent(
                kind="restart",
                current_tick=tick,
                previous_tick=previous_tick,
                reason=", ".join(reasons),
            )

        expected_tick = (previous_tick + frames) & UINT32_MASK
        gap_ticks = (tick - expected_tick) & UINT32_MASK
        if gap_ticks == 0:
            self._store(
                tick=tick,
                timestamp_ms=timestamp,
                sequence=seq,
                sample_rate_hz=rate,
                role=role,
            )
            return None

        # A forward jump is only a confident acquisition-timeline gap when the
        # board timestamp advanced by the corresponding elapsed time. Timer
        # wrap and timestamp quantization are handled with modular differences
        # and a small tolerance.
        effective_rate = rate if rate > 0 else self._prev_rate_hz
        elapsed_ticks = (tick - previous_tick) & UINT32_MASK
        confident = False
        expected_ms = 0.0
        if effective_rate > 0:
            expected_ms = (elapsed_ticks * 1000.0) / float(effective_rate)
            tolerance_ms = max(5.0, expected_ms * 0.02)
            confident = abs(float(ts_delta) - expected_ms) <= tolerance_ms

        self._store(
            tick=tick,
            timestamp_ms=timestamp,
            sequence=seq,
            sample_rate_hz=rate,
            role=role,
        )

        if confident:
            self.gap_events += 1
            self.missing_frames += gap_ticks
            return TimelineEvent(
                kind="gap",
                current_tick=tick,
                previous_tick=previous_tick,
                expected_tick=expected_tick,
                missing_frames=gap_ticks,
                reason="timestamp consistent",
            )

        self.unknown_events += 1
        return TimelineEvent(
            kind="unknown",
            current_tick=tick,
            previous_tick=previous_tick,
            expected_tick=expected_tick,
            reason="tick jump without matching timestamp progression",
        )
