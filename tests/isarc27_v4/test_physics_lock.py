"""WP7 physics lock (``isarc27_v4.physics_lock``): each lock rule, the wrapper, the opt-in hook and the CLI flag."""

from __future__ import annotations

import argparse
import copy
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.isarc27_v4 import physics_lock as pl
from scenelab.isarc27_v4.physics_lock import (
    ABSENT,
    LOCKED_FIELDS,
    PhysicsLockedEvolver,
    lock_physics,
)
from scenelab.runs_v2.scheduler import Cost
from scenelab.stage31 import factory
from scenelab.stage31.contracts import validate_scene_with_grammar
from scenelab.stage31.core import Candidate, ModelRefusal, RoleOutput
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.plan import SceneEvolver, candidate_id
from scenelab.stage31.scene_factory import build_scene

# ------------------------------------------------------------------------------------------------- fixtures


def small_scene() -> dict[str, Any]:
    """Only the shape the lock reads; the lock does not validate."""
    return {
        "scene_id": "s",
        "base_scene": {
            "robots": {
                "jackal_0": {
                    "payload": {"com_height_m": 0.15, "mass_kg": 2.0},
                    "max_speed_m_s": 0.7,
                }
            }
        },
        "bodies": [
            {
                "body_id": "ball",
                "mass_kg": 1.0,
                "pose": {"x": 0.0},
                "colliders": [{"size_m": [1, 1, 1]}],
            },
            {
                "body_id": "box",
                "mass_kg": 5.0,
                "pose": {"x": 2.0},
                "colliders": [{"size_m": [2, 2, 2]}],
            },
        ],
        "materials": {
            "pvc": {"material_id": "pvc", "static_friction": 0.4, "bounciness": 0.55},
            "wood": {"material_id": "wood", "static_friction": 0.5, "bounciness": 0.1},
        },
        "material_pairs": [
            {"material_a": "pvc", "material_b": "wood", "friction": 0.6, "restitution": 0.5}
        ],
        "part_materials": [
            {"body_id": "ball", "part_id": "shell", "material_id": "pvc", "mass_kg": 1.0},
            {"body_id": "box", "part_id": "lid", "material_id": "wood", "mass_kg": 2.0},
        ],
        "part_collisions": [
            {"body_id": "ball", "part_id": "shell", "material_id": "pvc", "detection": "Discrete"},
            {"body_id": "box", "part_id": "lid", "material_id": "wood", "detection": "Discrete"},
        ],
        "stepping": {"solver": "PGS", "target_hz": 200},
        "buoyancy": {"enabled": False, "linear_drag": 0.5},
        "stabiliser": None,
        "actors": [{"actor_id": "ball", "capability": {"max_speed_m_s": 1.0}}],
        "vehicle_sensors": [{"sensor_id": "lidar", "range_m": 30.0}],
    }


def paths(result: pl.LockResult) -> dict[str, str]:
    return {d["path"]: d["action"] for d in result.deviations}


# ------------------------------------------------------------------------------------------------- the rules


def test_identical_scenes_have_no_deviation_and_the_scene_is_unchanged() -> None:
    parent = small_scene()
    result = lock_physics(parent, copy.deepcopy(parent))
    assert result.deviations == []
    assert result.scene == parent
    assert not result.reverted


def test_lock_does_not_mutate_its_inputs() -> None:
    parent, child = small_scene(), small_scene()
    child["stepping"]["solver"] = "TGS"
    before = copy.deepcopy((parent, child))
    result = lock_physics(parent, child)
    assert (parent, child) == before
    assert result.scene is not child


def test_materials_take_the_parents_entry() -> None:
    parent, child = small_scene(), small_scene()
    child["materials"]["pvc"]["bounciness"] = 0.9
    result = lock_physics(parent, child)
    assert result.scene["materials"]["pvc"]["bounciness"] == 0.55
    assert result.deviations == [
        {
            "path": "/materials/pvc/bounciness",
            "child_value": 0.9,
            "locked_value": 0.55,
            "action": "reverted",
        }
    ]


def test_a_new_material_is_kept_and_logged_but_does_not_count_as_a_revert() -> None:
    parent, child = small_scene(), small_scene()
    child["materials"]["foam"] = {"material_id": "foam", "static_friction": 0.9}
    result = lock_physics(parent, child)
    assert result.scene["materials"]["foam"] == child["materials"]["foam"]
    assert paths(result) == {"/materials/foam": "kept_new_material"}
    assert result.scene == child
    assert not result.reverted


