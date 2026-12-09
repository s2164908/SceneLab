"""Two-worker isolation experiment (plan T17) - incomplete on a single-worker host."""

from __future__ import annotations

import pytest

from scenelab.orchestration.recovery import RecoveryManager


def test_single_worker_reports_the_parallel_experiment_incomplete(db_engine, run_repository):
    manager = RecoveryManager(db_engine)
    report = manager.check_worker_isolation(["unity-01"])
    assert report.incomplete and not report.parallel_execution_eligible
    assert report.concurrent_worker_allowance == 1
    assert "second" in report.reason


@pytest.mark.skip(
    reason="two-worker isolation needs a second licensed GPU worker; this host has one GPU and one "
    "Unity Personal seat, so concurrency stays 1 and the experiment is incomplete"
)
def test_two_worker_isolation_with_seeded_fixtures():  # pragma: no cover - hardware gate
    """Run two simultaneous jobs with distinct seeds, cross-kill one and verify no mixing."""
    raise AssertionError("requires a second licensed GPU worker")
