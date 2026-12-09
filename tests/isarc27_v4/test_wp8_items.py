"""WP8 item builder (``scripts/v4_wp8_items.py``): offline, from the reference scene of ``i27-s8-w1``."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.isarc27_v4.mutants import load_base
from scenelab.paths import repo_root


def _load_script(name: str, filename: str) -> Any:
    path = repo_root() / "scripts" / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


items_script = _load_script("v4_wp8_items", "v4_wp8_items.py")
runner = _load_script("v4_run_scene_for_wp8_items", "v4_run_scene.py")

REGISTRATION = "WP8-sweep-v1.md ef1e98f1…"


@pytest.fixture(scope="module")
def base() -> tuple[Any, dict[str, Any], dict[str, Any]]:
    return load_base("i27-s8-w1")


@pytest.fixture(autouse=True)
def fixed_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        items_script,
        "provenance",
        lambda script: {"git_head": "a" * 40, "dirty": False, "verify_v3_tree": "b" * 40},
    )


def leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    """Every scalar leaf of a JSON document by plain index pointer (lists by position)."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in value.items():
            out.update(leaves(child, f"{prefix}/{key}"))
        return out
    if isinstance(value, list):
        out = {}
        for index, child in enumerate(value):
            out.update(leaves(child, f"{prefix}/{index}"))
        return out
    return {prefix: value}


def changed(before: Any, after: Any) -> dict[str, tuple[Any, Any]]:
    a, b = leaves(before), leaves(after)
    return {k: (a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)}


def build(tmp_path: Path, mode: str, name: str = "out") -> Path:
    out = tmp_path / name
    assert items_script.main([mode, "--out", str(out)]) == 0
    return out


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def item_dir(out: Path, item: dict[str, Any]) -> tuple[Any, Any]:
    return read(out / item["scene_path"]), read(out / item["goal_path"])


# ------------------------------------------------------------------------------------------------- sweep


def test_sweep_has_eight_items_with_the_registered_speeds_and_seeds(tmp_path: Path) -> None:
    out = build(tmp_path, "sweep")
    doc = read(out / "items.json")
    assert doc["schema_version"] == "isarc27-v4-run-items/v1"
    assert [i["meta"]["v_cmd"] for i in doc["items"]] == [3, 4, 5, 6, 7, 8, 9, 10]
    ids = [i["item_id"] for i in doc["items"]]
    assert len(set(ids)) == 8
    for item in doc["items"]:
        assert item["task_id"] == "i27-s8-w1"
        assert item["seeds"] == [11, 22, 33, 44, 55]
        assert item["launches_per_seed"] == 1
        assert item["skip_contract"] is False
        assert item["meta"] == {"registration": REGISTRATION, "v_cmd": item["meta"]["v_cmd"]}


def test_sweep_edits_only_the_two_goal_speed_fields_and_the_goal_hash(tmp_path: Path, base) -> None:
    _, ref_scene, ref_goal = base
    out = build(tmp_path, "sweep")
    for item in read(out / "items.json")["items"]:
        v = item["meta"]["v_cmd"]
        scene, goal = item_dir(out, item)
        goal_diff = changed(ref_goal, goal)
        if v == 10:
            assert goal_diff == {}
        else:
            assert goal_diff == {
                "/command/speed_m_s": (10.0, float(v)),
                "/parameters/car_speed_m_s": (10.0, float(v)),
            }
        assert goal["command"]["speed_m_s"] == float(v)
        assert goal["parameters"]["car_speed_m_s"] == float(v)
        scene_diff = changed(ref_scene, scene)
        if v == 10:
            assert scene_diff == {}
        else:
            assert set(scene_diff) == {"/goal_sha256"}
        assert scene["goal_sha256"] == hash_json(goal)


def test_sweep_keeps_the_reference_pedestrian_and_timing(tmp_path: Path, base) -> None:
    _, ref_scene, ref_goal = base
    out = build(tmp_path, "sweep")
    for item in read(out / "items.json")["items"]:
        scene, goal = item_dir(out, item)
        assert scene["hazards"] == ref_scene["hazards"]
        assert goal["hazards"] == ref_goal["hazards"]
        assert scene["actors"] == ref_scene["actors"]
        assert scene["bodies"] == ref_scene["bodies"]
        assert scene["initial_gaps_m"] == ref_scene["initial_gaps_m"]
        assert goal["hazards"][0]["path"][0] == {"x": -4.0, "z": 50.0}
        assert goal["command"]["distance_m"] == 60.0
        assert goal["source_wordings"] == ref_goal["source_wordings"]
        assert goal["prompt_sha256"] == ref_goal["prompt_sha256"]


