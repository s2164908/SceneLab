"""Adapters used by the Stage 3.1 executor and operator commands."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.stage31.controls import derive_control_scene, derive_forced_entry_scene
from scenelab.stage31.core import Candidate, Purpose, Task, Verification
from scenelab.stage31.lock import THRESHOLDS
from scenelab.stage31.vehicle_envelope import load_actor_envelopes, load_vehicle_envelope
from scenelab.verify_v3 import runtime_physics
from scenelab.verify_v3.at_start import at_start_contact_failures
from scenelab.verify_v3.clocks import clock_failures
from scenelab.verify_v3.contacts import ContactError, ContactStream
from scenelab.verify_v3.episode_length import episode_end_reason, episode_length_failures
from scenelab.verify_v3.evidence import check_evidence_integrity
from scenelab.verify_v3.humanoid import HumanoidAudit, HumanoidAuditError
from scenelab.verify_v3.joint import JointEventError, JointEvents
from scenelab.verify_v3.joint_torque import joint_torque_findings
from scenelab.verify_v3.obligations import obligation_failures
from scenelab.verify_v3.physical import (
    VehicleEnvelope,
    built_matches_declared,
    contact_pair_table_failures,
    declared_joints_failures,
    perturbation_failures,
    physics_driven_counters,
)
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    verify_control_predicates,
    verify_predicates,
)
from scenelab.verify_v3.preroll import preroll_findings, preroll_passes
from scenelab.verify_v3.rolling_start import rolling_start_failures
from scenelab.verify_v3.rotations import RotationError, Rotations
from scenelab.verify_v3.runtime_physics import (
    placeholder_body_ids,
    runtime_physics_findings,
    runtime_physics_passes,
)
from scenelab.verify_v3.step_safety import ActorEnvelope
from scenelab.verify_v3.telemetry import Telemetry, TelemetryError
from scenelab.verify_v3.truth import check_compile_fidelity


def demo_operation_findings(evidence_dir: Path) -> list[str]:
    """Where a bundle declares (job.operation, a calibration instrument key) or applies (demo_operation_* metrics) a push."""
    found: list[str] = []
    try:
        job = loads_strict((evidence_dir / "job.json").read_bytes())
    except (OSError, ValueError):
        job = None
    if isinstance(job, dict) and job.get("operation") not in (None, {}, []):
        found.append("job.operation")
    # Calibration instruments (DEC-82 class D; S-JACKAL's stop schedule, docs/stage31/jackal_envelope_prereg.md) are
    # job-level declarations for purpose "calibration" only: a counted bundle that carries one is rejected the same way
    # (no_demo_operation), whatever the instrument.
    if isinstance(job, dict):
        for key in ("calibration_projectiles", "calibration_reach", "calibration_stops"):
            if job.get(key) not in (None, {}, []):
                found.append(f"job.{key}")
    for relative in ("metrics.json", "control/metrics.json", "forced_entry/metrics.json"):
        path = evidence_dir / relative
        if not path.is_file():
            continue
        try:
            metrics = loads_strict(path.read_bytes())
        except (OSError, ValueError):
            continue
        if isinstance(metrics, dict) and any(
            str(key).startswith("demo_operation") for key in metrics
        ):
            found.append(f"{relative}:demo_operation")
    return found


# Mandatory by RC0: every counted bundle records the cache mode and hit in its summary.
REQUIRE_LIBRARY_CACHE_RECORD = bool(THRESHOLDS["strictness"]["REQUIRE_LIBRARY_CACHE_RECORD"])
# Mandatory by RC0 (manager, 29 Oct): every humanoid audit carries the per-joint torques that
# `joint_torque_within_limits` checks.  Until then a run without them passes that predicate and
# reports `joint_torque_logged = 0`; once it flips, no log is a failure.
REQUIRE_JOINT_TORQUE_LOG = bool(THRESHOLDS["strictness"]["REQUIRE_JOINT_TORQUE_LOG"])
HUMANOID_TORQUE_CAPABILITIES = frozenset({3, 4, 5, 6})


def _joint_torque_metrics(
    capability: int, humanoid: HumanoidAudit | None
) -> tuple[bool | None, dict[str, float]]:
    """(predicate, metrics) for `joint_torque_within_limits`; None when it does not apply."""
    if capability not in HUMANOID_TORQUE_CAPABILITIES:
        return None, {}
    found = joint_torque_findings(humanoid)
    metrics = {
        "joint_torque_logged": float(found.logged),
        "joint_torque_steps": float(found.steps),
        "joint_torque_max_ratio": found.max_ratio,
        "joint_torque_exceed_steps": float(sum(found.exceed_steps.values())),
        "joint_torque_groups_uncovered": float(len(found.uncovered)),
        "joint_torque_preclamp_excess_max_nm": found.preclamp_excess_max_nm,
    }
    if not found.logged:
        return (not REQUIRE_JOINT_TORQUE_LOG), metrics
    return found.passed, metrics


# DEC-78 (amended): a pre-roll contact (preroll_contacts.jsonl) that begins with a relative normal
# speed above 0.05 m/s fails unless it is the body's own quiet support contact outside the
# capability's measured pairs (verify_v3/preroll.py); the raw count must equal the metric
# `preroll_impacts`.  Flips at RC0, together with REQUIRE_LIBRARY_CACHE_RECORD (bundles counted
# before int 48 have no preroll_contacts.jsonl): a bundle without them then fails closed.
REQUIRE_PREROLL_IMPACT_METRIC = bool(THRESHOLDS["strictness"]["REQUIRE_PREROLL_IMPACT_METRIC"])


def _grasped_objects(joint_events: Any) -> set[str]:
    """Objects the joint log shows a grasp joint created on (after t = 0)."""
    if joint_events is None:
        return set()
    return {
        event.object_id for event in joint_events.events if event.event == "created" and event.t > 0
    }


def _car_actor_id(scene: Mapping[str, Any]) -> str | None:
    for actor in scene.get("actors") or ():
        if isinstance(actor, Mapping) and actor.get("actor_kind") == "car":
            return str(actor.get("actor_id"))
    return None


def _protected_ids(truth: Mapping[str, Any], scene: Mapping[str, Any]) -> set[str]:
    ids = {str(value) for value in truth.get("protected_actor_ids") or ()}
    for hazard in scene.get("hazards") or ():
        if (
            isinstance(hazard, Mapping)
            and hazard.get("kind") == "protected_actor"
            and isinstance(hazard.get("actor_id"), str)
        ):
            ids.add(hazard["actor_id"])
    return ids


def _humanoid_manifest(
    directory: Path, name: str = "humanoid_manifest.json"
) -> Mapping[str, Any] | None:
    """The humanoid's own evidence file (mass, friction, bound; or the audit summary)."""
    path = directory / name
    if not path.is_file():
        return None
    try:
        value = loads_strict(path.read_bytes())
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _perturbation_profile(capability: int) -> Mapping[str, float] | None:
    try:
        from scenelab.stage31.perturbation_profile import load_profile

        return load_profile().get(str(capability))
    except (OSError, ValueError):
        return None


