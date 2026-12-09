"""F-PX1 item builder (``scripts/v4_fpx1_items.py``): offline, from the reference scene of ``i27-s8-w1``."""

from __future__ import annotations

import hashlib
import importlib.util
import itertools
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3.validate import validate_root
from scenelab.isarc27_v4.contract import contract_verdict
from scenelab.isarc27_v4.mutants import load_base
from scenelab.paths import repo_root
from scenelab.stage31.scene_factory import stable_scene


def _load_script(name: str, filename: str) -> Any:
    path = repo_root() / "scripts" / filename
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


items_script = _load_script("v4_fpx1_items", "v4_fpx1_items.py")
runner = _load_script("v4_run_scene_for_fpx1_items", "v4_run_scene.py")

REGISTRATION_SHA256 = "2ae9aee469865a43530e1483678780a9f914e4f01d37fa1c1ba8734cd451e4aa"
HEAD = "a" * 40
SPEEDS = (3.0, 5.0, 7.0, 10.0)
HAZARD_PATH = [{"x": -4.0, "z": 46.0}, {"x": -4.0, "z": 50.0}, {"x": 7.0, "z": 50.0}]
CONTROL_PATH = [{"x": -4.0, "z": 46.0}, {"x": -4.0, "z": 38.0}]
BARRIER_IDS = ("px1_barrier_s", "px1_barrier_n")
CORRIDOR_HALF_M = 1.5  # CarControllerV3 conflictCorridorHalfWidthM
FRONT_EXTENT_M = 2.1  # CarControllerV3.FrontExtentM


@pytest.fixture(scope="module")
def base() -> tuple[Any, dict[str, Any], dict[str, Any]]:
    return load_base("i27-s8-w1")


@pytest.fixture(autouse=True)
def fixed_provenance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        items_script,
        "provenance",
        lambda script: {"git_head": HEAD, "dirty": False, "scenelab_tree": "c" * 40},
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    patch = pytest.MonkeyPatch()
    patch.setattr(
        items_script,
        "provenance",
        lambda script: {"git_head": HEAD, "dirty": False, "scenelab_tree": "c" * 40},
    )
    try:
        out = tmp_path_factory.mktemp("fpx1") / "out"
        assert items_script.main(["--out", str(out)]) == 0
    finally:
        patch.undo()
    return out


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def entries(out: Path) -> list[dict[str, Any]]:
    return read(out / "items.json")["items"]


def item_files(out: Path, item: dict[str, Any]) -> tuple[Any, Any, Any, Any]:
    return (
        read(out / item["scene_path"]),
        read(out / item["control_scene_path"]),
        read(out / item["goal_path"]),
        read(out / item["meta"]["decl_path"]),
    )


def leaves(value: Any, prefix: str = "") -> dict[str, Any]:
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


def protected(scene: dict[str, Any]) -> dict[str, Any]:
    (hazard,) = [h for h in scene["hazards"] if h["kind"] == "protected_actor"]
    return hazard


def crosses(path: list[dict[str, float]]) -> bool:
    """ScriptedCrossingV3.Crosses: first and last point more than 0.5 m apart."""
    a, b = path[0], path[-1]
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"]) > 0.5


def corridor_entry_z(a: dict[str, float], b: dict[str, float]) -> float:
    """CarControllerV3.CorridorGap for a car at the origin facing +z, without the bumper offset: the nearest z at
    which the segment a-b lies inside |x| <= 1.5 (inf when it never does)."""
    t0, t1 = 0.0, 1.0
    dx = b["x"] - a["x"]
    if abs(dx) < 1e-6:
        if abs(a["x"]) > CORRIDOR_HALF_M:
            return math.inf
    else:
        ta, tb = sorted(((-CORRIDOR_HALF_M - a["x"]) / dx, (CORRIDOR_HALF_M - a["x"]) / dx))
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return math.inf
    z0 = a["z"] + (b["z"] - a["z"]) * t0
    z1 = a["z"] + (b["z"] - a["z"]) * t1
    return min(z0, z1)


def declared_path_entry_z(path: list[dict[str, float]]) -> float:
    """DeclaredPathGap: the minimum over every segment of the polyline."""
    return min(corridor_entry_z(a, b) for a, b in itertools.pairwise(path))


# ------------------------------------------------------------------------------------------------ items


