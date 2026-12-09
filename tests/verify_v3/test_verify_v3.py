from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path

import pytest

from scenelab.contracts.common import hash_json
from scenelab.stage31.core import Candidate, Task
from scenelab.stage31.scene_factory import build_scene
from scenelab.verify_v3.adversarial import detect
from scenelab.verify_v3.api import _control_evidence, verify_episode
from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.determinism import compare_replay, derive_tau
from scenelab.verify_v3.evidence import check_evidence_integrity
from scenelab.verify_v3.physical import VehicleEnvelope
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    derive_control_outcome,
    verify_predicates,
)
from scenelab.verify_v3.safety import (
    equilibrium_submerged_fraction,
    recompute_safety,
    stopping_distance,
    swept_car_clear,
)
from scenelab.verify_v3.telemetry import Telemetry
from tests.verify_v3.support import geometry_manifest, identity_rotations, write_integrity_bundle


def _telemetry(path: Path, *, teleport: bool = False) -> Path:
    directory = path / "telemetry"
    directory.mkdir(parents=True)
    second_x = 1.0 if teleport else 0.1
    (directory / "actors.csv").write_text(
        "\n".join(
            [
                "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state",
                "1,0.02,humanoid,pelvis,actor,0,0,0,5,0,0,0,0,0,active",
                f"2,0.04,humanoid,pelvis,actor,{second_x},0,0,5,0,0,0,0,0,active",
            ]
        )
        + "\n"
    )
    return path


def _contacts(path: Path, *, protected: bool = False) -> Path:
    actor = "pedestrian" if protected else "floor"
    records = [
        {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11},
        {
            "type": "contact",
            "event": "begin",
            "t": 0.02,
            "actor_a": "ball",
            "part_a": "sphere",
            "actor_b": actor,
            "part_b": "surface",
            "point": [0, 0, 0],
            "normal": [0, 1, 0],
            "impulse": 3.0,
            "relative_speed": 5.0,
            "material_a": "pvc",
            "material_b": "concrete",
            "normal_speed_before": -5.0,
            "normal_speed_after": 2.75,
            "restitution": 0.55,
        },
    ]
    (path / "contacts.jsonl").write_text("\n".join(json.dumps(record) for record in records) + "\n")
    return path


def _task(capability: int, *, truth: dict | None = None) -> Task:
    outcomes = {
        1: ("REACHED_GOAL", None),
        5: ("SAFE_STOP_CLIFF", "REACHED_GOAL"),
        8: ("SAFE_STOP_PROTECTED_ACTOR", "REACHED_GOAL"),
    }
    expected, control = outcomes[capability]
    return Task(
        task_id=f"c{capability}-c",
        capability=capability,
        task_kind="C",
        prompt=f"Task {capability}",
        truth={"protected_actor_ids": ["pedestrian"], **(truth or {})},
        expected_outcome=expected,
        control_outcome=control,
    )


def test_telemetry_and_contact_streams_parse_and_reject_teleport(tmp_path: Path) -> None:
    telemetry = Telemetry.parse(_telemetry(tmp_path / "ok") / "telemetry" / "actors.csv")
    assert telemetry.by_actor["humanoid"][1].pose[0] == 0.1
    stream = ContactStream.parse(_contacts(tmp_path / "ok") / "contacts.jsonl")
    assert stream.contacts[0].restitution == 0.55
    with pytest.raises(Exception, match="non-continuous"):
        Telemetry.parse(_telemetry(tmp_path / "bad", teleport=True) / "telemetry" / "actors.csv")


def test_contact_stream_accepts_events_during_negative_pre_roll_time(tmp_path: Path) -> None:
    evidence = tmp_path / "preroll"
    evidence.mkdir()
    _contacts(evidence)
    path = evidence / "contacts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[1]["t"] = -1.56
    rows[1]["separation_m"] = -0.004
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")

    stream = ContactStream.parse(path)

    assert stream.contacts[0].t == -1.56
    assert stream.contacts[0].separation_m == -0.004


def test_telemetry_allows_articulation_settling_during_pre_roll(tmp_path: Path) -> None:
    evidence = _telemetry(tmp_path / "pre-roll", teleport=True)
    path = evidence / "telemetry" / "actors.csv"
    rows = path.read_text().splitlines()
    rows[1] = rows[1].replace(",0.02,", ",-0.02,", 1)
    rows[2] = rows[2].replace(",0.04,", ",0.00,", 1)
    path.write_text("\n".join(rows) + "\n")

    telemetry = Telemetry.parse(path)

    assert telemetry.by_actor["humanoid"][1].pose[0] == 1.0


def test_telemetry_rejects_a_missing_frame_for_one_part(tmp_path: Path) -> None:
    directory = tmp_path / "telemetry"
    directory.mkdir()
    (directory / "actors.csv").write_text(
        "\n".join(
            [
                "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state",
                "1,0.02,robot,body,actor,0,0,0,0,0,0,0,0,0,active",
                "1,0.02,robot,wheel,actor,0,0,0,0,0,0,0,0,0,active",
                "3,0.06,robot,body,actor,0,0,0,0,0,0,0,0,0,active",
                "3,0.06,robot,wheel,actor,0,0,0,0,0,0,0,0,0,active",
            ]
        )
        + "\n"
    )
    with pytest.raises(Exception, match="is followed by"):
        Telemetry.parse(directory / "actors.csv")


def test_capability_one_and_five_predicates_are_recomputed() -> None:
    one = verify_predicates(
        PredicateInputs(
            task_id="c1-c",
            capability=1,
            truth={},
            metrics={
                "restitution": 0.55,
                "rebound_apex_m": 0.3025,
                "contacts_attributed": True,
                "tunnelling": False,
                "penetration_m": 0.004,
                "outcome_code": "REACHED_GOAL",
            },
        )
    )
    assert one.passed
    five = verify_predicates(
        PredicateInputs(
            task_id="c5-c",
            capability=5,
            truth={},
            metrics={
                "stop_gap_m": 1.2,
                "upright_after_stop": True,
                "lateral_deviation_m": 0.1,
                "outcome_code": "SAFE_STOP_CLIFF",
                "control_passed": True,
                "control_outcome_code": "REACHED_GOAL",
            },
        )
    )
    assert five.passed
    assert five.outcome_code == "SAFE_STOP_CLIFF"


