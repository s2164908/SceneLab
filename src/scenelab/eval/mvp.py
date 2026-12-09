"""Seeded-defect demo harness (plan T18).

The injector is benchmark-only: it mutates the typed spec *before* candidate creation and keeps the
case label out of every agent prompt.  Critics only ever see the measured/rendered evidence, so a
repair can only be caused by evidence, never by the hidden answer.  Unsuccessful or budget-stopped
cases are returned as recorded outcomes rather than dropped.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab.contracts.errors import SceneLabError
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.contracts.scene import ScenePatch, SceneSpec, apply_scene_patch, validate_scene
from scenelab.evidence.metrics import calculate_metrics
from scenelab.orchestration.pipeline import RunPipeline
from scenelab.storage.models import CandidateRow, JobRow, RunRow

REPO = Path(__file__).resolve().parents[3]
DEFECT_FIXTURES = REPO / "fixtures" / "defects"
SCENE_FIXTURES = REPO / "fixtures" / "scenes"

MVP_DEFECTS: tuple[str, ...] = (
    "geometry_short_pipe",
    "lighting_no_entry",
    "motion_short_route",
)


@dataclass(frozen=True)
class DefectCase:
    defect_id: str
    defect_class: str
    designated_metric: str
    target_value: float
    hidden_from_agents: bool
    description: str
    defect_value: float | None = None
    baseline_value: float | None = None


CLEAN_CASE_ID = "clean_reference"


def clean_case() -> DefectCase:
    """The engineering suite's control: the unmodified reference scene, no seeded defect."""
    return DefectCase(
        defect_id=CLEAN_CASE_ID,
        defect_class="none",
        designated_metric="pipe_length_m",
        target_value=20.0,
        hidden_from_agents=True,
        description="no seeded defect: the unmodified reference scene",
        baseline_value=20.0,
    )


def load_defect(defect_id: str) -> tuple[DefectCase, list[ScenePatch]]:
    if defect_id == CLEAN_CASE_ID:
        return clean_case(), []
    payload = json.loads((DEFECT_FIXTURES / f"{defect_id}.json").read_text(encoding="utf-8"))
    case = DefectCase(
        defect_id=payload["defect_id"],
        defect_class=payload["defect_class"],
        designated_metric=payload["designated_metric"],
        target_value=float(payload["target_value"]),
        hidden_from_agents=bool(payload.get("hidden_from_agents", True)),
        description=payload.get("description", ""),
        defect_value=(
            None if payload.get("defect_value") is None else float(payload["defect_value"])
        ),
        baseline_value=(
            None if payload.get("baseline_value") is None else float(payload["baseline_value"])
        ),
    )
    patches = [ScenePatch.model_validate(patch) for patch in payload["patches"]]
    return case, patches


def inject_defect(defect_id: str, *, base: SceneSpec | None = None) -> SceneSpec:
    """Benchmark-only: mutate the initial typed spec before any candidate exists."""
    _, patches = load_defect(defect_id)
    if base is None:
        base_payload = json.loads((SCENE_FIXTURES / "pipe20.json").read_text(encoding="utf-8"))
        base = validate_scene(base_payload)
    return apply_scene_patch(base, patches) if patches else base


@dataclass
class CaseResult:
    defect_id: str
    defect_class: str
    condition: str
    seed: int
    run_id: UUID
    status: str
    accepted: bool
    repaired: bool
    designated_metric: str
    before_value: float | None
    after_value: float | None
    target_value: float
    before_source: str = "measured"
    children: int = 0
    steps: list[str] = field(default_factory=list)
    error: str | None = None
    # Evaluation-ledger fields (plan section 6). All default to "not measured" so older records load.
    case_id: str = ""
    terminal_reason: str | None = None
    initial_candidates: int = 0
    initial_hard_pass: int = 0
    candidates: int = 0
    debug_depth: int = 0
    exploration_rounds: int = 0
    winner_score: float | None = None
    jobs: int = 0
    invocations: int = 0
    inference_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    worker_seconds: float = 0.0
    wall_seconds: float = 0.0
    simulated: bool = False
    v_calibrated: bool = False

    @property
    def improved(self) -> bool:
        if self.before_value is None or self.after_value is None:
            return False
        return self.after_value > self.before_value

    def as_dict(self) -> dict[str, Any]:
        return {
            "defect_id": self.defect_id,
            "defect_class": self.defect_class,
            "condition": self.condition,
            "seed": self.seed,
            "run_id": str(self.run_id),
            "status": self.status,
            "accepted": self.accepted,
            "repaired": self.repaired,
            "designated_metric": self.designated_metric,
            "before_value": self.before_value,
            "after_value": self.after_value,
            "before_source": self.before_source,
            "target_value": self.target_value,
            "children": self.children,
            "steps": list(self.steps),
            "error": self.error,
            "case_id": self.case_id,
            "terminal_reason": self.terminal_reason,
            "initial_candidates": self.initial_candidates,
            "initial_hard_pass": self.initial_hard_pass,
            "candidates": self.candidates,
            "debug_depth": self.debug_depth,
            "exploration_rounds": self.exploration_rounds,
            "winner_score": self.winner_score,
            "jobs": self.jobs,
            "invocations": self.invocations,
            "inference_usd": self.inference_usd,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "worker_seconds": self.worker_seconds,
            "wall_seconds": self.wall_seconds,
            "simulated": self.simulated,
            "v_calibrated": self.v_calibrated,
        }

    @classmethod
    def from_dict(cls, record: dict[str, Any]) -> CaseResult:
        payload = dict(record)
        payload["run_id"] = UUID(str(payload["run_id"]))
        return cls(**payload)