def test_a_material_the_child_dropped_is_restored() -> None:
    parent, child = small_scene(), small_scene()
    del child["materials"]["wood"]
    result = lock_physics(parent, child)
    assert result.scene["materials"]["wood"] == parent["materials"]["wood"]
    assert paths(result) == {"/materials/wood": "restored_material"}
    assert result.reverted


def test_material_pair_parent_wins() -> None:
    parent, child = small_scene(), small_scene()
    child["material_pairs"][0]["friction"] = 0.1
    result = lock_physics(parent, child)
    assert result.scene["material_pairs"] == parent["material_pairs"]
    assert paths(result) == {"/material_pairs/pvc+wood/friction": "reverted"}


def test_material_pair_key_is_order_insensitive() -> None:
    parent, child = small_scene(), small_scene()
    child["material_pairs"] = [
        {"material_a": "wood", "material_b": "pvc", "friction": 0.6, "restitution": 0.5}
    ]
    same_numbers = lock_physics(parent, child)
    assert same_numbers.deviations == []
    assert same_numbers.scene["material_pairs"] == child["material_pairs"]
    child["material_pairs"][0]["restitution"] = 0.9
    changed = lock_physics(parent, child)
    assert paths(changed) == {"/material_pairs/pvc+wood/restitution": "reverted"}
    assert changed.scene["material_pairs"] == parent["material_pairs"]


def test_a_new_material_pair_is_removed() -> None:
    parent, child = small_scene(), small_scene()
    child["material_pairs"].append(
        {"material_a": "pvc", "material_b": "pvc", "friction": 0.2, "restitution": 0.1}
    )
    result = lock_physics(parent, child)
    assert result.scene["material_pairs"] == parent["material_pairs"]
    assert paths(result) == {"/material_pairs/pvc+pvc": "removed_new_pair"}
    assert result.reverted


def test_a_dropped_material_pair_is_restored() -> None:
    parent, child = small_scene(), small_scene()
    child["material_pairs"] = []
    result = lock_physics(parent, child)
    assert result.scene["material_pairs"] == parent["material_pairs"]
    assert paths(result) == {"/material_pairs/pvc+wood": "restored_pair"}


@pytest.mark.parametrize("table", ["part_materials", "part_collisions"])
def test_part_tables_parent_entry_wins(table: str) -> None:
    parent, child = small_scene(), small_scene()
    field = "mass_kg" if table == "part_materials" else "detection"
    child[table][0][field] = 99.0 if field == "mass_kg" else "ContinuousDynamic"
    result = lock_physics(parent, child)
    assert result.scene[table] == parent[table]
    assert paths(result) == {f"/{table}/ball/shell/{field}": "reverted"}


@pytest.mark.parametrize("table", ["part_materials", "part_collisions"])
def test_a_new_part_entry_is_kept(table: str) -> None:
    parent, child = small_scene(), small_scene()
    new = {"body_id": "ball", "part_id": "cap", "material_id": "pvc", "mass_kg": 0.1}
    child[table].append(new)
    result = lock_physics(parent, child)
    assert result.scene[table][-1] == new
    assert paths(result) == {f"/{table}/ball/cap": "kept_new_part_entry"}
    assert not result.reverted


def test_a_dropped_part_entry_is_restored_while_the_part_still_exists() -> None:
    parent, child = small_scene(), small_scene()
    del child["part_collisions"][0]  # part_materials still names ball/shell
    result = lock_physics(parent, child)
    # kept child entries first, then the restored parent entry
    assert result.scene["part_collisions"] == [
        parent["part_collisions"][1],
        parent["part_collisions"][0],
    ]
    assert paths(result) == {"/part_collisions/ball/shell": "restored_part_entry"}
    assert result.reverted


def test_a_dropped_part_entry_for_a_part_that_is_gone_is_only_logged() -> None:
    parent, child = small_scene(), small_scene()
    child["part_materials"] = [e for e in child["part_materials"] if e["part_id"] != "lid"]
    child["part_collisions"] = [e for e in child["part_collisions"] if e["part_id"] != "lid"]
    result = lock_physics(parent, child)
    assert paths(result) == {
        "/part_materials/box/lid": "parent_entry_for_missing_part",
        "/part_collisions/box/lid": "parent_entry_for_missing_part",
    }
    assert result.scene == child
    assert not result.reverted