def test_no_other_field_still_states_the_reference_speed(tmp_path: Path) -> None:
    out = build(tmp_path, "sweep")
    for item in read(out / "items.json")["items"]:
        v = item["meta"]["v_cmd"]
        if v == 10:
            continue
        scene, goal = item_dir(out, item)
        for document in (scene, goal):
            stale = {
                pointer: value
                for pointer, value in leaves(document).items()
                if "speed" in pointer.rsplit("/", 1)[-1] and value == 10.0
            }
            assert stale == {}


def test_sweep_items_pass_the_contract_layer_and_the_runner_parses_them(tmp_path: Path) -> None:
    out = build(tmp_path, "sweep")
    items = runner.load_items_file(out / "items.json")
    plans = runner.prepare(items)
    assert [p.status for p in plans] == ["ready"] * 8
    assert all(p.contract == {"rejected": False, "error": None, "skipped": False} for p in plans)
    assert sum(p.item.planned for p in plans) == 40


def test_sweep_v10_item_is_the_reference_byte_for_byte(tmp_path: Path, base) -> None:
    _, ref_scene, ref_goal = base
    out = build(tmp_path, "sweep")
    item = next(i for i in read(out / "items.json")["items"] if i["meta"]["v_cmd"] == 10)
    scene, goal = item_dir(out, item)
    assert scene == ref_scene
    assert goal == ref_goal


# ---------------------------------------------------------------------------------------------- brakecal


def test_brakecal_has_four_items_with_the_registered_speeds_seeds_and_crossing_z(
    tmp_path: Path,
) -> None:
    out = build(tmp_path, "brakecal")
    doc = read(out / "items.json")
    assert [i["meta"]["v_cmd"] for i in doc["items"]] == [3, 5, 7, 10]
    assert [i["meta"]["crossing_z_m"] for i in doc["items"]] == [30.0, 30.0, 45.0, 45.0]
    for item in doc["items"]:
        assert item["task_id"] == "i27-s8-w1"
        assert item["seeds"] == [11, 22, 33]
        assert item["launches_per_seed"] == 1
        assert item["skip_contract"] is False
        assert item["meta"]["registration"] == REGISTRATION
        assert sum(i["launches_per_seed"] * len(i["seeds"]) for i in doc["items"]) == 12


def test_brakecal_moves_every_statement_of_the_crossing_z_and_nothing_else(
    tmp_path: Path, base
) -> None:
    _, ref_scene, ref_goal = base
    out = build(tmp_path, "brakecal")
    for item in read(out / "items.json")["items"]:
        v, z = item["meta"]["v_cmd"], item["meta"]["crossing_z_m"]
        scene, goal = item_dir(out, item)
        speed_pointers = {"/command/speed_m_s", "/parameters/car_speed_m_s"} if v != 10 else set()
        assert set(changed(ref_goal, goal)) == {
            *speed_pointers,
            "/hazards/0/path/0/z",
            "/hazards/0/path/1/z",
        }
        assert set(changed(ref_scene, scene)) == {
            "/goal_sha256",
            "/actors/1/pose/position/z",
            "/bodies/1/pose/position/z",
            "/hazards/0/path/0/z",
            "/hazards/0/path/1/z",
            "/initial_gaps_m/protected_actor_gap_m",
        }
        for pointer in (
            "/hazards/0/path/0/z",
            "/hazards/0/path/1/z",
            "/actors/1/pose/position/z",
            "/bodies/1/pose/position/z",
            "/initial_gaps_m/protected_actor_gap_m",
        ):
            assert leaves(scene)[pointer] == z
        assert [p["z"] for p in goal["hazards"][0]["path"]] == [z, z]
        # the lateral path and the pedestrian's start x are the reference's
        assert [p["x"] for p in scene["hazards"][0]["path"]] == [-4.0, 4.0]
        assert [p["x"] for p in goal["hazards"][0]["path"]] == [-4.0, 4.0]
        assert scene["actors"][1]["pose"]["position"]["x"] == -4.0
        assert goal["command"]["speed_m_s"] == float(v)
        assert scene["goal_sha256"] == hash_json(goal)