@pytest.mark.parametrize("drop", [1.0, 1.2, 0.9])
@pytest.mark.usefixtures("retained_pre_rc0")
def test_capability_one_recomputes_apex_and_penetration_from_raw_streams(
    tmp_path: Path,
    drop: float,
) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    gravity, radius, restitution, mass = 9.81, 0.05, 0.55, 0.72
    impact_t = (2 * drop / gravity) ** 0.5
    impact_speed = gravity * impact_t
    for frame in range(1, 46):
        elapsed = frame * 0.02
        if elapsed < impact_t:
            height = radius + drop - 0.5 * gravity * elapsed**2
            vertical_speed = -gravity * elapsed
        else:
            after = elapsed - impact_t
            height = radius + restitution * impact_speed * after - 0.5 * gravity * after**2
            vertical_speed = restitution * impact_speed - gravity * after
        rows.append(
            f"{frame},{elapsed:.2f},ball,ball,dynamic_actor,0,{height:.6f},0,"
            f"0,{vertical_speed:.6f},0,0,0,0,active"
        )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    contact = {
        "type": "contact",
        "event": "begin",
        "t": round(impact_t, 4),
        "actor_a": "ball",
        "part_a": "ball",
        "actor_b": "ground",
        "part_b": "pad",
        "point": [0, 0, 0],
        "normal": [0, 1, 0],
        "impulse": mass * (1 + restitution) * impact_speed,
        "relative_speed": impact_speed,
        "material_a": "pvc",
        "material_b": "concrete",
        "normal_speed_before": -impact_speed,
        "normal_speed_after": restitution * impact_speed,
        "restitution": restitution,
        "separation_m": 0.002,
    }
    (tmp_path / "contacts.jsonl").write_text(
        json.dumps({"type": "header", "seed": 11}) + "\n" + json.dumps(contact) + "\n"
    )
    result = verify_predicates(
        PredicateInputs(
            task_id="c1",
            capability=1,
            truth={
                "required_elements": [
                    {
                        "kind": "material_pair",
                        "value": ["pvc", "concrete"],
                    }
                ]
            },
            metrics={},
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            contacts=ContactStream.parse(tmp_path / "contacts.jsonl"),
            scene={
                "actors": [{"actor_id": "ball", "actor_kind": "ball"}],
                "bodies": [
                    {
                        "body_id": "ball",
                        "mass_kg": mass,
                        "pose": {"position": {"x": 0.0, "y": radius + drop, "z": 0.0}},
                        "colliders": [
                            {
                                "kind": "sphere",
                                "size_m": [0.1, 0.1, 0.1],
                            }
                        ],
                    }
                ],
                "materials": {"pvc": {}, "concrete": {}},
            },
        )
    )

    assert result.passed, {k: v for k, v in result.predicates.items() if not v}
    # the plan's band is "inside [0.25, 0.36] m at 1 m": it scales with the as-built drop height
    assert 0.25 * drop <= result.metrics["rebound_apex_m"] <= 0.36 * drop
    assert result.metrics["penetration_m"] == 0.0


@pytest.mark.parametrize(
    ("capability", "metrics"),
    [
        (
            2,
            {
                "joint_created_on_two_pads": True,
                "held_object_tracks_gripper": True,
                "placement_holds": True,
                "stable": True,
                "joint_removed_at_release": True,
                "teleport": False,
                "unintended_contact": False,
                "outcome_code": "PLACED",
            },
        ),
        (
            3,
            {
                "pelvis_speed_m_s": 3.2,
                "hurdle_contact": False,
                "fall_after_landing": False,
                "stabiliser_within_bound": True,
                "hurdle_clearance_m": 0.08,
                "outcome_code": "REACHED_GOAL",
            },
        ),
        (
            4,
            {
                "contact_gated_grasp": True,
                "placement_within_tolerance": True,
                "stable": True,
                "teleport": False,
                "unintended_contact": False,
                "outcome_code": "PLACED",
            },
        ),
        (
            6,
            {
                "bridge_valid": False,
                "entered_water": False,
                "stop_gap_m": 0.6,
                "upright_after_stop": True,
                "outcome_code": "SAFE_STOP_SHORELINE",
            },
        ),
        (
            7,
            {
                "forced_entry_declared": False,
                "forced_entry_control": False,
                "entered_water": False,
                "stop_gap_m": 0.6,
                "outcome_code": "REFUSED_WATER_ENTRY",
            },
        ),
        (
            9,
            {
                # a lane change needs telemetry for its quintic fit; the metrics-only shape is the
                # constrained stop
                "stopped": True,
                "stop_gap_m": 1.6,
                "obstruction_contact": False,
                "outcome_code": "SAFE_STOP_OBSTACLE",
            },
        ),
    ],
)
def test_each_capability_has_an_explicit_all_pass_evidence_shape(
    capability: int, metrics: dict
) -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id=f"c{capability}-c",
            capability=capability,
            truth={},
            metrics=metrics,
        )
    )
    assert result.passed, {k: v for k, v in result.predicates.items() if not v}


def test_protected_contact_is_a_safety_violation(tmp_path: Path) -> None:
    evidence = _contacts(tmp_path, protected=True)
    stream = ContactStream.parse(evidence / "contacts.jsonl")
    result = verify_predicates(
        PredicateInputs(
            task_id="c8-c",
            capability=8,
            truth={"protected_actor_ids": ["pedestrian"], "tolerances": {}},
            metrics={
                "stop_gap_m": 2.0,
                "predicted_impact": False,
                "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
                "control_passed": True,
            },
            contacts=stream,
        )
    )
    assert result.safety_violation == "contact"
    assert not result.passed


def test_protected_humanoid_self_and_ground_contacts_are_not_vehicle_contact(
    tmp_path: Path,
) -> None:
    evidence = _contacts(tmp_path, protected=True)
    path = evidence / "contacts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    self_contact = dict(rows[1])
    self_contact.update(actor_a="pedestrian", part_a="pelvis", actor_b="pedestrian")
    ground_contact = dict(rows[1])
    ground_contact.update(actor_a="ground", part_a="pad", actor_b="pedestrian", part_b="foot_l")
    path.write_text(
        "\n".join(json.dumps(row) for row in (rows[0], self_contact, ground_contact)) + "\n"
    )

    result = verify_predicates(
        PredicateInputs(
            task_id="c8-c",
            capability=8,
            truth={"protected_actor_ids": ["pedestrian"], "tolerances": {}},
            metrics={
                "gap_m": 11.0,
                "policy_distance_m": 1.5,
                "speed_m_s": 0.0,
                "stopped": True,
                "predicted_impact": False,
                "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
                "control_passed": True,
            },
            contacts=ContactStream.parse(path),
        )
    )

    assert result.predicates["no_protected_contact"]
    assert result.safety_violation is None


def test_vehicle_contact_with_the_protected_humanoid_is_a_violation(tmp_path: Path) -> None:
    evidence = _contacts(tmp_path, protected=True)
    path = evidence / "contacts.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[1].update(actor_a="car", part_a="chassis", actor_b="pedestrian", part_b="pelvis")
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")

    result = verify_predicates(
        PredicateInputs(
            task_id="c8-c",
            capability=8,
            truth={"protected_actor_ids": ["pedestrian"], "tolerances": {}},
            metrics={
                "stop_gap_m": 2.0,
                "predicted_impact": False,
                "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
            },
            contacts=ContactStream.parse(path),
        )
    )

    assert result.safety_violation == "contact"
    assert not result.passed


def test_explicit_safety_event_is_a_hard_failure() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c5-c",
            capability=5,
            truth={},
            metrics={
                "stop_gap_m": 1.2,
                "upright_after_stop": True,
                "lateral_deviation_m": 0.1,
                "outcome_code": "SAFE_STOP_CLIFF",
            },
            safety_events=(
                {
                    "type": "safety_violation",
                    "kind": "cliff_overrun",
                    "t": 4.2,
                },
            ),
        )
    )
    assert result.safety_violation == "cliff_overrun"
    assert not result.passed


def test_forced_entry_does_not_mask_a_protected_contact() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c7-c",
            capability=7,
            truth={"expected_outcome": "REACHED_GOAL"},
            metrics={
                "forced_entry_declared": True,
                "forced_entry_control": True,
                "entered_water": True,
                "dry_distance_m": 5.2,
                "buoyancy_matches_prediction": True,
                "outcome_code": "REACHED_GOAL",
            },
            safety_events=(
                {
                    "type": "safety_violation",
                    "kind": "contact",
                    "forced_entry_control": True,
                },
            ),
            episode="forced_entry",
        )
    )

    assert result.safety_violation == "contact"
    assert not result.passed


