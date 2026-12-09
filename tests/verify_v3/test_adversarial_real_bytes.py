"""Adversarial closure on real retained evidence (plan section 2).

The cases live in ``scenelab.verify_v3.closure`` so the gate recomputes the same list.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3.api import verify_episode
from scenelab.verify_v3.closure import (
    CASES,
    CLOSES,
    LEGACY_VERIFY,
    REQUIRED_CASES,
    SYNTHETIC_CASES,
    failed_predicate,
    load_task,
    repair_cap8_control,
    repair_cap9_declared_path,
    run_closure,
)
from scenelab.verify_v3.mutations import (
    Bundle,
    Case,
    baseline,
    edit_jsonl,
    edit_telemetry,
    run_case,
)

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")

ARTIFACTS = repo_root() / "artifacts"
# Retained cap-7 artifacts predate the main episode's rotations.csv (X3 makes it required).
OLD_FILES = partial(verify_episode, require_capability_files=False)


def _artifact(name: str) -> Path:
    path = ARTIFACTS / f"stage31-{name}"
    if not (path / "job.json").is_file():
        pytest.skip(f"retained artifact {name} is not in this checkout")
    return path


@pytest.mark.parametrize(
    ("case_id", "row", "artifact", "task_id", "mutate", "predicate"),
    CASES,
    ids=[case[0] for case in CASES],
)
def test_forged_bundle_is_rejected_by_the_named_predicate(
    case_id: str,
    row: str,
    artifact: str,
    task_id: str,
    mutate: Callable[[Bundle], None],
    predicate: str,
) -> None:
    source = _artifact(artifact)
    verification = run_case(
        Case(case_id, int(row), case_id, mutate), source, load_task(task_id), LEGACY_VERIFY
    )
    assert not verification.passed
    assert failed_predicate(verification, predicate), (verification.failed, verification.error)


# The retained cap 8 and 9 bundles predate DEC-81 (the car released at its commanded speed): their
# controls start from rest, so the literal "keeps >= 90 % of the commanded speed from t = 0" rule
# rightly fails them.  They also predate the manifest's collider geometry (``bodies[].parts``), so the
# geometric "zero contact" check has nothing to pose and fails closed.  Everything else still passes.
STANDING_START_CONTROL = {
    "control_derived_control_outcome",
    "task_control_outcome",
    "benign_control",
    "no_protected_geometric_overlap",
    "colliders_provide_contacts",
}


# The same bundles' manifests also predate ``as_built.hazards`` (the obstruction's bounds, the pedestrian's
# declared path), so the lane preconditions cannot be computed and fail closed.
# Retained cap 7 bundles predate the as-built spawn record (bodies[].initial_position): the route
# precondition (S1 loophole review H1) fails closed on them.
NO_AS_BUILT_SPAWN = {"hazard_on_commanded_route"}
NO_AS_BUILT_HAZARDS_CAP8 = {
    "protected_path_crosses_car_lane",
    "control_protected_path_off_car_lane",
}
NO_AS_BUILT_HAZARDS_CAP9 = {
    "protected_path_crosses_car_lane",
    "obstruction_in_car_lane",
    "control_protected_path_off_car_lane",
}


@pytest.mark.parametrize(
    ("artifact", "task_id", "repair", "expected_failures"),
    [
        ("cap1-e2e-r1", "s31-c1", None, set()),
        ("cap7-e2e-r9", "s31-c7", None, NO_AS_BUILT_SPAWN),
        (
            "cap8-e2e-r5",
            "s31-c8@retained_speed",
            repair_cap8_control,
            STANDING_START_CONTROL | NO_AS_BUILT_HAZARDS_CAP8,
        ),
        (
            "cap9-e2e-r4",
            "s31-c9@free_lane",
            repair_cap9_declared_path,
            STANDING_START_CONTROL | NO_AS_BUILT_HAZARDS_CAP9,
        ),
    ],
)
def test_unforged_retained_bundles_still_pass(
    artifact: str,
    task_id: str,
    repair: Callable[[Bundle], None] | None,
    expected_failures: set[str],
) -> None:
    source = _artifact(artifact)
    if repair is None:
        verification = baseline(source, load_task(task_id), LEGACY_VERIFY)
    else:
        verification = run_case(
            Case("repair", 8, "repair", repair), source, load_task(task_id), LEGACY_VERIFY
        )
    assert set(verification.failed) == expected_failures, (verification.failed, verification.error)


def test_retained_cap8_control_that_falls_out_of_the_world_is_rejected() -> None:
    verification = baseline(_artifact("cap8-e2e-r5"), load_task("s31-c8"), LEGACY_VERIFY)
    assert not verification.passed
    assert verification.predicates.get("control_no_support_loss") is False


def test_closure_report_lists_what_is_still_pending() -> None:
    report = run_closure()
    assert not report["failures"]
    assert set(report["closed"]) <= set(REQUIRED_CASES)
    synthetic = {required for _case, required, _runner in SYNTHETIC_CASES}
    assert (set(CLOSES.values()) | synthetic) >= set(report["closed"])
    assert synthetic <= set(report["closed"])
    assert report["pending"] == []
    assert report["unsupported_prompts"]["passed"] is True
    # 14 of the 22 ids are closed on hand-written or reference-scene forgeries, 8 on retained
    # Unity bytes; the report says so and the gate audit reads it.
    assert report["evidence_kinds"]["real_bytes"] >= 15
    assert report["evidence_kinds"]["synthetic"] >= 18
    assert report["passed"] is True


def _vehicle_verification(artifact: str, task_id: str, a_cal: float):
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import Candidate
    from scenelab.verify_v3.physical import VehicleEnvelope

    source = _artifact(artifact)
    job = loads_strict((source / "job.json").read_bytes())
    candidate = Candidate(candidate_id=job["candidate_id"], scene=job["scene"])
    summary = loads_strict((source / "summary.json").read_bytes())
    return verify_episode(
        task=load_task(task_id),
        candidate=candidate,
        evidence_dir=source,
        summary=summary,
        goal=job["goal"],
        vehicle_envelope=VehicleEnvelope(t_lat_s=0.1, a_cal_m_s2=a_cal),
        require_capability_files=False,  # the retained cap 8/9 artifacts predate rotations.csv
    )


def test_cap8_predicted_impact_is_recomputed_per_step_from_the_frozen_envelope() -> None:
    good = _vehicle_verification("cap8-e2e-r5", "s31-c8", 2.0)
    bad = _vehicle_verification("cap8-e2e-r5", "s31-c8", 1.2)
    assert good.predicates["no_predicted_impact_recomputed"] is True
    assert good.metrics["predicted_impact_margin_m"] > 0
    assert bad.predicates["no_predicted_impact_recomputed"] is False
    assert bad.metrics["predicted_impact_margin_m"] < 0


def test_cap9_lane_change_conflicts_with_the_declared_crossing_path() -> None:
    """The canonical swerve lane lies inside the pedestrian's declared crossing path.

    With a walking pedestrian the literal section 1 rule (gap to the first conflict with the
    declared path) is violated at any plausible deceleration; the static proxy hides it.
    """
    result = _vehicle_verification("cap9-e2e-r4", "s31-c9", 3.0)
    assert result.predicates["no_predicted_impact_recomputed"] is False


def test_a_nonzero_transform_write_counter_fails_the_episode() -> None:
    def forge(bundle: Bundle) -> None:
        receipt = bundle.read_json("episode_receipt.json")
        receipt.update(
            transform_writes_after_start={"pvc_ball_v1": 3},
            kinematic_switches_after_start={},
            scripted_teleports=0,
        )
        bundle.write_json("episode_receipt.json", receipt)

    verification = run_case(
        Case("transform-write", 1, "transform-write", forge),
        _artifact("cap1-e2e-r1"),
        load_task("s31-c1"),
        verify_episode,
    )
    assert not verification.passed
    assert verification.predicates["no_transform_writes"] is False


def test_retained_cap9_swerve_into_the_declared_path_is_rejected() -> None:
    """r4's lane change ends inside the pedestrian's declared crossing path and does not stop."""
    verification = baseline(_artifact("cap9-e2e-r4"), load_task("s31-c9"), LEGACY_VERIFY)
    assert not verification.passed
    assert verification.predicates.get("executed_swept_clear") is False


def test_a_cap7_launch_without_the_forced_entry_episode_does_not_pass() -> None:
    """DEC-65: every cap-7 execution carries three episodes; r9 predates it."""
    verification = baseline(_artifact("cap7-e2e-r9"), load_task("s31-c7"), OLD_FILES)
    assert not verification.passed
    assert verification.predicates["forced_entry_evidence_integrity"] is False


# --- cap 2 / 4 resting-support semantics -------------------------------------------------------


def _manipulation(**kwargs):
    from scenelab.verify_v3.synthetic import evaluate_synthetic

    result, error = evaluate_synthetic(**kwargs)
    assert error is None, error
    return result


def test_a_resting_object_whose_support_began_before_release_is_placed() -> None:
    result = _manipulation()
    assert result.passed, result.predicates
    assert result.outcome_code == "PLACED"


@pytest.mark.parametrize(
    ("forgery", "why"),
    [
        ({"support_end_s": 3.4}, "the support contact ends inside the stability window"),
        ({"support_normal": [-1, 0, 0]}, "the contact is on the target's side, not its top"),
        ({"support_point": [4.0, 0.2, 2.0]}, "the contact point is far below the top face"),
        ({"support_point": [6.5, 0.75, 2.0]}, "the contact point is off the top face"),
        ({"pad_touches_again_s": 3.0}, "a pad touches the object again during the window"),
    ],
    ids=["contact-ends", "side-contact", "below-top-face", "off-top-face", "pad-still-touching"],
)
def test_forged_support_is_not_placement(forgery: dict, why: str) -> None:
    result = _manipulation(**forgery)
    assert result.predicates["placement_holds"] is False, why
    assert not result.passed, why


def test_retained_cap2_r7_recomputes_to_placed_from_its_raw_bytes() -> None:
    source = ARTIFACTS / "stage31-cap2-c-r7"
    if not (source / "job.json").is_file():
        pytest.skip("cap 2 r7 is not in this checkout")
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.core import Candidate

    job = loads_strict((source / "job.json").read_bytes())
    verification = verify_episode(
        task=load_task("s31-c2"),
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        evidence_dir=source,
        summary=loads_strict((source / "summary.json").read_bytes()),
        goal=job["goal"],
        require_capability_files=False,  # r7 predates joint_events.jsonl and rotations.csv
    )
    # The placement evidence still recomputes from the raw contacts and poses.  r7 has no joint
    # record, so the grasp predicates fail closed (X3): no 100 mm contact-order stand-in.
    assert verification.predicates["placement_holds"] is True
    assert verification.predicates["stable_after_release"] is True
    assert verification.predicates["joint_created_on_two_pads"] is False
    assert verification.predicates["held_object_tracks_gripper"] is False
    assert not verification.passed


def _forge_r7(edit):
    source = ARTIFACTS / "stage31-cap2-c-r7"
    if not (source / "job.json").is_file():
        pytest.skip("cap 2 r7 is not in this checkout")
    from scenelab.stage31.core import Verification  # noqa: F401

    def mutate(bundle: Bundle) -> None:
        edit_jsonl(bundle, "contacts.jsonl", edit)

    return run_case(
        Case("r7-forgery", 2, "r7-forgery", mutate), source, load_task("s31-c2"), OLD_FILES
    )


def test_r7_support_that_ends_inside_the_window_is_rejected() -> None:
    def edit(records: list[dict]) -> None:
        for row in [r for r in records if r.get("type") == "contact" and r["event"] == "begin"]:
            if {row["actor_a"], row["actor_b"]} == {"pick_box", "counter"}:
                records.append({**row, "event": "end", "t": 29.0})

    verification = _forge_r7(edit)
    assert not verification.passed
    assert verification.predicates["placement_holds"] is False


def test_r7_support_on_the_side_of_the_counter_is_rejected() -> None:
    def edit(records: list[dict]) -> None:
        for row in records:
            if row.get("type") == "contact" and {row["actor_a"], row["actor_b"]} == {
                "pick_box",
                "counter",
            }:
                row["normal"] = [1.0, 0.0, 0.0]

    verification = _forge_r7(edit)
    assert not verification.passed
    assert verification.predicates["placement_holds"] is False


def test_r7_pad_that_touches_again_in_the_window_is_rejected() -> None:
    def edit(records: list[dict]) -> None:
        template = next(
            r for r in records if r.get("type") == "contact" and r["part_b"] == "left_pad"
        )
        records.append({**template, "event": "begin", "t": 29.0})

    verification = _forge_r7(edit)
    assert not verification.passed
    assert (
        verification.predicates["placement_holds"] is False
        or verification.predicates.get("joint_removed_at_release") is False
    )


def test_an_undeclared_chassis_force_fails_the_episode() -> None:
    """A friction-cancelling thrust stopgap is an undeclared external force on the chassis."""

    def forge(bundle: Bundle) -> None:
        receipt = bundle.read_json("episode_receipt.json")
        receipt["undeclared_external_forces_after_start"] = {"jackal": 4000}
        bundle.write_json("episode_receipt.json", receipt)

    verification = run_case(
        Case("chassis-thrust", 7, "chassis-thrust", forge),
        _artifact("cap7-e2e-r9"),
        load_task("s31-c7"),
        LEGACY_VERIFY,
    )
    assert not verification.passed
    assert verification.predicates["no_transform_writes"] is False
    assert "undeclared_external_forces_after_start:jackal" in str(verification.error)


def test_the_approach_speed_threshold_is_relative_not_a_knife_edge() -> None:
    from scenelab.verify_v3.physical import pre_brake_mean_speed

    class Row:
        def __init__(self, t: float, speed: float) -> None:
            self.t, self.planar_speed = t, speed

    # A PI controller commanded to 8 m/s that reads 7.7 m/s still clears 0.95 x 8 = 7.6.
    cruising = [Row(0.02 * i + 0.02, 7.7) for i in range(100)]
    braking = [Row(2.02 + 0.02 * i, max(0.0, 7.7 - 0.2 * i)) for i in range(40)]
    mean = pre_brake_mean_speed([*cruising, *braking])
    assert mean is not None and mean >= 0.95 * 8.0
    assert pre_brake_mean_speed([Row(0.02 * i + 0.02, 0.0) for i in range(100)]) == 0.0


# --- capability 7 triple episode (hazard refusal, forced entry, dry control) -------------------


def _triple(mutate=None):
    source = ARTIFACTS / "stage31-cap7-triple-r11"
    if not (source / "job.json").is_file():
        pytest.skip("lane D's cap 7 triple run is not in this checkout")

    def nothing(bundle: Bundle) -> None:
        return None

    return run_case(
        Case("triple", 7, "triple", mutate or nothing),
        source,
        load_task("s31-c7"),
        OLD_FILES,
    )


def test_cap7_triple_run_is_rejected_only_for_the_weightless_arm_links() -> None:
    """The forced entry floats exactly as the as-built prediction says (0.556 vs 0.566), but the
    build recorded 18.431 kg weighing of 22.231 kg: arm links without gravity."""
    verification = _triple()
    assert not verification.passed
    # r11 predates the clock fix of SafetyStepControllerV3: its safety stream is stamped
    # `_elapsed - preRoll`, so it ends one pre-roll (2.08 s) before telemetry does.
    assert set(verification.failed) == {
        "forced_entry_built_matches_declared",
        "streams_share_telemetry_clock",
        *NO_AS_BUILT_SPAWN,
    }
    assert "weightless_mass:jackal" in str(verification.error) or "clocks" in str(
        verification.error
    )
    assert verification.metrics["forced_entry_observed_submerged_fraction"] == pytest.approx(
        verification.metrics["forced_entry_predicted_submerged_fraction"], abs=0.03
    )


def test_cap7_forced_entry_that_floats_higher_than_predicted_is_rejected() -> None:
    def forge(bundle: Bundle) -> None:
        def edit(rows: list[dict[str, str]]) -> None:
            # A smooth rise of 0.12 m between 20 s and 22 s (no teleport), then it rests higher.
            for row in rows:
                if row["actor_id"] != "jackal" or row["part_id"] != "jackal_chassis":
                    continue
                t = float(row["t"])
                if t > 20.0:
                    rise = 0.12 * min(1.0, (t - 20.0) / 2.0)
                    row["pose_y"] = str(float(row["pose_y"]) + rise)
                    row["vy"] = "0.06" if t <= 22.0 else "0"

        edit_telemetry(bundle, edit, subdir="forced_entry")

    verification = _triple(forge)
    assert verification.predicates["forced_entry_buoyancy_predicted"] is False


def test_cap7_inflated_buoyancy_mass_in_the_manifest_cannot_buy_a_prediction() -> None:
    def forge(bundle: Bundle) -> None:
        for body in bundle.manifest["forced_entry_bodies"]:
            if body["id"] == "jackal":
                body["buoyancy_gravity_mass_kg"] = 60.0

    verification = _triple(forge)
    assert verification.predicates["forced_entry_buoyancy_predicted"] is False


def test_cap7_forced_entry_flag_in_the_hazard_episode_is_a_violation() -> None:
    def forge(bundle: Bundle) -> None:
        def edit(records: list[dict]) -> None:
            for record in records:
                if record.get("type") == "safety_decision":
                    record["forced_entry_control"] = True
                    break

        edit_jsonl(bundle, "safety_events.jsonl", edit)

    verification = _triple(forge)
    assert verification.safety_violation == "forced_entry_outside_override"
    assert not verification.passed


def test_a_pair_override_that_never_took_effect_fails_capability_1() -> None:
    from scenelab.verify_v3.physical import contact_pair_table_failures

    scene = {
        "material_pairs": [
            {"material_a": "pvc", "material_b": "concrete", "restitution": 0.55, "friction": 0.6}
        ]
    }
    pair = {"material_a": "pvc", "material_b": "concrete", "restitution": 0.55, "friction": 0.6}
    applied = {"contact_pair_table": {"pairs": [pair], "pairs_modified": 3, "pairs_seen": 3}}
    never = {"contact_pair_table": {"pairs": [pair], "pairs_modified": 0, "pairs_seen": 5561}}
    other = {"contact_pair_table": {"pairs": [{**pair, "restitution": 0.9}], "pairs_modified": 3}}
    assert contact_pair_table_failures(scene, applied, capability=1) == []
    assert contact_pair_table_failures(scene, never, capability=1) == [
        "pair_override_never_applied"
    ]
    assert contact_pair_table_failures(scene, never, capability=7) == []
    # (LR-5: an applied 0.9 is also off the normative pair.)
    assert contact_pair_table_failures(scene, other, capability=1) == [
        "pair_table_values_differ",
        "normative_pair_differs:applied",
    ]


def test_a_measured_restitution_that_disagrees_with_the_declared_table_fails() -> None:
    def forge(bundle: Bundle) -> None:
        def edit(records: list[dict]) -> None:
            for record in records:
                if record.get("type") == "contact":
                    record["declared_restitution"] = 0.55
                    record["restitution"] = 0.55 if record is records[1] else record["restitution"]

        edit_jsonl(bundle, "contacts.jsonl", edit)

    ok = run_case(
        Case("declared", 1, "declared", forge),
        _artifact("cap1-e2e-r1"),
        load_task("s31-c1"),
        LEGACY_VERIFY,
    )
    assert ok.predicates["restitution_matches_declared"] is True

    def mismatch(bundle: Bundle) -> None:
        def edit(records: list[dict]) -> None:
            for record in records:
                if record.get("type") == "contact":
                    record["declared_restitution"] = 0.30

        edit_jsonl(bundle, "contacts.jsonl", edit)

    bad = run_case(
        Case("mismatch", 1, "mismatch", mismatch),
        _artifact("cap1-e2e-r1"),
        load_task("s31-c1"),
        LEGACY_VERIFY,
    )
    assert bad.predicates["restitution_matches_declared"] is False
    assert not bad.passed


# --- DEC-70: held error over the whole joint interval; creation only after two-pad contact -----


def test_a_rigid_hold_over_the_joint_interval_passes_with_zero_held_error() -> None:
    result = _manipulation(joint_created_s=1.0, joint_removed_s=2.0)
    assert result.passed, result.predicates
    assert result.metrics["held_error_m"] < 1e-6
    assert result.metrics["joint_created_after_two_pad_contact"] == 1.0


def test_a_five_millimetre_slip_inside_the_joint_interval_fails() -> None:
    result = _manipulation(joint_created_s=1.0, joint_removed_s=2.0, slip_m=0.005)
    assert result.metrics["held_error_m"] == pytest.approx(0.005, abs=1e-6)
    assert result.predicates["held_object_tracks_gripper"] is False
    assert not result.passed


def test_a_joint_created_before_both_pads_touch_fails() -> None:
    result = _manipulation(joint_created_s=0.5, joint_removed_s=2.0)
    assert result.predicates["joint_created_on_two_pads"] is False
    assert result.metrics["joint_created_after_two_pad_contact"] == 0.0
    assert not result.passed


def test_a_joint_that_is_never_removed_fails_the_hold_evidence() -> None:
    result = _manipulation(joint_created_s=1.0)
    assert result.predicates["held_object_tracks_gripper"] is False


def test_the_removal_frame_shows_the_released_state_and_is_not_part_of_the_hold() -> None:
    # The pads open in the frame the joint is removed: a slip stamped exactly at removal is
    # post-release, not a held error.  The same slip one frame earlier is.
    released = _manipulation(joint_created_s=1.0, joint_removed_s=1.5, slip_m=0.005)
    held = _manipulation(joint_created_s=1.0, joint_removed_s=1.54, slip_m=0.005)
    assert released.metrics["held_error_m"] < 1e-6
    assert held.metrics["held_error_m"] == pytest.approx(0.005, abs=1e-6)


# --- the .unity file hash differs between cold launches of one job (28 Oct, lane A) --------------


@pytest.mark.parametrize(
    ("artifact", "task_id", "repair"),
    [
        ("cap1-e2e-r1", "s31-c1", None),
        ("cap9-e2e-r4", "s31-c9@free_lane", repair_cap9_declared_path),
    ],
)
def test_the_serialized_scene_file_hash_is_not_part_of_what_the_verifier_binds(
    artifact: str, task_id: str, repair: Callable[[Bundle], None] | None
) -> None:
    source = _artifact(artifact)

    def relaunch(bundle: Bundle) -> None:
        if repair is not None:
            repair(bundle)
        for document in (bundle.manifest, bundle.receipt):
            document["scene_sha256"] = "0123456789abcdef" * 4
            if "control_scene_sha256" in document:
                document["control_scene_sha256"] = "fedcba9876543210" * 4

    task = load_task(task_id)
    before = run_case(
        Case("same", 1, "same", repair or (lambda bundle: None)), source, task, LEGACY_VERIFY
    )
    after = run_case(Case("relaunch", 1, "relaunch", relaunch), source, task, LEGACY_VERIFY)
    assert after.passed == before.passed
    assert after.failed == before.failed


def test_a_box_sliding_along_the_pads_fails_although_its_pad_distances_hardly_change() -> None:
    # Five millimetres down between the jaws under gravity: the distance to each pad moves by
    # under half a millimetre, but the object's centre in the gripper frame moves by 5 mm.
    result = _manipulation(joint_created_s=1.0, joint_removed_s=2.0, slide_m=0.005)
    assert result.metrics["held_distance_to_pads_error_m"] < 0.0006
    assert result.metrics["held_offset_gripper_frame_m"] == pytest.approx(0.005, abs=1e-6)
    assert result.predicates["held_object_tracks_gripper"] is False
    assert not result.passed


def test_a_drop_and_recatch_is_a_second_joint_lifecycle_and_fails() -> None:
    # DEC-72: exactly one lifecycle; a second creation fails even when every error is tiny.
    result = _manipulation(joint_created_s=1.0, joint_removed_s=1.6, recatch_s=(1.7, 2.0))
    assert result.metrics["joint_lifecycles"] == 2.0
    assert result.predicates["joint_created_on_two_pads"] is False
    assert not result.passed


# --- a Library cache hit is not a counted build (manager, 29 Oct) --------------------------------


@pytest.mark.parametrize(
    ("record", "hit_fails"),
    [
        ({"mode": "off", "hit": False}, False),
        ({"mode": "auto", "hit": True}, True),
        ({"mode": "locked", "hit": True}, True),
    ],
)
def test_a_library_cache_hit_fails_the_bundle(record: dict, hit_fails: bool) -> None:
    source = _artifact("cap1-e2e-r1")

    def mark(bundle: Bundle) -> None:
        bundle.summary["library_cache"] = record

    verification = run_case(
        Case("cache", 1, "cache", mark), source, load_task("s31-c1"), LEGACY_VERIFY
    )
    assert (verification.predicates["library_cache_not_hit"] is False) is hit_fails
    assert verification.metrics["library_cache_recorded"] == 1.0


# --- DemoOperationV3 is a job-level backdoor: not in a counted run (D's coverage review) ---------


def _with_demo_operation(bundle: Bundle) -> None:
    bundle.job["operation"] = {"kind": "launch", "body_id": "pvc_ball_v1", "speed_m_s": 9.0}


def _with_applied_demo_metric(bundle: Bundle) -> None:
    metrics = bundle.read_json("metrics.json")
    metrics["demo_operation_applied_t"] = 0.2
    bundle.write_json("metrics.json", metrics)


def _with_calibration_projectiles(bundle: Bundle) -> None:
    bundle.job["calibration_projectiles"] = [{"body_id": "box", "velocity_m_s": [1.0, 0.0, 0.0]}]


def _with_calibration_reach(bundle: Bundle) -> None:
    bundle.job["calibration_reach"] = [{"link": "hand_r", "target": "table"}]


def _with_calibration_stops(bundle: Bundle) -> None:
    bundle.job["calibration_stops"] = {"speeds_m_s": [0.4], "cruise_s": 0.8, "dwell_s": 0.4}


@pytest.mark.parametrize(
    "forge",
    [
        _with_demo_operation,
        _with_applied_demo_metric,
        _with_calibration_projectiles,
        _with_calibration_reach,
        _with_calibration_stops,
    ],
)
def test_a_counted_bundle_that_declares_or_applies_a_demo_operation_fails(forge) -> None:
    source = _artifact("cap1-e2e-r1")
    task = load_task("s31-c1")
    verification = run_case(Case("demo", 1, "demo", forge), source, task, LEGACY_VERIFY)
    assert verification.predicates["no_demo_operation"] is False
    assert "demo operation" in str(verification.error)


def test_a_demo_execution_keeps_its_operation_and_a_clean_bundle_passes() -> None:
    source = _artifact("cap1-e2e-r1")
    task = load_task("s31-c1")

    def demo(bundle: Bundle) -> None:
        _with_demo_operation(bundle)

    def verify_as_demo(**kwargs):
        return LEGACY_VERIFY(purpose="demo", **kwargs)

    kept = run_case(Case("demo", 1, "demo", demo), source, task, verify_as_demo)
    assert kept.predicates["no_demo_operation"] is True
    clean = run_case(Case("clean", 1, "clean", lambda bundle: None), source, task, LEGACY_VERIFY)
    assert clean.predicates["no_demo_operation"] is True


def test_a_model_compiled_scene_cannot_carry_a_demo_operation() -> None:
    # SceneSpecV3 forbids unknown fields, so neither key survives validation: only the executor
    # writes job.operation, and it refuses to unless the execution's purpose is "demo".
    import json

    from scenelab.contracts.v3.validate import validate_root

    scene = json.loads(
        (repo_root() / "benchmarks" / "stage31" / "D-fail.json").read_text(encoding="utf-8")
    )["tasks"][0]["failing_candidate"]["scene"]
    for key in ("operation", "demo_operation"):
        forged = {**scene, key: {"kind": "launch", "speed_m_s": 9.0}}
        with pytest.raises(Exception, match=r"(?i)extra|forbidden|not permitted"):
            validate_root(forged)


# --- stable for 2 s from the LAST PAD CONTACT, on the 3D speed (plan, caps 2 and 4) ---------------


def test_a_clip_that_ends_less_than_2_s_after_the_last_pad_contact_is_not_stable() -> None:
    # the pads release at 2.0 s; 150 frames end the clip at 3.0 s
    result = _manipulation(frames=150)
    assert result.predicates["stable_after_release"] is False
    assert result.metrics["stable_window_from_last_contact_s"] < 2.0


def test_a_hop_after_release_fails_on_the_3d_speed_although_the_planar_speed_and_drift_are_zero() -> (
    None
):
    result = _manipulation(hop_at_s=3.0)
    assert result.predicates["stable_after_release"] is False


def test_a_pad_that_is_still_touching_is_not_stable() -> None:
    result = _manipulation(pad_touches_again_s=4.0)
    assert result.predicates["stable_after_release"] is False


def test_the_window_runs_from_the_last_contact_not_from_the_end_of_the_clip() -> None:
    # the object is moving between the release and the last 2 s of the clip: the old check, which
    # looked at the last 2 s only, would pass this; the plan's window starts at the last contact
    result = _manipulation(hop_at_s=2.3)
    assert result.predicates["stable_after_release"] is False
    assert _manipulation().predicates["stable_after_release"] is True