def test_a_dropped_part_entry_of_a_removed_body_is_only_logged() -> None:
    parent, child = small_scene(), small_scene()
    child["bodies"] = [b for b in child["bodies"] if b["body_id"] != "box"]
    child["part_materials"] = [e for e in child["part_materials"] if e["body_id"] != "box"]
    child["part_collisions"] = [e for e in child["part_collisions"] if e["body_id"] != "box"]
    result = lock_physics(parent, child)
    assert set(paths(result).values()) == {"parent_entry_for_missing_part"}
    assert result.scene == child


def test_body_mass_is_the_parents_for_bodies_in_both_but_a_new_body_is_free() -> None:
    parent, child = small_scene(), small_scene()
    child["bodies"][0]["mass_kg"] = 3.0
    child["bodies"].append({"body_id": "extra", "mass_kg": 7.0})
    result = lock_physics(parent, child)
    assert result.scene["bodies"][0]["mass_kg"] == 1.0
    assert result.scene["bodies"][2]["mass_kg"] == 7.0
    assert result.deviations == [
        {
            "path": "/bodies/ball/mass_kg",
            "child_value": 3.0,
            "locked_value": 1.0,
            "action": "reverted",
        }
    ]


@pytest.mark.parametrize("block", ["stepping", "buoyancy"])
def test_stepping_and_buoyancy_blocks_are_the_parents(block: str) -> None:
    parent, child = small_scene(), small_scene()
    child[block] = {
        **child[block],
        "solver" if block == "stepping" else "enabled": "TGS" if block == "stepping" else True,
    }
    result = lock_physics(parent, child)
    assert result.scene[block] == parent[block]
    assert len(result.deviations) == 1 and result.deviations[0]["path"].startswith(f"/{block}/")


def test_stabiliser_block_is_the_parents_and_a_child_only_block_is_removed() -> None:
    parent, child = small_scene(), small_scene()
    child["stabiliser"] = {"bound_nm": 500.0, "enabled": True}
    result = lock_physics(parent, child)
    assert result.scene["stabiliser"] is None
    assert result.deviations == [
        {
            "path": "/stabiliser",
            "child_value": {"bound_nm": 500.0, "enabled": True},
            "locked_value": None,
            "action": "reverted",
        }
    ]
    parent["stabiliser"] = {"bound_nm": 85.0, "enabled": True}
    child["stabiliser"] = {"bound_nm": 500.0, "enabled": True}
    result = lock_physics(parent, child)
    assert result.scene["stabiliser"] == parent["stabiliser"]
    assert paths(result) == {"/stabiliser/bound_nm": "reverted"}


def test_a_block_the_parent_does_not_have_is_removed_from_the_child() -> None:
    parent, child = small_scene(), small_scene()
    del parent["stabiliser"]
    child["stabiliser"] = {"bound_nm": 500.0}
    result = lock_physics(parent, child)
    assert "stabiliser" not in result.scene
    assert result.deviations[0]["locked_value"] == ABSENT


def test_robot_payload_mass_is_the_parents() -> None:
    parent, child = small_scene(), small_scene()
    child["base_scene"]["robots"]["jackal_0"]["payload"]["mass_kg"] = 6.0
    result = lock_physics(parent, child)
    assert result.scene["base_scene"]["robots"]["jackal_0"]["payload"]["mass_kg"] == 2.0
    assert result.deviations == [
        {
            "path": "/base_scene/robots/jackal_0/payload/mass_kg",
            "child_value": 6.0,
            "locked_value": 2.0,
            "action": "reverted",
        }
    ]


def test_unlocked_fields_are_left_exactly_as_the_child_wrote_them() -> None:
    parent, child = small_scene(), small_scene()
    child["bodies"][0]["pose"] = {"x": 9.0}
    child["bodies"][0]["colliders"][0]["size_m"] = [3, 3, 3]
    child["actors"][0]["capability"]["max_speed_m_s"] = 3.0
    child["vehicle_sensors"][0]["range_m"] = 40.0
    child["base_scene"]["robots"]["jackal_0"]["max_speed_m_s"] = 1.4
    child["base_scene"]["robots"]["jackal_0"]["payload"]["com_height_m"] = 0.3
    child["scene_id"] = "other"
    result = lock_physics(parent, child)
    assert result.deviations == []
    assert result.scene == child


