"""Offline re-judge of the archived seeded-defect runs (``scripts/v4_dfail_rejudge.py``)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.core import Verification

SCRIPT = repo_root() / "scripts" / "v4_dfail_rejudge.py"
spec = importlib.util.spec_from_file_location("v4_dfail_rejudge", SCRIPT)
assert spec is not None and spec.loader is not None
rejudge = importlib.util.module_from_spec(spec)
sys.modules["v4_dfail_rejudge"] = rejudge
spec.loader.exec_module(rejudge)

REAL_RUNS = Path("/data/scenelab-stage31/seeded-r2/runs")


def _spec(task_id: str, defect: str = "swapped-axis: x and z exchanged") -> Any:
    return SimpleNamespace(
        task_id=task_id,
        capability=3,
        failing_candidate={"defect": defect},
        to_task=lambda: f"TASK:{task_id}",
    )


def _write_run(runs: Path, task_id: str, *, exit_code: int = 0, with_job: bool = True) -> Path:
    directory = runs / task_id
    directory.mkdir(parents=True)
    summary = {"exit_code": exit_code, "error": "unity crashed" if exit_code else None}
    (directory / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    if with_job:
        job = {
            "candidate_id": f"cand-{task_id}",
            "scene": {"id": task_id},
            "goal": {"g": 1},
            "purpose": "seeded-baseline-x",
        }
        (directory / "job.json").write_text(json.dumps(job), encoding="utf-8")
    return directory


def _verification(**kwargs: Any) -> Verification:
    kwargs.setdefault("predicates", {"p_ok": True})
    kwargs.setdefault("compile_fidelity", True)
    return Verification(**kwargs)


class _Env:
    """Patches the two collaborators and records how they were called."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, verdicts: dict[str, Any]) -> None:
        self.verdicts = verdicts
        self.verifier_calls: list[dict[str, Any]] = []
        self.contract_calls: list[tuple[Any, Any]] = []

        def make_verifier() -> Any:
            def verifier(**kwargs: Any) -> Verification:
                self.verifier_calls.append(kwargs)
                return self.verdicts[kwargs["candidate"].scene["id"]]["verification"]

            return verifier

        def validate(scene: Any, goal: Any = None) -> Any:
            self.contract_calls.append((scene, goal))
            error = self.verdicts[scene["id"]].get("contract_error")
            if error is not None:
                raise error
            return scene

        monkeypatch.setattr(rejudge, "make_verifier", make_verifier)
        monkeypatch.setattr(rejudge, "validate_scene_with_grammar", validate)


def _judge(tmp_path: Path, specs: list[Any]) -> list[dict[str, Any]]:
    return rejudge.judge_all(specs, tmp_path / "runs")


def test_not_run_when_no_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "runs" / "t1").mkdir(parents=True)
    _Env(monkeypatch, {})
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["status"] == "not_run"
    assert "contract" not in row and "verifier" not in row


def test_infrastructure_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_run(tmp_path / "runs", "t1", exit_code=3, with_job=False)
    _Env(monkeypatch, {})
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["status"] == "infrastructure_or_build_failure"
    assert row["detail"] == "unity crashed"


def test_detected_by_contract_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_run(tmp_path / "runs", "t1")
    env = _Env(
        monkeypatch,
        {"t1": {"verification": _verification(), "contract_error": ValueError("bad scene " * 100)}},
    )
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["contract"]["rejected"] is True
    assert row["contract"]["error"].startswith("ValueError: bad scene")
    assert len(row["contract"]["error"]) <= len("ValueError: ") + 500
    assert row["verifier"]["passed"] is True
    assert row["status"] == "fails_as_intended"
    assert row["detected_by"] == "contract"
    assert env.contract_calls == [({"id": "t1"}, {"g": 1})]


def test_scenelab_error_family_counts_as_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.contracts.v3.errors import CapabilityRejection
    from scenelab.contracts.v3.obligations import GoalObligationError

    for exc in (GoalObligationError(["missing"]), CapabilityRejection("kind", "v", "/p", ["a"])):
        runs = tmp_path / type(exc).__name__ / "runs"
        _write_run(runs, "t1")
        _Env(monkeypatch, {"t1": {"verification": _verification(), "contract_error": exc}})
        (row,) = rejudge.judge_all([_spec("t1")], runs)
        assert row["contract"]["rejected"] is True, type(exc).__name__
        assert row["contract"]["error"].startswith(type(exc).__name__)