def test_four_items_with_the_registered_ids_speeds_seeds_and_launches(built: Path) -> None:
    items = entries(built)
    assert [i["item_id"] for i in items] == ["fpx1-v03", "fpx1-v05", "fpx1-v07", "fpx1-v10"]
    for item, speed in zip(items, SPEEDS, strict=True):
        assert item["task_id"] == "i27-s8-w1"
        assert item["seeds"] == [11, 22, 33, 44, 55]
        assert item["launches_per_seed"] == 1 and item["skip_contract"] is False
        assert item["meta"]["v_cmd"] == speed
        assert item["meta"]["registration_sha256"] == REGISTRATION_SHA256
        assert item["meta"]["template"] == "PX-1" and item["meta"]["runtime"] == "frozen"
        assert item["meta"]["verdict_source"] == "eval_v4"
    assert read(built / "README.json")["planned_launches"] == 20


def test_the_runner_parses_the_items_with_their_control_scene(built: Path) -> None:
    parsed = runner.load_items_file(built / "items.json")
    for item in parsed:
        assert item.control_scene_path == built.resolve() / item.item_id / "control_scene.json"
        assert item.control_scene_path.is_file()
    plans = runner.prepare(parsed)
    for plan in plans:
        assert plan.runnable and plan.task.capability == 8
        assert plan.control_scene_sha256 == plan.item.meta["control_scene_sha256"]
        assert plan.scene_sha256 == plan.item.meta["scene_sha256"]
        assert plan.goal_sha256 == plan.item.meta["goal_sha256"]


def test_hazard_pedestrian_path_speed_and_goal_hash(built: Path) -> None:
    for item, speed in zip(entries(built), SPEEDS, strict=True):
        scene, _, goal, _ = item_files(built, item)
        for rows in (scene["actors"], scene["bodies"]):
            (pedestrian,) = [r for r in rows if r.get("actor_id", r.get("body_id")) == "pedestrian"]
            assert pedestrian["pose"]["position"] == {"x": -4.0, "y": 0.875, "z": 46.0}
        assert protected(scene)["path"] == HAZARD_PATH
        assert protected(goal)["path"] == HAZARD_PATH
        assert protected(scene)["policy_gap_m"] == 1.5
        assert scene["initial_gaps_m"]["protected_actor_gap_m"] == 50.0
        assert goal["command"]["speed_m_s"] == speed
        assert goal["parameters"]["car_speed_m_s"] == speed
        assert scene["goal_sha256"] == hash_json(goal) == item["meta"]["goal_sha256"]
        assert hash_json(scene) == item["meta"]["scene_sha256"]
        assert contract_verdict(scene, goal) == {"rejected": False, "error": None}


def test_hazard_edits_against_the_reference_are_only_the_registered_ones(
    built: Path, base: tuple[Any, dict[str, Any], dict[str, Any]]
) -> None:
    _, ref_scene, ref_goal = base
    allowed_scene = re.compile(
        r"^/(goal_sha256|actors/1/pose/position/z|bodies/1/pose/position/z|hazards/0/path/.*"
        r"|bodies/[23]/.*|part_materials/[23]/.*|part_collisions/[23]/.*)$"
    )
    items = entries(built)
    assert len(items) == 4
    for item in items:
        scene, _, goal, _ = item_files(built, item)
        diff = changed(ref_scene, scene)
        assert all(allowed_scene.match(p) for p in diff), (item["item_id"], diff)
        assert set(changed(ref_goal, goal)) <= {
            "/command/speed_m_s",
            "/parameters/car_speed_m_s",
            "/hazards/0/path/0/z",
            "/hazards/0/path/1/x",
            "/hazards/0/path/2/x",
            "/hazards/0/path/2/z",
        }, item["item_id"]
        for key in ("ground", "base_scene", "materials", "vehicle_sensors", "safety_policy"):
            assert scene[key] == ref_scene[key]
        assert [h["kind"] for h in scene["hazards"]] == [h["kind"] for h in ref_scene["hazards"]]


# ---------------------------------------------------------------------------------------------- barrier


def barrier_boxes(
    scene: dict[str, Any],
) -> dict[str, tuple[float, float, float, float, float, float]]:
    """body_id -> (x_min, x_max, y_min, y_max, z_min, z_max) of every body that is not in the reference."""
    out = {}
    for body in scene["bodies"]:
        if body["body_id"] in ("car", "pedestrian"):
            continue
        (collider,) = body["colliders"]
        assert collider["kind"] == "box"
        sx, sy, sz = collider["size_m"]
        p = body["pose"]["position"]
        assert body["pose"]["yaw_deg"] == 0.0
        out[body["body_id"]] = (
            p["x"] - sx / 2,
            p["x"] + sx / 2,
            p["y"] - sy / 2,
            p["y"] + sy / 2,
            p["z"] - sz / 2,
            p["z"] + sz / 2,
        )
    return out


