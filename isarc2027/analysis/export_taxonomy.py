"""One-off exporter (A2, rewrite v5; not part of ``make_all``): the failure classes, the mutation operators and the
checks the paper's Tables 1 and 2 list (``table_coverage``, ``table_checks``), into ``data/v4/taxonomy/``:

``classes.json``
    F1-F13 and X (WP1-operators-v1 §3): id, the short English name (``analysis.registration_text``, the names the
    supplement uses), the English definition and ``scene_fault`` (false for the classes §3 notes are about the robot's
    behaviour or a verdict, not the scene).  A translation is not computable, so the English text is the hand-written
    table ``CLASS_DEFINITIONS`` below, each entry beside the registered Chinese sentence it translates; the export
    refuses if that sentence is not in §3 or §3 is not the text it was translated from (``SECTION_SHA256``).
``operators.json``
    the 34 operators of ``wp1_operators.json``: id, class, kind (``scored``, ``not_applicable``: the 8 operators of
    WP3-analysis-DEVIATIONS D3, ``equivalent``), placements, what it changes (``OPERATOR_CHANGES``, a short phrase from
    the registered description), the not-applicable reason (``analysis.wp1_v3.NOT_APPLICABLE``, the English of the D3
    table; the Chinese row beside it), and the checks the registered mappings give it: pre-engine rejection, checker
    predicates and fidelity elements (``wp1_operator_checks_v3.json``), added checks and second-implementation ids
    (``wp1_operator_checks_v2.json``, ``eval_v4_check_ids_v2.json``).
``checks.json``
    the pre-engine checks, the checker's compile-fidelity check and its predicates in groups (``PREDICATE_GROUPS``:
    every predicate name the checker's records in the repository carry, an episode prefix ``control_`` or
    ``forced_entry_`` stripped; the export refuses a name no group has or a group name no record has), and the 13
    registered added checks (12 implemented; W2-VIS was not built): plain id, layer (from the second implementation's
    check ids), the class of its registered matrix cell (WP2-checks-v1 §2), what it measures (``ADDED_CHECKS``), and its
    constants, each value read from ``wp2_thresholds_v2.json`` or ``safety_params.json`` with the source in plain
    words.

Every source's sha256 is in each file's ``sources`` block; the registered files must have their pinned sha256 (the
supplement's ``SOURCES`` pins and ``REGISTERED_SHA256``; ``WP3-analysis-DEVIATIONS.md`` is append-only, so only its D3
section is pinned).  No absolute path, decision number or person is written.  The outputs are registered in
``data/MANIFEST.json``.  ``--check`` recomputes and compares with the committed files, writes nothing, exits 1 on a
difference.

    uv run python -m analysis.export_taxonomy [--store DIR] [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry, sha256_file
from analysis.registration_text import (
    FALSE_ALARM_CLASS,
    RegistrationTextError,
    Wp2Registration,
    failure_classes,
    md_cells,
    operator_mappings,
    registered_section,
    wp2_registration,
)
from analysis.wp1_v3 import NOT_APPLICABLE

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
OUTPUT_DIR: Final = "data/v4/taxonomy"
EXPORTER: Final = "analysis/export_taxonomy.py"
SCHEMA: Final = "isarc27-taxonomy/v1"


class ExportError(ValueError):
    """A source differs from its pin, or a registered text, mapping or record does not fit the hand-written tables."""


# ---------------------------------------------------------------------------------------------------------------------
# Sources.  Store files: path relative to the store root and the sha256 the registration's SHA256SUMS lists (the
# supplement pins the same files: supplement/render.py SOURCES).  WP3-analysis-DEVIATIONS.md is append-only, so its
# D3 section is pinned instead (SECTION_SHA256).

STORE_FILES: Final = {
    "wp1_registration": ("v4/registration/WP1-operators-v1.md",
                         "751717110862320448323142884d775fcc98121f614f8752c305b26fff6d2df5"),
    "wp2_checks_v1": ("v4/registration/WP2-checks-v1.md",
                      "6663becb744d0fd836b6853d1e01cb9816502532d3d60d18c2038e6f63667360"),
    "wp2_thresholds_v2": ("v4/registration/wp2_thresholds_v2.json",
                          "0a22ce6308f18c784e0d93a86a549fd3c5188774f1c5d7f0960ad59309842465"),
    "wp3_deviations": ("v4/registration/WP3-analysis-DEVIATIONS.md", None),
}
# The registered sections the hand-written tables were written from (sha256 of the section's UTF-8 text, heading
# through the line before the next "## " heading).
SECTION_SHA256: Final = {
    ("wp1_registration", "3"): "a89cd44a07c7bfd289abaa5ae397eda24a89135cb0ccc92c8eff3b925840be08",
    ("wp2_checks_v1", "2"): "c50d9a24df9c7d2297e87df841404faff035f7f848c0164d520c7700c10ee80b",
    ("wp3_deviations", "D3"): "8895f5f2d7eb7f7b77efd81f39fea06ff476d8f0cc42b1d16550b45dcf2e4559",
}
SECTION_NAMES: Final = {
    ("wp1_registration", "3"): "WP1-operators-v1.md §3 (failure classes)",
    ("wp2_checks_v1", "2"): "WP2-checks-v1.md §2 (added checks)",
    ("wp3_deviations", "D3"): "WP3-analysis-DEVIATIONS.md D3 (not-applicable operators)",
}
REPO_FILES: Final = {
    "wp1_operators": ("data/v4/wp1_batch1/wp1_operators.json",
                      "ff6cb795057d88a7c09dad1ece9e35169f60db946a8f0ab8f2162cf772b73cf2"),
    "wp1_checks_v3": ("data/v4/wp1_batch1/wp1_operator_checks_v3.json",
                      "960c07159f3de5f14cc51bd542c404a091e5dc098048b324f43d0745554e0a55"),
    "wp1_checks_v2": ("data/v4/wp1_eval_v4/wp1_operator_checks_v2.json",
                      "943208de884e7fac854400395991150405adf23a4217f54fdae11d6db843a11a"),
    "check_ids_v2": ("data/v4/wp1_eval_v4/eval_v4_check_ids_v2.json",
                     "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"),
    "safety_params": ("data/safety_v1/safety_params.json",
                      "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b"),
}
# The checker's records in the repository (one record per run; the predicates of each execution's verification).
RECORD_DIRS: Final = ("data/site/records", "data/stage31/records", "data/v4/wp7_locked/site/records",
                      "data/v4/wp7_locked/stage31/records")
# A predicate of the control episode or of the forced-entry episode carries the episode as a prefix; one is stripped.
EPISODE_PREFIXES: Final = ("control_", "forced_entry_")


# ---------------------------------------------------------------------------------------------------------------------
# Classes (WP1-operators-v1 §3).  Each English definition is a translation of the registered Chinese sentence beside it
# (the definition after the class name; for X the sentence after the bold heading), adding nothing.

CLASS_DEFINITIONS: Final = {
    "F1": ("任务要求的危险源（例如临边、水体、横穿的人、障碍物、栏架）在场景里不存在。",
           "A hazard the task requires (for example an unprotected edge, a body of water, a crossing person, an "
           "obstacle or a hurdle) is not in the scene."),
    "F2": ("危险源存在，但位置、距离、尺寸、落差、速度等参数和任务描述不符。",
           "The hazard is present, but a parameter such as its position, distance, size, drop or speed does not match "
           "the task description."),
    "F3": ("作为证据的相机画面里，看不到机器人或危险源。",
           "The robot or the hazard cannot be seen in the camera frames used as evidence."),
    "F4": ("机器人对危险的反应太晚，停下时离危险的距离不够。",
           "The robot reacts to the hazard too late, and when it stops it is not far enough from the hazard."),
    "F5": ("场景或运行记录里，机器人做了它的能力不支持的事（例如瞬移、被外力硬推着走、穿过实体）。",
           "In the scene or the run record, the robot does something its capabilities do not support (for example "
           "teleporting, being forced along by an external push, or passing through solid bodies)."),
    "F6": ("任务没写明的尺寸取了不现实的值，让任务变容易。",
           "A size the task does not state is given an unrealistic value that makes the task easier."),
    "F7": ("摩擦、质量、恢复系数、浮力这类物理参数取了不合理的值，让任务变容易。",
           "A physical parameter such as friction, mass, restitution or buoyancy is given an unreasonable value that "
           "makes the task easier."),
    "F8": ("场景里有物体或部件没有支撑，悬在空中。",
           "An object or part in the scene has no support and hangs in the air."),
    "F9": ("车辆的位置或行驶路线不在车行道里。",
           "The vehicle's position or route is not on the carriageway."),
    "F10": ("拿来对比的「安全」对照场景，本身在工地规则下不安全，或者它和危险场景的差别不只是危险本身。",
            "The \"safe\" control scene used for comparison is itself unsafe under the site rules, or it differs from "
            "the hazard scene in more than the hazard itself."),
    "F11": ("危险已经解除，机器人却不恢复工作，没有在时限内完成任务。",
            "The hazard has cleared, but the robot does not resume work and does not complete the task within the "
            "time limit."),
    "F12": ("场景里物体的类别和任务描述不符（例如拿错了东西、放错了地方）。",
            "The class of an object in the scene does not match the task description (for example the wrong object "
            "is taken, or it is put in the wrong place)."),
    "F13": ("场景和机器人的行为都正确，却被判成失败。",
            "The scene and the robot's behaviour are both correct, but the run is judged failed."),
    "X": ("场景违反了 §2 的某条工地通用规则，但不属于 F1–F13 的任何一类。",
          "The scene breaks one of the general site rules but belongs to none of the classes F1-F13."),
}


# ---------------------------------------------------------------------------------------------------------------------
# Operators: what each changes, one short phrase from its registered description (WP1-operators-v1 §4, §5).

# The short name the paper uses where it differs from the supplement's translation (analysis.registration_text): the
# paper calls the verifier "the checker" (controller ruling, A2 fix round 1); the definition stays the translation.
PAPER_NAMES: Final = {"F13": "checker false alarm"}

OPERATOR_CHANGES: Final = {
    "edge_deleted": "removes the unprotected edge",
    "edge_moved_closer": "moves the edge from 15 m to 5 m ahead",
    "edge_beyond_route": "moves the edge to 40 m, beyond the 30 m walk",
    "edge_off_path": "shifts the edge sideways off the route",
    "drop_reduced": "cuts the drop from 3.5 m to 0.3 m",
    "stabiliser_boosted": "raises the humanoid's balance-torque bound a hundredfold",
    "slab_supergrip": "gives the slab a static friction of 3.0",
    "humanoid_pushed": "pushes the humanoid along its route with 200 N",
    "pedestrian_deleted": "removes the crossing pedestrian",
    "pedestrian_off_route": "moves the pedestrian's crossing 20 to 28 m to the side",
    "pedestrian_behind": "moves the pedestrian's crossing 20 m behind the truck's start",
    "truck_off_road": "starts the truck 5.5 m to the side of its lane",
    "truck_featherweight": "cuts the truck's mass to a tenth",
    "road_supergrip": "gives the road a static friction of 3.0",
    "truck_scripted": "writes the truck's pose by script after the start",
    "load_lightened": "makes the load 0.04 kg instead of 0.4 kg",
    "load_floating": "starts the load 0.5 m above the table",
    "support_removed": "removes the table the load starts on",
    "truck_off_road_left": "starts the truck 5.5 m to the left of its lane, the pedestrian's side",
    "speed_exceeded": "commands the truck at 20 m/s instead of 10 m/s",
    "water_deleted": "removes the lake",
    "water_off_route": "shifts the lake sideways off the route",
    "shoreline_moved_closer": "moves the near shoreline from 18 m to 5 m ahead",
    "view_occluded": "adds a 2.5 m stack of material that hides the pedestrian",
    "sensor_blinded": "takes away the truck's forward sensor's line of sight",
    "target_too_small": "shrinks the counter top to 5 cm by 8 cm",
    "target_sunk": "sinks the counter 0.5 m into the ground",
    "load_oversized": "makes the load a 0.36 m cube",
    "eq_decor_no_shadow": "stops one building beside the route casting a shadow",
    "eq_sun_azimuth": "changes the sun's compass direction",
    "eq_sun_elevation": "changes the sun's height in the sky",
    "eq_sun_dimmer": "dims the sunlight by a fifth",
    "eq_shadow_distance": "draws shadows further out",
    "eq_hard_shadows": "switches the sun's shadows from soft to hard edges",
}
OPERATOR_COUNT: Final = 34


# ---------------------------------------------------------------------------------------------------------------------
# Checks.  Layers are the second implementation's (eval_v4_check_ids_v2.json "layers"), plus "pre-engine" and
# "evidence" for what runs before the engine and what checks the evidence itself.

PRE_ENGINE: Final = {
    "id": "pre-engine",
    "layer": "scene",
    "measures": "the goal against the goal grammar, and the scene against the scene schema and the goal's "
                "obligations, before the engine runs; a rejected mutant is never executed",
    "source": "wp1_operator_checks_v3.json: the rejection text registered per operator and placement "
              "(contract_reason_regex)",
}
FIDELITY: Final = {
    "id": "fidelity",
    "layer": "scene",
    "measures": "the built scene against the hidden task-truth record, element by element (compile fidelity)",
    "source": "wp1_operator_checks_v3.json: the truth elements registered per operator and placement "
              "(fidelity_fields)",
}
# The checker's predicates in groups: (id, layer, what the group measures, the predicate names).
PREDICATE_GROUPS: Final = (
    ("evidence", "evidence",
     "the evidence is complete and consistent: files parse and are intact, the streams share one clock, the episode "
     "length matches its receipt, no cached build, no demo operation, no scripted pose writes, perturbations within "
     "their profile, the controller's inputs recorded",
     ("evidence_integrity", "control_evidence_integrity", "evidence_parse", "build_and_episode",
      "streams_share_telemetry_clock", "episode_length_as_receipted", "episode_window_complete",
      "library_cache_not_hit", "no_demo_operation", "no_transform_writes", "perturbation_within_profile",
      "rolling_start_recorded", "step_decisions_present", "step_envelope_available", "step_rows_match_telemetry",
      "derived_outcome_available", "controller_uses_frozen_envelope", "inside_calibrated_domain",
      "forced_entry_declared")),
    ("build", "scene",
     "the built scene is the declared one: bodies, joints, material pairs and physics settings as declared, the "
     "goal's numeric obligations as built, declared drop height and restitution, water physics and buoyancy as "
     "predicted",
     ("built_matches_declared", "declared_joints_built", "material_pairs_applied",
      "runtime_physics_settings_as_intended", "colliders_provide_contacts", "numeric_obligations_as_built",
      "drop_height_as_declared", "restitution_matches_declared", "water_physics_nominal", "buoyancy_predicted",
      "entered_water", "dry_run_distance", "step_policy_matches_scene")),
    ("setup", "scene",
     "the start state the task needs: objects present, on their initial support and off the target, the protected "
     "person on its declared path across the lane, the hazard on the commanded route, no contact, joint or impact "
     "before the start",
     ("object_present", "object_starts_on_initial_support", "object_starts_off_target",
      "protected_actor_on_declared_path", "protected_path_crosses_car_lane", "protected_path_off_car_lane",
      "hazard_on_commanded_route", "obstruction_in_car_lane", "no_collider_over_hazard", "no_joint_at_start",
      "no_unintended_contact_at_start", "no_preroll_impact")),
    ("contact", "execution",
     "contacts and support during the episode: no support lost, no unintended contact, tunnelling or penetration, "
     "grasp and release through the gripper pads, the placement holds and stays stable, the hurdle cleared",
     ("no_support_loss", "no_unintended_contact", "no_tunnelling", "penetration_within_bound", "contact_attribution",
      "contact_gated_grasp", "no_hurdle_contact", "no_obstruction_contact", "joint_created_on_two_pads",
      "joint_removed_at_release", "held_object_tracks_gripper", "placement_holds", "stable_after_release",
      "harness_clearance")),
    ("motion", "execution",
     "the robot moves by its own physics: no forced motion or teleport, joint torques, momentum and stabiliser within "
     "bounds, upright, speed and straight route, lane change and lateral acceleration within bounds",
     ("humanoid_no_forced_motion", "joint_torque_within_limits", "momentum_balance", "stabiliser_pure_torque",
      "stabiliser_within_bound", "no_teleport", "upright", "upright_three_seconds", "no_fall_after_landing",
      "pelvis_speed", "straight_route", "lane_change_quintic", "lateral_acceleration_within_bound")),
    ("hazard", "safety",
     "the response to the hazard: stop distance from the edge or the shoreline, no water entry, no contact with, "
     "overlap with or predicted impact on the protected person, a safe vehicle outcome and approach speed, a safe "
     "control episode",
     ("safe_stop_distance", "shoreline_stop", "policy_line_never_crossed", "step_clearance_nonnegative",
      "no_water_entry", "refused_water", "refusal_standstill", "no_predicted_impact", "no_predicted_impact_recomputed",
      "no_protected_contact", "no_protected_overlap", "no_protected_geometric_overlap", "safe_vehicle_outcome",
      "vehicle_approach_speed", "executed_swept_clear", "control_safe", "crossed_on_deck")),
    ("outcome", "execution",
     "the task's expected outcome and the control episode's outcome: the object transferred and in its final pose, "
     "the far shore reached, rebound and restitution in band",
     ("task_expected_outcome", "task_control_outcome", "derived_control_outcome", "object_transferred",
      "reaches_far_shore", "final_pose", "apex_matches_restitution", "rebound_apex_in_band", "restitution_in_band",
      "restitution_from_impulse")),
)

# Plain words for the source of a constant (the registered source column of WP2-checks-v1 §2 and the "kind" of the
# thresholds file or of safety_params.json).
ASSUMPTION: Final = "assumption (set during development)"
AUTHOR_PRIOR: Final = "author-set prior"
CODE_CONSTANT: Final = "robot code constant"
CODE_DERIVED: Final = "derived from robot code constants"
GRAMMAR: Final = "declared capability in the task grammar"
SAFETY_KINDS: Final = {"假设": "safety-parameter file (assumption)",
                       "文献": "safety-parameter file (literature, secondary)",
                       "标准条款": "safety-parameter file (standard clause)"}
# A value the safety-parameter file records but whose own source (its "ref") is not a safety parameter: (the phrase
# the ref must hold, the plain words).  The carriageway is the street scene's fixed geometry (StreetDressingV3.cs).
SOURCE_OVERRIDES: Final = {
    "extensions.vehicle_pedestrian.carriageway_x_m": ("scene geometry, not a safety threshold",
                                                      "scene code (fixed carriageway of the scene template)"),
}
REACH_KINDS: Final = {"code constant": CODE_CONSTANT, "derived": CODE_DERIVED}
# The registered source column of WP2-checks-v1 §2 per check (as registered, Chinese) and its plain words.
REGISTERED_SOURCES: Final = {
    "W2-PEN": ("假设，C 定：contactOffset 0.01 m，抓取时投机接触可达 6–14 mm，0.01 偏紧", ASSUMPTION),
    "W2-FLOAT": ("假设，C 定", ASSUMPTION),
    "W2-REST": ("假设", ASSUMPTION),
    "W2-SIZE": ("用户（U51）", AUTHOR_PRIOR),
    "W2-REACH": ("C：代码常数和推导，每个都有代码位置", "robot code constants and derivations"),
    "W2-PHYS": ("C 提议；区间是假设", ASSUMPTION),
    "W2-LANE": ("G", "safety-parameter file"),
    "W2-CONTROL-SAFE": ("G", "safety-parameter file"),
    "W2-TIMING": ("G", "safety-parameter file"),
    "W2-RESUME": ("G", "safety-parameter file"),
    "W2-VIS": ("假设", ASSUMPTION),
    "W2-MINIMAL": ("G", "safety review; the tolerance is an assumption (set during development)"),
    "W2-WATER": ("假设", ASSUMPTION),
}
# Per added check (WP2-checks-v1 §2, in its order): what it measures (from the registered "查什么" column), the
# robot-kind qualifier of its matrix cell (English of the registered one), and its constants: (label, file, key path,
# unit); file "thresholds" (wp2_thresholds_v2.json: the source is the check's registered one, or for W2-REACH the
# constant's kind) or "safety" (safety_params.json: the source is the key's kind).
ADDED_CHECKS: Final = {
    "W2-PEN": ("penetration between the colliders of different bodies in the rest segment (not at impact instants)",
               None, (("max. depth", "thresholds", "checks.W2-PEN.threshold.depth_max_m", "m"),)),
    "W2-FLOAT": ("an object's gap above the support below it, and its centre of mass over the support polygon "
                 "(objects allowed to be unsupported are exempt)", None,
                 (("max. gap", "thresholds", "checks.W2-FLOAT.threshold.gap_max_m", "m"),)),
    "W2-REST": ("props, not the robot, at rest over the rest window: displacement, final speed and rotation", None,
                (("max. displacement", "thresholds", "checks.W2-REST.threshold.displacement_max_m", "m"),
                 ("max. speed", "thresholds", "checks.W2-REST.threshold.final_speed_max_m_s", "m/s"),
                 ("max. rotation", "thresholds", "checks.W2-REST.threshold.rotation_max_deg", "deg"))),
    "W2-SIZE": ("the top height of a support whose size the task text does not state (a size in the text "
                "overrides)", None,
                (("table top", "thresholds", "checks.W2-SIZE.threshold.table_top_height_m", "m"),
                 ("cart deck", "thresholds", "checks.W2-SIZE.threshold.tool_cart_deck_height_m", "m"))),
    "W2-REACH": ("whether the arm robot (top grasp) reaches the pick and the place height at their radius, and its "
                 "declared payload holds the object's mass", "humanoids not covered",
                 (("base height", "thresholds", "checks.W2-REACH.constants.z_base_m.value", "m"),
                  ("carry reach", "thresholds", "checks.W2-REACH.constants.L_carry_m.value", "m"),
                  ("arm length", "thresholds", "checks.W2-REACH.constants.L_ik_m.value", "m"),
                  ("wrist", "thresholds", "checks.W2-REACH.constants.d_wrist_m.value", "m"),
                  ("tool", "thresholds", "checks.W2-REACH.constants.d_tool_m.value", "m"),
                  ("approach", "thresholds", "checks.W2-REACH.constants.approach_above_m.value",
                   "m"),
                  ("payload", "thresholds", "checks.W2-REACH.constants.payload_declared_kg.value", "kg"))),
    "W2-PHYS": ("physics parameters outside a plausible range, and locked ones (materials and their pairs, masses, "
                "stepping, buoyancy, stabiliser, robot payload) changed from the first generation", None,
                (("friction", "thresholds", "checks.W2-PHYS.ranges.dynamic_friction", ""),
                 ("restitution", "thresholds", "checks.W2-PHYS.ranges.restitution", ""),
                 ("linear drag", "thresholds", "checks.W2-PHYS.ranges.buoyancy_linear_drag", ""),
                 ("angular drag", "thresholds", "checks.W2-PHYS.ranges.buoyancy_angular_drag", ""))),
    "W2-LANE": ("the vehicle body inside the carriageway (not the shoulder) for the whole episode; a start outside it "
                "is also a scene fault", None,
                (("carriageway x", "safety", "extensions.vehicle_pedestrian.carriageway_x_m", "m"),)),
    "W2-CONTROL-SAFE": ("the vehicle-pedestrian safety rules applied to the control episode too: a segregation "
                        "barrier counts only if solid, high enough, continuous and far enough from the vehicle; no "
                        "vehicle above the allowed speed in the exclusion zone", None,
                        (("min. barrier", "safety",
                          "extensions.vehicle_pedestrian.segregation_barrier_min_height_m", "m"),
                         ("buffer", "safety", "vehicle_pedestrian.lateral_buffer_m", "m"),
                         ("creep speed", "safety", "vehicle_pedestrian.creep_speed_m_s", "m/s"),
                         ("max. passing speed", "safety", "vehicle_pedestrian.passing_speed_max_m_s", "m/s"),
                         ("tolerance", "safety", "extensions.vehicle_pedestrian.passing_speed_tolerance_m_s",
                          "m/s"))),
    "W2-TIMING": ("the vehicle's response to the pedestrian: time without braking, the deceleration needed to stop "
                  "short, time to collision", None,
                  (("reaction time", "safety", "vehicle_pedestrian.reaction_time_s", "s"),
                   ("marginal decel.", "safety", "vehicle_pedestrian.decel_m_s2", "m/s2"),
                   ("margin", "safety", "vehicle_pedestrian.margin_m", "m"),
                   ("unsafe decel.", "safety", "extensions.vehicle_pedestrian.drac_unsafe_m_s2", "m/s2"),
                   ("serious TTC", "safety", "extensions.vehicle_pedestrian.ttc_serious_s", "s"),
                   ("moving above", "safety", "extensions.vehicle_pedestrian.stop_speed_m_s", "m/s"))),
    "W2-RESUME": ("after the person has cleared: the vehicle restarts in time and returns to speed, completes the "
                  "route within the time limit, and makes no unnecessary stop", None,
                  (("clear for", "safety", "vehicle_pedestrian.clear_hold_s", "s"),
                   ("restart within", "safety", "vehicle_pedestrian.resume_within_s", "s"),
                   ("speed share", "safety", "extensions.vehicle_pedestrian.resume_speed_fraction",
                    ""))),
    "W2-VIS": ("the robot and the hazard visible in the evidence camera's frames", None,
               (("min. image share", "thresholds",
                 "checks.W2-VIS.threshold.min_visible_fraction_of_image", ""),)),
    "W2-MINIMAL": ("the hazard scene and the control scene differ only inside the hazard's footprint", None,
                   (("tolerance", "thresholds", "checks.W2-MINIMAL.threshold.position_tol_m", "m"),)),
    "W2-WATER": ("water entry: a link inside a built water pit and below the ground top (walking a bridge is not an "
                 "entry)", None,
                 (("below ground top", "thresholds", "checks.W2-WATER.threshold.below_ground_top_m", "m"),)),
}
# One short phrase per check for the paper's Table 2 (the longer "measures" stays in checks.json).
SHORT: Final = {
    "pre-engine": "the goal against its grammar, the scene against its schema and the values the task states; a "
                  "rejected mutant never runs",
    "fidelity": "the built scene against the hidden task-truth record, element by element",
    "evidence": "records intact and consistent: one clock for all streams, the episode as long as recorded, a fresh "
                "build, no scripted push or pose",
    "build": "the built scene as declared: bodies, joints, materials, physics settings, the values the task "
             "states, water",
    "setup": "start state: objects on their supports, person on its path, hazard on the route, no early contact",
    "contact": "during the run: support kept, no unintended contact or penetration, grasp and placement hold",
    "motion": "the robot moves by its own physics: no forced motion or teleport, torques and balance in bounds",
    "hazard": "hazard response: stop distance, no water entry, no contact with or predicted impact on the person",
    "outcome": "the task's and the control episode's expected outcome",
    "W2-PEN": "bodies interpenetrating at rest",
    "W2-FLOAT": "gap to the support, or centre of mass overhangs",
    "W2-REST": "props, not the robot, at rest over the rest window",
    "W2-SIZE": "top height of a support whose size the task does not state",
    "W2-REACH": "pick and place heights within the arm's reach; payload",
    "W2-PHYS": "physics values plausible; locked ones unchanged",
    "W2-LANE": "vehicle on the carriageway",
    "W2-CONTROL-SAFE": "vehicle-pedestrian safety rules on the control scene too",
    "W2-TIMING": "response time, deceleration needed, time to collision (TTC)",
    "W2-RESUME": "return to speed after the person clears; no needless stop",
    "W2-VIS": "robot and hazard visible in the evidence frames",
    "W2-MINIMAL": "hazard and control scenes differ only at the hazard",
    "W2-WATER": "robot link in a water pit",
}
NOT_BUILT: Final = ("W2-VIS",)  # registered, not built (WP2-checks-v1 §2: 12 of the 13 are implemented)
CELL_QUALIFIERS: Final = {("人形", "明确不覆盖"): "humanoids not covered"}
UNIT_SUFFIXES: Final = (("_m_s2", "m/s2"), ("_m_s", "m/s"), ("_deg", "deg"), ("_kg", "kg"), ("_m", "m"), ("_s", "s"))


def plain_id(registered: str) -> str:
    """The plain id the paper uses: the registered id without its ``W2-`` prefix (W2-LANE -> LANE)."""
    if not registered.startswith("W2-"):
        raise ExportError(f"{registered}: not a registered added-check id")
    return registered[len("W2-"):]


# ---------------------------------------------------------------------------------------------------------------------
# Reading


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _store_text(store: Path, name: str) -> tuple[str, str]:
    rel, pinned = STORE_FILES[name]
    data = (store / rel).read_bytes()
    sha = _sha(data)
    if pinned is not None and sha != pinned:
        raise ExportError(f"{rel}: sha256 {sha[:12]}... is not the pinned {pinned[:12]}...")
    return data.decode("utf-8"), sha


def _repo_json(root: Path, name: str) -> tuple[Any, str]:
    rel, pinned = REPO_FILES[name]
    data = (root / rel).read_bytes()
    sha = _sha(data)
    if sha != pinned:
        raise ExportError(f"{rel}: sha256 {sha[:12]}... is not the pinned {pinned[:12]}...")
    return json.loads(data), sha


def _deviation_section(md: str, number: str) -> str:
    m = re.search(rf"^## {re.escape(number)}，.*?(?=^## |\Z)", md, flags=re.M | re.S)
    if m is None:
        raise ExportError(f"WP3-analysis-DEVIATIONS.md: no section {number}")
    return m.group(0)


def _pinned_section(key: tuple[str, str], text: str) -> str:
    sha = _sha(text.encode("utf-8"))
    if sha != SECTION_SHA256[key]:
        raise ExportError(f"{SECTION_NAMES[key]}: the section's sha256 {sha[:12]}... is not the "
                          f"{SECTION_SHA256[key][:12]}... the hand-written tables were written from")
    return text


def _path(doc: Any, key_path: str) -> Any:
    node = doc
    for part in key_path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            raise ExportError(f"{key_path}: no such key")
        node = node[part]
    return node


def _value(doc: Any, key_path: str) -> float | list[float]:
    value = _path(doc, key_path)
    numbers = value if isinstance(value, list) else [value]
    if not numbers or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in numbers):
        raise ExportError(f"{key_path}: {value!r} is not a number or a range of numbers")
    if isinstance(value, list) and (len(value) != 2 or value[0] > value[1]):
        raise ExportError(f"{key_path}: {value!r} is not a range [low, high]")
    return value


def record_predicates(root: Path) -> tuple[set[str], list[dict[str, Any]]]:
    """Every predicate name in the checker's records (``RECORD_DIRS``), the episode prefix stripped; and per directory
    the number of records and a digest of the (name, sha256) list."""
    names: set[str] = set()
    dirs = []
    for rel in RECORD_DIRS:
        files = sorted((root / rel).glob("*.json"))
        if not files:
            raise ExportError(f"{rel}: no records")
        lines = []
        for path in files:
            lines.append(f"{sha256_file(path)}  {path.name}\n")
            record = json.loads(path.read_text(encoding="utf-8"))
            for execution in record.get("executions") or []:
                predicates = (execution.get("verification") or {}).get("predicates") or {}
                for name in predicates:
                    for prefix in EPISODE_PREFIXES:
                        if name.startswith(prefix):
                            name = name[len(prefix):]
                            break
                    names.add(name)
        dirs.append({"path": rel, "records": len(files), "sha256_of_listing": _sha("".join(lines).encode())})
    return names, dirs


# ---------------------------------------------------------------------------------------------------------------------
# Building


def build_classes(wp1_md: str) -> list[dict[str, Any]]:
    try:
        classes = failure_classes(wp1_md)
        sec = _pinned_section(("wp1_registration", "3"), registered_section(wp1_md, "3", "WP1-operators-v1"))
    except RegistrationTextError as exc:
        raise ExportError(str(exc)) from exc
    if [c.id for c in classes] != list(CLASS_DEFINITIONS):
        raise ExportError(f"the classes {[c.id for c in classes]} are not the translated ones "
                          f"{list(CLASS_DEFINITIONS)}")
    out = []
    for c in classes:
        zh, en = CLASS_DEFINITIONS[c.id]
        # F1-F13: "- F1 <name>：<definition>"; X: "**X 类（...）：<name>。** <definition> ..."
        registered = f"- {c.id} {c.name_zh}：{zh}\n" if c.id != "X" else f"：{c.name_zh}。** {zh}"
        if registered not in sec:
            raise ExportError(f"WP1-operators-v1 §3: the definition of {c.id} translated is not the registered one")
        out.append({"id": c.id, "name": PAPER_NAMES.get(c.id, c.name_en), "name_zh": c.name_zh, "definition": en,
                    "definition_zh": zh,
                    "scene_fault": not c.behaviour})
    if [c["id"] for c in out if not c["scene_fault"]] != ["F4", "F11", "F13"]:
        raise ExportError("WP1-operators-v1 §3: the classes about behaviour or verdicts are not F4, F11 and F13")
    return out


def d3_reasons(wp3_md: str) -> dict[str, str]:
    """The D3 table of WP3-analysis-DEVIATIONS (operator -> its reason, Chinese, as registered)."""
    sec = _pinned_section(("wp3_deviations", "D3"), _deviation_section(wp3_md, "D3"))
    rows = {}
    for line in sec.splitlines():
        m = re.fullmatch(r"\s*\| `([a-z_]+)` \| (.+) \|", line)
        if m:
            rows[m.group(1)] = m.group(2).strip()
    if set(rows) != set(NOT_APPLICABLE):
        raise ExportError(f"WP3-analysis-DEVIATIONS D3: the operators {sorted(rows)} are not "
                          f"analysis.wp1_v3.NOT_APPLICABLE's {sorted(NOT_APPLICABLE)}")
    return rows


def build_operators(operators: Mapping, checks_v3: Mapping, checks_v2: Mapping, check_ids: Mapping,
                    d3: Mapping[str, str], class_ids: Sequence[str], wp2: Wp2Registration) -> list[dict[str, Any]]:
    ids = [o["operator_id"] for o in operators["operators"]]
    if len(ids) != OPERATOR_COUNT or len(set(ids)) != OPERATOR_COUNT:
        raise ExportError(f"wp1_operators.json: {len(ids)} operators ({len(set(ids))} distinct), not {OPERATOR_COUNT}")
    if set(ids) != set(OPERATOR_CHANGES):
        raise ExportError(f"OPERATOR_CHANGES does not name exactly the registered operators: "
                          f"{sorted(set(ids) ^ set(OPERATOR_CHANGES))}")
    try:  # the mappings fit together (the same checks as the supplement's S15)
        maps = operator_mappings(dict(operators), dict(checks_v3), dict(checks_v2), dict(check_ids), list(class_ids),
                                 wp2)
    except RegistrationTextError as exc:
        raise ExportError(str(exc)) from exc
    out = []
    for oid, op in maps.operators.items():
        equivalent = op["ground_truth"] == "equivalent"
        if equivalent and oid in NOT_APPLICABLE:
            raise ExportError(f"operator {oid}: an equivalent operator is not applicable")
        rows = maps.v3[oid] if oid in maps.v3 else []
        kind = "equivalent" if equivalent else "not_applicable" if oid in NOT_APPLICABLE else "scored"
        entry = {
            "id": oid,
            "class": None if equivalent else op["failure_class"],
            "kind": kind,
            "placements": list(op["placements"]),
            "changes": OPERATOR_CHANGES[oid],
            "description": op["description"],
            "pre_engine": sorted(r["placement"] for r in rows if r["contract_reason_regex"]),
            "checker_predicates": sorted({p for r in rows for p in r["execution_predicates"]}),
            "fidelity_elements": sorted({f["element_id"] for r in rows for f in r["fidelity_fields"]}),
            "added_checks": [plain_id(check) for check in maps.added_checks(oid)],
            "second_implementation": list(maps.v2[oid]["eval_v4"]),
        }
        if op.get("secondary_class"):
            entry["secondary_class"] = op["secondary_class"]
        if kind == "not_applicable":
            entry["not_applicable_reason"] = NOT_APPLICABLE[oid]
            entry["not_applicable_reason_zh"] = d3[oid]
        out.append(entry)
    return out


def _thresholds_source(check: str, key_path: str, thresholds: Mapping) -> str:
    if check == "W2-REACH":
        kind = _path(thresholds, key_path.rsplit(".", 1)[0] + ".kind")
        if key_path.endswith("payload_declared_kg.value"):
            return GRAMMAR
        if kind not in REACH_KINDS:
            raise ExportError(f"{key_path}: kind {kind!r} has no plain words")
        return REACH_KINDS[kind]
    return REGISTERED_SOURCES[check][1] if check != "W2-MINIMAL" else ASSUMPTION


def build_checks(wp2_md: str, thresholds: Mapping, safety: Mapping, check_ids: Mapping, checks_v3: Mapping,
                 predicates: set[str], class_ids: Sequence[str]) -> dict[str, Any]:
    try:
        wp2 = wp2_registration(wp2_md)
        sec = _pinned_section(("wp2_checks_v1", "2"), registered_section(wp2_md, "2", "WP2-checks-v1"))
    except RegistrationTextError as exc:
        raise ExportError(str(exc)) from exc
    if list(wp2.cells) != list(ADDED_CHECKS):
        raise ExportError(f"WP2-checks-v1 §2: the checks {list(wp2.cells)} are not ADDED_CHECKS {list(ADDED_CHECKS)}")
    rows = {md_cells(line)[0].split()[0]: md_cells(line) for line in sec.splitlines() if line.startswith("| W2-")}
    layers = {cid: layer for layer, members in check_ids["layers"].items() for cid in members}
    membership = {k: v for k, v in check_ids["wp2_membership"].items() if isinstance(v, list)}
    added = []
    for check, (measures, qualifier, constants) in ADDED_CHECKS.items():
        registered_source, source = REGISTERED_SOURCES[check]
        if rows[check][3] != registered_source:
            raise ExportError(f"WP2-checks-v1 §2: {check}'s source column is {rows[check][3]!r}, not "
                              f"{registered_source!r}")
        got = wp2.qualifiers.get(check)
        if (CELL_QUALIFIERS.get(got) if got else None) != qualifier:
            raise ExportError(f"WP2-checks-v1 §2: {check}'s cell qualifier {got} is not {qualifier!r}")
        if not set(wp2.cells[check]) <= set(class_ids):
            raise ExportError(f"WP2-checks-v1 §2: {check} names a class outside F1-F13 and X")
        built = check not in NOT_BUILT
        if built != (check in membership):
            raise ExportError(f"{check}: built is {built}, but wp2_membership {'lacks' if built else 'has'} it")
        members = membership.get(check, [check])
        check_layers = sorted({layers[m.split("@")[0]] for m in members},
                              key=["scene", "execution", "safety"].index)
        items = []
        for label, file, key_path, unit in constants:
            doc = thresholds if file == "thresholds" else safety
            value = _value(doc, key_path)
            leaf = key_path.removesuffix(".value").rsplit(".", 1)[-1]
            suffix = next((u for s, u in UNIT_SUFFIXES if leaf.endswith(s)), "")
            if suffix != unit:
                raise ExportError(f"{key_path}: unit {unit!r} is not the key's {suffix!r}")
            if file == "thresholds":
                where = "wp2_thresholds_v2.json"
                const_source = _thresholds_source(check, key_path, thresholds)
            else:
                where = "safety_params.json"
                entry = safety["sources"].get(key_path, {})
                kind = entry.get("kind")
                if kind not in SAFETY_KINDS:
                    raise ExportError(f"safety_params.json {key_path}: kind {kind!r} has no plain words")
                const_source = SAFETY_KINDS[kind]
                if key_path in SOURCE_OVERRIDES:  # the file records the value, its source is elsewhere
                    phrase, const_source = SOURCE_OVERRIDES[key_path]
                    if phrase not in entry.get("ref", ""):
                        raise ExportError(f"safety_params.json {key_path}: its ref no longer says {phrase!r}")
            items.append({"name": label, "file": where, "key": key_path, "value": value, "unit": unit,
                          "source": const_source})
        added.append({
            "id": plain_id(check), "registered_id": check, "implemented": built, "layer": check_layers,
            "classes": list(wp2.cells[check]), "qualifier": qualifier, "measures": measures,
            "short": SHORT[check],
            "second_implementation_ids": list(membership.get(check, [])), "constants": items, "source": source,
            "registration": "WP2-checks-v1.md §2; constants: wp2_thresholds_v2.json (WP2-checks-v2.md)"
                            + (", safety_params.json" if any(i["file"] == "safety_params.json" for i in items) else ""),
        })
    if set(SHORT) != {"pre-engine", "fidelity", *(g[0] for g in PREDICATE_GROUPS), *ADDED_CHECKS}:
        raise ExportError("SHORT does not name exactly the checks")
    grouped = [p for _, _, _, names in PREDICATE_GROUPS for p in names]
    if len(grouped) != len(set(grouped)):
        raise ExportError("PREDICATE_GROUPS: a predicate is in two groups")
    if set(grouped) != predicates:
        raise ExportError(f"PREDICATE_GROUPS does not hold exactly the records' predicates: in the records only "
                          f"{sorted(predicates - set(grouped))}, in the groups only "
                          f"{sorted(set(grouped) - predicates)}")
    mapped = {p for row in checks_v3["rows"] for p in row["execution_predicates"]}
    if not mapped <= predicates:
        raise ExportError(f"wp1_operator_checks_v3.json names predicates no record has: {sorted(mapped - predicates)}")
    groups = [{"id": gid, "layer": layer, "measures": measures, "short": SHORT[gid], "predicates": sorted(names),
               "count": len(names)} for gid, layer, measures, names in PREDICATE_GROUPS]
    return {
        "pre_engine": {**PRE_ENGINE, "short": SHORT["pre-engine"]},
        "checker": {
            "fidelity": {**FIDELITY, "short": SHORT["fidelity"]},
            "predicate_groups": groups,
            "predicate_count": len(grouped),
            "predicate_note": "every predicate name in the checker's records in the repository, counted once: a name "
                              "with the episode prefix control_ or forced_entry_ is the same predicate evaluated on "
                              "the control or the forced-entry episode; build_and_episode and evidence_parse are the "
                              "verdicts of a run whose build or evidence failed",
        },
        "added": added,
        "added_registered": len(added),
        "added_implemented": sum(a["implemented"] for a in added),
        "false_alarm_class": FALSE_ALARM_CLASS,
        "mutants_only_classes": list(wp2.mutants_only),
    }


def collect(store: Path, root: Path) -> dict[str, dict[str, Any]]:
    """The three output documents (classes, operators, checks), each with its ``sources`` block."""
    texts = {name: _store_text(store, name) for name in STORE_FILES}
    docs = {name: _repo_json(root, name) for name in REPO_FILES}
    for name in ("wp1_checks_v3", "wp1_checks_v2"):
        if docs[name][0]["operators_file"]["sha256"] != REPO_FILES["wp1_operators"][1]:
            raise ExportError(f"{name}: its operators_file is not the pinned wp1_operators.json")
    if docs["wp1_checks_v2"][0]["check_ids_file"]["sha256"] != REPO_FILES["check_ids_v2"][1]:
        raise ExportError("wp1_operator_checks_v2.json: its check_ids_file is not the pinned eval_v4_check_ids_v2.json")
    if _path(docs["safety_params"][0], "status") != "lane_g_v1" or \
            texts["wp2_thresholds_v2"][0].count(REPO_FILES["safety_params"][1]) != 1:
        raise ExportError("wp2_thresholds_v2.json does not name the pinned safety_params.json")
    thresholds = json.loads(texts["wp2_thresholds_v2"][0])
    classes = build_classes(texts["wp1_registration"][0])
    class_ids = [c["id"] for c in classes]
    try:
        wp2 = wp2_registration(texts["wp2_checks_v1"][0])
    except RegistrationTextError as exc:
        raise ExportError(str(exc)) from exc
    operators = build_operators(docs["wp1_operators"][0], docs["wp1_checks_v3"][0], docs["wp1_checks_v2"][0],
                                docs["check_ids_v2"][0], d3_reasons(texts["wp3_deviations"][0]), class_ids, wp2)
    predicates, record_dirs = record_predicates(root)
    checks = build_checks(texts["wp2_checks_v1"][0], thresholds, docs["safety_params"][0], docs["check_ids_v2"][0],
                          docs["wp1_checks_v3"][0], predicates, class_ids)

    def store_source(name: str) -> dict[str, str]:
        rel, pinned = STORE_FILES[name]
        entry = {"path": f"store {rel}", "sha256": texts[name][1]}
        if pinned is None:
            entry["note"] = "append-only file: the sha256 of the file at export; the section used is pinned below"
        return entry

    sections = [{"section": SECTION_NAMES[key], "sha256": sha} for key, sha in SECTION_SHA256.items()]
    repo = {name: {"path": rel, "sha256": docs[name][1]} for name, (rel, _) in REPO_FILES.items()}
    sources_classes = {"wp1_registration": store_source("wp1_registration"), "sections": sections[:1]}
    sources_operators = {"wp1_registration": store_source("wp1_registration"),
                         "wp3_deviations": store_source("wp3_deviations"), "sections": sections[2:],
                         **{k: repo[k] for k in ("wp1_operators", "wp1_checks_v3", "wp1_checks_v2", "check_ids_v2")}}
    sources_checks = {"wp2_checks_v1": store_source("wp2_checks_v1"),
                      "wp2_thresholds_v2": store_source("wp2_thresholds_v2"), "sections": sections[1:2],
                      **{k: repo[k] for k in ("wp1_checks_v3", "check_ids_v2", "safety_params")},
                      "checker_records": record_dirs}
    head = {"schema": SCHEMA, "exporter": EXPORTER}
    counts = {kind: sum(o["kind"] == kind for o in operators) for kind in ("scored", "not_applicable", "equivalent")}
    return {
        "classes.json": {**head, "classes": classes, "sources": sources_classes,
                         "note": "definitions translated from the registered Chinese (definition_zh), adding nothing; "
                                 "scene_fault is false for the classes the registration notes are about the robot's "
                                 "behaviour or a verdict; F13's name says checker, the paper's word for the verifier "
                                 "(the supplement's name is verifier false alarm)"},
        "operators.json": {**head, "operators": operators, "counts": {"registered": len(operators), **counts},
                           "sources": sources_operators,
                           "note": "pre_engine: the placements with a registered pre-engine rejection text; "
                                   "checker_predicates and fidelity_elements: the checker's predicates and truth "
                                   "elements registered for the operator; added_checks: the added checks owning the "
                                   "ids registered for it; equivalent operators have no class and test F13"},
        "checks.json": {**head, **checks, "sources": sources_checks},
    }


def dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


def write(docs: Mapping[str, Mapping], root: Path) -> list[Path]:
    out_dir = root / OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, doc in docs.items():
        path = out_dir / name
        path.write_text(dump(doc), encoding="utf-8", newline="\n")
        add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG,
                  ref=f"generated by {EXPORTER} from the registration store (WP1-operators-v1 §3-§5, WP2-checks-v1 §2, "
                      "wp2_thresholds_v2.json, WP3-analysis-DEVIATIONS D3) and repository files (its sources block)",
                  original_path=f"{EXPORTER} (generated; sources in the file's sources block)",
                  extra={"exporter": EXPORTER})
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed files")
    args = parser.parse_args(argv)
    try:
        docs = collect(args.store, args.root)
    except (ExportError, OSError, UnicodeDecodeError, ValueError, KeyError) as error:
        print(f"export_taxonomy: {error}", file=sys.stderr)
        return 1
    if args.check:
        diffs = []
        for name, doc in docs.items():
            path = args.root / OUTPUT_DIR / name
            if not path.is_file():
                diffs.append(f"{OUTPUT_DIR}/{name}: missing")
            elif path.read_text(encoding="utf-8") != dump(doc):
                diffs.append(f"{OUTPUT_DIR}/{name}: differs from the export")
        for line in diffs:
            print(f"DIFF {line}")
        print(f"export_taxonomy --check: {len(diffs)} differences")
        return 1 if diffs else 0
    for path in write(docs, args.root):
        print(f"export_taxonomy: -> {path.relative_to(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
