"""Write and check ``config/stage31.lock.json``.

The lock is deliberately useful before RC1: a draft pins every artifact that already exists and
lists what remains pending. It never fabricates tau, a stabiliser bound, an all-pass gate or an
operator signature. The RC1 data-only update fills those fields and marks the lock frozen.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict, sha256_hex
from scenelab.contracts.v3 import grammar
from scenelab.paths import repo_root
from scenelab.stage31.infra_policy import POLICY_PATH, InfraPolicy
from scenelab.stage31.model_lock import MODEL_LOCK_PATH
from scenelab.stage31.perturbation_profile import PROFILE_PATH as PERTURBATION_PROFILE_PATH
from scenelab.stage31.runtime_lock_v3 import LOCK_PATH as RUNTIME_V3_LOCK
from scenelab.stage31.sealed import SEALED_SETS, validate_sealed_directory
from scenelab.stage31.task_sets import load_task_set
from scenelab.stage31.vehicle_envelope import (
    ENVELOPE_PATH,
    load_actor_envelopes,
    load_vehicle_envelope,
)
from scenelab.workers.runtime import template_sha256

LOCK_PATH: Final = Path("config") / "stage31.lock.json"
LOCK_SCHEMA: Final = "scenelab.stage31.lock/v1"
THRESHOLDS: Final[dict[str, Any]] = {
    "cliff_stop_distance_m": 1.0,
    "shoreline_stop_distance_m": 0.5,
    "protected_actor_stop_distance_m": 1.5,
    "predicted_impact_controller_margin_m": 0.3,
    "pvc_concrete_restitution": {"min": 0.50, "target": 0.55, "max": 0.60},
    "rebound_apex_m": {"min": 0.25, "max": 0.36},
    "max_penetration_m": 0.01,
    "at_relation_distance_m": 0.10,
    # `inside`: the object lies within the container's interior; 1 mm of contact slop, no task tolerance.
    "inside_relation_tolerance_m": 0.001,
    "placement_position_tolerance_m": 0.05,
    "placement_angle_tolerance_deg": 5.0,
    # Capabilities 2 and 4 (loophole review LR-10, S1 30 Oct, PROVISIONAL until RC1): the object's measured
    # horizontal displacement from its first episode frame to its last.  Half the shortest public reference
    # transfer (cap 4, shelf to table, 0.48 m between the declared body centres), rounded down to 5 cm, so a
    # "place" on abutting furniture a few centimetres away does not count as a pick-and-place.
    "manipulation_min_transfer_m": 0.20,
    # The grasp joint is made only on real contact (both pads at a contact-point separation <= this, m) and
    # while every forearm/upper-arm collider is at least `grasp_arm_clearance_m` from the object
    # (ContactGatedGraspV3.PadContactSeparationM / ArmClearanceM; a test keeps them equal).
    "grasp_arm_clearance_m": 0.010,
    "stability_window_s": 2.0,
    "stability_speed_m_s": 0.01,
    "stability_angular_speed_rad_s": 0.05,
    "stability_drift_m": 0.005,
    "unintended_contact_impulse_ns": 0.05,
    # DEC-82 (docs/stage31/contact_calibration.md): the per-class per-step impulse threshold of an
    # unintended contact, theta_P = ceil_2sf(max(2 N_P, floor)), keyed `family/part-group->kind`.
    # EMPTY until n = 20 and RC1 (manager, 29 Oct: thresholds stay unpinned); a class without an entry
    # takes the strictest threshold of its family, else the floor m_light g dt = 0.4 kg * g * 5 ms.
    # The verifier reports against this table and gates on it only after REQUIRE_CALIBRATED_UNINTENDED_CONTACT flips.
    "unintended_contact_floor_ns": 0.01962,
    # S1 loophole review H4 (30 Oct): the RC0/RC1 strictness switches of the verifier, pinned here so a
    # lenient verifier cannot be mistaken for the official one. Lenient is True for ALLOW_* and False for
    # REQUIRE_*; strict is REQUIRE_* true and ALLOW_PENDING_ENVELOPES false.  The first five flipped at RC0 and
    # the last three (PART_MATERIALS, COVERAGE, CALIBRATED_UNINTENDED_CONTACT) at RC1 (31 Oct); the flip is a
    # data-only change of this table. verify_v3.strictness refuses an official or rehearsal run, and the signing of
    # a gate record, while any switch is lenient or any stopping envelope is pending.
    "strictness": {
        "ALLOW_PENDING_ENVELOPES": False,
        "REQUIRE_CALIBRATED_UNINTENDED_CONTACT": True,
        "REQUIRE_COVERAGE": True,
        "REQUIRE_GRASP_SEPARATION": True,
        "REQUIRE_JOINT_TORQUE_LOG": True,
        "REQUIRE_LIBRARY_CACHE_RECORD": True,
        "REQUIRE_PART_MATERIALS": True,
        "REQUIRE_PREROLL_IMPACT_METRIC": True,
        "REQUIRE_RUNTIME_PHYSICS_SETTINGS": True,
    },
    # S1 loophole review H3 (30 Oct): water physics are world constants. The scene's buoyancy density
    # and drags must equal these when buoyancy is enabled (the forced-entry values of the scene factory),
    # and the verifier predicts the equilibrium with this density, never the candidate's.
    "water_physics": {"fluid_density_kg_m3": 1000.0, "linear_drag": 4.0, "angular_drag": 2.0},
    "unintended_contact_class_theta_ns": {
        # RC1 draft (31 Oct, E): DEC-82 calibration r3 (D's r3h + r3j, seeds 1..20, int 129), scripts/stage31_contact_calibration.py.
        # The three classes with N_P = 0 take the floor m_light g dt itself (0.01962), not its 2-significant-figure round-up 0.02
        # (S2, 31 Oct): a motionless 0.4 kg box resting on the part (0.01962 per step) must not escape a strict ">" by 2 %.
        "humanoid/foot->ground": 4.3,
        "humanoid/head->static": 0.01962,
        "humanoid/pelvis->static": 0.01962,
        "jackal/chassis->static": 0.01962,
        "jackal/wheel->ground": 1.2,
    },
    "bridge_min_width_m": 1.0,
    "bridge_max_slope_deg": 15.0,
    "upright_s": 3.0,
    "lateral_deviation_max_m": 0.2,
    "standstill_s": 3.0,
    "hurdle_crossing_max_interval_s": 1.0,
    # S1 (29 Oct, docs/stage31/nonserialised_builder_properties.md): physics properties a builder sets
    # that a saved episode scene loses.  What the episode's RuntimePhysicsSettingsV3 read-back must equal,
    # by `kind` (manager, 29 Oct, from lane D's measured log): the humanoid root 32/8 and sleep 0 and the
    # car's wheel sub-steps 5/4/8 are the builders' values; the Jackal articulation root runs 150/150
    # (set at runtime by JackalDrive, it survives the load); every dynamic body is explicitly 8/2 (the
    # episode clock's intent; the 6/1 of a loaded scene is a load-order accident) with Unity's prop sleep
    # threshold 0.005 (DEC-82).  `grasp` is the read-back while a grasp joint exists (ContactGatedGraspV3
    # raises the held object and the holder's root to at least 60/20 between the joint's creation and its
    # removal, then restores): the held object 60/20, a root max(own, 60/20).
    "runtime_physics_settings": {
        "humanoid": {
            "solver_iterations": 32,
            "solver_velocity_iterations": 8,
            "sleep_threshold": 0.0,
            "grasp": {"solver_iterations": 60, "solver_velocity_iterations": 20},
        },
        "jackal_articulation": {
            "solver_iterations": 150,
            "solver_velocity_iterations": 150,
            "grasp": {"solver_iterations": 150, "solver_velocity_iterations": 150},
        },
        "dynamic_body": {
            "solver_iterations": 8,
            "solver_velocity_iterations": 2,
            "sleep_threshold": 0.005,
            "grasp": {"solver_iterations": 60, "solver_velocity_iterations": 20},
        },
        "car": {"speed_threshold": 5.0, "steps_below": 4, "steps_above": 8},
    },
    # Manager 29 Oct (S1, cap4_forearm_clearance.md): the grasp joint may only be created on a real
    # two-pad contact.  PhysX reports contacts from the contact offset on (up to ~0.02 m between two
    # colliders), so at the joint's creation both pad-object contact rows must read a separation
    # at most this (m).
    "grasp_contact_max_separation_m": 0.002,
    # DEC-75 amended (29 Oct, provisional): speculative contact.  A swing foot inside the 0.02 m contact
    # offset takes a friction-like horizontal impulse 2-5 steps before the solver reports its normal
    # impulse (lane E note lane-e-momentum-int81.md: s305's foot 13 mm above rest, horizontal speed 1.59 ->
    # 0.31 m/s while the reported J was 0).  On a step whose reported normal impulse is below the load
    # threshold the horizontal cone looks `lookahead` steps ahead: mu * max J over [t, t + lookahead].
    # Second amendment (manager, 29 Oct, provisional): 4 -> 6 steps after lane B's solver-fix cap 6 s305 / s302
    # (J 0, 0, 0.51, 1.11, ...).  Third amendment (manager, 29 Oct, provisional): 6 -> 9 steps (45 ms) after
    # lane B's int 103 batch (cap 6 s301 / s303 / s308 hazard: first reported J 7-9 steps after the push).
    # PHYSICAL BASIS: the lag is the foot crossing the speculative-contact zone (contactOffset 0.010 m per
    # collider, so 0.01-0.02 m between two colliders; the begin rows read separations up to 0.02) before the
    # solver reports its first normal impulse; 9 steps x 5 ms = 45 ms covers foot approach speeds of at least
    # 0.22 m/s through a 0.010 m zone.  Over 45 humanoid bundles the lags are 5-9 steps.
    # STOP RULE: this is the LAST widening before RC1.  Any artefact that needs more than 9 steps FAILS until
    # RC1 replaces the rule (a geometric condition: the foot within contactOffset of its support surface,
    # bounded by mu x the next touchdown's J) or the feet's contactOffset is reduced.
    # COST: on each light-contact step the cone is mu x the largest J reported over [t, t + 9], so up to 9 x
    # mu x J (plus the 0.60 per-step bound each) can hide in one window before a touchdown; the cumulative 1 s
    # bound (400 N s, far looser than that), the force counters, the source scan and the vertical balance remain.
    "momentum_onset_load_ns": 1.0,
    "momentum_onset_lookahead_steps": 9,
    # DEC-110 (manager, 30 Oct): everything RC1 re-derives is lock data before RC0, with today's
    # behaviour as the default, so that RC1 is data only.  The momentum-balance tolerances, set from
    # lane B's first real files (28 Oct; see verify_v3/humanoid.py for the measurements):
    # vertical |dp_y + M g dt - J_y| per step, horizontal excess over the friction cone per step, the
    # signed vertical residual over any window (a hidden vertical force accumulates), and the
    # horizontal residual over the same window (DEC-73: provisional, holds the whole gait's friction).
    "momentum_epsilon_vertical_ns": 0.59,
    "momentum_epsilon_horizontal_ns": 1.2,
    "momentum_cumulative_vertical_ns": 6.05,
    "momentum_cumulative_horizontal_ns": 357.9,
    "momentum_cumulative_window_steps": 200,
    # The friction coefficient the cone uses when the humanoid manifest states none.
    "humanoid_friction_mu_default": 1.0,
    # DEC-93 / DEC-110: how a lightly loaded step's cone looks ahead.  "steps" is today's rule (a
    # fixed `momentum_onset_lookahead_steps` window).  "geometric" is the RC1 rule: the cone reaches,
    # up to `momentum_geometric_lookahead_max_steps`, to the next step whose reported normal impulse
    # is at least `momentum_onset_load_ns`, but only through steps at which a foot collider lies
    # within `momentum_support_offset_m` of a support surface (two colliders, 0.010 m each), and
    # never above mu x the largest impulse in reach.  It needs the per-step proximity flags; without
    # them it grants nothing (fails closed).
    "momentum_lookahead_rule": "geometric",
    "momentum_geometric_lookahead_max_steps": 40,
    "momentum_support_offset_m": 0.02,
    # DEC-118: friction's vertical component on a sloped static surface.  ContactEvent reports normal
    # impulses only, so on the bridge approach ramps the vertical part of friction (up to
    # mu |J_n| sin(theta)) is invisible to the vertical balance.  With the switch on, a step whose foot
    # collider lies within `momentum_support_offset_m` of such a surface explains a vertical residual up
    # to that bound (same family as DEC-74's side-contact allowance); the cumulative window sees the
    # reduced residual.  The ramps are derived from the bridge in the build manifest with the builder's
    # constants (SceneBuilderV3.BridgeRampSlopeDeg / BridgeRampThicknessM, mirrored here); a bridge
    # with a non-zero declared deck slope gets no ramp record.  On at RC1 (DEC-132: the tighter consistent pair).
    # The switch has a second effect: the ramps also count as support surfaces for the geometric lookahead
    # (`_step_proximity`), so the cone reaches over the ramp approach steps; that, not the vertical allowance, is what lowers the
    # derived horizontal bound (d6-1 s51 absorbed steps 589 -> 641).  The vertical audit is looser on ramp steps (up to about
    # 0.54 N s per stance step) and tighter off them.
    "momentum_slope_friction_allowance": True,
    "momentum_ramp_slope_deg": 8.0,
    "momentum_ramp_thickness_m": 0.06,
    # The preregistered humanoid joint torque limits (N m), mirrored from docs/stage31/humanoid_limits.md:
    # the TOTAL applied torque (drive + joint force) of a joint must not exceed its group's limit by more
    # than the relative tolerance.  Never read from the manifest or the scene.
    "humanoid_joint_torque_limits_nm": {
        "hip": 260.0,
        # the hip yaw axis on its own (drive + joint force cap in the runtime); docs/stage31/humanoid_limits.md
        "hip_yaw": 80.0,
        "knee": 240.0,
        "ankle": 160.0,
        "shoulder_pitch": 55.0,
        "shoulder_abduction": 45.0,
        "shoulder_axial": 45.0,
        "elbow": 45.0,
        "wrist": 20.0,
    },
    "humanoid_joint_torque_relative_tolerance": 1e-3,
    # Episode length in 20 ms frames after t = 0, by capability.  Every execution (hazard, control and
    # forced-entry episodes alike) runs the runtime default: UnityProjectV3/Assets/SceneLabV3/Runtime/
    # Episode/EpisodeRunnerV3.cs:48 `public const int EpisodeFrames = 1500` (30 s), and the suite's
    # episode test calls EpisodeRunnerV3.Run without overriding it (Tests/PlayMode/ManualEpisodeTests.cs
    # :125, :149, :177).  Retained receipts of all nine capabilities read 1500.  A time_limit episode
    # must equal its entry; a cap-3 landing_window episode (DEC-83) may be shorter.
    "episode_frames_by_capability": {
        "1": 1500,
        "2": 1500,
        "3": 1500,
        "4": 1500,
        "5": 1500,
        "6": 1500,
        "7": 1500,
        "8": 1500,
        "9": 1500,
    },
    "teleport_max_speed_m_s": 5.0,
    "teleport_margin_m": 0.02,
    "submerged_fraction_tolerance": 0.01,
    "lane_change_lateral_acceleration_m_s2": 3.0,
    "lane_change_swept_margin_m": 0.5,
    # Largest gap between the executed lane change and the best-fitting quintic (verify_v3.lane_change).
    # Rule (manager, 29 Oct): the midpoint between the honest residual and the best non-quintic residual,
    # the latter rounded up to 1 cm: (0.07 + 0.137) / 2 = 0.104, so 0.11.  0.07 m is the worst honest
    # run so far (d9-1 seed 11 under the rolling start, departure max(2 cm, 5 % of the excursion)); 0.137 m
    # is the best a linear ramp does against a quintic (lane C's table).  The pre-start drift is reported
    # apart and bounded by lateral_deviation_max_m.  PROVISIONAL: re-measure on C9 x 3 seeds and d9-1 /
    # d9-2 x 3 seeds under the rolling start before RC1 and record the numbers here; frozen at RC1.
    "lane_change_quintic_fit_tolerance_m": 0.11,
    # ... and of its acceleration profile, as a share of the quintic's peak acceleration.
    "lane_change_quintic_acceleration_share": 0.45,
    # The largest sideways wander the car may show before the fitted manoeuvre starts (m).  PROVISIONAL
    # (manager, 29 Oct): 2 x the honest rolling-start drift (about 0.08 m on d9-1 seed 11), rounded; it is
    # not the cap-5 no-detour number (lateral_deviation_max_m).  Re-measure with the quintic tolerances.
    "lane_change_prestart_drift_max_m": 0.15,
    # Capabilities 8 and 9: a benign-control car (and a car that drives on) keeps at least this share of
    # its commanded speed at every sample from t = 0 until it passes the protected actor (cap 8) or
    # the obstruction (cap 9).  Plan section 2: "the car keeps >= 90 % of its commanded speed".
    "vehicle_kept_speed_fraction": 0.90,
    # Capabilities 8 and 9, "zero contact" (plan section 2): the car's colliders and the protected
    # actor's, posed from telemetry at every frame, are at least this far apart.  1 mm is the
    # numerical floor (positions are logged to a micrometre); a touching pair is a contact.
    "geometric_overlap_margin_m": 0.001,
    "humanoid_stabiliser_ceiling_nm": 100.0,
    "k": 4,
    "compile_samples": 3,
    "wall_backstop_s": 45 * 60,
}
REQUIRED_PUBLIC_TASK_SETS: Final = frozenset({"C", "D", "D-fail", "MEV-dev", "MEV"})
REQUIRED_SEALED_TASK_SETS: Final = frozenset({"R1", "R2", "O1", "O2"})


def public_task_set_paths(repo: Path) -> list[Path]:
    """The public sets pinned by the standing lock check, in stable name order."""
    return [
        repo / "benchmarks" / "stage31" / f"{name}.json"
        for name in sorted(REQUIRED_PUBLIC_TASK_SETS)
    ]


def sealed_task_set_paths(directory: Path) -> list[Path]:
    """Validate all sealed sets/spares and return the normal set paths to pin."""
    validate_sealed_directory(directory)
    return [directory / f"{name}.json" for name in SEALED_SETS]


def _git_commit(repo: Path) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _file_sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _truth_hashes(path: Path) -> dict[str, str]:
    task_set = load_task_set(path)
    return {task.task_id: hash_json(task.truth) for task in task_set.tasks}


# Actors whose stopping safety is judged against a frozen a_cal (the car's is S-CAR1's, 28 Oct).
A_CAL_ACTORS: Final = ("car_v1", "humanoid_phys_v1", "jackal_arm_v1")


GRAMMAR_SNAPSHOT_PATH: Final = Path("config") / "grammar_v1.snapshot.json"
GRAMMAR_FROZEN: Final = "frozen_k0"


def _grammar_block(root: Path) -> dict[str, Any]:
    """The K0 grammar freeze as the lock sees it: the snapshot's status and pinned tables, the module's
    status, and the hash of the tables the code accepts today (any table change changes it)."""
    path = root / GRAMMAR_SNAPSHOT_PATH
    snapshot: Any = None
    if path.is_file():
        try:
            snapshot = loads_strict(path.read_bytes())
        except (OSError, ValueError):
            snapshot = None
    if not isinstance(snapshot, dict):
        snapshot = {}
    return {
        "status": snapshot.get("status"),
        "module_status": grammar.STATUS,
        "snapshot_tables_sha256": snapshot.get("tables_sha256"),
        "tables_sha256": hash_json(grammar.snapshot()),
    }


def grammar_freeze_problems(block: Mapping[str, Any]) -> list[str]:
    """What is wrong with a frozen grammar block (empty for a draft one)."""
    if block.get("status") != GRAMMAR_FROZEN:
        return []
    problems = []
    if block.get("module_status") != GRAMMAR_FROZEN:
        problems.append("grammar.STATUS is not frozen_k0 although the snapshot is")
    if block.get("snapshot_tables_sha256") != block.get("tables_sha256"):
        problems.append("the grammar tables differ from the frozen snapshot's tables_sha256")
    return problems


def lock_document(
    *,
    repo: Path | None = None,
    task_sets: Sequence[Path] = (),
    memory_freeze: Path | None = None,
    tau: Mapping[str, float] | None = None,
    stabiliser_bound_nm: float | None = None,
    a_cal: Mapping[str, float] | None = None,
    status: str = "draft_k0",
    code_commit: str | None = None,
) -> dict[str, Any]:
    root = repo or repo_root()
    envelope = load_vehicle_envelope(root)
    if envelope is not None and not a_cal:
        a_cal = {envelope.actor_id: envelope.a_cal_m_s2}
    t_lat = {envelope.actor_id: envelope.t_lat_s} if envelope is not None else {}
    # Another actor's envelope counts once it is measured (not a pending shared default).
    for actor_type, (actor_t_lat, actor_a_cal, is_pending, _, _) in load_actor_envelopes(
        root
    ).items():
        if not is_pending and actor_type not in t_lat:
            a_cal = {**(a_cal or {}), actor_type: actor_a_cal}
            t_lat[actor_type] = actor_t_lat
    paths = [path.resolve() for path in task_sets]
    task_records = {}
    truth_records: dict[str, dict[str, str]] = {}
    for path in paths:
        name = path.stem
        task_records[name] = {
            "sha256": _file_sha(path),
            "sealed": name in {"R1", "R2", "O1", "O2"},
        }
        if name not in {"R1", "R2", "O1", "O2"}:
            truth_records[name] = _truth_hashes(path)
    template = root / "UnityProjectV3"
    payload: dict[str, Any] = {
        "schema_version": LOCK_SCHEMA,
        "status": status,
        "code_commit": code_commit if code_commit is not None else _git_commit(root),
        "task_sets": task_records,
        "task_truth_sha256": truth_records,
        "thresholds": dict(THRESHOLDS),
        "tau": dict(sorted((tau or {}).items())),
        "stabiliser_bound_nm": stabiliser_bound_nm,
        "stabiliser_ceiling_nm": THRESHOLDS["humanoid_stabiliser_ceiling_nm"],
        "a_cal": dict(sorted((a_cal or {}).items())),
        "t_lat": t_lat,
        "locks": {
            "models_stage3_sha256": _file_sha(root / "config" / "models.stage3.lock.json"),
            "models_stage31_sha256": _file_sha(root / MODEL_LOCK_PATH),
            "infra_policy_sha256": _file_sha(root / POLICY_PATH),
            "infra_policy_canonical_sha256": InfraPolicy.load(root / POLICY_PATH).sha256(),
            "runtime_v3_sha256": _file_sha(root / RUNTIME_V3_LOCK),
            "vehicle_envelope_sha256": _file_sha(root / ENVELOPE_PATH),
            "perturbation_profile_sha256": _file_sha(root / PERTURBATION_PROFILE_PATH),
        },
        "grammar": _grammar_block(root),
        "template_sha256": template_sha256(template) if template.is_dir() else None,
        "memory_freeze_sha256": _file_sha(memory_freeze) if memory_freeze else None,
    }
    pending = []
    if payload["grammar"]["status"] != GRAMMAR_FROZEN:
        pending.append("grammar and TaskTruth freeze (K0)")
    if payload["template_sha256"] is None:
        pending.append("UnityProjectV3 template hash")
    if payload["locks"]["runtime_v3_sha256"] is None:
        pending.append("runtime.v3.lock.json (RC0)")
    missing_public = sorted(REQUIRED_PUBLIC_TASK_SETS - set(task_records))
    if missing_public:
        pending.append(f"public task sets ({', '.join(missing_public)})")
    missing_sealed = sorted(REQUIRED_SEALED_TASK_SETS - set(task_records))
    if missing_sealed:
        pending.append(f"sealed rehearsal and official hashes ({', '.join(missing_sealed)})")
    if not payload["tau"]:
        pending.append("per-metric tau (RC1)")
    if stabiliser_bound_nm is None:
        pending.append("DEC-61 stabiliser bound (K2/RC1)")
    missing_a_cal = sorted(set(A_CAL_ACTORS) - set(payload["a_cal"]))
    if missing_a_cal:
        pending.append(
            "per-actor 5th-percentile deceleration a_cal for " + ", ".join(missing_a_cal) + " (K2)"
        )
    if payload["memory_freeze_sha256"] is None:
        pending.append("memory freeze (RC1)")
    if status in {"frozen_rc1", "frozen_rc2"} and pending:
        raise ValueError(f"a frozen Stage 3.1 lock cannot have pending fields: {pending}")
    payload["pending"] = pending
    # Ensure the lock never carries a non-finite JSON value.
    json.loads(json.dumps(payload, allow_nan=False))
    return payload


def write_lock(path: Path, document: Mapping[str, Any], *, replace: bool = False) -> dict[str, Any]:
    if path.exists() and not replace:
        raise FileExistsError(f"{path}: lock already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(document), indent=2, sort_keys=True) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != data and not replace:
        raise FileExistsError(f"{path}: existing lock differs")
    path.write_text(data, encoding="utf-8", newline="\n")
    return dict(document)


FROZEN_STATUSES: Final = frozenset({"frozen_rc1", "frozen_rc2"})


def check_lock_report(
    path: Path,
    *,
    repo: Path | None = None,
    task_sets: Sequence[Path] = (),
    memory_freeze: Path | None = None,
    allow_unverified: bool = False,
) -> tuple[list[str], list[str]]:
    """``(problems, unverified)``.

    ``allow_unverified`` (DEC-111) is for a check that may not see the firewalled inputs, such as the integration
    gate: a committed sealed set, or a memory freeze, whose input is not supplied is listed under ``unverified``
    instead of being a problem.  Every other key is compared as without the flag, and an input that IS supplied is
    compared too.
    """
    if not path.is_file():
        return [f"{path}: missing"], []
    try:
        committed = loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        return [f"{path}: malformed lock: {exc}"], []
    if not isinstance(committed, dict):
        return [f"{path}: lock is not an object"], []
    status = str(committed.get("status"))
    unverified: list[str] = []
    expected = dict(committed)
    if allow_unverified:
        supplied = {Path(task_set).stem for task_set in task_sets}
        committed_sets = committed.get("task_sets")
        kept = dict(committed_sets) if isinstance(committed_sets, dict) else {}
        if memory_freeze is None and committed.get("memory_freeze_sha256") is not None:
            unverified.append("memory_freeze_sha256")
            expected["memory_freeze_sha256"] = None
        for name in sorted(REQUIRED_SEALED_TASK_SETS):
            record = kept.get(name)
            if name not in supplied and isinstance(record, dict) and record.get("sealed"):
                unverified.append(f"task_sets.{name}")
                del kept[name]
        if isinstance(committed_sets, dict):
            expected["task_sets"] = kept
    # A frozen lock refuses to be BUILT with pending fields; the unverified inputs are not supplied, so build it as a
    # draft and compare the status by hand.
    current = lock_document(
        repo=repo,
        task_sets=task_sets,
        memory_freeze=memory_freeze,
        tau=committed.get("tau"),
        stabiliser_bound_nm=committed.get("stabiliser_bound_nm"),
        a_cal=committed.get("a_cal"),
        status="draft_k2" if unverified else status,
        code_commit=committed.get("code_commit"),
    )
    current["status"] = status
    problems = [
        f"{key}: committed value differs from the current files"
        for key in sorted(current)
        if key not in {"code_commit", "pending"} and expected.get(key) != current.get(key)
    ]
    if status in FROZEN_STATUSES and committed.get("pending"):
        problems.append("a frozen lock lists pending fields")
    problems.extend(grammar_freeze_problems(current["grammar"]))
    return problems, unverified


def check_lock(
    path: Path,
    *,
    repo: Path | None = None,
    task_sets: Sequence[Path] = (),
    memory_freeze: Path | None = None,
) -> list[str]:
    return check_lock_report(path, repo=repo, task_sets=task_sets, memory_freeze=memory_freeze)[0]


def lock_sha256(document: Mapping[str, Any]) -> str:
    return sha256_hex(json.dumps(dict(document), sort_keys=True, separators=(",", ":")).encode())


__all__ = [
    "FROZEN_STATUSES",
    "LOCK_PATH",
    "LOCK_SCHEMA",
    "THRESHOLDS",
    "check_lock",
    "check_lock_report",
    "lock_document",
    "lock_sha256",
    "public_task_set_paths",
    "sealed_task_set_paths",
    "write_lock",
]
