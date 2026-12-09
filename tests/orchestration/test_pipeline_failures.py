"""A model that cannot answer must not abort a run, and an exhausted budget must end it.

The second real prompt run (condition F, live models) ended on an unhandled exception: the vision critic
returned a reply with no JSON object, twice, and the error propagated out of the pipeline although every
other model failure (planner, goal, ranker, meta-review, evolution, search) is already a recorded
fallback.  The operator guide also promised that a run reaching its cap ends ``STOPPED_BUDGET``, but only
the wall-time cap did; an exhausted inference cap crashed the step.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import BudgetExhaustedError, ModelSchemaInvalidError
from scenelab.orchestration.pipeline import pipeline_for_tests
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import CritiqueRow, EventRow, RunRow, VisualGateReportRow
from tests.fakes.models import FakeModelPort
from tests.orchestration.test_pipeline import (
    _create_run,
    _functional_with_failed_checks,
    _passing_visual,
    _payload,
    _ReferenceGoal,
)


def _drive(db_engine, run_repository, tmp_path, vision: Any, condition: str = "C"):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository, condition=condition)
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, _payload())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, vision)
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=12)
    return run, summary, model


def test_a_vision_critic_with_no_usable_reply_is_a_recorded_abstention_not_a_crash(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    unusable = ModelSchemaInvalidError(
        "vision_critic output is invalid: reply contains no JSON object"
    )
    run, summary, _model = _drive(db_engine, run_repository, tmp_path, unusable)
    assert summary.terminal and summary.status == "FAILED", "\n".join(summary.steps)
    assert any(step.startswith("vision-unavailable:MODEL_SCHEMA_INVALID") for step in summary.steps)
    assert "refine-skipped:no-diagnosis" in summary.steps, (
        "no evolution call on an empty abstention"
    )
    with Session(db_engine) as session:
        critiques = list(
            session.scalars(select(CritiqueRow).where(CritiqueRow.run_id == run.run_id))
        )
        gates = list(
            session.scalars(
                select(VisualGateReportRow).where(VisualGateReportRow.run_id == run.run_id)
            )
        )
    visual = [c.output_json for c in critiques if c.model_id == "unavailable"]
    assert visual, "the failed critique is on the record"
    assert all(
        item["decision"] == "abstain" and item["evidence_sufficiency"] == "low" for item in visual
    )
    assert "no usable answer" in visual[0]["uncertainties"][0]
    # The candidate was still judged by the hard gates, and the replays recorded an abstaining V.
    assert len(gates) == 3 and {gate.status for gate in gates} == {"abstain"}


def test_the_unavailable_vision_critique_is_an_abstention_with_nothing_cited():
    from scenelab.agents.vision import vision_unavailable

    critique = vision_unavailable("a" * 64, template_sha256="b" * 64, reason="no JSON object")
    assert critique.decision == "abstain" and critique.model_id == "unavailable"
    assert critique.findings == [] and critique.scores == {}


def test_an_exhausted_inference_budget_ends_the_run_as_stopped_budget(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    exhausted = BudgetExhaustedError(
        "inference budget exhausted: 0.9 + 0.2 + 0.1 > 1.0", cap="inference_usd"
    )
    run, summary, _model = _drive(db_engine, run_repository, tmp_path, exhausted)
    assert summary.terminal and summary.status == "STOPPED_BUDGET", "\n".join(summary.steps)
    assert "stopped-budget:inference_usd" in summary.steps
    with Session(db_engine) as session:
        row = session.get(RunRow, run.run_id)
        events = list(session.scalars(select(EventRow).where(EventRow.run_id == run.run_id)))
    assert row is not None and row.binding_cap == "inference_usd"
    assert row.terminal_reason is not None and "inference_usd cap reached" in row.terminal_reason
    assert any(
        event.type == "RUN_STATUS_CHANGED" and event.payload_json.get("cap") == "inference_usd"
        for event in events
    )


def test_a_budget_error_that_is_not_a_run_cap_still_propagates(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    """A transient shortage (no model concurrency slot) says nothing about the run's own budget."""
    slot = BudgetExhaustedError(
        "no model concurrency slot became available", cap="model_concurrency"
    )
    with pytest.raises(BudgetExhaustedError):
        _drive(db_engine, run_repository, tmp_path, slot)


def test_the_passing_vision_critic_is_unchanged_by_the_new_handling(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    run, summary, _model = _drive(db_engine, run_repository, tmp_path, _passing_visual)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert not any(step.startswith("vision-unavailable") for step in summary.steps)
    assert run.run_id is not None