def test_every_locked_change_is_one_deviation_with_the_four_keys() -> None:
    parent, child = small_scene(), small_scene()
    child["stepping"]["solver"] = "TGS"
    child["materials"]["pvc"]["bounciness"] = 0.9
    child["bodies"][1]["mass_kg"] = 1.0
    result = lock_physics(parent, child)
    assert len(result.deviations) == 3
    for deviation in result.deviations:
        assert set(deviation) == {"path", "child_value", "locked_value", "action"}


def test_locked_fields_constant_names_every_rule() -> None:
    assert LOCKED_FIELDS == (
        "materials",
        "material_pairs",
        "part_materials",
        "part_collisions",
        "bodies[].mass_kg",
        "stepping",
        "buoyancy",
        "stabiliser",
        "base_scene/robots/*/payload/mass_kg",
    )


# ------------------------------------------------------------------------------------------------- wrapper


class FakeInner:
    """Stands in for the model-backed evolver: hands back a prepared child."""

    def __init__(self, child_scene: dict[str, Any], cost: Cost | None = None) -> None:
        self.child_scene = child_scene
        self.cost = cost or Cost(
            calls=2, usd=Decimal("0.01"), turns=2, input_tokens=10, output_tokens=5
        )
        self.seen: list[Any] = []

    def evolve(
        self, task: Any, goal: Any, parent: Candidate, execution: Any, *, memory_block: str = ""
    ) -> RoleOutput:
        self.seen.append((task, goal, parent, execution, memory_block))
        return RoleOutput(
            candidate=Candidate(
                candidate_id=candidate_id(self.child_scene, parent),
                scene=self.child_scene,
                parent_id=parent.candidate_id,
                round=parent.round + 1,
            ),
            cost=self.cost,
        )


def real_parent() -> Candidate:
    scene = validate_scene_with_grammar(build_scene(5, task_id="t1"))
    return Candidate(candidate_id="cand-parent", scene=scene, parent_id=None, round=0)


