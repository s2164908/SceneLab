"""``scenelab verify-result``: verify a run's three-seed replay bundle (plan T16)."""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import uuid
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--run-id", type=uuid.UUID, required=True)
    parser.add_argument("--require-replay-seeds", default="11,22,33")
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--store",
        type=Path,
        default=None,
        help="artifact store root (default: the one the run recorded, else var/store)",
    )
    parser.add_argument("--out", type=Path, default=None)


def _run(args: argparse.Namespace) -> int:
    from scenelab.commands.wiring import run_artifact_store
    from scenelab.orchestration.replay import ReplayCoordinator
    from scenelab.storage.database import create_database_engine

    try:
        seeds = [int(value) for value in args.require_replay_seeds.split(",") if value.strip()]
    except ValueError:
        emit({"error": "--require-replay-seeds must be a comma-separated list of integers"})
        return EXIT_INVALID
    if not seeds:
        emit({"error": "--require-replay-seeds must not be empty"})
        return EXIT_INVALID
    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    engine = create_database_engine(url)
    store = None
    try:
        store = run_artifact_store(engine, args.run_id, args.store)
        coordinator = ReplayCoordinator(engine, store=store)
        verification = coordinator.verify_result(args.run_id, seeds)
    except Exception as exc:
        emit(
            {
                "error": f"{type(exc).__name__}: {exc}",
                "store": str(store.root) if store is not None else None,
            }
        )
        return EXIT_FAILURE
    finally:
        engine.dispose()
    payload = dataclasses.asdict(verification)
    payload["required_seeds"] = seeds
    payload["store"] = str(store.root)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n",
            newline="\n",
            encoding="utf-8",
        )
    emit(payload)
    return EXIT_OK if verification.accepted and not verification.failures else EXIT_FAILURE


register(
    Command(
        "verify-result",
        "Verify the three-seed H+V replay bundle of a run (T16).",
        _configure,
        _run,
    )
)
