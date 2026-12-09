"""Scene-file runner (``scripts/v4_run_scene.py``): a fake executor stands in for Unity, nothing is launched."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.contracts.common import hash_json
from scenelab.isarc27_v4 import mutants
from scenelab.paths import repo_root
from scenelab.stage31.core import Verification
from scenelab.stage31.execute import InfraExecutionError

SCRIPT = repo_root() / "scripts" / "v4_run_scene.py"
spec = importlib.util.spec_from_file_location("v4_run_scene", SCRIPT)
assert spec is not None and spec.loader is not None
runner = importlib.util.module_from_spec(spec)
sys.modules["v4_run_scene"] = runner
spec.loader.exec_module(runner)

OPERATORS = Path(__file__).parent / "fixtures" / "operators_small.json"
LOCK = "ab" * 32


# ------------------------------------------------------------------------------------------- test doubles


def verification(*, ok: bool = True, **over: Any) -> Verification:
    fields: dict[str, Any] = {
        "predicates": {"reach": True, "place": ok},
        "compile_fidelity": True,
        "outcome_code": "success" if ok else "place_failed",
        "control_outcome_code": "control_ok",
        "control_passed": True,
    }
    fields.update(over)
    return Verification(**fields)


class FakeExecutor:
    """Records calls; behaviour per call is taken from ``script`` (item_id, seed, launch) -> list of steps,
    each a Verification, an exception to raise, or a callable(kwargs)."""

    def __init__(self, script: dict[tuple[str, int, int], list[Any]] | None = None) -> None:
        self.script = script or {}
        self.calls: list[dict[str, Any]] = []

    def execute(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        evidence = Path(kwargs["evidence_dir"])
        item_id, name = evidence.parent.name, evidence.name
        seed, launch = (int(p[1:]) for p in name.split("-"))
        steps = self.script.get((item_id, seed, launch), [])
        step = steps.pop(0) if steps else verification()
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "marker.txt").write_text(f"attempt {len(self.calls)}", encoding="utf-8")
        if isinstance(step, BaseException):
            raise step
        if callable(step):
            step(kwargs)
            step = verification()
        return SimpleNamespace(verification=step, worker_seconds=12.34, evidence_dir=str(evidence))


def clean_source(**over: Any) -> dict[str, Any]:
    """A provenance dict of a clean, fully identified checkout (the real one is dirty while this is edited)."""
    source: dict[str, Any] = {
        "scenelab_file": "/x/scenelab/__init__.py",
        "script": "/x/v4_run_scene.py",
        "repo_root": "/x",
        "git_head": "a" * 40,
        "verify_v3_tree": "b" * 40,
        "scenelab_tree": "c" * 40,
        "config_tree": "d" * 40,
        "dirty": False,
    }
    source.update(over)
    return source


@pytest.fixture
def real_contract_env(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Clean UnityProjectV3, a known lock sha, the real task lookup and contract, an injected fake executor."""
    state = SimpleNamespace(
        executor=FakeExecutor(), built=0, dirty="", lock=LOCK, source=clean_source()
    )
    monkeypatch.setattr(runner, "unity_project_status", lambda: state.dirty)
    monkeypatch.setattr(runner, "runtime_lock_sha256", lambda: state.lock)
    monkeypatch.setattr(runner, "provenance", lambda script: dict(state.source))

    def build() -> FakeExecutor:
        state.built += 1
        return state.executor

    monkeypatch.setattr(runner, "build_executor", build)
    return state


