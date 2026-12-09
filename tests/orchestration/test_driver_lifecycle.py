"""The driver applies cancellation and wall-time limits before starting another phase."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from scenelab.orchestration.pipeline import pipeline_for_tests
from scenelab.storage.models import CandidateRow, RunRow
from tests.orchestration.test_scheduler import _run


@pytest.mark.parametrize("reason,status", [("cancel", "CANCELLED"), ("deadline", "STOPPED_BUDGET")])
def test_driver_stops_before_planning_when_cancelled_or_past_deadline(
    db_engine, run_repository, reason, status
):
    run = _run(run_repository)
    values = (
        {"cancel_requested": True}
        if reason == "cancel"
        else {"deadline_at": datetime.now(UTC) - timedelta(seconds=1)}
    )
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(**values))
    summary = pipeline_for_tests(db_engine, None).step(run.run_id)
    assert summary.status == status and summary.terminal
    with db_engine.connect() as tx:
        assert tx.scalar(select(func.count()).select_from(CandidateRow)) == 0
