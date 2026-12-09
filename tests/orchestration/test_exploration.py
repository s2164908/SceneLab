"""Conditions D, E and F in the run pipeline: tournament, branching, search and meta-review (T13/T14).

Everything runs offline against disposable PostgreSQL with the simulated executor and scripted roles,
so these tests establish the orchestration (ordering, caps, persistence, idempotency) and nothing
about how a real model judges a scene.
"""

from __future__ import annotations

import itertools
import json
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab.agents.goal_compiler import CompiledGoal, reference_goal
from scenelab.agents.search import HttpSearchFetcher, SearchAgent
from scenelab.contracts.agents import AgentRole, SearchResult
from scenelab.contracts.errors import BudgetExhaustedError, ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.goals import Question
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.orchestration.pipeline import AGENT_TASK_PREFIX, PipelineSummary, pipeline_for_tests
from scenelab.storage.artifacts import InMemoryArtifactStore
from scenelab.storage.models import (
    CandidateRow,
    CritiqueRow,
    EventRow,
    JobRow,
    RankingRow,
    RunRow,
    TaskRow,
)
from tests.fakes.models import FakeModelPort
from tests.orchestration.test_pipeline import (
    _critique_draft,
    _functional_with_failed_checks,
    _passing_visual,
    _payload,
    _ReferenceGoal,
)


def _planner(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    """Each variant is a different, valid scene (a different entry-light intensity)."""
    del context
    spec = _payload()
    index = int(payload["input"].get("variant", {"index": 1})["index"])
    spec["lighting"]["entry_proxy_intensity"] = 650.0 + 30.0 * index
    return spec


def _evolution(counter: itertools.count) -> Any:  # type: ignore[type-arg]
    def propose(payload: dict[str, Any], context: Any) -> dict[str, Any]:
        del context
        step = next(counter)
        notes = payload["input"].get("search_notes", [])
        return {
            "parent_candidate_id": payload["input"]["parent_candidate_id"],
            "kind": "refine",
            "hypothesis": "a different entry-light intensity changes the exit contrast",
            "predicted_metric": "lighting_contrast",
            "before_value": None,
            "target_value": None,
            "patches": [
                {
                    "op": "replace",
                    "json_pointer": "/lighting/entry_proxy_intensity",
                    "value": 900.0 + 11.0 * step,
                }
            ],
            "evidence_ids": [],
            "search_result_ids": notes[:1],
            "reason": "explore the lighting",
        }

    return propose


def _ranker(payload: dict[str, Any], context: Any) -> dict[str, Any]:
    del payload, context
    return {"winner": "left", "reason": "the left side reads brighter", "cited_frame_ids": []}


def _meta(action: str = "continue") -> Any:
    def review(payload: dict[str, Any], context: Any) -> dict[str, Any]:
        del context
        return {
            "run_id": payload["input"]["run_id"],
            "round": payload["input"]["round"],
            "action": action,
            "reason": f"scripted {action}",
            "evidence_ids": [],
            "unresolved_disagreements": [],
            "next_focus": None,
        }

    return review


def _model(*, condition: str = "D", evolution: Any = None) -> FakeModelPort:
    model = FakeModelPort()
    model.always(AgentRole.PLANNER, _planner)
    model.always(AgentRole.FUNCTIONAL_CRITIC, _functional_with_failed_checks)
    model.always(AgentRole.VISION_CRITIC, _passing_visual)
    model.always(AgentRole.EVOLUTION, evolution or _evolution(itertools.count()))
    model.always(AgentRole.RANKER, _ranker)
    if condition == "F":
        model.always(AgentRole.META_REVIEW, _meta())
    return model


def _explore(  # type: ignore[no-untyped-def]
    db_engine,
    run_repository,
    tmp_path,
    *,
    condition: str = "D",
    budget: BudgetLimits | None = None,
    model: FakeModelPort | None = None,
    goal_compiler: Any = None,
    search: Any = None,
    max_steps: int = 60,
):
    run = run_repository.create_run(
        RunRequest(
            prompt="exploration test run",
            benchmark_fixture="pipe20",
            condition=condition,  # type: ignore[arg-type]
            seed=11,
            budget=budget or BudgetLimits(wall_time_s=600),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"explore-{uuid.uuid4().hex[:8]}",
    )
    model = model or _model(condition=condition)
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=goal_compiler or _ReferenceGoal(),
        workspace_root=tmp_path / "ws",
        search=search,
    )
    summary = pipeline.run_until_terminal(run.run_id, max_steps=max_steps)
    return run, pipeline, summary, model


def _rows(db_engine, run_id):  # type: ignore[no-untyped-def]
    with Session(db_engine) as session:
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at)
            )
        )
        rankings = list(
            session.scalars(
                select(RankingRow)
                .where(RankingRow.run_id == run_id)
                .order_by(RankingRow.created_at)
            )
        )
        stored = session.get(RunRow, run_id)
    return candidates, rankings, stored