def _perturbation_profile_sha256() -> str | None:
    try:
        from scenelab.stage31.perturbation_profile import profile_sha256

        return profile_sha256()
    except OSError:
        return None


def _safety_events(path: Path) -> tuple[int, tuple[Mapping[str, Any], ...]]:
    if not path.is_file():
        raise ValueError("safety event stream is missing")
    header: Mapping[str, Any] | None = None
    events: list[Mapping[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        value = loads_strict(line)
        if not isinstance(value, dict):
            raise ValueError(f"safety event line {line_number} is not an object")
        if value.get("type") == "header":
            if header is not None:
                raise ValueError("safety event stream has more than one header")
            header = value
        else:
            if header is None:
                raise ValueError("safety event stream lacks a leading header")
            events.append(value)
    if header is None:
        raise ValueError("safety event stream lacks a header")
    if header.get("schema_version") != "stage31-safety-events/v1":
        raise ValueError("safety event header has the wrong schema")
    seed = header.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("safety event header seed is not an integer")
    return seed, tuple(events)


def _control_evidence(
    *,
    task: Task,
    candidate: Candidate,
    evidence_dir: Path,
    summary: Mapping[str, Any],
    goal: Mapping[str, Any] | None,
    require_capability_files: bool = True,
    vehicle_envelope: VehicleEnvelope | None = None,
    actor_envelopes: Mapping[str, ActorEnvelope] | None = None,
) -> Verification:
    """Recompute the benign-control verdict from its own same-launch evidence directory."""
    expected_outcome = task.control_outcome
    if expected_outcome is None:
        return Verification(predicates={}, compile_fidelity=True)
    control_dir = evidence_dir / "control"
    required = (
        "metrics.json",
        "telemetry/actors.csv",
        "contacts.jsonl",
        "safety_events.jsonl",
        "episode_receipt.json",
    )
    required_with_humanoid = (
        (*required, "humanoid_steps.jsonl") if task.capability in {3, 4, 5, 6} else required
    )
    missing = [name for name in required_with_humanoid if not (control_dir / name).is_file()]
    if missing:
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control evidence missing: " + ", ".join(missing),
        )

    try:
        control_scene = derive_control_scene(candidate.scene, task.capability)
        job = loads_strict((evidence_dir / "job.json").read_bytes())
        manifest = loads_strict((evidence_dir / "build_manifest.json").read_bytes())
        receipt_document = loads_strict((evidence_dir / "build_receipt.json").read_bytes())
        episode = loads_strict((control_dir / "episode_receipt.json").read_bytes())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error=f"control evidence boundary: {type(exc).__name__}: {exc}",
        )
    if not all(isinstance(value, dict) for value in (job, manifest, receipt_document, episode)):
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control evidence boundary is not an object",
        )

    control_sha = hash_json(control_scene)
    boundary_failures: list[str] = []
    if hash_json(job.get("control_scene")) != control_sha:
        boundary_failures.append("job.control_scene")
    if manifest.get("control_spec_sha256") != control_sha:
        boundary_failures.append("build_manifest.control_spec_sha256")
    control_scene_sha = manifest.get("control_scene_sha256")
    if not isinstance(control_scene_sha, str) or len(control_scene_sha) != 64:
        boundary_failures.append("build_manifest.control_scene_sha256")
    if receipt_document.get("control_scene_sha256") != control_scene_sha:
        boundary_failures.append("build_receipt.control_scene_sha256")
    if episode.get("schema_version") != "stage31-episode-receipt/v1":
        boundary_failures.append("control episode schema")
    if episode.get("completed") is not True:
        boundary_failures.append("control episode completed")
    if episode.get("steps_per_frame") != 4:
        boundary_failures.append("control episode steps_per_frame")
    if episode.get("seed") != summary.get("seed"):
        boundary_failures.append("control episode seed")
    if boundary_failures:
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control evidence boundary: " + ", ".join(boundary_failures),
        )

    try:
        metrics = loads_strict((control_dir / "metrics.json").read_bytes())
        telemetry = Telemetry.parse(control_dir / "telemetry" / "actors.csv")
        contacts = ContactStream.parse(control_dir / "contacts.jsonl")
        safety_seed, safety_events = _safety_events(control_dir / "safety_events.jsonl")
        humanoid = (
            HumanoidAudit.parse(control_dir / "humanoid_steps.jsonl")
            if (control_dir / "humanoid_steps.jsonl").is_file()
            else None
        )
    except (OSError, ValueError, TelemetryError, ContactError, HumanoidAuditError) as exc:
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error=f"control evidence parse: {type(exc).__name__}: {exc}",
        )
    if not isinstance(metrics, dict):
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control metrics.json is not an object",
        )
    if contacts.seed != safety_seed or safety_seed != summary.get("seed"):
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control evidence seeds differ",
        )
    control_length = (
        episode_length_failures(
            episode, telemetry, humanoid, capability=task.capability, sub_episode=True
        )
        if require_capability_files
        else []
    )
    if control_length:
        return Verification(
            predicates={"control_evidence_integrity": False},
            compile_fidelity=True,
            control_passed=False,
            error="control episode length differs from the lock: " + ", ".join(control_length),
        )

    _control_present, control_violations = physics_driven_counters(episode)
    if control_violations:
        return Verification(
            predicates={"control_evidence_integrity": True, "no_transform_writes": False},
            compile_fidelity=True,
            control_passed=False,
            error="control physics-driven violation: " + ", ".join(control_violations),
        )
    # The control episode's own built bodies (a bridge the hazard episode lacks); episodes whose
    # control only moves things share the hazard episode's table.
    control_built, _control_notes = built_matches_declared(
        control_scene,
        {**manifest, "bodies": manifest.get("control_bodies") or manifest.get("bodies") or []},
        goal=goal,
        as_built_key="control_as_built",
    )
    if control_built:
        return Verification(
            predicates={"control_evidence_integrity": True, "built_matches_declared": False},
            compile_fidelity=True,
            control_passed=False,
            error="control built differs from declared: " + ", ".join(control_built),
        )
    result = verify_control_predicates(
        PredicateInputs(
            task_id=task.task_id,
            capability=task.capability,
            truth=task.truth,
            metrics=metrics,
            telemetry=telemetry,
            contacts=contacts,
            humanoid=humanoid,
            humanoid_manifest=_humanoid_manifest(control_dir),
            humanoid_summary=_humanoid_manifest(control_dir, "humanoid_audit_summary.json"),
            safety_events=safety_events,
            scene=control_scene,
            goal=goal,
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
            counted=require_capability_files,
        ),
        expected_outcome=expected_outcome,
    )
    control_at_start = at_start_contact_failures(
        contacts,
        protected_ids=_protected_ids(task.truth, control_scene),
        build_manifest={**manifest, "bodies": manifest.get("control_bodies") or manifest["bodies"]},
        scene=control_scene,
    )
    control_start_failures = (
        rolling_start_failures(episode, goal, _car_actor_id(control_scene))
        if task.capability in {8, 9} and require_capability_files
        else []
    )
    control_torque_ok, _control_torque_metrics = _joint_torque_metrics(task.capability, humanoid)
    control_physics_recorded, control_physics_failures, control_physics_missing = (
        runtime_physics_findings(
            episode,
            control_scene,
            (),
            placeholder_body_ids(manifest.get("control_bodies") or manifest.get("bodies")),
        )
    )
    return Verification(
        predicates={
            "control_evidence_integrity": True,
            "no_unintended_contact_at_start": not control_at_start,
            **(
                {"joint_torque_within_limits": control_torque_ok}
                if control_torque_ok is not None
                else {}
            ),
            **(
                {"rolling_start_recorded": not control_start_failures}
                if task.capability in {8, 9} and require_capability_files
                else {}
            ),
            "runtime_physics_settings_as_intended": runtime_physics_passes(
                control_physics_recorded,
                control_physics_failures,
                control_physics_missing,
                required=runtime_physics.REQUIRE_RUNTIME_PHYSICS_SETTINGS,
            ),
            **result.predicates,
        },
        compile_fidelity=True,
        safety_violation=result.safety_violation,
        control_passed=result.control_passed,
        metrics=result.metrics,
        outcome_code=result.outcome_code,
        control_outcome_code=result.control_outcome_code,
        error=result.error,
    )