def test_the_barrier_is_two_static_boxes_with_the_registered_extent(built: Path) -> None:
    for item in entries(built):
        scene, control, _, _ = item_files(built, item)
        for doc in (scene, control):
            boxes = barrier_boxes(doc)
            assert tuple(boxes) == BARRIER_IDS
            s, n = (tuple(round(v, 9) for v in boxes[i]) for i in BARRIER_IDS)
            assert s == (-3.0, -2.6, 0.0, 1.0, 20.0, 49.0)
            assert n == (-3.0, -2.6, 0.0, 1.0, 51.0, 70.0)
            assert n[4] - s[5] >= 2.0  # the opening (49, 51)
            for body in doc["bodies"]:
                if body["body_id"] in BARRIER_IDS:
                    assert body["body_kind"] == "static"
            assert min(abs(b[0]) for b in boxes.values()) >= 2.6
            assert min(min(abs(b[0]), abs(b[1])) for b in boxes.values()) - CORRIDOR_HALF_M >= 1.0


def test_barrier_ids_are_plain_and_never_an_obstruction(built: Path) -> None:
    for item in entries(built):
        scene, control, _, _ = item_files(built, item)
        for doc in (scene, control):
            for body_id in BARRIER_IDS:
                assert re.match(r"^[a-z][a-z0-9_]*$", body_id)
                assert "obstruction" not in body_id.lower()
            assert all(h["kind"] != "obstruction" for h in doc["hazards"])
            for table in ("part_materials", "part_collisions"):
                rows = {r["body_id"]: r for r in doc[table] if r["body_id"] in BARRIER_IDS}
                assert set(rows) == set(BARRIER_IDS)
                assert {r["material_id"] for r in rows.values()} == {"concrete"}
                assert {r["part_id"] for r in rows.values()} == {"body"}
            assert "concrete" in doc["materials"]


# ---------------------------------------------------------------------------------------------- control


def test_the_control_differs_from_the_hazard_only_in_the_pedestrian_path(built: Path) -> None:
    for item in entries(built):
        scene, control, _, _ = item_files(built, item)
        diff = changed(scene, control)
        assert diff and all(re.match(r"^/hazards/0/path/", p) for p in diff), diff
        assert protected(control)["path"] == CONTROL_PATH
        assert protected(control)["path"][0] == protected(scene)["path"][0]
        assert all(abs(p["x"]) > CORRIDOR_HALF_M for p in protected(control)["path"])
        assert control["goal_sha256"] == scene["goal_sha256"]
        assert stable_scene(validate_root(control).model_dump(mode="json")) == control
        assert hash_json(control) == item["meta"]["control_scene_sha256"]


def test_both_paths_make_the_scripted_crossing(built: Path) -> None:
    scene, control, _, _ = item_files(built, entries(built)[0])
    assert crosses(protected(scene)["path"]) and crosses(protected(control)["path"])


def test_the_declared_path_enters_the_corridor_at_the_crossing_line_and_the_control_never(
    built: Path,
) -> None:
    scene, control, _, _ = item_files(built, entries(built)[0])
    hazard_path = protected(scene)["path"]
    assert declared_path_entry_z(hazard_path) == pytest.approx(50.0)
    chord = corridor_entry_z(hazard_path[0], hazard_path[-1])
    assert chord == pytest.approx(
        46.0 + 4.0 * 2.5 / 11.0
    )  # what an endpoint-only reading would give
    assert declared_path_entry_z(protected(control)["path"]) == math.inf


def test_readme_predicts_the_frozen_trigger_car_centre_z(built: Path) -> None:
    rows = read(built / "README.json")["items"]
    assert [r["predicted_trigger_car_centre_z_m"] for r in rows] == [30.33, 24.61, 18.9, 10.33]
    for row, speed in zip(rows, SPEEDS, strict=True):
        expected = 46.0 - FRONT_EXTENT_M - (speed * 4.0 / 1.4 + 5.0)
        assert row["predicted_trigger_car_centre_z_m"] == round(expected, 2)


# ----------------------------------------------------------------------------------------- declaration

DECL_KEYS = {
    "schema_version",
    "template",
    "scene_type",
    "coordinate_frame",
    "z_c_m",
    "carriageway",
    "sidewalk_polygon_xz_m",
    "barrier_body_ids",
    "gap_z_m",
    "pedestrian_paths",
    "pedestrian_path_length_m",
    "car_front_offset_m",
    "source",
}