@dataclass
class DemoAcceptanceReport:
    cases: list[CaseResult]
    repaired_classes: list[str]
    missing_classes: list[str]

    @property
    def ok(self) -> bool:
        return not self.missing_classes

    def as_dict(self) -> dict[str, Any]:
        return {
            "cases": [case.as_dict() for case in self.cases],
            "repaired_classes": self.repaired_classes,
            "missing_classes": self.missing_classes,
            "ok": self.ok,
        }


def validate_mvp_demo(
    results: list[CaseResult], *, expected_classes: list[str] | None = None
) -> DemoAcceptanceReport:
    """A class counts only when its case was accepted *and* the designated metric was repaired."""
    repaired = sorted(
        {result.defect_class for result in results if result.accepted and result.repaired}
    )
    expected = sorted(
        expected_classes or {load_defect(defect_id)[0].defect_class for defect_id in MVP_DEFECTS}
    )
    return DemoAcceptanceReport(
        cases=list(results),
        repaired_classes=repaired,
        missing_classes=[name for name in expected if name not in repaired],
    )


def run_defect_case(
    engine: Any,
    model: Any,
    *,
    defect_id: str,
    condition: str = "F",
    seed: int = 11,
    policy: Any = None,
    store: Any = None,
    workspace_root: Path | None = None,
    repository: Any = None,
    pipeline: RunPipeline | None = None,
    executor: Any = None,
    max_steps: int = 16,
    prompt: str | None = None,
    case_id: str | None = None,
    budget_usd: float | None = None,
    search: Any = None,
    base_spec: SceneSpec | None = None,
    on_created: Callable[[UUID], None] | None = None,
) -> CaseResult:
    """Create one defect run, drive it to a terminal state and measure before/after.

    ``on_created`` is told the run id as soon as the run exists, before it is driven.
    """
    from scenelab.eval.pipeline_support import (
        build_pipeline,
        reference_goal_stub,
        scene_fixture_prompt,
    )
    from scenelab.eval.usage import TimedExecutor, model_usage
    from scenelab.orchestration.pipeline import simulated_executor
    from scenelab.storage.repository import RunRepository

    case, _ = load_defect(defect_id)
    injected = inject_defect(defect_id, base=base_spec)
    repository = repository or RunRepository(engine, policy=policy)
    run = repository.create_run(
        RunRequest(
            prompt=prompt or scene_fixture_prompt(),
            benchmark_fixture="pipe20",
            condition=condition,
            seed=seed,
            budget=BudgetLimits() if budget_usd is None else BudgetLimits(inference_usd=budget_usd),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        f"mvp-{defect_id}-{uuid4().hex[:8]}",
    )
    if on_created is not None:
        on_created(run.run_id)
    timed: TimedExecutor | None = None
    if pipeline is None:
        timed = TimedExecutor(executor or simulated_executor)
        pipeline = build_pipeline(
            engine,
            model,
            policy=policy,
            store=store,
            workspace_root=workspace_root,
            repository=repository,
            goal_compiler=reference_goal_stub(),
            search=search,
            initial_specs=lambda run_id, goal, mechanisms: [injected],
            executor=timed,
        )
    started = time.perf_counter()
    summary = pipeline.run_until_terminal(run.run_id, max_steps=max_steps)
    wall_seconds = time.perf_counter() - started
    accepted = False
    before: float | None = None
    after: float | None = None
    children = 0
    terminal_reason: str | None = None
    exploration_rounds = 0
    winner_score: float | None = None
    with Session(engine) as session:
        row = session.get(RunRow, run.run_id)
        if row is not None and row.result_json is not None:
            accepted = bool(row.result_json.get("accepted"))
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run.run_id)
                .order_by(CandidateRow.created_at)
            )
        )
        if row is not None:
            terminal_reason = row.terminal_reason
            exploration_rounds = int(row.exploration_round)
            winner = next((c for c in candidates if c.id == row.winner_id), None)
            winner_score = None if winner is None else winner.rank_score
        children = sum(1 for candidate in candidates if candidate.parent_id is not None)
        all_jobs = list(session.scalars(select(JobRow).where(JobRow.run_id == run.run_id)))
        jobs = {
            job.candidate_id: job
            for job in all_jobs
            if job.kind == "reference" and job.manifest_json is not None
        }
        for candidate in candidates:
            job = jobs.get(candidate.id)
            if job is None or job.manifest_json is None:
                continue
            from scenelab.contracts.evidence import EvidenceManifest

            manifest = EvidenceManifest.model_validate(job.manifest_json)
            metrics = calculate_metrics(manifest, pipeline.reader)
            value = _metric_value(metrics, case.designated_metric)
            if candidate.parent_id is None:
                before = value
            else:
                after = value
    before_source = "measured"
    if before is None and case.defect_value is not None:
        # A stage failure can remove the parent's frames entirely; the evaluation ledger then falls
        # back to the fixture's recorded defect value (never shown to any agent).
        before = case.defect_value
        before_source = "fixture"
    repaired = bool(
        accepted
        and after is not None
        and before is not None
        and after > before
        and after >= case.target_value
    )
    usage = model_usage(engine, run.run_id)
    roots = [candidate for candidate in candidates if candidate.parent_id is None]
    return CaseResult(
        defect_id=case.defect_id,
        defect_class=case.defect_class,
        condition=condition,
        seed=seed,
        run_id=run.run_id,
        status=summary.status,
        accepted=accepted,
        repaired=repaired,
        designated_metric=case.designated_metric,
        before_value=before,
        after_value=after,
        before_source=before_source,
        target_value=case.target_value,
        children=children,
        steps=list(summary.steps),
        case_id=case_id or case.defect_id,
        terminal_reason=terminal_reason,
        initial_candidates=len(roots),
        initial_hard_pass=sum(1 for candidate in roots if candidate.hard_gate_status == "pass"),
        candidates=len(candidates),
        debug_depth=debug_depth(candidates),
        exploration_rounds=exploration_rounds,
        winner_score=winner_score,
        jobs=len(all_jobs),
        invocations=usage.invocations,
        inference_usd=usage.usd,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        worker_seconds=0.0 if timed is None else timed.seconds.get(run.run_id, 0.0),
        wall_seconds=wall_seconds,
        simulated=used_simulated_evidence(all_jobs, pipeline.policy),
        v_calibrated=pipeline.visual_calibrated,
    )


