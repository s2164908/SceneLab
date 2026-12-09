"""``scenelab mirror``: the nightly evidence mirror to ``/data`` and its restore test (S3-B11)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register

DEFAULT_DEST = Path("/data/scenelab-mirror")
DEFAULT_SYSTEM_DEST = Path("~/.local/state/scenelab/small-sets")


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("action", choices=("run", "restore-test", "small-set-restore-test"))
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="the mirror root on /data")
    parser.add_argument(
        "--source",
        action="append",
        default=[],
        help="NAME=PATH, repeatable: mirror PATH into <dest>/NAME (run)",
    )
    parser.add_argument(
        "--small-set",
        action="append",
        default=[],
        help="NAME=PATH, repeatable (run): copy the small set of the evidence directory PATH (its "
        "ledger and summaries, the per-job json, csv and xml records, a hash list of every workspace "
        "file) to the mirror and to --system-dest, by path and by hash, never reading it for meaning",
    )
    parser.add_argument(
        "--system-dest",
        type=Path,
        default=DEFAULT_SYSTEM_DEST,
        help="the second copy of each small set: a directory on the system disk, another device "
        "from the evidence (default ~/.local/state/scenelab/small-sets)",
    )
    parser.add_argument("--name", default=None, help="small-set-restore-test: the small set's name")
    parser.add_argument(
        "--postgres", action="store_true", help="also pg_dump the run database (DATABASE_URL)"
    )
    parser.add_argument("--keep-dumps", type=int, default=14)
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--bundle", type=Path, default=None, help="restore-test: a bundle directory in the mirror"
    )
    parser.add_argument(
        "--restore-root",
        type=Path,
        default=None,
        help="restore-test: where to restore (default <dest>/../scenelab-restore)",
    )


def _verify(path: Path) -> tuple[int, dict[str, Any]]:
    from scenelab.orchestration.bundle import verify_bundle

    result = verify_bundle(path, require_evidence=True, allow_simulated=False)
    summary = result.as_dict()
    keep = ("ok", "problems", "run_id", "seeds", "evidence_checked", "v_calibrated", "simulated")
    return (0 if result.ok else 1), {k: summary.get(k) for k in keep}


def _run(args: argparse.Namespace) -> int:
    from scenelab.ops import smallset
    from scenelab.ops.mirror import (
        MirrorOptions,
        find_bundles,
        mirror_run,
        parse_sources,
        restore_test,
    )

    system_dest = args.system_dest.expanduser()
    if args.action == "small-set-restore-test":
        if not args.name:
            emit({"error": "small-set-restore-test needs --name"})
            return EXIT_INVALID
        options = smallset.SmallSetOptions(dest=args.dest, system_dest=system_dest, roots={})
        root = args.restore_root or args.dest.parent / "scenelab-restore"
        small_record = smallset.restore_test(options, args.name, root)
        emit(small_record)
        return EXIT_OK if small_record["ok"] else EXIT_FAILURE
    if args.action == "run":
        try:
            sources = parse_sources(args.source)
            small_sets = smallset.parse_small_sets(args.small_set)
        except ValueError as exc:
            emit({"error": str(exc)})
            return EXIT_INVALID
        if not sources and not small_sets:
            emit({"error": "name at least one --source NAME=PATH or --small-set NAME=PATH"})
            return EXIT_INVALID
        url = (args.database_url or os.environ.get("DATABASE_URL")) if args.postgres else None
        if args.postgres and not url:
            emit({"error": "--postgres needs DATABASE_URL (or --database-url)"})
            return EXIT_INVALID
        record: dict[str, Any] = {"ok": True}
        if sources or url:
            record = mirror_run(
                MirrorOptions(
                    dest=args.dest, sources=sources, postgres_url=url, keep_dumps=args.keep_dumps
                )
            )
        if small_sets:
            small = smallset.small_set_run(
                smallset.SmallSetOptions(dest=args.dest, system_dest=system_dest, roots=small_sets)
            )
            record["small_sets"] = small["sets"]
            record["ok"] = bool(record["ok"]) and small["ok"]
        emit(record)
        return EXIT_OK if record["ok"] else EXIT_FAILURE
    bundles = [args.bundle] if args.bundle is not None else find_bundles(args.dest)
    if not bundles:
        emit({"error": f"no bundle under {args.dest}"})
        return EXIT_INVALID
    root = args.restore_root or args.dest.parent / "scenelab-restore"
    try:
        record = restore_test(args.dest, bundles[0], root, _verify)
    except ValueError as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    emit(record)
    return EXIT_OK if record["ok"] else EXIT_FAILURE


register(
    Command(
        "mirror",
        "Mirror the worker's evidence to /data nightly, or restore and verify one bundle (S3-B11).",
        _configure,
        _run,
    )
)
