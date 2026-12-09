"""One prompt through the whole pipeline: the product's front door (plan T13 ``scenelab run``).

Nothing is injected here: no seeded defect and no hidden answer.  The goal compiler reads the prompt,
the planner proposes the initial scenes (three variants for conditions D-F), and execution, the
critics, exploration and the three-seed replay run exactly as they do for a benchmark case.  The
report says where every initial scene came from, so a fallback to the reference scene cannot be
mistaken for a planner result, and which gates the verdict rests on.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scenelab.contracts.evidence import EvidenceManifest
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.eval.mvp import debug_depth, used_simulated_evidence
from scenelab.eval.pipeline_support import (
    OfflinePlanner,
    ReferenceGoalStub,
    build_pipeline,
    scene_fixture_prompt,
)
from scenelab.eval.usage import TimedExecutor, model_usage
from scenelab.evidence.metrics import calculate_metrics
from scenelab.orchestration.pipeline import RunPipeline, simulated_executor
from scenelab.storage.models import (
    CandidateRow,
    EventRow,
    JobRow,
    RankingRow,
    RunRow,
    TaskRow,
    VisualGateReportRow,
)
from scenelab.storage.repository import RunRepository


@dataclass
class PromptRunReport:
    """What one prompt run did and what the verdict rests on (every number is observed)."""

    run_id: UUID
    prompt_sha256: str
    fixture: str
    condition: str
    seed: int
    status: str
    accepted: bool
    terminal_reason: str | None
    goal_fallback: bool
    scenes: list[dict[str, Any]]
    initial_candidates: int
    initial_hard_pass: int
    candidates: int
    children: int
    debug_depth: int
    exploration_rounds: int
    rankings: int
    tasks: dict[str, int]
    winner_candidate_id: UUID | None
    winner_score: float | None
    winner_metrics: dict[str, Any] | None
    visual_gates: dict[str, int]
    jobs: int
    invocations: int
    inference_usd: float
    input_tokens: int
    output_tokens: int
    worker_seconds: float
    wall_seconds: float
    simulated: bool
    v_calibrated: bool
    steps: list[str] = field(default_factory=list)

    @property
    def planner_scenes(self) -> int:
        """Initial scenes that really came from the planner model."""
        return sum(1 for scene in self.scenes if scene.get("origin") == "model")

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": str(self.run_id),
            "prompt_sha256": self.prompt_sha256,
            "fixture": self.fixture,
            "condition": self.condition,
            "seed": self.seed,
            "status": self.status,
            "accepted": self.accepted,
            "terminal_reason": self.terminal_reason,
            "goal_fallback": self.goal_fallback,
            "scenes": self.scenes,
            "planner_scenes": self.planner_scenes,
            "initial_candidates": self.initial_candidates,
            "initial_hard_pass": self.initial_hard_pass,
            "candidates": self.candidates,
            "children": self.children,
            "debug_depth": self.debug_depth,
            "exploration_rounds": self.exploration_rounds,
            "rankings": self.rankings,
            "tasks": self.tasks,
            "winner_candidate_id": None
            if self.winner_candidate_id is None
            else str(self.winner_candidate_id),
            "winner_score": self.winner_score,
            "winner_metrics": self.winner_metrics,
            "visual_gates": self.visual_gates,
            "jobs": self.jobs,
            "invocations": self.invocations,
            "inference_usd": self.inference_usd,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "worker_seconds": self.worker_seconds,
            "wall_seconds": self.wall_seconds,
            "simulated": self.simulated,
            "v_calibrated": self.v_calibrated,
            "steps": list(self.steps),
        }


def default_prompt() -> str:
    """The reference prompt of the pipe20 benchmark fixture."""
    return scene_fixture_prompt()


def run_prompt_case(
    engine: Any,
    model: Any,
    *,
    prompt: str,
    fixture: str = "pipe20",
    condition: str = "F",
    seed: int = 11,
    live: bool = False,
    policy: Any = None,
    store: Any = None,
    workspace_root: Path | None = None,
    executor: Any = None,
    search: Any = None,
    budget_usd: float | None = None,
    exploration_rounds: int | None = None,
    candidate_cap: int | None = None,
    max_steps: int = 24,
    repository: RunRepository | None = None,
    on_created: Callable[[UUID], None] | None = None,
) -> PromptRunReport:
    """Create one run for ``prompt``, drive it to a terminal state and report what happened.

    ``live`` selects the real goal compiler and planner on ``model``; offline, the goal is the
    reference goal and the initial scenes are recorded fallbacks (lighting variants of the
    reference scene), so an offline run exercises the mechanism and nothing more.
    """
    repository = repository or RunRepository(engine, policy=policy)
    limits: dict[str, Any] = {}
    if budget_usd is not None:
        limits["inference_usd"] = budget_usd
    if exploration_rounds is not None:
        limits["exploration_rounds"] = exploration_rounds
    if candidate_cap is not None:
        limits["candidate_cap"] = candidate_cap
    run = repository.create_run(
        RunRequest(
            prompt=prompt,
            benchmark_fixture=fixture,
            condition=condition,
            seed=seed,
            budget=BudgetLimits(**limits),
        ),
        Caller(caller_id="operator-cli", role=CallerRole.OPERATOR),
        f"run-{uuid4().hex[:12]}",
    )
    if on_created is not None:
        on_created(run.run_id)
    return _drive(
        engine,
        model,
        run.run_id,
        fixture=fixture,
        live=live,
        policy=policy,
        store=store,
        workspace_root=workspace_root,
        executor=executor,
        search=search,
        max_steps=max_steps,
        repository=repository,
    )


def resume_prompt_case(
    engine: Any,
    model: Any,
    run_id: UUID,
    *,
    live: bool = False,
    policy: Any = None,
    store: Any = None,
    workspace_root: Path | None = None,
    executor: Any = None,
    search: Any = None,
    max_steps: int = 24,
    repository: RunRepository | None = None,
) -> PromptRunReport:
    """Continue an interrupted run from what PostgreSQL and the evidence store already hold.

    The run keeps its prompt, condition, seed and caps.  Recovery first reaps expired job leases and
    settles model calls that were sent but never answered; every pipeline phase is idempotent, so
    finished jobs and critiques are not repeated.  ``store`` must be the one the run wrote to.
    """
    from scenelab.orchestration.recovery import RecoveryManager

    with Session(engine) as session:
        row = session.get(RunRow, run_id)
    if row is None:
        raise LookupError(f"run {run_id} does not exist")
    RecoveryManager(engine).recover_run(run_id)
    return _drive(
        engine,
        model,
        run_id,
        fixture=str(row.request_json.get("benchmark_fixture") or "pipe20"),
        live=live,
        policy=policy,
        store=store,
        workspace_root=workspace_root,
        executor=executor,
        search=search,
        max_steps=max_steps,
        repository=repository or RunRepository(engine, policy=policy),
    )


def _drive(
    engine: Any,
    model: Any,
    run_id: UUID,
    *,
    fixture: str,
    live: bool,
    policy: Any,
    store: Any,
    workspace_root: Path | None,
    executor: Any,
    search: Any,
    max_steps: int,
    repository: RunRepository,
) -> PromptRunReport:
    """Run the pipeline on one run until it is terminal and measure what it did."""
    timed = TimedExecutor(executor or simulated_executor)
    if live:
        from scenelab.agents.goal_compiler import GoalCompiler
        from scenelab.agents.planner import ScenePlanner

        goal_compiler: Any = GoalCompiler(model)
        planner: Any = ScenePlanner(model)
    else:
        goal_compiler, planner = ReferenceGoalStub(), OfflinePlanner()
    pipeline = build_pipeline(
        engine,
        model,
        policy=policy,
        store=store,
        workspace_root=workspace_root,
        repository=repository,
        goal_compiler=goal_compiler,
        planner=planner,
        executor=timed,
        fixture=fixture,
        search=search,
    )
    started = time.perf_counter()
    summary = pipeline.run_until_terminal(run_id, max_steps=max_steps)
    wall_seconds = time.perf_counter() - started
    return measure_run(
        engine,
        pipeline,
        run_id,
        steps=list(summary.steps),
        status=summary.status,
        worker_seconds=timed.seconds.get(run_id, 0.0),
        wall_seconds=wall_seconds,
    )


def measure_run(
    engine: Any,
    pipeline: RunPipeline,
    run_id: UUID,
    *,
    steps: list[str],
    status: str,
    worker_seconds: float,
    wall_seconds: float,
) -> PromptRunReport:
    """Read the finished run back from PostgreSQL and the evidence store."""
    with Session(engine) as session:
        row = session.get(RunRow, run_id)
        if row is None:
            raise LookupError(f"run {run_id} does not exist")
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at)
            )
        )
        jobs = list(session.scalars(select(JobRow).where(JobRow.run_id == run_id)))
        rankings = int(
            session.scalar(
                select(func.count()).select_from(RankingRow).where(RankingRow.run_id == run_id)
            )
            or 0
        )
        tasks: dict[str, int] = {}
        # Decision and retrieval rows; the driver's per-call agent tasks are not counted here.
        for role in session.scalars(
            select(TaskRow.role).where(TaskRow.run_id == run_id, TaskRow.kind != "agent")
        ):
            tasks[role] = tasks.get(role, 0) + 1
        gates: dict[str, int] = {}
        for gate_status in session.scalars(
            select(VisualGateReportRow.status).where(VisualGateReportRow.run_id == run_id)
        ):
            gates[gate_status] = gates.get(gate_status, 0) + 1
        events = list(
            session.scalars(
                select(EventRow).where(EventRow.run_id == run_id).order_by(EventRow.revision)
            )
        )
        goal_fallback = False
        scenes: list[dict[str, Any]] = []
        for event in events:
            payload = event.payload_json
            if event.type != "RUN_STATUS_CHANGED":
                continue
            if "fallback" in payload:
                goal_fallback = bool(payload["fallback"])
            if "scenes" in payload:
                scenes = [dict(scene) for scene in payload["scenes"]]
        accepted = bool((row.result_json or {}).get("accepted"))
        winner = next((c for c in candidates if c.id == row.winner_id), None)
        winner_metrics = _winner_metrics(pipeline, winner, jobs)
        roots = [candidate for candidate in candidates if candidate.parent_id is None]
        usage = model_usage(engine, run_id)
        return PromptRunReport(
            run_id=run_id,
            prompt_sha256=row.prompt_hash,
            fixture=str(row.request_json.get("benchmark_fixture") or ""),
            condition=row.condition,
            seed=int(row.request_json.get("seed", 0)),
            status=status,
            accepted=accepted,
            terminal_reason=row.terminal_reason,
            goal_fallback=goal_fallback,
            scenes=scenes,
            initial_candidates=len(roots),
            initial_hard_pass=sum(1 for c in roots if c.hard_gate_status == "pass"),
            candidates=len(candidates),
            children=sum(1 for candidate in candidates if candidate.parent_id is not None),
            debug_depth=debug_depth(candidates),
            exploration_rounds=int(row.exploration_round),
            rankings=rankings,
            tasks=tasks,
            winner_candidate_id=None if winner is None else winner.id,
            winner_score=None if winner is None else winner.rank_score,
            winner_metrics=winner_metrics,
            visual_gates=gates,
            jobs=len(jobs),
            invocations=usage.invocations,
            inference_usd=usage.usd,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            worker_seconds=worker_seconds,
            wall_seconds=wall_seconds,
            simulated=used_simulated_evidence(jobs, pipeline.policy),
            v_calibrated=pipeline.visual_calibrated,
            steps=steps,
        )


def _winner_metrics(
    pipeline: RunPipeline, winner: CandidateRow | None, jobs: list[JobRow]
) -> dict[str, Any] | None:
    """The numeric metrics of the winner's reference execution, when it produced evidence."""
    if winner is None:
        return None
    job = next(
        (
            j
            for j in jobs
            if j.candidate_id == winner.id and j.kind == "reference" and j.manifest_json
        ),
        None,
    )
    if job is None or job.manifest_json is None:
        return None
    manifest = EvidenceManifest.model_validate(job.manifest_json)
    return calculate_metrics(manifest, pipeline.reader).model_dump(mode="json")