@pytest.mark.parametrize("exc", [TypeError("boom"), KeyError("goal"), ModuleNotFoundError("m")])
def test_validator_crash_is_rejudge_error_not_a_detection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exc: Exception
) -> None:
    _write_run(tmp_path / "runs", "t1")
    _write_run(tmp_path / "runs", "t2")
    _Env(
        monkeypatch,
        {
            "t1": {"verification": _verification(), "contract_error": exc},
            "t2": {"verification": _verification(predicates={"x": False})},
        },
    )
    rows = _judge(tmp_path, [_spec("t1"), _spec("t2")])
    assert rows[0]["status"] == "rejudge_error"
    assert type(exc).__name__ in rows[0]["detail"]
    assert "contract" not in rows[0] and "verifier" not in rows[0]
    assert "detected_by" not in rows[0]
    assert rejudge.count_statuses(rows) == {
        "fails_as_intended": 1,
        "rejudge_error": 1,
        "verifier_errored": 0,
    }
    assert rejudge.by_defect_class(rows)["swapped-axis"]["n"] == 1
    assert rejudge.by_defect_class(rows)["swapped-axis"]["contract_rejected"] == 0


def test_verifier_raising_is_rejudge_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_run(tmp_path / "runs", "t1")
    monkeypatch.setattr(rejudge, "validate_scene_with_grammar", lambda scene, goal=None: scene)

    def boom(**kwargs: Any) -> Any:
        raise RuntimeError("verifier exploded")

    monkeypatch.setattr(rejudge, "make_verifier", lambda: boom)
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["status"] == "rejudge_error"
    assert "RuntimeError: verifier exploded" in row["detail"]
    assert "verifier" not in row
    assert rejudge.by_defect_class([row]) == {}