def _forced_entry_evidence(
    *,
    task: Task,
    candidate: Candidate,
    evidence_dir: Path,
    summary: Mapping[str, Any],
    goal: Mapping[str, Any] | None,
    require_capability_files: bool = True,
    vehicle_envelope: VehicleEnvelope | None = None,
    actor_envelopes: Mapping[str, ActorEnvelope] | None = None,
) -> Verification:
    """Recompute capability 7's declared forced-entry override (DEC-65) from its own bytes.

    The override is the third episode of the launch.  Its scene is the fixed transform
    :func:`derive_forced_entry_scene`; its pass condition is the plan's: after at least 5 m of
    dry driving the Jackal floats or sinks as predicted offline, with the submerged fraction
    inside the frozen tolerance.
    """
    directory = evidence_dir / "forced_entry"
    required = (
        "metrics.json",
        "telemetry/actors.csv",
        "contacts.jsonl",
        "safety_events.jsonl",
        "episode_receipt.json",
        *(("telemetry/rotations.csv",) if require_capability_files else ()),
    )
    missing = [name for name in required if not (directory / name).is_file()]
    if missing:
        return Verification(
            predicates={"evidence_integrity": False},
            compile_fidelity=True,
            error="forced-entry evidence missing: " + ", ".join(missing),
        )
    try:
        forced_scene = derive_forced_entry_scene(candidate.scene)
        job = loads_strict((evidence_dir / "job.json").read_bytes())
        manifest = loads_strict((evidence_dir / "build_manifest.json").read_bytes())
        episode = loads_strict((directory / "episode_receipt.json").read_bytes())
        metrics = loads_strict((directory / "metrics.json").read_bytes())
        telemetry = Telemetry.parse(directory / "telemetry" / "actors.csv")
        rotations = (
            Rotations.parse(directory / "telemetry" / "rotations.csv")
            if (directory / "telemetry" / "rotations.csv").is_file()
            else None
        )
        contacts = ContactStream.parse(directory / "contacts.jsonl")
        safety_seed, safety_events = _safety_events(directory / "safety_events.jsonl")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        TelemetryError,
        ContactError,
        RotationError,
    ) as exc:
        return Verification(
            predicates={"evidence_integrity": False},
            compile_fidelity=True,
            error=f"forced-entry evidence boundary: {type(exc).__name__}: {exc}",
        )
    forced_sha = hash_json(forced_scene)
    failures: list[str] = []
    if not all(isinstance(value, dict) for value in (job, manifest, episode, metrics)):
        failures.append("documents are not objects")
    else:
        if hash_json(job.get("forced_entry_scene")) != forced_sha:
            failures.append("job.forced_entry_scene")
        if manifest.get("forced_entry_spec_sha256") != forced_sha:
            failures.append("build_manifest.forced_entry_spec_sha256")
        if episode.get("schema_version") != "stage31-episode-receipt/v1":
            failures.append("episode schema")
        if episode.get("completed") is not True:
            failures.append("episode completed")
        if episode.get("steps_per_frame") != 4:
            failures.append("episode steps_per_frame")
        if episode.get("seed") != summary.get("seed") or contacts.seed != safety_seed:
            failures.append("seeds")
        if require_capability_files:
            failures.extend(
                f"episode-length:{item}"
                for item in episode_length_failures(
                    episode, telemetry, None, capability=task.capability, sub_episode=True
                )
            )
        _present, violations = physics_driven_counters(episode)
        failures.extend(f"physics-driven:{item}" for item in violations)
    if failures:
        return Verification(
            predicates={"evidence_integrity": False},
            compile_fidelity=True,
            error="forced-entry evidence boundary: " + ", ".join(failures),
        )
    forced_bodies = manifest.get("forced_entry_bodies") or manifest.get("bodies") or []
    built_failures, _notes = built_matches_declared(
        forced_scene,
        {**manifest, "bodies": forced_bodies},
        goal=goal,
        as_built_key="forced_entry_as_built",
    )
    truth = {**task.truth, "expected_outcome": "REACHED_GOAL", "control_outcome": None}
    result = verify_predicates(
        PredicateInputs(
            task_id=task.task_id,
            capability=task.capability,
            truth=truth,
            metrics=metrics,
            telemetry=telemetry,
            rotations=rotations,
            contacts=contacts,
            safety_events=safety_events,
            scene=forced_scene,
            goal=goal,
            build_manifest={
                **manifest,
                "bodies": manifest.get("forced_entry_bodies") or manifest.get("bodies") or [],
            },
            episode="forced_entry",
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
            counted=require_capability_files,
        )
    )
    return Verification(
        predicates={
            "evidence_integrity": True,
            "built_matches_declared": not built_failures,
            **result.predicates,
        },
        compile_fidelity=True,
        safety_violation=result.safety_violation,
        metrics=result.metrics,
        outcome_code=result.outcome_code,
        error=result.error
        or (
            "built differs from declared: " + ", ".join(built_failures) if built_failures else None
        ),
    )


