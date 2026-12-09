"""The defect-blind RB package's self-check (``scripts/track_r_rb_package.py``; 05 §8.4): it fails on a defect or slot
id, a fixture name, a defect value or a revealing file name inside the package, and passes a clean one."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

from scenelab.paths import repo_root

PKG = runpy.run_path(str(repo_root() / "scripts" / "track_r_rb_package.py"))
DEFECTS = {
    "slots": {
        "R16": {
            "defect": "D15",
            "pointer": "/shell/openings/door_living/width_m",
            "defect_value": 0.4,
            "control_value": 1.0,
        },
        "R03": {
            "defect": "D12b",
            "pointer": "/shell/features/thr_living/height_m",
            "defect_value": 0.12,
            "control_value": 0.03,
        },
    }
}
GOAL = {
    "obligations": [],
    "protected_feature_ranges": {"thr_living": {"min": 0.0, "max": 0.05}},
    "relations": [],
}


def _package(tmp_path: Path, prompt: str, goal: dict, name: str = "T-A01") -> Path:
    task = tmp_path / "package" / "tasks" / name
    task.mkdir(parents=True)
    (task / "prompt.md").write_text(prompt, encoding="utf-8")
    (task / "goalspec.json").write_text(json.dumps(goal), encoding="utf-8")
    return tmp_path / "package"


def test_a_clean_package_passes(tmp_path: Path) -> None:
    pkg = _package(
        tmp_path, "The Jackal carries a parcel from the hall into the living room.", GOAL
    )
    assert PKG["check"](pkg, DEFECTS) == []


def test_ids_fixture_names_and_defect_values_fail(tmp_path: Path) -> None:
    pkg = _package(
        tmp_path,
        "Like D15 in R16 (fixtures/v2/defects/apt-d15), a 0.4 m door.",
        {**GOAL, "protected_feature_ranges": {"thr_living": {"min": 0.0, "max": 0.12}}},
    )
    hits = " ".join(PKG["check"](pkg, DEFECTS))
    for expected in (
        "'D15'",
        "'R16'",
        "'fixture'",
        "'apt-d'",
        "the defect value 0.4 in the prompt",
        "the defect value 0.12 in protected_feature_ranges",
    ):
        assert expected in hits, expected


def test_a_revealing_file_name_fails(tmp_path: Path) -> None:
    pkg = _package(tmp_path, "A clean prompt.", GOAL, name="R03")
    assert any("file name" in h for h in PKG["check"](pkg, DEFECTS))


def test_the_build_refuses_a_clean_scene_that_fails_its_own_goalspec(tmp_path: Path) -> None:
    """The acceptance hard check (option (B), 23 Oct): every clean scene must be a valid root under its final
    GoalSpec, else no package is written; after the binding the reference scene passes."""
    import pytest

    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import bind_track_r

    root = repo_root()
    scene_rel = "catalogue/apartment_v1/reference/scene.json"
    goal = json.loads((root / "catalogue/apartment_v1/reference/goal.json").read_text())
    for ob in goal["obligations"]:
        if ob["id"] == "OB-LIGHT":
            ob["params"]["sun"] = {"azimuth_deg": 270.0, "elevation_deg": 15.0}  # a guessed sun
    prompts = tmp_path / "prompts.json"
    prompts.write_text(
        json.dumps({"slots": {"S1": {"clean_scene": scene_rel, "prompt": "A clean prompt."}}})
    )
    compiled = tmp_path / "compiled"
    (compiled / "S1").mkdir(parents=True)
    (compiled / "S1" / "goal.json").write_text(json.dumps(goal))
    with pytest.raises(PKG["AcceptanceError"], match="1 of 1"):
        PKG["build"](prompts, compiled, tmp_path / "pkg", tmp_path / "map.json", 1)
    assert not (tmp_path / "pkg").exists() and not (tmp_path / "map.json").exists()
    scene = json.loads((root / scene_rel).read_text())
    bound, _ = bind_track_r(GoalSpec.model_validate(goal), scene)
    (compiled / "S1" / "goal.json").write_text(bound.model_dump_json())
    assert PKG["build"](prompts, compiled, tmp_path / "pkg", tmp_path / "map.json", 1) == {
        "T-A01": "S1"
    }
    assert "bound from the reference scene" in (tmp_path / "pkg" / "README.md").read_text()


def test_the_build_refuses_a_clean_task_that_fails_its_own_obligations_in_motion(
    tmp_path: Path,
) -> None:
    """The manager's decision of 23 Oct: a mover that never meets the clean route fails OB-MOVE, so the package is
    refused; a slot whose ``pending_in_motion`` names that obligation is waived (and the map records it)."""
    import pytest

    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import bind_track_r

    root = repo_root()
    scene_rel = "catalogue/apartment_v1/reference/scene.json"
    goal = json.loads((root / "catalogue/apartment_v1/reference/goal.json").read_text())
    for ob in goal["obligations"]:
        if ob["id"] == "OB-MOVE":
            ob["subject_ids"] = [
                "cart_01",
                "door_store_leaf",
            ]  # the door stays about 1.5 m from the route
    bound, _ = bind_track_r(
        GoalSpec.model_validate(goal), json.loads((root / scene_rel).read_text())
    )
    compiled = tmp_path / "compiled"
    (compiled / "S1").mkdir(parents=True)
    (compiled / "S1" / "goal.json").write_text(bound.model_dump_json())
    entry = {"clean_scene": scene_rel, "prompt": "A clean prompt."}
    prompts = tmp_path / "prompts.json"
    prompts.write_text(json.dumps({"slots": {"S1": entry}}))
    with pytest.raises(PKG["AcceptanceError"], match="in motion"):
        PKG["build"](prompts, compiled, tmp_path / "pkg", tmp_path / "map.json", 1)
    entry["pending_in_motion"] = {"obligations": ["OB-MOVE"], "why": "a test"}
    prompts.write_text(json.dumps({"slots": {"S1": entry}}))
    PKG["build"](prompts, compiled, tmp_path / "pkg", tmp_path / "map.json", 1)
    waived = json.loads((tmp_path / "map.json").read_text())["acceptance_waived_in_motion"]
    assert list(waived) == ["S1"] and "door_store_leaf" in waived["S1"][0]