def read_log(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_wrapper_puts_physics_back_recomputes_the_id_and_logs(tmp_path: Path) -> None:
    parent = real_parent()
    child_scene = copy.deepcopy(dict(parent.scene))
    child_scene["stabiliser"] = {**child_scene["stabiliser"], "bound_nm": 60.0}
    child_scene["bodies"][0]["pose"]["position"]["x"] = 0.5  # geometry: free
    child_scene = dict(validate_scene_with_grammar(child_scene))
    inner = FakeInner(child_scene)
    log = tmp_path / "run" / "physics_lock.jsonl"
    wrapper = PhysicsLockedEvolver(inner, log_path=log, run_label="s31-x")

    out = wrapper.evolve("task", None, parent, "execution", memory_block="m")

    assert inner.seen == [("task", None, parent, "execution", "m")]
    assert out.candidate.scene["stabiliser"] == parent.scene["stabiliser"]
    assert out.candidate.scene["bodies"][0]["pose"]["position"]["x"] == 0.5
    assert out.candidate.candidate_id == candidate_id(out.candidate.scene, parent)
    assert out.candidate.candidate_id != candidate_id(child_scene, parent)
    assert out.candidate.parent_id == "cand-parent" and out.candidate.round == 1
    assert out.cost is inner.cost

    (line,) = read_log(log)
    assert line == {
        "schema_version": "isarc27-v4-physics-lock/v1",
        "run_label": "s31-x",
        "parent_id": "cand-parent",
        "child_id_before": candidate_id(child_scene, parent),
        "child_id_after": out.candidate.candidate_id,
        "round": 1,
        "locked_fields": list(LOCKED_FIELDS),
        "deviations": [
            {
                "path": "/stabiliser/bound_nm",
                "child_value": 60.0,
                "locked_value": 85.0,
                "action": "reverted",
            }
        ],
        "refused": False,
    }


def test_wrapper_with_nothing_to_revert_returns_the_childs_own_output_and_logs_an_empty_list(
    tmp_path: Path,
) -> None:
    parent = real_parent()
    child_scene = copy.deepcopy(dict(parent.scene))
    child_scene["bodies"][0]["pose"]["position"]["x"] = 0.5
    inner = FakeInner(child_scene)
    wrapper = PhysicsLockedEvolver(inner, log_path=tmp_path / "l.jsonl", run_label="r")
    out = wrapper.evolve("t", None, parent, "e")
    assert out.candidate.scene == child_scene
    assert out.candidate.candidate_id == candidate_id(child_scene, parent)
    (line,) = read_log(tmp_path / "l.jsonl")
    assert line["deviations"] == []
    assert line["child_id_before"] == line["child_id_after"]
    assert line["refused"] is False


def test_wrapper_appends_one_line_per_evolve_call(tmp_path: Path) -> None:
    parent = real_parent()
    inner = FakeInner(copy.deepcopy(dict(parent.scene)))
    wrapper = PhysicsLockedEvolver(inner, log_path=tmp_path / "l.jsonl", run_label="r")
    wrapper.evolve("t", None, parent, "e")
    wrapper.evolve("t", None, parent, "e")
    assert len(read_log(tmp_path / "l.jsonl")) == 2


def test_wrapper_refuses_when_the_locked_scene_is_invalid(tmp_path: Path) -> None:
    parent = real_parent()
    child_scene = copy.deepcopy(dict(parent.scene))
    child_scene["stepping"] = {**child_scene["stepping"], "solver": "TGS"}
    inner = FakeInner(child_scene)

    def reject(scene: Any, goal: Any = None) -> Any:
        raise ValueError("part collision ('x', 'y') has no part material")

    log = tmp_path / "l.jsonl"
    wrapper = PhysicsLockedEvolver(inner, log_path=log, run_label="r", validator=reject)
    with pytest.raises(ModelRefusal) as raised:
        wrapper.evolve("t", None, parent, "e")
    assert str(raised.value).startswith("physics_lock:")
    assert "no part material" in str(raised.value)
    assert raised.value.cost is inner.cost  # type: ignore[attr-defined]
    (line,) = read_log(log)  # logged before the refusal was raised
    assert line["refused"] is True
    assert line["child_id_after"] is None
    assert line["deviations"][0]["path"] == "/stepping/solver"


def test_the_refusal_is_a_model_refusal_for_the_loop() -> None:
    from scenelab.stage31.loop import _failure_code

    assert _failure_code(ModelRefusal("physics_lock: x")) == "MODEL_REFUSAL"


def test_the_wrapper_validates_the_locked_scene_with_the_goal(tmp_path: Path) -> None:
    parent = real_parent()
    child_scene = copy.deepcopy(dict(parent.scene))
    child_scene["buoyancy"] = {**child_scene["buoyancy"], "linear_drag": 5.0}
    seen: list[Any] = []

    def validator(scene: Any, goal: Any = None) -> Any:
        seen.append(goal)
        return validate_scene_with_grammar(scene)

    wrapper = PhysicsLockedEvolver(
        FakeInner(child_scene), log_path=tmp_path / "l.jsonl", run_label="r", validator=validator
    )
    wrapper.evolve("t", {"goal": "g"}, parent, "e")
    assert seen == [{"goal": "g"}]


def test_inner_errors_pass_through_without_a_log_line(tmp_path: Path) -> None:
    class Failing:
        def evolve(self, *args: Any, **kwargs: Any) -> RoleOutput:
            raise ModelRefusal("MODEL_REFUSAL: empty")

    wrapper = PhysicsLockedEvolver(Failing(), log_path=tmp_path / "l.jsonl", run_label="r")  # type: ignore[arg-type]
    with pytest.raises(ModelRefusal):
        wrapper.evolve("t", {}, real_parent(), "e")
    assert not (tmp_path / "l.jsonl").exists()


# ------------------------------------------------------------------------------------------------- the hook


class _Stop(Exception):
    pass


def built_evolver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **kwargs: Any) -> Any:
    seen: dict[str, Any] = {}

    def capture(**captured: Any) -> None:
        seen.update(captured)
        raise _Stop

    monkeypatch.setattr(factory, "EvaluationRunner", capture)
    monkeypatch.setattr(factory, "UnityV3Executor", lambda **_: object())
    with pytest.raises(_Stop):
        factory.build_pipeline(
            run_dir=tmp_path / "s31-abc" / "evidence" / "pipeline",
            verifier=lambda **_: None,  # type: ignore[arg-type,return-value]
            configuration_id="haiku-benchmark-v1",
            budget_usd=2.0,
            policy=InfraPolicy.load(),
            **kwargs,
        )
    return seen["evolver"]