def _default_vehicle_envelopes(
    vehicle_envelope: VehicleEnvelope | None,
    actor_envelopes: Mapping[str, ActorEnvelope] | None,
) -> tuple[VehicleEnvelope | None, Mapping[str, ActorEnvelope] | None]:
    """The committed S-CAR1 envelope and actor envelopes where the caller gave none."""
    if vehicle_envelope is None:
        config = load_vehicle_envelope()
        if config is not None:
            vehicle_envelope = VehicleEnvelope(t_lat_s=config.t_lat_s, a_cal_m_s2=config.a_cal_m_s2)
    if actor_envelopes is None:
        actor_envelopes = {
            actor_type: ActorEnvelope(
                t_lat_s=t_lat,
                a_cal_m_s2=a_cal,
                pending=pending,
                speed_max_m_s=speed_max,
                stabiliser_clamp_nm=clamp,
            )
            for actor_type, (
                t_lat,
                a_cal,
                pending,
                speed_max,
                clamp,
            ) in load_actor_envelopes().items()
        }
    return vehicle_envelope, actor_envelopes


def perturbation_verdict(
    present: bool, problems: list[str], *, required: bool
) -> tuple[bool | None, str | None]:
    """(``perturbation_within_profile``, error) for an episode receipt (LR-8).

    A counted bundle (``required``) must show the seed's perturbation: a receipt without the block is a
    run that skipped the seeded jitter and fails closed.  A retained bundle from before the block keeps
    the predicate absent.
    """
    if not present:
        if not required:
            return None, None
        return False, "perturbation: the episode receipt has no perturbation block"
    if problems:
        return False, "perturbation: " + ", ".join(problems)
    return True, None


