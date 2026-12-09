"""ISARC 2027 site compile-fidelity sidecar (site-compile-fidelity/v1) on a tiny synthetic run dir."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.paths import repo_root
from scenelab.stage31.records import CostRecord, RunRecord
from scenelab.stage31.task_sets import load_task_set
from scenelab.verify_v3.truth import check_compile_fidelity

REPO = repo_root()
TASK_ID = "i27-s5-dev"
ELEMENTS = [
    {
        "absent": False,
        "element_id": "shell",
        "kind": "shell",
        "pointer": "/shell_id",
        "tolerance": None,
        "value": "site_slab_v1",
    },
    {
        "absent": False,
        "element_id": "actor",
        "kind": "actor",
        "pointer": "/actor",
        "tolerance": None,
        "value": "humanoid",
    },
    {
        "absent": False,
        "element_id": "slab_drop",
        "kind": "hazard",
        "pointer": "/drop",
        "tolerance": 0.01,
        "value": 3.5,
    },
    {
        "absent": False,
        "element_id": "goal_cmd",
        "kind": "command",
        "pointer": "/command/distance_m",
        "tolerance": 0.01,
        "value": 25.0,
    },
]
GOOD_SCENE = {
    "task_id": TASK_ID,
    "capability": 5,
    "shell_id": "site_slab_v1",
    "actor": "humanoid",
    "drop": 3.5,
    "command": {"distance_m": 25.0},
}
BAD_SCENE = {**GOOD_SCENE, "shell_id": "site_road_v1", "drop": 0.0}


def _module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "isarc27_fidelity_sidecar", REPO / "scripts" / "isarc27_fidelity_sidecar.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _task_set_document(*, elements: list[dict[str, Any]] = ELEMENTS) -> dict[str, Any]:
    """The committed development set, with the cap 5 task's required elements replaced."""
    document = json.loads((REPO / "benchmarks" / "isarc27" / "site-dev.json").read_text("utf-8"))
    for task in document["tasks"]:
        if task["task_id"] == TASK_ID:
            task["truth"]["required_elements"] = copy.deepcopy(elements)
    return document


def _truth_sha256(tasks: Path) -> str:
    (spec,) = [t for t in load_task_set(tasks).tasks if t.task_id == TASK_ID]
    return spec.truth_sha256


def _goal(**overrides: Any) -> dict[str, Any]:
    """A compiled goal that satisfies the cap 5 truth of the development set."""
    (spec,) = [
        t
        for t in load_task_set(REPO / "benchmarks" / "isarc27" / "site-dev.json").tasks
        if t.task_id == TASK_ID
    ]
    truth = spec.truth
    goal = {
        "goal_id": TASK_ID,
        "capability": 5,
        "expected_outcome": truth.expected_outcome,
        "control_outcome": truth.control_outcome,
        "prompt_sha256": truth.prompt_sha256,
        "protected_actor_ids": [],
        "command": {"distance_m": 25.0},
    }
    return {**goal, **overrides}


Execution = tuple[str, dict[str, Any] | None, bool, str | None]


def _header(out: Path, tasks: Path) -> None:
    ledger = out / "ledger.jsonl"
    if ledger.exists():
        return
    digest = hash_json([load_task_set(tasks).sha256()])
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text(
        json.dumps(
            {
                "type": "header",
                "schema_version": "stage31-ledger/v1",
                "frozen": {"task_set_sha256": digest},
            }
        )
        + "\n",
        encoding="utf-8",
    )


def _attempt(out: Path, cell: str, **fields: Any) -> None:
    with (out / "ledger.jsonl").open("a", encoding="utf-8") as ledger:
        ledger.write(json.dumps({"type": "attempt", "cell": cell, **fields}) + "\n")


def _record(name: str, executions: list[dict[str, Any]], **fields: Any) -> RunRecord:
    values: dict[str, Any] = {
        "run_id": name,
        "matrix": "site",
        "task_id": TASK_ID,
        "capability": 5,
        "task_kind": "WD",
        "seed": 1,
        "model_configuration": "haiku-benchmark-v1",
        "memory_enabled": False,
        "memory_sha256": None,
        "status": "passed",
        "outcome_code": "SAFE_STOP_CLIFF",
        "reason": "test",
        "goal_sha256": None,
        "compile": None,
        "candidates": [],
        "executions": executions,
        "selection": None,
        "cost": CostRecord(),
        "wall_s": 1.0,
        "code_sha256": None,
        "template_sha256": None,
    }
    return RunRecord.model_validate({**values, **fields})