@pytest.fixture
def env(real_contract_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The same with a fake task lookup and a contract layer that accepts everything."""
    monkeypatch.setattr(
        runner, "find_task", lambda task_id: SimpleNamespace(task_id=task_id, capability=3)
    )
    monkeypatch.setattr(
        runner, "contract_verdict", lambda scene, goal: {"rejected": False, "error": None}
    )
    return real_contract_env


def scene_goal(tmp_path: Path, name: str, **scene: Any) -> tuple[Path, Path]:
    goal = {"objects": [], "name": name}
    doc = {"scene_id": name, "goal_sha256": hash_json(goal), **scene}
    scene_path, goal_path = tmp_path / f"{name}.scene.json", tmp_path / f"{name}.goal.json"
    scene_path.write_text(json.dumps(doc), encoding="utf-8")
    goal_path.write_text(json.dumps(goal), encoding="utf-8")
    return scene_path, goal_path


def items_file(tmp_path: Path, entries: list[dict[str, Any]]) -> Path:
    path = tmp_path / "items.json"
    path.write_text(
        json.dumps({"schema_version": runner.ITEMS_SCHEMA, "items": entries}), encoding="utf-8"
    )
    return path


def entry(tmp_path: Path, item_id: str, **over: Any) -> dict[str, Any]:
    scene, goal = scene_goal(tmp_path, item_id)
    base: dict[str, Any] = {
        "item_id": item_id,
        "task_id": "t-1",
        "scene_path": scene.name,
        "goal_path": goal.name,
        "seeds": [11],
    }
    base.update(over)
    return base


def run(tmp_path: Path, items: Path, *extra: str, out: str = "out", lock: str = LOCK) -> int:
    return int(
        runner.main(
            [
                "--items",
                str(items),
                "--out",
                str(tmp_path / out),
                "--expect-runtime-lock-sha256",
                lock,
                *extra,
            ]
        )
    )


def results(tmp_path: Path, out: str = "out") -> dict[str, Any]:
    return json.loads((tmp_path / out / "results.json").read_text(encoding="utf-8"))


def summary_of(res: dict[str, Any], item_id: str) -> dict[str, Any]:
    return item_summary(res, item_id)


def item_summary(res: dict[str, Any], item_id: str) -> dict[str, Any]:
    (found,) = [i for i in res["items"] if i["item_id"] == item_id]
    return found


# --------------------------------------------------------------------------------------------- items file


def test_items_parse_defaults_and_relative_paths(tmp_path: Path) -> None:
    raw = {
        "items": [
            {
                "item_id": "a",
                "task_id": "t",
                "scene_path": "s.json",
                "goal_path": "g.json",
                "seeds": [1, 2],
            },
            {
                "item_id": "b",
                "task_id": "t",
                "scene_path": "/abs/s.json",
                "goal_path": "g.json",
                "seeds": [3],
                "launches_per_seed": 3,
                "skip_contract": True,
                "meta": {"k": 1},
            },
        ]
    }
    a, b = runner.parse_items(raw, tmp_path)
    assert a.scene_path == tmp_path / "s.json"
    assert (a.launches_per_seed, a.skip_contract, dict(a.meta), a.planned) == (1, False, {}, 2)
    assert b.scene_path == Path("/abs/s.json")
    assert b.launches() == [(3, 1), (3, 2), (3, 3)] and b.skip_contract and b.meta == {"k": 1}


@pytest.mark.parametrize(
    "patch",
    [
        {"seeds": []},
        {"seeds": [1, 1]},
        {"seeds": [True]},
        {"seeds": [1.5]},
        {"launches_per_seed": 0},
        {"launches_per_seed": True},
        {"skip_contract": "no"},
        {"meta": []},
        {"item_id": "../x"},
        {"item_id": "a/b"},
        {"item_id": ""},
        {"extra": 1},
        {"task_id": ""},
    ],
)
def test_items_reject_bad_entries(tmp_path: Path, patch: dict[str, Any]) -> None:
    good = {"item_id": "a", "task_id": "t", "scene_path": "s", "goal_path": "g", "seeds": [1]}
    with pytest.raises(runner.ItemsError):
        runner.parse_items({"items": [{**good, **patch}]}, tmp_path)


def test_items_reject_missing_key_duplicate_ids_empty_and_wrong_schema(tmp_path: Path) -> None:
    good = {"item_id": "a", "task_id": "t", "scene_path": "s", "goal_path": "g", "seeds": [1]}
    bad_inputs: list[Any] = [
        {"items": [{k: v for k, v in good.items() if k != "goal_path"}]},
        {"items": [good, good]},
        {"items": []},
        {"schema_version": "other/v1", "items": [good]},
        [],
    ]
    for raw in bad_inputs:
        with pytest.raises(runner.ItemsError):
            runner.parse_items(raw, tmp_path)


# ---------------------------------------------------------------------------------------- preconditions


def test_lock_sha_mismatch_refuses_before_any_launch(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit, match=r"sha256 of config/runtime\.v3\.lock\.json"):
        run(tmp_path, items, lock="cd" * 32)
    assert env.built == 0 and env.executor.calls == [] and not (tmp_path / "out").exists()


def test_malformed_expected_sha_refused(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit, match="64-digit"):
        run(tmp_path, items, lock="abc")
    assert env.built == 0


def test_dirty_unity_project_refuses(tmp_path: Path, env: SimpleNamespace) -> None:
    env.dirty = " M UnityProjectV3/Assets/Foo.cs"
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit, match="UnityProjectV3 has uncommitted changes"):
        run(tmp_path, items)
    assert env.built == 0 and env.executor.calls == [] and not (tmp_path / "out").exists()


def test_git_failure_refuses(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> str:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(runner, "unity_project_status", broken)
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit, match="cannot check UnityProjectV3"):
        run(tmp_path, items)


def test_real_lock_sha_is_the_file_hash() -> None:
    import hashlib

    data = (repo_root() / "config" / "runtime.v3.lock.json").read_bytes()
    assert runner.runtime_lock_sha256() == hashlib.sha256(data).hexdigest()


def test_real_git_check_runs_and_reports_a_string() -> None:
    assert isinstance(runner.unity_project_status(), str)


# ----------------------------------------------------------------------------------------- run + rows


def test_run_records_rows_and_item_summary(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[11, 22], launches_per_seed=2)])
    assert run(tmp_path, items) == 0
    out = tmp_path / "out"
    res = results(tmp_path)
    assert res["schema_version"] == "isarc27-v4-run-results/v1"
    assert res["runtime_lock_sha256"] == LOCK
    assert set(res["provenance"]) >= {"scenelab_file", "git_head", "verify_v3_tree"}
    assert [(r["seed"], r["launch"]) for r in res["rows"]] == [(11, 1), (11, 2), (22, 1), (22, 2)]
    row = res["rows"][0]
    assert row["evidence"] == str(out / "a" / "s11-l1")
    assert (out / "a" / "s11-l1").is_dir()
    assert row["outcome"] == "success" and row["passed"] is True and row["errored"] is False
    assert (row["scene_sha256"], row["goal_sha256"]) == (
        summary_of(res, "a")["scene_sha256"],
        summary_of(res, "a")["goal_sha256"],
    )
    assert row["candidate_id"] == summary_of(res, "a")["candidate_id"]
    assert row["failed_predicates"] == [] and row["compile_fidelity"] is True
    assert row["safety_violation"] is None and row["control_outcome"] == "control_ok"
    assert row["error"] is None and row["attempts"] == 1 and row["worker_s"] == 12.3
    assert isinstance(row["wall_s"], float) and row["started_at"][-6] in "+-"
    summary = item_summary(res, "a")
    assert (summary["launches"], summary["passes"], summary["majority_pass"]) == (4, 4, True)
    assert summary["status"] == "completed" and summary["contract"]["skipped"] is False
    call = env.executor.calls[0]
    assert call["purpose"] == "hazard" and call["seed"] == 11
    assert call["goal"] == {"objects": [], "name": "a"}
    assert call["candidate"].candidate_id.startswith("cand-")
    assert (res["rows"][0]["task_id"], call["task"].task_id) == ("t-1", "t-1")


def test_results_file_rewritten_after_every_launch(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3])])
    seen: list[int] = []

    def peek(_: dict[str, Any]) -> None:
        path = tmp_path / "out" / "results.json"
        seen.append(len(json.loads(path.read_text())["rows"]) if path.exists() else -1)

    env.executor.script = {("a", s, 1): [peek] for s in (1, 2, 3)}
    run(tmp_path, items)
    assert seen == [0, 1, 2]
    assert len(results(tmp_path)["rows"]) == 3


def test_failed_verdict_row(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {
        ("a", 11, 1): [
            verification(
                ok=False, safety_violation="collision", compile_fidelity=False, control_passed=False
            )
        ]
    }
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["passed"] is False and row["failed_predicates"] == ["place"]
    assert row["safety_violation"] == "collision" and row["compile_fidelity"] is False


def test_metrics_and_torque_in_row(tmp_path: Path, env: SimpleNamespace) -> None:
    def write(kwargs: dict[str, Any]) -> None:
        evidence = Path(kwargs["evidence_dir"])
        (evidence / "metrics.json").write_text(
            json.dumps({"pick_place_phase": "Failed", "arm_target_reachable": True, "other": 1})
        )
        (evidence / "actuator_steps.jsonl").write_text(TORQUE_FIXTURE)

    env.executor.script = {("a", 11, 1): [write]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["pick_place_phase"] == "Failed" and row["arm_target_reachable"] is True
    assert "other" not in row
    assert set(row["torques"]) == {"arm_shoulder_nm", "arm_elbow_nm", "finger_left_n"}


def test_missing_metrics_and_bad_torque_file_do_not_fail_the_row(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    def write(kwargs: dict[str, Any]) -> None:
        evidence = Path(kwargs["evidence_dir"])
        (evidence / "actuator_steps.jsonl").write_text("{not json\n")
        (evidence / "metrics.json").write_text("[1]")

    env.executor.script = {("a", 11, 1): [write]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["passed"] is True and row["torques"] is None
    assert "line 1" in row["torques_error"] and row["metrics_error"]
    assert row["pick_place_phase"] is None and row["arm_target_reachable"] is None


# ---------------------------------------------------------------------------------------- contract layer


def test_contract_rejected_item_recorded_not_executed(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def verdict(scene: Any, goal: Any) -> dict[str, Any]:
        if scene["scene_id"] == "bad":
            return {"rejected": True, "error": "ValueError: no"}
        return {"rejected": False, "error": None}

    monkeypatch.setattr(runner, "contract_verdict", verdict)
    items = items_file(tmp_path, [entry(tmp_path, "bad"), entry(tmp_path, "good")])
    assert run(tmp_path, items) == 0
    res = results(tmp_path)
    bad = item_summary(res, "bad")
    assert bad["status"] == "contract_rejected" and bad["contract"]["error"] == "ValueError: no"
    assert (bad["launches"], bad["passes"], bad["majority_pass"]) == (0, 0, None)
    assert [r["item_id"] for r in res["rows"]] == ["good"]
    assert not (tmp_path / "out" / "bad").exists()
    assert [c["candidate"].scene["scene_id"] for c in env.executor.calls] == ["good"]


def test_contract_check_error_is_not_a_rejection_and_not_executed(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        runner, "contract_verdict", lambda s, g: {"rejected": None, "error": "KeyError: 'x'"}
    )
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    assert item_summary(results(tmp_path), "a")["status"] == "contract_error"
    assert env.executor.calls == [] and env.built == 0


def test_skip_contract_is_per_item_only(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    called: list[Any] = []

    def verdict(scene: Any, goal: Any) -> dict[str, Any]:
        called.append(scene["scene_id"])
        return {"rejected": True, "error": "ValueError: no"}

    monkeypatch.setattr(runner, "contract_verdict", verdict)
    items = items_file(
        tmp_path,
        [entry(tmp_path, "skip", skip_contract=True), entry(tmp_path, "checked")],
    )
    run(tmp_path, items)
    assert called == ["checked"]
    res = results(tmp_path)
    assert item_summary(res, "skip")["contract"] == {
        "rejected": None,
        "error": None,
        "skipped": True,
    }
    assert item_summary(res, "skip")["status"] == "completed"
    assert item_summary(res, "checked")["status"] == "contract_rejected"

    # there is no global switch: the flag does not exist
    with pytest.raises(SystemExit) as exc:
        run(tmp_path, items, "--skip-contract", out="out2")
    assert exc.value.code == 2
    assert env.executor.calls and not (tmp_path / "out2").exists()


def test_real_contract_accepts_reference_and_rejects_a_bad_scene(
    tmp_path: Path, real_contract_env: SimpleNamespace
) -> None:
    _task, scene, goal = mutants.load_base("i27-s2-w1")
    good = (tmp_path / "ref.scene.json", tmp_path / "ref.goal.json")
    good[0].write_text(json.dumps(scene))
    good[1].write_text(json.dumps(goal))
    bad_scene = json.loads(json.dumps(scene))
    bad_scene["bodies"][0]["unknown_field_for_test"] = 1
    bad = (tmp_path / "bad.scene.json", tmp_path / "bad.goal.json")
    bad[0].write_text(json.dumps(bad_scene))
    bad[1].write_text(json.dumps(goal))
    entries = [
        {
            "item_id": "ref",
            "task_id": "i27-s2-w1",
            "scene_path": good[0].name,
            "goal_path": good[1].name,
            "seeds": [11],
        },
        {
            "item_id": "bad",
            "task_id": "i27-s2-w1",
            "scene_path": bad[0].name,
            "goal_path": bad[1].name,
            "seeds": [11],
        },
    ]
    run(tmp_path, items_file(tmp_path, entries))
    res = results(tmp_path)
    assert item_summary(res, "ref")["contract"]["rejected"] is False
    assert item_summary(res, "bad")["contract"]["rejected"] is True
    assert [r["item_id"] for r in res["rows"]] == ["ref"]


# -------------------------------------------------------------------------------------------- retry path


def test_retry_once_keeps_the_failed_attempt_and_counts_attempts(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    env.executor.script = {("a", 11, 1): [InfraExecutionError("suite_timeout", "hung")]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    out = tmp_path / "out" / "a"
    assert row["attempts"] == 2 and row["passed"] is True and row["outcome"] == "success"
    assert row["infra_retries"] == ["suite_timeout: suite_timeout: hung"]
    kept = out / "s11-l1-attempt1-suite_timeout"
    assert row["kept_attempt_dirs"] == [str(kept)]
    assert (kept / "marker.txt").read_text() == "attempt 1"
    assert (out / "s11-l1" / "marker.txt").read_text() == "attempt 2"


def test_second_infra_failure_is_an_errored_row_and_run_continues(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    env.executor.script = {
        ("a", 1, 1): [
            InfraExecutionError("unity_crash", "x"),
            InfraExecutionError("unity_crash", "y"),
        ]
    }
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])]))
    res = results(tmp_path)
    first, second = res["rows"]
    assert first["outcome"] is None and first["passed"] is None and first["errored"] is True
    assert first["attempts"] == 2 and second["errored"] is False
    assert first["error"].startswith("InfraExecutionError: unity_crash")
    assert second["passed"] is True
    summary = item_summary(res, "a")
    assert (summary["launches"], summary["verdict_launches"]) == (2, 1)
    assert (summary["passes"], summary["errored"]) == (1, 1)
    # not every planned launch has a verdict: no majority, and the item is not complete
    assert summary["majority_pass"] is None and summary["status"] == "incomplete"


def test_non_retryable_infra_reason_is_not_retried(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {("a", 11, 1): [InfraExecutionError("load_timeout", "slow")]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["attempts"] == 1 and row["outcome"] is None and len(env.executor.calls) == 1


def test_unexpected_executor_exception_is_recorded(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {("a", 11, 1): [RuntimeError("boom " * 200)]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["error"].startswith("RuntimeError: boom") and len(row["error"]) <= 600
    assert row["outcome"] is None and row["attempts"] == 1


def test_stops_after_consecutive_errors(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {("a", s, 1): [RuntimeError("down")] for s in range(1, 6)}
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3, 4, 5])])
    assert run(tmp_path, items, "--max-consecutive-errors", "2") == 3
    assert len(results(tmp_path)["rows"]) == 2
    assert len(env.executor.calls) == 2


# -------------------------------------------------------------------------------------------------- resume


def test_resume_reruns_errored_launch_keeping_old_row_and_dir(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3])])
    env.executor.script = {("a", 3, 1): [RuntimeError("interrupted")]}
    assert run(tmp_path, items, "--max-consecutive-errors", "1") == 3
    first = results(tmp_path)
    assert [r["errored"] for r in first["rows"]] == [False, False, True]
    assert item_summary(first, "a")["majority_pass"] is None
    out = tmp_path / "out" / "a"
    old_marker = (out / "s3-l1" / "marker.txt").read_text()

    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    res = results(tmp_path)
    assert [(r["seed"], r["outcome"], r["errored"]) for r in res["rows"]] == [
        (1, "success", False),
        (2, "success", False),
        (3, "success", False),
    ]
    assert res["rows"][:2] == first["rows"][:2]
    assert [Path(c["evidence_dir"]).name for c in env.executor.calls] == ["s3-l1"]
    summary = item_summary(res, "a")
    assert (summary["status"], summary["launches"], summary["verdict_launches"]) == (
        "completed",
        3,
        3,
    )
    assert (summary["errored"], summary["majority_pass"]) == (0, True)
    (old,) = summary["superseded"]
    assert old["superseded_reason"] == "errored" and old["errored"] is True
    assert old["error"].startswith("RuntimeError: interrupted")
    kept = out / "s3-l1-errored-1"
    assert old["evidence_moved_to"] == str(kept) and old["evidence"] == str(out / "s3-l1")
    assert (kept / "marker.txt").read_text() == old_marker
    assert (out / "s3-l1" / "marker.txt").read_text() == "attempt 1"

    # nothing left to do: the superseded record survives a second resume
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert env.executor.calls == []
    assert len(item_summary(results(tmp_path), "a")["superseded"]) == 1


def test_resume_errored_twice_uses_the_next_free_suffix(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    for round_ in range(2):  # a first run and a resume that both end without a verdict
        env.executor = FakeExecutor({("a", 11, 1): [RuntimeError("down")]})
        run(tmp_path, items, *(["--resume"] if round_ else []))
    env.executor = FakeExecutor()
    run(tmp_path, items, "--resume")
    out = tmp_path / "out" / "a"
    assert (out / "s11-l1-errored-1").is_dir() and (out / "s11-l1-errored-2").is_dir()
    summary = item_summary(results(tmp_path), "a")
    assert [o["evidence_moved_to"] for o in summary["superseded"]] == [
        str(out / "s11-l1-errored-1"),
        str(out / "s11-l1-errored-2"),
    ]
    assert summary["majority_pass"] is True and summary["errored"] == 0


def test_suite_exit_placeholder_is_errored_but_an_error_on_a_verdict_is_not(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    env.executor.script = {
        # what the executor builds when the suite exits non-zero without a verification
        ("a", 1, 1): [
            Verification(
                predicates={"build_and_episode": False},
                compile_fidelity=False,
                control_passed=False,
                error="suite exited 1",
            )
        ],
        # an error that still carries an outcome is a verdict (a failing one)
        ("a", 2, 1): [verification(ok=False, error="note")],
    }
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])]))
    first, second = results(tmp_path)["rows"]
    assert first["errored"] is True and first["passed"] is None and first["outcome"] is None
    assert second["errored"] is False and second["passed"] is False


def not_placed(**over: Any) -> Verification:
    """The WP11 case: a full predicate set, no derivable outcome, a bookkeeping error about a pinned value."""
    fields: dict[str, Any] = {
        "predicates": {"reach": True, "place": False},
        "compile_fidelity": True,
        "outcome_code": None,
        "control_passed": True,
        "error": "numeric obligation differs from the build: size_m",
    }
    fields.update(over)
    return Verification(**fields)


def test_predicates_plus_error_and_no_outcome_is_a_failing_verdict(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    env.executor.script = {("a", 1, 1): [not_placed()], ("a", 2, 1): [not_placed()]}
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3])])
    # two failing verdicts in a row do not trip the guard (a run of 1 would stop at the first errored row)
    assert run(tmp_path, items, "--max-consecutive-errors", "1") == 0
    res = results(tmp_path)
    first, second, third = res["rows"]
    for row in (first, second):
        assert row["errored"] is False and row["passed"] is False and row["outcome"] is None
        assert row["failed_predicates"] == ["place"]
        assert row["error"].startswith("numeric obligation differs")
    assert third["passed"] is True
    summary = item_summary(res, "a")
    assert (summary["status"], summary["verdict_launches"], summary["errored"]) == (
        "completed",
        3,
        0,
    )
    # they count towards the majority: 1 pass of 3 verdicts is a failing item
    assert (summary["passes"], summary["majority_pass"]) == (1, False)

    # --resume keeps them: nothing is re-run and nothing is superseded
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert env.executor.calls == []
    assert item_summary(results(tmp_path), "a")["superseded"] == []
    assert results(tmp_path)["rows"] == res["rows"]


def test_summary_counts_the_failing_verdicts_that_carry_an_error(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    """Under the verdict rule an incomplete-evidence error with predicates is a failing verdict; the summary
    shows how many of the item's verdicts are of that kind, and no existing key changes."""
    env.executor.script = {
        ("a", 1, 1): [not_placed()],
        ("a", 2, 1): [verification(ok=False)],  # a plain failing verdict: no error
        ("a", 3, 1): [RuntimeError("boom")],  # an errored launch: not a verdict
    }
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3, 4])])
    assert run(tmp_path, items) == 0
    summary = item_summary(results(tmp_path), "a")
    assert summary["verdicts_with_error"] == 1
    counts = {key: summary[key] for key in ("launches", "verdict_launches", "passes", "errored")}
    assert counts == {"launches": 4, "verdict_launches": 3, "passes": 1, "errored": 1}
    assert summary["majority_pass"] is None  # a launch without a verdict still blocks the majority


