"""Explicit standalone recovery/retention service; no API instance starts cleanup implicitly."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from time import sleep
from typing import Any
from uuid import UUID, uuid4

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.orchestration.scheduler import Scheduler
from scenelab.orchestration.watchdog import Watchdog, WatchdogConfig
from scenelab.paths import var_dir
from scenelab.storage.artifacts import LocalArtifactStore
from scenelab.storage.database import create_database_engine


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--redis-url", default=None, help="optional Redis hint transport (or REDIS_URL)"
    )
    parser.add_argument("--once", action="store_true", help="emit one bounded cycle and exit")
    parser.add_argument(
        "--retry-callback",
        type=UUID,
        metavar="RUN_ID",
        help="retry the run's registered terminal callback once, outside result finalization, and exit",
    )
    parser.add_argument("--interval-seconds", type=float, default=60.0)
    parser.add_argument("--max-runs", type=int, default=100)
    parser.add_argument("--max-workspaces", type=int, default=100)
    parser.add_argument("--max-artifacts", type=int, default=100)
    parser.add_argument("--retention-days", type=int, default=14)
    parser.add_argument("--retention-hours", type=int, default=24)
    parser.add_argument("--workspaces", type=Path, default=None)
    parser.add_argument("--store", type=Path, default=None)
    parser.add_argument("--diagnostics", type=Path, default=None)
    parser.add_argument(
        "--state",
        type=Path,
        default=None,
        help="batch positions kept between invocations "
        "(default: SCENELAB_VAR_DIR/watchdog-state.json)",
    )


def _run(args: argparse.Namespace) -> int:
    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    try:
        config = WatchdogConfig(
            interval_seconds=args.interval_seconds,
            max_runs=args.max_runs,
            max_workspaces=args.max_workspaces,
            max_artifacts=args.max_artifacts,
            retention_days=args.retention_days,
            retention_hours=args.retention_hours,
        )
    except ValueError as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    engine = None
    redis_client: Any = None
    try:
        engine = create_database_engine(url)
        if args.retry_callback is not None:
            from scenelab.orchestration.replay import ReplayCoordinator
            from scenelab.storage.artifacts import InMemoryArtifactStore

            receipt = ReplayCoordinator(
                engine, store=InMemoryArtifactStore()
            ).retry_terminal_callback(args.retry_callback)
            emit(receipt)
            return EXIT_OK if receipt.status == "delivered" else EXIT_FAILURE
        redis_url = args.redis_url or os.environ.get("REDIS_URL")
        if redis_url:
            import redis as redis_module

            redis_client = redis_module.Redis.from_url(
                redis_url, decode_responses=True, socket_connect_timeout=5, socket_timeout=5
            )
        manager = RecoveryManager(
            engine,
            scheduler=Scheduler(engine, owner_id=f"watchdog-{uuid4().hex}", redis=redis_client),
        )
        watchdog = Watchdog(
            manager,
            store=LocalArtifactStore(args.store) if args.store is not None else None,
            workspaces_root=args.workspaces or var_dir() / "ws",
            diagnostics_root=args.diagnostics or var_dir() / "diagnostics" / "workspaces",
            config=config,
            state_path=args.state or var_dir() / "watchdog-state.json",
        )
        while True:
            result = watchdog.cycle()
            emit(result.as_dict())
            if args.once:
                return EXIT_FAILURE if result.errors else EXIT_OK
            sleep(config.interval_seconds)
    except KeyboardInterrupt:
        emit({"stopped": True})
        return EXIT_OK
    except Exception:
        emit({"errors": [{"scope": "watchdog", "code": "INTERNAL_ERROR"}]})
        return EXIT_FAILURE
    finally:
        if redis_client is not None:
            try:
                redis_client.close()
            except Exception:
                emit({"errors": [{"scope": "redis_close", "code": "INTERNAL_ERROR"}]})
        if engine is not None:
            engine.dispose()


register(
    Command(
        "watchdog",
        "Run bounded recovery, abandoned-workspace cleanup and raw evidence retention (T17).",
        _configure,
        _run,
    )
)
