"""Plan section 2 adversarial closures for capabilities 2 and 4 (DEC-80 follow-up, lane C).

Each case: the adversarial bundle fails by the named predicate, the retained reference passes.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from scenelab.verify_v3.closure import LEGACY_VERIFY, load_task
from scenelab.verify_v3.manipulators import manipulator_parts
from scenelab.verify_v3.mutations import Case, edit_jsonl, edit_telemetry, run_case
from scenelab.verify_v3.predicates import PredicateInputs, _body_rows, _teleports, verify_predicates
from scenelab.verify_v3.synthetic import manipulation_inputs
from scenelab.verify_v3.telemetry import Telemetry

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")

ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"
HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"
CAP_BUNDLES = [("cap2-int50", "s31-c2"), ("cap4-int50", "s31-c4")]
GUARDS = (
    "no_joint_at_start",
    "object_present",
    "object_starts_off_target",
    "object_starts_on_initial_support",
    "no_teleport",
)


def _verify(artifact: str, task_id: str, mutate=None, *, truth_edit=None):
    source = ARTIFACTS / f"stage31-{artifact}"
    if not (source / "job.json").is_file():
        pytest.skip(f"retained {artifact} is not available")
    task = load_task(task_id)
    if truth_edit is not None:
        truth = json.loads(json.dumps(task.truth))
        truth_edit(truth)
        task = replace(task, truth=truth)
    return run_case(Case("c", 2, "c", mutate or (lambda bundle: None)), source, task, LEGACY_VERIFY)


def _pin(truth: dict) -> dict:
    return next(e for e in truth["required_elements"] if e["element_id"] == "initial_support")


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_the_retained_counted_run_passes_every_closure(artifact: str, task_id: str) -> None:
    result = _verify(artifact, task_id)
    for name in GUARDS:
        assert result.predicates[name] is True, name
    assert result.passed, result.failed
    assert result.outcome_code == "PLACED"


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_a_joint_present_at_t0_fails(artifact: str, task_id: str) -> None:
    def attach_at_start(bundle) -> None:
        def edit(records: list[dict]) -> None:
            records.insert(
                1, {"type": "joint", "event": "created", "t": 0.0, "object_id": "pick_box"}
            )

        edit_jsonl(bundle, "joint_events.jsonl", edit)

    result = _verify(artifact, task_id, attach_at_start)
    assert result.predicates["no_joint_at_start"] is False
    assert not result.passed


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_a_joint_built_at_the_start_in_the_manifest_fails(artifact: str, task_id: str) -> None:
    def built(bundle) -> None:
        bundle.manifest["joints"] = [
            {
                "joint_id": "j",
                "kind": "fixed",
                "body_a": "jackal" if artifact.startswith("cap2") else "humanoid",
                "body_b": "pick_box",
                "exists_at_start": True,
            }
        ]

    result = _verify(artifact, task_id, built)
    assert not result.passed


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_an_object_deleted_mid_episode_fails(artifact: str, task_id: str) -> None:
    def delete(bundle) -> None:
        def edit(rows: list[dict[str, str]]) -> None:
            rows[:] = [
                row
                for row in rows
                if not (row["actor_id"] == "pick_box" and float(row["t"]) > 10.0)
            ]

        edit_telemetry(bundle, edit)

    result = _verify(artifact, task_id, delete)
    assert result.predicates["object_present"] is False
    assert not result.passed


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_a_start_on_the_target_instead_of_the_named_support_fails(
    artifact: str, task_id: str
) -> None:
    """The truth pins the support the box starts on; a run that starts on the TARGET fails."""
    target = "counter" if artifact.startswith("cap2") else "table"

    def swap(truth: dict) -> None:
        element = _pin(truth)
        element["value"] = target
        element["pointer"] = f"/bodies/body_id={target}/body_id"

    result = _verify(artifact, task_id, truth_edit=swap)
    assert result.predicates["object_starts_on_initial_support"] is False
    assert not result.passed


@pytest.mark.parametrize(("artifact", "task_id"), CAP_BUNDLES)
def test_a_prompt_that_names_no_start_pins_nothing(artifact: str, task_id: str) -> None:
    def forget(truth: dict) -> None:
        truth["required_elements"] = [
            e for e in truth["required_elements"] if e["element_id"] != "initial_support"
        ]

    result = _verify(artifact, task_id, truth_edit=forget)
    assert result.predicates["object_starts_on_initial_support"] is True


def test_an_object_spawned_at_the_target_fails_and_a_normal_spawn_passes(tmp_path: Path) -> None:
    good = verify_predicates(manipulation_inputs(tmp_path / "good", start_x=2.0, target_x=4.0))
    assert good.predicates["object_starts_off_target"] is True
    assert good.predicates["no_joint_at_start"] is True
    assert good.passed, good.predicates
    bad = verify_predicates(
        manipulation_inputs(tmp_path / "bad", start_x=4.0, target_x=4.0, carry=False)
    )
    assert bad.predicates["object_starts_off_target"] is False
    assert not bad.passed
    assert bad.outcome_code is None


def test_an_object_attached_from_the_first_frame_fails(tmp_path: Path) -> None:
    bad = verify_predicates(
        manipulation_inputs(tmp_path, attached_from_start=True, pad_contacts=False)
    )
    assert bad.predicates["no_joint_at_start"] is False
    assert not bad.passed


def test_an_object_deleted_in_the_synthetic_run_fails(tmp_path: Path) -> None:
    bad = verify_predicates(manipulation_inputs(tmp_path, delete_object_after_s=1.0))
    assert bad.predicates["object_present"] is False
    assert not bad.passed


# ---- no teleport: the manipulator list ----------------------------------------------------------


def test_the_manipulator_lists_name_the_real_telemetry_parts() -> None:
    assert {"arm_link_2", "left_pad", "right_pad", "jackal_chassis"} <= manipulator_parts(2)
    assert {"hand_l", "hand_r", "forearm_r", "pelvis"} <= manipulator_parts(4)
    assert manipulator_parts(5) == frozenset()


def _one_part(tmp: Path, actor: str, part: str, capability: int, jump_m: float):
    lines = [HEADER]
    x = 0.0
    for k in range(1, 101):
        jumped = k == 50
        x += jump_m if jumped else 0.0
        speed = jump_m / 0.02 if abs(k - 50) <= 1 else 0.0
        t = round(k * 0.02, 2)
        lines.append(f"{k},{t},{actor},{part},robot,{x},0.9,2,{speed},0,0,0,0,0,active")
        lines.append(f"{k},{t},pick_box,body,dynamic_actor,0.5,0.9,2,0,0,0,0,0,0,active")
    path = tmp / "actors.csv"
    path.write_text("\n".join(lines) + "\n")
    telemetry = Telemetry.parse(path)
    inputs = PredicateInputs(
        task_id="t", capability=capability, truth={}, metrics={}, telemetry=telemetry
    )
    return _teleports(inputs, _body_rows(telemetry, "pick_box"))


@pytest.mark.parametrize(
    ("capability", "actor", "part"),
    [
        (2, "jackal_arm_v1", "arm_link_2"),
        (2, "jackal", "jackal_chassis"),
        (4, "humanoid", "upper_arm_r"),
        (4, "humanoid", "pelvis"),
    ],
)
def test_a_jump_of_any_manipulator_link_is_a_teleport(
    tmp_path: Path, capability: int, actor: str, part: str
) -> None:
    jumps = _one_part(tmp_path, actor, part, capability, 0.4)
    assert [name for name, _, _ in jumps] == [f"{actor}.{part}"]


def test_the_same_jump_of_a_scenery_part_is_not_the_manipulators_business(tmp_path: Path) -> None:
    assert _one_part(tmp_path, "table", "furniture_top", 2, 0.4) == []


def test_an_honest_swing_is_not_a_teleport(tmp_path: Path) -> None:
    assert _one_part(tmp_path, "jackal_arm_v1", "arm_link_2", 2, 0.05) == []
