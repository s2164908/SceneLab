"""S3-B33: the apartment validation table (``scripts/stage3_apartment_validation.py``) on synthetic episodes whose verdicts are known.

A fake repository root holds the fixtures' manifest and the reference files (E1's canonical development scene, goal and catalogue stand in for the draft apartment), and run directories hold, per seed, a
kinematic episode: a robot that arrives (the clean reference) or one that never leaves its spawn (the seeded root). The table must call the second detected on every seed by the detecting gates, the first clean, count recall and
false positives per gate, report identical replays, build the control bands, and mark a defect whose detecting metric needs the probe streams as not evaluated rather than passed. The plan is checked against the committed fixtures.
"""

from __future__ import annotations

import csv
import hashlib
import json
import runpy
import shutil
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.telemetry import COLUMNS, Telemetry
from scenelab.verify_v2.traces import write_trace
from tests.contracts_v2.conftest import CATALOGUE_OF
from tests.verify_v2.test_shadows import _look_at, _perspective
from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "stage3_apartment_validation.py"
SEEDS = (11, 22, 33)
GOAL = GoalSpec.model_validate_json(
    (REPO / "fixtures" / "v2" / "goals" / "apartment_canonical.json").read_bytes()
)


def _capture(capture: Path, goal: GoalSpec) -> None:
    """A capture that H.required_views (DEC-57) passes: every required view at t = 0, 10 and 20 s looks down at the goal
    region; a fixed camera's mask is all floor, the chase rig's all robot."""
    g = goal.robot_obligation().params.goal_region
    cx, cz = (g.min_x + g.max_x) / 2, (g.min_z + g.max_z) / 2
    view = _look_at(np.array([cx, 4.0, cz - 2.0]), np.array([cx, 0.0, cz]))
    proj = _perspective(40.0, 320 / 180)
    (capture / "canonical").mkdir(parents=True)
    samples = []
    for camera in goal.required_views:
        label = MASK_LABELS["robot" if camera == "chase" else "floor"]
        for t in (0, 10, 20):
            stem = f"canonical/{camera}_t{t:02d}"
            Image.fromarray(np.full((180, 320), label, np.uint8), mode="L").save(
                capture / f"{stem}_mask.png"
            )
            (capture / f"{stem}.png").write_bytes(b"png")
            samples.append(
                {
                    "kind": "canonical",
                    "camera": camera,
                    "step": t * 50,
                    "t": float(t),
                    "file": f"{stem}.png",
                    "mask": f"{stem}_mask.png",
                    "exposure_ev": 0.0,
                    "width": 320,
                    "height": 180,
                    "world_to_camera": view.flatten().tolist(),
                    "projection": proj.flatten().tolist(),
                }
            )
    (capture / "frames.json").write_text(
        json.dumps({"samples": samples, "mask_labels": MASK_LABELS, "problems": []}),
        encoding="utf-8",
    )