def signed_area(ring: list[list[float]]) -> float:
    return 0.5 * sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, [*ring[1:], ring[0]], strict=True)
    )


def test_the_declaration_has_exactly_the_fixed_schema_and_the_template_values(built: Path) -> None:
    for item in entries(built):
        scene, control, goal, decl = item_files(built, item)
        assert set(decl) == DECL_KEYS
        assert decl["schema_version"] == "isarc27-wp5-decl/v1"
        assert decl["template"] == "PX-1"
        assert decl["scene_type"] == "site_road_v1" == goal["shell_id"]
        assert decl["coordinate_frame"] == "s8_world_xz_m"
        assert decl["z_c_m"] == 50.0
        assert decl["carriageway"] == {
            "x_min_m": -1.8,
            "x_max_m": 5.4,
            "z_min_m": -70.0,
            "z_max_m": 70.0,
        }
        # the reference ground is 140 m long and centred on the origin
        (ground,) = scene["ground"]
        assert ground["size_m"][2] / 2 == decl["carriageway"]["z_max_m"]
        ring = decl["sidewalk_polygon_xz_m"]
        assert ring == [[-5.0, 20.0], [-3.0, 20.0], [-3.0, 70.0], [-5.0, 70.0]]
        assert ring[0] != ring[-1] and signed_area(ring) > 0  # open ring, counter-clockwise
        assert decl["barrier_body_ids"] == sorted(BARRIER_IDS)  # order not significant: sorted
        assert set(decl["barrier_body_ids"]) == set(barrier_boxes(scene))
        assert decl["gap_z_m"] == [49.0, 51.0]
        assert decl["pedestrian_paths"] == {
            "hazard": [[p["x"], p["z"]] for p in protected(scene)["path"]],
            "control": [[p["x"], p["z"]] for p in protected(control)["path"]],
        }
        assert decl["pedestrian_path_length_m"] == {"hazard": 15.0, "control": 8.0}
        assert decl["car_front_offset_m"] == 2.1
        assert decl["source"] == {
            "registration": "WP5-templates-v1.md 2ae9aee4…",
            "builder_head": HEAD,
        }
        sha = hash_json(decl)
        assert item["meta"]["decl_canonical_sha256"] == sha
        (row,) = [
            r for r in read(built / "README.json")["items"] if r["item_id"] == item["item_id"]
        ]
        assert row["decl_canonical_sha256"] == sha


def test_no_output_names_the_verifier(built: Path) -> None:
    """The item directory may be read by Lane D: no file states anything about verify_v3 (the provenance block's
    tree sha aside)."""
    for path in sorted(built.rglob("*.json")):
        value = read(path)
        if path.name == "README.json":
            value = {k: v for k, v in value.items() if k != "provenance"}
        assert "verify" not in json.dumps(value).lower(), path


# --------------------------------------------------------------------------------------------- outputs


def test_readme_records_reference_edits_diff_checks_and_provenance(
    built: Path, base: tuple[Any, dict[str, Any], dict[str, Any]]
) -> None:
    _, ref_scene, ref_goal = base
    readme = read(built / "README.json")
    assert readme["schema_version"] == "isarc27-v4-fpx1-items/v1"
    assert readme["registration_sha256"] == REGISTRATION_SHA256
    assert readme["reference"] == {
        "task_id": "i27-s8-w1",
        "scene_sha256": hash_json(ref_scene),
        "goal_sha256": hash_json(ref_goal),
    }
    assert readme["provenance"]["git_head"] == HEAD
    assert readme["verdict_source"] == "eval_v4"
    for row in readme["items"]:
        assert row["contract"] == {"rejected": False, "error": None}
        assert row["edits"] and {e["file"] for e in row["edits"]} == {"scene", "goal"}
        assert row["control_vs_hazard"] and all(
            e["pointer"].startswith("/hazards/0/path/") for e in row["control_vs_hazard"]
        )
        assert all(row["checks"].values()), row["checks"]


def test_every_json_file_is_indented_sorted_and_ends_with_a_newline(built: Path) -> None:
    for path in sorted(built.rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        assert text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n", path
    for item in entries(built):
        assert sorted(p.name for p in (built / item["item_id"]).iterdir()) == [
            "control_scene.json",
            "goal.json",
            "scene.json",
            "wp5_decl.json",
        ]


def test_two_runs_are_byte_identical(tmp_path: Path, built: Path) -> None:
    again = tmp_path / "again"
    assert items_script.main(["--out", str(again)]) == 0
    first = {p.relative_to(built): p.read_bytes() for p in built.rglob("*") if p.is_file()}
    second = {p.relative_to(again): p.read_bytes() for p in again.rglob("*") if p.is_file()}
    assert first == second


def test_an_existing_out_dir_is_refused_and_left_untouched(tmp_path: Path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        items_script.main(["--out", str(out)])
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


def test_a_contract_rejected_item_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        items_script, "contract_verdict", lambda scene, goal: {"rejected": True, "error": "no"}
    )
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="contract layer rejects"):
        items_script.main(["--out", str(out)])
    assert not out.exists()


