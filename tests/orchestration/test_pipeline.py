"""The scheduler-driven agent pipeline end to end, offline (T06 wiring for T07-T14)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab.contracts.agents import AgentRole
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import JobKind, JobStatus
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.orchestration.pipeline import MECHANISMS, pipeline_for_tests
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import CandidateRow, JobRow, RunRow
from tests.agents.critic_support import defect_spec
from tests.fakes.models import FakeModelPort

REPO = Path(__file__).resolve().parents[2]


def _payload(name: str = "pipe20") -> dict[str, Any]:
    return json.loads((REPO / "fixtures" / "scenes" / f"{name}.json").read_text(encoding="utf-8"))


class _ReferenceGoal:
    """Deterministic goal source: the reference mapping, recorded as a fallback."""

    def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> Any:
        from scenelab.agents.goal_compiler import reference_goal

        return reference_goal(
            prompt,
            fixture_id,
            reason="pipeline test reference goal",
            idempotency_key=context.idempotency_key,
        )


def _critique_draft(
    payload: dict[str, Any],
    *,
    decision: str,
    scores: dict[str, int] | None = None,
    findings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "candidate_id": payload["input"].get("candidate_id", str(uuid.uuid4())),
        "evidence_manifest_sha256": payload["input"].get("manifest_sha256") or "0" * 64,
        "findings": findings or [],
        "scores": scores or {},
        "evidence_sufficiency": "high",
        "decision": decision,
        "uncertainties": [],
        "recommended_mutations": [],
    }


def _passing_visual(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del context
    return _critique_draft(
        payload,
        decision="pass",
        scores={"prompt_adherence": 5, "expected_view_robot_visibility": 5, "composition": 4},
    )


def _functional_with_failed_checks(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del context
    if "failed_checks" not in payload["input"]:
        return _critique_draft(
            payload,
            decision="fail",
            findings=[
                {
                    "finding_id": "f-length",
                    "severity": "blocking",
                    "claim": "the EditMode centreline length test failed",
                    "evidence_refs": ["log:CentrelineLength_Is20m_Within5cm"],
                    "metric": "pipe_length_m",
                    "observed": 18.0,
                    "expected": 20.0,
                    "confidence": "high",
                }
            ],
        )
    failed = payload["input"]["failed_checks"]
    if not failed:
        return _critique_draft(payload, decision="pass")
    metrics = {check["check_id"] for check in failed}
    finding = {
        "finding_id": "f-length",
        "severity": "blocking",
        "claim": "the measured centreline is short of the 20 m target",
        "evidence_refs": ["metric:pipe_length_m"],
        "metric": "pipe_length_m",
        "observed": 18.0,
        "expected": 20.0,
        "confidence": "high",
    }
    return _critique_draft(
        payload,
        decision="fail",
        findings=[finding] if "pipe_length_m" in metrics else [],
    )


def _repair_proposal(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del context
    return {
        "parent_candidate_id": payload["input"]["parent_candidate_id"],
        "kind": "debug",
        "hypothesis": "the measured defect is repaired by restoring the 20 m centreline",
        "predicted_metric": "pipe_length_m",
        "before_value": 18.0,
        "target_value": 20.0,
        "patches": [{"op": "replace", "json_pointer": "/pipe/centreline/1/z", "value": 20.0}],
        "evidence_ids": [],
        "search_result_ids": [],
        "reason": "repair the cited finding",
    }


def _create_run(run_repository, *, condition: str = "B", prompt: str = "pipeline test run"):  # type: ignore[no-untyped-def]
    return run_repository.create_run(
        RunRequest(
            prompt=prompt,
            benchmark_fixture="pipe20",
            condition=condition,  # type: ignore[arg-type]
            seed=11,
            budget=BudgetLimits(wall_time_s=600),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"pipeline-{uuid.uuid4().hex[:8]}",
    )


def test_a_run_whose_request_cannot_be_planned_ends_failed_and_is_finalized(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    """An unknown benchmark fixture passes the API's pattern check but cannot be planned. The run
    must end FAILED, with its terminal result written so the callback fires, instead of staying
    CREATED while every driver raises SPEC_INVALID (found by the live n8n check, 2026-10-14)."""
    from sqlalchemy import select

    from scenelab.storage.models import EventRow

    run = run_repository.create_run(
        RunRequest(
            prompt="pipeline test run",
            benchmark_fixture="no_such_fixture",
            condition="B",
            seed=11,
            budget=BudgetLimits(wall_time_s=600),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"pipeline-{uuid.uuid4().hex[:8]}",
    )
    from scenelab.eval.pipeline_support import ReferenceGoalStub

    pipeline = pipeline_for_tests(
        db_engine,
        FakeModelPort(),
        workspace_root=tmp_path / "ws",
        goal_compiler=ReferenceGoalStub(),  # the offline driver's compiler, which raised it live
    )
    summary = pipeline.run_until_terminal(run.run_id)
    assert summary.terminal and summary.status == "FAILED"
    assert "terminal:request-invalid" in summary.steps
    with Session(db_engine) as session:
        stored = session.get(RunRow, run.run_id)
        assert stored is not None and stored.status == "FAILED"
        assert stored.terminal_reason.startswith("SPEC_INVALID")
        assert stored.result_json is not None and stored.result_json["accepted"] is False
        events = session.scalars(select(EventRow).where(EventRow.run_id == run.run_id)).all()
        assert any(event.payload_json.get("status") == "FAILED" for event in events)


def test_clean_run_reaches_accepted_after_three_verified_replays(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository)
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, _payload())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=8)
    assert summary.status == "ACCEPTED"
    with Session(db_engine) as session:
        jobs = list(session.scalars(select(JobRow).where(JobRow.run_id == run.run_id)))
        candidates = list(
            session.scalars(select(CandidateRow).where(CandidateRow.run_id == run.run_id))
        )
    assert len(candidates) == 1 and candidates[0].status == "ELIGIBLE"
    reference = [job for job in jobs if job.kind == JobKind.REFERENCE.value]
    replays = [job for job in jobs if job.kind == JobKind.FINAL_REPLAY.value]
    assert len(reference) == 1 and reference[0].status == JobStatus.SUCCEEDED.value
    assert [job.seed for job in replays] == [11, 22, 33]
    assert all(job.status == JobStatus.SUCCEEDED.value for job in replays)
    assert [len(model.calls_for(AgentRole.VISION_CRITIC))] == [3]
    with Session(db_engine) as session:
        stored = session.scalar(select(RunRow).where(RunRow.id == run.run_id))
    assert stored.result_json is not None and stored.result_json["accepted"] is True


def test_seeded_geometry_defect_is_repaired_by_a_debug_child(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository, condition="B")
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("geometry_short_pipe").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.EVOLUTION, _repair_proposal)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=10)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    with Session(db_engine) as session:
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run.run_id)
                .order_by(CandidateRow.round)
            )
        )
    assert [candidate.kind for candidate in candidates] == ["initial", "debug"]
    parent, child = candidates
    assert parent.status == "INELIGIBLE" and parent.hard_gate_status == "fail"
    assert float(parent.spec_json["pipe"]["centreline"][1]["z"]) == 18.0
    assert child.parent_id == parent.id and child.hard_gate_status == "pass"
    assert float(child.spec_json["pipe"]["centreline"][1]["z"]) == 20.0
    # A debug descendant stays in its parent's exploration round by design.
    assert child.round == 0


def test_denied_repair_ends_with_a_recorded_failure(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository, condition="B")
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("geometry_short_pipe").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(
        AgentRole.EVOLUTION,
        SceneLabError("mutation denied by policy", code=ErrorCode.POLICY_DENIED),
    )
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=6)
    assert summary.status == "FAILED", "\n".join(summary.steps)
    assert "no eligible candidate" in summary.steps or any(
        step.startswith("terminal:") for step in summary.steps
    )
    with Session(db_engine) as session:
        stored = session.scalar(select(RunRow).where(RunRow.id == run.run_id))
    assert stored.terminal_reason and "no eligible candidate" in stored.terminal_reason
    assert stored.result_json is None or stored.result_json.get("accepted") is not True


class _ShortPipeFailsUnity:
    """A Unity-like executor: the 18 m parent fails EditMode before any frame exists."""

    def __call__(self, job: Any, spec: Any, episode: Any, out_dir: Path, **kwargs: Any) -> Any:
        if float(spec.pipe.centreline[1].z) < 19.0:
            from scenelab.contracts.evidence import ErrorEvidence, ErrorStage
            from scenelab.workers.unity_executor import UnityExecutionError

            evidence = ErrorEvidence(
                run_id=job.run_id,
                candidate_id=job.candidate_id,
                job_id=job.job_id,
                attempt=job.attempt,
                fencing_token=max(1, job.fencing_token),
                spec_sha256=spec.sha256(),
                stage=ErrorStage.EDITMODE,
                error_code=ErrorCode.UNITY_TEST_FAILURE,
                compile_ok=True,
                failed_tests=["SceneLab.EditModeTests.CentrelineLength_Is20m_Within5cm"],
            )
            raise UnityExecutionError(
                "editmode failed",
                code=ErrorCode.UNITY_TEST_FAILURE,
                error_evidence=evidence,
            )
        from scenelab.orchestration.pipeline import simulated_executor

        return simulated_executor(job, spec, episode, out_dir, **kwargs)


def test_stage_failure_without_frames_uses_error_evidence_and_still_repairs(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository, condition="B")
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("geometry_short_pipe").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.EVOLUTION, _repair_proposal)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
        executor=_ShortPipeFailsUnity(),
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=10)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert any(step == "critique:error-evidence" for step in summary.steps)
    with Session(db_engine) as session:
        jobs = list(session.scalars(select(JobRow).where(JobRow.run_id == run.run_id)))
    failed = [job for job in jobs if job.error_json is not None]
    assert failed and failed[0].error_code == "UNITY_TEST_FAILURE"
    assert failed[0].error_json["failed_tests"] == [
        "SceneLab.EditModeTests.CentrelineLength_Is20m_Within5cm"
    ]
    # The critic saw the failing test name in its payload, not a hidden label.
    payloads = [call.payload for call in model.calls_for(AgentRole.FUNCTIONAL_CRITIC)]
    assert any(payload["input"].get("failed_tests") for payload in payloads)


class _ShortPipeFailsBuild:
    """The 18 m parent fails the Unity *build* stage: compiler-class diagnostics, no frames."""

    def __call__(self, job: Any, spec: Any, episode: Any, out_dir: Path, **kwargs: Any) -> Any:
        if float(spec.pipe.centreline[1].z) < 19.0:
            from scenelab.contracts.evidence import ErrorEvidence, ErrorStage
            from scenelab.workers.unity_executor import UnityExecutionError

            evidence = ErrorEvidence(
                run_id=job.run_id,
                candidate_id=job.candidate_id,
                job_id=job.job_id,
                attempt=job.attempt,
                fencing_token=max(1, job.fencing_token),
                spec_sha256=spec.sha256(),
                stage=ErrorStage.BUILD,
                error_code=ErrorCode.UNITY_COMPILE_ERROR,
                compile_ok=False,
            )
            raise UnityExecutionError(
                "build failed", code=ErrorCode.UNITY_COMPILE_ERROR, error_evidence=evidence
            )
        from scenelab.orchestration.pipeline import simulated_executor

        return simulated_executor(job, spec, episode, out_dir, **kwargs)


def _geometry_model() -> FakeModelPort:
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("geometry_short_pipe").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.EVOLUTION, _repair_proposal)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    return model


def _run_condition(db_engine, run_repository, tmp_path, condition, *, executor=None, model=None):  # type: ignore[no-untyped-def]
    run = _create_run(run_repository, condition=condition)
    model = model or _geometry_model()
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
        executor=executor,
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=10)
    with Session(db_engine) as session:
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run.run_id)
                .order_by(CandidateRow.created_at)
            )
        )
    return summary, candidates, model


class _TimesOut:
    """Every Unity launch outlives its stage timeout."""

    def __call__(self, job: Any, spec: Any, episode: Any, out_dir: Path, **kwargs: Any) -> Any:
        from scenelab.workers.unity_executor import UnityExecutionError

        raise UnityExecutionError(
            "a Unity stage exceeded its 300 s timeout", code=ErrorCode.UNITY_TIMEOUT
        )


def test_a_unity_timeout_is_recorded_as_timed_out_and_nobody_is_asked_to_repair_it(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    summary, candidates, model = _run_condition(
        db_engine, run_repository, tmp_path, "B", executor=_TimesOut()
    )
    assert summary.status == "FAILED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial"]
    with Session(db_engine) as session:
        jobs = list(session.scalars(select(JobRow).where(JobRow.run_id == candidates[0].run_id)))
    assert jobs and all(job.status == "TIMED_OUT" for job in jobs if job.kind == "reference")
    assert jobs[0].error_code == "UNITY_TIMEOUT"
    # An infrastructure fault says nothing about the scene: no critic, no debug child.
    assert model.calls_for(AgentRole.FUNCTIONAL_CRITIC) == []
    assert model.calls_for(AgentRole.EVOLUTION) == []


def test_condition_a_receives_no_execution_feedback_for_a_seeded_defect(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    """A is the sequential baseline: the failed functional test is measured but never fed back."""
    summary, candidates, model = _run_condition(db_engine, run_repository, tmp_path, "A")
    assert summary.status == "FAILED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial"]
    assert candidates[0].status == "INELIGIBLE" and candidates[0].hard_gate_status == "fail"
    assert model.calls_for(AgentRole.FUNCTIONAL_CRITIC) == []
    assert model.calls_for(AgentRole.EVOLUTION) == []
    assert model.calls_for(AgentRole.VISION_CRITIC) == []
    assert summary.steps.count("feedback-withheld:A") == 1, summary.steps


def test_condition_b_repairs_the_same_defect_from_the_same_initial_scene(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    """Matched blocks differ only in the mechanism flag: B gets the evidence and repairs."""
    a_summary, a_candidates, _ = _run_condition(db_engine, run_repository, tmp_path / "a", "A")
    b_summary, b_candidates, b_model = _run_condition(
        db_engine, run_repository, tmp_path / "b", "B"
    )
    assert (a_summary.status, b_summary.status) == ("FAILED", "ACCEPTED")
    assert a_candidates[0].spec_hash == b_candidates[0].spec_hash
    assert [candidate.kind for candidate in b_candidates] == ["initial", "debug"]
    assert len(b_model.calls_for(AgentRole.EVOLUTION)) == 1


def test_condition_a_still_repairs_compiler_class_failures(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    """Compile repair is part of every condition (plan section 6): diagnostics reach A's debugger."""
    summary, candidates, model = _run_condition(
        db_engine, run_repository, tmp_path, "A", executor=_ShortPipeFailsBuild()
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial", "debug"]
    assert "critique:error-evidence" in summary.steps
    assert "feedback-withheld:A" not in summary.steps
    payloads = [call.payload for call in model.calls_for(AgentRole.FUNCTIONAL_CRITIC)]
    assert [payload["input"]["stage"] for payload in payloads] == ["build"]
    assert payloads[0]["input"]["compile_ok"] is False


def test_condition_a_withholds_test_stage_failures_without_a_frame(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    """An EditMode failure is measured functional state, not a compiler diagnostic."""
    summary, candidates, model = _run_condition(
        db_engine, run_repository, tmp_path, "A", executor=_ShortPipeFailsUnity()
    )
    assert summary.status == "FAILED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial"]
    assert model.calls_for(AgentRole.FUNCTIONAL_CRITIC) == []
    assert summary.steps.count("feedback-withheld:A") == 1, summary.steps


def test_condition_a_clean_run_is_judged_by_the_same_final_assessor(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, _payload())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    summary, candidates, model = _run_condition(
        db_engine, run_repository, tmp_path, "A", model=model
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial"]
    # The three replay assessments are the shared final assessor; A never saw their output.
    assert len(model.calls_for(AgentRole.VISION_CRITIC)) == 3
    assert model.calls_for(AgentRole.FUNCTIONAL_CRITIC) == []


def _lighting_proposal(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del context
    return {
        "parent_candidate_id": payload["input"]["parent_candidate_id"],
        "kind": "refine",
        "hypothesis": "restoring the entry-light proxy brightens the exit relative to the interior",
        "predicted_metric": "lighting_contrast",
        "before_value": 1.0,
        "target_value": 1.5,
        "patches": [
            {"op": "replace", "json_pointer": "/lighting/entry_proxy_intensity", "value": 800.0}
        ],
        "evidence_ids": [],
        "search_result_ids": [],
        "reason": "repair the cited luminance finding",
    }


def test_condition_c_refines_a_lighting_defect_from_the_measured_ratio_even_when_the_critic_passes(
    db_engine, run_repository, tmp_path
):  # type: ignore[no-untyped-def]
    """A live critic called a flat-lit scene fine; the measured near/mid ratio still drives the repair."""
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, defect_spec("lighting_no_entry").to_jsonable())
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    model.always(AgentRole.EVOLUTION, _lighting_proposal)
    summary, candidates, model = _run_condition(
        db_engine, run_repository, tmp_path, "C", model=model
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert [candidate.kind for candidate in candidates] == ["initial", "refine"]
    assert float(candidates[0].spec_json["lighting"]["entry_proxy_intensity"]) == 0.0
    assert float(candidates[1].spec_json["lighting"]["entry_proxy_intensity"]) == 800.0
    assert "refine-child-requested" in summary.steps
    sent = model.calls_for(AgentRole.EVOLUTION)[0].payload["input"]["critiques"]
    findings = [f for critique in sent for f in critique["findings"]]
    assert any(f["metric"] == "lighting_contrast" for f in findings)


def test_mechanism_table_matches_plan_section_six():
    assert MECHANISMS["A"].initial_candidates == 1 and not MECHANISMS["A"].rich_feedback
    assert MECHANISMS["B"].rich_feedback and MECHANISMS["B"].vision_trajectories == 0
    assert MECHANISMS["C"].vision_trajectories == 1 and not MECHANISMS["C"].tournament
    assert MECHANISMS["D"].initial_candidates == 3 and MECHANISMS["D"].tournament
    assert MECHANISMS["E"].targeted_search and not MECHANISMS["E"].ensemble
    assert MECHANISMS["F"].vision_trajectories == 3 and MECHANISMS["F"].ensemble