def _write_csv(tel: Telemetry, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in tel.rows:
            writer.writerow(["" if row.get(c) is None else row[c] for c in COLUMNS])


def _episode(run: Path, seed: int, spec: SceneSpec, catalogue: Catalogue, stuck: bool) -> None:
    episode = run / f"seed_{seed}" / "first_in_session"
    (episode / "telemetry").mkdir(parents=True)
    write_trace(kinematic_trace(spec, catalogue), episode / "trace")
    tel = kinematic_telemetry(spec, catalogue)
    if stuck:  # the robot never leaves its spawn: it does not arrive and it is stuck
        for row in tel.rows:
            for column in ("robot_x", "robot_z"):
                row[column] = tel.rows[0][column]
            row["speed_m_s"] = 0.0
    _write_csv(tel, episode / "telemetry" / f"{sorted(spec.robots)[0]}.csv")
    (episode / "episode_receipt.json").write_text(
        json.dumps({"problems": [], "wall_seconds": 2.0}), encoding="utf-8"
    )
    _capture(episode / "capture", GOAL)


def _summary(
    run: Path, spec_file_sha256: str | None = None, episode_inputs: str | None = None
) -> None:
    run.joinpath("summary.json").write_text(
        json.dumps(
            {
                **({"episode_inputs": {"form": episode_inputs}} if episode_inputs else {}),
                "spec_file_sha256": spec_file_sha256,
                "spec_sha256": "a" * 64,
                "template_sha256": "b" * 64,
                "build_success": True,
                "editmode": {
                    "passed": True,
                    "executed": 5,
                    "total": 5,
                    "failed": [],
                    "missing": [],
                },
                "playmode_seeds": {str(s): {"suite": {"passed": True}} for s in SEEDS},
            }
        ),
        encoding="utf-8",
    )


def _fake_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    reference = root / "catalogue" / "apartment_v1" / "reference"
    reference.mkdir(parents=True)
    shutil.copy(
        REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json", reference / "scene.json"
    )
    shutil.copy(
        REPO / "fixtures" / "v2" / "goals" / "apartment_canonical.json", reference / "goal.json"
    )
    shutil.copy(
        REPO / "fixtures" / "v2" / "catalogues" / f"{CATALOGUE_OF['apartment']}.json",
        root / "catalogue" / "apartment_v1" / "catalogue.json",
    )
    for name in ("humanoid", "chair_route"):  # the references of the Unity-side faults
        variant = root / "fixtures" / "v2" / "apartment_v1" / "variants" / name
        variant.mkdir(parents=True)
        shutil.copy(reference / "scene.json", variant / "scene.json")
        shutil.copy(reference / "goal.json", variant / "goal.json")
    defects = root / "fixtures" / "v2" / "apartment_v1" / "defects"
    fixtures = {}
    for task_id, defect, gates, probes in (
        ("apt-x", "D6", ["H.dyn_stuck", "H.dyn_arrival"], False),
        ("apt-lit", "D3", [], True),
    ):
        (defects / task_id).mkdir(parents=True)
        seeded = json.loads((reference / "scene.json").read_text(encoding="utf-8"))
        seeded["robots"][sorted(seeded["robots"])[0]]["max_speed_m_s"] = (
            0.9  # a seeded root differs from the reference
        )
        (defects / task_id / "seeded_root.json").write_text(json.dumps(seeded), encoding="utf-8")
        shutil.copy(reference / "scene.json", defects / task_id / "control.json")
        fixtures[task_id] = {
            "reference": "reference",
            "defect_id": defect,
            "lint_class": "LINT-geom",
            "lintability": "ok",
            "pointer": "/x",
            "detecting_gates": gates,
            "needs_probe_streams": probes,
            "held_out": False,
        }
    (defects / "manifest.json").write_text(json.dumps({"fixtures": fixtures}), encoding="utf-8")
    return root


def test_the_plan_lists_the_reference_and_every_seeded_root_of_the_committed_fixtures() -> None:
    module = runpy.run_path(str(SCRIPT))
    runs = module["plan"](REPO)
    ids = [r["run_id"] for r in runs]
    assert ids[0] == "ref" and len(ids) == len(set(ids))
    manifest = json.loads(
        (REPO / "fixtures" / "v2" / "apartment_v1" / "defects" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    for task_id in manifest["fixtures"]:
        assert f"{task_id}-seeded" in ids, task_id
    for r in runs:  # the goal is the reference's, or the variant's own
        variant = r["run_id"].removeprefix("var-") if r["run_id"].startswith("var-") else None
        if variant is None and r["task_id"]:
            side = {t["task_id"]: t["reference"] for t in module["UNITY_SIDE"]}
            variant = side.get(r["task_id"]) or manifest["fixtures"][r["task_id"]]["reference"]
        expected = (
            "catalogue/apartment_v1/reference/goal.json"
            if variant in (None, "reference")
            else f"fixtures/v2/apartment_v1/variants/{variant}/goal.json"
        )
        assert r["goal"] == expected, r["run_id"]
    assert {r["run_id"] for r in runs if r["held_out"]} == {"validation-d12b-apt-seeded"}


def test_the_table_calls_a_stuck_robot_detected_on_every_seed_and_a_clean_control_clean(
    tmp_path: Path,
) -> None:
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    for run_id, stuck in (("ref", False), ("apt-x-seeded", True), ("apt-lit-seeded", False)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    result = module["table"](root, [runs], 0.0)
    by_task = {row["task_id"]: row for row in result["validation"]}
    x = by_task["apt-x"]
    assert (
        x["status"] == "run" and x["seeded"]["detected_on_seeds"] == 3 and x["seeded"]["seeds"] == 3
    )
    assert x["evaluation"] == "recall 3 of 3 seeds"
    assert x["control"]["run"] == "ref" and x["control"]["clean_on_seeds"] == 3
    cell = result["gate_matrix"]["H.dyn_arrival"]
    assert cell == {"defect_runs": 3, "detected": 3, "control_runs": 3, "false_positives": 0}
    lit = by_task["apt-lit"]
    assert lit["evaluation"].startswith(
        "not evaluated"
    )  # the detecting metric needs the probe streams (S3-B30)
    replays = result["fixtures"]["ref"]["replays"]
    (robot,) = replays
    assert replays[robot]["identical"] is True and replays[robot]["first_divergent_step"] is None
    states = replays[robot]["first_step_states"]
    assert (
        states["distinct"] == 1
        and states["launches"] == 3
        and set(states["robot_z_row0"]) == {"11", "22", "33"}
    )
    markdown = module["determinism_markdown"](result)
    assert "| `ref` |" in markdown and "1 state: " in markdown
    assert result["fixtures"]["ref"]["per_seed"]["11"]["hard_failures"] == []
    assert result["control_bands"] and result["seeds"] == [11, 22, 33]
    assert result["not_run"] == ["unity-d5", "unity-d8"]  # the Unity-side faults have not been run


def test_a_missing_run_is_reported_not_run_and_a_replay_that_differs_gives_its_first_divergent_step(
    tmp_path: Path,
) -> None:
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    run = runs / "ref"
    run.mkdir(parents=True)
    _summary(run)
    for seed in SEEDS:
        _episode(run, seed, spec, catalogue, False)
    csv_path = next((run / "seed_22" / "first_in_session" / "telemetry").glob("*.csv"))
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    column = header.index("robot_x")
    row = lines[60].split(",")  # row 60 of the file is step 59 of the table
    row[column] = str(float(row[column]) + 0.01)
    lines[60] = ",".join(row)
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = module["table"](root, [runs], 0.0)
    assert sorted(result["not_run"]) == ["apt-lit", "apt-x", "unity-d5", "unity-d8"]
    (robot,) = result["fixtures"]["ref"]["replays"]
    replay = result["fixtures"]["ref"]["replays"][robot]
    assert replay["identical"] is False and replay["first_divergent_step"] == 59
    assert replay["largest_deviation"]["robot_x"] == 0.01


def _feet_file(run: Path, seed: int, slide: bool) -> None:
    """A feet side file in the layout ValidationHooks.cs writes: a planted gait (no skating) or one that slides while low (skating in about 60 percent of the steps)."""
    folder = run / f"seed_{seed}" / "validation_feet"
    folder.mkdir(parents=True)
    lines = ["step,t,speed_m_s,toe_l_x,toe_l_y,toe_l_z,toe_r_x,toe_r_y,toe_r_z,floor_l_y,floor_r_y"]
    x = 0.0
    for i in range(320):
        phase = i % 32
        if phase < 20:
            x += 0.02 if slide else 0.0
            y = 0.01
        elif phase == 20:
            y = 0.12
        elif phase < 31:
            x += 0.05
            y = 0.12
        else:
            y = 0.01
        lines.append(f"{i},{i * 0.02:.6f},1.0,{x},{y},0,{x},{y},0,0,0")
    (folder / "hum_0.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_a_unity_side_fault_is_judged_by_dm4a_from_the_feet_files_and_the_row_says_it_is_not_a_registry_gate(
    tmp_path: Path,
) -> None:
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    for run_id, slide in (("var-humanoid", False), ("unity-d8-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, False)
            _feet_file(run, seed, slide)
    plan = {r["run_id"]: r for r in module["plan"](root)}
    assert plan["unity-d8-seeded"]["injection"] == "d8"
    assert (
        plan["unity-d8-seeded"]["spec"] == plan["var-humanoid"]["spec"]
    )  # the same spec: the fault is not in it
    result = module["table"](root, [runs], 0.0)
    (row,) = [r for r in result["validation"] if r["task_id"] == "unity-d8"]
    assert row["status"] == "run" and row["detecting_gates"] == []
    assert "NOT a registry gate" in row["evaluated_by"]
    assert row["detected_on_seeds"] == 3 and row["seeds"] == 3
    assert row["separated_on_seeds"] == 3 and row["control_over_the_plans_limit"] is False
    per_seed = row["dm4a_per_seed"]["11"]["steady"]
    assert per_seed["control"] == [0.0] and 0.55 < per_seed["seeded"][0] < 0.70
    assert (
        row["detected_on_seeds"] == 3
    )  # the adopted reading (the resting height over the steady steps)
    assert row["detected_on_seeds_rest_over_episode"] == 3  # the whole-walk reading agrees here
    assert row["control"]["run"] == "var-humanoid"
    comparison = row["registry_gate_vs_script"]
    assert comparison["gate_id"] == "H.dyn_foot_skating"
    one = comparison["per_seed"]["11"]
    assert one["gate"] == {
        "seeded": None,
        "control": None,
    }  # the synthetic telemetry has no toe columns
    assert one["script"]["control"] == 0.0 and 0.55 < one["script"]["seeded"] < 0.70
    assert result["fixtures"]["unity-d8-seeded"]["injection"] == "d8"


def test_a_unity_side_fault_with_registry_gates_is_judged_by_them_and_feeds_the_gate_matrix(
    tmp_path: Path,
) -> None:
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    for run_id, stuck in (("var-chair_route", False), ("unity-d5-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    plan = {r["run_id"]: r for r in module["plan"](root)}
    assert plan["unity-d5-seeded"]["injection"] == "d5:armchair_01"
    result = module["table"](root, [runs], 0.0)
    (row,) = [r for r in result["validation"] if r["task_id"] == "unity-d5"]
    assert row["detecting_gates"] == ["H.dyn_blocked_at_start", "H.dyn_stuck", "H.dyn_arrival"]
    assert row["evaluation"] == "recall 3 of 3 seeds" and row["control"]["clean_on_seeds"] == 3
    assert (
        result["gate_matrix"]["H.dyn_stuck"]["detected"] == 3
    )  # the Unity-side fault counts in the matrix
    # its clean control is banded like a spec-side row's, and both runs say which inputs they used
    assert row["control"]["episode_inputs"] == "none" and row["seeded"]["episode_inputs"] == "none"
    assert row["control_bands"]["H.dyn_arrival"]["samples"] == 3


def test_runs_of_an_earlier_fixture_version_are_listed_with_their_failing_gates_and_the_documented_cause(
    tmp_path: Path,
) -> None:
    """The table judges the current version only; every other run stays visible (the manager's request, 20 Oct): its fixture, revision, failing gates and cause, and an unknown version as undocumented."""
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    seeded = root / "fixtures" / "v2" / "apartment_v1" / "defects" / "apt-x" / "seeded_root.json"
    current = hashlib.sha256(seeded.read_bytes()).hexdigest()
    old = "1" * 64
    (root / "fixtures" / "v2" / "apartment_v1" / "revisions.json").write_text(
        json.dumps(
            {
                "fixtures": {
                    "apt-x-seeded": {
                        "spec": "fixtures/v2/apartment_v1/defects/apt-x/seeded_root.json",
                        "revisions": [
                            {
                                "n": 1,
                                "commit": "abc1234",
                                "spec_file_sha256": old,
                                "why_revised": "the goal was off the floor",
                            },
                            {
                                "n": 2,
                                "commit": "def5678",
                                "spec_file_sha256": current,
                                "why_revised": None,
                            },
                        ],
                    }
                },
                "aside_runs": [
                    {
                        "dir": "apt-x-seeded.flake",
                        "run_id": "apt-x-seeded",
                        "fixture_revision": 2,
                        "kind": "launch_failure",
                        "cause": "the editor build died",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    runs = tmp_path / "runs"
    for name, sha, stuck in (
        ("ref", None, False),
        ("apt-x-seeded", current, True),  # the run of the current version: in the table
        ("apt-lit-seeded", None, False),
    ):
        run = runs / name
        run.mkdir(parents=True)
        _summary(run, sha)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    earlier = tmp_path / "earlier"
    older = earlier / "apt-x-seeded"
    older.mkdir(parents=True)
    _summary(older, old)
    for seed in SEEDS:
        (older / f"seed_{seed}").mkdir()
        (older / f"seed_{seed}" / "episode_check.json").write_text(
            json.dumps(
                {
                    "gates": {
                        "H.dyn_blocked_at_start": {"passed": False},
                        "H.dyn_stuck": {"passed": True},
                    }
                }
            ),
            encoding="utf-8",
        )
    unknown = earlier / "apt-lit-seeded"
    unknown.mkdir()
    _summary(unknown, "2" * 64)
    flake = earlier / "apt-x-seeded.flake"
    flake.mkdir()
    _summary(flake, current)
    result = module["table"](root, [runs, earlier], 0.0)
    by_dir = {a["dir"]: a for a in result["set_aside_runs"]}
    assert set(by_dir) == {"apt-x-seeded", "apt-lit-seeded", "apt-x-seeded.flake"}
    older_row = by_dir["apt-x-seeded"]
    assert older_row["kind"] == "older_fixture_revision" and older_row["documented"] is True
    assert (older_row["fixture_revision"], older_row["fixture_revisions"]) == (1, 2)
    assert older_row["cause"] == "the goal was off the floor"
    assert older_row["failing_gates_per_seed"]["11"] == ["H.dyn_blocked_at_start"]
    assert by_dir["apt-x-seeded.flake"]["kind"] == "launch_failure"
    assert by_dir["apt-x-seeded.flake"]["failing_gates_per_seed"]["11"] is None
    assert by_dir["apt-lit-seeded"]["documented"] is False  # a version the registry does not know
    assert result["undocumented_set_aside_runs"] == ["earlier/apt-lit-seeded"]
    assert result["fixture_revisions"]["apt-x-seeded"] == 2
    # the current version of the seeded root is the one the table judges; the fixtures without a registry entry are reported
    assert result["fixtures"]["apt-x-seeded"]["per_seed"]["11"]["failing_gates"]
    assert "apt-lit-seeded" in result["undocumented_fixture_revisions"]
    (row,) = [r for r in result["validation"] if r["task_id"] == "apt-x"]
    assert row["fixture_revisions"] == {"apt-x-seeded": 2, "ref": 0}
    markdown = module["appendix_markdown"](result)
    assert "the goal was off the floor" in markdown and "UNDOCUMENTED" in markdown


def test_a_spec_with_a_humanoid_is_run_with_the_staged_a02_and_one_without_is_not() -> None:
    module = runpy.run_path(str(SCRIPT))
    staging = module["staging_arguments"]
    humanoid = REPO / "fixtures" / "v2" / "apartment_v1" / "variants" / "humanoid" / "scene.json"
    jackal = REPO / "catalogue" / "apartment_v1" / "reference" / "scene.json"
    arguments = staging(humanoid)
    assert arguments[0] == "--stage" and arguments[1].endswith("=Assets/SceneLabV2/Catalogue/A02")
    assert arguments[2] == "--stage-hashes" and arguments[3].endswith(".hashes.json")
    assert staging(jackal) == []


def test_a_control_is_clean_when_no_hard_gate_fails_and_a_soft_failure_is_listed_not_counted() -> (
    None
):
    """The clean humanoid control fails the soft H.dyn_foot_skating (tolerance set at the burn-in, DEC-42): that must not make it an unclean control, nor a sample of the control bands."""
    module = runpy.run_path(str(SCRIPT))
    clean = module["is_clean_seed"]
    assert clean({"error": None, "hard_failures": [], "failing_gates": ["H.dyn_foot_skating"]})
    assert not clean(
        {"error": None, "hard_failures": ["H.dyn_stuck"], "failing_gates": ["H.dyn_stuck"]}
    )
    assert not clean(
        {"error": "no first_in_session episode", "hard_failures": None, "failing_gates": []}
    )
    assert clean(
        {"error": None, "hard_failures": None, "failing_gates": []}
    )  # no hard list: the failing gates decide
    assert not clean({"error": None, "hard_failures": None, "failing_gates": ["H.dyn_arrival"]})


def test_run_passes_the_whole_episode_inputs_to_the_suite_only_when_asked(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """``run --episode-inputs v2`` gives each seed the whole EpisodeInputsV2 (05 section 13's perturbations); the default runs nominal
    episodes (the switch of the default is a G1c decision)."""
    module = runpy.run_path(str(SCRIPT))
    commands: list[list[str]] = []

    def fake_run(command: list[str], **_: Any) -> Any:
        commands.append(command)
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr("subprocess.run", fake_run)
    item = {
        "run_id": "ref",
        "spec": "catalogue/apartment_v1/reference/scene.json",
        "goal": "g",
        "catalogue": "c",
    }
    module["run_one"](REPO, item, tmp_path / "a", 60.0)
    module["run_one"](REPO, item, tmp_path / "b", 60.0, "v2")
    assert "--episode-inputs" not in commands[0]
    v2 = commands[1]
    assert (
        v2[v2.index("--episode-inputs") + 1] == "v2" and v2[v2.index("--seeds") + 1] == "11,22,33"
    )


def test_a_perturbed_run_records_its_inputs_reports_determinism_not_applicable_and_bands_its_control(
    tmp_path: Path,
) -> None:
    """With the whole EpisodeInputsV2 the three seeds are perturbed episodes, not replays: the table says which inputs each run used, its
    determinism is not applicable (never "NO"; the in-session replay test is the evidence), and each task's clean control gives the raw
    min and max of its detecting gates over the seeds (the band [min - tau, max + tau], tau at the burn-in)."""
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    for run_id, stuck in (("ref", False), ("apt-x-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run, episode_inputs="v2")
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    # the seeds differ (as perturbed episodes do): a nominal reading would call the replays "NO"
    csv_path = next((runs / "ref" / "seed_22" / "first_in_session" / "telemetry").glob("*.csv"))
    lines = csv_path.read_text(encoding="utf-8").splitlines()
    column = lines[0].split(",").index("robot_x")
    row = lines[1].split(",")
    row[column] = str(float(row[column]) + 0.03)
    lines[1] = ",".join(row)
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = module["table"](root, [runs], 0.0)
    ref = result["fixtures"]["ref"]
    assert ref["episode_inputs"] == "v2" and result["episode_inputs"]["v2"] == [
        "apt-x-seeded",
        "ref",
    ]
    (replay,) = ref["replays"].values()
    assert replay["applicable"] is False and "Episode_ReplaysAreIdentical" in replay["reason"]
    markdown = module["determinism_markdown"](result)
    assert "| `ref` |" in markdown and "not applicable (perturbed seeds)" in markdown
    assert "| NO |" not in markdown
    x = next(r for r in result["validation"] if r["task_id"] == "apt-x")
    assert x["seeded"]["detected_on_seeds"] == 3 and x["control"]["clean_on_seeds"] == 3
    assert x["control"]["episode_inputs"] == "v2" and x["seeded"]["episode_inputs"] == "v2"
    band = x["control_bands"]["H.dyn_arrival"]
    assert (
        band["samples"] == 3
        and band["min"] <= band["max"]
        and band["band"] == [band["min"], band["max"]]
    )
    # a nominal run (no record of its inputs) reads "none", and keeps its replay comparison
    _summary(runs / "ref")
    nominal = module["table"](root, [runs], 0.0)["fixtures"]["ref"]
    assert nominal["episode_inputs"] == "none"
    (replay,) = nominal["replays"].values()
    assert replay["identical"] is False and replay["first_divergent_step"] == 0


def test_a_reserve_is_labelled_by_its_reserve_id_and_a_built_row_replaces_its_not_built_entry(
    tmp_path: Path,
) -> None:
    """A reserve (05 section 9.5) rides on the library entry whose mechanism it is: its row keeps that defect id and says which reserve it
    is, and the results table names the reserve. A task the not-built list names is listed once, from the manifest, once it is built."""
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    path = root / "fixtures" / "v2" / "apartment_v1" / "defects" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["fixtures"]["apt-x"]["reserve"] = "RR9"
    built = module["NOT_BUILT"][0]["task_id"]
    manifest["fixtures"][built] = dict(manifest["fixtures"]["apt-x"], reserve=None)
    shutil.copytree(
        root / "fixtures" / "v2" / "apartment_v1" / "defects" / "apt-x",
        root / "fixtures" / "v2" / "apartment_v1" / "defects" / built,
    )
    path.write_text(json.dumps(manifest), encoding="utf-8")
    runs = tmp_path / "runs"
    runs.mkdir()
    result = module["table"](root, [runs], 0.0)
    x = next(r for r in result["validation"] if r["task_id"] == "apt-x")
    assert x["reserve"] == "RR9" and x["defect_id"] == "D6"
    assert "| RR9 (D6's mechanism) | `apt-x` |" in module["results_markdown"](result)
    rows = [r for r in result["validation"] if r["task_id"] == built]
    assert len(rows) == 1 and rows[0]["status"] == "not run" and "reserve" not in rows[0]


def test_a_seeded_root_whose_premise_is_not_met_says_so_and_leaves_the_gates_recall_alone(
    tmp_path: Path,
) -> None:
    """A seeded root that did not produce the failure the plan expects (RR6: the Jackal out-climbs its friction) is reported with its premise,
    and its seeds count in no gate's recall; its clean control still counts in the false positives."""
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    path = root / "fixtures" / "v2" / "apartment_v1" / "defects" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["fixtures"]["apt-x"]["premise_not_met"] = "the robot out-climbs its friction"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    runs = tmp_path / "runs"
    for run_id in ("ref", "apt-x-seeded"):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, False)  # the seeded root fails nothing
    result = module["table"](root, [runs], 0.0)
    x = next(r for r in result["validation"] if r["task_id"] == "apt-x")
    assert x["premise_not_met"] == "the robot out-climbs its friction"
    assert x["evaluation"].startswith(
        "premise not met: the robot out-climbs its friction; recall 0 of 3 seeds"
    )
    cell = result["gate_matrix"]["H.dyn_stuck"]
    assert cell["defect_runs"] == 0 and cell["control_runs"] == 3 and cell["false_positives"] == 0


def test_a_blocked_row_is_kept_as_evidence_and_counts_in_no_gate(tmp_path: Path) -> None:
    """A row whose host cannot give a clean control (the humanoid yard rows, 22 Oct) is reported as blocked and not validated; neither its
    seeded runs nor its control count in the gate matrix. The yard's not-built rows quote the same reason as the yard's task list."""
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    path = root / "fixtures" / "v2" / "apartment_v1" / "defects" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["fixtures"]["apt-x"]["blocked"] = "the host's control fails the feet gates"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    runs = tmp_path / "runs"
    for run_id, stuck in (("ref", False), ("apt-x-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    result = module["table"](root, [runs], 0.0)
    x = next(r for r in result["validation"] if r["task_id"] == "apt-x")
    assert x["blocked"] == "the host's control fails the feet gates"
    assert x["evaluation"].startswith(
        "blocked, not validated: the host's control fails the feet gates; recall 3 of 3 seeds"
    )
    assert "H.dyn_stuck" not in result["gate_matrix"]
    yard = runpy.run_path(str(REPO / "scripts" / "stage3_yard_defects.py"))
    assert yard["HUMANOID_HOST_BLOCKED"] == module["HUMANOID_YARD_BLOCKED"]
    assert (
        next(t for t in yard["TASKS"] if t["task_id"] == "yard-rr7")["blocked"]
        == yard["HUMANOID_HOST_BLOCKED"]
    )


def test_the_results_table_notes_that_arrival_detects_d10b_until_dm6_exists() -> None:
    """The manager's decision of 23 Oct: DM3 stuck reads instantaneous speed, so a spinning Jackal is caught by
    arrival; the table says so beneath its rows (and only when D10b is in it)."""
    module = runpy.run_path(str(SCRIPT))
    row = {
        "defect_id": "D10b",
        "task_id": "apt-d10b",
        "status": "run",
        "evaluation": "recall 3 of 3 seeds",
        "detecting_gates": ["H.dyn_blocked_at_start", "H.dyn_stuck", "H.dyn_arrival"],
        "detecting_metric": "DM3",
    }
    text = module["results_markdown"]({"validation": [row]})
    assert "Notes on detection:" in text and "detected by H.dyn_arrival, not H.dyn_stuck" in text
    assert "until DM6" in text and "dm3-stuck-offline-r1" in text
    other = module["results_markdown"](
        {"validation": [dict(row, defect_id="D6", task_id="apt-d6")]}
    )
    assert "Notes on detection" not in other


def test_cal4_is_read_from_the_canonical_exposure_medians_and_never_counted_as_passed() -> None:
    """H.exposure_window has no window until G2a/G2b: CAL4's row reports, per required view, how far the seeded
    canonical medians sit from the control's median against the control's own spread (05 section 11.3's proposal)."""
    module = runpy.run_path(str(SCRIPT))

    def frames(scale: float) -> dict[str, list[dict[str, Any]]]:
        return {
            str(seed): [
                {
                    "camera": "room_fixed",
                    "t": t,
                    "floor_median_luminance": scale * base * (1 + 0.01 * i),
                }
                for t, base in ((0.0, 0.12), (10.0, 0.09))
            ]
            for i, seed in enumerate(SEEDS)
        }

    control = frames(1.0)
    shifted = module["exposure_separation"](frames(2**3.5), control)
    view = shifted["views"]["room_fixed"]
    assert shifted["separates_on_every_view"] and view["separates"]
    assert view["control_max_abs_ev"] < 0.5 < 3.0 < view["seeded_min_abs_ev"]
    same = module["exposure_separation"](frames(1.0), control)
    assert not same["separates_on_every_view"]
    missing = module["exposure_separation"](frames(2.0), {"11": []})
    assert missing["views"]["room_fixed"]["measured"] is False
    assert not missing["separates_on_every_view"]


def test_a_soft_unity_side_fault_on_the_reference_is_recorded_not_counted_and_a_deferred_fixture_says_why(
    tmp_path: Path,
) -> None:
    """The manager's plan of 25 Oct: the yard's D1 and D17 inject on the reference itself (the control is ``ref``)
    and their DM1 gates stay soft until promoted, so the row records their values and counts in no gate; a built
    fixture whose row waits on a decision (the apartment's D16, operator item 4) reports why, not "not run"."""
    module = runpy.run_path(str(SCRIPT))
    module["UNITY_SIDE"].append(
        {
            "task_id": "unity-soft",
            "defect_id": "D1",
            "reference": "reference",
            "injection": "d1",
            "detecting_metric": "DM1a",
            "detecting_gates": ["H.dyn_stuck"],
            "soft_until_promoted": True,
            "what": "a soft fault on the reference",
        }
    )
    module["DEFERRED"]["apt-lit"] = "not run: waits on a decision"
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    plan = {r["run_id"]: r for r in module["plan"](root)}
    assert "var-reference" not in plan
    assert plan["unity-soft-seeded"]["spec"] == plan["ref"]["spec"]
    runs = tmp_path / "runs"
    for run_id, stuck in (("ref", False), ("unity-soft-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    result = module["table"](root, [runs], 0.0)
    by_task = {r["task_id"]: r for r in result["validation"]}
    row = by_task["unity-soft"]
    assert row["control"]["run"] == "ref" and row["control"]["clean_on_seeds"] == 3
    assert row["evaluation"].startswith("not evaluated: DM1a is soft")
    assert set(row["detecting_values_per_seed"]) == {"seeded", "control"}
    assert "H.dyn_stuck" not in result["gate_matrix"]
    assert by_task["apt-lit"]["status"] == "deferred"
    assert by_task["apt-lit"]["evaluation"] == "not run: waits on a decision"
    assert "apt-lit" not in result["not_run"]


def test_a_seed_without_its_capture_fails_the_required_view_gate(tmp_path: Path) -> None:
    # DEC-57: H.required_views is a hard gate on the canonical masks, so an episode with no capture fails it
    module = runpy.run_path(str(SCRIPT))
    root = _fake_root(tmp_path)
    spec = SceneSpec.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "reference" / "scene.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (root / "catalogue" / "apartment_v1" / "catalogue.json").read_bytes()
    )
    runs = tmp_path / "runs"
    for run_id, stuck in (("var-chair_route", False), ("unity-d5-seeded", True)):
        run = runs / run_id
        run.mkdir(parents=True)
        _summary(run)
        for seed in SEEDS:
            _episode(run, seed, spec, catalogue, stuck)
    shutil.rmtree(runs / "var-chair_route" / "seed_22" / "first_in_session" / "capture")
    result = module["table"](root, [runs], 0.0)
    (row,) = [r for r in result["validation"] if r["task_id"] == "unity-d5"]
    assert row["control"]["clean_on_seeds"] == 2
    check = json.loads((runs / "var-chair_route" / "seed_22" / "episode_check.json").read_text())
    assert "H.required_views" in check["hard_failures"]
    assert check["required_views"]["reasons"] == ["no capture/frames.json"]
