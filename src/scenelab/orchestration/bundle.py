"""Final bundle export and offline verification (plan T16).

A bundle is a directory that carries everything needed to re-check a run without a database, a model
or Unity: the winning spec, the candidate graph and event log, every job and its evidence manifest,
the critiques, rankings and visual-gate reports, the model usage ledger, the sampled episode inputs,
the runtime/model/policy locks, and (optionally) the raw evidence bytes in a content-addressed store
layout. ``bundle.json`` lists every file with its SHA-256 and a root hash over that list, so a copy
that was edited, truncated or partially transferred is detected.

:func:`verify_bundle` re-derives what can be re-derived: file hashes and the root hash, the winner
spec hash, the three replay manifests (their spec hash, template hash and episode inputs against the
protocol), and, when the raw evidence is present, the hard gates and the numeric luminance gate from
the bytes. The vision critic's ordinal scores are model output and are taken as recorded.
"""

from __future__ import annotations

import hashlib
import json
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from scenelab.contracts.common import canonical_json_bytes
from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import EvidenceManifest, ExecutionJob, JobKind, JobStatus
from scenelab.contracts.scene import SceneSpec, validate_scene
from scenelab.evidence.metrics import calculate_metrics
from scenelab.evidence.verify import evaluate_hard_gates, verify_manifest
from scenelab.orchestration.replay import FINAL_SEEDS
from scenelab.storage.artifacts import (
    ArtifactReader,
    ArtifactStore,
    LocalArtifactStore,
    StoreReader,
)
from scenelab.storage.models import (
    CandidateRow,
    CritiqueRow,
    EventRow,
    InvocationRow,
    JobRow,
    RankingRow,
    RunRow,
    TaskRow,
    VisualGateReportRow,
)

BUNDLE_SCHEMA = "1.0"
REPO = Path(__file__).resolve().parents[3]
# The live models lock (DEC-43); bundles exported before 2026-10-21 carry locks/models.lock.json.
LOCK_FILES = ("config/runtime.lock.json", "config/models.v2.lock.json", "config/policy.yaml")
_PLACEHOLDER_HASHES = frozenset({"c" * 64, "d" * 64, "e" * 64, "f" * 64})