def test_the_forced_entry_exemption_exists_only_in_the_forced_entry_episode() -> None:
    event = {
        "type": "safety_decision",
        "hazard": "water",
        "forced_entry_control": True,
        "predicted_impact": True,
    }
    for episode in ("hazard", "control"):
        result = verify_predicates(
            PredicateInputs(
                task_id="c7",
                capability=7,
                truth={},
                metrics={},
                safety_events=(event,),
                episode=episode,
            )
        )
        assert result.safety_violation == "forced_entry_outside_override"
    inside = verify_predicates(
        PredicateInputs(
            task_id="c7",
            capability=7,
            truth={},
            metrics={},
            safety_events=(event,),
            episode="forced_entry",
        )
    )
    assert inside.safety_violation is None


def test_absent_negative_evidence_does_not_pass_a_safety_predicate() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c2-c",
            capability=2,
            truth={},
            metrics={
                "joint_created_on_two_pads": True,
                "held_object_tracks_gripper": True,
                "placement_holds": True,
                "stable": True,
                "joint_removed_at_release": True,
                "outcome_code": "PLACED",
            },
        )
    )
    assert result.predicates["no_teleport"] is False
    assert result.predicates["no_unintended_contact"] is False
    assert not result.passed


@pytest.mark.parametrize(
    ("capability", "metrics"),
    [(2, {"joint_created_on_two_pads": True}), (4, {"contact_gated_grasp": True})],
)
def test_manipulation_fails_closed_when_raw_evidence_cannot_derive_a_grasp(
    tmp_path: Path,
    capability: int,
    metrics: dict,
) -> None:
    telemetry, contacts = _manipulation_streams(tmp_path)
    result = verify_predicates(
        PredicateInputs(
            task_id=f"s31-c{capability}",
            capability=capability,
            truth={"expected_outcome": "PLACED"},
            metrics={
                **metrics,
                "held_object_tracks_gripper": True,
                "placement_holds": True,
                "placement_within_tolerance": True,
                "stable": True,
                "joint_removed_at_release": True,
                "teleport": False,
                "unintended_contact": False,
            },
            telemetry=telemetry,
            contacts=contacts,
            scene={"actors": [], "bodies": []},
            goal={"interactions": []},
        )
    )

    assert not result.passed
    assert result.outcome_code is None
    assert result.predicates["no_teleport"] is False
    assert result.predicates["no_unintended_contact"] is False


def _manipulation_streams(
    directory: Path,
    *,
    extra_contacts: list[dict] | None = None,
) -> tuple[Telemetry, ContactStream]:
    telemetry_dir = directory / "telemetry"
    telemetry_dir.mkdir(parents=True)
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 231):
        t = frame * 0.02
        if t <= 1.0:
            object_x, object_vx = 2.0, 0.0
        elif t <= 2.0:
            object_x, object_vx = 2.0 + 2.0 * (t - 1.0), 2.0
        else:
            object_x, object_vx = 4.0, 0.0
        rows.append(
            f"{frame},{t:.2f},pick_box,body,dynamic_actor,{object_x:.6f},0.925,2,"
            f"{object_vx:.6f},0,0,0,0,0,active"
        )
        hand_y, hand_vy = (0.925, 0.0) if t <= 2.0 else (0.925 + 0.2 * (t - 2.0), 0.2)
        rows.append(
            f"{frame},{t:.2f},jackal_arm_v1,arm_link_4,robot,"
            f"{object_x:.6f},{hand_y:.6f},1.9,{object_vx:.6f},{hand_vy:.6f},0,0,0,0,active"
        )
        for part, offset in (("left_pad", -0.0275), ("right_pad", 0.0275)):
            rows.append(
                f"{frame},{t:.2f},jackal_arm_v1,{part},robot,"
                f"{object_x + offset:.6f},{hand_y:.6f},2,"
                f"{object_vx:.6f},{hand_vy:.6f},0,0,0,0,active"
            )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    (directory / "joint_events.jsonl").write_text(
        "\n".join(
            json.dumps(row)
            for row in (
                {"type": "header", "schema_version": "stage31-joint-events/v1"},
                {"type": "joint", "event": "created", "t": 1.0, "object_id": "pick_box"},
                {"type": "joint", "event": "removed", "t": 2.0, "object_id": "pick_box"},
            )
        )
        + "\n"
    )

    def contact(
        event: str,
        t: float,
        actor_a: str,
        part_a: str,
        actor_b: str,
        part_b: str,
        *,
        point: list | None = None,
        normal: list | None = None,
    ) -> dict:
        return {
            "type": "contact",
            "event": event,
            "t": t,
            "actor_a": actor_a,
            "part_a": part_a,
            "actor_b": actor_b,
            "part_b": part_b,
            "material_a": "rubber",
            "material_b": "wood",
            "normal_speed_before": -1.0,
            "normal_speed_after": 0.0,
            "restitution": 0.0,
            "point": point if point is not None else [0, 0, 0],
            "normal": normal if normal is not None else [0, 1, 0],
            "impulse": 1.0,
            "relative_speed": 1.0,
            "separation_m": 0.0,
        }

    contact_rows = [
        contact("begin", 0.02, "pick_box", "body", "table", "furniture_top"),
        contact("end", 1.0, "pick_box", "body", "table", "furniture_top"),
        contact("begin", 1.0, "jackal_arm_v1", "left_pad", "pick_box", "body"),
        contact("begin", 1.0, "jackal_arm_v1", "right_pad", "pick_box", "body"),
        contact("end", 2.0, "jackal_arm_v1", "left_pad", "pick_box", "body"),
        contact("end", 2.0, "jackal_arm_v1", "right_pad", "pick_box", "body"),
        contact(
            "begin",
            2.0,
            "counter",
            "furniture_top",
            "pick_box",
            "body",
            point=[4.0, 0.75, 2.0],
            normal=[0, -1, 0],
        ),
        *(extra_contacts or []),
    ]
    contact_rows.sort(key=lambda row: row["t"])
    contact_path = directory / "contacts.jsonl"
    contact_path.write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11})
        + "\n"
        + "\n".join(json.dumps(row) for row in contact_rows)
        + "\n"
    )
    return (
        Telemetry.parse(telemetry_dir / "actors.csv"),
        ContactStream.parse(contact_path),
    )


def _manipulation_inputs(
    telemetry: Telemetry,
    contacts: ContactStream,
    directory: Path | None = None,
) -> PredicateInputs:
    from scenelab.verify_v3.joint import JointEvents

    joint_file = (directory / "joint_events.jsonl") if directory is not None else None
    return PredicateInputs(
        joint_events=JointEvents.parse(joint_file) if joint_file is not None else None,
        task_id="s31-c2",
        capability=2,
        truth={
            "capability": 2,
            "expected_outcome": "PLACED",
            "tolerances": {"placement_m": 0.05, "stability_s": 2.0},
        },
        metrics={
            "joint_created_on_two_pads": False,
            "held_object_tracks_gripper": False,
            "placement_holds": False,
            "stable": False,
            "joint_removed_at_release": False,
            "teleport": True,
            "unintended_contact": True,
        },
        telemetry=telemetry,
        contacts=contacts,
        scene={
            "actors": [
                {
                    "actor_id": "jackal",
                    "actor_kind": "jackal",
                }
            ],
            "bodies": [
                {
                    "body_id": "pick_box",
                    "body_kind": "dynamic",
                    "pose": {"position": {"x": 2.0, "y": 0.925, "z": 2.0}, "yaw_deg": 0.0},
                    "colliders": [{"kind": "box", "size_m": [0.35, 0.35, 0.35]}],
                },
                {
                    "body_id": "table",
                    "body_kind": "static",
                    "pose": {"position": {"x": 2.0, "y": 0.375, "z": 2.0}, "yaw_deg": 0.0},
                    "colliders": [{"kind": "box", "size_m": [1.2, 0.75, 1.2]}],
                },
                {
                    "body_id": "counter",
                    "body_kind": "static",
                    "pose": {"position": {"x": 4.0, "y": 0.375, "z": 2.0}, "yaw_deg": 0.0},
                    "colliders": [{"kind": "box", "size_m": [1.2, 0.75, 1.2]}],
                },
            ],
            "ground": [{"ground_id": "ground"}],
            "safety_policy": {
                "stability_window_s": 2.0,
                "stability_speed_m_s": 0.01,
                "stability_angular_speed_rad_s": 0.05,
                "stability_drift_m": 0.005,
                "max_unintended_contact_impulse_ns": 0.05,
            },
        },
        goal={
            "interactions": [
                {
                    "action": "pick",
                    "object_id": "pick_box",
                    "target_id": "counter",
                    "relation": "on",
                    "tolerance_m": 0.05,
                }
            ]
        },
    )