def test_build_pipeline_default_builds_the_plain_scene_evolver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert type(built_evolver(tmp_path, monkeypatch)) is SceneEvolver
    assert type(built_evolver(tmp_path / "b", monkeypatch, physics_lock=False)) is SceneEvolver


def test_build_pipeline_with_the_flag_wraps_the_evolver(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evolver = built_evolver(tmp_path, monkeypatch, physics_lock=True)
    assert type(evolver) is PhysicsLockedEvolver
    assert type(evolver.inner) is SceneEvolver
    assert evolver.log_path == tmp_path / "s31-abc" / "evidence" / "pipeline" / "physics_lock.jsonl"
    assert evolver.run_label == "s31-abc"


def test_build_pipeline_signature_default_is_off() -> None:
    import inspect

    assert inspect.signature(factory.build_pipeline).parameters["physics_lock"].default is False


# ------------------------------------------------------------------------------------------------- the CLI flag


def parse(*argv: str) -> argparse.Namespace:
    from scenelab.commands.stage31 import _configure

    parser = argparse.ArgumentParser()
    _configure(parser)
    return parser.parse_args(argv)


@pytest.mark.parametrize("action", ["benchmark", "site"])
def test_cli_flag_is_parsed_and_defaults_off(action: str) -> None:
    base = [action, "--tasks", "t.json", "--out", "o", "--budget-usd", "2"]
    assert parse(*base).physics_lock is False
    assert parse(*base, "--physics-lock").physics_lock is True


@pytest.mark.parametrize("action", ["rehearse", "demo", "calibrate", "mev"])
def test_cli_flag_is_only_on_benchmark_and_site(action: str) -> None:
    with pytest.raises(SystemExit):
        parse(action, "--tasks", "t.json", "--out", "o", "--budget-usd", "2", "--physics-lock")


@pytest.mark.parametrize("flag, expected", [(False, {}), (True, {"physics_lock": True})])
def test_cli_passes_the_flag_to_build_pipeline_only_when_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: bool, expected: dict[str, Any]
) -> None:
    from scenelab.commands import stage31 as command

    kwargs_seen: list[dict[str, Any]] = []

    def fake_build(**kwargs: Any) -> None:
        kwargs_seen.append(kwargs)
        raise _Stop

    class FakeRunner:
        def __init__(self, **kwargs: Any) -> None:
            self.evaluator = kwargs["evaluator"]

        def run(self, **_: Any) -> None:
            self.evaluator(SimpleNamespace(task_id="t"), 11, str(tmp_path / "evidence"))

    monkeypatch.setattr(factory, "build_pipeline", fake_build)
    monkeypatch.setattr(
        command,
        "_load_inputs",
        lambda args: (
            SimpleNamespace(),
            None,
            SimpleNamespace(),
            {"task_set_sha256": "x", "prompt_hashes": {}},
        ),
    )
    import scenelab.stage31.benchmark as benchmark

    monkeypatch.setattr(benchmark, "BenchmarkRunner", FakeRunner)
    args = parse(
        "benchmark",
        "--tasks",
        "t.json",
        "--out",
        str(tmp_path / "o"),
        "--budget-usd",
        "2",
        *(["--physics-lock"] if flag else []),
    )
    with pytest.raises(_Stop):
        command._run_action(args)
    (kwargs,) = kwargs_seen
    assert {k: v for k, v in kwargs.items() if k == "physics_lock"} == expected


# ------------------------------------------------------------------------------------------------- out-dir marker


def run_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str, out: Path, *flags: str
) -> tuple[int, list[str]]:
    """``_run_action`` for a benchmark/site command with the matrix machinery faked; returns (exit code, events)."""
    from scenelab.commands import stage31 as command

    events: list[str] = []

    class FakeRunner:
        def __init__(self, **kwargs: Any) -> None:
            events.append("runner built")

        def run(self, **_: Any) -> Any:
            events.append("runner ran")
            return SimpleNamespace(pending=0, as_json=lambda: {"pending": 0})

    monkeypatch.setattr(
        command,
        "_load_inputs",
        lambda args: (
            SimpleNamespace(name="m", cells=[], order_sha256="x"),
            None,
            SimpleNamespace(sha256=lambda: "x", watchdog=SimpleNamespace(status="frozen")),
            {"task_set_sha256": "x", "prompt_hashes": {}, "task_sets": []},
        ),
    )
    import scenelab.stage31.benchmark as benchmark

    monkeypatch.setattr(benchmark, "BenchmarkRunner", FakeRunner)
    args = parse(action, "--tasks", "t.json", "--out", str(out), "--budget-usd", "2", *flags)
    return command._run_action(args), events


