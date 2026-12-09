"""ISARC 2027 site references: one hand-written reference per site task (task 8, Step 6).

The site reference of a task is the Stage 3.1 reference of its capability with the site shell in the
GoalSpec (the Unity builder dresses that shell over the base shell's geometry) and the slab drop the
cap-5 site truth pins.  The 3.1 references are unchanged, byte for byte.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import SHELL_BY_CAPABILITY, build_reference
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity

REPO = repo_root()
SITE_PATH = REPO / "benchmarks" / "isarc27" / "site.json"
DEV_PATH = REPO / "benchmarks" / "isarc27" / "site-dev.json"
REFERENCES_PATH = REPO / "benchmarks" / "isarc27" / "references" / "site.json"
STAGE31_REFERENCES = REPO / "benchmarks" / "stage31" / "references" / "C.json"
SITE_SHELL = {2: "site_laydown_v1", 5: "site_slab_v1", 8: "site_road_v1"}
REFERENCE_TASKS = ("i27-s2-w1", "i27-s5-w1", "i27-s8-w1")


def _site_tasks() -> list[Any]:
    # The nine counted tasks.  The WD development tasks pin non-canonical numbers (0.3 kg, a 25 m walk)
    # that the 3.1 factory does not realise; they need no reference (the model writes their scenes).
    return [spec.to_task() for spec in load_task_set(SITE_PATH, validate_truth=True).tasks]


def _stage31_scene(capability: int) -> dict[str, Any]:
    document = json.loads(STAGE31_REFERENCES.read_text(encoding="utf-8"))
    return next(r["scene"] for r in document["references"] if r["capability"] == capability)


def _runner_module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "stage31_reference_run_site", REPO / "scripts" / "stage31_reference_run.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# --- reference_factory -----------------------------------------------------------------------


@pytest.mark.parametrize("task", _site_tasks(), ids=lambda task: task.task_id)
def test_every_site_task_has_a_compile_faithful_reference_on_its_site_shell(task: Any) -> None:
    reference = build_reference(task)
    goal = GoalSpecV3.model_validate(reference["goal"])
    SceneSpecV3.model_validate(reference["scene"])
    assert goal.shell_id == SITE_SHELL[task.capability]
    fidelity = check_compile_fidelity(
        truth=task.truth, goal=reference["goal"], scene=reference["scene"]
    )
    assert fidelity.passed, fidelity.failures
    assert "shell" in reference["compile_fidelity_checked"]


@pytest.mark.parametrize("task_id", REFERENCE_TASKS)
def test_a_site_reference_scene_is_the_stage31_scene_apart_from_ids_and_the_slab_drop(
    task_id: str,
) -> None:
    task = next(t for t in _site_tasks() if t.task_id == task_id)
    site = deepcopy(build_reference(task)["scene"])
    stage31 = deepcopy(_stage31_scene(task.capability))
    for scene in (site, stage31):
        scene.pop("task_id")
        scene.pop("goal_sha256")
        scene.pop("scene_id", None)
    if task.capability == 5:
        # The only physical difference the site truth pins: a 3.5 m slab drop (3.1: a 15 m cliff).
        assert site["hazards"][0]["drop_m"] == 3.5
        site["hazards"][0]["drop_m"] = stage31["hazards"][0]["drop_m"]
    assert site == stage31


def test_the_truth_shell_wins_only_where_the_grammar_allows_it() -> None:
    task = next(t for t in _site_tasks() if t.task_id == "i27-s8-w1")
    truth = deepcopy(task.truth)
    for element in truth["required_elements"]:
        if element["element_id"] == "shell":
            element["value"] = "site_slab_v1"  # a cap-5 shell on a cap-8 task
    from dataclasses import replace

    with pytest.raises(ValueError, match="compile fidelity"):
        build_reference(replace(task, truth=truth))
    # A Stage 3.1 task keeps its base shell.
    for spec in load_task_set(REPO / "benchmarks" / "stage31" / "C.json").tasks:
        stage31 = spec.to_task()
        assert (
            build_reference(stage31)["goal"]["shell_id"] == SHELL_BY_CAPABILITY[stage31.capability]
        )


def test_the_stage31_reference_file_regenerates_byte_identical() -> None:
    from scripts.make_stage31_references import build_document

    rendered = json.dumps(build_document(), indent=2, sort_keys=True) + "\n"
    assert STAGE31_REFERENCES.read_text(encoding="utf-8") == rendered


# --- the committed site reference file -------------------------------------------------------


def test_the_committed_site_reference_file_matches_the_generator() -> None:
    from scripts.make_isarc27_site_references import build_document, render

    document = build_document()
    assert document["schema_version"] == "stage31-references/v1"
    assert document["set_id"] == "isarc27-site"
    assert [r["task_id"] for r in document["references"]] == list(REFERENCE_TASKS)
    assert [r["goal"]["shell_id"] for r in document["references"]] == [
        "site_laydown_v1",
        "site_slab_v1",
        "site_road_v1",
    ]
    assert REFERENCES_PATH.read_text(encoding="utf-8") == render(document)


def test_the_site_reference_generator_check_flags_a_stale_file(tmp_path: Path) -> None:
    from scripts.make_isarc27_site_references import main

    out = tmp_path / "site.json"
    with pytest.raises(SystemExit, match="stale or missing"):
        main(["--out", str(out), "--check"])
    assert main(["--out", str(out)]) == 0
    assert main(["--out", str(out), "--check"]) == 0
    out.write_text(out.read_text(encoding="utf-8").replace("site_road_v1", "street_v1"))
    with pytest.raises(SystemExit, match="stale or missing"):
        main(["--out", str(out), "--check"])
    assert main(["--out", str(REFERENCES_PATH), "--check"]) == 0


# --- the reference runner --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("task_id", "capability"),
    [("i27-s2-w1", 2), ("i27-s5-w1", 5), ("i27-s8-w3", 8), ("i27-s5-dev", 5), ("s31-c5", 5)],
)
def test_the_runner_finds_site_and_stage31_tasks(task_id: str, capability: int) -> None:
    runner = _runner_module()
    task = runner.find_task(task_id)
    assert task.task_id == task_id and task.capability == capability


def test_the_runner_still_refuses_an_unknown_task() -> None:
    runner = _runner_module()
    with pytest.raises(SystemExit, match="no public task"):
        runner.find_task("i27-s9-w1")


class _Stop(Exception):
    pass


def _executor_kwargs(monkeypatch: pytest.MonkeyPatch, argv: list[str]) -> dict[str, object]:
    runner = _runner_module()
    seen: dict[str, object] = {}

    def fake_executor(**kwargs: object) -> None:
        seen.update(kwargs)
        raise _Stop

    monkeypatch.setattr(runner, "UnityV3Executor", fake_executor)
    with pytest.raises(_Stop):
        runner.main(argv)
    return seen


def test_the_runner_does_not_capture_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _executor_kwargs(
        monkeypatch, ["--task-id", "s31-c1", "--seed", "11", "--out", str(tmp_path)]
    )
    # A Stage 3.1 caller's executor is exactly as before: no capture, no frames.
    assert "capture" not in seen and "demo_media_dir" not in seen


def test_the_runner_captures_frames_when_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media = tmp_path / "media"
    seen = _executor_kwargs(
        monkeypatch,
        [
            "--task-id",
            "i27-s5-w1",
            "--seed",
            "11",
            "--out",
            str(tmp_path / "raw"),
            "--capture-media",
            str(media),
        ],
    )
    assert seen["capture"] is True
    assert seen["demo_media_dir"] == media.resolve()
    # The executor scales its own job and suite timeouts when it asks for frames; the runner passes
    # the frozen watchdog values unchanged.
    from scenelab.stage31.infra_policy import InfraPolicy

    watchdog = InfraPolicy.load().watchdog
    assert seen["job_timeout_s"] == watchdog.effective_job_timeout_s
    assert seen["suite_timeout_s"] == watchdog.effective_suite_timeout_s


def test_the_capture_media_directory_must_be_absolute_or_resolvable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    seen = _executor_kwargs(
        monkeypatch,
        [
            "--task-id",
            "i27-s2-w1",
            "--seed",
            "11",
            "--out",
            str(tmp_path / "raw"),
            "--capture-media",
            "media",
        ],
    )
    media = seen["demo_media_dir"]
    assert isinstance(media, Path) and media.is_absolute()


def test_the_runner_validate_only_plans_the_site_references(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = _runner_module()
    argv = ["--seed", "11", "--out", str(tmp_path), "--validate-only"]
    for task_id in REFERENCE_TASKS:
        argv += ["--task-id", task_id]
    assert runner.main(argv) == 0
    plan = json.loads(capsys.readouterr().out)
    assert [row["task_id"] for row in plan["tasks"]] == list(REFERENCE_TASKS)
    assert not (tmp_path / "summary.json").exists()
