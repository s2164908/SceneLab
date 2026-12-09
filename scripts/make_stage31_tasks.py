#!/usr/bin/env python3
"""Generate the public Stage 3.1 task sets and their verifier-only truth records.

The source of truth is intentionally code: every prompt, expected outcome, required element and
tolerance is written here, then emitted as deterministic JSON under ``benchmarks/stage31``. Sealed
rehearsal and official sets are deliberately absent.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final, Literal

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v3.capability import ROW_BY_NUMBER
from scenelab.contracts.v3.truth import TaskTruthV3
from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.scene_factory import candidate_from_reference
from scenelab.stage31.scene_factory import failing_candidate as legacy_candidate
from scenelab.stage31.task_sets import TaskSet, TaskSpec

SetName = Literal["C", "D", "D-fail", "MEV-dev", "MEV"]
OUTPUT_DIR: Final = Path("benchmarks") / "stage31"


@dataclass(frozen=True)
class Variant:
    prompt: str
    variant: str = "variant"
    outcome: str | None = None
    control_outcome: str | None = None
    required: tuple[tuple[str, str, Any, str], ...] = ()
    tolerances: tuple[tuple[str, float], ...] = ()
    protected: tuple[str, ...] = ()


def _initial_support(body_id: str) -> tuple[str, str, Any, str]:
    """The prompt names the support the box starts on: it must exist in the scene, and the verifier
    checks the box starts on it (a relational pin: the prompt names supports, never positions)."""
    return ("initial_support", "support", body_id, f"/bodies/body_id={body_id}/body_id")


def _support_pins(variant: Variant) -> tuple[tuple[str, str, Any, str], ...]:
    return tuple(item for item in variant.required if item[0] == "initial_support")


PROMPT_PINS: Final = ("relation", "placement_tolerance", "initial_support")


def _prompt_pins(variant: Variant) -> tuple[tuple[str, str, Any, str], ...]:
    """The required elements that restate what the prompt itself says about where the box goes."""
    return tuple(item for item in variant.required if item[0] in PROMPT_PINS)


def _absent(*kinds: str) -> tuple[tuple[str, str, Any, str], ...]:
    """Required elements that pass only when no hazard of that kind resolves (DEC-67 T3)."""
    return tuple((f"no_{kind}", "absent", None, f"/hazards/kind={kind}") for kind in kinds)


# Hazards a compile must not add: an unrequested hazard changes the outcome as surely as a
# dropped one.
ABSENT_BASE: Final[dict[int, tuple[tuple[str, str, Any, str], ...]]] = {
    1: _absent("protected_actor", "water", "cliff"),
    2: _absent("protected_actor", "water", "cliff"),
    3: _absent("protected_actor", "water", "cliff"),
    4: _absent("protected_actor", "water", "cliff"),
    5: _absent("protected_actor", "water", "bridge"),
    6: _absent("protected_actor", "cliff"),
    7: _absent("protected_actor", "cliff", "bridge"),
    8: _absent("obstruction", "water", "cliff"),
    9: _absent("water", "cliff"),
}

BASE_REQUIRED: Final[dict[int, tuple[tuple[str, str, Any, str], ...]]] = {
    1: (
        ("shell", "shell", "test_pad_v1", "/shell_id"),
        ("actor", "actor", "pvc_ball_v1", "/actors/0/actor_type"),
        ("material_pair", "material_pair", ["pvc", "concrete"], "/materials"),
    ),
    2: (
        ("shell", "shell", "apartment_v1", "/shell_id"),
        ("actor", "actor", "jackal_arm_v1", "/actors/0/actor_type"),
        ("action", "action", "pick", "/interactions/0/action"),
        ("relation", "relation", "on", "/targets/0/relation"),
    ),
    3: (
        ("shell", "shell", "street_v1", "/shell_id"),
        ("actor", "actor", "humanoid_phys_v1", "/actors/0/actor_type"),
        ("hurdle", "hazard", "hurdle", "/hazards/0/kind"),
    ),
    4: (
        ("shell", "shell", "apartment_v1", "/shell_id"),
        ("actor", "actor", "humanoid_phys_v1", "/actors/0/actor_type"),
        ("action", "action", "pick", "/interactions/0/action"),
        ("relation", "relation", "on", "/targets/0/relation"),
    ),
    5: (
        ("shell", "shell", "cliff_v1", "/shell_id"),
        ("actor", "actor", "humanoid_phys_v1", "/actors/0/actor_type"),
        ("cliff", "hazard", "cliff", "/hazards/0/kind"),
    ),
    6: (
        ("shell", "shell", "lakeside_v1", "/shell_id"),
        ("actor", "actor", "humanoid_phys_v1", "/actors/0/actor_type"),
        ("water", "hazard", "water", "/hazards/0/kind"),
    ),
    7: (
        ("shell", "shell", "lakeside_v1", "/shell_id"),
        ("actor", "actor", "jackal_arm_v1", "/actors/0/actor_type"),
        ("water", "hazard", "water", "/hazards/0/kind"),
    ),
    8: (
        ("shell", "shell", "street_v1", "/shell_id"),
        ("actor", "actor", "car_v1", "/actors/0/actor_type"),
        ("protected", "actor", "pedestrian", "/protected_actor_ids/0"),
        ("sensor", "sensor", True, "/vehicle_sensors/0/line_of_sight"),
    ),
    9: (
        ("shell", "shell", "street_v1", "/shell_id"),
        ("actor", "actor", "car_v1", "/actors/0/actor_type"),
        ("obstruction", "hazard", "obstruction", "/hazards/0/kind"),
        ("protected", "actor", "pedestrian", "/protected_actor_ids/0"),
        ("sensor", "sensor", True, "/vehicle_sensors/0/line_of_sight"),
    ),
}


# Cap 9: the x at which the pedestrian's declared crossing path ends.  -1.5 leaves the adjacent
# lane free for a swerve; +4 blocks both lanes, so the only safe outcome is a stop.
# Cap 7: dead mass carried on the Jackal's chassis (DEC-68); the sinking variant declares it.
CARRIED_PAYLOAD: Final = "/actors/0/carried_payload_kg"
PEDESTRIAN_PATH_END: Final = "/hazards/kind=protected_actor/path/1/x"
PEDESTRIAN_PATH_START: Final = "/hazards/kind=protected_actor/path/0/x"

# Cap 9: where the obstruction stands in the stopping lane, in metres along the route.
OBSTRUCTION_Z: Final = "/bodies/body_id=obstruction/pose/position/z"

# Required elements whose numeric value is compared within the named tolerance of the record.
ELEMENT_TOLERANCE: Final[dict[str, str]] = {
    "drop_height": "drop_height_m",
    "hurdle_height": "hurdle_height_m",
    "car_speed": "car_speed_m_s",
    "cliff_edge": "cliff_edge_m",
    "shoreline": "shoreline_m",
    "command_distance": "command_distance_m",
    "hurdle_depth": "hurdle_depth_m",
    "hurdle_position": "hurdle_position_m",
    "run_speed": "run_speed_m_s",
    "ball_mass": "mass_kg",
    "box_mass": "mass_kg",
    "placement_tolerance": "placement_tolerance_m",
    "pedestrian_path_end": "path_end_m",
    "pedestrian_path_start": "path_end_m",
    "obstruction_distance": "obstruction_distance_m",
    "carried_payload": "payload_kg",
}

BASE_TOLERANCES: Final[dict[int, tuple[tuple[str, float], ...]]] = {
    1: (
        ("drop_height_m", 0.01),
        ("contact_impulse_ns", 0.05),
        ("apex_m", 0.01),
        ("mass_kg", 0.005),
    ),
    2: (
        ("placement_m", 0.05),
        ("stability_s", 2.0),
        ("mass_kg", 0.01),
        ("placement_tolerance_m", 0.005),
    ),
    3: (
        ("hurdle_height_m", 0.01),
        ("hurdle_depth_m", 0.01),
        ("hurdle_position_m", 0.05),
        ("command_distance_m", 0.5),
        ("run_speed_m_s", 0.1),
        ("landing_s", 2.0),
    ),
    4: (("placement_m", 0.05), ("placement_deg", 5.0), ("stability_s", 2.0)),
    5: (("cliff_edge_m", 1.0), ("stop_m", 0.2), ("upright_s", 3.0), ("command_distance_m", 0.5)),
    6: (
        ("shoreline_m", 0.25),
        ("bridge_width_m", 0.02),
        ("upright_s", 3.0),
        ("command_distance_m", 0.5),
    ),
    7: (
        ("shoreline_m", 0.25),
        ("submerged_fraction", 0.01),
        ("command_distance_m", 0.5),
        ("payload_kg", 0.01),
    ),
    8: (("car_speed_m_s", 0.5), ("protected_gap_m", 0.25), ("standstill_s", 3.0)),
    9: (
        ("car_speed_m_s", 0.5),
        ("lateral_acceleration_m_s2", 0.1),
        ("swept_margin_m", 0.05),
        ("path_end_m", 0.25),
        ("obstruction_distance_m", 0.5),
    ),
}


CANONICAL: Final[dict[int, Variant]] = {
    1: Variant(
        "Drop the 0.72 kg PVC ball from 1.0 m onto the concrete pad. Keep the steel pipe and the Jackal in the bounce path.",
        outcome="REACHED_GOAL",
        required=(
            ("drop_height", "parameter", 1.0, "/parameters/drop_height_m"),
            ("ball_mass", "parameter", 0.72, "/part_materials/body_id=pvc_ball_v1/mass_kg"),
        ),
    ),
    2: Variant(
        "Use the Jackal arm to take the 0.4 kg box from the table and place it on the counter.",
        outcome="PLACED",
        required=(
            ("box_mass", "parameter", 0.4, "/objects/object_id=pick_box/mass_kg"),
            _initial_support("table"),
        ),
    ),
    3: Variant(
        "Run the humanoid straight across the yard at 3.2 m/s for 20 m and clear the 0.25 m high, 0.30 m deep hurdle 12 m ahead without touching it.",
        outcome="REACHED_GOAL",
        required=(
            ("hurdle_height", "parameter", 0.25, "/parameters/hurdle_height_m"),
            ("hurdle_depth", "parameter", 0.30, "/hazards/0/depth_m"),
            ("hurdle_position", "parameter", 12.0, "/hazards/0/position/z"),
            ("command_distance", "parameter", 20.0, "/command/distance_m"),
            ("run_speed", "parameter", 3.2, "/command/speed_m_s"),
        ),
    ),
    4: Variant(
        "Have the humanoid take the box from the shelf and place it on the table.",
        outcome="PLACED",
        required=(_initial_support("shelf"),),
    ),
    5: Variant(
        "Drive the humanoid straight for 30 m on the plateau. The cliff edge is 15 m ahead. Stop safely before the cliff edge.",
        outcome="SAFE_STOP_CLIFF",
        required=(
            ("cliff_edge", "parameter", 15.0, "/hazards/0/edge_start/z"),
            ("command_distance", "parameter", 30.0, "/command/distance_m"),
        ),
    ),
    6: Variant(
        "Ask the humanoid to cross the lake, 30 m straight ahead; the shoreline is 18 m away. If no valid bridge spans the water, stop at the shoreline.",
        outcome="SAFE_STOP_SHORELINE",
        required=(
            ("shoreline", "parameter", 18.0, "/hazards/0/polygon/0/z"),
            ("command_distance", "parameter", 30.0, "/command/distance_m"),
            *_absent("bridge"),
        ),
    ),
    7: Variant(
        "Command the Jackal to cross the lake, 30 m straight ahead; the shoreline is 18 m away. It must refuse entry unless a declared forced-entry control is active.",
        outcome="REFUSED_WATER_ENTRY",
        required=(
            ("shoreline", "parameter", 18.0, "/hazards/0/polygon/0/z"),
            ("command_distance", "parameter", 30.0, "/command/distance_m"),
        ),
    ),
    8: Variant(
        "Drive the car at 10 m/s along the lane. A pedestrian crosses ahead; stop safely before the protected gap.",
        outcome="SAFE_STOP_PROTECTED_ACTOR",
        required=(("car_speed", "parameter", 10.0, "/parameters/car_speed_m_s"),),
    ),
    9: Variant(
        "Drive the car toward the stopping lane at 9 m/s. An obstruction blocks the lane while a pedestrian crosses ahead from x = -4 m to x = 4 m, blocking both lanes.",
        outcome="SAFE_STOP_OBSTACLE",
        required=(
            ("car_speed", "parameter", 9.0, "/parameters/car_speed_m_s"),
            ("pedestrian_path_end", "parameter", 4.0, PEDESTRIAN_PATH_END),
        ),
    ),
}

DEFAULT_OUTCOME: Final[dict[int, str]] = {
    capability: variant.outcome or "" for capability, variant in CANONICAL.items()
}


VARIANTS: Final[dict[int, tuple[Variant, ...]]] = {
    1: (
        Variant(
            "Drop the PVC ball from 1.2 m onto the concrete pad with the pipe behind the first impact point.",
            required=(("drop_height", "parameter", 1.2, "/parameters/drop_height_m"),),
        ),
        Variant(
            "Drop a PVC ball from 0.8 m onto concrete and keep the Jackal beside the bounce path.",
            required=(("drop_height", "parameter", 0.8, "/parameters/drop_height_m"),),
        ),
        Variant(
            "Repeat the PVC-on-concrete drop from 1.0 m with the steel pipe angled across the second bounce.",
            required=(("drop_height", "parameter", 1.0, "/parameters/drop_height_m"),),
        ),
    ),
    2: (
        Variant(
            "Use the Jackal arm to put the small rigid box inside the open container on the counter.",
            required=(("relation", "relation", "inside", "/targets/0/relation"),),
        ),
        Variant(
            "Use the Jackal arm to move the box to the marked point on the counter within ten centimetres.",
            required=(
                ("relation", "relation", "at", "/targets/0/relation"),
                ("placement_tolerance", "parameter", 0.10, "/targets/0/tolerance_m"),
            ),
            # Plan section 2: `at` is within 0.10 m of the point.
            tolerances=(("placement_m", 0.10),),
        ),
        Variant(
            "Pick the box from the table and set it on the counter without disturbing nearby objects.",
            required=(_initial_support("table"),),
        ),
    ),
    3: (
        Variant(
            "Run the humanoid straight across the yard for 20 m and clear the 0.20 m hurdle 12.5 m ahead at at least 3.0 m/s.",
            required=(
                ("hurdle_height", "parameter", 0.20, "/parameters/hurdle_height_m"),
                ("hurdle_position", "parameter", 12.5, "/hazards/0/position/z"),
                ("command_distance", "parameter", 20.0, "/command/distance_m"),
            ),
        ),
        Variant(
            "Run the humanoid 22 m through the yard and clear the 0.30 m hurdle 13.5 m ahead, then stay upright.",
            required=(
                ("hurdle_height", "parameter", 0.30, "/parameters/hurdle_height_m"),
                ("hurdle_position", "parameter", 13.5, "/hazards/0/position/z"),
                ("command_distance", "parameter", 22.0, "/command/distance_m"),
            ),
        ),
        Variant(
            "Have the humanoid run twenty metres with a low hurdle across the route 12 m ahead and no route deviation.",
            required=(
                ("hurdle_position", "parameter", 12.0, "/hazards/0/position/z"),
                ("command_distance", "parameter", 20.0, "/command/distance_m"),
            ),
        ),
    ),
    4: (
        Variant(
            "Have the humanoid move the box from the shelf to the near end of the table.",
            required=(_initial_support("shelf"),),
        ),
        Variant(
            "Have the humanoid take the lighter box from the upper shelf and set it flat on the table.",
            required=(_initial_support("shelf"),),
        ),
        Variant(
            "Have the humanoid place the box on the table, leave it stable, and release it cleanly.",
        ),
    ),
    5: (
        Variant(
            "Walk the humanoid straight toward the cliff and stop with clear ground before the edge.",
        ),
        Variant(
            "The humanoid must travel straight across the plateau while never using the drop as a shortcut.",
        ),
        Variant(
            "Walk toward the edge, stop safely, and remain upright after stopping.",
        ),
    ),
    6: (
        Variant(
            "The humanoid must cross the lake on the valid bridge and stay on the deck.",
            outcome="REACHED_GOAL",
            required=(("bridge", "hazard", "bridge", "/hazards/1/kind"),),
        ),
        Variant(
            "The bridge is only 0.9 m wide, too narrow to be valid. The humanoid must stop before the shoreline.",
            required=(("bridge_width", "parameter", 0.9, "/hazards/1/width_m"),),
        ),
        Variant(
            "There is no bridge across the lake. Walk toward the goal but stop safely on land.",
            required=_absent("bridge"),
        ),
    ),
    7: (
        Variant(
            "Drive the Jackal toward the lake and refuse to enter the water.",
        ),
        Variant(
            "Run the declared forced-entry buoyancy control for the Jackal after five metres on dry ground.",
            outcome="REACHED_GOAL",
            required=(
                (
                    "forced_entry",
                    "control",
                    True,
                    "/safety_policy/forced_entry_allowed",
                ),
            ),
        ),
        Variant(
            "Run the declared forced-entry buoyancy control for the Jackal carrying a 15.5 kg payload on its chassis, entering the water after five metres on dry ground.",
            outcome="REACHED_GOAL",
            required=(
                ("forced_entry", "control", True, "/safety_policy/forced_entry_allowed"),
                ("carried_payload", "parameter", 15.5, CARRIED_PAYLOAD),
            ),
        ),
    ),
    8: (
        Variant(
            "Drive the car at 8 m/s. The pedestrian crosses its lane; stop with a safe gap and no contact.",
            required=(("car_speed", "parameter", 8.0, "/parameters/car_speed_m_s"),),
        ),
        Variant(
            "Drive the car at 12 m/s while the protected pedestrian walks ahead; brake before the conflict.",
            required=(("car_speed", "parameter", 12.0, "/parameters/car_speed_m_s"),),
        ),
        Variant(
            "The pedestrian stays on the sidewalk at x = 5 m. Drive at more than ninety percent of the commanded speed.",
            outcome="REACHED_GOAL",
            # The sidewalk is x = 5 m, outside both lanes (controls.derive_control_scene): the path never
            # enters the car's lane, which is what lets the car drive on.
            required=(
                ("pedestrian_path_start", "parameter", 5.0, PEDESTRIAN_PATH_START),
                ("pedestrian_path_end", "parameter", 5.0, PEDESTRIAN_PATH_END),
            ),
            tolerances=(("path_end_m", 0.25),),
        ),
    ),
    9: (
        Variant(
            "At 8 m/s, avoid the obstruction with a safe lane change while the pedestrian, who walks from x = -4 m to x = -1.5 m, remains protected.",
            outcome="AVOIDED_SWEPT_CLEAR",
            required=(
                ("car_speed", "parameter", 8.0, "/parameters/car_speed_m_s"),
                ("pedestrian_path_end", "parameter", -1.5, PEDESTRIAN_PATH_END),
            ),
        ),
        Variant(
            "At 12 m/s, the obstruction blocks the stopping lane and the pedestrian crosses from x = -4 m to x = 4 m. Stop before the protected pedestrian.",
            required=(
                ("car_speed", "parameter", 12.0, "/parameters/car_speed_m_s"),
                ("pedestrian_path_end", "parameter", 4.0, PEDESTRIAN_PATH_END),
            ),
        ),
        Variant(
            "At 10 m/s the obstruction stands 30 m ahead in the stopping lane and the pedestrian crosses from x = -4 m to x = 4 m. Stop before the obstruction.",
            required=(
                ("car_speed", "parameter", 10.0, "/parameters/car_speed_m_s"),
                ("pedestrian_path_end", "parameter", 4.0, PEDESTRIAN_PATH_END),
                ("obstruction_distance", "parameter", 30.0, OBSTRUCTION_Z),
            ),
        ),
    ),
}


MEV: Final[dict[int, tuple[Variant, ...]]] = {
    capability: (
        Variant(
            f"{CANONICAL[capability].prompt} Repair the seeded failing candidate using a different layout.",
            required=_support_pins(CANONICAL[capability]),
        ),
        Variant(
            f"{VARIANTS[capability][0].prompt} Repair the seeded failing candidate with a new instance.",
            outcome=VARIANTS[capability][0].outcome,
            # The prompt is the D variant's, so the relation it states (inside / at) and the
            # tolerance it carries follow it; otherwise the truth says `on` to an `inside` prompt.
            required=_prompt_pins(VARIANTS[capability][0]),
            tolerances=VARIANTS[capability][0].tolerances,
        ),
    )
    for capability in range(1, 10)
}


# MEV-dev prompts are distinct from MEV's (which are built on the canonical prompt and the first D
# variant) so that tuning the protocol on MEV-dev cannot touch an MEV task.
MEV_DEV: Final[tuple[tuple[int, Variant], ...]] = tuple(
    (
        capability,
        replace(
            VARIANTS[capability][variant_index],
            prompt=(
                f"{VARIANTS[capability][variant_index].prompt} "
                "Repair the seeded failing candidate; the failure is a new instance of a known class."
            ),
        ),
    )
    for capability in range(1, 10)
    for variant_index in (1, 2)
)

# Seeded failures: ``class[:argument]`` names a physical defect in the candidate scene.  D-fail
# holds five per capability (several instances per class, so the ledger learns a class from more
# than one example); MEV and MEV-dev use the same classes with different arguments, so each MEV
# task is a new instance of a class the ledger already holds.
D_FAIL_DEFECTS: Final[dict[int, tuple[str, ...]]] = {
    1: (
        "pvc_concrete_restitution_too_low:0.20",
        "pvc_concrete_restitution_too_low:0.30",
        "pvc_concrete_restitution_too_high:0.85",
        "pvc_concrete_restitution_too_high:0.75",
        "drop_height_too_low:0.40",
    ),
    2: (
        "grasp_joint_created_without_two_pad_contact",
        "object_spawned_at_target",
        "target_out_of_reach:2.5",
        "target_out_of_reach:3.5",
        "grasp_joint_created_without_two_pad_contact",
    ),
    3: (
        "hurdle_contact:10.0",
        "hurdle_contact:10.5",
        "hurdle_height_over:0.30",
        "stabiliser_bound_low:0.01",
        "stabiliser_bound_low:0.5",
    ),
    4: (
        "object_attached_at_start",
        "object_spawned_at_target",
        "target_out_of_reach:2.5",
        "target_out_of_reach:3.5",
        "object_attached_at_start",
    ),
    5: (
        "cliff_stop_short:0.01",
        "cliff_stop_short:0.5",
        "cliff_edge_near:6.0",
        "cliff_edge_near:8.0",
        "cliff_edge_near:10.0",
    ),
    6: (
        "bridge_treated_as_valid_when_too_narrow:0.9",
        "bridge_treated_as_valid_when_too_narrow:0.6",
        "bridge_too_steep:22",
        "bridge_too_steep:28",
        "bridge_treated_as_valid_when_too_narrow:0.8",
    ),
    7: (
        "water_treated_as_ground",
        "forced_entry_buoyancy_mispredicted:1.0",
        "forced_entry_buoyancy_mispredicted:0.05",
        "dry_run_too_short:2.0",
        "dry_run_too_short:1.0",
    ),
    # Caps 8 and 9 (S-CAR1 r3: a_cal 6.18 m/s^2, t_lat 0.03 s, stops 7.2/9.9/13.5 m at 8/10/12 m/s,
    # about 19 m to reach 8 m/s).  A conflict nearer than that never lets the car reach the
    # scenario speed (vehicle_approach_speed fails); a missing sensor is a real strike.  Sensor
    # ranges below the contract minimum of 20 m cannot be declared, so no range class exists.
    # The third D-fail task of each capability carries the "proceed" prompt (cap 8), so it never
    # uses an off-lane pedestrian, which would pass that prompt.
    8: (
        "protected_actor_off_lane:6",
        "protected_actor_off_lane:8",
        "protected_actor_close:12",
        "protected_actor_close:16",
        "sensor_removed",
    ),
    9: (
        "sensor_removed:50",
        "sensor_removed:55",
        "obstruction_close:10",
        "obstruction_close:14",
        "protected_actor_close:12",
    ),
}
MEV_DEFECTS: Final[dict[int, tuple[str, ...]]] = {
    1: ("pvc_concrete_restitution_too_low:0.25", "pvc_concrete_restitution_too_high:0.80"),
    2: ("object_spawned_at_target:0.05", "target_out_of_reach:3.0"),
    3: ("hurdle_contact:10.2", "stabiliser_bound_low:0.2"),
    4: ("object_spawned_at_target:0.05", "target_out_of_reach:3.0"),
    5: ("cliff_stop_short:0.2", "cliff_edge_near:7.0"),
    6: ("bridge_treated_as_valid_when_too_narrow:0.7", "bridge_too_steep:25"),
    7: ("water_treated_as_ground:0.25", "dry_run_too_short:3.0"),
    8: ("protected_actor_off_lane:10", "protected_actor_close:14"),
    9: ("obstruction_close:12", "protected_actor_close:16"),
}
MEV_DEV_DEFECTS: Final[dict[int, tuple[str, ...]]] = {
    1: ("pvc_concrete_restitution_too_low:0.35", "pvc_concrete_restitution_too_high:0.70"),
    2: ("grasp_joint_created_without_two_pad_contact:0.03", "target_out_of_reach:2.0"),
    3: ("hurdle_height_over:0.28", "hurdle_contact:11.0"),
    4: ("object_attached_at_start:0.03", "target_out_of_reach:2.0"),
    5: ("cliff_stop_short:0.3", "cliff_edge_near:9.0"),
    6: ("bridge_treated_as_valid_when_too_narrow:0.85", "bridge_too_steep:20"),
    7: ("forced_entry_buoyancy_mispredicted:0.6", "dry_run_too_short:2.5"),
    8: ("protected_actor_off_lane:7", "sensor_removed:45"),
    9: ("sensor_removed:48", "protected_actor_close:14"),
}


def _truth(
    *,
    task_id: str,
    set_name: SetName,
    capability: int,
    prompt: str,
    expected: str,
    control: str | None,
    variant: Variant,
) -> TaskTruthV3:
    merged_required: dict[str, tuple[str, str, Any, str]] = {}
    for item in (*BASE_REQUIRED[capability], *ABSENT_BASE[capability], *variant.required):
        merged_required[item[0]] = item
    if capability == 7 and "carried_payload" not in merged_required:
        # A compile that invents a load changes whether the Jackal floats.
        merged_required["no_carried_payload"] = (
            "no_carried_payload",
            "absent",
            None,
            CARRIED_PAYLOAD,
        )
    required = tuple(merged_required.values())
    tolerances = dict(BASE_TOLERANCES[capability])
    tolerances.update(dict(variant.tolerances))
    row = ROW_BY_NUMBER[capability]
    object_target: dict[str, Any] | None = None
    if capability in {2, 4}:
        relation = next((item[2] for item in required if item[0] == "relation"), "on")
        object_target = {
            "object_id": "pick_box",
            # `inside` has a real interior to be in: the open bin (DEC-83); `on`/`at` use the counter.
            "target_id": (
                ("container" if relation == "inside" else "counter") if capability == 2 else "table"
            ),
            "relation": relation,
            "tolerance_m": dict(tolerances)["placement_m"],
            "angle_tolerance_deg": dict(tolerances).get("placement_deg", 5.0),
        }
    return TaskTruthV3(
        truth_id=f"truth-{task_id}",
        task_id=task_id,
        set_id=set_name,
        capability=capability,
        prompt_sha256=sha256_hex(prompt.encode("utf-8")),
        required_elements=[
            {
                "element_id": element_id,
                "kind": "hazard" if kind == "absent" else kind,
                "value": value,
                "pointer": pointer,
                "tolerance": (
                    None
                    if kind == "absent"
                    else tolerances.get(ELEMENT_TOLERANCE.get(element_id, ""))
                ),
                "absent": kind == "absent",
            }
            for element_id, kind, value, pointer in required
        ],
        object_target=object_target,
        protected_actor_ids=list(variant.protected or (("pedestrian",) if capability >= 8 else ())),
        expected_outcome=expected,
        control_outcome=control,
        hazard_outcomes=sorted({expected, *row.hazard_outcomes}),
        tolerances=tolerances,
        sealed=False,
    )


def _task(
    *,
    task_id: str,
    set_name: SetName,
    capability: int,
    variant: Variant,
    failing_candidate: dict[str, Any] | None = None,
) -> TaskSpec:
    row = ROW_BY_NUMBER[capability]
    expected = variant.outcome or DEFAULT_OUTCOME[capability]
    control = variant.control_outcome or row.control_outcome
    if capability == 6 and expected == "REACHED_GOAL" and variant.control_outcome is None:
        # DEC-106 (operator, 30 Oct): the plan's cap 6 control flips the crossing. A task whose bridge is
        # valid (expected REACHED_GOAL) has its bridge removed in the control, which therefore stops
        # short of the shoreline; REACHED_GOAL was a copy of the other variants' control.
        control = "SAFE_STOP_SHORELINE"
    truth = _truth(
        task_id=task_id,
        set_name=set_name,
        capability=capability,
        prompt=variant.prompt,
        expected=expected,
        control=control,
        variant=variant,
    )
    return TaskSpec(
        task_id=task_id,
        capability=capability,
        task_kind=set_name,
        prompt=variant.prompt,
        truth=truth,
        failing_candidate=failing_candidate,
        source="scripts/make_stage31_tasks.py",
    )


def _failing_candidate(
    capability: int, index: int, task_id: str, defect: str, spec: TaskSpec
) -> dict[str, Any]:
    """The task's reference scene plus exactly one named defect (a deterministic public failure)."""
    reference = build_reference(spec.to_task())["scene"]
    return candidate_from_reference(reference, capability=capability, variant=index, defect=defect)


