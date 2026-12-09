"""A declared scene joint must be in the build manifest (the runtime once ignored them)."""

from __future__ import annotations

from scenelab.verify_v3.physical import declared_joints_failures

JOINT = {
    "joint_id": "j1",
    "kind": "fixed",
    "body_a": "jackal",
    "body_b": "pick_box",
    "created_after_contact": False,
}


def _built(**changes: object) -> dict[str, object]:
    return {"joint_id": "j1", "kind": "fixed", "body_a": "jackal", "body_b": "pick_box", **changes}


def test_no_declared_joint_and_none_built_passes() -> None:
    assert declared_joints_failures({"joints": []}, {}) == []
    assert declared_joints_failures({}, {"joints": []}) == []


def test_a_declared_joint_without_a_manifest_record_fails() -> None:
    assert declared_joints_failures({"joints": [JOINT]}, {}) == ["joints_not_recorded:1"]
    assert declared_joints_failures({"joints": [JOINT]}, {"joints": []}) == ["joint_missing:j1"]


def test_a_matching_joint_that_exists_at_start_passes() -> None:
    manifest = {"joints": [_built(exists_at_start=True)]}
    assert declared_joints_failures({"joints": [JOINT]}, manifest) == []


def test_a_joint_that_differs_or_is_absent_at_start_fails() -> None:
    scene = {"joints": [JOINT]}
    assert declared_joints_failures(scene, {"joints": [_built(exists_at_start=False)]}) == [
        "joint_absent_at_start:j1"
    ]
    assert declared_joints_failures(
        scene, {"joints": [_built(kind="revolute", exists_at_start=True)]}
    ) == ["joint_differs:j1.kind"]
    assert declared_joints_failures(
        scene, {"joints": [_built(body_b="other", exists_at_start=True)]}
    ) == ["joint_differs:j1.body_b"]


def test_a_joint_created_after_contact_needs_no_start_presence() -> None:
    declared = {**JOINT, "created_after_contact": True}
    assert declared_joints_failures({"joints": [declared]}, {"joints": [_built()]}) == []


def test_a_joint_built_at_start_but_never_declared_fails() -> None:
    manifest = {"joints": [_built(exists_at_start=True)]}
    assert declared_joints_failures({"joints": []}, manifest) == ["joint_undeclared:j1"]
