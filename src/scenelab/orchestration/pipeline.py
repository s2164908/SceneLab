"""Scheduler-driven run pipeline: goal to candidates to evidence to replay (T06/T13 wiring).

The pipeline is the deterministic "agent wiring" half of T06: each :meth:`RunPipeline.step`
re-reads PostgreSQL, performs at most one idempotent phase, and never calls a model while holding a
database row lock.  Model roles are supplied through the :class:`~scenelab.contracts.agents.ModelPort`
(production passes the budget-reserving gateway; tests pass scripted fakes), and execution is an
injectable port so the simulated executor can exercise the whole loop offline while the real Unity
worker plugs into the same seam.  Simulated evidence is still rejected by production policy at
commit time; a pipeline used with the simulated executor must state
``security.allow_simulated_evidence=true`` explicitly.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, RLock, Thread
from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError
from sqlalchemy.orm import Session, sessionmaker

from scenelab.agents.evolution import EvolutionAgent
from scenelab.agents.functional import VERIFIER_MODEL_ID, FunctionalCritic
from scenelab.agents.goal_compiler import CompiledGoal, GoalCompiler
from scenelab.agents.meta_review import MetaReviewer
from scenelab.agents.planner import ScenePlanner, reference_scene
from scenelab.agents.provenance import AgentProvenance
from scenelab.agents.ranker import RankerAgent
from scenelab.agents.vision import (
    VisionCritic,
    evaluate_visual_gates,
    frozen_visual_gate_options,
    vision_unavailable,
)
from scenelab.contracts.agents import (
    MAX_OUTPUT_TOKENS,
    AgentRole,
    Critique,
    InvocationContext,
    ModelPort,
    ModelQuote,
    ModelResponse,
    VerifiedFrame,
)
from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import BudgetExhaustedError, ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.evidence import (
    ErrorEvidence,
    ErrorStage,
    EvidenceManifest,
    ExecutionJob,
    JobKind,
    JobStatus,
)
from scenelab.contracts.goals import GoalSpec
from scenelab.contracts.runs import (
    BudgetLimits,
    CandidateStatus,
    CandidateView,
    RunStatus,
    TaskStatus,
    TaskView,
)
from scenelab.contracts.scene import SceneSpec, apply_scene_patch
from scenelab.evidence.frames import verified_frames
from scenelab.evidence.metrics import calculate_metrics
from scenelab.evidence.verify import evaluate_hard_gates
from scenelab.orchestration.exploration import Exploration
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.ranking import numeric_score
from scenelab.orchestration.replay import FINAL_SEEDS, ReplayCoordinator
from scenelab.orchestration.scheduler import (
    TERMINAL_RUNS,
    RunOwnership,
    Scheduler,
    task_invocation_key,
)
from scenelab.policy import Policy, load_policy
from scenelab.storage.artifacts import ArtifactStore, LocalArtifactStore, StoreReader
from scenelab.storage.models import (
    CandidateRow,
    CritiqueRow,
    InvocationRow,
    JobRow,
    RunRow,
    SchedulerLeaseRow,
    TaskRow,
    VisualGateReportRow,
)
from scenelab.storage.repository import RunRepository


@dataclass(frozen=True)
class Mechanisms:
    """The A-F mechanism flags from plan section 6 (single source for conditions)."""

    condition: str
    initial_candidates: int
    rich_feedback: bool
    vision_trajectories: int
    tournament: bool
    targeted_search: bool
    ensemble: bool


MECHANISMS: dict[str, Mechanisms] = {
    "A": Mechanisms("A", 1, False, 0, False, False, False),
    "B": Mechanisms("B", 1, True, 0, False, False, False),
    "C": Mechanisms("C", 1, True, 1, False, False, False),
    "D": Mechanisms("D", 3, True, 1, True, False, False),
    "E": Mechanisms("E", 3, True, 1, True, True, False),
    "F": Mechanisms("F", 3, True, 3, True, True, True),
}

# Placeholder hashes stand in for the frozen visual rubric and calibration table until T11 freezes V
# with human raters. A pipeline built with them reports ``visual_calibrated == False`` so no summary
# can present its acceptances as calibrated research acceptances.
UNCALIBRATED_RUBRIC_SHA256 = "e" * 64
UNCALIBRATED_CALIBRATION_SHA256 = "f" * 64

# A model that returned no usable answer (after the gateway's one repair) is a recorded abstention, not a
# reason to abort a run.  Running out of inference or worker budget, on the other hand, ends the run.
MODEL_FAILURE_CODES = frozenset(
    {str(ErrorCode.MODEL_SCHEMA_INVALID), str(ErrorCode.MODEL_PROVIDER_ERROR)}
)
RUN_STOPPING_CAPS = frozenset({"inference_usd", "unity_worker_s", "wall_time_s"})
# Each agent call the driver makes is a persistent dependency task under this key prefix (T06),
# apart from the decision and retrieval rows that exploration already keeps in the same table.
AGENT_TASK_PREFIX = "agent:"

# Stages whose failure is a *compiler diagnostic*: every condition may repair these (plan section 6,
# "compile repair"). A failed EditMode/PlayMode test is measured functional state and reaches the
# repair loop only when ``rich_feedback`` is on (B-F).
COMPILER_STAGES = frozenset({ErrorStage.IMPORT, ErrorStage.COMPILE, ErrorStage.BUILD})


class ExecutionPort(Protocol):
    """Executes one claimed job and returns its verified-layout manifest."""

    def __call__(
        self,
        job: ExecutionJob,
        spec: SceneSpec,
        episode: Any,
        out_dir: Path,
        *,
        store: ArtifactStore,
        worker_id: str,
        template_sha256: str,
        runtime_lock_sha256: str,
    ) -> EvidenceManifest: ...


class _FencedSessions:
    """Keep delegated phases on the ordinary session interface, fencing writes in A2."""

    def __init__(self, factory: sessionmaker[Session], guard: Callable[[Session], None]) -> None:
        self._factory, self._guard = factory, guard

    def __call__(self, **kwargs: Any) -> Session:
        return self._factory(**kwargs)

    @contextmanager
    def begin(self) -> Iterator[Session]:
        with self._factory.begin() as tx:
            self._guard(tx)  # lock the scheduler lease before any delegated RunRow lock
            yield tx


def _typed_code(value: Any) -> ErrorCode:
    try:
        return ErrorCode(str(value))
    except ValueError:
        return ErrorCode.INTERNAL_ERROR


def _unity_executor(executor: Any) -> Any:
    """The UnityExecutor behind an execution port, or None for any other executor.

    Every command that drives the editor times it through ``TimedExecutor``; a wrapper exposes
    what it wraps as ``inner`` so it cannot hide the editor from its run's cancellation predicate.
    """
    from scenelab.workers.unity_executor import UnityExecutor

    for _ in range(4):  # a bounded walk, so a port that answers every attribute cannot loop
        if isinstance(executor, UnityExecutor):
            return executor
        executor = getattr(executor, "inner", None)
    return None


def _scene_origin(provenance: AgentProvenance) -> dict[str, Any]:
    """Where an initial scene came from, so a fallback can never pass for a planner result."""
    if provenance.fallback:
        return {
            "origin": "fallback",
            "fallback_reason": (provenance.fallback_reason or "")[:300],
            "warnings": [warning[:200] for warning in provenance.warnings[:4]],
        }
    return {
        "origin": "model",
        "model_id": provenance.model.model_id if provenance.model is not None else None,
        "prompt_template_sha256": provenance.prompt_template_sha256,
    }


def simulated_executor(
    job: ExecutionJob,
    spec: SceneSpec,
    episode: Any,
    out_dir: Path,
    *,
    store: ArtifactStore,
    worker_id: str,
    template_sha256: str,
    runtime_lock_sha256: str,
) -> EvidenceManifest:
    from scenelab.workers.simulated import run_simulated

    return run_simulated(
        job,
        spec,
        episode,
        out_dir,
        store=store,
        worker_id=worker_id,
        template_sha256=template_sha256,
        runtime_lock_sha256=runtime_lock_sha256,
    )


@dataclass
class PipelineSummary:
    run_id: UUID
    steps: list[str] = field(default_factory=list)
    status: str = "unknown"
    events_applied: int = 0
    jobs_run: int = 0
    candidates_created: int = 0
    children_created: int = 0
    critiques_recorded: int = 0
    terminal: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_id": str(self.run_id),
            "status": self.status,
            "steps": list(self.steps),
            "events_applied": self.events_applied,
            "jobs_run": self.jobs_run,
            "candidates_created": self.candidates_created,
            "children_created": self.children_created,
            "critiques_recorded": self.critiques_recorded,
            "terminal": self.terminal,
        }


class _OwnedModel:
    """Check the driver before each role call, including pairwise tournament repeats."""

    def __init__(self, model: ModelPort, check: Callable[[UUID], None]) -> None:
        self._model, self._check = model, check

    def generate_text(
        self, role: AgentRole, payload: dict[str, Any], context: InvocationContext
    ) -> ModelResponse:
        self._check(context.run_id)
        return self._model.generate_text(role, payload, context)

    def generate_vision(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        frames: list[VerifiedFrame],
        context: InvocationContext,
    ) -> ModelResponse:
        self._check(context.run_id)
        return self._model.generate_vision(role, payload, frames, context)

    def quote_call(
        self,
        role: AgentRole,
        payload: dict[str, Any],
        context: InvocationContext,
        frames: list[VerifiedFrame] | None = None,
    ) -> ModelQuote:
        self._check(context.run_id)
        return self._model.quote_call(role, payload, context, frames)


class RunPipeline:
    """One fenced step per call over the persistent graph; safe to restart mid-run.

    The pipeline is its run's scheduler: a step, and :meth:`run_until_terminal` as a whole, hold
    the run's scheduler lease (:meth:`owning`), so recovery, the watchdog and other drivers keep
    off the run while it is driven (X4).
    """

    worker_id = "pipeline-worker-01"

    def __init__(
        self,
        engine: Any,
        *,
        model: Any = None,
        executor: ExecutionPort | None = None,
        policy: Policy | None = None,
        repository: RunRepository | None = None,
        jobs: JobRepository | None = None,
        scheduler: Scheduler | None = None,
        replay: ReplayCoordinator | None = None,
        store: ArtifactStore | None = None,
        reader: Any = None,
        goal_compiler: Any = None,
        planner: Any = None,
        initial_specs: Callable[[UUID, GoalSpec, Mechanisms], list[SceneSpec]] | None = None,
        fixture: str = "pipe20",
        max_rounds: int | None = None,
        workspace_root: Path | None = None,
        template_sha256: str = "c" * 64,
        runtime_lock_sha256: str = "d" * 64,
        rubric_sha256: str = UNCALIBRATED_RUBRIC_SHA256,
        calibration_sha256: str = UNCALIBRATED_CALIBRATION_SHA256,
        time_budget_s: int = 300,
        ranker: Any = None,
        meta_reviewer: Any = None,
        search: Any = None,
    ) -> None:
        self.engine = engine
        self.sessions = _FencedSessions(
            sessionmaker(engine, expire_on_commit=False), self._guard_current_runs
        )
        self.policy = policy or load_policy()
        self.repository = repository or RunRepository(engine, policy=self.policy)
        self.jobs = jobs or JobRepository(engine, policy=self.policy)
        # Each driver leases runs under its own identity, so two drivers never share a lease.
        self.scheduler = scheduler or Scheduler(
            engine, policy=self.policy, owner_id=f"driver-{uuid.uuid4().hex}"
        )
        self._owned: dict[UUID, RunOwnership] = {}
        self._legacy_runs: dict[UUID, bool] = {}
        self._ownership_lock = RLock()
        self.model = model
        if model is not None:
            model = _OwnedModel(model, self._check_owned)
        self.executor = executor or simulated_executor
        self.fixture = fixture
        self.max_rounds = max_rounds
        self.workspace_root = workspace_root or Path("artifacts/pipeline-workspaces")
        self.template_sha256 = template_sha256
        self.runtime_lock_sha256 = runtime_lock_sha256
        self.rubric_sha256 = rubric_sha256
        self.calibration_sha256 = calibration_sha256
        self.time_budget_s = time_budget_s
        if store is None:
            from scenelab.storage.artifacts import InMemoryArtifactStore

            store = InMemoryArtifactStore()
        self.store = store
        self.reader = reader or StoreReader(store)
        self.replay = replay or ReplayCoordinator(
            engine,
            policy=self.policy,
            repository=self.repository,
            jobs=self.jobs,
            store=self.store,
            reader=self.reader,
        )
        self.replay.write_guard = self._assert_ownership
        self.scheduler.write_guard = self._assert_ownership
        self.jobs.write_guard = self.scheduler._guard
        self.goal_compiler = goal_compiler or (GoalCompiler(model) if model is not None else None)
        self.planner = planner or (ScenePlanner(model) if model is not None else None)
        self.initial_specs = initial_specs
        self.functional = FunctionalCritic(model, reader=self.reader) if model is not None else None
        self.evolution = EvolutionAgent(model) if model is not None else None
        self.vision = VisionCritic(model) if model is not None else None
        # D-F: the tournament, the meta-review (F) and targeted search (E, F). ``search`` is an
        # injected port; without one a condition that wants search records it as unavailable.
        self.ranker = ranker or (RankerAgent(model) if model is not None else None)
        self.meta = meta_reviewer or (MetaReviewer(model) if model is not None else None)
        self.search = search
        self.exploration = Exploration(self)

    @staticmethod
    def mechanisms_for(condition: str) -> Mechanisms:
        return MECHANISMS[condition]

    @property
    def visual_calibrated(self) -> bool:
        """False while the rubric/calibration hashes are the T11 placeholders."""
        return (
            self.rubric_sha256 != UNCALIBRATED_RUBRIC_SHA256
            and self.calibration_sha256 != UNCALIBRATED_CALIBRATION_SHA256
        )

    def visual_gate_options(self) -> dict[str, Any]:
        """The frozen V's options once V is calibrated, else none (the interim rule)."""
        return frozen_visual_gate_options() if self.visual_calibrated else {}

    # --- context helpers ------------------------------------------------------------------- #
    def _context(
        self, run_id: UUID, role: AgentRole, key: str, *, tokens: int | None = None
    ) -> Any:
        self._check_owned(run_id)
        return InvocationContext(
            run_id=run_id,
            agent_role=role,
            idempotency_key=key,
            policy_version=self.policy.policy_version,
            max_output_tokens=tokens or MAX_OUTPUT_TOKENS[role],
            deadline_at=datetime.now(UTC) + timedelta(seconds=self.time_budget_s),
        )

    @contextmanager
    def _agent_task(
        self,
        run_id: UUID,
        role: AgentRole,
        key: str,
        *,
        tokens: int | None = None,
        after: tuple[str, ...] = (),
        candidate_id: UUID | None = None,
    ) -> Iterator[Any]:
        """Make one agent call as a persistent dependency task and yield its context (plan T06).

        The task is created and claimed under this driver's identity and its invocation key is
        the task's, so a restarted driver reuses a stored response or a recorded failure rather
        than calling again, a lost lease is retried once only when nothing was sent, and the
        task's lease is renewed while the call runs. ``after`` names the earlier calls (by
        ``key``) whose successful tasks this one depends on. A run whose calls predate the task
        graph keeps its original invocation keys, so resuming it never repeats a call.
        """
        if self._legacy_run(run_id):
            yield self._context(run_id, role, key, tokens=tokens)
            return
        task = self._claim_agent_task(run_id, role, key, after, candidate_id)
        context = self._context(run_id, role, task_invocation_key(task.task_id), tokens=tokens)
        if task.status is TaskStatus.FAILED and task.error_code == ErrorCode.WORKER_LOST.value:
            raise SceneLabError(
                f"the {role.value} task lost its lease twice; it is not tried again",
                code=ErrorCode.WORKER_LOST,
                run_id=run_id,
            )
        if task.status is not TaskStatus.LEASED:
            # A finished task's key is asked again: the ledger replays its stored response or
            # failure, and a call that failed before anything was recorded (so before anything
            # was sent) is simply made again, as it was before the task graph.
            yield context
            return
        beat = self._start_task_heartbeat(task)
        try:
            yield context
        except BaseException as exc:
            self._stop_heartbeat(beat)
            code = exc.code if isinstance(exc, SceneLabError) else ErrorCode.INTERNAL_ERROR
            with suppress(SceneLabError):  # the call's own error says more than a stale lease
                self.scheduler.fail_task(task.task_id, task.fencing_token, str(code))
            raise
        self._stop_heartbeat(beat)
        output_ref = self._invocation_ref(run_id, context.idempotency_key)
        # Without a recorded invocation the agent answered without a model call (a fallback).
        self.scheduler.complete_task(
            task.task_id, task.fencing_token, output_ref or f"inline:{AGENT_TASK_PREFIX}{key}"
        )

    def _legacy_run(self, run_id: UUID) -> bool:
        """True for a run whose model calls were made before the driver kept agent tasks."""
        known = self._legacy_runs.get(run_id)
        if known is None:
            with self.sessions() as tx:
                invoked = tx.scalar(
                    select(func.count())
                    .select_from(InvocationRow)
                    .where(InvocationRow.run_id == run_id)
                )
                tasks = tx.scalar(
                    select(func.count())
                    .select_from(TaskRow)
                    .where(TaskRow.run_id == run_id, TaskRow.kind == "agent")
                )
            known = bool(invoked) and not tasks
            self._legacy_runs[run_id] = known
        return known

    def _claim_agent_task(
        self,
        run_id: UUID,
        role: AgentRole,
        key: str,
        after: tuple[str, ...],
        candidate_id: UUID | None,
    ) -> TaskView:
        with self._writing(run_id) as tx:
            dependencies = (
                list(
                    tx.scalars(
                        select(TaskRow.id).where(
                            TaskRow.run_id == run_id,
                            TaskRow.idempotency_key.in_([AGENT_TASK_PREFIX + k for k in after]),
                            TaskRow.status == TaskStatus.SUCCEEDED.value,
                        )
                    )
                )
                if after
                else []
            )
            task = self.scheduler.create_task(
                tx,
                run_id,
                role,
                dependencies,
                AGENT_TASK_PREFIX + key,
                candidate_id=candidate_id,
            )
            now = JobRepository._now(tx)
            expires = task.lease_expires_at
            wait_s = (
                (expires - now).total_seconds()
                if task.status is TaskStatus.LEASED
                and expires is not None
                and task.owner_id != self.scheduler.owner_id
                else 0.0
            )
        if wait_s > 0:
            # A driver that stopped mid-call still holds the task until its lease lapses.
            time.sleep(min(wait_s, float(self.policy.leases.job_lease_s)) + 0.1)
        return self.scheduler.claim_task(task.task_id, self.scheduler.owner_id)

    def _invocation_ref(self, run_id: UUID, key: str) -> str | None:
        with self.sessions() as tx:
            found = tx.scalar(
                select(InvocationRow.id).where(
                    InvocationRow.run_id == run_id, InvocationRow.idempotency_key == key
                )
            )
        return None if found is None else f"invocation:{found}"

    def _start_task_heartbeat(self, task: TaskView) -> tuple[Thread, Event]:
        """A model call can outlast the 30 s task lease; renew it every heartbeat interval."""
        stop = Event()
        interval = float(self.policy.leases.heartbeat_s)

        def beat() -> None:
            while not stop.wait(interval):
                try:
                    self.scheduler.heartbeat_task(
                        task.task_id, self.scheduler.owner_id, task.fencing_token
                    )
                except SceneLabError:
                    return

        thread = Thread(target=beat, name=f"task-heartbeat-{task.task_id}", daemon=True)
        thread.start()
        return thread, stop

    def _check_owned(self, run_id: UUID) -> None:
        held = self._owned.get(run_id)
        if held is not None:
            held.check()

    def _register_worker(self) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                    "VALUES (:id, '{}'::jsonb, true, '{}'::jsonb) "
                    "ON CONFLICT (id) DO UPDATE SET enabled = true"
                ),
                {"id": self.worker_id},
            )

    # --- public API -------------------------------------------------------------------------#
    @contextmanager
    def owning(self, run_id: UUID) -> Iterator[RunOwnership]:
        """Serialize this driver's contexts; same-thread nested steps share their outer hold."""
        with self._ownership_lock, self._owning(run_id) as held:
            yield held

    @contextmanager
    def _owning(self, run_id: UUID) -> Iterator[RunOwnership]:
        """Hold the run's scheduler lease for the body; a nested hold shares the outer one.

        The lease is released however the body ends. ``STALE_LEASE`` means another owner holds
        the run: a live driver, or a recovery pass that did not end within one renewal interval.
        """
        held = self._owned.get(run_id)
        if held is not None:
            yield held
            return
        self._run_row(run_id)  # an unknown run is "run not found", not a failed lease insert
        ownership = RunOwnership.take(
            self.scheduler, run_id, wait_s=self.scheduler.policy.leases.scheduler_renew_s
        )
        self._owned[run_id] = ownership
        try:
            self._record_store_root(run_id)
            yield ownership
        except BaseException:
            del self._owned[run_id]
            with suppress(Exception):  # the driver's own error says more; the lease lapses
                ownership.release()
            raise
        del self._owned[run_id]
        ownership.release()

    def _assert_ownership(self, tx: Any, run_id: UUID) -> None:
        held = self._owned.get(run_id)
        if held is None:
            return  # direct library/test phase calls have no driver acquisition
        lease = tx.get(SchedulerLeaseRow, run_id, with_for_update=True)
        if (
            lease is None
            or lease.owner_id != held.lease.owner_id
            or lease.fencing_token != held.lease.fencing_token
            or lease.expires_at <= JobRepository._now(tx)
        ):
            raise SceneLabError(
                "driver no longer owns its run", code=ErrorCode.STALE_LEASE, run_id=run_id
            )

    def _guard_current_runs(self, tx: Session) -> None:
        for run_id in tuple(self._owned):
            self._assert_ownership(tx, run_id)

    @contextmanager
    def _writing(self, run_id: UUID) -> Iterator[Any]:
        with self.sessions.begin() as tx:
            self._assert_ownership(tx, run_id)
            yield tx

    def _record_store_root(self, run_id: UUID) -> None:
        if not isinstance(self.store, LocalArtifactStore):
            return
        root = str(self.store.root)
        if self.store.root.drive.startswith("\\\\"):
            raise SceneLabError(
                "a run's local store must be on this host", code=ErrorCode.POLICY_DENIED
            )
        with self._writing(run_id) as tx:
            row = tx.get(RunRow, run_id, with_for_update=True)
            if row is None:
                raise SceneLabError("run not found", code=ErrorCode.RESULT_CONFLICT)
            if row.artifact_store_root is not None and row.artifact_store_root != root:
                raise SceneLabError(
                    "run uses a different artifact store root", code=ErrorCode.RESULT_CONFLICT
                )
            row.artifact_store_root = root

    def step(self, run_id: UUID, *, now: datetime | None = None) -> PipelineSummary:
        del now
        with self.owning(run_id) as ownership:
            self._register_worker()
            summary = PipelineSummary(run_id=run_id)
            try:
                self._phases(run_id, summary, ownership)
            except BudgetExhaustedError as exc:
                if str(exc.field) not in RUN_STOPPING_CAPS:
                    raise
                ownership.check()
                self._stop_for_budget(run_id, exc, summary)
            except SceneLabError as exc:
                # A task cannot start in a run that was cancelled or ran out of wall time while
                # this phase ran; the lifecycle check then records the terminal state.
                if exc.code != ErrorCode.CANCELLED or (
                    self.scheduler._lifecycle(run_id, datetime.now(UTC)) not in TERMINAL_RUNS
                ):
                    raise
                summary.steps.append("task-refused:run-ended")
            summary.status = self._status(run_id)
            summary.terminal = summary.status in TERMINAL_RUNS
            if summary.terminal:
                self.replay.finalize_result(run_id)
            return summary

    def _phases(self, run_id: UUID, summary: PipelineSummary, ownership: RunOwnership) -> None:
        def apply_events() -> None:
            summary.events_applied += self.scheduler.apply_events(run_id)

        phases: list[Callable[[], None]] = [
            lambda: self._plan(run_id, summary),
            lambda: self._generate(run_id, summary),
            apply_events,
            lambda: self._ensure_jobs(run_id, summary),
            apply_events,
            lambda: self._execute_jobs(run_id, summary),
            lambda: self._reconcile(run_id),
            lambda: self._critique(run_id, summary),
            apply_events,
            lambda: self._close_round(run_id, summary),
            lambda: self._replay(run_id, summary),
        ]
        for phase in phases:
            ownership.check()  # a driver whose run was taken over stops before its next write
            if self.scheduler._lifecycle(run_id, datetime.now(UTC)) in TERMINAL_RUNS:
                return
            phase()

    def _stop_for_budget(
        self, run_id: UUID, exc: BudgetExhaustedError, summary: PipelineSummary
    ) -> None:
        """A cap that bounds the whole run was reached: record it and end the run."""
        cap = str(exc.field)
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status in TERMINAL_RUNS:
                return
            row.status = RunStatus.STOPPED_BUDGET.value
            row.terminal_reason = f"{cap} cap reached: {exc.message[:300]}"
            row.binding_cap = cap
            self.repository.append_event(
                tx,
                run_id,
                row.revision,
                EventType.RUN_STATUS_CHANGED,
                {"status": row.status, "reason": row.terminal_reason, "cap": cap},
            )
        summary.steps.append(f"stopped-budget:{cap}")

    def _vision_assessment(
        self,
        run_id: UUID,
        goal: GoalSpec,
        frames: list[Any],
        metrics: Any,
        manifest: EvidenceManifest,
        prompt: str | None,
        key: str,
        summary: PipelineSummary,
    ) -> Critique:
        """One vision critique, or a recorded abstention when the model gave no usable answer."""
        assert self.vision is not None
        try:
            with self._agent_task(
                run_id, AgentRole.VISION_CRITIC, key, candidate_id=manifest.candidate_id
            ) as context:
                return self.vision.inspect(
                    goal,
                    frames,
                    metrics,
                    context,
                    manifest_sha256=manifest.sha256(),
                    prompt=prompt,
                )
        except SceneLabError as exc:
            if str(exc.code) not in MODEL_FAILURE_CODES:
                raise
            summary.steps.append(f"vision-unavailable:{exc.code}")
            return vision_unavailable(
                manifest.sha256(),
                template_sha256=self.vision.template.sha256,
                reason=f"the vision critic gave no usable answer ({exc.code}): {exc.message[:200]}",
            )

    def run_until_terminal(self, run_id: UUID, *, max_steps: int = 32) -> PipelineSummary:
        """Drive the run, holding its scheduler lease from the first step to the last."""
        summary = PipelineSummary(run_id=run_id)
        collected: list[str] = []
        with self.owning(run_id):
            for _ in range(max_steps):
                summary = self.step(run_id)
                collected.extend(summary.steps)
                summary.steps = list(collected)
                if summary.terminal:
                    return summary
        return summary

    # --- phases ------------------------------------------------------------------------------#
    def _plan(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.status != RunStatus.CREATED.value:
                return
            prompt = str(run.request_json.get("prompt", ""))
            fixture = str(run.request_json.get("benchmark_fixture") or self.fixture)
        compiled: CompiledGoal
        try:
            if self.goal_compiler is None:
                from scenelab.agents.goal_compiler import reference_goal

                compiled = reference_goal(
                    prompt, fixture, reason="no model configured", idempotency_key=f"goal:{run_id}"
                )
            else:
                with self._agent_task(
                    run_id,
                    AgentRole.GOAL_COMPILER,
                    f"goal:{run_id}",
                    tokens=MAX_OUTPUT_TOKENS[AgentRole.GOAL_COMPILER],
                ) as context:
                    compiled = self.goal_compiler.compile_or_reference(
                        prompt, context, fixture_id=fixture
                    )
        except SceneLabError as exc:
            if exc.code != ErrorCode.SPEC_INVALID:
                raise
            # The request itself cannot be planned (an unknown benchmark fixture, say): no retry or
            # recovery can change that, so the run ends FAILED and its terminal callback is attempted,
            # instead of staying CREATED while every driver fails on it.
            self._fail_unplannable(run_id, exc, summary)
            return
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status != RunStatus.CREATED.value or row.goal_json is not None:
                return
            row.goal_json = compiled.goal.model_dump(mode="json")
            row.status = RunStatus.PLANNING.value
            self.repository.append_event(
                tx,
                run_id,
                row.revision,
                EventType.RUN_STATUS_CHANGED,
                {
                    "status": row.status,
                    "goal_id": str(compiled.goal.goal_id),
                    "fallback": bool(compiled.provenance.fallback),
                },
            )
        summary.steps.append("plan")

    def _fail_unplannable(self, run_id: UUID, exc: SceneLabError, summary: PipelineSummary) -> None:
        """End a run whose request cannot be planned: FAILED, with the request error as its reason."""
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status != RunStatus.CREATED.value:
                return
            row.status = RunStatus.FAILED.value
            row.terminal_reason = f"{exc.code}: {exc.message}"[:500]
            self.repository.append_event(
                tx,
                run_id,
                row.revision,
                EventType.RUN_STATUS_CHANGED,
                {"status": row.status, "reason": row.terminal_reason},
            )
        summary.steps.append("terminal:request-invalid")

    def _generate(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.status != RunStatus.PLANNING.value or run.goal_json is None:
                return
            goal = GoalSpec.model_validate(run.goal_json)
            mechanisms = MECHANISMS[run.condition]
            count = int(
                tx.scalar(
                    select(func.count())
                    .select_from(CandidateRow)
                    .where(CandidateRow.run_id == run_id)
                )
                or 0
            )
            if count:
                return
        specs: list[SceneSpec] = []
        origins: dict[str, dict[str, Any]] = {}  # scene hash -> where that scene came from
        if self.initial_specs is not None:
            injected = self.initial_specs(run_id, goal, mechanisms)
            specs.extend(injected)
            origins.update({spec.sha256(): {"origin": "injected"} for spec in injected})
        elif self.planner is None:
            proposal = reference_scene(
                goal, self.fixture, reason="no model configured", idempotency_key=f"scene:{run_id}"
            )
            specs.append(proposal.scene)
            origins[proposal.scene.sha256()] = _scene_origin(proposal.provenance)
        else:
            for index in range(mechanisms.initial_candidates):
                with self._agent_task(
                    run_id,
                    AgentRole.PLANNER,
                    f"scene:{run_id}:{index}",
                    after=(f"goal:{run_id}",),
                ) as context:
                    proposed = self.planner.propose_or_reference(
                        goal,
                        [],
                        context,
                        fixture_id=self.fixture,
                        variant=(
                            (index + 1, mechanisms.initial_candidates)
                            if mechanisms.initial_candidates > 1
                            else None
                        ),
                    )
                specs.append(proposed.scene)
                origins.setdefault(proposed.scene.sha256(), _scene_origin(proposed.provenance))
        unique: list[SceneSpec] = []
        seen: set[str] = set()
        remaining = BudgetLimits.model_validate(
            (self._run_row(run_id).budget_json or {}) or {}
        ).candidate_cap
        for spec in specs:
            digest = spec.sha256()
            if digest in seen:
                continue
            seen.add(digest)
            unique.append(spec)
            if len(unique) >= remaining:
                break
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status != RunStatus.PLANNING.value:
                return
            existing = tx.scalar(
                select(func.count()).select_from(CandidateRow).where(CandidateRow.run_id == run_id)
            )
            if existing:
                return
            for index, spec in enumerate(unique):
                candidate = self.repository.create_candidate(
                    tx, run_id, None, spec, None, f"initial:{run_id}:{index}"
                )
                summary.candidates_created += 1
                del candidate
            row.status = RunStatus.EXPLORING.value
            self.repository.append_event(
                tx,
                run_id,
                row.revision,
                EventType.RUN_STATUS_CHANGED,
                {
                    "status": row.status,
                    "candidates": len(unique),
                    "scenes": [
                        {"scene_sha256": spec.sha256(), **origins[spec.sha256()]} for spec in unique
                    ],
                },
            )
        summary.steps.append("generate")

    def _ensure_jobs(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status != RunStatus.EXPLORING.value:
                return
            candidates = list(
                tx.scalars(
                    select(CandidateRow).where(
                        CandidateRow.run_id == run_id,
                        CandidateRow.status.in_(
                            [CandidateStatus.PROPOSED.value, CandidateStatus.VALIDATED.value]
                        ),
                    )
                )
            )
            for candidate in candidates:
                has_job = tx.scalar(
                    select(func.count())
                    .select_from(JobRow)
                    .where(
                        JobRow.candidate_id == candidate.id,
                        JobRow.kind == JobKind.REFERENCE.value,
                    )
                )
                if has_job:
                    continue
                job_id = uuid.uuid5(run_id, f"job:{candidate.id}")
                self.repository.append_event(
                    tx,
                    run_id,
                    row.revision,
                    EventType.JOB_CREATED,
                    {
                        "job_id": str(job_id),
                        "candidate_id": str(candidate.id),
                        "candidate_snapshot_sha256": candidate.spec_hash,
                        "kind": JobKind.REFERENCE.value,
                        "seed": int(row.request_json.get("seed", 11)),
                    },
                )
                candidate.status = CandidateStatus.QUEUED.value
                summary.steps.append("job-requested")

    def _execute_jobs(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self.sessions() as tx:
            job_ids = list(
                tx.scalars(
                    select(JobRow.id)
                    .where(JobRow.run_id == run_id, JobRow.status == JobStatus.READY.value)
                    .order_by(JobRow.created_at)
                )
            )
        for job_id in job_ids:
            held = self._owned.get(run_id)
            if held is not None:
                held.check()  # never start a Unity job for a run that was taken over
            if self.scheduler._lifecycle(run_id, datetime.now(UTC)) in TERMINAL_RUNS:
                return
            try:
                lease = self.jobs.claim_job(job_id, self.worker_id, f"pipeline:{job_id}")
            except SceneLabError:
                continue
            with self.sessions() as tx:
                job_row = tx.get(JobRow, job_id)
                candidate_row = tx.get(CandidateRow, job_row.candidate_id) if job_row else None
                if job_row is None or candidate_row is None:
                    continue
                spec = SceneSpec.model_validate(candidate_row.spec_json)
                kind = JobKind(job_row.kind)
                seed = job_row.seed
                snapshot = job_row.candidate_snapshot_sha256
                if candidate_row.status in {
                    CandidateStatus.QUEUED.value,
                    CandidateStatus.PROPOSED.value,
                    CandidateStatus.VALIDATED.value,
                }:
                    candidate_row.status = CandidateStatus.EXECUTING.value
            episode = make_episode_inputs(spec, EPISODE_V1, seed)
            execution_job = ExecutionJob(
                job_id=job_id,
                run_id=run_id,
                candidate_id=lease.snapshot.candidate_id,
                candidate_snapshot_sha256=snapshot,
                kind=kind,
                seed=seed,
                attempt=lease.attempt,
                fencing_token=lease.fencing_token,
                status=JobStatus.RUNNING,
            )
            out_dir = self.workspace_root / str(run_id) / f"{job_id}-a{lease.attempt}"
            heartbeat = self._start_heartbeat(job_id, lease.attempt, lease.fencing_token)
            try:
                unity = _unity_executor(self.executor)
                if unity is not None:
                    unity.cancel_check = self._execution_cancel_check(run_id)
                manifest = self.executor(
                    execution_job,
                    spec,
                    episode,
                    out_dir,
                    store=self.store,
                    worker_id=self.worker_id,
                    template_sha256=self.template_sha256,
                    runtime_lock_sha256=self.runtime_lock_sha256,
                )
            except SceneLabError as exc:
                with suppress(SceneLabError):
                    self.jobs.fail_job(
                        job_id,
                        self.worker_id,
                        lease.attempt,
                        lease.fencing_token,
                        error_code=_typed_code(exc.code),
                        timed_out=str(exc.code) == str(ErrorCode.UNITY_TIMEOUT),
                        error_json=self._error_payload(exc),
                    )
                summary.steps.append(f"execute-failed:{kind.value}:{exc.code}:{exc.message[:120]}")
                continue
            except Exception:
                with suppress(SceneLabError):
                    self.jobs.fail_job(
                        job_id,
                        self.worker_id,
                        lease.attempt,
                        lease.fencing_token,
                        error_code=ErrorCode.INTERNAL_ERROR,
                        error_json=None,
                    )
                summary.steps.append(f"execute-error:{kind.value}")
                continue
            finally:
                self._stop_heartbeat(heartbeat)
            try:
                if self.scheduler._lifecycle(run_id, datetime.now(UTC)) in TERMINAL_RUNS:
                    self.jobs.fail_job(
                        job_id,
                        self.worker_id,
                        lease.attempt,
                        lease.fencing_token,
                        error_code=ErrorCode.CANCELLED,
                    )
                    return
                self.jobs.commit_result(
                    job_id,
                    self.worker_id,
                    lease.attempt,
                    lease.fencing_token,
                    manifest,
                    self.reader,
                )
                summary.jobs_run += 1
                summary.steps.append(f"execute:{kind.value}")
            except SceneLabError as exc:
                diagnostic = self._is_functional_failure(manifest, execution_job)
                diagnostic_published = False
                with suppress(SceneLabError):
                    try:
                        self.jobs.fail_job(
                            job_id,
                            self.worker_id,
                            lease.attempt,
                            lease.fencing_token,
                            error_code=(
                                ErrorCode.UNITY_TEST_FAILURE
                                if diagnostic
                                else _typed_code(exc.code)
                            ),
                            diagnostic_manifest=(
                                manifest if diagnostic and kind == JobKind.REFERENCE else None
                            ),
                        )
                        diagnostic_published = diagnostic and kind == JobKind.REFERENCE
                    except SceneLabError as failure:
                        if not diagnostic or str(failure.code) != ErrorCode.STALE_LEASE:
                            raise
                        # Expired bytes cannot be published. A still-current worker may record
                        # its failure without them; a reclaimed attempt fails the fencing check.
                        self.jobs.fail_job(
                            job_id,
                            self.worker_id,
                            lease.attempt,
                            lease.fencing_token,
                            error_code=ErrorCode.UNITY_TEST_FAILURE,
                        )
                if diagnostic_published:
                    summary.steps.append("execute-diagnostic:reference")
                else:
                    summary.steps.append(
                        f"execute-failed:{kind.value}:{exc.code}:{exc.message[:120]}"
                    )

    def _execution_cancelled(self, run_id: UUID) -> bool:
        try:
            self._check_owned(run_id)
            row = self._run_row(run_id)
        except (DBAPIError, SQLAlchemyTimeoutError):
            # An observation failure is not cancellation. The next bounded poll retries;
            # the caller still enforces the last known deadline without PostgreSQL.
            return False
        except SceneLabError as exc:
            if str(exc.code) != ErrorCode.STALE_LEASE:
                raise
            # Stop the contained editor too. Publication remains fenced by ownership.
            return True
        return (
            row.cancel_requested
            or row.status in TERMINAL_RUNS
            or row.deadline_at <= datetime.now(UTC)
        )

    def _execution_cancel_check(self, run_id: UUID) -> Callable[[], bool]:
        """Poll PostgreSQL at most every 5 s, with a local deadline check on every tick.

        The process supervisor's 0.1 s ticks inspect this attempt's cached state. A transient
        database disconnect cannot escape into containment and prematurely kill its editor;
        cancellation or confirmed ownership loss is latched until the attempt stops.
        """
        row = self._run_row(run_id)
        deadline = row.deadline_at
        cancelled = row.cancel_requested or row.status in TERMINAL_RUNS
        next_poll = 0.0

        def check() -> bool:
            nonlocal cancelled, next_poll
            if cancelled or datetime.now(UTC) >= deadline:
                return True
            now = time.monotonic()
            if now >= next_poll:
                # Set this before querying so a database fault cannot cause a rapid retry loop.
                next_poll = now + 5.0
                cancelled = self._execution_cancelled(run_id)
            return cancelled

        return check

    def _critique(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.status != RunStatus.EXPLORING.value or run.goal_json is None:
                return
            goal = GoalSpec.model_validate(run.goal_json)
            condition = run.condition
            mechanisms = MECHANISMS[condition]
            feedback = mechanisms.rich_feedback
            prompt_text = str(run.request_json.get("prompt", "")) or None
            rows = tx.execute(
                select(CandidateRow, JobRow)
                .join(JobRow, JobRow.candidate_id == CandidateRow.id)
                .where(
                    CandidateRow.run_id == run_id,
                    CandidateRow.status.in_(
                        [CandidateStatus.EVIDENCE_READY.value, CandidateStatus.INELIGIBLE.value]
                    ),
                    JobRow.kind == JobKind.REFERENCE.value,
                    JobRow.manifest_json.is_not(None),
                )
            ).all()
            already = set(
                tx.scalars(select(CritiqueRow.candidate_id).where(CritiqueRow.run_id == run_id))
            )
            error_rows = tx.execute(
                select(CandidateRow, JobRow)
                .join(JobRow, JobRow.candidate_id == CandidateRow.id)
                .where(
                    CandidateRow.run_id == run_id,
                    CandidateRow.status == CandidateStatus.INELIGIBLE.value,
                    JobRow.kind == JobKind.REFERENCE.value,
                    JobRow.error_json.is_not(None),
                )
            ).all()
        for candidate, job in rows:
            if job.manifest_json is None or candidate.id in already:
                continue
            if not feedback and candidate.hard_gate_status != "unknown":
                # Without a critique row, the evaluated gate status is the "processed" marker.
                continue
            manifest = EvidenceManifest.model_validate(job.manifest_json)
            gates = evaluate_hard_gates(manifest, self.reader)
            committed = job.status == JobStatus.SUCCEEDED.value
            metrics = calculate_metrics(manifest, self.reader)
            critique: Critique | None = None
            critiques: list[Critique] = []
            if self.functional is not None and feedback:
                try:
                    with self._agent_task(
                        run_id,
                        AgentRole.FUNCTIONAL_CRITIC,
                        f"functional:{candidate.id}",
                        candidate_id=candidate.id,
                    ) as context:
                        critique = self.functional.inspect(goal, manifest, context, gates=gates)
                except SceneLabError as exc:
                    if str(exc.code) not in MODEL_FAILURE_CODES:
                        raise
                    summary.steps.append(f"functional-unavailable:{exc.code}")
                    critique = FunctionalCritic.unavailable(
                        manifest.candidate_id,
                        manifest.sha256(),
                        f"the functional critic gave no usable answer ({exc.code}): {exc.message[:200]}",
                    )
                critiques.append(critique)
            visual_critique: Critique | None = None
            if (
                committed
                and gates.valid
                and self.vision is not None
                and mechanisms.vision_trajectories >= 1
            ):
                frames = self._verified_frames(manifest)
                for trajectory in range(mechanisms.vision_trajectories):
                    # Condition F: separate inference contexts, never shown each other's output.
                    suffix = f":t{trajectory}" if mechanisms.vision_trajectories > 1 else ""
                    assessed = self._vision_assessment(
                        run_id,
                        goal,
                        frames,
                        metrics,
                        manifest,
                        prompt_text,
                        f"candidate-vision:{candidate.id}{suffix}",
                        summary,
                    )
                    critiques.append(assessed)
                    visual_critique = visual_critique or assessed
            eligible = (
                committed and gates.valid and (critique is None or critique.decision != "fail")
            )
            with self._writing(run_id) as tx:
                row = tx.get(CandidateRow, candidate.id)
                if row is None or row.status not in {
                    CandidateStatus.EVIDENCE_READY.value,
                    CandidateStatus.INELIGIBLE.value,
                }:
                    continue
                row.hard_gate_status = "pass" if gates.valid else "fail"
                row.rank_score = numeric_score(candidate, metrics, critiques)
                row.status = (
                    CandidateStatus.ELIGIBLE.value if eligible else CandidateStatus.INELIGIBLE.value
                )
                for recorded in critiques:
                    tx.add(
                        CritiqueRow(
                            run_id=run_id,
                            candidate_id=candidate.id,
                            invocation_id=None,
                            output_json=recorded.model_dump(mode="json"),
                            input_hash=manifest.sha256(),
                            evidence_hash=manifest.sha256(),
                            policy_version=self.policy.policy_version,
                            model_id=recorded.model_id,
                        )
                    )
                    summary.critiques_recorded += 1
            summary.steps.append("critique:eligible" if eligible else "critique:ineligible")
            if not feedback:
                # Condition A: the failure is recorded and judged by the hard gates alone; the
                # measured functional state is never fed back to a repair stage.
                if not eligible:
                    summary.steps.append(f"feedback-withheld:{condition}")
                continue
            if not committed or (critique is not None and critique.decision == "fail"):
                self._request_child(run_id, candidate, critique, summary, kind="debug")
            elif (
                visual_critique is not None
                and visual_critique.decision in {"fail", "abstain"}
                and not mechanisms.tournament  # D-F refine from the ranked parents of a round
            ):
                self._request_child(run_id, candidate, visual_critique, summary, kind="refine")
        for candidate, job in error_rows:
            if job.error_json is None or candidate.id in already:
                continue
            error = ErrorEvidence.model_validate(job.error_json)
            if not feedback and error.stage not in COMPILER_STAGES:
                if candidate.hard_gate_status == "unknown":
                    # A stage failure has no verified evidence, so it cannot pass the hard gates;
                    # marking it also makes this branch run once per candidate.
                    with self._writing(run_id) as tx:
                        stored = tx.get(CandidateRow, candidate.id)
                        if stored is not None:
                            stored.hard_gate_status = "fail"
                    summary.steps.append(f"feedback-withheld:{condition}")
                continue
            error_critique: Critique | None = None
            if self.functional is not None:
                try:
                    with self._agent_task(
                        run_id,
                        AgentRole.FUNCTIONAL_CRITIC,
                        f"functional:{candidate.id}",
                        candidate_id=candidate.id,
                    ) as context:
                        error_critique = self.functional.inspect_error(goal, error, context)
                except SceneLabError as exc:
                    if str(exc.code) not in MODEL_FAILURE_CODES:
                        raise
                    summary.steps.append(f"functional-unavailable:{exc.code}")
                    error_critique = FunctionalCritic.unavailable(
                        error.candidate_id,
                        error.spec_sha256,
                        f"the functional critic gave no usable answer ({exc.code}): {exc.message[:200]}",
                    )
                with self._writing(run_id) as tx:
                    tx.add(
                        CritiqueRow(
                            run_id=run_id,
                            candidate_id=candidate.id,
                            invocation_id=None,
                            output_json=error_critique.model_dump(mode="json"),
                            input_hash=error.spec_sha256,
                            evidence_hash=error.spec_sha256,
                            policy_version=self.policy.policy_version,
                            model_id=error_critique.model_id,
                        )
                    )
                    summary.critiques_recorded += 1
            summary.steps.append("critique:error-evidence")
            self._request_child(run_id, candidate, error_critique, summary, kind="debug")

    def _request_child(
        self,
        run_id: UUID,
        candidate: CandidateRow,
        critique: Critique | None,
        summary: PipelineSummary,
        *,
        kind: str,
    ) -> None:
        if self.evolution is None or critique is None or critique.decision == "pass":
            return
        if critique.model_id in {"unavailable", VERIFIER_MODEL_ID} and not critique.findings:
            # The critic gave no usable answer, so there is nothing to repair from: asking the
            # evolution role to guess would spend a call and, for a seeded defect, answer blind.
            summary.steps.append(f"{kind}-skipped:no-diagnosis")
            return
        if kind == "debug":
            with self.sessions() as tx:
                run = tx.get(RunRow, run_id)
                if run is None:
                    return
                budget = BudgetLimits.model_validate(run.budget_json)
                debug_count = (
                    tx.scalar(
                        select(func.count())
                        .select_from(CandidateRow)
                        .where(
                            CandidateRow.root_id == candidate.root_id,
                            CandidateRow.kind == "debug",
                        )
                    )
                    or 0
                )
                if debug_count >= budget.debug_descendants_per_root:
                    return
        parent = CandidateView(
            candidate_id=candidate.id,
            run_id=run_id,
            parent_id=candidate.parent_id,
            root_id=candidate.root_id,
            kind=candidate.kind,
            round=candidate.round,
            status=CandidateStatus(candidate.status),
            spec_sha256=candidate.spec_hash,
            hard_gate_status=candidate.hard_gate_status,
            rank_score=candidate.rank_score,
            created_at=candidate.created_at,
        )
        try:
            with self._agent_task(
                run_id,
                AgentRole.EVOLUTION,
                f"{kind}:{candidate.id}",
                after=(f"functional:{candidate.id}",),
                candidate_id=candidate.id,
            ) as context:
                proposal = self.evolution.mutate(
                    parent, [critique], [], context, **self.evolution_inputs(run_id, candidate)
                )
        except SceneLabError as exc:
            summary.steps.append(f"{kind}-denied:{exc.code}:{exc.message[:160]}")
            return
        if proposal.kind != kind:
            summary.steps.append(f"{kind}-rejected:wrong-kind")
            return
        try:
            apply_scene_patch(SceneSpec.model_validate(candidate.spec_json), proposal.patches)
        except (SceneLabError, ValueError) as exc:
            code = getattr(exc, "code", type(exc).__name__)
            summary.steps.append(f"{kind}-denied:{code}:{str(exc)[:160]}")
            return
        with self._writing(run_id) as tx:
            row = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if row is None or row.status in TERMINAL_RUNS:
                return
            self.repository.append_event(
                tx,
                run_id,
                row.revision,
                EventType.CHILD_REQUESTED,
                {
                    "parent_id": str(candidate.id),
                    "mutation": proposal.model_dump(mode="json"),
                },
            )
            if kind == "debug":
                row.exploration_round = max(row.exploration_round, candidate.round + 1)
        summary.children_created += 1
        summary.steps.append(f"{kind}-child-requested")

    def evolution_inputs(self, run_id: UUID, candidate: CandidateRow) -> dict[str, Any]:
        """What the evolution role may see besides the critiques: the goal's hard constraints always,
        and the parent's scene only when a model wrote it (``initial_specs`` marks an injected
        benchmark scene whose defect the evidence, not the spec, must reveal)."""
        inputs: dict[str, Any] = {}
        goal_json = self._run_row(run_id).goal_json
        if goal_json is not None:
            inputs["goal"] = GoalSpec.model_validate(goal_json)
        if self.initial_specs is None:
            inputs["spec"] = SceneSpec.model_validate(candidate.spec_json)
        return inputs

    def _close_round(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self._writing(run_id) as tx:
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None or run.status != RunStatus.EXPLORING.value:
                return
            pending_jobs = (
                tx.scalar(
                    select(func.count())
                    .select_from(JobRow)
                    .where(
                        JobRow.run_id == run_id,
                        JobRow.status.in_(
                            [JobStatus.READY.value, JobStatus.LEASED.value, JobStatus.RUNNING.value]
                        ),
                    )
                )
                or 0
            )
            open_candidates = (
                tx.scalar(
                    select(func.count())
                    .select_from(CandidateRow)
                    .where(
                        CandidateRow.run_id == run_id,
                        CandidateRow.status.notin_(
                            [CandidateStatus.ELIGIBLE.value, CandidateStatus.INELIGIBLE.value]
                        ),
                    )
                )
                or 0
            )
            if pending_jobs or open_candidates:
                return
            tournament = MECHANISMS[run.condition].tournament
            eligible = list(
                tx.scalars(
                    select(CandidateRow).where(
                        CandidateRow.run_id == run_id,
                        CandidateRow.status == CandidateStatus.ELIGIBLE.value,
                    )
                )
            )
            if not eligible:
                run.status = RunStatus.FAILED.value
                run.terminal_reason = (
                    "no eligible candidate: every initial snapshot failed its gates"
                )
                self.repository.append_event(
                    tx,
                    run_id,
                    run.revision,
                    EventType.RUN_STATUS_CHANGED,
                    {"status": run.status, "reason": run.terminal_reason},
                )
                summary.steps.append("terminal:no-eligible-candidate")
                return
            winner = max(
                eligible,
                key=lambda row: (
                    row.rank_score if row.rank_score is not None else 0.0,
                    str(row.id),
                ),
            )
            winner_id = winner.id
        if tournament:
            # D-F: rank, maybe branch into another round, and only then replay the global best.
            self.exploration.close_round(run_id, summary)
            return
        self.replay.schedule_final_replay(run_id, winner_id, FINAL_SEEDS)
        summary.steps.append("replay-scheduled")

    def _replay(self, run_id: UUID, summary: PipelineSummary) -> None:
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.status != RunStatus.REPLAYING.value or run.goal_json is None:
                return
            goal = GoalSpec.model_validate(run.goal_json)
            prompt_text = str(run.request_json.get("prompt", "")) or None
            jobs = list(
                tx.scalars(
                    select(JobRow).where(
                        JobRow.run_id == run_id,
                        JobRow.kind == JobKind.FINAL_REPLAY.value,
                    )
                )
            )
        terminal_states = {
            JobStatus.SUCCEEDED.value,
            JobStatus.FAILED.value,
            JobStatus.TIMED_OUT.value,
            JobStatus.CANCELLED.value,
        }
        if any(job.status not in terminal_states for job in jobs):
            return
        for job in jobs:
            if job.status != JobStatus.SUCCEEDED.value or job.manifest_json is None:
                continue
            manifest = EvidenceManifest.model_validate(job.manifest_json)
            if self._has_visual_gate(manifest.sha256()):
                continue
            metrics = calculate_metrics(manifest, self.reader)
            frames = self._verified_frames(manifest)
            if self.vision is None:
                continue
            assessment = self._vision_assessment(
                run_id, goal, frames, metrics, manifest, prompt_text, f"vision:{job.id}", summary
            )
            report = evaluate_visual_gates(
                manifest,
                assessment,
                metrics,
                rubric_sha256=self.rubric_sha256,
                calibration_sha256=self.calibration_sha256,
                **self.visual_gate_options(),
            )
            self.replay.record_visual_gate(
                report,
                run_id=run_id,
                candidate_id=manifest.candidate_id,
                job_id=job.id,
                seed=job.seed,
            )
            summary.steps.append(f"vision-gate:{report.status}")
        if len(jobs) == len(FINAL_SEEDS):
            result = self.replay.finalize_result(run_id)
            summary.steps.append(f"finalize:{result.status.value}")

    # --- helpers -----------------------------------------------------------------------------#
    def _run_row(self, run_id: UUID) -> RunRow:
        with self.sessions() as tx:
            row = tx.get(RunRow, run_id)
            if row is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            return row

    def _status(self, run_id: UUID) -> str:
        return self._run_row(run_id).status

    def _start_heartbeat(
        self, job_id: UUID, attempt: int, fencing_token: int
    ) -> tuple[Thread, Event]:
        """A real Unity attempt takes minutes; the worker renews its 30 s lease every 5 s."""
        stop = Event()

        def beat() -> None:
            while not stop.wait(5.0):
                try:
                    self.jobs.heartbeat_job(job_id, self.worker_id, attempt, fencing_token)
                except SceneLabError:
                    return

        thread = Thread(target=beat, name=f"heartbeat-{job_id}", daemon=True)
        thread.start()
        return thread, stop

    @staticmethod
    def _stop_heartbeat(handle: tuple[Thread, Event]) -> None:
        thread, stop = handle
        stop.set()
        thread.join(timeout=5.0)

    def _reconcile(self, run_id: UUID) -> None:
        """Advance candidates whose *reference* jobs finished; final replays never reopen them."""
        with self._writing(run_id) as tx:
            rows = tx.execute(
                select(JobRow, CandidateRow)
                .join(CandidateRow, CandidateRow.id == JobRow.candidate_id)
                .where(JobRow.run_id == run_id, JobRow.kind == JobKind.REFERENCE.value)
            ).all()
            for job, candidate in rows:
                if job.status == JobStatus.SUCCEEDED.value and candidate.status in {
                    CandidateStatus.QUEUED.value,
                    CandidateStatus.EXECUTING.value,
                }:
                    candidate.status = CandidateStatus.EVIDENCE_READY.value
                elif job.status in {
                    JobStatus.FAILED.value,
                    JobStatus.TIMED_OUT.value,
                } and candidate.status in {
                    CandidateStatus.QUEUED.value,
                    CandidateStatus.EXECUTING.value,
                }:
                    candidate.status = CandidateStatus.INELIGIBLE.value

    def _has_visual_gate(self, manifest_sha256: str) -> bool:
        with self.sessions() as tx:
            return tx.get(VisualGateReportRow, manifest_sha256) is not None

    def _is_functional_failure(self, manifest: EvidenceManifest, expected: ExecutionJob) -> bool:
        """True when the only verification failures are failing/skipped Unity test results.

        Those are functional defects the critics must diagnose from real evidence, not corrupt
        artifacts; every other verification failure stays a hard ``ARTIFACT_INVALID``.
        """
        from scenelab.evidence.verify import verify_manifest

        report = verify_manifest(
            manifest,
            expected,
            self.reader,
            allow_simulated=self.policy.security.allow_simulated_evidence,
        )
        codes = {failure.code for failure in report.failures}
        return bool(codes) and codes <= {"xml_not_passed", "xml_failed_or_skipped"}

    @staticmethod
    def _error_payload(exc: SceneLabError) -> dict[str, Any] | None:
        evidence = getattr(exc, "error_evidence", None)
        if evidence is None:
            return None
        return evidence.model_dump(mode="json")

    def _verified_frames(self, manifest: EvidenceManifest) -> list[Any]:
        return list(verified_frames(manifest, self.reader))


def pipeline_for_tests(
    engine: Any, model: Any, *, store: Any = None, policy: Policy | None = None, **kwargs: Any
) -> RunPipeline:
    """Convenience builder used by the orchestration tests (simulated evidence allowed)."""
    policy = policy or load_policy()
    policy = policy.model_copy(
        update={"security": policy.security.model_copy(update={"allow_simulated_evidence": True})}
    )
    return RunPipeline(engine, model=model, policy=policy, store=store, **kwargs)
