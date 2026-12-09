"""Compile-fidelity recompute (site-compile-fidelity-recompute/v1) on a tiny synthetic run dir."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from tests.stage31.test_isarc27_fidelity_sidecar import (
    BAD_SCENE,
    GOOD_SCENE,
    _goal,
    _run,
    _task_set_document,
    _write,
)

REPO = repo_root()


def _module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "isarc27_fidelity_recompute", REPO / "scripts" / "isarc27_fidelity_recompute.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def tasks(tmp_path: Path) -> Path:
    path = tmp_path / "tasks.json"
    _write(path, _task_set_document())
    return path


def _main(out: Path, tasks: Path, write: Path, *cells: str) -> int:
    argv = ["--out", str(out), "--tasks", str(tasks), "--write", str(write)]
    for cell in cells:
        argv += ["--cell", cell]
    return int(_module().main(argv))


def test_errored_executions_are_checked_and_listed(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    goal = _goal()
    _run(out, tasks, "ok", [("execution-0", GOOD_SCENE, True, None)], goal=goal)
    _run(
        out,
        tasks,
        "broken",
        [
            ("execution-0", BAD_SCENE, False, "build failed"),
            ("execution-1", GOOD_SCENE, False, "build failed"),
        ],
        goal=goal,
        run_id="the-record-run-id",
        record_fields={"goal_sha256": "digest-stored-by-the-pipeline"},
    )
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "broken") == 0
    document = json.loads(write.read_text(encoding="utf-8"))
    assert document["schema"] == "site-compile-fidelity-recompute/v1"
    rows = [
        (
            e["cell"],
            e["run_id"],
            e["execution_index"],
            e["goal_sha256"],
            e["verification_error"],
            e["recomputed"],
        )
        for e in document["executions"]
    ]
    assert rows == [
        (
            "broken",
            "the-record-run-id",
            0,
            hash_json(goal),
            "build failed",
            {"passed": False, "failures": ["shell", "slab_drop"]},
        ),
        (
            "broken",
            "the-record-run-id",
            1,
            hash_json(goal),
            "build failed",
            {"passed": True, "failures": []},
        ),
    ]
    assert [e["record_goal_sha256"] for e in document["executions"]] == [
        "digest-stored-by-the-pipeline"
    ] * 2
    assert document["summary"] == {
        "executions": 2,
        "passed": 1,
        "failed": 1,
        "failures_by_set": {"shell+slab_drop": 1},
    }
    provenance = document["provenance"]
    assert len(provenance["git_head"]) == 40
    assert provenance["command"][-2:] == ["--cell", "broken"]
    assert provenance["tasks"][0]["path"] == str(tasks)
    assert provenance["frozen_task_set_sha256"] == hash_json(
        [provenance["tasks"][0]["task_set_sha256"]]
    )
    assert [t["task_id"] for t in provenance["truth_source"]] == ["i27-s5-dev"]


def test_unknown_cell_exits_1_and_writes_nothing(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "ok", [("execution-0", GOOD_SCENE, True, None)])
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "missing") == 1
    assert "no final verdict row for cell 'missing'" in capsys.readouterr().err
    assert not write.exists()


def test_disagreement_without_error_exits_1(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "lies", [("execution-0", BAD_SCENE, True, None)])
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "lies") == 1
    assert "disagrees" in capsys.readouterr().err
    assert not write.exists()


def test_written_once(tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "ok", [("execution-0", GOOD_SCENE, True, None)])
    write = tmp_path / "recompute.json"
    write.write_text("{}\n", encoding="utf-8")
    assert _main(out, tasks, write, "ok") == 1
    assert "refusing to overwrite" in capsys.readouterr().err


def test_job_truth_mismatch_exits_1(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(
        out,
        tasks,
        "other",
        [("execution-0", GOOD_SCENE, False, "build failed")],
        job_truth_sha256="0" * 64,
    )
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "other") == 1
    assert "differs from the task set's truth" in capsys.readouterr().err
    assert not write.exists()


def test_missing_job_exits_1(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "nojob", [("execution-0", None, False, "build failed")])
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "nojob") == 1
    assert "cannot read JSON" in capsys.readouterr().err
    assert not write.exists()


def test_cell_named_twice_exits_1(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "ok", [("execution-0", GOOD_SCENE, True, None)])
    write = tmp_path / "recompute.json"
    assert _main(out, tasks, write, "ok", "ok") == 1
    assert "more than once" in capsys.readouterr().err
    assert not write.exists()
