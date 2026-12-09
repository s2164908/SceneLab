"""``scenelab export-bundle`` and ``scenelab verify-bundle``: the reproducible final bundle (plan T16)."""

from __future__ import annotations

import argparse
import os
import tempfile
import uuid
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure_export(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--run-id", type=uuid.UUID, required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new or empty directory")
    parser.add_argument("--database-url", default=None)
    parser.add_argument(
        "--store",
        type=Path,
        default=None,
        help="artifact store root (default: the one the run recorded, else var/store)",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        action="append",
        default=[],
        help="import raw evidence files from this directory (repeatable); use it for a run whose "
        "evidence only lives in per-job workspaces",
    )
    parser.add_argument("--no-evidence", action="store_true", help="export without raw evidence")


def _export(args: argparse.Namespace) -> int:
    from scenelab.commands.wiring import run_artifact_store
    from scenelab.contracts.errors import SceneLabError
    from scenelab.orchestration.bundle import export_bundle, import_directory_into_store
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader
    from scenelab.storage.database import create_database_engine

    url = args.database_url or os.environ.get("DATABASE_URL")
    if not url:
        emit({"error": "DATABASE_URL is required (or pass --database-url)"})
        return EXIT_INVALID
    engine = create_database_engine(url)
    try:
        with tempfile.TemporaryDirectory(prefix="scenelab-evidence-") as scratch:
            source = None  # the store read, when the evidence is not imported for this export
            if args.evidence_dir:
                store = LocalArtifactStore(Path(scratch))
                imported = sum(import_directory_into_store(d, store) for d in args.evidence_dir)
                emit({"imported_evidence_files": imported})
            else:
                store = run_artifact_store(engine, args.run_id, args.store)
                source = str(store.root)
            try:
                bundle = export_bundle(
                    engine,
                    args.run_id,
                    args.out,
                    reader=StoreReader(store),
                    include_evidence=not args.no_evidence,
                )
            except SceneLabError as exc:
                emit({"error": f"{exc.code}: {exc.message}", "store": source})
                return EXIT_FAILURE
    finally:
        engine.dispose()
    emit(
        {
            "out": str(args.out),
            "run_id": bundle["run_id"],
            "status": bundle["status"],
            "accepted": bundle["accepted"],
            "simulated": bundle["simulated"],
            "v_calibrated": bundle["v_calibrated"],
            "files": len(bundle["files"]),
            "evidence_files": len(bundle["evidence"]),
            "evidence_missing": bundle["evidence_missing"],
            "bundle_sha256": bundle["bundle_sha256"],
            "store": source,
        }
    )
    return EXIT_OK


def _configure_verify(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dir", type=Path, required=True, help="bundle directory")
    parser.add_argument(
        "--allow-missing-evidence",
        action="store_true",
        help="do not fail an accepted bundle that was exported without its raw evidence",
    )
    parser.add_argument(
        "--allow-simulated",
        action="store_true",
        help="accept simulated evidence (offline mechanism demos only; never a release)",
    )


def _verify(args: argparse.Namespace) -> int:
    from scenelab.orchestration.bundle import verify_bundle

    if not (args.dir / "bundle.json").exists():
        emit({"error": f"{args.dir} has no bundle.json"})
        return EXIT_INVALID
    result = verify_bundle(
        args.dir,
        require_evidence=not args.allow_missing_evidence,
        allow_simulated=args.allow_simulated,
    )
    emit(result.as_dict())
    return EXIT_OK if result.ok else EXIT_FAILURE


register(
    Command(
        "export-bundle",
        "Write a run's reproducible bundle: winner spec, graph, jobs, manifests, critiques, usage, "
        "locks and raw evidence (T16).",
        _configure_export,
        _export,
    )
)
register(
    Command(
        "verify-bundle",
        "Recheck a bundle offline: file hashes, replay identity and, with raw evidence, the hard "
        "gates recomputed from the bytes (T16).",
        _configure_verify,
        _verify,
    )
)


def _configure_summary(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dir", type=Path, required=True, help="bundle directory")
    parser.add_argument("--out", type=Path, default=None, help="also write the summary here")


def _summary(args: argparse.Namespace) -> int:
    import json

    from scenelab.orchestration.bundle import summarize_bundle, verify_bundle

    if not (args.dir / "bundle.json").exists():
        emit({"error": f"{args.dir} has no bundle.json"})
        return EXIT_INVALID
    verification = verify_bundle(args.dir, require_evidence=False, allow_simulated=True)
    payload = {**summarize_bundle(args.dir), "bundle_verified": verification.ok}
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )
    emit(payload)
    return EXIT_OK


register(
    Command(
        "bundle-summary",
        "Summarise a bundle from its own files: candidates, jobs, visual-gate numbers, spend (T16).",
        _configure_summary,
        _summary,
    )
)