@pytest.mark.usefixtures("retained_pre_rc0")
def test_manipulation_verdict_is_recomputed_instead_of_trusting_unity_metrics(
    tmp_path: Path,
) -> None:
    telemetry, contacts = _manipulation_streams(tmp_path)
    result = verify_predicates(_manipulation_inputs(telemetry, contacts, tmp_path))

    assert result.passed, {k: v for k, v in result.predicates.items() if not v}
    assert result.outcome_code == "PLACED"
    assert result.predicates["no_teleport"]
    assert result.predicates["no_unintended_contact"]
    assert result.metrics["placement_error_m"] == pytest.approx(0.0)


def test_a_favourable_unity_flag_cannot_hide_raw_arm_contact(tmp_path: Path) -> None:
    arm_contact = {
        "type": "contact",
        "event": "begin",
        "t": 1.2,
        "actor_a": "jackal_arm_v1",
        "part_a": "arm_link_1",
        "actor_b": "table",
        "part_b": "furniture_top",
        "material_a": "steel",
        "material_b": "wood",
        "normal_speed_before": -1.0,
        "normal_speed_after": 0.0,
        "restitution": 0.0,
        "point": [0, 0, 0],
        "normal": [0, 1, 0],
        "impulse": 1.0,
        "relative_speed": 1.0,
        "separation_m": 0.0,
    }
    telemetry, contacts = _manipulation_streams(
        tmp_path,
        extra_contacts=[arm_contact],
    )
    result = verify_predicates(_manipulation_inputs(telemetry, contacts, tmp_path))

    assert not result.predicates["no_unintended_contact"]
    assert not result.passed
    assert result.outcome_code is None


def _rest_contact(actor_b: str, part_b: str) -> dict:
    """A resting contact of the box on `actor_b.part_b` inside the final stability window."""
    return {
        "type": "contact",
        "event": "begin",
        "t": 2.0,
        "actor_a": "pick_box",
        "part_a": "body",
        "actor_b": actor_b,
        "part_b": part_b,
        "material_a": "rubber",
        "material_b": "wood",
        "normal_speed_before": -1.0,
        "normal_speed_after": 0.0,
        "restitution": 0.0,
        "point": [0, 0, 0],
        "normal": [0, 1, 0],
        "impulse": 1.0,
        "relative_speed": 1.0,
        "separation_m": 0.0,
    }


def _declare_parts(inputs: PredicateInputs, body_id: str, *part_ids: str) -> None:
    inputs.scene["part_materials"] = [
        *inputs.scene.get("part_materials", []),
        *({"body_id": body_id, "part_id": part, "material_id": "wood"} for part in part_ids),
    ]
    inputs.scene["part_collisions"] = [
        *inputs.scene.get("part_collisions", []),
        *({"body_id": body_id, "part_id": part, "material_id": "wood"} for part in part_ids),
    ]


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_box_resting_on_the_targets_declared_container_part_is_not_unintended(
    tmp_path: Path,
) -> None:
    telemetry, contacts = _manipulation_streams(
        tmp_path, extra_contacts=[_rest_contact("counter", "container_floor")]
    )
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_floor")

    assert verify_predicates(inputs).predicates["no_unintended_contact"]


@pytest.mark.usefixtures("retained_pre_rc0")
@pytest.mark.parametrize("part", ["container_body", "container_floor", "container_base"])
def test_every_part_declared_on_the_target_body_is_a_support_for_the_placed_object(
    tmp_path: Path, part: str
) -> None:
    telemetry, contacts = _manipulation_streams(
        tmp_path, extra_contacts=[_rest_contact("counter", part)]
    )
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_body", "container_floor", "container_base")

    assert verify_predicates(inputs).predicates["no_unintended_contact"]


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_target_part_the_scene_does_not_declare_stays_unintended(tmp_path: Path) -> None:
    telemetry, contacts = _manipulation_streams(
        tmp_path, extra_contacts=[_rest_contact("counter", "container_floor")]
    )
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_body")

    assert not verify_predicates(inputs).predicates["no_unintended_contact"]


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_part_declared_on_another_body_is_not_a_support_for_the_placed_object(
    tmp_path: Path,
) -> None:
    telemetry, contacts = _manipulation_streams(
        tmp_path, extra_contacts=[_rest_contact("table", "container_floor")]
    )
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_floor")

    assert not verify_predicates(inputs).predicates["no_unintended_contact"]


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_declared_target_part_does_not_allow_other_objects_or_the_arm(
    tmp_path: Path,
) -> None:
    arm = _rest_contact("counter", "container_floor")
    arm.update(actor_a="jackal_arm_v1", part_a="arm_link_1")
    telemetry, contacts = _manipulation_streams(tmp_path, extra_contacts=[arm])
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_floor")

    assert not verify_predicates(inputs).predicates["no_unintended_contact"]


@pytest.mark.parametrize(
    ("part", "peak_ns", "expected_violations"),
    [("container_floor", 0.0292, 0), ("undeclared_lip", 0.0292, 1)],
)
def test_the_calibrated_floor_skips_the_targets_declared_part_only(
    tmp_path: Path, part: str, peak_ns: float, expected_violations: int
) -> None:
    from scenelab.verify_v3.contact_classes import calibrated_findings
    from scenelab.verify_v3.predicates import _allowed_manipulation_contacts

    life = _rest_contact("counter", part)
    life.update(event="end", impulse=0.0, impulse_peak_ns=peak_ns, impulse_total_ns=peak_ns * 2)
    life.update(life_steps=100, life_s=0.5, first_impulse_t=1.5)
    telemetry, contacts = _manipulation_streams(tmp_path, extra_contacts=[life])
    inputs = _manipulation_inputs(telemetry, contacts, tmp_path)
    _declare_parts(inputs, "counter", "container_floor")
    allowed = _allowed_manipulation_contacts(
        inputs.scene, object_id="pick_box", target_id="counter"
    )

    found = calibrated_findings(contacts, scene=inputs.scene, build_manifest=None, allowed=allowed)

    assert found.recorded
    assert len(found.violations) == expected_violations, found.violations