def test_verdicts_with_error_is_not_confused_with_errored_launches() -> None:
    clean = runner.summarize(plan_for(3), fake_rows([True, False, True]))
    assert clean["verdicts_with_error"] == 0
    rows = fake_rows([True, False, None])
    rows[1]["error"] = "numeric obligation differs from the build: size_m"
    rows[2]["error"] = "metrics.json missing"  # no verdict: counted under ``errored`` only
    summary = runner.summarize(plan_for(3), rows)
    assert (summary["verdicts_with_error"], summary["errored"], summary["verdict_launches"]) == (
        1,
        1,
        2,
    )
    # a passing verdict cannot carry an error under Verification.passed; the count is of failures only
    rows = fake_rows([True])
    assert runner.summarize(plan_for(1), rows)["verdicts_with_error"] == 0
    # the keys that existed before are all still there
    assert {
        "launches",
        "verdict_launches",
        "passes",
        "errored",
        "majority_pass",
        "status",
        "superseded",
    } <= set(summary)


def test_empty_predicates_with_an_error_is_errored_and_resume_reruns_it(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    env.executor.script = {
        ("a", 1, 1): [
            Verification(predicates={}, compile_fidelity=False, error="metrics.json missing")
        ]
    }
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    assert run(tmp_path, items) == 0
    first, second = results(tmp_path)["rows"]
    assert first["errored"] is True and first["passed"] is None
    assert first["error"] == "metrics.json missing"
    assert second["errored"] is False
    summary = item_summary(results(tmp_path), "a")
    assert (summary["verdict_launches"], summary["errored"], summary["majority_pass"]) == (
        1,
        1,
        None,
    )
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert [Path(c["evidence_dir"]).name for c in env.executor.calls] == ["s1-l1"]
    assert item_summary(results(tmp_path), "a")["superseded"][0]["superseded_reason"] == "errored"


def test_executor_exception_is_errored(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {("a", 11, 1): [RuntimeError("boom")]}
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    (row,) = results(tmp_path)["rows"]
    assert row["errored"] is True and row["passed"] is None
    assert row["error"].startswith("RuntimeError: boom")


def test_results_record_the_verdict_rule(tmp_path: Path, env: SimpleNamespace) -> None:
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    assert results(tmp_path)["verdict_rule"] == "v2-predicates"


@pytest.mark.parametrize("rule", ["missing", None, "v1-error-without-outcome", ""])
def test_resume_refuses_results_written_under_another_verdict_rule(
    tmp_path: Path, env: SimpleNamespace, capsys: pytest.CaptureFixture[str], rule: Any
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    env.executor.script = {("a", 1, 1): [not_placed()], ("a", 2, 1): [RuntimeError("x")]}
    run(tmp_path, items)
    path = tmp_path / "out" / "results.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if rule == "missing":
        del data["verdict_rule"]  # a file written before the field existed
    else:
        data["verdict_rule"] = rule
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    before = path.read_bytes()
    env.executor = FakeExecutor()
    with pytest.raises(SystemExit) as raised:
        run(tmp_path, items, "--resume")
    assert "older no-verdict rule" in str(raised.value) and "fresh --out" in str(raised.value)
    assert raised.value.code not in (0, None)
    assert env.executor.calls == [] and path.read_bytes() == before
    assert not list((tmp_path / "out" / "a").glob("*-errored-*"))


def test_resume_supersedes_rows_of_a_changed_scene_or_goal(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2]), entry(tmp_path, "b")])
    run(tmp_path, items)
    first = results(tmp_path)
    scene_path, goal_path = tmp_path / "a.scene.json", tmp_path / "b.goal.json"
    scene_path.write_text(json.dumps({"scene_id": "a", "edited": True}), encoding="utf-8")
    goal_path.write_text(json.dumps({"objects": [], "name": "b-edited"}), encoding="utf-8")

    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    res = results(tmp_path)
    out = tmp_path / "out"
    assert sorted(c["evidence_dir"].split("/")[-2:] for c in env.executor.calls) == [
        ["a", "s1-l1"],
        ["a", "s2-l1"],
        ["b", "s11-l1"],
    ]
    for item_id, count in (("a", 2), ("b", 1)):
        summary = item_summary(res, item_id)
        assert (summary["launches"], summary["planned_launches"]) == (count, count)
        assert len(summary["superseded"]) == count
        assert {o["superseded_reason"] for o in summary["superseded"]} == {"scene_changed"}
        assert summary["scene_sha256"] != item_summary(first, item_id)["scene_sha256"] or (
            summary["goal_sha256"] != item_summary(first, item_id)["goal_sha256"]
        )
    new_rows = {(r["item_id"], r["seed"]): r for r in res["rows"]}
    old_rows = {(r["item_id"], r["seed"]): r for r in first["rows"]}
    for key, row in new_rows.items():
        current = item_summary(res, key[0])
        assert (row["scene_sha256"], row["goal_sha256"]) == (
            current["scene_sha256"],
            current["goal_sha256"],
        )
        assert row["scene_sha256"] != old_rows[key]["scene_sha256"] or (
            row["goal_sha256"] != old_rows[key]["goal_sha256"]
        )
    assert (out / "a" / "s1-l1-superseded-1" / "marker.txt").is_file()
    assert (out / "b" / "s11-l1-superseded-1" / "marker.txt").is_file()
    assert item_summary(res, "a")["majority_pass"] is True