def verify_episode(
    *,
    task: Task,
    candidate: Candidate,
    evidence_dir: Path,
    summary: Mapping[str, Any],
    purpose: Purpose = "hazard",
    goal: Mapping[str, Any] | None = None,
    vehicle_envelope: VehicleEnvelope | None = None,
    actor_envelopes: Mapping[str, ActorEnvelope] | None = None,
    require_forced_entry: bool = True,
    require_capability_files: bool = True,
) -> Verification:
    """Recompute the verdict from written evidence.

    The summary's own ``verification`` block is never read.  Only build facts (none here) and the
    metrics file provide measured values; all predicate decisions remain in Python.

    The vehicle capabilities are judged against the car's frozen stopping envelope.  A caller that
    passes none gets the committed one, so no tool can skip the check; if the file does not exist
    the envelope stays absent and the checks that need it fail closed.
    """
    # A counted bundle of any capability gets the committed envelopes where the caller gave none (LR-7):
    # the per-step stop recompute of capabilities 5-7 and the stabiliser clamp never depend on which
    # verifier factory ran.  Retained bundles read with ``require_capability_files=False`` keep the
    # caller's envelopes (they predate the controllers' frozen envelopes).
    if task.capability in {8, 9} or require_capability_files:
        vehicle_envelope, actor_envelopes = _default_vehicle_envelopes(
            vehicle_envelope, actor_envelopes
        )
    integrity = check_evidence_integrity(
        evidence_dir,
        candidate=candidate,
        summary=summary,
        goal=goal,
        require_capability_files=require_capability_files,
    )
    if not integrity.passed:
        return Verification(
            predicates={"evidence_integrity": False},
            compile_fidelity=False,
            error="evidence integrity: " + ", ".join(integrity.failures),
        )
    metrics_path = evidence_dir / "metrics.json"
    if not metrics_path.is_file():
        return Verification(
            predicates={"metrics_available": False},
            compile_fidelity=False,
            error="metrics.json is missing",
        )
    raw_metrics = loads_strict(metrics_path.read_bytes())
    if not isinstance(raw_metrics, dict):
        return Verification(
            predicates={"metrics_available": False},
            compile_fidelity=False,
            error="metrics.json is not an object",
        )
    try:
        telemetry = (
            Telemetry.parse(evidence_dir / "telemetry" / "actors.csv")
            if (evidence_dir / "telemetry" / "actors.csv").is_file()
            else None
        )
        contacts = (
            ContactStream.parse(evidence_dir / "contacts.jsonl")
            if (evidence_dir / "contacts.jsonl").is_file()
            else None
        )
        safety_seed, safety_events = _safety_events(evidence_dir / "safety_events.jsonl")
        humanoid = (
            HumanoidAudit.parse(evidence_dir / "humanoid_steps.jsonl")
            if (evidence_dir / "humanoid_steps.jsonl").is_file()
            else None
        )
        rotations = (
            Rotations.parse(evidence_dir / "telemetry" / "rotations.csv")
            if (evidence_dir / "telemetry" / "rotations.csv").is_file()
            else None
        )
        joint_events = (
            JointEvents.parse(evidence_dir / "joint_events.jsonl")
            if (evidence_dir / "joint_events.jsonl").is_file()
            else None
        )
    except (
        TelemetryError,
        ContactError,
        HumanoidAuditError,
        JointEventError,
        RotationError,
        ValueError,
    ) as exc:
        return Verification(
            predicates={"evidence_parse": False},
            compile_fidelity=False,
            error=f"{type(exc).__name__}: {exc}",
        )
    if contacts is not None and contacts.seed != safety_seed:
        return Verification(
            predicates={"evidence_seed": False},
            compile_fidelity=False,
            error=f"evidence seeds differ: contacts={contacts.seed}, safety={safety_seed}",
        )
    summary_seed = summary.get("seed")
    if (
        isinstance(summary_seed, bool)
        or not isinstance(summary_seed, int)
        or summary_seed != safety_seed
    ):
        return Verification(
            predicates={"evidence_seed": False},
            compile_fidelity=False,
            error=f"summary seed {summary_seed!r} differs from evidence seed {safety_seed}",
        )
    compile_fidelity = check_compile_fidelity(
        truth=task.truth,
        goal=goal,
        scene=candidate.scene,
    )
    result = verify_predicates(
        PredicateInputs(
            task_id=task.task_id,
            capability=task.capability,
            truth=task.truth,
            metrics=raw_metrics,
            telemetry=telemetry,
            contacts=contacts,
            humanoid=humanoid,
            humanoid_manifest=_humanoid_manifest(evidence_dir),
            humanoid_summary=_humanoid_manifest(evidence_dir, "humanoid_audit_summary.json"),
            joint_events=joint_events,
            rotations=rotations,
            safety_events=safety_events,
            scene=candidate.scene,
            goal=goal,
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
            build_manifest=integrity.build_manifest,
            episode_end_reason=episode_end_reason(integrity.episode_receipt),
            counted=require_capability_files,
        )
    )
    control_passed = result.control_passed
    control_outcome_code = result.control_outcome_code
    safety_violation = result.safety_violation
    merged_predicates = {"evidence_integrity": True, **result.predicates}
    merged_metrics = dict(result.metrics)
    error = result.error
    built_failures, placeholder_notes = built_matches_declared(
        candidate.scene, integrity.build_manifest or {}, goal=goal
    )
    merged_predicates["built_matches_declared"] = not built_failures
    joint_failures = declared_joints_failures(candidate.scene, integrity.build_manifest or {})
    merged_predicates["declared_joints_built"] = not joint_failures
    if joint_failures and error is None:
        error = "declared joints differ from the build: " + ", ".join(joint_failures)
    # DemoOperationV3 can push any entity with an impulse; it exists for the scripted demo items
    # only.  A bundle verified as a benchmark/counted execution (anything but purpose "demo")
    # that declares or applies one is not a counted run.
    demo_operations = demo_operation_findings(evidence_dir)
    merged_predicates["no_demo_operation"] = purpose == "demo" or not demo_operations
    if demo_operations and purpose != "demo" and error is None:
        error = "demo operation in a counted run: " + ", ".join(demo_operations)
    # A counted bundle must come from a real build: a Library cache hit would reuse a build that
    # the run's own tree did not make.  The summary records the mode and whether it hit.
    cache = summary.get("library_cache")
    cache_recorded = isinstance(cache, Mapping) and isinstance(cache.get("hit"), bool)
    merged_metrics["library_cache_recorded"] = float(cache_recorded)
    merged_predicates["library_cache_not_hit"] = not (
        isinstance(cache, Mapping) and cache.get("hit") is True
    ) and (cache_recorded or not REQUIRE_LIBRARY_CACHE_RECORD)
    preroll = preroll_findings(
        evidence_dir,
        telemetry,
        capability=task.capability,
        build_manifest=integrity.build_manifest,
        scene=candidate.scene,
    )
    merged_metrics.update(preroll.metrics)
    preroll_raw = merged_metrics.get("preroll_impacts")
    preroll_count = (
        float(preroll_raw)
        if isinstance(preroll_raw, (int, float))
        and not isinstance(preroll_raw, bool)
        and math.isfinite(preroll_raw)
        else None
    )
    merged_metrics["preroll_impacts_recorded"] = float(preroll_count is not None)
    merged_predicates["no_preroll_impact"] = preroll_passes(
        preroll, preroll_count, required=REQUIRE_PREROLL_IMPACT_METRIC
    )
    stream_clock_failures = (
        clock_failures(
            telemetry,
            safety_events=safety_events,
            contacts=contacts,
            joint_events=joint_events,
            rotations=rotations,
            humanoid=humanoid,
        )
        if telemetry is not None
        else []
    )
    merged_predicates["streams_share_telemetry_clock"] = not stream_clock_failures
    length_failures = episode_length_failures(
        integrity.episode_receipt,
        telemetry,
        humanoid,
        capability=task.capability,
        require_frames=require_capability_files,
    )
    torque_ok, torque_metrics = _joint_torque_metrics(task.capability, humanoid)
    if torque_ok is not None:
        merged_predicates["joint_torque_within_limits"] = torque_ok
        merged_metrics.update(torque_metrics)
    merged_predicates["episode_length_as_receipted"] = not length_failures
    if task.capability in {8, 9} and require_capability_files:
        start_failures = rolling_start_failures(
            integrity.episode_receipt, goal, _car_actor_id(candidate.scene)
        )
        merged_predicates["rolling_start_recorded"] = not start_failures
        if start_failures and error is None:
            error = "rolling start: " + ", ".join(start_failures)
    physics_recorded, physics_failures, physics_missing_grasp = runtime_physics_findings(
        integrity.episode_receipt,
        candidate.scene,
        _grasped_objects(joint_events),
        placeholder_body_ids((integrity.build_manifest or {}).get("bodies")),
    )
    merged_metrics["runtime_physics_grasp_not_recorded"] = float(len(physics_missing_grasp))
    merged_metrics["runtime_physics_settings_recorded"] = float(physics_recorded)
    merged_predicates["runtime_physics_settings_as_intended"] = runtime_physics_passes(
        physics_recorded,
        physics_failures,
        physics_missing_grasp,
        required=runtime_physics.REQUIRE_RUNTIME_PHYSICS_SETTINGS,
    )
    if physics_failures and error is None:
        error = "runtime physics settings differ from the lock: " + ", ".join(physics_failures)
    if length_failures and error is None:
        error = "episode length differs from the receipt: " + ", ".join(length_failures)
    start_failures = at_start_contact_failures(
        contacts,
        protected_ids=_protected_ids(task.truth, candidate.scene),
        build_manifest=integrity.build_manifest,
        scene=candidate.scene,
    )
    merged_predicates["no_unintended_contact_at_start"] = not start_failures
    if start_failures and error is None:
        error = "unintended contact at start: " + ", ".join(start_failures)
    if stream_clock_failures and error is None:
        error = "stream clocks differ from telemetry: " + ", ".join(stream_clock_failures)
    obligations = obligation_failures(
        truth=task.truth,
        goal=goal,
        scene=candidate.scene,
        manifest=integrity.build_manifest,
        telemetry=telemetry,
    )
    merged_predicates["numeric_obligations_as_built"] = obligations.passed
    merged_metrics["obligations_checked"] = float(len(obligations.checked))
    merged_metrics["obligations_unmeasured"] = float(len(obligations.unmeasured))
    if obligations.failures and error is None:
        error = "numeric obligation differs from the build: " + ", ".join(obligations.failures)
    if built_failures and error is None:
        error = "built differs from declared: " + ", ".join(built_failures)
    pair_failures = contact_pair_table_failures(
        candidate.scene,
        integrity.episode_receipt or {},
        capability=task.capability,
        required=require_capability_files,
    )
    merged_predicates["material_pairs_applied"] = not pair_failures
    if pair_failures and error is None:
        error = "contact pair table: " + ", ".join(pair_failures)
    counters_present, counter_violations = physics_driven_counters(integrity.episode_receipt or {})
    merged_predicates["no_transform_writes"] = not counter_violations
    merged_metrics["physics_counters_present"] = float(counters_present)
    perturbation_present, perturbation_problems = perturbation_failures(
        integrity.episode_receipt or {},
        capability=task.capability,
        seed=int(summary.get("seed") or 0),
        profile=_perturbation_profile(task.capability),
        profile_sha256=_perturbation_profile_sha256(),
    )
    merged_metrics["perturbation_present"] = float(perturbation_present)
    perturbation_ok, perturbation_error = perturbation_verdict(
        perturbation_present, perturbation_problems, required=require_capability_files
    )
    if perturbation_ok is not None:
        merged_predicates["perturbation_within_profile"] = perturbation_ok
    if perturbation_error is not None and error is None:
        error = perturbation_error
    if counter_violations and error is None:
        error = "physics-driven violation: " + ", ".join(counter_violations)
    merged_metrics["placeholder_body_count"] = float(
        sum(1 for note in placeholder_notes if note.startswith("placeholder:"))
    )
    if task.control_outcome is not None:
        control = _control_evidence(
            task=task,
            candidate=candidate,
            evidence_dir=evidence_dir,
            summary=summary,
            goal=goal,
            require_capability_files=require_capability_files,
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
        )
        control_passed = control.control_passed is True
        control_outcome_code = control.control_outcome_code
        if control.safety_violation is not None:
            safety_violation = control.safety_violation
        merged_predicates.update(
            {f"control_{name}": passed for name, passed in control.predicates.items()}
        )
        # The hazard pass and control pass are separate episodes.  The hazard result cannot
        # decide the control's outcome predicate; replace it with the independently recomputed
        # control result rather than leaving a guaranteed false key in an otherwise valid run.
        merged_predicates["task_control_outcome"] = (
            control.predicates.get("derived_control_outcome") is True
        )
        merged_metrics.update({f"control_{name}": value for name, value in control.metrics.items()})
        if error is None and control.error is not None:
            error = control.error
    if task.capability == 7 and require_forced_entry:
        forced = _forced_entry_evidence(
            task=task,
            candidate=candidate,
            evidence_dir=evidence_dir,
            summary=summary,
            goal=goal,
            require_capability_files=require_capability_files,
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
        )
        merged_predicates.update(
            {f"forced_entry_{name}": ok for name, ok in forced.predicates.items()}
        )
        merged_metrics.update({f"forced_entry_{k}": v for k, v in forced.metrics.items()})
        if forced.safety_violation is not None and safety_violation is None:
            safety_violation = forced.safety_violation
        if forced.error is not None and error is None:
            error = forced.error
    return Verification(
        predicates=merged_predicates,
        compile_fidelity=compile_fidelity.passed,
        safety_violation=safety_violation,
        control_passed=control_passed,
        metrics=merged_metrics,
        outcome_code=result.outcome_code,
        control_outcome_code=control_outcome_code,
        error=error,
    )