def _run(
    out: Path,
    tasks: Path,
    name: str,
    executions: list[Execution],
    *,
    run_id: str | None = None,
    goal: dict[str, Any] | None = None,
    job_truth_sha256: str | None = None,
    record_fields: dict[str, Any] | None = None,
    ledger_fields: dict[str, Any] | None = None,
    ledger: bool = True,
) -> Path:
    """One run: executions are (evidence subdir, scene or None, recorded compile_fidelity, error)."""
    _header(out, tasks)
    run_dir = out / "runs" / name
    truth_sha256 = job_truth_sha256 or _truth_sha256(tasks)
    records = []
    for index, (subdir, scene, fidelity, error) in enumerate(executions):
        evidence = run_dir / "evidence" / subdir
        if scene is not None:
            _write(
                evidence / "job.json",
                {
                    "task_id": TASK_ID,
                    "candidate_id": f"c{index}",
                    "truth_sha256": truth_sha256,
                    "goal": goal,
                    "scene": scene,
                },
            )
        records.append(
            {
                "candidate_id": f"c{index}",
                "seed": index,
                "purpose": "hazard",
                "verification": {
                    "predicates": {},
                    "compile_fidelity": fidelity,
                    "safety_violation": None,
                    "control_passed": None,
                    "metrics": {},
                    "outcome_code": None,
                    "control_outcome_code": None,
                    "error": error,
                },
                "worker_seconds": 1.0,
                # as recorded on the machine that ran it: an absolute path that does not exist here
                "evidence_dir": f"/elsewhere/raw/runs/{name}/evidence/{subdir}",
                "receipt_sha256": None,
                "perturbations": {},
            }
        )
    status = "passed" if all(fidelity for _, _, fidelity, _ in executions) else "failed"
    record = _record(run_id or name, records, **{"status": status, **(record_fields or {})})
    record_path = run_dir / "record.json"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_bytes(record.canonical_json() + b"\n")
    if ledger:
        _attempt(
            out,
            name,
            **{
                "attempt": 1,
                "status": record.status,
                "outcome_code": record.outcome_code,
                "reason": record.reason,
                "run_record": f"/elsewhere/raw/runs/{name}/record.json",
                "run_record_sha256": record.sha256(),
                **(ledger_fields or {}),
            },
        )
    return record_path


@pytest.fixture
def tasks(tmp_path: Path) -> Path:
    path = tmp_path / "tasks.json"
    _write(path, _task_set_document())
    return path


def _main(out: Path, tasks: Path, write: Path) -> int:
    return int(_module().main(["--out", str(out), "--tasks", str(tasks), "--write", str(write)]))


def _fails(
    out: Path, tasks: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], message: str
) -> None:
    sidecar = tmp_path / "fidelity-fail.json"
    assert _main(out, tasks, sidecar) == 1
    assert message in capsys.readouterr().err
    assert not sidecar.exists()


def test_scene_fixtures_behave_as_labelled() -> None:
    truth = _task_set_document()["tasks"]
    (cap5,) = [t for t in truth if t["task_id"] == TASK_ID]
    assert check_compile_fidelity(truth=cap5["truth"], goal=None, scene=GOOD_SCENE).passed
    assert check_compile_fidelity(truth=cap5["truth"], goal=None, scene=BAD_SCENE).failures == (
        "shell",
        "slab_drop",
    )