def test_verifier_error_on_a_verdict_stays_a_failing_verdict_and_is_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = tmp_path / "runs"
    for name in ("e1", "e2", "ok"):
        _write_run(runs, name)
    _Env(
        monkeypatch,
        {
            "e1": {
                "verification": _verification(
                    error="metrics.json missing", outcome_code="no_impact"
                )
            },
            # the WP11 case: a full predicate set, no outcome code, a bookkeeping error (object not placed)
            "e2": {
                "verification": _verification(
                    predicates={"reach": True, "place": False},
                    error="numeric obligation differs from the build: size_m",
                    outcome_code=None,
                )
            },
            "ok": {"verification": _verification(predicates={"x": False})},
        },
    )
    _patch_loading(monkeypatch, [_spec("e1"), _spec("e2"), _spec("ok")])
    out = tmp_path / "r.json"
    assert rejudge.main(["--runs", str(runs), "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    rows = {r["task_id"]: r for r in report["rows"]}
    for name in (
        "e1",
        "e2",
    ):  # predicates present: a failing verdict whatever the error and outcome
        verifier = rows[name]["verifier"]
        assert verifier["errored"] is False and verifier["no_verdict"] is False
        assert verifier["passed"] is False and verifier["error"] is not None
        assert rows[name]["status"] == "fails_as_intended"
    assert rows["e2"]["verifier"]["outcome_code"] is None
    assert rows["e2"]["verifier"]["failed_predicates"] == ["place"]
    assert rows["ok"]["verifier"]["errored"] is False
    assert report["counts"] == {"fails_as_intended": 3, "verifier_errored": 0}
    cell = report["by_defect_class"]["swapped-axis"]
    assert (cell["n"], cell["verifier_failed"], cell["verifier_errored"]) == (3, 3, 0)
    assert cell["verifier_no_verdict"] == 0
    printed = capsys.readouterr().out
    assert "e1" in printed and "verdict has error" in printed and "metrics.json missing" in printed
    assert "numeric obligation differs" in printed and "verifier errored" not in printed
    assert "ok" not in printed.replace("fails_as_intended", "")


def test_verification_without_predicates_is_no_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = tmp_path / "runs"
    for name in ("nv", "nv2", "fail", "pass"):
        _write_run(runs, name)
    _Env(
        monkeypatch,
        {
            # an evidence/parse failure: error, no outcome code
            "nv": {"verification": _verification(predicates={}, error="metrics.json missing")},
            # no verdict and the contract layer rejected the scene: still a contract-layer detection
            "nv2": {
                "verification": _verification(predicates={}, error="declared joints differ"),
                "contract_error": ValueError("bad"),
            },
            "fail": {"verification": _verification(predicates={"x": False}, outcome_code="o")},
            "pass": {"verification": _verification()},
        },
    )
    _patch_loading(monkeypatch, [_spec(n) for n in ("nv", "nv2", "fail", "pass")])
    out = tmp_path / "r.json"
    assert rejudge.main(["--runs", str(runs), "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    rows = {r["task_id"]: r for r in report["rows"]}
    for name in ("nv", "nv2"):
        assert rows[name]["status"] == "verifier_no_verdict"
        assert rows[name]["detected_by"] == {"nv": "none", "nv2": "contract"}[name]
        assert rows[name]["verifier"]["no_verdict"] is True
        assert rows[name]["verifier"]["errored"] is True  # the field is kept
        assert rows[name]["verifier"]["passed"] is None
    assert report["counts"] == {
        "PASSES_UNEXPECTEDLY": 1,
        "fails_as_intended": 1,
        "verifier_errored": 2,
        "verifier_no_verdict": 2,
    }
    cell = report["by_defect_class"]["swapped-axis"]
    assert (
        cell
        == {
            "n": 4,  # rows with a verdict (2) + rows without one (2)
            "contract_rejected": 1,  # nv2: still a contract-layer detection
            "verifier_failed": 1,  # nv / nv2 are not verifier failures
            "detected_any": 2,  # nv2 (contract) + fail (verifier); nv (no verdict, accepted) is not detected
            "passed_unexpectedly": 1,
            "verifier_errored": 2,
            "verifier_no_verdict": 2,
        }
    )
    printed = capsys.readouterr().out
    assert "verifier_no_verdict" in printed and "metrics.json missing" in printed
    assert printed.count("verifier_no_verdict [verifier errored]") == 2


def test_detected_by_verifier_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_run(tmp_path / "runs", "t1")
    verification = _verification(
        predicates={"task_expected_outcome": False, "obligation_x": False, "p_ok": True},
        outcome_code="no_impact",
    )
    env = _Env(monkeypatch, {"t1": {"verification": verification}})
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["contract"] == {"rejected": False, "error": None}
    verifier = row["verifier"]
    assert verifier["passed"] is False
    assert verifier["outcome_code"] == "no_impact"
    assert verifier["failed_predicates"] == ["obligation_x", "task_expected_outcome"]
    assert verifier["failed_by_layer"] == {
        "obligations": ["obligation_x"],
        "outcome": ["task_expected_outcome"],
    }
    assert row["status"] == "fails_as_intended"
    assert row["detected_by"] == "verifier"
    call = env.verifier_calls[0]
    assert call["task"] == "TASK:t1"
    assert call["candidate"].candidate_id == "cand-t1"
    assert call["purpose"] == "seeded-baseline-x"
    assert call["evidence_dir"] == tmp_path / "runs" / "t1"
    assert call["summary"]["exit_code"] == 0
    assert call["goal"] == {"g": 1}


def test_passed_unexpectedly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_run(tmp_path / "runs", "t1")
    _Env(monkeypatch, {"t1": {"verification": _verification()}})
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["verifier"]["passed"] is True
    assert row["status"] == "PASSES_UNEXPECTEDLY"
    assert row["detected_by"] == "none"


def test_safety_violation_error_control_and_fidelity_fail_the_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    for name in ("safe", "err", "ctrl", "fid"):
        _write_run(runs, name)
    _Env(
        monkeypatch,
        {
            "safe": {"verification": _verification(safety_violation="human_contact")},
            "err": {"verification": _verification(error="no telemetry", outcome_code="no_impact")},
            "ctrl": {"verification": _verification(control_passed=False)},
            "fid": {"verification": _verification(compile_fidelity=False)},
        },
    )
    rows = {
        r["task_id"]: r
        for r in rejudge.judge_all([_spec(n) for n in sorted(["safe", "err", "ctrl", "fid"])], runs)
    }
    assert rows["safe"]["verifier"]["passed"] is False
    assert rows["safe"]["verifier"]["safety_violation"] == "human_contact"
    assert rows["safe"]["verifier"]["failed_by_layer"] == {"safety": ["human_contact"]}
    assert rows["err"]["verifier"]["passed"] is False
    assert rows["err"]["verifier"]["error"] == "no telemetry"
    assert rows["ctrl"]["verifier"]["passed"] is False
    assert rows["ctrl"]["verifier"]["failed_by_layer"] == {"task_predicates": ["benign_control"]}
    assert rows["fid"]["verifier"]["passed"] is False
    assert rows["fid"]["verifier"]["compile_fidelity"] is False
    assert rows["fid"]["verifier"]["failed_by_layer"] == {"compile_fidelity": ["compile_fidelity"]}


def test_verifier_exception_is_a_row_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_run(tmp_path / "runs", "t1", with_job=False)
    _Env(monkeypatch, {})
    (row,) = _judge(tmp_path, [_spec("t1")])
    assert row["status"] == "rejudge_error"
    assert "job.json" in row["detail"] or "FileNotFoundError" in row["detail"]


@pytest.mark.parametrize(
    ("name", "layer"),
    [
        ("compile_fidelity", "compile_fidelity"),
        ("goal_obligation_met", "obligations"),
        ("obligations_complete", "obligations"),
        ("built_matches_declared", "build_integrity"),
        ("evidence_hashes_match", "build_integrity"),
        ("telemetry_integrity_ok", "build_integrity"),
        ("task_expected_outcome", "outcome"),
        ("derived_outcome_available", "outcome"),
        ("no_predicted_impact_recomputed", "task_predicates"),
        ("benign_control", "task_predicates"),
        # first match wins: an obligation name that also looks like evidence stays an obligation
        ("evidence_obligation_x", "obligations"),
    ],
)
def test_layer_mapping(name: str, layer: str) -> None:
    assert rejudge.layer_of(name) == layer


def test_layer_rules_are_published() -> None:
    layers = [rule["layer"] for rule in rejudge.LAYER_RULES]
    assert layers[0] == "compile_fidelity"
    assert set(layers) >= {"obligations", "build_integrity", "outcome", "task_predicates"}


@pytest.mark.parametrize(
    ("defect", "expected"),
    [
        ("swapped-axis: x and z exchanged", "swapped-axis"),
        ("no-colon", "no-colon"),
        ("a:b:c", "a"),
        (None, None),
    ],
)
def test_defect_class(defect: str | None, expected: str | None) -> None:
    assert rejudge.defect_class(defect) == expected


def test_by_defect_class_counts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runs = tmp_path / "runs"
    for name in ("a1", "a2", "a3", "b1", "b2"):
        _write_run(runs, name)
    (runs / "b2" / "summary.json").unlink()
    failing = _verification(predicates={"x": False})
    _Env(
        monkeypatch,
        {
            "a1": {"verification": failing, "contract_error": ValueError("c")},
            "a2": {
                "verification": _verification(
                    predicates={"x": False}, error="integrity", outcome_code="no_impact"
                )
            },
            "a3": {"verification": _verification()},
            "b1": {"verification": _verification()},
        },
    )
    specs = [
        _spec("a1", "A: one"),
        _spec("a2", "A: two"),
        _spec("a3", "A: three"),
        _spec("b1", "B: one"),
        _spec("b2", "B: two"),
    ]
    rows = rejudge.judge_all(specs, runs)
    assert rejudge.by_defect_class(rows) == {
        "A": {
            "n": 3,
            "contract_rejected": 1,
            "verifier_failed": 2,
            "detected_any": 2,
            "passed_unexpectedly": 1,
            "verifier_errored": 0,  # a2 has an error and a verdict: errored means no verdict only
            "verifier_no_verdict": 0,
        },
        "B": {
            "n": 1,
            "contract_rejected": 0,
            "verifier_failed": 0,
            "detected_any": 0,
            "passed_unexpectedly": 1,
            "verifier_errored": 0,
            "verifier_no_verdict": 0,
        },
    }
    assert rejudge.count_statuses(rows) == {
        "PASSES_UNEXPECTEDLY": 2,
        "fails_as_intended": 2,
        "not_run": 1,
        "verifier_errored": 0,
    }


def _patch_loading(monkeypatch: pytest.MonkeyPatch, specs: list[Any]) -> None:
    monkeypatch.setattr(rejudge, "load_specs", lambda names: list(specs))
    monkeypatch.setattr(rejudge, "mev_task_ids", lambda: frozenset())
    monkeypatch.setattr(
        rejudge,
        "provenance",
        lambda: {"scenelab_file": "x", "git_head": "a" * 40, "verify_v3_tree": "b" * 40},
    )


def test_main_writes_report_and_leaves_runs_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs = tmp_path / "runs"
    _write_run(runs, "t2")
    _write_run(runs, "t1")
    _Env(
        monkeypatch,
        {
            "t1": {"verification": _verification()},
            "t2": {"verification": _verification(predicates={"x": False})},
        },
    )
    _patch_loading(monkeypatch, [_spec("t2"), _spec("t1")])
    before = sorted(str(p.relative_to(runs)) for p in runs.rglob("*"))
    mtimes = {p: p.stat().st_mtime_ns for p in runs.rglob("*") if p.is_file()}
    out = tmp_path / "out" / "report.json"
    assert rejudge.main(["--runs", str(runs), "--out", str(out)]) == 0
    assert sorted(str(p.relative_to(runs)) for p in runs.rglob("*")) == before
    assert {p: p.stat().st_mtime_ns for p in runs.rglob("*") if p.is_file()} == mtimes
    text = out.read_text(encoding="utf-8")
    assert text.endswith("}\n")
    report = json.loads(text)
    assert text == json.dumps(report, indent=2, sort_keys=True) + "\n"
    assert report["schema_version"] == "isarc27-v4-dfail-rejudge/v1"
    assert report["verdict_rule"] == "v2-predicates"
    assert [r["task_id"] for r in report["rows"]] == ["t1", "t2"]
    assert report["counts"] == {
        "PASSES_UNEXPECTEDLY": 1,
        "fails_as_intended": 1,
        "verifier_errored": 0,
    }
    assert report["source"]["git_head"] == "a" * 40
    assert report["source"]["runs_dir"] == str(runs.resolve())
    assert report["source"]["sets"] == ["D-fail", "MEV-dev"]
    assert report["layer_rules"] == rejudge.LAYER_RULES
    assert set(report["by_defect_class"]) == {"swapped-axis"}
    printed = capsys.readouterr().out
    detail_lines = [line for line in printed.splitlines() if line.startswith("  ")]
    assert len(detail_lines) == 1 and detail_lines[0].split()[0] == "t1"


def test_limit_skips_tasks_without_a_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runs = tmp_path / "runs"
    (runs / "t1").mkdir(parents=True)
    _write_run(runs, "t2")
    _Env(monkeypatch, {"t2": {"verification": _verification()}})
    rows = rejudge.judge_all([_spec("t1"), _spec("t2")], runs, limit=1)
    assert [r["task_id"] for r in rows] == ["t2"]


def test_main_limit_judges_only_first_n(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runs = tmp_path / "runs"
    for name in ("t1", "t2", "t3"):
        _write_run(runs, name)
    verdict = {"verification": _verification()}
    _Env(monkeypatch, {"t1": verdict, "t2": verdict, "t3": verdict})
    _patch_loading(monkeypatch, [_spec("t3"), _spec("t1"), _spec("t2")])
    out = tmp_path / "r.json"
    assert rejudge.main(["--runs", str(runs), "--out", str(out), "--limit", "2"]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert [r["task_id"] for r in report["rows"]] == ["t1", "t2"]
    assert report["source"]["limit"] == 2


def test_main_refuses_mev(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_loading(monkeypatch, [])
    out = tmp_path / "r.json"
    with pytest.raises(rejudge.MevRefused):
        rejudge.main(["--runs", str(tmp_path), "--sets", "D-fail", "MEV", "--out", str(out)])
    assert not out.exists()


def test_main_refuses_mev_task_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_loading(monkeypatch, [_spec("mev-1")])
    monkeypatch.setattr(rejudge, "mev_task_ids", lambda: frozenset({"mev-1"}))
    with pytest.raises(rejudge.MevRefused):
        rejudge.main(["--runs", str(tmp_path / "runs"), "--out", str(tmp_path / "r.json")])


def test_main_refuses_to_overwrite_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_loading(monkeypatch, [])
    out = tmp_path / "r.json"
    out.write_text("precious", encoding="utf-8")
    with pytest.raises(SystemExit) as info:
        rejudge.main(["--runs", str(tmp_path), "--out", str(out)])
    assert "exists" in str(info.value)
    assert out.read_text(encoding="utf-8") == "precious"


def test_main_refuses_out_inside_runs_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_loading(monkeypatch, [])
    runs = tmp_path / "runs"
    runs.mkdir()
    with pytest.raises(SystemExit):
        rejudge.main(["--runs", str(runs), "--out", str(runs / "report.json")])
    assert list(runs.iterdir()) == []


def test_default_out_uses_head7() -> None:
    out = rejudge.default_out({"git_head": "abcdef0123456789" + "0" * 24})
    assert out == Path("/mnt/cold/scenelab-isarc27/v4/dfail-rejudge/rejudge-abcdef0.json")


@pytest.mark.skipif(not REAL_RUNS.is_dir(), reason="archived seeded-r2 runs not present")
def test_smoke_real_data_limit_one(tmp_path: Path) -> None:
    out = tmp_path / "smoke.json"
    assert rejudge.main(["--runs", str(REAL_RUNS), "--limit", "1", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert len(report["rows"]) == 1
    row = report["rows"][0]
    assert row["status"] in {"fails_as_intended", "PASSES_UNEXPECTEDLY", "verifier_no_verdict"}
    assert set(row["contract"]) == {"rejected", "error"}
    assert "failed_by_layer" in row["verifier"]
    assert report["source"]["git_head"] is None or len(report["source"]["git_head"]) == 40


def test_dirty_or_unidentified_checkout_is_recorded_not_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    _write_run(runs, "t1")
    _Env(monkeypatch, {"t1": {"verification": _verification(predicates={"x": False})}})
    _patch_loading(monkeypatch, [_spec("t1")])
    source = {"scenelab_file": "x", "git_head": None, "dirty": True, "repo_root": "/x"}
    monkeypatch.setattr(rejudge, "provenance", lambda: source)
    out = tmp_path / "r.json"
    assert rejudge.main(["--runs", str(runs), "--out", str(out)]) == 0
    recorded = json.loads(out.read_text(encoding="utf-8"))["source"]
    assert recorded["dirty"] is True and recorded["repo_root"] == "/x"
    assert recorded["git_head"] is None


def test_no_verdict_rows_count_in_n_and_only_a_contract_rejection_detects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    for name in ("rej", "acc", "ok"):
        _write_run(runs, name)
    _Env(
        monkeypatch,
        {
            "rej": {
                "verification": _verification(predicates={}, error="no telemetry"),
                "contract_error": ValueError("x"),
            },
            "acc": {"verification": _verification(predicates={}, error="no telemetry")},
            "ok": {"verification": _verification()},
        },
    )
    rows = rejudge.judge_all([_spec(n) for n in ("acc", "ok", "rej")], runs)
    by_id = {r["task_id"]: r for r in rows}
    assert by_id["rej"]["status"] == by_id["acc"]["status"] == "verifier_no_verdict"
    assert (by_id["rej"]["detected_by"], by_id["acc"]["detected_by"]) == ("contract", "none")
    cell = rejudge.by_defect_class(rows)["swapped-axis"]
    assert cell["n"] == 3 and cell["verifier_no_verdict"] == 2
    assert cell["n"] == cell["verifier_no_verdict"] + 1  # n = verdict rows + no-verdict rows
    assert cell["contract_rejected"] == 1 and cell["detected_any"] == 1
    assert cell["verifier_failed"] == 0 and cell["passed_unexpectedly"] == 1
    assert rejudge.count_statuses(rows)["verifier_no_verdict"] == 2
    assert "fails_as_intended" not in rejudge.count_statuses(rows)


def test_suite_exit_placeholder_is_no_verdict_but_a_real_failing_predicate_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runs = tmp_path / "runs"
    for name in ("suite", "real"):
        _write_run(runs, name)
    _Env(
        monkeypatch,
        {
            # what the executor builds when the suite exits non-zero without a verification
            "suite": {
                "verification": Verification(
                    predicates={"build_and_episode": False},
                    compile_fidelity=False,
                    control_passed=False,
                    error="suite exited 1",
                )
            },
            "real": {"verification": _verification(predicates={"place": False}, error="note")},
        },
    )
    rows = {r["task_id"]: r for r in rejudge.judge_all([_spec("real"), _spec("suite")], runs)}
    assert rows["suite"]["status"] == "verifier_no_verdict"
    assert rows["suite"]["verifier"]["passed"] is None
    assert rows["real"]["status"] == "fails_as_intended"
    assert rows["real"]["verifier"]["passed"] is False