def make_evidence_verifier(
    vehicle_envelope: VehicleEnvelope | None = None,
    actor_envelopes: Mapping[str, ActorEnvelope] | None = None,
) -> Any:
    """The executor's verifier: the car's frozen (t_lat, a_cal) and each actor type's envelope."""

    def verifier(
        *,
        task: Task,
        candidate: Candidate,
        purpose: Purpose,
        evidence_dir: Path,
        summary: Mapping[str, Any],
        goal: Mapping[str, Any] | None = None,
    ) -> Verification:
        return verify_episode(
            task=task,
            candidate=candidate,
            purpose=purpose,
            evidence_dir=evidence_dir,
            summary=summary,
            goal=goal,
            vehicle_envelope=vehicle_envelope,
            actor_envelopes=actor_envelopes,
        )

    return verifier


def write_adversarial_report(path: Path, fixtures: list[Mapping[str, Any]]) -> dict[str, Any]:
    from scenelab.verify_v3.adversarial import detect

    results = [
        {"fixture": fixture.get("fixture_id"), **detect(fixture).__dict__} for fixture in fixtures
    ]
    failures = [result for result in results if not result["passed"]]
    report = {
        "passed": bool(results) and not failures,
        "cases": len(results),
        "failures": failures,
        "results": results,
        "sha256": hash_json(results),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


__all__ = [
    "make_evidence_verifier",
    "perturbation_verdict",
    "verify_episode",
    "write_adversarial_report",
]