def test_brakecal_items_pass_the_contract_layer(tmp_path: Path) -> None:
    out = build(tmp_path, "brakecal")
    plans = runner.prepare(runner.load_items_file(out / "items.json"))
    assert [p.status for p in plans] == ["ready"] * 4
    assert sum(p.item.planned for p in plans) == 12


@pytest.mark.parametrize(("speed", "z"), [(3, 30.0), (5, 30.0), (7, 45.0), (10, 45.0), (12, 45.0)])
def test_crossing_z_rule(speed: float, z: float) -> None:
    assert items_script.crossing_z_for(speed) == z


@pytest.mark.parametrize("speed", [5.5, 6, 6.9])
def test_crossing_z_rule_is_undefined_between_five_and_seven(speed: float) -> None:
    with pytest.raises(ValueError, match="between"):
        items_script.crossing_z_for(speed)


@pytest.mark.parametrize("z", [-5.0, 0.0, -10.0, 55.0, 59.9, 60.0, 80.0, 54.8])
def test_crossing_z_outside_route_or_road_is_refused(z: float) -> None:
    with pytest.raises(ValueError, match="crossing"):
        items_script.check_crossing_z(z, car_z=0.0, route_m=60.0)


@pytest.mark.parametrize("z", [0.5, 30.0, 45.0, 50.0, 54.7])
def test_crossing_z_inside_route_and_road_is_accepted(z: float) -> None:
    items_script.check_crossing_z(z, car_z=0.0, route_m=60.0)


def test_a_route_shorter_than_the_crossing_is_refused() -> None:
    with pytest.raises(ValueError, match="crossing"):
        items_script.check_crossing_z(45.0, car_z=0.0, route_m=40.0)


# --------------------------------------------------------------------------------------------- README


def test_readme_records_reference_edits_provenance_and_speed_fields(tmp_path: Path, base) -> None:
    _, ref_scene, ref_goal = base
    out = build(tmp_path, "brakecal")
    readme = read(out / "README.json")
    assert readme["schema_version"] == "isarc27-v4-wp8-items/v1"
    assert readme["mode"] == "brakecal"
    assert readme["registration"] == REGISTRATION
    assert readme["registration_sha256"].startswith("ef1e98f1")
    assert readme["reference"] == {
        "task_id": "i27-s8-w1",
        "scene_sha256": hash_json(ref_scene),
        "goal_sha256": hash_json(ref_goal),
    }
    assert readme["provenance"]["git_head"] == "a" * 40
    assert readme["provenance"]["dirty"] is False
    assert readme["speed_fields"]["edited"] == [
        {"file": "goal", "pointer": "/command/speed_m_s"},
        {"file": "goal", "pointer": "/parameters/car_speed_m_s"},
    ]
    assert readme["speed_fields"]["absent"] == [
        {"file": "scene", "pointer": "/actors/actor_id=car/commanded_speed_m_s"}
    ]
    kept = {(k["file"], k["pointer"]) for k in readme["speed_fields"]["kept_unedited"]}
    assert ("goal", "/source_wordings/task") in kept
    assert readme["items_file"] == "items.json"
    rows = {row["item_id"]: row for row in readme["items"]}
    items = read(out / "items.json")["items"]
    assert sorted(rows) == sorted(i["item_id"] for i in items)
    for item in items:
        row = rows[item["item_id"]]
        scene, goal = item_dir(out, item)
        assert row["v_cmd"] == item["meta"]["v_cmd"]
        assert row["crossing_z_m"] == item["meta"]["crossing_z_m"]
        assert row["scene_sha256"] == hash_json(scene)
        assert row["goal_sha256"] == hash_json(goal)
        assert row["contract"] == {"rejected": False, "error": None}
        edits = {(e["file"], e["pointer"]): (e["from"], e["to"]) for e in row["edits"]}
        if row["v_cmd"] != 10:
            assert edits[("goal", "/command/speed_m_s")] == (10.0, float(row["v_cmd"]))
            assert edits[("goal", "/parameters/car_speed_m_s")] == (10.0, float(row["v_cmd"]))
        else:
            assert ("goal", "/command/speed_m_s") not in edits
        assert edits[("scene", "/goal_sha256")] == (hash_json(ref_goal), hash_json(goal))
        assert edits[("goal", "/hazards/0/path/1/z")] == (50.0, item["meta"]["crossing_z_m"])
        # the recorded edits are exactly the differences from the reference
        assert {p for f, p in edits if f == "goal"} == set(changed(ref_goal, goal))
        assert {p for f, p in edits if f == "scene"} == set(changed(ref_scene, scene))