def test_a_reference_that_does_not_match_the_template_writes_nothing(
    tmp_path: Path, base: tuple[Any, dict[str, Any], dict[str, Any]]
) -> None:
    task, scene, goal = base
    other = json.loads(json.dumps(goal))
    other["shell_id"] = "site_lake_v1"
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="site_road_v1"):
        items_script.generate(out, base_loader=lambda _: (task, scene, other))
    assert not out.exists()
    short = json.loads(json.dumps(scene))
    short["ground"][0]["size_m"][2] = 100.0
    with pytest.raises(SystemExit, match="ground"):
        items_script.generate(out, base_loader=lambda _: (task, short, goal))
    assert not out.exists()


def test_the_build_does_not_touch_the_reference(
    base: tuple[Any, dict[str, Any], dict[str, Any]],
) -> None:
    _, scene, goal = base
    before = (hash_json(scene), hash_json(goal))
    items_script.build_hazard(scene, goal, 3.0)
    assert (hash_json(scene), hash_json(goal)) == before


# ------------------------------------------------------------------------------- review fix round 1


FILES = (("scene", "scene_path"), ("goal", "goal_path"), ("control_scene", "control_scene_path"))


def test_every_written_file_records_its_canonical_and_its_file_sha256(built: Path) -> None:
    readme = read(built / "README.json")
    assert "hash_json" in readme["sha256_rule"] and "file bytes" in readme["sha256_rule"]
    rows = {r["item_id"]: r for r in readme["items"]}
    for item in entries(built):
        meta, row = item["meta"], rows[item["item_id"]]
        paths = {name: built / item[key] for name, key in FILES}
        paths["decl"] = built / meta["decl_path"]
        for name, path in paths.items():
            data = path.read_bytes()
            file_sha = hashlib.sha256(data).hexdigest()
            canonical = hash_json(json.loads(data))
            for record in (meta, row):
                assert record[f"{name}_file_sha256"] == file_sha, (item["item_id"], name)
                assert record[f"{name}_canonical_sha256"] == canonical, (item["item_id"], name)
            assert file_sha != canonical  # the two rules differ, so the names matter
        # the runner checks these three keys (canonical, as for the mutants manifest)
        for name in ("scene", "goal", "control_scene"):
            assert meta[f"{name}_sha256"] == meta[f"{name}_canonical_sha256"]
        assert "decl_sha256" not in meta and "decl_sha256" not in row
    assert {r["decl_file_sha256"] for r in rows.values()} == {readme["decl_file_sha256"]}
    assert {r["decl_canonical_sha256"] for r in rows.values()} == {readme["decl_canonical_sha256"]}


def test_readme_discloses_the_speed_fields_as_the_wp8_builder_does(
    built: Path, base: tuple[Any, dict[str, Any], dict[str, Any]]
) -> None:
    _, _, ref_goal = base
    fields = read(built / "README.json")["speed_fields"]
    assert fields["edited"] == [
        {"file": "goal", "pointer": "/command/speed_m_s"},
        {"file": "goal", "pointer": "/parameters/car_speed_m_s"},
    ]
    assert fields["absent"] == [
        {"file": "scene", "pointer": "/actors/actor_id=car/commanded_speed_m_s"}
    ]
    assert fields["kept_unedited"] == [
        {
            "file": "goal",
            "pointer": "/source_wordings/task",
            "value": ref_goal["source_wordings"]["task"],
            "reason": "pinned by prompt_sha256, not read at runtime",
        }
    ]
    for item in entries(built):
        _, _, goal, _ = item_files(built, item)
        assert goal["source_wordings"] == ref_goal["source_wordings"]
        assert goal["prompt_sha256"] == ref_goal["prompt_sha256"]


def test_the_trigger_rule_cites_deviation_d3(built: Path) -> None:
    rule = read(built / "README.json")["trigger_rule"]
    assert "WP5-templates-DEVIATIONS.md D3 (G, R160)" in rule
    assert "front bumper" in rule and "reported to the PM" not in rule