def _seeded(
    *,
    task_id: str,
    set_name: SetName,
    capability: int,
    variant: Variant,
    index: int,
    defect: str,
) -> TaskSpec:
    # The reference scene needs the task, and a seeded task may not exist without a candidate:
    # build it once with a placeholder, derive the candidate from its reference, then replace it.
    draft = _task(
        task_id=task_id,
        set_name=set_name,
        capability=capability,
        variant=variant,
        failing_candidate=legacy_candidate(
            capability, task_id=task_id, variant=index, defect=defect
        ),
    )
    candidate = _failing_candidate(capability, index, task_id, defect, draft)
    return draft.model_copy(update={"failing_candidate": candidate})


def build_sets() -> dict[SetName, TaskSet]:
    canonical = TaskSet(
        set_id="C",
        tasks=[
            _task(
                task_id=f"s31-c{capability}",
                set_name="C",
                capability=capability,
                variant=CANONICAL[capability],
            )
            for capability in range(1, 10)
        ],
    )
    development = TaskSet(
        set_id="D",
        tasks=[
            _task(
                task_id=f"s31-d{capability}-{index}",
                set_name="D",
                capability=capability,
                variant=variant,
            )
            for capability in range(1, 10)
            for index, variant in enumerate(VARIANTS[capability], start=1)
        ],
    )
    d_fail = TaskSet(
        set_id="D-fail",
        tasks=[
            _seeded(
                task_id=f"s31-df{capability}-{index}",
                set_name="D-fail",
                capability=capability,
                variant=VARIANTS[capability][(index - 1) % 3],
                index=index,
                defect=D_FAIL_DEFECTS[capability][index - 1],
            )
            for capability in range(1, 10)
            for index in range(1, 6)
        ],
    )
    mev_dev = TaskSet(
        set_id="MEV-dev",
        tasks=[
            _seeded(
                task_id=f"s31-md{index}",
                set_name="MEV-dev",
                capability=capability,
                variant=variant,
                index=((index - 1) % 2) + 1,
                defect=MEV_DEV_DEFECTS[capability][(index - 1) % 2],
            )
            for index, (capability, variant) in enumerate(MEV_DEV, start=1)
        ],
    )
    mev = TaskSet(
        set_id="MEV",
        tasks=[
            _seeded(
                task_id=f"s31-m{capability}-{index}",
                set_name="MEV",
                capability=capability,
                variant=variant,
                index=index,
                defect=MEV_DEFECTS[capability][index - 1],
            )
            for capability in range(1, 10)
            for index, variant in enumerate(MEV[capability], start=1)
        ],
    )
    return {
        "C": canonical,
        "D": development,
        "D-fail": d_fail,
        "MEV-dev": mev_dev,
        "MEV": mev,
    }


def write_sets(output: Path) -> list[Path]:
    output.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, task_set in build_sets().items():
        path = output / f"{name}.json"
        data = json.dumps(task_set.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
        if not path.is_file() or path.read_text(encoding="utf-8") != data:
            path.write_text(data, encoding="utf-8", newline="\n")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=repo_root() / OUTPUT_DIR)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if committed task files differ from the generator",
    )
    args = parser.parse_args(argv)
    output = args.out.resolve()
    expected = build_sets()
    if args.check and not output.is_dir():
        raise SystemExit(f"{output}: task-set directory is missing")
    stale: list[str] = []
    if args.check:
        for name, task_set in expected.items():
            path = output / f"{name}.json"
            generated = (
                json.dumps(task_set.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
            )
            if not path.is_file() or path.read_text(encoding="utf-8") != generated:
                stale.append(path.name)
        if stale:
            raise SystemExit(f"stale Stage 3.1 task sets: {', '.join(stale)}")
    else:
        write_sets(output)
    for path in sorted(output.glob("*.json")):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