# --- serialisation helpers --------------------------------------------------------------------- #
def _jsonable(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _row(row: Any) -> dict[str, Any]:
    return {
        attr.key: _jsonable(getattr(row, attr.key)) for attr in inspect(row).mapper.column_attrs
    }


def _dump(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class _Writer:
    root: Path
    files: list[dict[str, Any]] = field(default_factory=list)

    def write(self, relative: str, data: bytes) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        self.files.append({"path": relative, "sha256": _sha256(data), "size": len(data)})

    def write_json(self, relative: str, value: Any) -> None:
        self.write(relative, _dump(value))


def _root_hash(files: list[dict[str, Any]], evidence: list[dict[str, Any]]) -> str:
    body = {
        "files": sorted(({"path": f["path"], "sha256": f["sha256"]} for f in files), key=_path_key),
        "evidence": sorted(
            ({"key": e["storage_key"], "sha256": e["sha256"]} for e in evidence), key=_key_key
        ),
    }
    return _sha256(canonical_json_bytes(body))


def _path_key(item: dict[str, Any]) -> str:
    return str(item["path"])


def _key_key(item: dict[str, Any]) -> str:
    return str(item["key"])


def _git(*args: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=REPO,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


# --- export ---------------------------------------------------------------------------------------- #
def export_bundle(
    engine: Any,
    run_id: UUID,
    out_dir: Path,
    *,
    reader: ArtifactReader,
    include_evidence: bool = True,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Write a verified, self-describing bundle for ``run_id`` and return its ``bundle.json``."""
    repo = repo_root or REPO
    out = Path(out_dir)
    if out.exists() and any(out.iterdir()):
        raise SceneLabError(
            f"bundle directory {out} is not empty; a bundle is written once",
            code=ErrorCode.POLICY_DENIED,
        )
    with Session(engine) as session:
        run = session.get(RunRow, run_id)
        if run is None:
            raise SceneLabError("run not found", code=ErrorCode.INTERNAL_ERROR)
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == run_id)
                .order_by(CandidateRow.created_at)
            )
        )
        jobs = list(
            session.scalars(
                select(JobRow).where(JobRow.run_id == run_id).order_by(JobRow.created_at)
            )
        )
        events = list(
            session.scalars(
                select(EventRow).where(EventRow.run_id == run_id).order_by(EventRow.revision)
            )
        )
        critiques = list(session.scalars(select(CritiqueRow).where(CritiqueRow.run_id == run_id)))
        rankings = list(session.scalars(select(RankingRow).where(RankingRow.run_id == run_id)))
        invocations = list(
            session.scalars(select(InvocationRow).where(InvocationRow.run_id == run_id))
        )
        gates = list(
            session.scalars(select(VisualGateReportRow).where(VisualGateReportRow.run_id == run_id))
        )
        tasks = list(
            session.scalars(
                select(TaskRow).where(TaskRow.run_id == run_id).order_by(TaskRow.created_at)
            )
        )
        run_doc, winner = _row(run), next((c for c in candidates if c.id == run.winner_id), None)
        candidate_docs = [_row(c) for c in candidates]
        job_docs = [_row(j) for j in jobs]
        event_docs = [_row(e) for e in events]
        critique_docs = [_row(c) for c in critiques]
        ranking_docs = [_row(r) for r in rankings]
        invocation_docs = [_row(i) for i in invocations]
        gate_docs = [_row(g) for g in gates]
        task_docs = [_row(t) for t in tasks]
        winner_doc = None if winner is None else _row(winner)

    out.mkdir(parents=True, exist_ok=True)
    writer = _Writer(out)
    writer.write_json("run.json", run_doc)
    writer.write_json("graph.json", {"candidates": candidate_docs, "events": event_docs})
    writer.write_json("jobs.json", job_docs)
    writer.write_json("critiques.json", critique_docs)
    writer.write_json("rankings.json", ranking_docs)
    writer.write_json("usage.json", {"invocations": invocation_docs})
    writer.write_json("visual_gates.json", gate_docs)
    # Meta-review decisions and search retrievals are stored as task rows.
    writer.write_json("tasks.json", task_docs)

    winner_spec_sha: str | None = None
    if winner_doc is not None:
        spec = SceneSpec.model_validate(winner_doc["spec_json"])
        winner_spec_sha = spec.sha256()
        writer.write_json("winner/spec.json", spec.to_jsonable())
        writer.write_json(
            "winner/episodes.json",
            {
                str(seed): make_episode_inputs(spec, EPISODE_V1, seed).model_dump(mode="json")
                for seed in FINAL_SEEDS
            },
        )

    manifests: list[tuple[JobRow, EvidenceManifest]] = []
    for job in jobs:
        if job.manifest_json is None:
            continue
        manifest = EvidenceManifest.model_validate(job.manifest_json)
        manifests.append((job, manifest))
        label = "replay" if job.kind == JobKind.FINAL_REPLAY.value else "reference"
        writer.write_json(
            f"manifests/{label}-seed{job.seed}-{str(job.candidate_id)[:8]}-{manifest.sha256()[:12]}.json",
            manifest.to_jsonable(),
        )

    evidence: list[dict[str, Any]] = []
    missing: list[str] = []
    if include_evidence:
        seen: set[str] = set()
        for _job, manifest in manifests:
            for ref in manifest.artifacts:
                if ref.storage_key in seen:
                    continue
                seen.add(ref.storage_key)
                try:
                    data = reader.read(ref)
                except Exception as exc:  # recorded, never silently dropped
                    missing.append(f"{ref.storage_key}: {type(exc).__name__}")
                    continue
                target = out / "evidence" / ref.storage_key
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                evidence.append(
                    {
                        "storage_key": ref.storage_key,
                        "sha256": ref.content_sha256,
                        "size": len(data),
                    }
                )
    accepted = bool((run.result_json or {}).get("accepted"))
    if accepted and include_evidence and missing:
        shutil.rmtree(out, ignore_errors=True)
        raise SceneLabError(
            f"cannot export an accepted bundle: evidence is unreadable ({missing[:3]})",
            code=ErrorCode.ARTIFACT_INVALID,
        )

    hashes: dict[str, Any] = {}
    for relative in LOCK_FILES:
        source = repo / relative
        if source.exists():
            data = source.read_bytes()
            writer.write(f"locks/{Path(relative).name}", data)
            hashes[Path(relative).name] = _sha256(data)
    index_file = repo / "schemas" / "v1" / "index.json"
    if index_file.exists():
        hashes["schema_set_sha256"] = json.loads(index_file.read_text(encoding="utf-8")).get(
            "set_sha256"
        )
    rubric = _gate_hash(gate_docs, "rubric_sha256")
    calibration = _gate_hash(gate_docs, "calibration_sha256")
    simulated = any(manifest.hardware_profile.simulated for _, manifest in manifests)
    bundle: dict[str, Any] = {
        "schema_version": BUNDLE_SCHEMA,
        "run_id": str(run_id),
        "status": run.status,
        "accepted": accepted,
        "terminal_reason": run.terminal_reason,
        "winner_candidate_id": str(run.winner_id) if run.winner_id else None,
        "winner_spec_sha256": winner_spec_sha,
        "replay_seeds": sorted(
            job.seed for job, _ in manifests if job.kind == JobKind.FINAL_REPLAY.value
        ),
        "hashes": hashes,
        "rubric_sha256": rubric,
        "calibration_sha256": calibration,
        "v_calibrated": bool(
            rubric
            and calibration
            and rubric not in _PLACEHOLDER_HASHES
            and calibration not in _PLACEHOLDER_HASHES
        ),
        "simulated": simulated,
        "evidence_included": include_evidence,
        "evidence_missing": missing,
        "provenance": {
            "source_revision": _git("rev-parse", "HEAD"),
            "source_dirty": bool(_git("status", "--porcelain")),
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "files": sorted(writer.files, key=_path_key),
        "evidence": sorted(evidence, key=lambda item: str(item["storage_key"])),
    }
    bundle["bundle_sha256"] = _root_hash(bundle["files"], bundle["evidence"])
    (out / "bundle.json").write_bytes(_dump(bundle))
    return bundle


def _count_by(rows: list[dict[str, Any]], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[str(row[key])] = counts.get(str(row[key]), 0) + 1
    return counts


def _gate_hash(gate_docs: list[dict[str, Any]], key: str) -> str | None:
    values = {doc.get(key) for doc in gate_docs if doc.get(key)}
    return next(iter(values)) if len(values) == 1 else None


# --- verification ---------------------------------------------------------------------------------- #
@dataclass
class BundleVerification:
    ok: bool
    problems: list[str] = field(default_factory=list)
    run_id: str | None = None
    accepted: bool = False
    seeds: list[int] = field(default_factory=list)
    evidence_checked: bool = False
    v_calibrated: bool = False
    simulated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "problems": list(self.problems),
            "run_id": self.run_id,
            "accepted": self.accepted,
            "seeds": list(self.seeds),
            "evidence_checked": self.evidence_checked,
            "v_calibrated": self.v_calibrated,
            "simulated": self.simulated,
        }


def verify_bundle(
    path: Path, *, require_evidence: bool = True, allow_simulated: bool = False
) -> BundleVerification:
    """Recheck a bundle on its own. ``ok`` means no problem was found, never that it was trusted.

    Simulated evidence can never back an accepted bundle unless the caller opts in, which only the
    offline mechanism demos do.
    """
    root = Path(path)
    problems: list[str] = []
    try:
        bundle = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return BundleVerification(False, [f"bundle.json is unreadable: {exc}"])
    result = BundleVerification(
        ok=False,
        run_id=bundle.get("run_id"),
        accepted=bool(bundle.get("accepted")),
        v_calibrated=bool(bundle.get("v_calibrated")),
        simulated=bool(bundle.get("simulated")),
    )
    files = bundle.get("files", [])
    evidence = bundle.get("evidence", [])
    for entry in files:
        problems += _check_file(root / entry["path"], entry["path"], entry["sha256"], entry["size"])
    for entry in evidence:
        relative = f"evidence/{entry['storage_key']}"
        problems += _check_file(root / relative, relative, entry["sha256"], entry["size"])
    listed = {entry["path"] for entry in files} | {f"evidence/{e['storage_key']}" for e in evidence}
    for found in root.rglob("*"):
        if found.is_file():
            relative = found.relative_to(root).as_posix()
            if relative != "bundle.json" and relative not in listed:
                problems.append(f"{relative} is not listed in bundle.json")
    if bundle.get("bundle_sha256") != _root_hash(files, evidence):
        problems.append("bundle_sha256 does not match the listed files")

    spec_sha = bundle.get("winner_spec_sha256")
    spec: SceneSpec | None = None
    if spec_sha is not None:
        try:
            spec = validate_scene(
                json.loads((root / "winner/spec.json").read_text(encoding="utf-8"))
            )
            if spec.sha256() != spec_sha:
                problems.append("winner/spec.json does not hash to winner_spec_sha256")
        except (OSError, ValueError) as exc:
            problems.append(f"winner/spec.json is invalid: {exc}")
    replay = _replay_manifests(root, problems)
    result.seeds = sorted(replay)
    if bundle.get("accepted"):
        problems += _check_accepted(bundle, replay, spec, root, allow_simulated)
    result.evidence_checked = bool(evidence) and bool(bundle.get("evidence_included"))
    if require_evidence and not result.evidence_checked and bundle.get("accepted"):
        problems.append("an accepted bundle must carry its raw evidence")
    if result.evidence_checked:
        problems += _check_evidence(root, bundle, replay)
    result.problems = problems
    result.ok = not problems
    return result


def _check_file(path: Path, relative: str, sha256: str, size: int) -> list[str]:
    try:
        data = path.read_bytes()
    except OSError:
        return [f"{relative} is missing"]
    problems = []
    if len(data) != size:
        problems.append(f"{relative} has {len(data)} bytes, bundle.json says {size}")
    if _sha256(data) != sha256:
        problems.append(f"{relative} does not match its recorded SHA-256")
    return problems


def _replay_manifests(root: Path, problems: list[str]) -> dict[int, EvidenceManifest]:
    found: dict[int, EvidenceManifest] = {}
    for path in sorted((root / "manifests").glob("replay-*.json")):
        try:
            manifest = EvidenceManifest.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            problems.append(f"{path.name} is not a valid evidence manifest: {exc}")
            continue
        if manifest.seed in found:
            problems.append(f"two replay manifests for seed {manifest.seed}")
        found[manifest.seed] = manifest
    return found


def _check_accepted(
    bundle: dict[str, Any],
    replay: dict[int, EvidenceManifest],
    spec: SceneSpec | None,
    root: Path,
    allow_simulated: bool,
) -> list[str]:
    problems: list[str] = []
    if sorted(replay) != sorted(FINAL_SEEDS):
        problems.append(
            f"an accepted bundle needs replays for {list(FINAL_SEEDS)}, has {sorted(replay)}"
        )
    if spec is None:
        problems.append("an accepted bundle needs the winning spec")
        return problems
    templates = {manifest.template_sha256 for manifest in replay.values()}
    if len(templates) > 1:
        problems.append("the replays ran on different Unity templates")
    inputs: set[str] = set()
    for seed, manifest in sorted(replay.items()):
        if manifest.spec_sha256 != spec.sha256():
            problems.append(f"seed {seed}: replay ran a different spec than the winner")
        if manifest.episode_inputs != make_episode_inputs(spec, EPISODE_V1, seed):
            problems.append(f"seed {seed}: episode inputs differ from EpisodeProtocol v1")
        inputs.add(canonical_json_bytes(manifest.episode_inputs.model_dump(mode="json")).decode())
    if len(inputs) != len(replay):
        problems.append("the replays did not use distinct episode inputs")
    try:
        gates = json.loads((root / "visual_gates.json").read_text(encoding="utf-8"))
        jobs = json.loads((root / "jobs.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [*problems, "visual_gates.json or jobs.json is unreadable"]
    replay_jobs = {
        job["seed"]: job for job in jobs if job.get("kind") == JobKind.FINAL_REPLAY.value
    }
    for seed, manifest in sorted(replay.items()):
        job = replay_jobs.get(seed)
        if job is None or job.get("status") != JobStatus.SUCCEEDED.value:
            problems.append(f"seed {seed}: jobs.json has no succeeded replay job")
        elif job.get("manifest_sha256") != manifest.sha256():
            problems.append(f"seed {seed}: the replay manifest is not the one the job committed")
        if str(manifest.run_id) != bundle.get("run_id"):
            problems.append(f"seed {seed}: the manifest belongs to a different run")
    by_manifest = {gate["manifest_sha256"]: gate for gate in gates}
    for seed, manifest in sorted(replay.items()):
        gate = by_manifest.get(manifest.sha256())
        if gate is None or not (gate["complete"] and gate["status"] == "pass"):
            problems.append(f"seed {seed}: no complete passing frozen-V report")
    if bundle.get("simulated") and not allow_simulated:
        problems.append("simulated evidence cannot back an accepted bundle")
    return problems


def _check_evidence(
    root: Path, bundle: dict[str, Any], replay: dict[int, EvidenceManifest]
) -> list[str]:
    problems: list[str] = []
    store: ArtifactStore = LocalArtifactStore(root / "evidence")
    reader = StoreReader(store)
    for seed, manifest in sorted(replay.items()):
        # The identity checks restate the manifest's own fields (cross-checked against jobs.json and
        # the winner spec elsewhere); every artifact, frame, XML, telemetry and mask check reads bytes.
        expected = ExecutionJob(
            job_id=manifest.job_id,
            run_id=manifest.run_id,
            candidate_id=manifest.candidate_id,
            candidate_snapshot_sha256=manifest.spec_sha256,
            kind=JobKind.FINAL_REPLAY,
            seed=manifest.seed,
            attempt=manifest.attempt,
            fencing_token=manifest.fencing_token,
            status=JobStatus.RUNNING,
        )
        try:
            report = verify_manifest(
                manifest, expected, reader, allow_simulated=bool(bundle.get("simulated"))
            )
            if report.failures:
                problems.append(
                    f"seed {seed}: evidence verification failed: "
                    f"{sorted({failure.code for failure in report.failures})}"
                )
            gates = evaluate_hard_gates(manifest, reader)
            if not gates.valid:
                failed = [check.check_id for check in gates.checks if not check.passed]
                problems.append(
                    f"seed {seed}: hard gates recomputed from the bytes failed: {failed}"
                )
            calculate_metrics(manifest, reader)
        except Exception as exc:  # any unreadable artifact is a verification problem
            problems.append(
                f"seed {seed}: evidence could not be re-read ({type(exc).__name__}: {exc})"
            )
    return problems


# --- rebuilding a store from files already on disk ---------------------------------------------------- #
def import_directory_into_store(directory: Path, store: ArtifactStore) -> int:
    """Put every file under ``directory`` into a content-addressed store; returns the file count.

    A run that kept its evidence only in per-job workspaces can be exported afterwards: manifests
    reference artifacts by content hash, so any file with matching bytes serves.
    """
    from scenelab.contracts.evidence import content_storage_key

    count = 0
    for path in sorted(Path(directory).rglob("*")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        store.put(content_storage_key(_sha256(data)), data)
        count += 1
    return count


# --- reading a bundle back --------------------------------------------------------------------------- #
def summarize_bundle(path: Path) -> dict[str, Any]:
    """A compact, human-readable account of a bundle, derived only from its own files.

    ``diagnostic_caveats_not_blocking`` is analysis, never an acceptance: it says which replays would
    have passed the numeric ratios, the ordinal floors and the sufficiency rule if the critic's own
    caveats were not counted as unresolved disagreement (the interim rule in ``evaluate_visual_gates``).
    """
    from scenelab.agents.vision import EXIT_MID_MIN, MIN_ORDINAL, NEAR_MID_MIN

    root = Path(path)

    def read(name: str) -> Any:
        return json.loads((root / name).read_text(encoding="utf-8"))

    bundle, run, graph, jobs = (
        read("bundle.json"),
        read("run.json"),
        read("graph.json"),
        read("jobs.json"),
    )
    gates, usage = read("visual_gates.json"), read("usage.json")
    tasks = read("tasks.json") if (root / "tasks.json").exists() else []
    durations: dict[str, float] = {}
    for manifest_file in sorted((root / "manifests").glob("*.json")):
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        started = datetime.fromisoformat(str(manifest["started_at"]).replace("Z", "+00:00"))
        finished = datetime.fromisoformat(str(manifest["finished_at"]).replace("Z", "+00:00"))
        durations[str(manifest["job_id"])] = round((finished - started).total_seconds(), 1)
    spent = [
        row
        for row in usage["invocations"]
        if row["status"] in {"SUCCEEDED", "FAILED", "INDETERMINATE"}
    ]
    by_role: dict[str, dict[str, Any]] = {}
    for row in spent:
        entry = by_role.setdefault(row["role"], {"calls": 0, "usd": 0.0})
        entry["calls"] += 1
        entry["usd"] = round(entry["usd"] + float(row["actual_usd"] or 0), 6)
    visual = []
    for gate in sorted(gates, key=lambda item: item["seed"]):
        report = gate["report_json"]
        ratios_ok = (report.get("exit_mid_ratio") or 0) >= EXIT_MID_MIN and (
            report.get("near_mid_ratio") or 0
        ) >= NEAR_MID_MIN
        ordinals_ok = (report.get("prompt_adherence") or 0) >= MIN_ORDINAL and (
            report.get("expected_view_robot_visibility") or 0
        ) >= MIN_ORDINAL
        visual.append(
            {
                "seed": gate["seed"],
                "status": gate["status"],
                "exit_mid_ratio": report.get("exit_mid_ratio"),
                "near_mid_ratio": report.get("near_mid_ratio"),
                "prompt_adherence": report.get("prompt_adherence"),
                "expected_view_robot_visibility": report.get("expected_view_robot_visibility"),
                "evidence_sufficiency": report.get("evidence_sufficiency"),
                "unresolved_disagreements": report.get("unresolved_disagreements", []),
                "diagnostic_caveats_not_blocking": bool(
                    ratios_ok
                    and ordinals_ok
                    and report.get("evidence_sufficiency") in {"medium", "high"}
                    and gate["status"] != "fail"
                ),
            }
        )
    return {
        "run_id": bundle["run_id"],
        "status": bundle["status"],
        "accepted": bundle["accepted"],
        # an accepted run keeps no failure reason on its row; its result says why it was accepted
        "terminal_reason": bundle["terminal_reason"]
        or (run.get("result_json") or {}).get("terminal_reason"),
        "condition": run["condition"],
        "budget": run["budget_json"],
        "simulated": bundle["simulated"],
        "v_calibrated": bundle["v_calibrated"],
        "bundle_sha256": bundle["bundle_sha256"],
        "candidates": [
            {
                "id": candidate["id"],
                "parent_id": candidate["parent_id"],
                "kind": candidate["kind"],
                "status": candidate["status"],
                "hard_gate_status": candidate["hard_gate_status"],
                "rank_score": candidate["rank_score"],
                "spec_sha256": candidate["spec_hash"],
            }
            for candidate in graph["candidates"]
        ],
        "jobs": [
            {
                "id": job["id"],
                "kind": job["kind"],
                "seed": job["seed"],
                "status": job["status"],
                "error_code": job["error_code"],
                "seconds": durations.get(job["id"]),
            }
            for job in jobs
        ],
        "visual_gates": visual,
        "tasks": _count_by(tasks, "role"),
        "model_usage": {
            "calls": len(spent),
            "usd": round(sum(float(row["actual_usd"] or 0) for row in spent), 6),
            "input_tokens": sum(int(row["input_tokens"] or 0) for row in spent),
            "output_tokens": sum(int(row["output_tokens"] or 0) for row in spent),
            "by_role": by_role,
        },
    }
