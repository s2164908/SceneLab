"""Structural integrity checks for the immutable Stage 3.1 evidence bundle.

These checks do not decide a capability. They prove that the bytes the Python predicates consume
belong to the evaluated candidate and the episode that claims to have produced them. Unity's own
pass/fail blocks are deliberately ignored.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.stage31.controls import derive_control_scene
from scenelab.stage31.core import Candidate


@dataclass(frozen=True)
class EvidenceIntegrity:
    passed: bool
    failures: tuple[str, ...]
    build_manifest: Mapping[str, Any] | None = None
    episode_receipt: Mapping[str, Any] | None = None


_REQUIRED_FILES = (
    "job.json",
    "metrics.json",
    "telemetry/actors.csv",
    "contacts.jsonl",
    "safety_events.jsonl",
    "episode_receipt.json",
    "build_manifest.json",
    "build_receipt.json",
)


# Files a capability's verdict needs beyond the common set (X3).
CAPABILITY_REQUIRED_FILES: dict[int, tuple[str, ...]] = {
    2: ("joint_events.jsonl", "telemetry/rotations.csv"),
    4: ("joint_events.jsonl", "telemetry/rotations.csv"),
    7: ("telemetry/rotations.csv",),
    # the geometric overlap with the protected actor poses colliders from the measured orientations
    8: ("telemetry/rotations.csv",),
    9: ("telemetry/rotations.csv",),
}


def check_evidence_integrity(
    evidence_dir: Path,
    *,
    candidate: Candidate,
    summary: Mapping[str, Any],
    goal: Mapping[str, Any] | None = None,
    require_capability_files: bool = True,
) -> EvidenceIntegrity:
    failures: list[str] = []
    expected_control: Mapping[str, Any] | None = None
    if candidate.scene.get("capability") in {5, 6, 7, 8, 9}:
        try:
            expected_control = derive_control_scene(
                candidate.scene,
                int(candidate.scene["capability"]),
            )
        except (KeyError, TypeError, ValueError):
            failures.append("job.control_scene:invalid_candidate")
    for relative in _REQUIRED_FILES:
        path = evidence_dir / relative
        if not path.is_file():
            failures.append(f"missing:{relative}")
        elif path.stat().st_size == 0:
            failures.append(f"empty:{relative}")
    if candidate.scene.get("capability") in {3, 4, 5, 6}:
        path = evidence_dir / "humanoid_steps.jsonl"
        if not path.is_file():
            failures.append("missing:humanoid_steps.jsonl")
        elif path.stat().st_size == 0:
            failures.append("empty:humanoid_steps.jsonl")
    # X3: the joint record and the measured orientations decide the held error and the buoyancy
    # attitude; with either missing the verifier would fall back to weaker evidence, so a bundle
    # without them is not a bundle.
    for relative in (
        CAPABILITY_REQUIRED_FILES.get(int(candidate.scene.get("capability") or 0), ())
        if require_capability_files
        else ()
    ):
        path = evidence_dir / relative
        if not path.is_file():
            failures.append(f"missing:{relative}")
        elif path.stat().st_size == 0:
            failures.append(f"empty:{relative}")
    if failures:
        return EvidenceIntegrity(False, tuple(failures))

    documents: dict[str, Mapping[str, Any]] = {}
    for relative in (
        "job.json",
        "metrics.json",
        "episode_receipt.json",
        "build_manifest.json",
        "build_receipt.json",
    ):
        path = evidence_dir / relative
        try:
            value = loads_strict(path.read_bytes())
        except (OSError, ValueError) as exc:
            failures.append(f"malformed:{relative}:{type(exc).__name__}")
            continue
        if not isinstance(value, dict):
            failures.append(f"not_object:{relative}")
            continue
        documents[relative] = value

    job = documents.get("job.json")
    build_manifest = documents.get("build_manifest.json")
    build_receipt = documents.get("build_receipt.json")
    episode_receipt = documents.get("episode_receipt.json")
    if job is not None:
        _same(failures, "job.candidate_id", job.get("candidate_id"), candidate.candidate_id)
        _same(failures, "job.scene_sha256", job.get("scene_sha256"), candidate.scene_sha256)
        scene = job.get("scene")
        if not isinstance(scene, dict):
            failures.append("job.scene:not_object")
        else:
            _same(
                failures, "job.scene_sha256_recomputed", job.get("scene_sha256"), hash_json(scene)
            )
            _same(failures, "job.task_id", job.get("task_id"), scene.get("task_id"))
            _same(failures, "job.capability", job.get("capability"), scene.get("capability"))
        _same(failures, "job.seed", job.get("seed"), summary.get("seed"))
        job_goal = job.get("goal")
        if job_goal is not None and not isinstance(job_goal, dict):
            failures.append("job.goal:not_object")
        elif isinstance(job_goal, dict):
            job_goal_sha = hash_json(job_goal)
            if isinstance(scene, dict):
                _same(failures, "job.goal_sha256", scene.get("goal_sha256"), job_goal_sha)
            if goal is not None:
                _same(failures, "verifier.goal_sha256", hash_json(goal), job_goal_sha)
        elif goal is not None or (isinstance(scene, dict) and scene.get("goal_sha256") is not None):
            failures.append("job.goal:missing")
        if expected_control is not None:
            _same(
                failures,
                "job.control_scene_sha256",
                hash_json(job.get("control_scene")),
                hash_json(expected_control),
            )
    if build_manifest is not None:
        _same(
            failures, "build.spec_sha256", build_manifest.get("spec_sha256"), candidate.scene_sha256
        )
        if job is not None:
            _same(failures, "build.task_id", build_manifest.get("task_id"), job.get("task_id"))
            _same(
                failures,
                "build.capability",
                build_manifest.get("capability"),
                job.get("capability"),
            )
            _same(
                failures,
                "build.goal_sha256",
                build_manifest.get("goal_sha256"),
                (hash_json(job.get("goal")) if isinstance(job.get("goal"), dict) else None),
            )
        if build_manifest.get("steps_per_frame") != 4:
            failures.append("build.steps_per_frame")
        if not _close(build_manifest.get("physics_step_s"), 0.005):
            failures.append("build.physics_step_s")
        if expected_control is not None:
            _same(
                failures,
                "build.control_spec_sha256",
                build_manifest.get("control_spec_sha256"),
                hash_json(expected_control),
            )
            _same(
                failures,
                "build.control_scene_path",
                build_manifest.get("control_scene_path"),
                "Assets/SceneLabV3/Scenes/control.unity",
            )
            control_scene_sha256 = build_manifest.get("control_scene_sha256")
            if (
                not isinstance(control_scene_sha256, str)
                or len(control_scene_sha256) != 64
                or any(character not in "0123456789abcdef" for character in control_scene_sha256)
            ):
                failures.append("build.control_scene_sha256")
            if build_receipt is not None:
                _same(
                    failures,
                    "build_receipt.control_scene_sha256",
                    build_receipt.get("control_scene_sha256"),
                    control_scene_sha256,
                )
    if build_receipt is not None:
        _same(failures, "build_receipt.success", build_receipt.get("success"), True)
        _same(
            failures,
            "build_receipt.spec_sha256",
            build_receipt.get("spec_sha256"),
            candidate.scene_sha256,
        )
        _same(
            failures,
            "build_receipt.goal_sha256",
            build_receipt.get("goal_sha256"),
            (
                hash_json(job.get("goal"))
                if job is not None and isinstance(job.get("goal"), dict)
                else None
            ),
        )
    if episode_receipt is not None:
        _same(
            failures,
            "episode_receipt.schema",
            episode_receipt.get("schema_version"),
            "stage31-episode-receipt/v1",
        )
        _same(failures, "episode_receipt.completed", episode_receipt.get("completed"), True)
        if job is not None:
            _same(
                failures,
                "episode_receipt.seed",
                episode_receipt.get("seed"),
                job.get("seed"),
            )
        if episode_receipt.get("steps_per_frame") != 4:
            failures.append("episode_receipt.steps_per_frame")
        if not _close(episode_receipt.get("physics_step_seconds"), 0.005):
            failures.append("episode_receipt.physics_step_seconds")

    return EvidenceIntegrity(
        passed=not failures,
        failures=tuple(failures),
        build_manifest=build_manifest,
        episode_receipt=episode_receipt,
    )


def _same(failures: list[str], name: str, actual: Any, expected: Any) -> None:
    if actual != expected:
        failures.append(f"{name}:mismatch")


def _close(actual: Any, expected: float, *, tolerance: float = 1e-8) -> bool:
    return (
        not isinstance(actual, bool)
        and isinstance(actual, (int, float))
        and abs(float(actual) - expected) <= tolerance
    )


__all__ = ["EvidenceIntegrity", "check_evidence_integrity"]
