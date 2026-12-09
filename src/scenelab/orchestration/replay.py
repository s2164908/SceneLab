"""Final replay, frozen-V persistence and the reproducible bundle (plan T16).

Acceptance requires all three seed replays to pass the independently recomputed hard gates *and*
the frozen V predicate; a missing replay reservation or a single failed episode yields a recorded
terminal failure instead of a false ACCEPTED. Reloading a bundle reads stored rows only, so it
needs no model calls.
"""

from __future__ import annotations

import logging
import os
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from scenelab.contracts.common import hash_json, sha256_hex
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.events import EventType
from scenelab.contracts.evidence import (
    EvidenceManifest,
    ExecutionJob,
    JobKind,
    JobStatus,
    VisualGateReport,
)
from scenelab.contracts.runs import (
    BudgetLimits,
    BudgetUsage,
    CapUsage,
    ReplaySummary,
    RunResult,
    RunStatus,
    Seed,
)
from scenelab.evidence.verify import evaluate_hard_gates
from scenelab.models.ledger_postgres import PostgresInvocationLedger
from scenelab.orchestration.budgets import reserve_execution
from scenelab.orchestration.leases import JobRepository
from scenelab.policy import Policy, load_policy
from scenelab.storage.artifacts import (
    ArtifactReader,
    ArtifactStore,
    LocalArtifactStore,
    StoreReader,
)
from scenelab.storage.models import CandidateRow, JobRow, RunRow, VisualGateReportRow
from scenelab.storage.repository import RunRepository, worker_usage

FINAL_SEEDS: tuple[int, int, int] = (11, 22, 33)
_LOG = logging.getLogger(__name__)


@dataclass
class ResultVerification:
    accepted: bool
    seeds: list[int] = field(default_factory=list)
    hard_gate_passed: dict[int, bool] = field(default_factory=dict)
    visual_gate_passed: dict[int, bool] = field(default_factory=dict)
    manifest_sha256: dict[int, str] = field(default_factory=dict)
    template_sha256: dict[int, str] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)


