"""Restart recovery, worker-capability records and evidence retention (plan T17).

PostgreSQL is authoritative: a recovery pass leases the run for the length of the pass, reapplies
only unreceipted events, reaps expired job leases, recovers SENT invocations to INDETERMINATE without
resending, and re-emits Redis hints. The two-worker isolation experiment is explicitly reported as
incomplete on a single host instead of being claimed.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import sys
import threading
import zipfile
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, and_, cast, column, func, or_, select, text, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import OperationalError

from scenelab.contracts.common import ContractModel, SchemaVersion
from scenelab.contracts.errors import ApiErrorCode, ErrorCode, SceneLabError
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.scheduler import TERMINAL_RUNS, Scheduler
from scenelab.storage.models import ArtifactRow, JobRow, RunRow, WorkerRow


@dataclass
class RecoverySummary:
    run_id: UUID
    events_applied: int = 0
    jobs_reaped: int = 0
    invocations_recovered: int = 0
    hints_published: int = 0
    terminal: bool = False
    status: str = "unknown"
    jobs_reconciled: int = 0


class WorkerCapabilities(ContractModel):
    schema_version: SchemaVersion = "1.0"
    worker_id: str
    enabled: bool
    hardware_profile: dict[str, Any] = field(default_factory=dict)
    concurrent_worker_allowance: int = 1
    notes: list[str] = field(default_factory=list)


class IsolationReport(ContractModel):
    schema_version: SchemaVersion = "1.0"
    workers: list[str]
    parallel_execution_eligible: bool
    concurrent_worker_allowance: int
    incomplete: bool
    reason: str


class CleanupReport(ContractModel):
    """What abandoned-workspace cleanup removed, kept or skipped (plan T17)."""

    schema_version: SchemaVersion = "1.0"
    root: str
    retention_hours: int
    scanned: int
    removed: list[str] = field(default_factory=list)
    retained: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    removed_bytes: int = 0


class RecoveryManager:
    def __init__(
        self,
        engine: Any,
        *,
        scheduler: Scheduler | None = None,
        jobs: JobRepository | None = None,
    ) -> None:
        self.engine = engine
        self.scheduler = scheduler or Scheduler(engine, owner_id=f"recovery-{uuid4().hex}")
        self.jobs = jobs or JobRepository(engine)
        self.jobs.write_guard = self.scheduler._guard
        self._pass_lock = threading.Lock()
        self._workspace_cursors: dict[str, str] = {}
        self._artifact_cursor: UUID | None = None
        self._manifest_cursor: tuple[UUID, str] | None = None

    def recover_run(self, run_id: UUID, *, now: datetime | None = None) -> RecoverySummary:
        moment = now or datetime.now(UTC)
        summary = RecoverySummary(run_id=run_id)
        with self.scheduler.sessions() as tx:
            run = tx.get(RunRow, run_id)
        if run is None:
            raise SceneLabError("run not found", code=ApiErrorCode.NOT_FOUND)
        summary.status = run.status
        summary.terminal = run.status in TERMINAL_RUNS
        if summary.terminal:
            return summary
        # One pass at a time per manager: the HTTP route shares one manager across request
        # threads, and a pass that ended first would release the run under one still running.
        with self._pass_lock:
            if not self.scheduler._acquire_lease(run_id, moment):
                raise SceneLabError("run is owned by another scheduler", code=ErrorCode.STALE_LEASE)
            # The run is held for the pass only, so `scenelab run --resume` or another recovery
            # can lease it as soon as the pass ends instead of waiting out the 30 s lease.
            try:
                self._recover(run_id, moment, summary)
            except BaseException:
                with suppress(Exception):  # the pass's own error says more; the lease expires
                    self.scheduler._release_lease(run_id, moment)
                raise
            self.scheduler._release_lease(run_id, moment)
        return summary

    def _recover(self, run_id: UUID, moment: datetime, summary: RecoverySummary) -> None:
        summary.invocations_recovered = self.scheduler.ledger.recover_stale_sent(
            moment - timedelta(seconds=300), run_id=run_id
        )
        summary.jobs_reaped = len(self.jobs.reap_expired(run_id=run_id))
        lifecycle = self.scheduler._lifecycle(run_id, moment)
        if lifecycle not in TERMINAL_RUNS:
            summary.events_applied = self.scheduler.apply_events(run_id)
        summary.jobs_reconciled = self.scheduler.reconcile_jobs(run_id)
        with self.scheduler.sessions() as tx:
            row = tx.get(RunRow, run_id)
            if row is not None:
                summary.status = row.status
                summary.terminal = row.status in TERMINAL_RUNS
        if not summary.terminal:
            summary.hints_published = self.scheduler.rebuild_transport(run_id)

    def worker_capabilities(self, worker_id: str) -> WorkerCapabilities:
        with self.scheduler.sessions() as tx:
            row = tx.get(WorkerRow, worker_id)
        if row is None:
            raise SceneLabError("worker is not registered", code=ApiErrorCode.NOT_FOUND)
        allowance = 1
        profile = dict(row.hardware_profile or {})
        notes: list[str] = []
        if not row.enabled:
            notes.append("worker is disabled")
        return WorkerCapabilities(
            worker_id=row.id,
            enabled=bool(row.enabled),
            hardware_profile=profile,
            concurrent_worker_allowance=allowance,
            notes=notes,
        )

    def check_worker_isolation(self, worker_ids: list[str]) -> IsolationReport:
        """Two workers need separate hardware, licences and workspace roots; a single host fails."""
        registered: list[str] = []
        with self.scheduler.sessions() as tx:
            for worker_id in dict.fromkeys(worker_ids):
                row = tx.get(WorkerRow, worker_id)
                if row is not None and row.enabled:
                    registered.append(worker_id)
        if len(registered) < 2:
            return IsolationReport(
                workers=registered,
                parallel_execution_eligible=False,
                concurrent_worker_allowance=1,
                incomplete=True,
                reason=(
                    "a second enabled licensed GPU worker is not available on this host; "
                    "concurrency stays 1 and the parallel-execution experiment is incomplete"
                ),
            )
        return IsolationReport(
            workers=registered,
            parallel_execution_eligible=False,
            concurrent_worker_allowance=1,
            incomplete=True,
            reason=(
                "registration alone does not prove isolation or licensing; a verified two-worker "
                "capability and cross-kill experiment is required before concurrency 2"
            ),
        )

    def cursors(self) -> dict[str, Any]:
        """Where each bounded cleanup batch stopped, as JSON a restarted watchdog can restore."""
        manifest = self._manifest_cursor
        return {
            "artifacts": None if self._artifact_cursor is None else str(self._artifact_cursor),
            "manifests": None if manifest is None else [str(manifest[0]), manifest[1]],
            "workspaces": dict(self._workspace_cursors),
        }

    def restore_cursors(self, saved: Any) -> None:
        """Resume from :meth:`cursors`; a malformed entry restarts that rotation from the start."""
        state = saved if isinstance(saved, dict) else {}
        self._artifact_cursor = _uuid_or_none(state.get("artifacts"))
        manifest = state.get("manifests")
        self._manifest_cursor = None
        if isinstance(manifest, list) and len(manifest) == 2 and isinstance(manifest[1], str):
            job_id = _uuid_or_none(manifest[0])
            if job_id is not None:
                self._manifest_cursor = (job_id, manifest[1])
        workspaces = state.get("workspaces")
        self._workspace_cursors = (
            {
                root: name
                for root, name in workspaces.items()
                if isinstance(root, str) and isinstance(name, str)
            }
            if isinstance(workspaces, dict)
            else {}
        )

    def cleanup_raw_evidence(
        self,
        *,
        store: Any = None,
        retention_days: int = 14,
        now: datetime | None = None,
        max_items: int = 100,
    ) -> int:
        """Delete raw artifacts older than the retention window, never an accepted bundle's.

        Returns 0 and deletes nothing when a job write (claim, heartbeat, commit, failure or reap)
        is still open after a second: the batch is deferred to the next call.
        """
        _positive(retention_days, "retention_days")
        _positive(max_items, "max_items")
        moment = now or datetime.now(UTC)
        cutoff = moment - timedelta(days=retention_days)
        deleted = 0
        failed = 0
        with self.scheduler.sessions.begin() as tx:

            def run_store(run_id: UUID) -> Any:
                if store is not None:
                    return store
                from scenelab.paths import var_dir
                from scenelab.storage.artifacts import LocalArtifactStore

                run = tx.get(RunRow, run_id)
                root = (
                    Path(run.artifact_store_root)
                    if run and run.artifact_store_root
                    else var_dir() / "store"
                )
                if not root.is_absolute() or root.drive.startswith("\\\\"):
                    raise SceneLabError("invalid local artifact root", code=ErrorCode.POLICY_DENIED)
                # Opening a LocalArtifactStore creates its directory. Retention must not bring
                # back a removed store: its missing bytes are already absent, just as an
                # individual missing object is tolerated by LocalArtifactStore.delete().
                if not root.exists():
                    return None
                return LocalArtifactStore(root)

            # ``commit_result`` verifies bytes and ``fail_job`` publishes a diagnostic holding only
            # the job's row lock (table mode ROW SHARE), and until that transaction commits the
            # job has no manifest and its lease may already look lapsed. SHARE mode does not
            # conflict with ROW SHARE; EXCLUSIVE, the weakest mode that does, makes retention and
            # every in-flight job write mutually exclusive while plain reads still proceed.
            # Existing live upload leases defer GC entirely, including bytes not yet in a manifest.
            # We never lock RunRow here, avoiding a RunRow -> JobRow lock-order inversion.
            tx.execute(text("SET LOCAL lock_timeout = '1s'"))
            try:
                with tx.begin_nested():
                    tx.execute(text("LOCK TABLE jobs IN EXCLUSIVE MODE"))
            except OperationalError as exc:
                if _sqlstate(exc) != _LOCK_NOT_AVAILABLE:
                    raise
                return 0
            uploading = tx.scalar(
                select(JobRow.id)
                .where(
                    JobRow.status.in_(["LEASED", "RUNNING"]),
                    JobRow.lease_expires_at > moment,
                )
                .limit(1)
            )
            if uploading is not None:
                return 0
            accepted_runs = set(
                tx.scalars(
                    select(RunRow.id).where(
                        (RunRow.status == "ACCEPTED") | RunRow.status.notin_(TERMINAL_RUNS)
                    )
                )
            )
            query = select(ArtifactRow).where(
                ArtifactRow.created_at.is_not(None), ArtifactRow.created_at < cutoff
            )
            if accepted_runs:
                query = query.where(ArtifactRow.run_id.notin_(accepted_runs))
            bounded = query.order_by(ArtifactRow.id).limit(max_items)
            rows = (
                list(tx.scalars(bounded.where(ArtifactRow.id > self._artifact_cursor)))
                if self._artifact_cursor
                else list(tx.scalars(bounded))
            )
            if not rows and self._artifact_cursor is not None:
                rows = list(tx.scalars(bounded))
            self._artifact_cursor = rows[-1].id if rows else None
            for row in rows:
                try:
                    shared = tx.scalar(
                        select(ArtifactRow.id)
                        .where(ArtifactRow.storage_key == row.storage_key, ArtifactRow.id != row.id)
                        .limit(1)
                    )
                    if shared is None and not _protected_manifest_key(tx, row.storage_key, cutoff):
                        selected_store = run_store(row.run_id)
                        if selected_store is not None:
                            selected_store.delete(row.storage_key)
                except Exception:
                    failed += 1
                    continue
                tx.delete(row)
                deleted += 1
            # Committed and diagnostic jobs are the production evidence registry; ArtifactRow
            # is optional legacy metadata. Preserve the manifests while expiring their bytes.
            remaining = max_items - len(rows)
            if remaining:
                artifacts = (
                    func.jsonb_array_elements(_job_artifacts())
                    .table_valued(column("value", JSONB))
                    .alias("manifest_artifacts")
                )
                key = artifacts.c.value["storage_key"].astext
                created = cast(artifacts.c.value["created_at"].astext, DateTime(timezone=True))
                manifest_query = (
                    select(JobRow.id, JobRow.run_id, key.label("storage_key"))
                    .join(RunRow, RunRow.id == JobRow.run_id)
                    .join(artifacts, true())
                    .where(RunRow.status.in_(TERMINAL_RUNS - {"ACCEPTED"}), created < cutoff)
                    .order_by(JobRow.id, key)
                    .limit(remaining)
                )
                current = manifest_query
                if self._manifest_cursor:
                    cursor_id, cursor_key = self._manifest_cursor
                    current = current.where(
                        or_(JobRow.id > cursor_id, and_(JobRow.id == cursor_id, key > cursor_key))
                    )
                references = list(tx.execute(current))
                if not references and self._manifest_cursor:
                    references = list(tx.execute(manifest_query))
                self._manifest_cursor = (
                    (references[-1].id, references[-1].storage_key) if references else None
                )
                for reference in references:
                    try:
                        indexed = tx.scalar(
                            select(ArtifactRow.id)
                            .where(ArtifactRow.storage_key == reference.storage_key)
                            .limit(1)
                        )
                        if indexed is not None or _protected_manifest_key(
                            tx, reference.storage_key, cutoff
                        ):
                            continue
                        selected_store = run_store(reference.run_id)
                        if selected_store is not None and selected_store.exists(
                            reference.storage_key
                        ):
                            selected_store.delete(reference.storage_key)
                            deleted += 1
                    except Exception:
                        failed += 1
        if failed:
            raise SceneLabError(
                "raw evidence cleanup could not delete some artifacts",
                code=ErrorCode.ARTIFACT_STORE_UNAVAILABLE,
            )
        return deleted

    def cleanup_workspaces(
        self,
        *,
        workspaces_root: Path,
        retention_hours: int = 24,
        now: datetime | None = None,
        diagnostics_root: Path | None = None,
        max_items: int = 100,
    ) -> CleanupReport:
        """Remove abandoned Unity job workspaces (plan T17).

        Only explicitly owned workspaces with stopped owners and inactive jobs are eligible.
        Archive every file before deletion; unknown/partial workspaces are retained. Directory
        mtime alone is never ownership or lifecycle evidence.
        """
        _positive(retention_hours, "retention_hours")
        _positive(max_items, "max_items")
        moment = now or datetime.now(UTC)
        cutoff = moment - timedelta(hours=retention_hours)
        removed: list[str] = []
        retained: list[str] = []
        failed: list[str] = []
        removed_bytes = 0
        scanned = 0
        if not workspaces_root.is_dir() or _reparse_ancestor(workspaces_root):
            pass
        else:
            resolved_root = workspaces_root.resolve()
            entries = sorted(workspaces_root.iterdir())
            root_key = str(resolved_root)
            cursor = self._workspace_cursors.get(root_key)
            remaining = [entry for entry in entries if cursor is None or entry.name > cursor]
            selected = (remaining or entries)[:max_items]
            if selected:
                self._workspace_cursors[root_key] = selected[-1].name
            for entry in selected:
                try:
                    resolved = entry.resolve()
                except OSError:
                    continue
                if not entry.is_dir():
                    continue
                scanned += 1
                if resolved.parent != resolved_root or _reparse_ancestor(entry):
                    retained.append(entry.name)
                    continue
                try:
                    marker = entry / ".scenelab-workspace.json"
                    metadata = json.loads(marker.read_text(encoding="utf-8"))
                    last_write = datetime.fromisoformat(metadata["updated_at"])
                    valid = (
                        re.fullmatch(r"[0-9a-f]{8}", entry.name) is not None
                        and metadata.get("schema_version") == "1.0"
                        and metadata.get("owner") == "scenelab"
                        and metadata.get("workspace_id") == entry.name
                        and last_write.tzinfo is not None
                    )
                    if not valid or not self._workspace_inactive(metadata):
                        retained.append(entry.name)
                        continue
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    retained.append(entry.name)
                    continue
                if last_write > cutoff:
                    retained.append(entry.name)
                    continue
                try:
                    destination = diagnostics_root or (
                        workspaces_root.parent / "diagnostics" / "workspaces"
                    )
                    if _reparse_ancestor(destination) or destination.resolve().is_relative_to(
                        resolved_root
                    ):
                        raise OSError("diagnostic root must be separate and not a reparse path")
                    # Refuse nested junctions/symlinks instead of copying or traversing them.
                    files = _workspace_files(entry)
                    destination.mkdir(parents=True, exist_ok=True)
                    archive = destination / f"{entry.name}-{os.urandom(8).hex()}.zip"
                    partial = archive.with_suffix(".partial")
                    size = sum(path.stat().st_size for path in files)
                    with zipfile.ZipFile(partial, "x", compression=zipfile.ZIP_STORED) as backup:
                        for path in files:
                            backup.write(path, path.relative_to(entry).as_posix())
                    partial.replace(archive)
                    # Revalidate the marker immediately before deleting; a new owner wins.
                    if json.loads(marker.read_text(encoding="utf-8")) != metadata:
                        raise OSError("workspace lifecycle changed during archive")
                    shutil.rmtree(entry)
                except (OSError, ValueError, zipfile.BadZipFile):
                    failed.append(entry.name)
                    continue
                removed.append(entry.name)
                removed_bytes += size
        return CleanupReport(
            root=str(workspaces_root),
            retention_hours=retention_hours,
            scanned=scanned,
            removed=removed,
            retained=retained,
            failed=failed,
            removed_bytes=removed_bytes,
        )

    def _workspace_inactive(self, metadata: dict[str, Any]) -> bool:
        state = metadata.get("state")
        if state not in {"active", "finished"}:
            return False
        if state == "active":
            pid = metadata.get("pid")
            if type(pid) is not int or pid <= 0 or _pid_alive(pid):
                return False
        job_id = metadata.get("job_id")
        if job_id is not None:
            if self.engine is None:
                return False
            try:
                with self.scheduler.sessions() as tx:
                    job = tx.get(JobRow, UUID(job_id))
                    return job is not None and job.status in {
                        "SUCCEEDED",
                        "FAILED",
                        "TIMED_OUT",
                        "CANCELLED",
                    }
            except Exception:
                return False
        # An unassociated active/crashed capture has no durable lifecycle proof.
        return state == "finished"


def _positive(value: int, name: str) -> None:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def _uuid_or_none(value: Any) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None


_LOCK_NOT_AVAILABLE = "55P03"


def _sqlstate(error: OperationalError) -> str | None:
    driver_error = error.orig
    return getattr(driver_error, "sqlstate", None) or getattr(driver_error, "pgcode", None)


def _protected_manifest_key(tx: Any, key: str, cutoff: datetime) -> bool:
    finished = cast(JobRow.manifest_json["finished_at"].astext, DateTime(timezone=True))
    artifacts = (
        func.jsonb_array_elements(_job_artifacts())
        .table_valued(column("value", JSONB))
        .alias("protected_artifacts")
    )
    created = cast(artifacts.c.value["created_at"].astext, DateTime(timezone=True))
    return (
        tx.scalar(
            select(JobRow.id)
            .select_from(JobRow)
            .join(RunRow, RunRow.id == JobRow.run_id)
            .join(artifacts, true())
            .where(
                artifacts.c.value["storage_key"].astext == key,
                or_(
                    RunRow.status == "ACCEPTED",
                    RunRow.status.notin_(TERMINAL_RUNS),
                    created >= cutoff,
                    created.is_(None),
                    and_(
                        JobRow.manifest_json["artifacts"].contains([{"storage_key": key}]),
                        or_(finished >= cutoff, finished.is_(None)),
                    ),
                ),
            )
            .limit(1)
        )
        is not None
    )


def _job_artifacts() -> Any:
    """Both successful evidence and failed attempts register retention references."""
    empty = text("'[]'::jsonb")
    return (
        func.coalesce(JobRow.manifest_json["artifacts"], empty)
        .op("||")(func.coalesce(JobRow.error_json["logs"], empty))
        .op("||")(func.coalesce(JobRow.error_json["test_xml_refs"], empty))
    )


def _reparse_ancestor(path: Path) -> bool:
    for entry in (path, *path.parents):
        try:
            info = entry.lstat()
        except FileNotFoundError:
            continue
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return True
    return False


def _workspace_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for parent, directories, names in os.walk(root, followlinks=False, onerror=_walk_error):
        for name in (*directories, *names):
            path = Path(parent) / name
            if _reparse_ancestor(path):
                raise OSError("workspace contains a reparse path")
            if path.is_file():
                files.append(path)
    return files


def _walk_error(error: OSError) -> None:
    raise error


def _pid_alive(pid: int) -> bool:
    """Query only; denied/unknown liveness retains work instead of guessing it is dead."""
    if pid <= 0:
        return True
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        if pid > 0xFFFFFFFF:
            return True
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            # ERROR_INVALID_PARAMETER means the process no longer exists; access denied and
            # every other unexpected error are uncertain, so retain the workspace.
            return ctypes.get_last_error() != 87
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True
