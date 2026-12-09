"""``scenelab recover-run``: re-drive one run from PostgreSQL after a restart (plan T17)."""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--run-id", type=UUID, required=True)
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--redis-url", default=None, help="optional hint transport target")
    parser.add_argument("--out", type=Path, default=None, help="write the summary JSON here")


def _job_snapshots(engine: Any, run_id: UUID) -> list[dict[str, Any]]:
    """The run's jobs as PostgreSQL holds them, so the report records what recovery found and left."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from scenelab.storage.models import JobRow

    with Session(engine) as session:
        rows = session.scalars(
            select(JobRow).where(JobRow.run_id == run_id).order_by(JobRow.created_at, JobRow.id)
        )
        return [
            {
                "job_id": str(row.id),
                "kind": row.kind,
                "seed": row.seed,
                "status": row.status,
                "attempt": row.attempt,
                "fencing_token": row.fencing_token,
                "lease_owner": row.lease_owner,
                "lease_expires_at": (
                    None if row.lease_expires_at is None else row.lease_expires_at.isoformat()
                ),
                "error_code": row.error_code,
                "manifest_sha256": row.manifest_sha256,
            }
            for row in rows
        ]


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.errors import SceneLabError
    from scenelab.orchestration.recovery import RecoveryManager
    from scenelab.orchestration.scheduler import Scheduler
    from scenelab.storage.database import create_database_engine

    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    redis_url = args.redis_url or os.environ.get("REDIS_URL")
    redis = None
    engine = None
    summary = None
    jobs_before: list[dict[str, Any]] = []
    jobs_after: list[dict[str, Any]] | None = None
    snapshot_error: str | None = None
    cleanup_failed = False
    try:
        engine = create_database_engine(url)
        if redis_url:
            import redis as redis_module

            redis = redis_module.Redis.from_url(
                redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5
            )
        manager = RecoveryManager(
            engine,
            scheduler=Scheduler(engine, redis=redis, owner_id=f"recover-run-{uuid4().hex}")
            if redis is not None
            else None,
        )
        run_id = UUID(str(args.run_id))
        jobs_before = _job_snapshots(engine, run_id)
        # The pass releases the run's scheduler lease itself, and fails if it cannot.
        summary = manager.recover_run(run_id)
        try:
            jobs_after = _job_snapshots(engine, run_id)
        except Exception as exc:
            # The pass has committed: report it, but say that its after-state could not be read
            # instead of recording an empty job list as the worker-loss evidence.
            logging.getLogger("scenelab.recover_run").debug("snapshot failed", exc_info=True)
            snapshot_error = str(exc.code) if isinstance(exc, SceneLabError) else "INTERNAL_ERROR"
    except Exception as exc:
        logging.getLogger("scenelab.recover_run").debug("recovery failed", exc_info=True)
        emit({"error": str(exc.code) if isinstance(exc, SceneLabError) else "INTERNAL_ERROR"})
    finally:
        if redis is not None:
            try:
                redis.close()
            except Exception:
                cleanup_failed = True
                emit({"error": "INTERNAL_ERROR"})
        if engine is not None:
            try:
                engine.dispose()
            except Exception:
                cleanup_failed = True
                emit({"error": "INTERNAL_ERROR"})
    if summary is None or cleanup_failed:
        return EXIT_FAILURE
    payload = {
        "schema_version": "1.0",
        "run_id": str(summary.run_id),
        "status": summary.status,
        "terminal": summary.terminal,
        "events_applied": summary.events_applied,
        "jobs_reaped": summary.jobs_reaped,
        "jobs_reconciled": summary.jobs_reconciled,
        "invocations_recovered": summary.invocations_recovered,
        "hints_published": summary.hints_published,
        "jobs_before": jobs_before,
        "jobs_after": jobs_after,
    }
    if snapshot_error is not None:
        payload["jobs_after_error"] = snapshot_error
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
        )
    emit(payload)
    return EXIT_OK if snapshot_error is None else EXIT_FAILURE


register(
    Command(
        "recover-run",
        "Re-drive a run from PostgreSQL after a restart: re-lease, reap expired jobs, recover "
        "SENT invocations and rebuild hints (T17).",
        _configure,
        _run,
    )
)