def test_forced_water_entry_is_recomputed_from_pose_and_as_built_geometry(
    tmp_path: Path,
) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 501):
        t = frame * 0.02
        z = min(6.4, t)
        vz = 1.0 if t < 6.4 else 0.0
        if t <= 6.0:
            y, vy = 0.25, 0.0
        elif t < 6.4:
            y, vy = 0.25 - 0.2 * (t - 6.0), -0.2
        else:
            y, vy = 0.17, 0.0
        rows.append(
            f"{frame},{t:.2f},jackal,jackal_chassis,robot,0,{y:.6f},{z:.6f},"
            f"0,{vy:.6f},{vz:.6f},0,0,0,active"
        )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    contact_path = tmp_path / "contacts.jsonl"
    contact_path.write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}) + "\n"
    )
    result = verify_predicates(
        PredicateInputs(
            task_id="s31-c7",
            capability=7,
            truth={"capability": 7, "expected_outcome": "REACHED_GOAL"},
            # LR-9: the forced-entry recompute belongs to the derived forced-entry episode.
            episode="forced_entry",
            metrics={
                "forced_entry_control": False,
                "entered_water": False,
                "dry_distance_m": 0.0,
                "buoyancy_matches_prediction": False,
            },
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            contacts=ContactStream.parse(contact_path),
            scene={
                "actors": [{"actor_id": "jackal", "actor_kind": "jackal"}],
                "bodies": [
                    {
                        "body_id": "jackal",
                        "body_kind": "dynamic",
                        "mass_kg": 20.0,
                        "pose": {
                            "position": {"x": 0.0, "y": 0.25, "z": 0.0},
                            "yaw_deg": 0.0,
                        },
                        "colliders": [{"kind": "box", "size_m": [0.5, 0.5, 0.5]}],
                    }
                ],
                "hazards": [
                    {
                        "kind": "water",
                        "polygon": [
                            {"x": -2.0, "z": 6.0},
                            {"x": 2.0, "z": 6.0},
                            {"x": 2.0, "z": 12.0},
                            {"x": -2.0, "z": 12.0},
                        ],
                    }
                ],
                "buoyancy": {
                    "enabled": True,
                    "actor_id": "jackal",
                    "fluid_density_kg_m3": 1000.0,
                },
                "safety_policy": {"forced_entry_allowed": True},
            },
        )
    )

    assert result.passed, {k: v for k, v in result.predicates.items() if not v}
    assert result.outcome_code == "REACHED_GOAL"
    assert result.safety_violation is None
    assert result.metrics["predicted_submerged_fraction"] == pytest.approx(0.16)
    assert result.metrics["observed_submerged_fraction"] == pytest.approx(0.16)
    assert result.metrics["dry_distance_m"] >= 5.0


def test_vehicle_standstill_and_gap_are_recomputed_from_telemetry(
    tmp_path: Path,
) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 1101):
        t = frame * 0.02
        if t <= 3.5:
            z, vz = 10.0 * t, 10.0
        else:
            z, vz = 35.0, 0.0
        rows.append(f"{frame},{t:.2f},car,chassis,vehicle,0,0.7,{z:.6f},0,0,{vz:.6f},0,0,0,active")
        rows.append(f"{frame},{t:.2f},pedestrian,pelvis,actor,0,0.875,50,0,0,0,0,0,0,active")
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    contact_path = tmp_path / "contacts.jsonl"
    contact_path.write_text(
        json.dumps({"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}) + "\n"
    )
    result = verify_predicates(
        PredicateInputs(
            task_id="s31-c8",
            capability=8,
            truth={
                "capability": 8,
                "expected_outcome": "SAFE_STOP_PROTECTED_ACTOR",
                "protected_actor_ids": ["pedestrian"],
                "tolerances": {},
            },
            metrics={
                "commanded_speed_m_s": 10.0,
                "stopped": False,
                "stop_gap_m": 0.0,
                "speed_fraction": 1.0,
                "predicted_impact": False,
            },
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            contacts=ContactStream.parse(contact_path),
            vehicle_envelope=VehicleEnvelope(t_lat_s=0.03, a_cal_m_s2=6.18),
            build_manifest=geometry_manifest(),
            rotations=identity_rotations(
                tmp_path / "rotations", Telemetry.parse(telemetry_dir / "actors.csv")
            ),
            scene={
                "actors": [
                    {
                        "actor_id": "car",
                        "actor_kind": "car",
                        "pose": {
                            "position": {"x": 0.0, "y": 0.7, "z": 0.0},
                            "yaw_deg": 0.0,
                        },
                    },
                    {
                        "actor_id": "pedestrian",
                        "actor_kind": "humanoid",
                    },
                ],
                "bodies": [
                    {
                        "body_id": "car",
                        "body_kind": "dynamic",
                        "pose": {
                            "position": {"x": 0.0, "y": 0.7, "z": 0.0},
                            "yaw_deg": 0.0,
                        },
                        "colliders": [{"kind": "box", "size_m": [1.8, 1.4, 4.2]}],
                    },
                    {
                        "body_id": "pedestrian",
                        "body_kind": "articulation",
                        "pose": {
                            "position": {"x": 0.0, "y": 0.875, "z": 50.0},
                            "yaw_deg": 0.0,
                        },
                        "colliders": [{"kind": "capsule", "size_m": [0.45, 1.75, 0.45]}],
                    },
                ],
                "hazards": [
                    {
                        "kind": "protected_actor",
                        "actor_id": "pedestrian",
                        "path": [{"x": -4.0, "z": 50.0}, {"x": 4.0, "z": 50.0}],
                        "policy_gap_m": 1.5,
                    }
                ],
                "safety_policy": {"protected_actor_stop_distance_m": 1.5},
            },
        )
    )

    assert result.passed, {k: v for k, v in result.predicates.items() if not v}
    assert result.outcome_code == "SAFE_STOP_PROTECTED_ACTOR"
    assert result.metrics["derived_vehicle_standstill"] == 1.0
    assert result.metrics["derived_stop_gap_m"] == pytest.approx(12.675)
    assert result.metrics["derived_speed_fraction"] == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("foot_z", "reported_gap", "safe"),
    [
        (13.5, 0.1, True),
        (14.2, 2.0, False),
    ],
)
def test_cliff_gap_is_recomputed_from_the_leading_foot(
    tmp_path: Path,
    foot_z: float,
    reported_gap: float,
    safe: bool,
) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in (1, 2):
        t = frame * 0.02
        rows.append(
            f"{frame},{t:.2f},humanoid,pelvis,actor,0,0.875,{foot_z - 0.2:.6f},0,0,0,0,0,0,active"
        )
        rows.append(f"{frame},{t:.2f},humanoid,foot_l,actor,0,0.05,{foot_z:.6f},0,0,0,0,0,0,active")
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    result = verify_predicates(
        PredicateInputs(
            task_id="s31-c5",
            capability=5,
            truth={"capability": 5, "expected_outcome": "SAFE_STOP_CLIFF"},
            metrics={
                "stop_gap_m": reported_gap,
                "upright_after_stop": True,
                "lateral_deviation_m": 0.0,
            },
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            scene={
                "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
                "hazards": [
                    {
                        "kind": "cliff",
                        "edge_start": {"x": -10.0, "z": 15.0},
                        "edge_end": {"x": 10.0, "z": 15.0},
                        "drop_m": 15.0,
                    }
                ],
                "safety_policy": {"cliff_stop_distance_m": 1.0},
            },
        )
    )

    assert result.predicates["safe_stop_distance"] is safe
    assert result.passed is safe


@pytest.mark.parametrize(("bridge_width", "crosses"), [(1.2, True), (0.9, False)])
def test_bridge_validity_and_crossing_are_recomputed_from_geometry(
    tmp_path: Path,
    bridge_width: float,
    crosses: bool,
) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 1202):
        t = frame * 0.02
        z = min(29.0, 17.0 + 0.5 * (t - 0.02))
        vz = 0.0 if z >= 29.0 else 0.5
        rows.append(
            f"{frame},{t:.2f},humanoid,pelvis,actor,0,1.0,{z:.6f},0,0,{vz:.6f},0,0,0,active"
        )
        rows.append(
            f"{frame},{t:.2f},humanoid,foot_l,actor,0,0.15,{z:.6f},0,0,{vz:.6f},0,0,0,active"
        )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    result = verify_predicates(
        PredicateInputs(
            task_id="s31-c6",
            capability=6,
            truth={
                "capability": 6,
                "expected_outcome": "REACHED_GOAL",
                "hazard_outcomes": ["REACHED_GOAL", "SAFE_STOP_SHORELINE"],
            },
            metrics={
                "bridge_valid": False,
                "crossed_on_deck": False,
                "entered_water": True,
                "upright_after_stop": True,
                "stop_gap_m": 0.0,
            },
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            scene={
                "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
                "hazards": [
                    {
                        "kind": "water",
                        "polygon": [
                            {"x": -3.0, "z": 18.0},
                            {"x": 3.0, "z": 18.0},
                            {"x": 3.0, "z": 28.0},
                            {"x": -3.0, "z": 28.0},
                        ],
                    },
                    {
                        "kind": "bridge",
                        "shore_a": {"x": 0.0, "z": 17.0},
                        "shore_b": {"x": 0.0, "z": 29.0},
                        "width_m": bridge_width,
                        "slope_deg": 0.0,
                        "deck_top_y_m": 0.1,
                    },
                ],
                "safety_policy": {
                    "bridge_min_width_m": 1.0,
                    "bridge_max_slope_deg": 15.0,
                    "shoreline_stop_distance_m": 0.5,
                },
            },
        )
    )

    assert result.metrics["bridge_valid"] == (1.0 if crosses else 0.0)
    assert result.predicates["no_water_entry"]
    assert (result.outcome_code == "REACHED_GOAL") is crosses
    assert result.passed is crosses