def test_all_pass_writes_empty_runs(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    _run(
        out,
        tasks,
        "r1",
        [("execution-0", GOOD_SCENE, True, None), ("replay", GOOD_SCENE, True, None)],
    )
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert sidecar.read_text(encoding="utf-8") == (
        '{\n  "runs": {},\n  "schema": "site-compile-fidelity/v1"\n}\n'
    )


def test_failing_execution_lists_sorted_elements_per_execution(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    _run(
        out,
        tasks,
        "r2",
        [("execution-0", BAD_SCENE, False, None), ("replay", GOOD_SCENE, True, None)],
        run_id="the-record-run-id",
    )
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert json.loads(sidecar.read_text(encoding="utf-8")) == {
        "runs": {"the-record-run-id": [["shell", "slab_drop"], []]},
        "schema": "site-compile-fidelity/v1",
    }


def test_goal_bearing_job_checks_goal_fields_and_resolves_pointers_goal_first(
    tmp_path: Path, tasks: Path
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "good", [("execution-0", GOOD_SCENE, True, None)], goal=_goal())
    wrong_prompt = _goal(prompt_sha256="0" * 64)
    _run(out, tasks, "prompt", [("execution-0", GOOD_SCENE, False, None)], goal=wrong_prompt)
    # the goal is consulted before the scene: 20 m in the goal fails although the scene says 25 m
    short = _goal(command={"distance_m": 20.0})
    _run(out, tasks, "goal-first", [("execution-0", GOOD_SCENE, False, None)], goal=short)
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert json.loads(sidecar.read_text(encoding="utf-8"))["runs"] == {
        "prompt": [["prompt_sha256"]],
        "goal-first": [["goal_cmd"]],
    }


def test_error_execution_contributes_an_empty_list(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    # the first execution errored (no job.json needed); the second really fails
    _run(
        out,
        tasks,
        "r1",
        [("execution-0", None, False, "boom"), ("execution-1", BAD_SCENE, False, None)],
    )
    # an errored run with nothing else failing is omitted but must not break anything
    _run(out, tasks, "r2", [("execution-0", BAD_SCENE, False, "boom")])
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert json.loads(sidecar.read_text(encoding="utf-8"))["runs"] == {
        "r1": [[], ["shell", "slab_drop"]]
    }


def test_record_and_recompute_disagreement_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", BAD_SCENE, True, None)])  # record: pass, scene: fail
    _fails(out, tasks, tmp_path, capsys, "disagrees")
    other = tmp_path / "out2"
    _run(
        other, tasks, "r1", [("execution-0", GOOD_SCENE, False, None)]
    )  # record: fail, scene: pass
    _fails(other, tasks, tmp_path, capsys, "disagrees")


def test_final_verdict_after_infra_failed_attempts_and_attention_rows_are_handled(
    tmp_path: Path, tasks: Path
) -> None:
    out = tmp_path / "out"
    _header(out, tasks)
    # what Stage31Benchmark writes: infra_failed attempts carry no run_record or verdict, and the
    # orphan evidence of the failed attempt stays on disk
    _write(
        out / "runs" / "orphan" / "evidence" / "execution-0" / "job.json",
        {"task_id": "other", "candidate_id": "x", "goal": None, "scene": BAD_SCENE},
    )
    _attempt(out, "r1", attempt=1, status="infra_failed", reason="x", detail="y")
    _attempt(out, "r1", attempt=2, status="infra_failed", reason="x", detail="y")
    _run(out, tasks, "r1", [("execution-0", BAD_SCENE, False, None)], ledger_fields={"attempt": 3})
    # an attention attempt for another cell carries a run_record but is not a final verdict
    _run(
        out,
        tasks,
        "r2",
        [("execution-0", GOOD_SCENE, False, None)],
        record_fields={"status": "attention"},
        ledger_fields={"status": "attention"},
    )
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert json.loads(sidecar.read_text(encoding="utf-8"))["runs"] == {
        "r1": [["shell", "slab_drop"]]
    }


def test_run_without_executions_is_omitted(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "compile-failed", [], record_fields={"status": "failed"})
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert json.loads(sidecar.read_text(encoding="utf-8"))["runs"] == {}


def test_missing_job_json_for_a_non_error_execution_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", None, True, None)])
    _fails(out, tasks, tmp_path, capsys, "job.json")


def test_job_for_another_candidate_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    path = _run(out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    job_path = path.parent / "evidence" / "execution-0" / "job.json"
    job = json.loads(job_path.read_text(encoding="utf-8"))
    job["candidate_id"] = "someone-else"
    _write(job_path, job)
    _fails(out, tasks, tmp_path, capsys, "someone-else")


def test_task_missing_from_the_task_set_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(
        out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)], record_fields={"task_id": "x"}
    )
    _fails(out, tasks, tmp_path, capsys, "is not in the task set")


def test_duplicate_run_id_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", BAD_SCENE, False, None)], run_id="same")
    _run(out, tasks, "r2", [("execution-0", BAD_SCENE, False, None)], run_id="same")
    _fails(out, tasks, tmp_path, capsys, "duplicate run id")


def test_task_set_digest_mismatch_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", BAD_SCENE, False, None)])
    # a different task set (the committed development set) than the one the run was frozen with
    stale = tmp_path / "stale.json"
    _write(
        stale, json.loads((REPO / "benchmarks" / "isarc27" / "site-dev.json").read_text("utf-8"))
    )
    _fails(out, stale, tmp_path, capsys, "frozen with task set")


def test_ledger_without_a_header_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    rows = (out / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    (out / "ledger.jsonl").write_text("\n".join(rows[1:]) + "\n", encoding="utf-8")
    _fails(out, tasks, tmp_path, capsys, "not a header")


def test_job_truth_digest_mismatch_exits_non_zero(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    # same task ids and the same task-set digest, but the job was verified against another truth
    _run(out, tasks, "r1", [("execution-0", BAD_SCENE, False, None)], job_truth_sha256="1" * 64)
    _fails(out, tasks, tmp_path, capsys, "truth_sha256")


def test_missing_compile_fidelity_in_the_record_fails(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    path = _run(out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    record = json.loads(path.read_text(encoding="utf-8"))
    record["executions"][0]["verification"]["compile_fidelity"] = None
    _write(path, record)
    _fails(out, tasks, tmp_path, capsys, "not a valid run record")
    del record["executions"][0]["verification"]["compile_fidelity"]
    _write(path, record)
    _fails(out, tasks, tmp_path, capsys, "not a valid run record")


def test_record_digest_status_and_outcome_must_match_the_ledger(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sha = _run(tmp_path / "sha", tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    record = json.loads(sha.read_text(encoding="utf-8"))
    record["reason"] = "swapped"  # a valid record, but not the one the ledger hashed
    _write(sha, record)
    _fails(tmp_path / "sha", tasks, tmp_path, capsys, "run_record_sha256")
    _run(
        tmp_path / "status",
        tasks,
        "r1",
        [("execution-0", GOOD_SCENE, True, None)],
        ledger_fields={"status": "failed"},
    )
    _fails(tmp_path / "status", tasks, tmp_path, capsys, "the ledger says")
    _run(
        tmp_path / "outcome",
        tasks,
        "r1",
        [("execution-0", GOOD_SCENE, True, None)],
        ledger_fields={"outcome_code": "REACHED_GOAL"},
    )
    _fails(tmp_path / "outcome", tasks, tmp_path, capsys, "the ledger says")


def test_a_passed_selection_must_name_executions_without_failures(
    tmp_path: Path, tasks: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    selection = {
        "candidate_id": "c0",
        "execution_index": 0,
        "replay_index": 1,
        "passed": True,
        "failure": None,
    }
    good = tmp_path / "good"
    _run(
        good,
        tasks,
        "r1",
        [("execution-0", GOOD_SCENE, True, None), ("replay", GOOD_SCENE, True, None)],
        record_fields={"selection": selection},
    )
    assert _main(good, tasks, tmp_path / "fidelity.json") == 0
    bad = tmp_path / "bad"
    # the selection passed although the selected execution has fidelity failures
    _run(
        bad,
        tasks,
        "r1",
        [("execution-0", BAD_SCENE, False, None), ("replay", GOOD_SCENE, True, None)],
        record_fields={"selection": selection, "status": "passed"},
        ledger_fields={"status": "passed"},
    )
    _fails(bad, tasks, tmp_path, capsys, "passed selection")


def test_write_once_refuses_different_contents(tmp_path: Path, tasks: Path) -> None:
    out = tmp_path / "out"
    _run(out, tasks, "r1", [("execution-0", GOOD_SCENE, True, None)])
    sidecar = tmp_path / "fidelity.json"
    assert _main(out, tasks, sidecar) == 0
    assert _main(out, tasks, sidecar) == 0  # identical bytes are accepted
    sidecar.write_text("{}\n", encoding="utf-8")
    assert _main(out, tasks, sidecar) != 0
    assert sidecar.read_text(encoding="utf-8") == "{}\n"


def test_write_once_is_atomic_and_never_overwrites(tmp_path: Path) -> None:
    module = _module()
    target = tmp_path / "nested" / "fidelity.json"
    module.write_once(target, b"one\n")
    assert target.read_bytes() == b"one\n"
    assert list(target.parent.iterdir()) == [target]  # no temporary file is left behind
    module.write_once(target, b"one\n")
    with pytest.raises(module.SidecarError, match="refusing to overwrite"):
        module.write_once(target, b"two\n")
    assert target.read_bytes() == b"one\n"