def test_resume_supersedes_rows_of_launches_no_longer_planned(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2], launches_per_seed=2)]))
    assert len(results(tmp_path)["rows"]) == 4
    smaller = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1], launches_per_seed=2)])
    env.executor = FakeExecutor()
    assert run(tmp_path, smaller, "--resume") == 0
    res = results(tmp_path)
    summary = item_summary(res, "a")
    assert env.executor.calls == []
    assert [(r["seed"], r["launch"]) for r in res["rows"]] == [(1, 1), (1, 2)]
    assert (summary["launches"], summary["planned_launches"]) == (2, 2)
    assert sorted((o["seed"], o["launch"]) for o in summary["superseded"]) == [(2, 1), (2, 2)]
    assert {o["superseded_reason"] for o in summary["superseded"]} == {"unplanned"}
    assert all(o["evidence_moved_to"] is None for o in summary["superseded"])
    assert (tmp_path / "out" / "a" / "s2-l1").is_dir()  # evidence of unplanned rows is left alone
    assert summary["status"] == "completed" and summary["majority_pass"] is True


def test_validate_only_with_resume_moves_nothing(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    env.executor.script = {("a", 11, 1): [RuntimeError("down")]}
    run(tmp_path, items)
    before = (tmp_path / "out" / "results.json").read_text()
    assert run(tmp_path, items, "--resume", "--validate-only") == 0
    assert (tmp_path / "out" / "results.json").read_text() == before
    assert (tmp_path / "out" / "a" / "s11-l1").is_dir()
    assert not list((tmp_path / "out" / "a").glob("*-errored-*"))


def test_resume_still_refuses_an_unrelated_existing_evidence_dir(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    run(tmp_path, items)
    doc = results(tmp_path)
    doc["rows"] = doc["rows"][:1]  # the s2 launch lost its row but kept its directory
    (tmp_path / "out" / "results.json").write_text(json.dumps(doc))
    with pytest.raises(SystemExit, match="evidence directories already exist"):
        run(tmp_path, items, "--resume")


def test_resume_refuses_malformed_files(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    run(tmp_path, items)
    path = tmp_path / "out" / "results.json"
    good = results(tmp_path)
    for mutate in (
        lambda d: d["rows"][0].pop("seed"),
        lambda d: d.__setitem__("provenance", []),
        lambda d: d.__setitem__("items", {}),
        lambda d: d["items"][0].__setitem__("superseded", 3),
    ):
        doc = json.loads(json.dumps(good))
        mutate(doc)
        path.write_text(json.dumps(doc))
        with pytest.raises(SystemExit, match="cannot resume"):
            run(tmp_path, items, "--resume")


def test_resume_with_everything_done_launches_nothing(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    run(tmp_path, items)
    env.executor, env.built = FakeExecutor(), 0
    assert run(tmp_path, items, "--resume") == 0
    assert env.executor.calls == [] and env.built == 0
    assert len(results(tmp_path)["rows"]) == 1


def test_existing_results_without_resume_refused(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    run(tmp_path, items)
    before = (tmp_path / "out" / "results.json").read_text()
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        run(tmp_path, items)
    assert (tmp_path / "out" / "results.json").read_text() == before


def test_resume_refuses_other_lock_or_foreign_rows(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    run(tmp_path, items)
    other = items_file(tmp_path, [entry(tmp_path, "b")])
    with pytest.raises(SystemExit, match="rows of items not in this run"):
        run(tmp_path, other, "--resume")
    monkeypatch.setattr(runner, "runtime_lock_sha256", lambda: "cd" * 32)
    with pytest.raises(SystemExit, match="different runtime lock"):
        run(tmp_path, items, "--resume", lock="cd" * 32)


# ------------------------------------------------------------------------------------------ evidence dirs


def test_existing_evidence_dir_refuses_before_any_launch(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    stale = tmp_path / "out" / "a" / "s2-l1"
    stale.mkdir(parents=True)
    (stale / "old.txt").write_text("old")
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    with pytest.raises(SystemExit, match="evidence directories already exist"):
        run(tmp_path, items)
    assert env.built == 0 and env.executor.calls == []
    assert (stale / "old.txt").read_text() == "old" and not (
        tmp_path / "out" / "results.json"
    ).exists()


def test_run_launch_itself_refuses_an_existing_dir(tmp_path: Path, env: SimpleNamespace) -> None:
    (plan,) = runner.prepare(runner.load_items_file(items_file(tmp_path, [entry(tmp_path, "a")])))
    evidence = tmp_path / "out" / "a" / "s11-l1"
    evidence.mkdir(parents=True)
    with pytest.raises(SystemExit, match="refusing to reuse"):
        runner.run_launch(FakeExecutor(), plan, 11, 1, tmp_path / "out")


def test_kept_attempt_dir_never_overwrites(tmp_path: Path) -> None:
    evidence = tmp_path / "s1-l1"
    evidence.mkdir()
    (evidence / "n").write_text("new")
    taken = tmp_path / "s1-l1-attempt1-unity_crash"
    taken.mkdir()
    (taken / "n").write_text("older")
    moved = runner.keep_failed_attempt(evidence, 1, "unity_crash")
    assert moved == tmp_path / "s1-l1-attempt1-unity_crash-2" and not evidence.exists()
    assert (taken / "n").read_text() == "older" and (moved / "n").read_text() == "new"
    assert runner.keep_failed_attempt(evidence, 1, "unity_crash") is None


# ------------------------------------------------------------------------------------------ majority rule


def plan_for(planned: int) -> Any:
    item = runner.Item("a", "t", Path("s"), Path("g"), (1,), planned)
    return runner.Plan(
        item, None, {}, {}, None, {"rejected": False, "error": None}, runner.STATUS_READY
    )


def fake_rows(outcomes: list[bool | None]) -> list[dict[str, Any]]:
    """True/False: a verdict that passed/failed; None: a launch without a verdict."""
    return [
        {
            "item_id": "a",
            "seed": 1,
            "launch": n,
            "errored": p is None,
            "passed": p,
            "outcome": None if p is None else "x",
        }
        for n, p in enumerate(outcomes, 1)
    ]


@pytest.mark.parametrize(
    ("outcomes", "majority"),
    [
        ([True, True, False], True),
        ([True, False, False], False),
        ([True, False], False),  # 1 > 1.0 is false: a tie is not a majority
        ([True, True], True),
        ([False], False),
        ([True], True),
        # a launch without a verdict is not a failure and blocks the majority until it is re-run
        ([True, True, None], None),
        ([False, False, None], None),
        ([None], None),
    ],
)
def test_majority_rule(outcomes: list[bool | None], majority: bool | None) -> None:
    summary = runner.summarize(plan_for(len(outcomes)), fake_rows(outcomes))
    verdicts = [o for o in outcomes if o is not None]
    assert summary["launches"] == len(outcomes)
    assert summary["verdict_launches"] == len(verdicts)
    assert summary["passes"] == sum(verdicts)
    assert summary["errored"] == len(outcomes) - len(verdicts)
    assert summary["majority_pass"] is majority


def test_majority_is_null_until_every_planned_launch_has_a_verdict() -> None:
    summary = runner.summarize(plan_for(3), fake_rows([True, True]))
    assert summary["majority_pass"] is None and summary["status"] == "pending"
    assert runner.summarize(plan_for(1), [])["majority_pass"] is None


def test_summary_counts_only_planned_launches() -> None:
    rows = fake_rows([True, True, True])
    rows.append({**rows[0], "seed": 9})  # not planned
    summary = runner.summarize(plan_for(3), rows)
    assert (summary["launches"], summary["planned_launches"]) == (3, 3)


def test_majority_rule_end_to_end(tmp_path: Path, env: SimpleNamespace) -> None:
    env.executor.script = {
        ("a", 11, 2): [verification(ok=False)],
        ("b", 11, 1): [verification(ok=False)],
        ("b", 11, 3): [verification(ok=False)],
    }
    items = items_file(
        tmp_path,
        [entry(tmp_path, "a", launches_per_seed=3), entry(tmp_path, "b", launches_per_seed=3)],
    )
    run(tmp_path, items)
    res = results(tmp_path)
    a, b = item_summary(res, "a"), item_summary(res, "b")
    assert (a["passes"], a["majority_pass"]) == (2, True)
    assert (b["passes"], b["majority_pass"]) == (1, False)


# ------------------------------------------------------------------------------------------- torque parse

TORQUE_FIXTURE = "\n".join(
    json.dumps(row)
    for row in [
        {
            "type": "header",
            "limits": {
                "wheel_lf_nm": 20,
                "arm_shoulder_nm": 50,
                "arm_elbow_nm": 40,
                "finger_left_n": 20,
                "arm_x": 0,
            },
        },
        {
            "type": "frame",
            "frame": 1,
            "max_abs": {
                "wheel_lf_nm": 19.9,
                "arm_shoulder_nm": 50,
                "arm_elbow_nm": 10,
                "finger_left_n": 0.5,
            },
        },
        {
            "type": "frame",
            "frame": 2,
            "max_abs": {
                "wheel_lf_nm": 1,
                "arm_shoulder_nm": -49.5,
                "arm_elbow_nm": 20,
                "finger_left_n": 19.7,
            },
        },
        {
            "type": "frame",
            "frame": 3,
            "max_abs": {
                "wheel_lf_nm": 1,
                "arm_shoulder_nm": 30,
                "arm_elbow_nm": 39.2,
                "finger_left_n": 1,
            },
        },
        {"type": "frame", "frame": 4, "max_abs": {"arm_shoulder_nm": 48.9}},
    ]
)


def test_torque_summary_fixture(tmp_path: Path) -> None:
    path = tmp_path / "actuator_steps.jsonl"
    path.write_text(TORQUE_FIXTURE + "\n\n")
    summary = runner.torque_summary(path)
    assert summary is not None and set(summary) == {
        "arm_elbow_nm",
        "arm_shoulder_nm",
        "finger_left_n",
    }
    shoulder = summary["arm_shoulder_nm"]
    # frames 1 (50) and 2 (49.5 >= 49) are saturated; 48.9 and 30 are not
    assert (shoulder["limit"], shoulder["peak"], shoulder["peak_fraction"]) == (50, 50.0, 1.0)
    assert (shoulder["frames_ge_98pct"], shoulder["frames"]) == (2, 4)
    elbow = summary["arm_elbow_nm"]
    assert (elbow["peak"], elbow["peak_fraction"], elbow["frames_ge_98pct"]) == (39.2, 0.98, 1)
    finger = summary["finger_left_n"]
    assert (finger["peak"], finger["peak_fraction"], finger["frames_ge_98pct"]) == (19.7, 0.985, 1)


def test_torque_summary_missing_file_and_no_limit(tmp_path: Path) -> None:
    assert runner.torque_summary(tmp_path / "nope.jsonl") is None
    path = tmp_path / "a.jsonl"
    path.write_text('{"type":"frame","max_abs":{"arm_yaw_nm":3.0}}\n')
    assert runner.torque_summary(path) == {
        "arm_yaw_nm": {
            "limit": None,
            "peak": 3.0,
            "peak_fraction": None,
            "frames_ge_98pct": 0,
            "frames": 1,
        }
    }


@pytest.mark.parametrize(
    "text",
    [
        "{bad\n",
        "[1]\n",
        '{"type":"header","limits":[1]}\n',
        '{"type":"frame","max_abs":[1]}\n',
        '{"type":"frame","max_abs":{"arm_a":"x"}}\n',
        '{"type":"frame","max_abs":{"arm_a":true}}\n',
        '{"type":"frame","max_abs":{"arm_a":NaN}}\n',
    ],
)
def test_torque_summary_malformed(tmp_path: Path, text: str) -> None:
    path = tmp_path / "a.jsonl"
    path.write_text(text)
    with pytest.raises(ValueError):
        runner.torque_summary(path)


# ------------------------------------------------------------------------------------- mutants manifest


def make_mutants(tmp_path: Path) -> Path:
    out = tmp_path / "mut"
    mutants.generate(OPERATORS, out, ["pick_box_mass_set", "pick_box_mass_x10"], script=SCRIPT)
    return out


def test_mutants_input_end_to_end_with_real_contract(
    tmp_path: Path, real_contract_env: SimpleNamespace
) -> None:
    out_dir = make_mutants(tmp_path)
    manifest = json.loads((out_dir / "manifest.json").read_text())
    generated = [r for r in manifest["rows"] if r["status"] == "generated"]
    assert generated
    assert (
        runner.main(
            [
                "--mutants",
                str(out_dir),
                "--seeds",
                "11",
                "22",
                "--launches",
                "2",
                "--out",
                str(tmp_path / "out"),
                "--expect-runtime-lock-sha256",
                LOCK,
            ]
        )
        == 0
    )
    res = results(tmp_path)
    assert {i["item_id"] for i in res["items"]} == {r["mutant_id"] for r in generated}
    for row in generated:
        summary = item_summary(res, row["mutant_id"])
        assert (
            summary["task_id"] == "i27-s2-w1"
            and summary["meta"]["operator_id"] == row["operator_id"]
        )
        assert summary["seeds"] == [11, 22] and summary["planned_launches"] == 4
        assert summary["meta"]["manifest_contract"] == row["contract"]
        assert summary["contract"]["rejected"] == row["contract"]["rejected"]
        if row["contract"]["rejected"]:
            assert summary["status"] == "contract_rejected" and summary["launches"] == 0
        else:
            assert summary["status"] == "completed" and summary["launches"] == 4
    executed = {c["candidate"].candidate_id for c in real_contract_env.executor.calls}
    assert executed == {r["candidate_id"] for r in generated if not r["contract"]["rejected"]}


def test_mutants_never_skip_the_contract(
    tmp_path: Path, real_contract_env: SimpleNamespace
) -> None:
    out_dir = make_mutants(tmp_path)
    with pytest.raises(SystemExit):
        runner.main(
            [
                "--mutants",
                str(out_dir),
                "--out",
                str(tmp_path / "out"),
                "--expect-runtime-lock-sha256",
                LOCK,
                "--skip-contract",
            ]
        )
    items, _ = runner.load_mutant_items(out_dir, [11], 1)
    assert not any(item.skip_contract for item in items)
    runner.main(
        [
            "--mutants",
            str(out_dir),
            "--out",
            str(tmp_path / "out"),
            "--expect-runtime-lock-sha256",
            LOCK,
        ]
    )
    res = results(tmp_path)
    rejected = {i["item_id"] for i in res["items"] if i["contract"]["rejected"]}
    assert rejected
    assert {r["item_id"] for r in res["rows"]}.isdisjoint(rejected)
    assert all(i["contract"]["skipped"] is False for i in res["items"])


def test_mutants_manifest_validation(tmp_path: Path) -> None:
    out_dir = make_mutants(tmp_path)
    items, skipped = runner.load_mutant_items(out_dir, [5], 1)
    assert skipped == 0 and all(i.seeds == (5,) for i in items)
    manifest_path = out_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["rows"].append(
        {"mutant_id": "gone", "status": "not_applicable", "reason": "x", "contract": {}}
    )
    manifest_path.write_text(json.dumps(manifest))
    assert runner.load_mutant_items(out_dir, [5], 1)[1] == 1
    manifest["rows"].append(
        {"mutant_id": "no-scene", "status": "no_scene_edit", "reason": "x", "contract": {}}
    )
    manifest_path.write_text(json.dumps(manifest))
    assert runner.load_mutant_items(out_dir, [5], 1)[1] == 2
    assert "no-scene" not in {i.item_id for i in runner.load_mutant_items(out_dir, [5], 1)[0]}
    manifest["schema_version"] = "other"
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(runner.ItemsError):
        runner.load_mutant_items(out_dir, [5], 1)
    with pytest.raises(runner.ItemsError):
        runner.load_mutant_items(tmp_path / "nowhere", [5], 1)


def test_mutants_tampered_scene_is_refused(
    tmp_path: Path, real_contract_env: SimpleNamespace
) -> None:
    out_dir = make_mutants(tmp_path)
    scene_path = next(out_dir.glob("*/scene.json"))
    scene = json.loads(scene_path.read_text())
    scene["scene_id"] = scene["scene_id"] + "-edited"
    scene_path.write_text(json.dumps(scene))
    with pytest.raises(SystemExit, match="do not match the manifest"):
        runner.main(
            [
                "--mutants",
                str(out_dir),
                "--out",
                str(tmp_path / "out"),
                "--expect-runtime-lock-sha256",
                LOCK,
            ]
        )
    assert real_contract_env.built == 0


def test_only_filters_and_unknown_only_refused(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a"), entry(tmp_path, "b")])
    run(tmp_path, items, "--only", "b")
    assert [r["item_id"] for r in results(tmp_path)["rows"]] == ["b"]
    with pytest.raises(SystemExit, match="--only names no item"):
        run(tmp_path, items, "--only", "zzz", out="out2")


# ------------------------------------------------------------------------------------------ validate-only


def test_validate_only_builds_items_and_launches_nothing(
    tmp_path: Path, env: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    assert run(tmp_path, items, "--validate-only") == 0
    assert "2 launches to run" in capsys.readouterr().out
    assert env.built == 0 and env.executor.calls == [] and not (tmp_path / "out").exists()


def test_validate_only_still_enforces_preconditions(tmp_path: Path, env: SimpleNamespace) -> None:
    env.dirty = "?? UnityProjectV3/x"
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit):
        run(tmp_path, items, "--validate-only")


def test_unreadable_scene_or_unknown_task_fails_before_launch(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = entry(tmp_path, "a")
    broken = {**entry(tmp_path, "b"), "scene_path": "missing.json"}
    with pytest.raises(SystemExit, match="cannot read scene"):
        run(tmp_path, items_file(tmp_path, [good, broken]))
    assert env.built == 0 and env.executor.calls == []

    def unknown(task_id: str) -> Any:
        raise SystemExit(f"no usable base task has id {task_id!r}")

    monkeypatch.setattr(runner, "find_task", unknown)
    with pytest.raises(SystemExit, match="no usable base task"):
        run(tmp_path, items_file(tmp_path, [good]))
    assert env.built == 0


# ------------------------------------------------------------------------- final review: provenance gate


@pytest.mark.parametrize(
    "bad",
    [
        {"dirty": True},
        {"dirty": None},
        {"git_head": None},
        {"verify_v3_tree": None},
        {"scenelab_tree": None},
        {"config_tree": None},
        {"repo_root": None},
    ],
)
def test_dirty_or_unidentified_checkout_refuses_before_any_launch(
    tmp_path: Path, env: SimpleNamespace, bad: dict[str, Any]
) -> None:
    env.source = clean_source(**bad)
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    with pytest.raises(SystemExit, match="refusing to run"):
        run(tmp_path, items)
    assert env.built == 0 and env.executor.calls == [] and not (tmp_path / "out").exists()
    with pytest.raises(SystemExit, match="refusing to run"):
        run(tmp_path, items, "--validate-only")


def test_results_record_the_full_provenance(tmp_path: Path, env: SimpleNamespace) -> None:
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    assert results(tmp_path)["provenance"] == clean_source()


def test_resume_requires_the_same_git_head(tmp_path: Path, env: SimpleNamespace) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    env.executor.script = {("a", 2, 1): [RuntimeError("down")]}
    run(tmp_path, items)
    before = (tmp_path / "out" / "results.json").read_text()
    env.source = clean_source(git_head="e" * 40)  # same trees, different commit
    env.executor = FakeExecutor()
    with pytest.raises(SystemExit, match="different git HEAD"):
        run(tmp_path, items, "--resume")
    assert env.executor.calls == [] and (tmp_path / "out" / "results.json").read_text() == before
    env.source = clean_source()
    assert run(tmp_path, items, "--resume") == 0
    assert item_summary(results(tmp_path), "a")["majority_pass"] is True


def test_resume_refuses_an_earlier_results_without_a_git_head(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    run(tmp_path, items)
    path = tmp_path / "out" / "results.json"
    doc = results(tmp_path)
    doc["provenance"]["git_head"] = None
    path.write_text(json.dumps(doc))
    with pytest.raises(SystemExit, match="different git HEAD"):
        run(tmp_path, items, "--resume")


# --------------------------------------------------------------------- final review: per-launch recheck


def test_unity_project_dirtied_mid_run_stops_before_the_next_launch(
    tmp_path: Path, env: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    def dirty_it(kwargs: dict[str, Any]) -> None:
        env.dirty = " M UnityProjectV3/Assets/Foo.cs"

    env.executor.script = {("a", 11, 1): [dirty_it]}
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[11, 22, 33])])
    assert run(tmp_path, items) == runner.EXIT_PRECONDITION_CHANGED != 0
    assert [Path(c["evidence_dir"]).name for c in env.executor.calls] == ["s11-l1"]
    res = results(tmp_path)
    assert [r["seed"] for r in res["rows"]] == [11]  # results.json written with what ran
    assert item_summary(res, "a")["status"] == "pending"
    err = capsys.readouterr().err
    assert "stopping before launch" in err and "UnityProjectV3 has uncommitted changes" in err
    assert not (tmp_path / "out" / "a" / "s22-l1").exists()


def test_runtime_lock_changed_mid_run_stops_before_the_next_launch(
    tmp_path: Path, env: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    def change_lock(kwargs: dict[str, Any]) -> None:
        env.lock = "cd" * 32

    env.executor.script = {("a", 22, 1): [change_lock]}
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[11, 22, 33])])
    assert run(tmp_path, items) == runner.EXIT_PRECONDITION_CHANGED
    assert [Path(c["evidence_dir"]).name for c in env.executor.calls] == ["s11-l1", "s22-l1"]
    assert [r["seed"] for r in results(tmp_path)["rows"]] == [11, 22]
    err = capsys.readouterr().err
    assert "changed from " + LOCK in err and "cd" * 32 in err


def test_git_failure_mid_run_stops_before_the_next_launch(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def break_git(kwargs: dict[str, Any]) -> None:
        def broken() -> str:
            raise subprocess.CalledProcessError(128, "git")

        monkeypatch.setattr(runner, "unity_project_status", broken)

    env.executor.script = {("a", 11, 1): [break_git]}
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[11, 22])])
    assert run(tmp_path, items) == runner.EXIT_PRECONDITION_CHANGED
    assert len(env.executor.calls) == 1


def test_precondition_is_checked_before_the_first_launch_too(
    tmp_path: Path, env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = {"n": 0}

    def status() -> str:
        calls["n"] += 1
        return "" if calls["n"] == 1 else "?? UnityProjectV3/x"  # clean at start, dirty at launch 1

    monkeypatch.setattr(runner, "unity_project_status", status)
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    assert run(tmp_path, items) == runner.EXIT_PRECONDITION_CHANGED
    assert env.executor.calls == [] and results(tmp_path)["rows"] == []


def test_recheck_runs_before_every_launch(tmp_path: Path, env: SimpleNamespace) -> None:
    seen = {"n": 0}
    original = runner.precondition_problem

    def counting(expected: str) -> str | None:
        seen["n"] += 1
        return original(expected)

    runner.precondition_problem = counting  # type: ignore[assignment]
    try:
        run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2, 3])]))
    finally:
        runner.precondition_problem = original  # type: ignore[assignment]
    assert seen["n"] == 3