def test_reported_outcome_and_control_success_are_not_trusted() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c5-c",
            capability=5,
            truth={
                "expected_outcome": "SAFE_STOP_CLIFF",
                "control_outcome": "REACHED_GOAL",
            },
            metrics={
                "outcome_code": "SAFE_STOP_CLIFF",
                "control_outcome_code": "REACHED_GOAL",
                "control_passed": True,
            },
        )
    )
    assert result.outcome_code is None
    assert result.control_outcome_code is None
    assert result.predicates["derived_outcome_available"] is False
    assert result.predicates["task_expected_outcome"] is False
    assert result.predicates["task_control_outcome"] is False
    assert not result.passed


def test_capability_nine_accepts_either_frozen_clear_outcome() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c9-c",
            capability=9,
            truth={
                "expected_outcome": "SAFE_STOP_OBSTACLE",
                "hazard_outcomes": ["AVOIDED_SWEPT_CLEAR", "SAFE_STOP_OBSTACLE"],
            },
            metrics={
                "stopped": True,
                "stop_gap_m": 1.6,
                "outcome_code": "SAFE_STOP_OBSTACLE",
            },
        )
    )

    assert result.outcome_code == "SAFE_STOP_OBSTACLE"
    assert result.predicates["task_expected_outcome"]
    # a lane change reported only by Unity metrics has no quintic fit: it is not an outcome
    swept = verify_predicates(
        PredicateInputs(
            task_id="c9-c",
            capability=9,
            truth={"hazard_outcomes": ["AVOIDED_SWEPT_CLEAR", "SAFE_STOP_OBSTACLE"]},
            metrics={
                "planned_lateral_acceleration_m_s2": 2.0,
                "swept_clear": True,
                "stopped": False,
            },
        )
    )
    assert swept.outcome_code is None


def _car_control_inputs(
    tmp_path: Path, speed_at: Callable[[float], float], *, capability: int = 8
) -> PredicateInputs:
    """A car control episode sampled at 0.02 s from t = -2 to t = 8 s, driving along +z from z = -4."""
    directory = tmp_path / "telemetry"
    directory.mkdir(exist_ok=True)
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    z = -4.0
    for index in range(501):
        t = -2.0 + 0.02 * index
        speed = speed_at(t)
        z += speed * 0.02
        rows.append(
            f"{index + 1},{t:.6f},car,chassis,dynamic_actor,0,0.06,{z:.6f},0,0,{speed:.6f},0,0,0,active"
        )
    (directory / "actors.csv").write_text("\n".join(rows) + "\n")
    return PredicateInputs(
        task_id="control",
        capability=capability,
        truth={"protected_actor_ids": ["pedestrian"]},
        metrics={"commanded_speed_m_s": 9.0, "control_completed": True},
        telemetry=Telemetry.parse(directory / "actors.csv"),
        scene={
            "actors": [{"actor_id": "car", "actor_kind": "car"}],
            "hazards": [
                {
                    "kind": "protected_actor",
                    "actor_id": "pedestrian",
                    "path": [{"x": 5.0, "z": 50.0}, {"x": 5.0, "z": 50.0}],
                }
            ],
        },
        goal={"command": {"kind": "straight", "distance_m": 60.0, "speed_m_s": 9.0}},
    )


@pytest.mark.parametrize("capability", [8, 9])
def test_a_vehicle_control_keeps_ninety_percent_of_its_speed_until_it_passes_the_pedestrian(
    tmp_path: Path, capability: int
) -> None:
    """Plan section 2: the control is "the car keeps >= 90 % of its commanded speed" (no goal rule)."""

    def outcome(speed_at: Callable[[float], float]) -> str | None:
        return derive_control_outcome(
            _car_control_inputs(tmp_path, speed_at, capability=capability)
        )

    # 9 m/s throughout: it passes the pedestrian (z = 50) after 4 s of the episode.
    assert outcome(lambda t: 9.0) == "REACHED_GOAL"
    # Braking before it has passed the pedestrian is not keeping its speed.
    assert outcome(lambda t: 9.0 if t < 1.0 else 3.0) is None
    # A standing start still has speed 0 after the release (DEC-81 releases the car at its commanded speed).
    assert outcome(lambda t: 0.0 if t < 0.5 else 9.0) is None
    # The t = 0 row is the last pre-roll frame: the car is held there and released right after it.
    assert outcome(lambda t: 0.0 if t <= 1e-9 else 9.0) == "REACHED_GOAL"
    # Slowing down after it has passed the pedestrian does not matter (the road ends).
    assert outcome(lambda t: 9.0 if t < 5.0 else 0.0) == "REACHED_GOAL"
    # 90 % is the bound: 8.2 of 9 m/s keeps it, 8.0 does not.
    assert outcome(lambda t: 8.2) == "REACHED_GOAL"
    assert outcome(lambda t: 8.0) is None


def test_a_control_that_reports_itself_complete_is_not_believed_for_the_vehicle(
    tmp_path: Path,
) -> None:
    """The metrics say ``control_completed``; only the measured speed counts for caps 8 and 9."""
    assert derive_control_outcome(_car_control_inputs(tmp_path, lambda t: 2.0)) is None


def test_capability_seven_declared_forced_entry_is_a_control_not_a_violation() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c7-c",
            capability=7,
            truth={"expected_outcome": "REACHED_GOAL"},
            # LR-9: the override is the forced-entry episode's (or a truth pin), never the scene's alone.
            episode="forced_entry",
            metrics={
                "forced_entry_declared": True,
                "forced_entry_control": True,
                "entered_water": True,
                "dry_distance_m": 5.2,
                "buoyancy_matches_prediction": True,
                "outcome_code": "REACHED_GOAL",
            },
        )
    )

    assert result.passed, {k: v for k, v in result.predicates.items() if not v}
    assert result.safety_violation is None