def debug_depth(candidates: list[Any]) -> int:
    """The longest chain of debug descendants below any root (0 when nothing was repaired)."""
    by_id = {candidate.id: candidate for candidate in candidates}

    def depth(candidate: Any) -> int:
        count = 0
        while candidate.parent_id is not None and candidate.parent_id in by_id:
            if candidate.kind == "debug":
                count += 1
            candidate = by_id[candidate.parent_id]
        return count

    return max((depth(candidate) for candidate in candidates), default=0)


def used_simulated_evidence(jobs: list[Any], policy: Any) -> bool:
    """True when any stored manifest declares simulated hardware (else: what the policy allowed)."""
    flags = [
        bool((job.manifest_json.get("hardware_profile") or {}).get("simulated"))
        for job in jobs
        if job.manifest_json is not None
    ]
    if flags:
        return any(flags)
    return bool(policy.security.allow_simulated_evidence)


def run_mvp_demo(
    engine: Any,
    model: Any,
    *,
    defects: tuple[str, ...] = MVP_DEFECTS,
    condition: str = "F",
    seed: int = 11,
    policy: Any = None,
    store: Any = None,
    workspace_root: Path | None = None,
    repository: Any = None,
    executor: Any = None,
    max_steps: int = 16,
    budget_usd: float | None = None,
    on_created: Callable[[UUID], None] | None = None,
) -> DemoAcceptanceReport:
    results: list[CaseResult] = []
    for defect_id in defects:
        try:
            results.append(
                run_defect_case(
                    engine,
                    model,
                    defect_id=defect_id,
                    condition=condition,
                    seed=seed,
                    policy=policy,
                    store=store,
                    workspace_root=workspace_root,
                    repository=repository,
                    executor=executor,
                    max_steps=max_steps,
                    budget_usd=budget_usd,
                    on_created=on_created,
                )
            )
        except SceneLabError as exc:  # a recorded unsuccessful outcome, never an exclusion
            case, _ = load_defect(defect_id)
            results.append(
                CaseResult(
                    defect_id=case.defect_id,
                    defect_class=case.defect_class,
                    condition=condition,
                    seed=seed,
                    run_id=uuid4(),
                    status="ERROR",
                    accepted=False,
                    repaired=False,
                    designated_metric=case.designated_metric,
                    before_value=None,
                    after_value=None,
                    target_value=case.target_value,
                    error=f"{exc.code}: {exc.message[:200]}",
                )
            )
    expected = sorted({load_defect(defect_id)[0].defect_class for defect_id in defects})
    return validate_mvp_demo(results, expected_classes=expected)


def _metric_value(metrics: Any, name: str) -> float | None:
    if name in {"near_mid_ratio", "exit_mid_ratio"}:
        if metrics.luminance is None:
            return None
        return getattr(metrics.luminance, name)
    if name.startswith("framing_") and metrics.framing is not None:
        framing = metrics.framing
        if name == "framing_ok":
            # 1.0 when the measured framing crops or omits nothing; greater is better, like the
            # other designated metrics.
            return 1.0 if framing.clean else 0.0
        if name == "framing_robot_border_pixels":
            return float(sum(framing.robot_border_pixels.values()))
        if name == "framing_opening_border_pixels":
            return float(sum(framing.opening_border_pixels.values()))
    value = getattr(metrics, name, None)
    return None if value is None else float(value)