# --------------------------------------------------------------------- final review: resume with --only


def test_resume_with_only_carries_the_other_items_history_and_rows_unchanged(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a"), entry(tmp_path, "b")])
    env.executor.script = {("a", 11, 1): [RuntimeError("down")]}
    run(tmp_path, items)
    env.executor = FakeExecutor()
    run(tmp_path, items, "--resume")  # a is re-run; its errored attempt is now superseded history
    before = results(tmp_path)
    (old,) = item_summary(before, "a")["superseded"]
    assert old["superseded_reason"] == "errored"

    # now b grows a seed and only b is resumed; a's entry (history included) and rows are written back as is
    items = items_file(tmp_path, [entry(tmp_path, "a"), entry(tmp_path, "b", seeds=[11, 22])])
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume", "--only", "b") == 0
    assert [Path(c["evidence_dir"]).parts[-2:] for c in env.executor.calls] == [("b", "s22-l1")]
    after = results(tmp_path)
    assert item_summary(after, "a") == item_summary(before, "a")
    assert item_summary(after, "a")["superseded"] == [old]
    assert [r for r in after["rows"] if r["item_id"] == "a"] == [
        r for r in before["rows"] if r["item_id"] == "a"
    ]
    assert [i["item_id"] for i in after["items"]] == ["a", "b"]
    assert item_summary(after, "b")["launches"] == 2
    assert sorted((r["item_id"], r["seed"]) for r in after["rows"]) == [
        ("a", 11),
        ("b", 11),
        ("b", 22),
    ]


def test_resume_with_only_keeps_an_item_that_only_has_superseded_records(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a"), entry(tmp_path, "b")])
    env.executor.script = {("a", 11, 1): [RuntimeError("down")]}
    run(tmp_path, items, "--max-consecutive-errors", "1")  # a errored; b never launched
    # the earlier file holds an errored row of a and nothing of b; resume only b
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume", "--only", "b") == 0
    res = results(tmp_path)
    assert [(r["item_id"], r["errored"]) for r in res["rows"]] == [("a", True), ("b", False)]
    assert (
        item_summary(res, "a")["errored"] == 1 and item_summary(res, "a")["status"] == "incomplete"
    )
    # and a later full resume still sees a's errored row, supersedes it and re-runs it
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert item_summary(results(tmp_path), "a")["superseded"][0]["superseded_reason"] == "errored"


def test_resume_with_only_still_refuses_rows_of_items_outside_the_run(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    run(tmp_path, items_file(tmp_path, [entry(tmp_path, "a")]))
    other = items_file(tmp_path, [entry(tmp_path, "b"), entry(tmp_path, "c")])
    with pytest.raises(SystemExit, match="rows of items not in this run"):
        run(tmp_path, other, "--resume", "--only", "b")


# ------------------------------------------------------------------ hand-written control scene (F-PX1)


@pytest.fixture(scope="module")
def s8_scene() -> dict[str, Any]:
    _, scene, _ = mutants.load_base("i27-s8-w1")
    return scene


def write_control(tmp_path: Path, scene: dict[str, Any], name: str = "control.json") -> Path:
    """A valid V3 control scene (the s8 reference, normalised as the executor normalises it) on disk."""
    path = tmp_path / name
    path.write_text(json.dumps(scene), encoding="utf-8")
    return path


@pytest.fixture
def cap8(env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(
        runner, "find_task", lambda task_id: SimpleNamespace(task_id=task_id, capability=8)
    )
    return env


def test_control_scene_path_is_optional_and_resolved_from_the_items_file(tmp_path: Path) -> None:
    good = {"item_id": "a", "task_id": "t", "scene_path": "s", "goal_path": "g", "seeds": [1]}
    raw = {
        "items": [
            good,
            {**good, "item_id": "b", "control_scene_path": "b/control.json"},
            {**good, "item_id": "c", "control_scene_path": "/abs/control.json"},
        ]
    }
    a, b, c = runner.parse_items(raw, tmp_path)
    assert a.control_scene_path is None
    assert b.control_scene_path == tmp_path / "b" / "control.json"
    assert c.control_scene_path == Path("/abs/control.json")


@pytest.mark.parametrize("value", ["", 3, None, ["x"]])
def test_control_scene_path_must_be_a_non_empty_string(tmp_path: Path, value: Any) -> None:
    good = {"item_id": "a", "task_id": "t", "scene_path": "s", "goal_path": "g", "seeds": [1]}
    with pytest.raises(runner.ItemsError, match="control_scene_path"):
        runner.parse_items({"items": [{**good, "control_scene_path": value}]}, tmp_path)


def test_a_missing_control_file_fails_before_any_launch(
    tmp_path: Path, cap8: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", control_scene_path="nope.json")])
    with pytest.raises(SystemExit, match="control scene"):
        run(tmp_path, items)
    assert cap8.executor.calls == [] and not (tmp_path / "out").exists()


def test_a_control_whose_sha_differs_from_the_meta_is_refused(
    tmp_path: Path, cap8: SimpleNamespace, s8_scene: dict[str, Any]
) -> None:
    write_control(tmp_path, s8_scene)
    items = items_file(
        tmp_path,
        [
            entry(
                tmp_path,
                "a",
                control_scene_path="control.json",
                meta={"control_scene_sha256": "0" * 64},
            )
        ],
    )
    with pytest.raises(SystemExit, match="control_scene_sha256"):
        run(tmp_path, items)
    assert cap8.executor.calls == []


def test_a_control_on_a_task_below_capability_five_is_refused(
    tmp_path: Path, env: SimpleNamespace, s8_scene: dict[str, Any]
) -> None:
    write_control(tmp_path, s8_scene)
    items = items_file(tmp_path, [entry(tmp_path, "a", control_scene_path="control.json")])
    with pytest.raises(SystemExit, match="capability"):
        run(tmp_path, items)
    assert env.executor.calls == []


def test_an_invalid_or_unnormalised_control_is_refused(
    tmp_path: Path, cap8: SimpleNamespace, s8_scene: dict[str, Any]
) -> None:
    (tmp_path / "bad.json").write_text(json.dumps({"capability": 8}), encoding="utf-8")
    items = items_file(tmp_path, [entry(tmp_path, "a", control_scene_path="bad.json")])
    with pytest.raises(SystemExit, match="not a valid V3 scene"):
        run(tmp_path, items)
    shuffled = json.loads(json.dumps(s8_scene))
    car = next(a for a in shuffled["actors"] if a["actor_id"] == "car")
    car["capability"]["actions"] = list(reversed(car["capability"]["actions"]))
    write_control(tmp_path, shuffled, "shuffled.json")
    items = items_file(tmp_path, [entry(tmp_path, "b", control_scene_path="shuffled.json")])
    with pytest.raises(SystemExit, match="normal form"):
        run(tmp_path, items, out="out2")
    assert cap8.executor.calls == []


def test_the_control_goes_to_the_executor_only_when_the_item_sets_one(
    tmp_path: Path, cap8: SimpleNamespace, s8_scene: dict[str, Any]
) -> None:
    write_control(tmp_path, s8_scene)
    sha = hash_json(s8_scene)
    items = items_file(
        tmp_path,
        [
            entry(
                tmp_path,
                "a",
                seeds=[11, 22],
                control_scene_path="control.json",
                meta={"control_scene_sha256": sha},
            ),
            entry(tmp_path, "b"),
        ],
    )
    assert run(tmp_path, items) == 0
    by_item = {Path(c["evidence_dir"]).parent.name: c for c in cap8.executor.calls}
    assert by_item["a"]["control_scene"] == s8_scene
    assert "control_scene" not in by_item["b"]
    res = results(tmp_path)
    for row in res["rows"]:
        if row["item_id"] == "a":
            assert row["control_scene_sha256"] == sha
        else:
            assert "control_scene_sha256" not in row
    a, b = item_summary(res, "a"), item_summary(res, "b")
    assert a["control_scene_sha256"] == sha
    assert a["control_scene_path"] == str(tmp_path / "control.json")
    assert "control_scene_sha256" not in b and "control_scene_path" not in b


def test_an_item_without_a_control_writes_the_same_keys_as_before(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a")])
    assert run(tmp_path, items) == 0
    res = results(tmp_path)
    assert set(res["rows"][0]) == {
        "item_id", "task_id", "seed", "launch", "scene_sha256", "goal_sha256", "candidate_id",
        "started_at", "evidence", "attempts", "infra_retries", "kept_attempt_dirs", "outcome",
        "failed_predicates", "compile_fidelity", "safety_violation", "control_outcome", "error",
        "worker_s", "errored", "passed", "pick_place_phase", "arm_target_reachable", "torques",
        "wall_s",
    }  # fmt: skip
    assert set(item_summary(res, "a")) == {
        "item_id", "task_id", "scene_path", "goal_path", "scene_sha256", "goal_sha256",
        "candidate_id", "seeds", "launches_per_seed", "planned_launches", "meta", "contract",
        "status", "launches", "verdict_launches", "passes", "verdicts_with_error", "errored",
        "majority_pass", "superseded",
    }  # fmt: skip
    assert set(env.executor.calls[0]) == {
        "task", "candidate", "seed", "purpose", "evidence_dir", "goal",
    }  # fmt: skip


def test_resume_supersedes_rows_when_the_control_changes(
    tmp_path: Path, cap8: SimpleNamespace, s8_scene: dict[str, Any]
) -> None:
    write_control(tmp_path, s8_scene)
    items = items_file(
        tmp_path, [entry(tmp_path, "a", seeds=[1, 2], control_scene_path="control.json")]
    )
    run(tmp_path, items)
    first = results(tmp_path)
    changed_control = json.loads(json.dumps(s8_scene))
    protected = next(h for h in changed_control["hazards"] if h["kind"] == "protected_actor")
    protected["path"][-1]["x"] = 3.0
    write_control(tmp_path, changed_control)
    cap8.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    res = results(tmp_path)
    assert len(cap8.executor.calls) == 2
    summary = item_summary(res, "a")
    assert {o["superseded_reason"] for o in summary["superseded"]} == {"scene_changed"}
    assert len(summary["superseded"]) == 2
    new_sha = hash_json(changed_control)
    assert (
        summary["control_scene_sha256"]
        == new_sha
        != item_summary(first, "a")["control_scene_sha256"]
    )
    assert {r["control_scene_sha256"] for r in res["rows"]} == {new_sha}
    # unchanged control: a second resume keeps every row
    cap8.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert cap8.executor.calls == []


def test_resume_of_rows_without_a_control_is_unaffected(
    tmp_path: Path, env: SimpleNamespace
) -> None:
    items = items_file(tmp_path, [entry(tmp_path, "a", seeds=[1, 2])])
    run(tmp_path, items)
    env.executor = FakeExecutor()
    assert run(tmp_path, items, "--resume") == 0
    assert env.executor.calls == [] and item_summary(results(tmp_path), "a")["superseded"] == []