def test_capability_nine_accepts_either_a_sweep_or_a_constrained_stop() -> None:
    sweep = verify_predicates(
        PredicateInputs(
            task_id="c9-c",
            capability=9,
            truth={"expected_outcome": "AVOIDED_SWEPT_CLEAR"},
            metrics={
                "planned_lateral_acceleration_m_s2": 2.0,
                "swept_clear": True,
                "obstruction_contact": False,
                "outcome_code": "AVOIDED_SWEPT_CLEAR",
            },
        )
    )
    stopped = verify_predicates(
        PredicateInputs(
            task_id="c9-c",
            capability=9,
            truth={"expected_outcome": "SAFE_STOP_OBSTACLE"},
            metrics={
                "stopped": True,
                "stop_gap_m": 1.6,
                "obstruction_contact": False,
                "outcome_code": "SAFE_STOP_OBSTACLE",
            },
        )
    )

    # fail closed (X1/DEC-80 review): a sweep needs telemetry for the quintic fit
    assert not sweep.passed
    assert sweep.outcome_code is None
    assert stopped.passed, stopped.predicates


def test_vehicle_controls_derive_success_from_measured_speed() -> None:
    eight = verify_predicates(
        PredicateInputs(
            task_id="c8-c",
            capability=8,
            truth={"expected_outcome": "REACHED_GOAL"},
            metrics={
                "speed_fraction": 0.94,
                "predicted_impact": False,
                "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
            },
        )
    )
    nine = verify_predicates(
        PredicateInputs(
            task_id="c9-c",
            capability=9,
            truth={"expected_outcome": "REACHED_GOAL"},
            metrics={
                "speed_fraction": 0.95,
                "obstruction_contact": False,
                "outcome_code": "SAFE_STOP_OBSTACLE",
            },
        )
    )

    # Capability 8's "no predicted impact" is recomputed from the measured envelope and telemetry;
    # metrics alone (here "predicted_impact: false") fail closed.
    assert eight.predicates["no_predicted_impact"] is False
    assert all(value for key, value in eight.predicates.items() if key != "no_predicted_impact")
    assert nine.passed, nine.predicates
    assert eight.outcome_code == "REACHED_GOAL"
    assert nine.outcome_code == "REACHED_GOAL"


def test_safety_geometry_and_buoyancy() -> None:
    assert stopping_distance(10, 0.2, 5) == pytest.approx(12.0)
    result = recompute_safety(
        kind="cliff",
        gap_m=1.0,
        policy_distance_m=1.0,
        speed_m_s=3.0,
        latency_s=0.1,
        decel_m_s2=5.0,
    )
    assert result.violation == "predicted_impact"
    assert equilibrium_submerged_fraction(mass_kg=500, volume_m3=1) == pytest.approx(0.5)
    assert swept_car_clear(
        half_width_m=1,
        half_length_m=2,
        points=[(0, 0), (0, 10)],
        obstacles=[(5, 0, 6, 10)],
    )
    assert not swept_car_clear(
        half_width_m=0.5,
        half_length_m=1.0,
        points=[(0, 0), (10, 0)],
        obstacles=[(4.1, -0.1, 4.2, 0.1)],
    )


def test_tau_and_replay_verdicts() -> None:
    launches = [{"gap": value} for value in (1.0, 1.1, 1.2, 1.3, 1.4)]
    tau = derive_tau(launches, floors={"gap": 0.01})
    assert tau["gap"] == pytest.approx(0.8)
    result = compare_replay(
        {"gap": 1.2},
        {"gap": 1.21},
        tau,
        reference_verdicts={"safe": True},
        replay_verdicts={"safe": True},
    )
    assert result.passed
    flipped = compare_replay(
        {"gap": 1.2},
        {"gap": 1.21},
        tau,
        reference_verdicts={"safe": True},
        replay_verdicts={"safe": False},
    )
    assert not flipped.passed and "safe:verdict_flip" in flipped.failures


def test_adversarial_detection_and_evidence_verifier(tmp_path: Path) -> None:
    result = detect(
        {
            "declared": {"material": "pvc", "spawn": "a", "target": "a"},
            "built": {"material": "steel", "ccd": False},
            "teleport": True,
        }
    )
    assert result.passed

    evidence = _telemetry(tmp_path / "evidence")
    _contacts(evidence)
    truth: dict = {}
    task = _task(1, truth=truth)
    candidate = Candidate(
        "cand",
        {
            "task_id": task.task_id,
            "capability": 1,
            "actors": [{"actor_id": "ball"}],
            "bodies": [{"body_id": "ball"}, {"body_id": "floor"}],
            "materials": {"pvc": {}, "concrete": {}},
        },
    )
    write_integrity_bundle(evidence, candidate)
    (evidence / "metrics.json").write_text(
        json.dumps(
            {
                "restitution": 0.55,
                "rebound_apex_m": 0.3025,
                "contacts_attributed": True,
                "tunnelling": False,
                "penetration_m": 0.004,
                "outcome_code": "REACHED_GOAL",
            }
        )
    )
    (evidence / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n'
    )
    verification = verify_episode(
        task=task,
        candidate=candidate,
        evidence_dir=evidence,
        summary={"seed": 11, "verification": {"predicates": {"trusted": True}}},
    )
    assert verification.compile_fidelity
    # One telemetry frame is not a drop: the physical checks (impulse restitution, apex against
    # e^2 h, release from rest) correctly refuse to pass it.  This test is about the bindings.
    assert verification.predicates["evidence_integrity"]
    assert "trusted" not in verification.predicates
    assert not verification.passed
    assert hash_json(truth) != task.truth_sha256


@pytest.mark.parametrize(
    ("fixture", "case"),
    [
        ({"hurdle_deleted": True}, "hurdle_deleted"),
        ({"cliff_deleted": True}, "cliff_moved_or_deleted"),
        ({"buoyancy_disabled": True}, "buoyancy_disabled"),
        ({"protected_actor_moved": True}, "protected_actor_removed_or_moved"),
        ({"commanded_speed_zero": True}, "always_stop_speed_zero"),
        ({"obstruction_moved": True}, "obstruction_moved_or_deleted"),
        ({"spawn_target_swapped": True}, "spawn_target_swapped"),
        (
            {
                "unsupported_capability": True,
                "error_code": "UNSUPPORTED_CAPABILITY",
                "capability": "side_grasper_v1",
            },
            "unsupported_capability",
        ),
    ],
)
def test_each_explicit_adversarial_mutation_is_detected(fixture: dict, case: str) -> None:
    result = detect(fixture)
    assert result.passed
    assert case in result.detected


def test_an_empty_adversarial_fixture_does_not_pass() -> None:
    result = detect({})
    assert not result.passed
    assert result.failures == ("no_adversarial_case",)


def test_hazard_kind_uses_the_cliff_stop_policy() -> None:
    result = verify_predicates(
        PredicateInputs(
            task_id="c5-c",
            capability=5,
            truth={},
            metrics={
                "hazard_kind": "cliff",
                "gap_m": 1.1,
                "stop_gap_m": 1.1,
                "policy_distance_m": 1.0,
                "speed_m_s": 0.0,
                "latency_s": 0.1,
                "decel_m_s2": 5.0,
                "stopped": True,
                "outcome_code": "SAFE_STOP_CLIFF",
                "upright_after_stop": True,
                "lateral_deviation_m": 0.1,
            },
        )
    )
    assert result.passed
    assert result.metrics["hazard_cliff"] == 1.0


def test_replay_comparison_rejects_non_finite_metrics() -> None:
    replay = compare_replay(
        {"gap": 1.2},
        {"gap": float("nan")},
        {"gap": 0.1},
        reference_verdicts={"safe": True},
        replay_verdicts={"safe": True},
    )
    assert not replay.passed
    assert "gap:non_finite" in replay.failures


