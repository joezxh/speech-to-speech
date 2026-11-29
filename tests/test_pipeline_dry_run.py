"""M6 Task C: pipeline.dry_run driver scaffold — mock driver + python -m entry."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from speech_to_speech.pipeline.dry_run import (
    DryRunDriver,
    from_args,
)


def test_driver_runs_and_returns_frames():
    d = DryRunDriver(num_turns=2, frames_per_turn=3)
    frames = d.run()
    assert len(frames) > 0
    # Every emitted frame is a turn frame stamped with seq + boot_id + turn_id
    for f in frames:
        assert f["type"] == "turn"
        assert "kind" in f
        assert "seq" in f
        assert "boot_id" in f
        assert "turn_id" in f
        assert f["conn_id"] == "mock-conn-1"


def test_driver_summary_counts_kinds_correctly():
    d = DryRunDriver(num_turns=2, frames_per_turn=3)
    d.run()
    s = d.summary()
    assert s["actual_turns"] == 2
    assert s["total_frames"] == len(d.frames)

    # 2 turns, 3 frames each = speech_started + partial + speech_stopped +
    # response_done scaled... let's just check kind_counts has non-empty dict
    # and speech_started appears exactly 2 times (one per turn).
    assert s["kind_counts"]["speech_started"] == 2
    assert s["kind_counts"]["response_done"] == 2


def test_driver_is_deterministic():
    """Same args → same frame kinds/order (seq/boot_id may differ — they are
    per-instance; we compare (kind, turn_id, rev) tuples)."""
    d1 = DryRunDriver(num_turns=2, frames_per_turn=3).run()
    d2 = DryRunDriver(num_turns=2, frames_per_turn=3).run()
    sig1 = [(f["kind"], f["turn_id"], f["rev"]) for f in d1]
    sig2 = [(f["kind"], f["turn_id"], f["rev"]) for f in d2]
    assert sig1 == sig2


def test_driver_does_not_leak_bus_after_run():
    """Bus state must be cleared; a second driver instance runs cleanly."""
    from speech_to_speech.pipeline.observe.hooks import get_metric_bus, clear_metric_bus

    clear_metric_bus()
    d1 = DryRunDriver(num_turns=1, frames_per_turn=2).run()
    assert get_metric_bus() is None  # cleared in finally
    d2 = DryRunDriver(num_turns=2, frames_per_turn=4).run()
    # No carry-over between instances
    assert len(d2) > len(d1)


def test_from_args_cli_returns_zero(capsys):
    rc = from_args(["--turns", "1", "--frames-per-turn", "2"])
    assert rc == 0
    captured = capsys.readouterr()
    summary = json.loads(captured.out)
    assert summary["num_turns_requested"] == 1
    assert summary["total_frames"] > 0


def test_python_m_entry_returns_zero():
    proc = subprocess.run(
        [sys.executable, "-m", "speech_to_speech.pipeline.dry_run",
         "--turns", "2", "--frames-per-turn", "3"],
        capture_output=True, text=True, cwd=None,
    )
    assert proc.returncode == 0
    summary = json.loads(proc.stdout)
    assert summary["actual_turns"] == 2
    assert summary["total_frames"] > 0


def test_more_turns_more_frames():
    a = DryRunDriver(num_turns=1, frames_per_turn=3).run()
    b = DryRunDriver(num_turns=5, frames_per_turn=3).run()
    assert len(b) == len(a) * 5
