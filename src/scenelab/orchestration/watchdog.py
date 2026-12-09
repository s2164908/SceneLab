"""Bounded recovery and retention cycles for an explicitly started operator watchdog."""

from __future__ import annotations

import json
import math
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select

from scenelab.contracts.errors import ApiErrorCode, ErrorCode, SceneLabError
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import TERMINAL_RUNS
from scenelab.storage.artifacts import ArtifactStore
from scenelab.storage.models import RunRow

_ERROR_CODES = frozenset(code.value for code in (*ErrorCode, *ApiErrorCode))


@dataclass(frozen=True)
class WatchdogConfig:
    interval_seconds: float = 60.0
    max_runs: int = 100
    max_workspaces: int = 100
    max_artifacts: int = 100
    retention_days: int = 14
    retention_hours: int = 24

    def __post_init__(self) -> None:
        if not math.isfinite(self.interval_seconds) or self.interval_seconds <= 0:
            raise ValueError("interval_seconds must be finite and positive")
        for name in (
            "max_runs",
            "max_workspaces",
            "max_artifacts",
            "retention_days",
            "retention_hours",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")


@dataclass
class WatchdogSummary:
    schema_version: str = "1.0"
    runs_scanned: int = 0
    runs: list[dict[str, Any]] = field(default_factory=list)
    # Runs another owner holds (a live driver, or another recovery pass): not touched, not an error.
    runs_skipped: list[dict[str, str]] = field(default_factory=list)
    workspaces_scanned: int = 0
    workspaces_removed: int = 0
    workspaces_retained: int = 0
    workspaces_failed: int = 0
    artifacts_deleted: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_error(scope: str, exc: Exception, *, run_id: UUID | None = None) -> dict[str, str]:
    code = str(exc.code) if isinstance(exc, SceneLabError) else "INTERNAL_ERROR"
    result = {"scope": scope, "code": code if code in _ERROR_CODES else "INTERNAL_ERROR"}
    if run_id is not None:
        result["run_id"] = str(run_id)
    return result


class Watchdog:
    """Each cycle advances a UUID cursor even when a run's lease is contended.

    Selection and every cleanup batch are bounded; a failed stage never prevents the other
    stages from running. A run whose scheduler lease another owner holds, such as one that
    ``scenelab run`` is driving, is skipped and listed under ``runs_skipped``; that is the normal
    state of a live run, not an error. Summaries omit exception messages, URLs and filesystem
    paths. With a ``state_path`` the batch positions outlive the process, so repeated ``--once``
    invocations rotate through the work like one long-running watchdog.
    """

    def __init__(
        self,
        manager: RecoveryManager,
        *,
        store: ArtifactStore | None,
        workspaces_root: Path,
        diagnostics_root: Path,
        config: WatchdogConfig | None = None,
        state_path: Path | None = None,
    ) -> None:
        self.manager = manager
        self.store = store
        self.workspaces_root = workspaces_root
        self.diagnostics_root = diagnostics_root
        self.config = config or WatchdogConfig()
        self.state_path = state_path
        self._cursor: UUID | None = None
        if state_path is not None:
            self._restore(state_path)

    def _restore(self, path: Path) -> None:
        """Resume where the last process stopped; a missing or unreadable file starts over."""
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(saved, dict):
            return
        runs = saved.get("runs")
        if isinstance(runs, str):
            with suppress(ValueError):
                self._cursor = UUID(runs)
        self.manager.restore_cursors(saved.get("recovery"))

    def _persist(self, path: Path) -> None:
        payload = {
            "schema_version": "1.0",
            "runs": None if self._cursor is None else str(self._cursor),
            "recovery": self.manager.cursors(),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(f"{path.name}.partial")
        partial.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
        partial.replace(path)

    def _run_ids(self) -> list[UUID]:
        query = (
            select(RunRow.id)
            .where(RunRow.status.notin_(TERMINAL_RUNS))
            .order_by(RunRow.id)
            .limit(self.config.max_runs)
        )
        with self.manager.scheduler.sessions() as tx:
            current = query.where(RunRow.id > self._cursor) if self._cursor is not None else query
            ids = list(tx.scalars(current))
            if not ids and self._cursor is not None:
                ids = list(tx.scalars(query))
        self._cursor = ids[-1] if ids else None
        return ids

    def cycle(self) -> WatchdogSummary:
        result = WatchdogSummary()
        try:
            run_ids = self._run_ids()
        except Exception as exc:
            result.errors.append(_safe_error("runs", exc))
            run_ids = []
        result.runs_scanned = len(run_ids)
        for run_id in run_ids:
            try:
                recovery = self.manager.recover_run(run_id)
                result.runs.append(
                    {
                        "run_id": str(run_id),
                        "status": recovery.status,
                        "terminal": recovery.terminal,
                        "events_applied": recovery.events_applied,
                        "jobs_reaped": recovery.jobs_reaped,
                        "jobs_reconciled": recovery.jobs_reconciled,
                        "invocations_recovered": recovery.invocations_recovered,
                        "hints_published": recovery.hints_published,
                    }
                )
            except SceneLabError as exc:
                if str(exc.code) == ErrorCode.STALE_LEASE:
                    result.runs_skipped.append({"run_id": str(run_id), "code": str(exc.code)})
                else:
                    result.errors.append(_safe_error("run", exc, run_id=run_id))
            except Exception as exc:
                result.errors.append(_safe_error("run", exc, run_id=run_id))
        try:
            cleanup = self.manager.cleanup_workspaces(
                workspaces_root=self.workspaces_root,
                retention_hours=self.config.retention_hours,
                diagnostics_root=self.diagnostics_root,
                max_items=self.config.max_workspaces,
            )
            result.workspaces_scanned = cleanup.scanned
            result.workspaces_removed = len(cleanup.removed)
            result.workspaces_retained = len(cleanup.retained)
            result.workspaces_failed = len(cleanup.failed)
            if cleanup.failed:
                result.errors.append({"scope": "workspaces", "code": "INTERNAL_ERROR"})
        except Exception as exc:
            result.errors.append(_safe_error("workspaces", exc))
        try:
            result.artifacts_deleted = self.manager.cleanup_raw_evidence(
                store=self.store,
                retention_days=self.config.retention_days,
                max_items=self.config.max_artifacts,
            )
        except Exception as exc:
            result.errors.append(_safe_error("artifacts", exc))
        if self.state_path is not None:
            try:
                self._persist(self.state_path)
            except Exception as exc:
                result.errors.append(_safe_error("state", exc))
        return result
