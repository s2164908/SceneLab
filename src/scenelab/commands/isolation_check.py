"""``scenelab isolation-check``: record worker capability and isolation state (plan T17)."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--workers",
        default="unity-01",
        help="comma-separated worker ids to check (default: unity-01)",
    )
    parser.add_argument("--out", type=Path, default=Path("artifacts/isolation"))
    parser.add_argument("--database-url", default=None)


def _run(args: argparse.Namespace) -> int:
    from scenelab.orchestration.recovery import RecoveryManager
    from scenelab.storage.database import create_database_engine

    workers = [name.strip() for name in args.workers.split(",") if name.strip()]
    if not workers:
        emit({"error": "--workers must be a comma-separated list of worker ids"})
        return EXIT_INVALID
    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    engine = create_database_engine(url)
    try:
        manager = RecoveryManager(engine)
        report = manager.check_worker_isolation(workers)
        capabilities: list[dict[str, object]] = []
        for worker_id in workers:
            try:
                record = manager.worker_capabilities(worker_id)
            except Exception as exc:
                capabilities.append(
                    {
                        "schema_version": "1.0",
                        "worker_id": worker_id,
                        "enabled": False,
                        "hardware_profile": {},
                        "concurrent_worker_allowance": 0,
                        "notes": [f"not registered: {type(exc).__name__}"],
                    }
                )
                continue
            capabilities.append(record.model_dump(mode="json"))
    except Exception as exc:
        emit({"error": f"{type(exc).__name__}: {exc}"})
        return EXIT_FAILURE
    finally:
        engine.dispose()
    payload = {
        "schema_version": "1.0",
        "check_id": uuid.uuid4().hex[:16],
        "requested_workers": workers,
        "isolation": report.model_dump(mode="json"),
        "worker_capabilities": capabilities,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "isolation-report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n", encoding="utf-8"
    )
    emit(payload)
    return EXIT_OK


register(
    Command(
        "isolation-check",
        "Record worker capability and isolation state; the two-worker experiment is reported "
        "incomplete on a single host (T17).",
        _configure,
        _run,
    )
)
