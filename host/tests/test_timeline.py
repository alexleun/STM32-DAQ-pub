from __future__ import annotations

from stm32daq.timeline import TimelineTracker, describe_event


def feed(
    tracker: TimelineTracker,
    *,
    tick: int | None,
    timestamp_ms: int,
    sequence: int,
    frames: int = 40,
    rate_hz: int = 10000,
    role: str = "standalone",
    tick_valid: bool = True,
):
    return tracker.update(
        sync_tick=tick,
        tick_valid=tick_valid,
        frames=frames,
        timestamp_ms=timestamp_ms,
        sequence=sequence,
        sample_rate_hz=rate_hz,
        role=role,
    )


def test_continuous_blocks_have_no_discontinuity() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=40, timestamp_ms=1000, sequence=1) is None
    assert feed(tracker, tick=80, timestamp_ms=1004, sequence=2) is None
    assert feed(tracker, tick=120, timestamp_ms=1008, sequence=3) is None
    assert tracker.gap_events == 0
    assert tracker.missing_frames == 0
    assert tracker.unknown_events == 0
    assert tracker.restart_events == 0


def test_forward_gap_classified_with_matching_timestamp() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=40, timestamp_ms=1000, sequence=1) is None
    event = feed(tracker, tick=160, timestamp_ms=1012, sequence=2)
    assert event is not None
    assert event.kind == "gap"
    assert event.missing_frames == 80
    assert "sync_tick gap 80 frames at tick 160" == describe_event(event)
    assert tracker.gap_events == 1
    assert tracker.missing_frames == 80
    assert tracker.unknown_events == 0


def test_wraparound_is_continuous_and_gap_is_wrap_safe() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=0xFFFFFFF0, timestamp_ms=1000, sequence=1) is None
    assert feed(tracker, tick=0x18, timestamp_ms=1004, sequence=2) is None
    assert tracker.gap_events == 0

    # After the wrap, a missing block still produces the correct tick count.
    event = feed(tracker, tick=0x68, timestamp_ms=1012, sequence=3)
    assert event is not None
    assert event.kind == "gap"
    assert event.missing_frames == 40
    assert tracker.missing_frames == 40


def test_restart_is_separate_and_does_not_invent_missing_frames() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=400, timestamp_ms=5000, sequence=10) is None
    event = feed(tracker, tick=40, timestamp_ms=4, sequence=0)
    assert event is not None
    assert event.kind == "restart"
    assert event.missing_frames == 0
    assert tracker.restart_events == 1
    assert tracker.gap_events == 0
    assert tracker.missing_frames == 0
    assert tracker.unknown_events == 0
    # The restart becomes the new baseline.
    assert feed(tracker, tick=80, timestamp_ms=8, sequence=1) is None


def test_role_change_is_a_restart() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=40, timestamp_ms=1000, sequence=1, role="master") is None
    event = feed(tracker, tick=80, timestamp_ms=1004, sequence=2, role="slave")
    assert event is not None
    assert event.kind == "restart"
    assert tracker.restart_events == 1


def test_contradictory_tick_jump_is_unknown_not_silent_reset() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=40, timestamp_ms=1000, sequence=1) is None
    # Tick jumps by 80 but the board timestamp did not advance as expected.
    event = feed(tracker, tick=160, timestamp_ms=1000, sequence=2)
    assert event is not None
    assert event.kind == "unknown"
    assert event.missing_frames == 0
    assert tracker.unknown_events == 1
    assert tracker.gap_events == 0
    assert tracker.missing_frames == 0
    assert "unknown sync_tick discontinuity" in describe_event(event)
    # Reported once, then tracking resumes from the reported block.
    assert feed(tracker, tick=200, timestamp_ms=1004, sequence=3) is None


def test_backward_tick_without_reset_evidence_is_unknown() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=80, timestamp_ms=1000, sequence=1) is None
    event = feed(tracker, tick=40, timestamp_ms=1004, sequence=2)
    assert event is not None
    assert event.kind == "unknown"
    assert tracker.unknown_events == 1
    assert tracker.missing_frames == 0
    assert tracker.gap_events == 0


def test_tick_invalid_or_legacy_blocks_are_ignored() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=None, timestamp_ms=1000, sequence=1, tick_valid=False) is None
    assert feed(tracker, tick=40, timestamp_ms=1004, sequence=2, tick_valid=False) is None
    assert feed(tracker, tick=80, timestamp_ms=1008, sequence=3) is None
    assert tracker.gap_events == 0
    assert tracker.unknown_events == 0
    assert tracker.restart_events == 0


def test_reset_baseline_avoids_false_gap_across_restart() -> None:
    tracker = TimelineTracker()
    assert feed(tracker, tick=1000, timestamp_ms=5000, sequence=10) is None
    tracker.reset_baseline()
    assert feed(tracker, tick=40, timestamp_ms=1000, sequence=11) is None
    assert tracker.gap_events == 0
    assert tracker.unknown_events == 0