class ReplayCoordinator:
    def __init__(
        self,
        engine: Engine,
        *,
        policy: Policy | None = None,
        repository: RunRepository | None = None,
        jobs: JobRepository | None = None,
        store: ArtifactStore | None = None,
        reader: ArtifactReader | None = None,
    ) -> None:
        self.engine = engine
        self.sessions = sessionmaker(engine, expire_on_commit=False)
        self.write_guard: Callable[[Session, uuid.UUID], None] | None = None
        self.policy = policy or load_policy()
        self.repository = repository or RunRepository(engine, policy=self.policy)
        self.jobs = jobs or JobRepository(engine, policy=self.policy)
        self.ledger = PostgresInvocationLedger(engine)
        if store is None:
            from scenelab.paths import var_dir

            store = LocalArtifactStore(var_dir() / "store")
        self.store = store
        self.reader = reader or StoreReader(store)

    @property
    def replay_seconds_each(self) -> int:
        return self.policy.execution.replay_reserved_worker_s_each

    # --- scheduling ---------------------------------------------------------------------------- #
    def schedule_final_replay(
        self,
        run_id: uuid.UUID,
        candidate_id: uuid.UUID,
        seeds: tuple[int, int, int] = FINAL_SEEDS,
    ) -> list[ExecutionJob]:
        created: list[ExecutionJob] = []
        with self.sessions.begin() as tx:
            if self.write_guard is not None:
                self.write_guard(tx, run_id)
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            if run.status in {RunStatus.ACCEPTED.value, RunStatus.CANCELLED.value}:
                raise SceneLabError(f"run is already {run.status}", code=ErrorCode.RESULT_CONFLICT)
            candidate = tx.get(CandidateRow, candidate_id)
            if candidate is None or candidate.run_id != run_id:
                raise SceneLabError(
                    "winner candidate does not belong to the run",
                    code=ErrorCode.RESULT_CONFLICT,
                    run_id=run_id,
                )
            timeout_s = max(1, self.replay_seconds_each - self.policy.execution.termination_grace_s)
            for seed in seeds:
                reserve_execution(
                    tx,
                    run_id,
                    worker_seconds=timeout_s,
                    purpose="final_replay",
                    replay_reserved_worker_s=self.replay_seconds_each,
                )
                job = ExecutionJob(
                    job_id=uuid.uuid4(),
                    run_id=run_id,
                    candidate_id=candidate_id,
                    candidate_snapshot_sha256=candidate.spec_hash,
                    kind=JobKind.FINAL_REPLAY,
                    seed=seed,
                    attempt=1,
                    status=JobStatus.READY,
                    timeout_s=timeout_s,
                )
                self.jobs.create_job(tx, job)
                created.append(job)
            run.winner_id = candidate_id
            run.status = RunStatus.REPLAYING.value
            run.replay_json = ReplaySummary(
                status="reserved",
                seeds=list(seeds),
                jobs_total=len(seeds),
                jobs_succeeded=0,
                jobs_failed=0,
            ).model_dump(mode="json")
            self.repository.append_event(
                tx,
                run_id,
                run.revision,
                EventType.REPLAY_SCHEDULED,
                {"candidate_id": str(candidate_id), "seeds": list(seeds)},
            )
        return created

    def record_visual_gate(
        self,
        report: VisualGateReport,
        *,
        run_id: uuid.UUID,
        candidate_id: uuid.UUID,
        job_id: uuid.UUID,
        seed: Seed,
    ) -> None:
        with self.sessions.begin() as tx:
            if self.write_guard is not None:
                self.write_guard(tx, run_id)
            tx.merge(
                VisualGateReportRow(
                    manifest_sha256=report.manifest_sha256,
                    run_id=run_id,
                    candidate_id=candidate_id,
                    job_id=job_id,
                    seed=seed,
                    status=report.status,
                    complete=report.complete,
                    rubric_sha256=report.rubric_sha256,
                    calibration_sha256=report.calibration_sha256,
                    report_json=report.model_dump(mode="json"),
                )
            )

    def _visual_gate(self, tx: Session, manifest_sha256: str) -> VisualGateReport | None:
        row = tx.get(VisualGateReportRow, manifest_sha256)
        return None if row is None else VisualGateReport.model_validate(row.report_json)

    # --- finalization -------------------------------------------------------------------------- #
    def _replay_jobs(self, tx: Session, run_id: uuid.UUID) -> list[JobRow]:
        return list(
            tx.scalars(
                select(JobRow)
                .where(JobRow.run_id == run_id, JobRow.kind == JobKind.FINAL_REPLAY.value)
                .order_by(JobRow.seed)
            )
        )

    def finalize_result(self, run_id: uuid.UUID) -> RunResult:
        with self.sessions.begin() as tx:
            if self.write_guard is not None:
                self.write_guard(tx, run_id)
            run = tx.scalar(select(RunRow).where(RunRow.id == run_id).with_for_update())
            if run is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            if run.result_json is not None:
                return RunResult.model_validate(run.result_json)
            jobs = self._replay_jobs(tx, run_id)
            seeds = [job.seed for job in jobs]
            missing = [seed for seed in FINAL_SEEDS if seed not in seeds]
            failures: list[str] = []
            hard: dict[int, bool] = {}
            visual: dict[int, bool] = {}
            manifests: dict[int, EvidenceManifest] = {}
            for job in jobs:
                if job.status != JobStatus.SUCCEEDED.value or job.manifest_json is None:
                    failures.append(f"seed {job.seed}: replay did not succeed ({job.status})")
                    hard[job.seed] = False
                    visual[job.seed] = False
                    continue
                manifest = EvidenceManifest.model_validate(job.manifest_json)
                manifests[job.seed] = manifest
                gates = evaluate_hard_gates(manifest, self.reader)
                hard[job.seed] = gates.valid
                report = self._visual_gate(tx, manifest.sha256())
                visual[job.seed] = bool(report and report.complete and report.status == "pass")
                if not gates.valid:
                    failures.append(f"seed {job.seed}: hard gates failed")
                if not visual[job.seed]:
                    failures.append(f"seed {job.seed}: frozen V did not pass")
            if missing:
                failures.append(f"missing replay reservations for seeds {missing}")
            terminal_alternative = run.status in {
                RunStatus.FAILED.value,
                RunStatus.CANCELLED.value,
                RunStatus.STOPPED_BUDGET.value,
                RunStatus.NEEDS_OPERATOR.value,
            }
            accepted = (
                not terminal_alternative and not failures and len(manifests) == len(FINAL_SEEDS)
            )
            selected = run.winner_id
            bundle_hash = None
            if accepted and selected is not None:
                bundle_hash = sha256_hex(
                    hash_json(
                        {
                            "run_id": str(run_id),
                            "candidate_id": str(selected),
                            "manifests": {
                                str(seed): manifests[seed].sha256() for seed in sorted(manifests)
                            },
                        }
                    )
                )
            summary = ReplaySummary(
                status="passed" if accepted else "failed",
                seeds=sorted(seeds),
                jobs_total=len(jobs),
                jobs_succeeded=sum(1 for job in jobs if job.status == JobStatus.SUCCEEDED.value),
                jobs_failed=sum(
                    1
                    for job in jobs
                    if job.status
                    in {
                        JobStatus.FAILED.value,
                        JobStatus.TIMED_OUT.value,
                        JobStatus.CANCELLED.value,
                    }
                ),
                all_h_passed=all(hard.values()) if hard else None,
                all_v_passed=all(visual.values()) if visual else None,
            )
            if not terminal_alternative:
                run.status = RunStatus.ACCEPTED.value if accepted else RunStatus.FAILED.value
                run.terminal_reason = None if accepted else "; ".join(failures)[:1000]
            run.replay_json = summary.model_dump(mode="json")
            result = RunResult(
                run_id=run_id,
                status=RunStatus(run.status),
                accepted=accepted,
                selected_candidate_id=selected if accepted else None,
                best_effort_candidate_id=selected if not accepted else None,
                accepted_manifest_sha256=bundle_hash,
                budget_usage=self._budget_usage(tx, run),
                terminal_reason=run.terminal_reason
                or ("three seed replays satisfied H and frozen V" if accepted else None),
                limitations=[
                    "kinematic waypoint motion, URP entry-light proxy, single benchmark family, "
                    "uncalibrated statistical generalization"
                ],
            )
            run.result_json = result.model_dump(mode="json")
            self.repository.append_event(
                tx,
                run_id,
                run.revision,
                EventType.RUN_STATUS_CHANGED,
                {"status": run.status, "reason": run.terminal_reason},
            )
            request = run.request_json if isinstance(run.request_json, dict) else {}
            requested = request.get("callback_id")
            callback_id = str(requested) if requested else None
            revision = run.revision
        # Delivery is a separate, retryable concern (plan T15): the result is already terminal and
        # committed, so a callback that cannot be delivered is recorded in the delivery store and
        # never downgrades or blocks the run. Runs created without a registered callback skip it,
        # and without an API base URL there is no result endpoint for the receiver to read.
        if callback_id is not None:
            try:
                if os.environ.get("SCENELAB_API_BASE_URL"):
                    receipt = self.dispatch_terminal_callback(run_id, callback_id, revision)
                    if receipt.status != "delivered":
                        # One attempt and no automatic retry: say how to retry it.
                        _LOG.warning(
                            "terminal callback %s for run %s was not delivered; retry it with "
                            "`scenelab watchdog --retry-callback %s`",
                            callback_id,
                            run_id,
                            run_id,
                        )
                else:
                    from scenelab.callbacks import DbDeliveryStore

                    message = "SCENELAB_API_BASE_URL is required to deliver a terminal callback"
                    _LOG.warning(
                        "terminal callback %s for run %s skipped: %s", callback_id, run_id, message
                    )
                    deliveries = DbDeliveryStore(self.engine)
                    delivery = deliveries.get_or_create(run_id, callback_id, revision)
                    if delivery.status != "delivered":
                        deliveries.save(replace(delivery, status="failed", last_error=message))
            except Exception as exc:
                _LOG.warning(
                    "terminal callback %s for run %s failed (%s)",
                    callback_id,
                    run_id,
                    type(exc).__name__,
                )
        return result

    def budget_usage(self, run_id: uuid.UUID) -> BudgetUsage:
        """The run caps with spend taken from the invocation ledger (not the run row)."""
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            return self._budget_usage(tx, run)

    def _budget_usage(self, tx: Session, run: RunRow) -> BudgetUsage:
        limits = BudgetLimits.model_validate(run.budget_json)
        spent, reserved = self.ledger.usage(run.id)
        worker_spent, worker_reserved = worker_usage(tx, run.id)
        candidates = int(
            tx.scalar(
                select(__import__("sqlalchemy").func.count())
                .select_from(CandidateRow)
                .where(CandidateRow.run_id == run.id)
            )
            or 0
        )
        now = datetime.now(UTC)
        wall = max(0.0, (now - run.created_at).total_seconds())
        return BudgetUsage(
            candidates=CapUsage(cap=limits.candidate_cap, spent=candidates),
            inference_usd=CapUsage(
                cap=limits.inference_usd, spent=float(spent), reserved=float(reserved)
            ),
            unity_worker_s=CapUsage(
                cap=limits.unity_worker_s,
                spent=worker_spent,
                reserved=worker_reserved,
            ),
            wall_time_s=CapUsage(cap=limits.wall_time_s, spent=min(wall, limits.wall_time_s)),
            exploration_rounds=CapUsage(cap=limits.exploration_rounds, spent=run.exploration_round),
            binding_cap=run.binding_cap,
        )

    # --- verification and bundle --------------------------------------------------------------- #
    def verify_result(
        self, run_id: uuid.UUID, expected_seeds: list[int] | None = None
    ) -> ResultVerification:
        expected = expected_seeds or list(FINAL_SEEDS)
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            jobs = {job.seed: job for job in self._replay_jobs(tx, run_id)}
            verification = ResultVerification(
                accepted=run.status == RunStatus.ACCEPTED.value, seeds=sorted(jobs)
            )
            for seed in expected:
                job = jobs.get(seed)
                if job is None or job.manifest_json is None:
                    verification.failures.append(f"seed {seed}: no committed replay manifest")
                    continue
                manifest = EvidenceManifest.model_validate(job.manifest_json)
                gates = evaluate_hard_gates(manifest, self.reader)
                report = self._visual_gate(tx, manifest.sha256())
                verification.hard_gate_passed[seed] = gates.valid
                verification.visual_gate_passed[seed] = bool(
                    report and report.complete and report.status == "pass"
                )
                verification.manifest_sha256[seed] = manifest.sha256()
                verification.template_sha256[seed] = manifest.template_sha256
                if not gates.valid:
                    verification.failures.append(f"seed {seed}: hard gates failed")
                if not verification.visual_gate_passed[seed]:
                    verification.failures.append(f"seed {seed}: frozen V did not pass")
            return verification

    def load_bundle(self, run_id: uuid.UUID) -> dict[str, Any]:
        """Reconstruct the bundle from stored rows only; no model or Unity call is made."""
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None:
                raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
            candidate = tx.get(CandidateRow, run.winner_id) if run.winner_id else None
            jobs = self._replay_jobs(tx, run_id)
            manifests = [
                EvidenceManifest.model_validate(job.manifest_json)
                for job in jobs
                if job.manifest_json is not None
            ]
            return {
                "schema_version": "1.0",
                "run_id": str(run_id),
                "status": run.status,
                "winner_candidate_id": str(run.winner_id) if run.winner_id else None,
                "winner_spec_sha256": candidate.spec_hash if candidate else None,
                "winner_spec": candidate.spec_json if candidate else None,
                "replay_manifests": [
                    {"seed": job.seed, "manifest_sha256": manifest.sha256()}
                    for job, manifest in zip(jobs, manifests, strict=False)
                ],
                "model_calls_used_to_reload": 0,
            }

    def dispatch_terminal_callback(
        self, run_id: uuid.UUID, callback_id: str, revision: int, *, api_base_url: str | None = None
    ) -> Any:
        """Attempt initial delivery without retry sleeps inside finalization (T15)."""

        return self._callback_dispatcher(api_base_url=api_base_url, retry_delays_s=()).dispatch(
            run_id, callback_id, revision
        )

    def retry_terminal_callback(self, run_id: uuid.UUID) -> Any:
        """Operator-triggered retry of the run's configured callback, outside finalization."""
        with self.sessions() as tx:
            run = tx.get(RunRow, run_id)
            if run is None or run.result_json is None:
                raise SceneLabError(
                    "terminal result is required to retry a callback",
                    code=ErrorCode.RESULT_CONFLICT,
                )
            request = run.request_json if isinstance(run.request_json, dict) else {}
            callback_id = request.get("callback_id")
            if not callback_id:
                raise SceneLabError("run has no registered callback", code=ErrorCode.POLICY_DENIED)
            revision = run.revision
        dispatcher = self._callback_dispatcher()
        return dispatcher.retry_failed(run_id, str(callback_id), revision)

    def _callback_dispatcher(
        self, *, api_base_url: str | None = None, retry_delays_s: tuple[int, ...] = (5, 30, 120)
    ) -> Any:
        import os

        from scenelab.callbacks import CallbackDispatcher, CallbackRegistry, DbDeliveryStore

        base = api_base_url or os.environ.get("SCENELAB_API_BASE_URL")
        if not base:
            raise SceneLabError(
                "SCENELAB_API_BASE_URL is required to deliver a terminal callback",
                code=ErrorCode.POLICY_DENIED,
            )
        return CallbackDispatcher(
            CallbackRegistry.load(),
            DbDeliveryStore(self.engine),
            self,  # the coordinator satisfies ResultPort for finalize_result
            api_base_url=base,
            retry_delays_s=retry_delays_s,
        )
