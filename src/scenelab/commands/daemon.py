"""``scenelab daemon`` and ``scenelab integrity-report``: the unattended worker (stage 3 S3-B06).

``scenelab daemon run`` is what the ``scenelab-campaign`` user service runs: it recovers interrupted
chunks, then runs ``scenelab benchmark`` campaigns in chunks under the worker lock until stopped.
``scenelab daemon status`` reads its journal; ``scenelab daemon recover`` runs the boot recovery alone.
``scenelab integrity-report`` writes the daily integrity report and morning summary
(``scenelab.ops.integrity``).
"""

from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure_daemon(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("action", choices=("run", "status", "recover"))
    parser.add_argument(
        "--root", type=Path, default=None, help="daemon directory (default <state>/daemon)"
    )
    parser.add_argument("--once", action="store_true", help="run at most one chunk, then stop")
    parser.add_argument("--poll-seconds", type=float, default=60.0)
    parser.add_argument("--lock-timeout-seconds", type=float, default=3600.0)
    parser.add_argument("--stop-grace-seconds", type=float, default=600.0)
    parser.add_argument("--database-url", default=None, help="for boot recovery (default env)")


def make_daemon(args: argparse.Namespace, root: Path) -> Any:
    """The daemon ``scenelab daemon run`` and ``recover`` use; ``run`` also checks the display first."""
    import os

    from scenelab.ops.daemon import Daemon, database_orphans, probe_display

    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    return Daemon(
        root=root,
        uv=uv,
        poll_s=args.poll_seconds,
        lock_timeout_s=args.lock_timeout_seconds,
        stop_grace_s=args.stop_grace_seconds,
        orphans=database_orphans(args.database_url or os.environ.get("DATABASE_URL")),
        display_probe=probe_display if args.action == "run" else None,
    )


def _daemon(args: argparse.Namespace) -> int:
    from scenelab.ops.daemon import daemon_dir, install_signal_handlers
    from scenelab.ops.daemon import status as daemon_status

    root = args.root or daemon_dir()
    if args.action == "status":
        emit(daemon_status(root))
        return EXIT_OK
    daemon = make_daemon(args, root)
    if args.action == "recover":
        emit(daemon.recover_at_boot())
        return EXIT_OK
    install_signal_handlers(daemon)
    chunks = daemon.run(once=args.once)
    emit({"chunks": chunks, "stopped": daemon.stopping, "journal": str(daemon.journal.path)})
    return EXIT_OK


def _configure_report(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", type=Path, default=None, help="daemon directory")
    parser.add_argument("--out-dir", type=Path, default=None, help="default <root>/integrity")
    parser.add_argument("--since", default=None, help="ISO time (default: 24 h before --until)")
    parser.add_argument("--until", default=None, help="ISO time (default: now)")
    parser.add_argument("--display", default=":2")
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument(
        "--no-worker-checks",
        action="store_true",
        help="skip the runtime-lock and orphan checks (they take the worker lock)",
    )
    parser.add_argument("--thermal-log", type=Path, default=None, help="default <root>/thermal.csv")
    parser.add_argument(
        "--verify-evidence", action="store_true", help="re-hash each job's evidence"
    )
    parser.add_argument("--database-url", default=None)


def _report(args: argparse.Namespace) -> int:
    import os

    from scenelab.ops.daemon import Daemon, daemon_dir
    from scenelab.ops.integrity import IntegrityOptions, build_integrity_report, write_reports

    root = args.root or daemon_dir()
    try:
        until = datetime.fromisoformat(args.until) if args.until else datetime.now().astimezone()
        since = datetime.fromisoformat(args.since) if args.since else None
    except ValueError as exc:
        emit({"error": f"--since/--until: {exc}"})
        return EXIT_INVALID
    if until.tzinfo is None:
        until = until.astimezone()
    if since is None:
        from scenelab.ops.integrity import default_window

        since, until = default_window(until)
    elif since.tzinfo is None:
        since = since.astimezone()
    vnc = sorted((Path.home() / ".config" / "tigervnc").glob(f"*{args.display}.log"))
    options = IntegrityOptions(
        since=since,
        until=until,
        display=args.display,
        thermal_log=args.thermal_log or root / "thermal.csv",
        runtime_lock=args.runtime_lock,
        check_worker=not args.no_worker_checks,
        database_url=args.database_url or os.environ.get("DATABASE_URL"),
        verify_evidence=args.verify_evidence,
        vnc_log=vnc[0] if vnc else None,
    )
    report = build_integrity_report(options, Daemon(root=root))
    json_path, md_path = write_reports(report, args.out_dir or root / "integrity")
    emit({"report": str(json_path), "summary": str(md_path), "criteria": report["criteria"]})
    return EXIT_OK if report["all_pass"] else EXIT_FAILURE


register(
    Command(
        "daemon",
        "Run, inspect or recover the unattended campaign daemon (S3-B06).",
        _configure_daemon,
        _daemon,
    )
)
register(
    Command(
        "integrity-report",
        "Write the pooled, outcome-blind daily integrity report and morning summary (S3-B06).",
        _configure_report,
        _report,
    )
)