MARKER = "physics_lock.json"


@pytest.mark.parametrize("action", ["benchmark", "site"])
def test_flag_on_a_new_out_dir_writes_the_marker_and_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    out = tmp_path / "out"
    code, events = run_cli(tmp_path, monkeypatch, action, out, "--physics-lock")
    assert code == 0 and events == ["runner built", "runner ran"]
    marker = json.loads((out / MARKER).read_text())
    assert (out / MARKER).read_text().endswith("}\n")
    assert marker["schema_version"] == "isarc27-v4-physics-lock-marker/v1"
    assert marker["physics_lock"] is True
    assert marker["locked_fields"] == list(LOCKED_FIELDS)
    from datetime import datetime

    assert datetime.fromisoformat(marker["written_at"]).utcoffset() is not None


@pytest.mark.parametrize("action", ["benchmark", "site"])
@pytest.mark.parametrize("existing", ["ledger", "runs"])
def test_flag_on_a_dir_with_results_but_no_marker_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    action: str,
    existing: str,
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    if existing == "ledger":
        (out / "ledger.jsonl").write_text('{"type": "header"}\n')
    else:
        (out / "runs" / "s31-a").mkdir(parents=True)
    code, events = run_cli(tmp_path, monkeypatch, action, out, "--physics-lock")
    assert code != 0 and events == []
    assert not (out / MARKER).exists()
    assert "mix unlocked and locked" in capsys.readouterr().out


@pytest.mark.parametrize("action", ["benchmark", "site"])
def test_flag_off_on_a_marked_dir_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    action: str,
) -> None:
    out = tmp_path / "out"
    assert run_cli(tmp_path, monkeypatch, action, out, "--physics-lock")[0] == 0
    before = (out / MARKER).read_text()
    code, events = run_cli(tmp_path, monkeypatch, action, out)
    assert code != 0 and events == []
    assert (out / MARKER).read_text() == before
    assert "physics-locked experiment" in capsys.readouterr().out


@pytest.mark.parametrize("action", ["benchmark", "site"])
def test_flag_off_without_a_marker_behaves_as_before_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    fresh = tmp_path / "fresh"
    code, events = run_cli(tmp_path, monkeypatch, action, fresh)
    assert code == 0 and events == ["runner built", "runner ran"]
    assert not (fresh / MARKER).exists()
    resumed = tmp_path / "resumed"
    resumed.mkdir()
    (resumed / "ledger.jsonl").write_text('{"type": "header"}\n')
    code, events = run_cli(tmp_path, monkeypatch, action, resumed)
    assert code == 0 and events == ["runner built", "runner ran"]
    assert not (resumed / MARKER).exists()


def test_flag_on_resumes_a_marked_dir_and_keeps_the_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    assert run_cli(tmp_path, monkeypatch, "benchmark", out, "--physics-lock")[0] == 0
    (out / "ledger.jsonl").write_text('{"type": "header"}\n')
    before = (out / MARKER).read_text()
    code, events = run_cli(tmp_path, monkeypatch, "benchmark", out, "--physics-lock")
    assert code == 0 and events == ["runner built", "runner ran"]
    assert (out / MARKER).read_text() == before


@pytest.mark.parametrize(
    "content",
    [
        '{"schema_version": "isarc27-v4-physics-lock-marker/v1", "physics_lock": false}',
        '{"schema_version": "other/v1", "physics_lock": true}',
        "not json",
    ],
)
def test_flag_on_with_a_marker_that_does_not_say_physics_lock_true_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / MARKER).write_text(content)
    code, events = run_cli(tmp_path, monkeypatch, "benchmark", out, "--physics-lock")
    assert code != 0 and events == []
    assert (out / MARKER).read_text() == content


def test_validate_only_with_the_flag_writes_no_marker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    code, events = run_cli(
        tmp_path, monkeypatch, "benchmark", out, "--physics-lock", "--validate-only"
    )
    assert code == 0 and events == []
    assert not out.exists()