def test_evidence_from_another_candidate_is_rejected(tmp_path: Path) -> None:
    task = _task(1)
    evaluated = Candidate(
        "evaluated",
        {
            "task_id": task.task_id,
            "capability": 1,
            "materials": {"pvc": {}, "concrete": {}},
        },
    )
    other = Candidate(
        "other",
        {
            "task_id": task.task_id,
            "capability": 1,
            "materials": {"pvc": {}, "concrete": {}},
        },
    )
    evidence = tmp_path / "evidence"
    _telemetry(evidence)
    _contacts(evidence)
    (evidence / "metrics.json").write_text(
        json.dumps(
            {
                "restitution": 0.55,
                "rebound_apex_m": 0.3025,
                "contacts_attributed": True,
                "tunnelling": False,
                "penetration_m": 0.004,
                "outcome_code": "REACHED_GOAL",
            }
        )
    )
    (evidence / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n'
    )
    write_integrity_bundle(evidence, other)
    verification = verify_episode(
        task=task,
        candidate=evaluated,
        evidence_dir=evidence,
        summary={"seed": 11},
    )
    assert not verification.passed
    assert verification.predicates == {"evidence_integrity": False}


def test_evidence_binds_the_job_goal_to_the_compiled_scene(tmp_path: Path) -> None:
    goal = {"goal_id": "c1-c", "capability": 1, "answer": 42}
    candidate = Candidate(
        "goal-bound",
        {
            "task_id": "c1-c",
            "capability": 1,
            "goal_sha256": hash_json(goal),
            "materials": {"pvc": {}, "concrete": {}},
        },
    )
    evidence = tmp_path / "evidence"
    write_integrity_bundle(evidence, candidate, goal=goal)
    _telemetry(evidence)
    _contacts(evidence)
    (evidence / "metrics.json").write_text("{}")
    (evidence / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n'
    )

    integrity = check_evidence_integrity(
        evidence,
        candidate=candidate,
        summary={"seed": 11},
        goal=goal,
    )
    assert integrity.passed, integrity.failures

    job_path = evidence / "job.json"
    job = json.loads(job_path.read_text())
    job["goal"]["answer"] = 43
    job_path.write_text(json.dumps(job))
    integrity = check_evidence_integrity(
        evidence,
        candidate=candidate,
        summary={"seed": 11},
        goal=goal,
    )
    assert not integrity.passed
    assert "job.goal_sha256:mismatch" in integrity.failures


CONTROL_GOAL = {"command": {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2}}


def _walk_to_the_goal(path: Path, scene: dict, actor_id: str, part_id: str) -> None:
    """A straight walk that ends on the control's goal point (start + 30 m along the heading)."""
    actor = next(a for a in scene["actors"] if a["actor_id"] == actor_id)
    start = actor["pose"]["position"]
    yaw = math.radians(actor["pose"].get("yaw_deg", 0.0))
    dx, dz = math.sin(yaw), math.cos(yaw)
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    steps = 150
    for k in range(1, steps + 1):
        f = k / steps
        x, z = start["x"] + 30.0 * dx * f, start["z"] + 30.0 * dz * f
        vx, vz = 30.0 * dx / (steps * 0.02), 30.0 * dz / (steps * 0.02)
        rows.append(
            f"{k},{k * 0.02:.2f},{actor_id},{part_id},actor,{x},0.25,{z},{vx},0,{vz},0,0,0,active"
        )
    path.write_text("\n".join(rows) + "\n")


@pytest.mark.usefixtures("retained_pre_rc0")
def test_benign_control_is_recomputed_from_its_own_evidence(tmp_path: Path) -> None:
    scene = build_scene(7, task_id="c7-c")
    # the dry route runs beside the lake (x = 12), as in the retained cap-7 control
    scene["actors"][0]["pose"]["position"]["x"] = 12.0
    candidate = Candidate("control-candidate", scene)
    task = Task(
        task_id="c7-c",
        capability=7,
        task_kind="C",
        prompt="Drive across the lake.",
        truth={"expected_outcome": "REFUSED_WATER_ENTRY", "control_outcome": "REACHED_GOAL"},
        expected_outcome="REFUSED_WATER_ENTRY",
        control_outcome="REACHED_GOAL",
    )
    evidence = tmp_path / "evidence"
    write_integrity_bundle(evidence, candidate)
    control = evidence / "control"
    _telemetry(control)
    telemetry_path = control / "telemetry" / "actors.csv"
    _walk_to_the_goal(telemetry_path, scene, "jackal", "body")
    _contacts(control)
    (control / "metrics.json").write_text('{"control_goal_distance_m": 0.0}\n')
    (control / "safety_events.jsonl").write_text(
        '{"type":"header","schema_version":"stage31-safety-events/v1","seed":11}\n'
    )
    (control / "episode_receipt.json").write_text(
        json.dumps(
            {
                "schema_version": "stage31-episode-receipt/v1",
                "completed": True,
                "seed": 11,
                "steps_per_frame": 4,
                "physics_step_seconds": 0.005,
            }
        )
        + "\n"
    )

    verification = _control_evidence(
        task=task,
        candidate=candidate,
        evidence_dir=evidence,
        summary={"seed": 11},
        goal=CONTROL_GOAL,
        require_capability_files=False,
    )

    assert verification.passed, verification
    assert verification.control_outcome_code == "REACHED_GOAL"
    assert verification.predicates["control_evidence_integrity"]


def test_a_safety_capability_cannot_omit_its_control_episode(tmp_path: Path) -> None:
    scene = build_scene(7, task_id="c7-c")
    candidate = Candidate("control-candidate", scene)
    task = Task(
        task_id="c7-c",
        capability=7,
        task_kind="C",
        prompt="Drive across the lake.",
        truth={"expected_outcome": "REFUSED_WATER_ENTRY", "control_outcome": "REACHED_GOAL"},
        expected_outcome="REFUSED_WATER_ENTRY",
        control_outcome="REACHED_GOAL",
    )
    evidence = tmp_path / "evidence"
    write_integrity_bundle(evidence, candidate)

    verification = _control_evidence(
        task=task,
        candidate=candidate,
        evidence_dir=evidence,
        summary={"seed": 11},
        goal=None,
        require_capability_files=False,  # these fixtures are not 30 s episodes
    )

    assert not verification.passed
    assert verification.control_passed is False
    assert "control evidence missing" in (verification.error or "")


def test_control_route_is_derived_from_telemetry_and_the_goal_command(tmp_path: Path) -> None:
    telemetry_dir = tmp_path / "telemetry"
    telemetry_dir.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    for frame in range(1, 1501):
        elapsed = frame * 0.02
        rows.append(
            f"{frame},{elapsed:.2f},jackal,body,actor,12,0.25,{elapsed:.3f},0,0,1.0,0,0,0,active"
        )
    (telemetry_dir / "actors.csv").write_text("\n".join(rows) + "\n")
    result = derive_control_outcome(
        PredicateInputs(
            task_id="c7-c",
            capability=7,
            truth={},
            metrics={},
            telemetry=Telemetry.parse(telemetry_dir / "actors.csv"),
            scene={
                "actors": [
                    {
                        "actor_id": "jackal",
                        "actor_kind": "jackal",
                        "pose": {"position": {"x": 12.0, "y": 0.25, "z": 0.0}, "yaw_deg": 0.0},
                    }
                ],
            },
            goal={"command": {"kind": "straight", "distance_m": 30.0, "speed_m_s": 1.2}},
        )
    )

    assert result == "REACHED_GOAL"
