"""``scenelab verify-evidence``: manifest an existing capture and verify it independently (T05)."""

from __future__ import annotations

import argparse
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--dir", type=Path, required=True, help="capture directory to verify")
    parser.add_argument("--spec", type=Path, default=Path("fixtures/scenes/pipe20.json"))
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--store", type=Path, default=None, help="artifact store root")
    parser.add_argument("--force", action="store_true", help="overwrite manifest/gate reports")


def _run(args: argparse.Namespace) -> int:
    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
    from scenelab.contracts.scene import validate_scene
    from scenelab.evidence.manifest import build_manifest, hardware_profile
    from scenelab.evidence.metrics import calculate_metrics
    from scenelab.evidence.verify import evaluate_hard_gates, verify_manifest
    from scenelab.paths import var_dir
    from scenelab.storage.artifacts import LocalArtifactStore, StoreReader
    from scenelab.workers.runtime import load_runtime_lock

    capture = args.dir.resolve()
    if not (capture / "frames" / "frames.json").is_file():
        emit({"error": f"{capture} does not look like a capture directory"})
        return EXIT_INVALID
    manifest_path = capture / "manifest.json"
    gates_path = capture / "hard_gates.json"
    metrics_path = capture / "numeric_metrics.json"
    if not args.force and (manifest_path.exists() or gates_path.exists() or metrics_path.exists()):
        emit(
            {
                "error": "manifest.json, hard_gates.json or numeric_metrics.json already exists; "
                "pass --force to replace"
            }
        )
        return EXIT_INVALID
    try:
        lock = load_runtime_lock(args.runtime_lock)
        spec = validate_scene(json.loads(args.spec.read_text(encoding="utf-8")))
        episode = make_episode_inputs(spec, EPISODE_V1, args.seed)
    except (OSError, ValueError) as exc:
        emit({"error": f"invalid lock/spec: {exc}"})
        return EXIT_INVALID
    graphics_api: str = lock.graphics_api or "unknown"
    probe = Path("artifacts/runtime-lock/probe.json")
    if lock.graphics_api is None and probe.is_file():
        try:
            report = json.loads(probe.read_text(encoding="utf-8"))
            graphics_api = str(report.get("capture", {}).get("graphics_device_type", "unknown"))
        except (OSError, ValueError):
            graphics_api = "unknown"
    store_root = args.store or (var_dir() / "store")
    store = LocalArtifactStore(store_root)
    job = ExecutionJob(
        job_id=uuid.uuid5(uuid.NAMESPACE_URL, f"verify:{capture.as_posix()}"),
        run_id=uuid.uuid5(uuid.NAMESPACE_URL, f"run:{capture.as_posix()}"),
        candidate_id=uuid.uuid5(uuid.NAMESPACE_URL, f"candidate:{capture.as_posix()}"),
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=args.seed,
        attempt=1,
        status=JobStatus.SUCCEEDED,
        lease_owner="verify-evidence",
        fencing_token=1,
    )
    now = datetime.now(UTC)
    manifest = build_manifest(
        capture,
        spec=spec,
        episode=episode,
        job=job,
        worker_id="unity-01",
        template_sha256=lock.template_sha256,
        runtime_lock_sha256=lock.sha256(),
        hardware=hardware_profile(lock, graphics_api=graphics_api),
        started_at=now,
        finished_at=now,
        store=store,
    )
    reader = StoreReader(store)
    verification = verify_manifest(manifest, job, reader)
    try:
        gates = evaluate_hard_gates(manifest, reader)
        gates_error = None
    except Exception as exc:  # measurement failure is itself a gate failure
        gates = None
        gates_error = str(exc)
    try:
        metrics = calculate_metrics(manifest, reader)
        metrics_error = None
    except Exception as exc:  # an unreadable artifact leaves the metrics unmeasured, not invented
        metrics = None
        metrics_error = str(exc)
    manifest_path.write_text(
        manifest.model_dump_json(indent=2) + "\n", newline="\n", encoding="utf-8"
    )
    if gates is not None:
        gates_path.write_text(
            gates.model_dump_json(indent=2) + "\n", newline="\n", encoding="utf-8"
        )
    if metrics is not None:
        # Small and committable: the EXRs behind these numbers are not kept in git.
        metrics_path.write_text(
            metrics.model_dump_json(indent=2) + "\n", newline="\n", encoding="utf-8"
        )
    luminance = metrics.luminance if metrics is not None else None
    emit(
        {
            "capture": str(capture),
            "manifest": str(manifest_path),
            "manifest_sha256": manifest.sha256(),
            "verification_ok": verification.ok,
            "verification_failures": [f.model_dump() for f in verification.failures],
            "hard_gates_valid": bool(gates.valid) if gates is not None else False,
            "hard_gates_error": gates_error,
            "failed_gates": (
                [c.check_id.value for c in gates.checks if not c.passed] if gates else None
            ),
            "luminance": luminance.model_dump(mode="json") if luminance is not None else None,
            "metrics_error": metrics_error,
            "store": str(store_root),
        }
    )
    return EXIT_OK if verification.ok and gates is not None and gates.valid else EXIT_FAILURE


register(
    Command(
        "verify-evidence",
        "Build an EvidenceManifest from a capture directory and verify it independently (T05).",
        _configure,
        _run,
    )
)