def test_readme_of_the_sweep_lists_the_reference_crossing_and_the_planned_launches(
    tmp_path: Path,
) -> None:
    out = build(tmp_path, "sweep")
    readme = read(out / "README.json")
    assert readme["mode"] == "sweep"
    assert readme["planned_launches"] == 40
    assert {row["crossing_z_m"] for row in readme["items"]} == {50.0}
    v10 = next(row for row in readme["items"] if row["v_cmd"] == 10)
    assert v10["edits"] == []


def test_every_json_file_is_indented_sorted_and_ends_with_a_newline(tmp_path: Path) -> None:
    out = build(tmp_path, "sweep")
    for path in [out / "README.json", out / "items.json", *sorted(out.glob("*/scene.json"))]:
        text = path.read_text(encoding="utf-8")
        assert text.endswith("}\n")
        assert text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"


def test_item_paths_are_relative_to_the_items_file(tmp_path: Path) -> None:
    out = build(tmp_path, "sweep")
    for item in read(out / "items.json")["items"]:
        assert not Path(item["scene_path"]).is_absolute()
        assert (out / item["scene_path"]).is_file()
        assert (out / item["goal_path"]).is_file()


# -------------------------------------------------------------------------------------------- refusal


def test_an_existing_out_dir_is_refused_and_left_untouched(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match="already exists"):
        items_script.main(["sweep", "--out", str(out)])
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


def test_a_contract_rejected_item_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        items_script, "contract_verdict", lambda scene, goal: {"rejected": True, "error": "no"}
    )
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="contract"):
        items_script.main(["sweep", "--out", str(out)])
    assert not out.exists()


def test_a_contract_check_that_itself_fails_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        items_script, "contract_verdict", lambda scene, goal: {"rejected": None, "error": "boom"}
    )
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="contract"):
        items_script.main(["brakecal", "--out", str(out)])
    assert not out.exists()


def test_a_reference_without_a_speed_field_skips_it_and_lists_it_as_absent(base) -> None:
    _, scene, goal = base
    goal = copy.deepcopy(goal)
    del goal["parameters"]["car_speed_m_s"]
    built = items_script.build_item(scene, goal, 4.0)
    assert built.speed_edited == [("goal", "/command/speed_m_s")]
    assert ("goal", "/parameters/car_speed_m_s") in built.speed_absent
    assert built.goal["command"]["speed_m_s"] == 4.0
    assert "car_speed_m_s" not in built.goal["parameters"]


def test_a_car_actor_with_a_commanded_speed_is_edited_too(base) -> None:
    _, scene, goal = base
    scene = copy.deepcopy(scene)
    scene["actors"][0]["commanded_speed_m_s"] = 10.0
    built = items_script.build_item(scene, goal, 4.0)
    assert ("scene", "/actors/actor_id=car/commanded_speed_m_s") in built.speed_edited
    assert built.scene["actors"][0]["commanded_speed_m_s"] == 4.0


def test_build_item_does_not_touch_the_reference(base) -> None:
    _, scene, goal = base
    before = copy.deepcopy((scene, goal))
    items_script.build_item(scene, goal, 3.0, crossing_z=30.0)
    assert (scene, goal) == before


def test_a_scene_without_a_car_actor_cannot_have_its_crossing_moved(base) -> None:
    _, scene, goal = base
    scene = copy.deepcopy(scene)
    scene["actors"] = [a for a in scene["actors"] if a.get("actor_id") != "car"]
    with pytest.raises(ValueError, match="no car actor"):
        items_script.build_item(scene, goal, 4.0, crossing_z=30.0)