def test_condition_d_ranks_each_round_branches_and_replays_the_global_best(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    run, _pipeline, summary, model = _explore(db_engine, run_repository, tmp_path)
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    candidates, rankings, stored = _rows(db_engine, run.run_id)
    by_round: dict[int, list[CandidateRow]] = {}
    for candidate in candidates:
        by_round.setdefault(candidate.round, []).append(candidate)
    # Three initial candidates, then three children per round until two rounds stop improving.
    assert [len(by_round[r]) for r in sorted(by_round)] == [3, 3, 3]
    assert {c.kind for c in by_round[0]} == {"initial"}
    assert {c.kind for c in by_round[1] + by_round[2]} == {"refine"}
    assert len({c.spec_hash for c in candidates}) == 9, (
        "siblings and children are distinct snapshots"
    )
    earlier = {c.id for c in by_round[0]}
    assert all(child.parent_id in earlier for child in by_round[1])
    # One persisted ranking per round; the schedule stays inside 6 per round and 18 per run.
    decisions = [r.output_json for r in rankings]
    assert [d["round"] for d in decisions] == [0, 1, 2]
    comparisons = [len(d["pairwise_comparisons"]) for d in decisions]
    assert all(count <= 6 for count in comparisons) and sum(comparisons) <= 18
    assert comparisons == [4, 6, 6], "a reversed repeat only when every pair already ran"
    assert len(model.calls_for(AgentRole.RANKER)) == sum(comparisons)
    assert len(model.calls_for(AgentRole.PLANNER)) == 3
    assert str(stored.winner_id) == decisions[-1]["winner_id"]
    assert any(step.startswith("replay-scheduled:no improvement") for step in summary.steps)
    with Session(db_engine) as session:
        replays = list(
            session.scalars(
                select(JobRow).where(JobRow.run_id == run.run_id, JobRow.kind == "final_replay")
            )
        )
    assert sorted(job.seed for job in replays) == [11, 22, 33]
    assert all(job.candidate_id == stored.winner_id for job in replays)


def test_the_planner_is_asked_for_distinct_variants_of_the_initial_candidates(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    _unused, _pipeline, _summary, model = _explore(
        db_engine, run_repository, tmp_path, budget=BudgetLimits(exploration_rounds=1)
    )
    variants = [call.payload["input"]["variant"] for call in model.calls_for(AgentRole.PLANNER)]
    assert variants == [{"index": 1, "of": 3}, {"index": 2, "of": 3}, {"index": 3, "of": 3}]


def test_exploration_stops_at_the_round_cap(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    run, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    candidates, rankings, _ = _rows(db_engine, run.run_id)
    assert max(c.round for c in candidates) == 1 and len(candidates) == 6
    assert len(rankings) == 2
    assert "replay-scheduled:exploration round cap reached" in summary.steps


def test_exploration_stops_at_the_candidate_cap(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    run, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        budget=BudgetLimits(wall_time_s=600, candidate_cap=4),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    candidates, _rankings, _ = _rows(db_engine, run.run_id)
    assert len(candidates) == 4
    assert "replay-scheduled:candidate cap reached" in summary.steps


def test_a_ranking_model_failure_falls_back_to_the_numeric_order(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    model = _model()
    model.always(
        AgentRole.RANKER, SceneLabError("provider down", code=ErrorCode.MODEL_PROVIDER_ERROR)
    )
    run, _pipeline, summary, _ = _explore(
        db_engine,
        run_repository,
        tmp_path,
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
        model=model,
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    _candidates, rankings, _ = _rows(db_engine, run.run_id)
    first = rankings[0].output_json
    assert first["pairwise_comparisons"] == []
    assert any("ranking model unavailable" in note for note in first["uncertainties"])
    assert first["winner_id"] is not None


def test_a_restart_before_the_children_exist_does_not_request_them_twice(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    run = run_repository.create_run(
        RunRequest(
            prompt="restart test",
            benchmark_fixture="pipe20",
            condition="D",
            seed=11,
            budget=BudgetLimits(wall_time_s=600),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"explore-{uuid.uuid4().hex[:8]}",
    )
    pipeline = pipeline_for_tests(
        db_engine,
        _model(),
        store=InMemoryArtifactStore(),
        goal_compiler=_ReferenceGoal(),
        workspace_root=tmp_path / "ws",
    )
    for _ in range(12):
        summary = pipeline.step(run.run_id)
        if any(step.startswith("explore:round0") for step in summary.steps):
            break
    else:  # pragma: no cover
        pytest.fail("the first round never requested children")
    # The process "restarts" before the scheduler applied the requests; the round is closed again.
    pipeline.exploration.close_round(run.run_id, PipelineSummary(run_id=run.run_id))
    with Session(db_engine) as session:
        requested = list(
            session.scalars(
                select(EventRow).where(
                    EventRow.run_id == run.run_id,
                    EventRow.type == EventType.CHILD_REQUESTED.value,
                )
            )
        )
    assert len(requested) == 3
    assert {event.payload_json["explore_round"] for event in requested} == {0}


def test_conditions_a_to_c_never_use_the_tournament(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    for condition in ("B", "C"):
        run, _pipeline, summary, model = _explore(
            db_engine, run_repository, tmp_path / condition, condition=condition
        )
        assert summary.status == "ACCEPTED", "\n".join(summary.steps)
        candidates, rankings, _ = _rows(db_engine, run.run_id)
        assert len(candidates) == 1 and rankings == []
        assert (
            model.calls_for(AgentRole.RANKER) == [] and model.calls_for(AgentRole.META_REVIEW) == []
        )


# --- E: targeted search ------------------------------------------------------------------------------
class _GoalWithQuestion:
    """The reference goal plus one concrete clarification question (the search trigger)."""

    def compile_or_reference(self, prompt: str, context: Any, *, fixture_id: str) -> CompiledGoal:
        base = reference_goal(
            prompt,
            fixture_id,
            reason="exploration test goal",
            idempotency_key=context.idempotency_key,
        )
        question = Question(
            question_id="q_urp_capture",
            text="Which URP API captures a camera frame to a texture?",
            kind="clarification",
        )
        goal = base.goal.model_copy(update={"uncertainties": [*base.goal.uncertainties, question]})
        return CompiledGoal(goal=goal, provenance=base.provenance)


class _FakeSearch:
    def __init__(self) -> None:
        self.questions: list[str] = []

    def resolve(self, question: Question, context: Any) -> list[SearchResult]:
        del context
        self.questions.append(question.question_id)
        return [
            SearchResult(
                question_id=question.question_id,
                url="https://docs.unity3d.com/Manual/urp.html",
                title="URP manual",
                retrieved_at=datetime(2026, 10, 5, tzinfo=UTC),
                content_sha256="a" * 64,
                excerpt="Use the camera's targetTexture.",
                publisher="docs.unity3d.com",
                citation_id="docs_unity3d_com_aaaaaaaa",
            )
        ]


def test_condition_e_searches_a_concrete_question_once_and_children_cite_it(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    search = _FakeSearch()
    run, _pipeline, summary, model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=_GoalWithQuestion(),
        search=search,
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert search.questions == ["q_urp_capture"], "one concrete question, searched once per run"
    assert "search:q_urp_capture:1" in summary.steps
    sent = [c.payload["input"]["search_notes"] for c in model.calls_for(AgentRole.EVOLUTION)]
    assert all(notes == ["docs_unity3d_com_aaaaaaaa"] for notes in sent)
    evidence = [c.payload["input"]["search_evidence"] for c in model.calls_for(AgentRole.EVOLUTION)]
    expected = _FakeSearch().resolve(Question(question_id="q_urp_capture", text="API"), None)[0]
    assert all(notes == [expected.model_dump(mode="json")] for notes in evidence)
    candidates, _rankings, _ = _rows(db_engine, run.run_id)
    cited = [c.mutation_json["search_result_ids"] for c in candidates if c.mutation_json]
    assert cited and all(ids == ["docs_unity3d_com_aaaaaaaa"] for ids in cited)
    with Session(db_engine) as session:
        tasks = list(
            session.scalars(
                select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
            )
        )
    assert [t.role for t in tasks] == ["search"] and tasks[0].status == "SUCCEEDED"
    archived = json.loads(tasks[0].output_ref)
    assert archived["results"] == [expected.model_dump(mode="json")]
    assert archived["question"]["question_id"] == "q_urp_capture"


def test_search_evidence_restores_without_another_search_or_model_call(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    from scenelab.orchestration.exploration import Exploration

    search = _FakeSearch()
    run, pipeline, _summary, model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=_GoalWithQuestion(),
        search=search,
        max_steps=1,
    )
    restarted = Exploration(pipeline)
    snapshot = restarted._snapshot(run.run_id)
    assert snapshot is not None
    before_calls = len(model.calls)
    restored = restarted._search(run.run_id, snapshot, PipelineSummary(run_id=run.run_id))
    expected = _FakeSearch().resolve(Question(question_id="q_urp_capture", text="API"), None)
    assert [note.model_dump(mode="json") for note in restored] == [
        note.model_dump(mode="json") for note in expected
    ]
    assert search.questions == ["q_urp_capture"] and len(model.calls) == before_calls
    pipeline.run_until_terminal(run.run_id)
    assert all(
        call.payload["input"]["search_evidence"] == [expected[0].model_dump(mode="json")]
        for call in model.calls_for(AgentRole.EVOLUTION)
    )


def test_legacy_search_ids_do_not_fabricate_evidence_or_repeat_search(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    search = _FakeSearch()
    run, pipeline, _summary, model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=_GoalWithQuestion(),
        search=search,
        max_steps=1,
    )
    with Session(db_engine) as session, session.begin():
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
        task.output_ref = json.dumps(
            [
                {
                    "citation_id": "docs_unity3d_com_aaaaaaaa",
                    "url": "https://docs.unity3d.com/Manual/urp.html",
                    "content_sha256": "a" * 64,
                }
            ]
        )
    snapshot = pipeline.exploration._snapshot(run.run_id)
    assert snapshot is not None
    summary = PipelineSummary(run_id=run.run_id)
    calls = len(model.calls)
    assert pipeline.exploration._search(run.run_id, snapshot, summary) == []
    assert search.questions == ["q_urp_capture"] and len(model.calls) == calls
    assert "search-evidence-unavailable:legacy-content-missing" in summary.steps


@pytest.mark.parametrize("damage", ["missing-excerpt", "bad-provenance", "duplicate"])
def test_restored_source_validation_reports_corruption_but_not_duplicates(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path, damage
):
    search = _FakeSearch()
    run, pipeline, _summary, model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=_GoalWithQuestion(),
        search=search,
        max_steps=1,
    )
    with Session(db_engine) as session, session.begin():
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
        payload = json.loads(task.output_ref)
        if damage == "missing-excerpt":
            payload["results"][0].pop("excerpt")
        elif damage == "bad-provenance":
            payload["results"][0]["content_sha256"] = "invalid-source-hash"
        else:
            payload["results"].append(payload["results"][0].copy())
        task.output_ref = json.dumps(payload)
    snapshot = pipeline.exploration._snapshot(run.run_id)
    assert snapshot is not None
    calls = len(model.calls)
    summary = PipelineSummary(run_id=run.run_id)
    restored = pipeline.exploration._search(run.run_id, snapshot, summary)
    assert len(restored) == (1 if damage == "duplicate" else 0)
    diagnostic = "search-evidence-unavailable:invalid-saved-content"
    assert summary.steps.count(diagnostic) == (0 if damage == "duplicate" else 1)
    assert all(len(step) < 100 for step in summary.steps)
    assert search.questions == ["q_urp_capture"] and len(model.calls) == calls


def test_unavailable_search_saves_sanitized_failure_and_does_not_repeat(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    class Unavailable:
        calls = 0

        def resolve(self, question, context):
            self.calls += 1
            raise SceneLabError(
                "no source: api_key=hiddencredential\n" + "x" * 900,
                code=ErrorCode.SEARCH_UNAVAILABLE,
            )

    search = Unavailable()
    run, pipeline, summary, _model_used = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=_GoalWithQuestion(),
        search=search,
    )
    assert search.calls == 1 and summary.status == "ACCEPTED"
    with Session(db_engine) as session:
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
    assert task.error_code == "SEARCH_UNAVAILABLE" and task.status == "FAILED"
    failure = json.loads(task.output_ref)["error"]
    assert failure["code"] == "SEARCH_UNAVAILABLE"
    assert "hiddencredential" not in failure["message"]
    assert "[REDACTED]" in failure["message"] and len(failure["message"]) <= 500
    assert "\n" not in failure["message"]
    assert pipeline.exploration._stored_notes(run.run_id) == []


class _NoDiscovery:
    """A fetcher that must never be asked: a query the budget refused is never sent anywhere."""

    def search(self, query):  # type: ignore[no-untyped-def]
        raise AssertionError("a query the budget refused was sent to discovery")

    def fetch(self, url):  # type: ignore[no-untyped-def]
        raise AssertionError("a page was fetched for a query the budget refused")


def _search_denied(cap: str) -> FakeModelPort:
    """The E model, with every call of the search role refused by the named cap."""
    model = _model(condition="E")
    model.always(
        AgentRole.SEARCH,
        BudgetExhaustedError(
            f"{cap} refused the search role's reservation", cap=cap, observed=1.01, limit=1.0
        ),
    )
    return model


def test_a_budget_denial_writing_the_search_query_ends_the_run_for_budget(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    """The run's inference cap refused the search role's call. That is the run's budget outcome:
    the search row records BUDGET_EXHAUSTED and the cap, not SEARCH_UNAVAILABLE, and the run ends
    STOPPED_BUDGET as it does when a critic's call is refused (roadmap WS3 #4)."""
    model = _search_denied("inference_usd")
    run, _pipeline, summary, _model_used = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        model=model,
        goal_compiler=_GoalWithQuestion(),
        search=SearchAgent(model, _NoDiscovery()),
    )
    assert summary.terminal and summary.status == "STOPPED_BUDGET", "\n".join(summary.steps)
    assert "search-denied:BUDGET_EXHAUSTED:inference_usd" in summary.steps
    assert "stopped-budget:inference_usd" in summary.steps
    assert not any(step.startswith("search-unavailable") for step in summary.steps)
    assert not any(step.startswith("replay-scheduled") for step in summary.steps)
    assert len(model.calls_for(AgentRole.SEARCH)) == 1
    assert model.calls_for(AgentRole.EVOLUTION) == [], "no child was proposed after the denial"
    with Session(db_engine) as session:
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
        stored = session.get(RunRow, run.run_id)
    assert task.role == "search" and task.status == "FAILED"
    assert task.error_code == "BUDGET_EXHAUSTED"
    failure = json.loads(task.output_ref)["error"]
    assert failure["code"] == "BUDGET_EXHAUSTED"
    assert failure["detail"] == {"cap": "inference_usd", "observed": 1.01, "limit": 1.0}
    assert stored.binding_cap == "inference_usd"


def test_a_search_denial_by_a_cap_that_does_not_bound_the_run_propagates_and_is_not_repeated(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    """No model concurrency slot says nothing about the run's own budget: it propagates, as it does
    for a critic. The refusal is on the record first, so a resumed run does not ask again (the
    gateway would not resend that call anyway) and finishes without search."""
    run = run_repository.create_run(
        RunRequest(
            prompt="search refused by a transient cap",
            benchmark_fixture="pipe20",
            condition="E",
            seed=11,
            budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"explore-{uuid.uuid4().hex[:8]}",
    )
    model = _search_denied("model_concurrency")
    pipeline = pipeline_for_tests(
        db_engine,
        model,
        store=InMemoryArtifactStore(),
        goal_compiler=_GoalWithQuestion(),
        workspace_root=tmp_path / "ws",
        search=SearchAgent(model, _NoDiscovery()),
    )
    with pytest.raises(BudgetExhaustedError):
        pipeline.run_until_terminal(run.run_id, max_steps=60)
    with Session(db_engine) as session:
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
    assert task.status == "FAILED" and task.error_code == "BUDGET_EXHAUSTED"
    assert json.loads(task.output_ref)["error"]["detail"]["cap"] == "model_concurrency"
    resumed = pipeline.run_until_terminal(run.run_id, max_steps=60)
    assert resumed.status == "ACCEPTED", "\n".join(resumed.steps)
    assert len(model.calls_for(AgentRole.SEARCH)) == 1, "the refused search was not repeated"


def test_a_malformed_discovered_link_is_recorded_as_unavailable_and_the_run_carries_on(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    """``https://[broken`` used to raise ValueError out of discovery. Only SceneLabError is caught
    here, so the run failed, and ``--resume`` repeated the failure."""
    requested: list[str] = []

    def respond(request):
        requested.append(str(request.url))
        return httpx.Response(200, text='<a class="result__a" href="https://[broken">Broken</a>')

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        search = SearchAgent(None, HttpSearchFetcher(client=client))
        run, pipeline, first, _model_used = _explore(
            db_engine,
            run_repository,
            tmp_path,
            condition="E",
            budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
            goal_compiler=_GoalWithQuestion(),
            search=search,
            max_steps=1,
        )
        assert "search-unavailable:SEARCH_UNAVAILABLE" in first.steps, "\n".join(first.steps)
        with Session(db_engine) as session:
            task = session.scalar(
                select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
            )
        assert task.status == "FAILED" and task.error_code == "SEARCH_UNAVAILABLE"
        searched = len(requested)
        assert searched == len(search.allowed_domains)
        # Resuming reads the stored failure instead of searching again, and the run finishes.
        snapshot = pipeline.exploration._snapshot(run.run_id)
        assert snapshot is not None
        resumed = PipelineSummary(run_id=run.run_id)
        assert pipeline.exploration._search(run.run_id, snapshot, resumed) == []
        finished = pipeline.run_until_terminal(run.run_id)
        assert finished.status == "ACCEPTED", "\n".join(finished.steps)
        assert len(requested) == searched


def test_a_failed_search_row_stores_what_was_sent_and_what_answered(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path, monkeypatch
):
    """run-r3-E-search kept only the generic SEARCH_UNAVAILABLE, so throttling could not be told
    from a rejected query. The failed row now also carries a bounded detail under ``error``, and
    a row written before that (no ``detail``) still restores."""
    monkeypatch.delenv("SCENELAB_SEARXNG_URL", raising=False)

    def respond(request):
        return httpx.Response(202, text="")  # DuckDuckGo throttling: no result links at all

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        search = SearchAgent(None, HttpSearchFetcher(client=client))
        run, pipeline, _first, _model_used = _explore(
            db_engine,
            run_repository,
            tmp_path,
            condition="E",
            budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
            goal_compiler=_GoalWithQuestion(),
            search=search,
            max_steps=1,
        )
    with Session(db_engine) as session:
        task = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
    payload = json.loads(task.output_ref)
    assert sorted(payload) == ["error", "question", "results", "schema_version"]
    assert payload["schema_version"] == "2" and payload["results"] == []
    failure = payload["error"]
    assert failure["code"] == "SEARCH_UNAVAILABLE"
    assert (
        failure["message"] == "no allowlisted primary source could be retrieved for this question"
    )
    detail = failure["detail"]
    assert detail["query"] == "Which URP API captures a camera frame to a texture?"
    assert detail["discovery"] == [
        {"transport": "duckduckgo", "domain": domain, "status": 202, "links": 0, "accepted": 0}
        for domain in search.allowed_domains
    ]
    # The shape of the row run-r3-E-search wrote: no detail. It restores without a repeat search.
    with Session(db_engine) as session, session.begin():
        stored = session.scalar(
            select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
        )
        legacy = json.loads(stored.output_ref)
        legacy["error"].pop("detail")
        stored.output_ref = json.dumps(legacy, sort_keys=True)
    snapshot = pipeline.exploration._snapshot(run.run_id)
    assert snapshot is not None
    summary = PipelineSummary(run_id=run.run_id)
    assert pipeline.exploration._search(run.run_id, snapshot, summary) == []
    assert pipeline.exploration._stored_notes(run.run_id, summary) == []
    assert not any(step.startswith("search") for step in summary.steps), summary.steps


def test_search_skips_gate_decisions_and_selects_technical_question(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    class MixedQuestions(_GoalWithQuestion):
        def compile_or_reference(self, prompt, context, *, fixture_id):
            compiled = super().compile_or_reference(prompt, context, fixture_id=fixture_id)
            policy_question = Question(
                question_id="q_pipe_radius",
                text="The prompt specifies a 1 m inner radius, but no global gate covers radius; "
                "should the radius be treated as a pass criterion or only as scene geometry?",
            )
            return CompiledGoal(
                goal=compiled.goal.model_copy(
                    update={
                        "uncertainties": [policy_question, *compiled.goal.uncertainties],
                    }
                ),
                provenance=compiled.provenance,
            )

    search = _FakeSearch()
    run, _pipeline, summary, _model_used = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        goal_compiler=MixedQuestions(),
        search=search,
    )
    assert search.questions == ["q_urp_capture"]
    assert "search-skipped:q_pipe_radius:operator-decision" in summary.steps
    with Session(db_engine) as session:
        tasks = list(
            session.scalars(
                select(TaskRow).where(TaskRow.run_id == run.run_id, TaskRow.kind != "agent")
            )
        )
    skipped = next(task for task in tasks if task.status == "SKIPPED")
    assert json.loads(skipped.output_ref)["skip_reason"] == "operator-decision"


def test_condition_e_without_a_search_port_records_it_and_carries_on(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    _unused, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="E",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
        goal_compiler=_GoalWithQuestion(),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert "search-unavailable:no-search-port" in summary.steps


def test_condition_d_never_searches_even_when_a_question_exists(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    search = _FakeSearch()
    _unused, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="D",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
        goal_compiler=_GoalWithQuestion(),
        search=search,
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert search.questions == []


def test_a_proposal_that_cites_an_unretrieved_source_is_rejected(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    def evolution(payload: dict[str, Any], context: Any) -> dict[str, Any]:
        proposal = _evolution(itertools.count())(payload, context)
        proposal["search_result_ids"] = ["never_retrieved_1"]
        return proposal

    _unused, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="D",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        model=_model(evolution=evolution),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    assert "explore-rejected:unknown-citation" in summary.steps
    assert not any(step.startswith("explore-child-requested") for step in summary.steps)
    assert any(step.startswith("replay-scheduled") for step in summary.steps)


def test_a_proposal_that_patches_a_pointer_off_the_allowlist_says_which_one(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    def evolution(payload: dict[str, Any], context: Any) -> dict[str, Any]:
        proposal = _evolution(itertools.count())(payload, context)
        proposal["patches"] = [
            {"op": "replace", "json_pointer": "/lighting/sun_gain", "value": 3.0}
        ]
        return proposal

    _unused, _pipeline, summary, _unused_model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="D",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=2),
        model=_model(evolution=evolution),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    denied = [step for step in summary.steps if step.startswith("explore-denied")]
    assert denied and denied[0].startswith("explore-denied:POLICY_DENIED:"), denied
    assert "/lighting/sun_gain" in denied[0], "the step names the offending pointer"
    assert not any(step.startswith("explore-child-requested") for step in summary.steps)


def test_the_evolution_role_sees_the_constraints_and_the_scene_a_planner_wrote(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    _run, _pipeline, _summary, model = _explore(db_engine, run_repository, tmp_path)
    calls = model.calls_for(AgentRole.EVOLUTION)
    assert calls, "exploration asked the evolution role for children"
    for call in calls:
        shown = call.payload["input"]
        assert shown["parent_spec"]["scene_id"], "the scene a planner wrote is shown"
        assert {c["metric"] for c in shown["hard_constraints"]} >= {
            "pipe_length_m",
            "robot_max_z_m",
        }


# --- F: three trajectories and meta-review ----------------------------------------------------------------
def _call_key(db_engine, key: str) -> str:  # type: ignore[no-untyped-def]
    """The driver's own key for a call made under its agent task's invocation key."""
    if not key.startswith("task:"):
        return key
    with Session(db_engine) as session:
        task = session.get(TaskRow, uuid.UUID(key.removeprefix("task:")))
    assert task is not None and task.kind == "agent"
    return task.idempotency_key.removeprefix(AGENT_TASK_PREFIX)


def test_condition_f_runs_three_independent_trajectories_and_a_meta_review_per_round(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    run, _pipeline, summary, model = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="F",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    candidates, _rankings, _ = _rows(db_engine, run.run_id)
    called = [
        _call_key(db_engine, call.context.idempotency_key)
        for call in model.calls_for(AgentRole.VISION_CRITIC)
    ]
    keys = [key for key in called if key.startswith("candidate-vision:")]
    assert len(keys) == 3 * len(candidates) and len(set(keys)) == len(keys)
    assert {key.rsplit(":", 1)[1] for key in keys} == {"t0", "t1", "t2"}
    with Session(db_engine) as session:
        critiques = list(
            session.scalars(select(CritiqueRow).where(CritiqueRow.run_id == run.run_id))
        )
        meta = list(
            session.scalars(
                select(TaskRow).where(
                    TaskRow.run_id == run.run_id,
                    TaskRow.role == "meta_review",
                    TaskRow.kind != "agent",
                )
            )
        )
    per_candidate = [c for c in critiques if c.candidate_id == candidates[0].id]
    assert sorted(c.output_json["critic_id"] for c in per_candidate).count("vision-1") == 3
    assert [json.loads(t.output_ref)["round"] for t in meta] == [0], (
        "one review per continue decision"
    )
    assert json.loads(meta[0].output_ref)["action"] == "continue"
    # Three same-evidence trajectories reached the model with the same frames.
    frame_sets = {call.frame_ids for call in model.calls_for(AgentRole.VISION_CRITIC)}
    assert len(frame_sets) == 1


def test_a_meta_review_that_chooses_replay_stops_exploring(db_engine, run_repository, tmp_path):  # type: ignore[no-untyped-def]
    model = _model(condition="F")
    model.always(AgentRole.META_REVIEW, _meta("replay"))
    run, _pipeline, summary, _ = _explore(
        db_engine, run_repository, tmp_path, condition="F", model=model
    )
    assert summary.status == "ACCEPTED", "\n".join(summary.steps)
    candidates, _rankings, _ = _rows(db_engine, run.run_id)
    assert len(candidates) == 3, "no child was requested"
    assert "replay-scheduled:meta-review chose replay" in summary.steps


def test_conflicting_trajectories_are_recorded_as_dissent_in_the_meta_review(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    def conflicting(payload: dict[str, Any], context: Any) -> dict[str, Any]:
        key = _call_key(db_engine, context.idempotency_key)
        score = 2 if key.endswith(":t1") else 5
        return _critique_draft(
            payload,
            decision="pass",
            scores={
                "prompt_adherence": score,
                "expected_view_robot_visibility": 5,
                "composition": 4,
            },
        )

    model = _model(condition="F")
    model.always(AgentRole.VISION_CRITIC, conflicting)
    run, _pipeline, summary, _ = _explore(
        db_engine,
        run_repository,
        tmp_path,
        condition="F",
        budget=BudgetLimits(wall_time_s=600, exploration_rounds=1),
        model=model,
    )
    del summary
    with Session(db_engine) as session:
        meta = list(
            session.scalars(
                select(TaskRow).where(
                    TaskRow.run_id == run.run_id,
                    TaskRow.role == "meta_review",
                    TaskRow.kind != "agent",
                )
            )
        )
    assert meta, "the meta-review ran"
    disagreements = json.loads(meta[0].output_ref)["unresolved_disagreements"]
    assert "score_range:prompt_adherence=3" in disagreements


def _generated_scenes(db_engine, run_id):  # type: ignore[no-untyped-def]
    """The ``scenes`` list of the event that moved the run from planning to exploring."""
    with Session(db_engine) as session:
        events = list(
            session.scalars(
                select(EventRow).where(EventRow.run_id == run_id).order_by(EventRow.revision)
            )
        )
    return next(event.payload_json["scenes"] for event in events if "scenes" in event.payload_json)


def test_the_event_log_says_the_initial_scenes_came_from_the_planner(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    run, _pipeline, _summary, _ = _explore(db_engine, run_repository, tmp_path)
    scenes = _generated_scenes(db_engine, run.run_id)
    assert [scene["origin"] for scene in scenes] == ["model", "model", "model"]
    assert all(scene["model_id"] == "mock-model-v1" for scene in scenes)
    assert all(len(scene["prompt_template_sha256"]) == 64 for scene in scenes)
    assert len({scene["scene_sha256"] for scene in scenes}) == 3


def test_a_planner_that_fails_is_recorded_as_a_fallback_not_as_a_plan(  # type: ignore[no-untyped-def]
    db_engine, run_repository, tmp_path
):
    model = _model()
    model.always(
        AgentRole.PLANNER,
        SceneLabError("the provider did not answer", code=ErrorCode.MODEL_PROVIDER_ERROR),
    )
    run, _pipeline, _summary, _ = _explore(db_engine, run_repository, tmp_path, model=model)
    scenes = _generated_scenes(db_engine, run.run_id)
    # Three failed variants fall back to the same reference scene, which is one candidate.
    assert len(scenes) == 1
    assert scenes[0]["origin"] == "fallback"
    assert "MODEL_PROVIDER_ERROR" in scenes[0]["fallback_reason"]
    assert scenes[0]["warnings"], "the fallback says it is not an interpretation of the goal"
