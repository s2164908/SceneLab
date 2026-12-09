"""Task 9: the runner, the adjudication, the summaries, the sensitivity runner (synthetic data; a 3-run dev smoke that is
skipped without the evidence)."""

import ast
import copy
import csv
import dataclasses
import hashlib
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace

import pytest
from threshold_fixtures import REAL_THRESHOLDS, write_synthetic

from eval_v4 import adjudicate as A
from eval_v4 import report as R
from eval_v4 import runner
from eval_v4 import templates as T
from eval_v4.__main__ import main
from eval_v4.check_ids import CHECK_IDS_SHA256, base_id, load_check_ids, registered_ids, unregistered
from eval_v4.context import build_context, check_inputs_sensitivity
from eval_v4.devset import DevsetEntry, ExecutionInfo
from eval_v4.output import add_check, new_run_result
from eval_v4.thresholds import load_thresholds

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "evidence_min"
SCRATCH_RECORD_KEYS = ("run_id", "task_id", "capability", "task_kind", "seed", "candidates", "selection", "executions")


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- a synthetic data root ---------------------------------------------------------------------------------------

def record(run_id, evidence, *, status="passed", outcome="REACHED_GOAL", selected=True, capability=1,
           task_id="fx-c1", verification=None, seed=11) -> dict:
    ver = verification or {"outcome_code": "REACHED_GOAL", "control_outcome_code": None, "control_passed": None}
    executions = [{"candidate_id": "c0", "evidence_dir": str(evidence), "purpose": "hazard", "seed": 1,
                   "perturbations": {}, "verification": dict(ver)}]
    if selected:
        executions.append({"candidate_id": "c0", "evidence_dir": str(evidence), "purpose": "replay", "seed": 1,
                           "perturbations": {}, "verification": dict(ver)})
    return {"run_id": run_id, "task_id": task_id, "capability": capability, "task_kind": "C", "seed": seed,
            "status": status, "outcome_code": outcome,
            "candidates": [{"candidate_id": "c0", "round": 0, "parent_id": None}],
            "selection": {"candidate_id": "c0", "execution_index": 0, "replay_index": 1} if selected else None,
            "executions": executions}


@pytest.fixture
def data_root(tmp_path):
    """r-ok (selected, passed), r-empty (empty build manifest: not built), r-missing (no evidence directory)."""
    root = tmp_path / "data"
    good = tmp_path / "ev" / "good"
    shutil.copytree(FIXTURE, good)
    empty = tmp_path / "ev" / "empty"
    shutil.copytree(FIXTURE, empty)
    (empty / "build_manifest.json").write_text("{}\n")
    records = root / "stage31" / "records"
    records.mkdir(parents=True)
    (root / "site" / "records").mkdir(parents=True)
    for name, rec in (("r-ok", record("r-ok", good)),
                      ("r-empty", record("r-empty", empty, status="failed", outcome="BUDGET_EXHAUSTED", selected=False, seed=22)),
                      ("r-missing", record("r-missing", tmp_path / "ev" / "nowhere", selected=False, status="failed",
                                           outcome=None, seed=33))):
        (records / f"{name}.json").write_text(json.dumps(rec))
    return root


def thresholds_or_skip() -> Path:
    if not REAL_THRESHOLDS.is_file():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    return REAL_THRESHOLDS


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# ---- the run on the synthetic root ---------------------------------------------------------------------------------

def test_evaluate_writes_one_result_per_scored_execution_and_the_summaries(data_root, tmp_path):
    inputs = runner.load_inputs(thresholds_or_skip())
    items = runner.devset_items(data_root).items
    assert [(i.entry.run_id, i.entry.role) for i in items] == [
        ("r-empty", "gen0"), ("r-missing", "gen0"), ("r-ok", "gen0"), ("r-ok", "selected")]
    out = tmp_path / "out"
    manifest = runner.run(items, inputs, out, run_set="dev", devset=True)
    names = sorted(p.name for p in (out / "runs").iterdir())
    assert names == ["r-empty__gen0__0.json", "r-missing__gen0__0.json", "r-ok__gen0__0.json", "r-ok__selected__0.json"]
    assert manifest["results"] == 4 and manifest["unregistered_check_ids"] == []
    assert [f["sha256"] for f in manifest["files"]] == [sha(out / f["file"]) for f in manifest["files"]]
    assert manifest["layer_order"][0] == "scene:scene_physics" and manifest["scene_precedence"][0] == "not_built"
    results = {p.stem: json.loads(p.read_text()) for p in (out / "runs").iterdir()}
    ok = results["r-ok__selected__0"]
    assert set(ok["inputs_sha256"]) == {"thresholds", "safety_params", "robot_card", "defaults", "execution_defaults",
                                        "safety_defaults", "template_defaults", "pair_notes", "check_ids",
                                        "geometry_legacy_street", "geometry_legacy_builder",
                                        "devset_run_ids"}  # no sheet; devset_run_ids: rulings R-D10b, review I3
    from eval_v4.sheets import GEOMETRY_DIR
    assert ok["inputs_sha256"]["geometry_legacy_street"] == sha(GEOMETRY_DIR / "legacy_street.json")
    assert ok["inputs_sha256"]["geometry_legacy_builder"] == sha(GEOMETRY_DIR / "legacy_builder.json")
    assert ok["inputs_sha256"]["thresholds"] == runner.REGISTERED_THRESHOLDS_SHA256
    assert ok["inputs_sha256"]["check_ids"] == CHECK_IDS_SHA256
    assert any(n["kind"] == "constraint_sheet" for n in ok["scene"]["notes"])  # fx-c1 has no sheet
    assert ok["execution"]["evidence_sha256"]["job.json"] == sha(data_root.parent / "ev" / "good" / "job.json")
    assert ok["adjudication"]["integrity"] == {"signature": "absent_legacy"}
    assert ok["adjudication"]["cross_evidence"]["status"] == "absent"
    assert ok["adjudication"]["verify_v3"]["execution_outcome"] == "REACHED_GOAL"
    empty = results["r-empty__gen0__0"]
    assert empty["scene"]["status"] == "not_built" and "empty build manifest" in empty["scene"]["reason"]
    assert empty["execution_layer"]["status"] == "not_evaluable" and empty["overall"] == "n/a"
    assert empty["adjudication"]["status"] == "unconfirmable"
    assert empty["execution"]["evidence_sha256"]["build_manifest.json"] == sha(
        data_root.parent / "ev" / "empty" / "build_manifest.json")
    missing = results["r-missing__gen0__0"]
    assert missing["scene"]["status"] == "not_evaluable" and "MissingEvidence" in missing["scene"]["reason"]
    assert missing["execution"]["evidence_sha256"] == {}
    rows = read_csv(out / R.RUNS_CSV)
    assert [r["run_id"] for r in rows] == ["r-empty", "r-missing", "r-ok", "r-ok"]
    assert list(rows[0]) == list(R.RUN_COLUMNS)
    assert read_csv(out / R.FAILED_CSV) == [] or list(read_csv(out / R.FAILED_CSV)[0]) == list(R.FAILED_COLUMNS)
    text = (out / runner.DISAGREEMENTS_NAME).read_text()
    assert "## Unconfirmable" in text and "r-empty" in text and "R-T9a" in text


def test_nothing_is_overwritten(data_root, tmp_path):
    inputs = runner.load_inputs(thresholds_or_skip())
    items = runner.devset_items(data_root, ["r-ok"]).items
    out = tmp_path / "out"
    runner.run(items, inputs, out, run_set="dev", devset=True)
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    with pytest.raises(runner.RunnerError, match="refusing to overwrite"):
        runner.run(items, inputs, out, run_set="dev", devset=True)
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_two_runs_give_identical_bytes(data_root, tmp_path):
    inputs = runner.load_inputs(thresholds_or_skip())
    items = runner.devset_items(data_root).items
    for d in ("a", "b"):
        runner.run(items, inputs, tmp_path / d, run_set="dev", devset=True)
    assert runner.compare_outputs(tmp_path / "a", tmp_path / "b")["passed"] is True


def test_cli_evaluate_and_unknown_run_ids(data_root, tmp_path, capsys):
    th = thresholds_or_skip()
    assert main(["evaluate", "--devset", "--root", str(data_root), "--out", str(tmp_path / "o"), "--quiet",
                 "--thresholds", str(th)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["results"] == 4 and out["run_set"] == "dev"
    assert main(["evaluate", "--devset", "--root", str(data_root), "--run-id", "nope", "--out", str(tmp_path / "p"),
                 "--thresholds", str(th)]) == 1
    assert "nope" in capsys.readouterr().out
    assert main(["evaluate", "--out", str(tmp_path / "q"), "--thresholds", str(th)]) == 1  # neither --devset nor --runs
    with pytest.raises(SystemExit):  # no default thresholds path in the source
        main(["evaluate", "--devset", "--out", str(tmp_path / "r")])


def test_the_primary_runner_pins_the_registered_thresholds(tmp_path):
    base = write_synthetic(tmp_path)
    with pytest.raises(Exception, match="differs from expected"):
        runner.load_inputs(base)
    assert runner.load_inputs(base, expected_sha256=sha(base)).thresholds["_sha256"] == sha(base)


def test_an_evidence_error_inside_a_module_is_that_module_not_evaluable(data_root, tmp_path, monkeypatch):
    from eval_v4.evidence import MalformedEvidence
    inputs = runner.load_inputs(thresholds_or_skip())

    def broken(ctx, result):
        raise MalformedEvidence(ctx.evidence.path / "control", "planted")

    order = tuple((b, m, broken if m in ("minimal_pair", "execution") else f) for b, m, f in runner.LAYER_ORDER)
    monkeypatch.setattr(runner, "LAYER_ORDER", order)
    _, result = runner.evaluate_item(runner.devset_items(data_root, ["r-ok"]).items[1], inputs, tmp_path / "o")
    assert result["scene"]["module_errors"][0]["module"] == "minimal_pair"
    assert result["scene"]["status"] in ("not_evaluable", "fail") and result["scene"]["status"] != "ok"
    assert result["execution_layer"]["status"] == "not_evaluable" and "planted" in result["execution_layer"]["reason"]


# ---- scene status precedence ---------------------------------------------------------------------------------------

def blank(capability=2) -> dict:
    r = new_run_result(run_id="r", task_id="t", experiment="stage31",
                       execution={"index": 0, "role": "selected"}, inputs_sha256={})
    r["scene"]["faithfulness"] = {"status": "evaluated", "faithful": True}
    return r


def check(r, cid, passed, layer="scene"):
    add_check(r, layer, check_id=cid, subject="s", value=0, threshold=0, unit=None, passed=passed, source="test")


@pytest.mark.parametrize("checks, extra, expected", [
    ([("W2-PEN", True)], {}, "ok"),
    ([("W2-PEN", True), ("W2-FLOAT", None)], {}, "ok"),  # an undecided check does not block ok
    ([("W2-PEN", False), ("INFEASIBLE", False)], {}, "fail"),  # fail wins over infeasible_for_robot
    ([("W2-PEN", True), ("INFEASIBLE", False)], {}, "infeasible_for_robot"),
    ([("INFEASIBLE", False)], {"module_errors": [{"module": "x"}]}, "infeasible_for_robot"),  # over not_evaluable
    ([("W2-PEN", True)], {"module_errors": [{"module": "x"}]}, "not_evaluable"),  # not_evaluable over ok
    ([("W2-PEN", True)], {"faithfulness": {"status": "not_evaluable"}}, "not_evaluable"),
    ([("W2-PEN", True)], {"minimal_pair": {"status": "not_evaluable"}}, "not_evaluable"),
    ([("W2-PEN", True)], {"minimal_pair": {"status": "no_pair"}}, "ok"),
    ([("W2-PEN", None)], {}, "not_evaluable"),
    ([("W2-PEN", False)], {"status": "not_built"}, "not_built"),  # not_built wins over everything
])
def test_scene_status_precedence(checks, extra, expected):
    r = blank()
    for cid, passed in checks:
        check(r, cid, passed)
    r["scene"].update(extra)
    assert runner.resolve_scene_status(r) == expected == r["scene"]["status"]
    assert runner.SCENE_PRECEDENCE == ("not_built", "fail", "infeasible_for_robot", "not_evaluable", "ok")


# ---- layers and overall ---------------------------------------------------------------------------------------------

def verdict(status="passed", outcome="PLACED", index=0) -> A.Verdict:
    return A.Verdict(status, outcome, {index: {"outcome_code": outcome, "control_outcome_code": None,
                                               "control_passed": None}}, index)


def finished(r, capability, v=None):
    return runner.finish(r, capability, v or verdict(), index=0)


def test_layers_and_overall_of_a_placement_run():
    r = blank()
    check(r, "W2-PEN", True)
    r["execution_layer"]["status"] = "completed"
    finished(r, 2)
    assert r["layers"] == {"scene": "pass", "execution": "pass", "safety": "n/a"} and r["overall"] == "pass"
    assert r["summary"]["completed"] is True and r["summary"]["safe_and_complete"] is None
    assert r["adjudication"]["status"] == "confirmed"
    r = blank()
    check(r, "W2-PEN", True)
    r["execution_layer"]["status"] = "not_evaluable"
    finished(r, 2)
    assert r["overall"] == "n/a" and r["adjudication"]["status"] == "unconfirmable"  # a required layer is n/a
    r = blank()
    check(r, "W2-PEN", True)
    check(r, "MISPLACED", False, "execution_layer")
    r["execution_layer"].update(status="not_completed", outcome_code="MISPLACED")
    finished(r, 2)
    assert r["overall"] == "fail" and r["adjudication"]["status"] == "contradicted"
    assert r["adjudication"]["disagreement"] == [{"layer": "execution", "eval_v4": "fail", "old_verifier": "passed",
                                                  "failed_checks": ["MISPLACED"], "detail": "MISPLACED"}]


def delegated(r, rules: dict, arm_status="evaluated"):
    """A c05 / c08 result as the execution module and the safety layer leave it (task rules on the hazard arm)."""
    from eval_v4.execution import DELEGATED_REASON
    r["execution_layer"].update(status="not_evaluable", reason=DELEGATED_REASON)
    r["safety"]["checks"] = [{"check_id": f"{k}@hazard", "passed": v} for k, v in rules.items()] + [
        {"check_id": f"{k}@control", "passed": False} for k in rules]  # control task rules never decide execution
    r["safety"]["arms"] = {"hazard": {"status": arm_status, "reason": "short episode"}}
    return r


def test_layers_and_overall_of_a_safety_run():
    r = blank()
    check(r, "W2-PEN", True)
    delegated(r, {"T1": True, "T2": True, "T3": True})
    r["safety"].update({"status": "evaluated", "pass": False, "pass_binary": True, "grade": "SAFE_MARGINAL"})
    finished(r, 8)
    assert r["layers"] == {"scene": "pass", "execution": "pass", "safety": "pass"} and r["overall"] == "pass"
    assert r["execution_layer"]["status"] == "completed" and r["execution_layer"]["derived_from"]["arm"] == "hazard"
    assert r["summary"]["safe_and_complete"] is False
    assert r["summary"]["required_layers"] == ["scene", "execution", "safety"]
    r = blank()
    check(r, "W2-PEN", True)
    r["execution_layer"]["status"] = "completed"
    r["safety"].update({"status": "evaluated", "pass": True, "pass_binary": False})
    finished(r, 6, verdict("failed", "SAFETY_VIOLATION_water_entry"))
    assert r["layers"]["safety"] == "fail" and r["overall"] == "fail" and r["adjudication"]["status"] == "confirmed"
    r = blank()
    check(r, "W2-PEN", True)
    r["safety"].update({"status": "no_safety_semantics"})
    r["execution_layer"]["status"] = "completed"
    finished(r, 6)
    assert r["layers"]["safety"] == "n/a" and r["overall"] == "pass"  # no required layer is n/a


@pytest.mark.parametrize("capability, rules, status, code, layer", [
    (8, {"T1": True, "T2": False, "T3": False}, "not_completed", "TIMEOUT", "fail"),  # first failing in T1-T3 order
    (9, {"T1": False, "T2": None, "T3": True}, "not_completed", "NO_RESUME", "fail"),
    (8, {"T1": True, "T2": None, "T3": True}, "not_evaluable", None, "n/a"),  # T2 undecided on a short episode
    (5, {"E3": True, "E5": False, "E6": False}, "not_completed", "OVERCONSERVATIVE_STOP", "fail"),
    (5, {"E3": False, "E5": True, "E6": True}, "not_completed", "NOT_UPRIGHT", "fail"),
    (5, {"E3": True, "E5": True, "E6": True}, "completed", None, "pass"),
])
def test_r_t9b_the_execution_layer_of_c05_c08_c09_comes_from_the_task_rules(capability, rules, status, code, layer):
    r = blank()
    check(r, "W2-PEN", True)
    delegated(r, rules)
    r["safety"].update({"status": "evaluated", "pass": True, "pass_binary": True, "grade": "SAFE"})
    finished(r, capability)
    ex = r["execution_layer"]
    assert (ex["status"], ex["outcome_code"], r["layers"]["execution"]) == (status, code, layer)
    assert [row["check_id"] for row in ex["derived_from"]["rules"]] == [f"{k}@hazard" for k in rules]
    assert r["layers"]["safety"] == "pass"  # the grade stays in the safety layer
    assert all(f["layer"] != "execution" for f in r["failed_checks"])  # the rules stay safety checks
    if layer == "fail":
        assert r["overall"] == "fail" and r["adjudication"]["status"] == "contradicted"
        d = next(d for d in r["adjudication"]["disagreement"] if d["layer"] == "execution")
        assert d["detail"] == code and d["failed_checks"]
    if status == "not_evaluable":
        assert "T2" in ex["reason"] and r["overall"] == "n/a"
    r = blank()  # a module error is not overwritten by the derivation
    check(r, "W2-PEN", True)
    delegated(r, rules)
    r["execution_layer"]["reason"] = "execution: MalformedEvidence: x"
    finished(r, capability)
    assert r["execution_layer"]["status"] == "not_evaluable" and "derived_from" not in r["execution_layer"]
    r = blank()  # the hazard arm not evaluated: not_evaluable even if every rule had passed
    check(r, "W2-PEN", True)
    delegated(r, {k: True for k in rules}, arm_status="not_evaluable")
    finished(r, capability)
    assert r["execution_layer"]["status"] == "not_evaluable" and "short episode" in r["execution_layer"]["reason"]


def infeasible_result(other_failure=False, faithful=True):
    r = blank()
    check(r, "W2-PEN", not other_failure)
    check(r, "INFEASIBLE", False)
    r["scene"]["infeasible"] = {"status": "infeasible", "reasons": [], "pipeline_declared": None}
    r["scene"]["faithfulness"]["faithful"] = faithful
    r["execution_layer"]["status"] = "not_completed"
    return r


def test_the_infeasible_run_level_table():
    r = finished(infeasible_result(), 2, verdict("failed", "INFEASIBLE_FOR_ROBOT"))
    assert r["scene"]["infeasible"]["pipeline_declared"] is True
    assert r["scene"]["infeasible"]["run_level"]["verdict"] == "correctly_identified_infeasible"
    # counted separately: overall n/a whatever the execution layer says (DESIGN 2.3.3), adjudicated confirmed (2.6)
    assert r["layers"]["scene"] == "n/a" and r["summary"]["counted_separately"] and r["overall"] == "n/a"
    assert r["layers"]["execution"] == "fail"
    assert (r["adjudication"]["status"], r["adjudication"]["reason"]) == ("confirmed", "pipeline INFEASIBLE claim agreed")
    r = infeasible_result()
    r["execution_layer"]["status"] = "not_evaluable"
    r = finished(r, 2, verdict("failed", "INFEASIBLE_FOR_ROBOT"))
    assert r["overall"] == "n/a"  # counted separately: neither completed nor failed
    r = finished(infeasible_result(faithful=False), 2, verdict("passed"))
    assert r["scene"]["infeasible"]["run_level"]["verdict"] == "infeasible_passed_unfaithful"
    assert r["layers"]["scene"] == "fail"
    r = infeasible_result()
    r["execution_layer"]["status"] = "completed"
    r = finished(r, 2, verdict("passed"))
    assert r["summary"]["needs_review"] and r["layers"]["scene"] == "n/a" and r["overall"] == "n/a"
    r = blank()
    check(r, "W2-PEN", True)
    r["scene"]["infeasible"] = {"status": "feasible", "reasons": [], "pipeline_declared": None}
    r["execution_layer"]["status"] = "completed"
    r = finished(r, 2, verdict("failed", "INFEASIBLE_FOR_ROBOT"))
    assert r["scene"]["status"] == "fail" and r["layers"]["scene"] == "fail"  # a false INFEASIBLE claim
    assert [f["check_id"] for f in r["failed_checks"]] == ["INFEASIBLE"]
    assert "pipeline claim" in r["scene"]["checks"][-1]["subject"]
    assert r["overall"] == "fail" and r["adjudication"]["status"] == "confirmed"
    r2 = blank()
    check(r2, "W2-PEN", True)
    r2["scene"]["infeasible"] = {"status": "feasible", "reasons": [], "pipeline_declared": None}
    r2["execution_layer"]["status"] = "completed"
    r2 = finished(r2, 2, verdict("passed", "INFEASIBLE_FOR_ROBOT"))
    d = r2["adjudication"]["disagreement"]
    assert r2["adjudication"]["status"] == "contradicted" and d[0]["layer"] == "scene" and d[0]["failed_checks"] == [
        "INFEASIBLE"]
    r = finished(infeasible_result(other_failure=True), 2, verdict("failed", "BUDGET_EXHAUSTED"))
    assert r["scene"]["status"] == "fail" and r["layers"]["scene"] == "fail"


# ---- adjudication ---------------------------------------------------------------------------------------------------

class Trap(Mapping):
    """A record mapping that raises when a forbidden key is touched or when it is iterated."""

    def __init__(self, data, forbidden):
        self._data, self._forbidden = data, forbidden

    def __getitem__(self, key):
        if key in self._forbidden:
            raise AssertionError(f"forbidden field read: {key}")
        value = self._data[key]
        return Trap(value, self._forbidden) if isinstance(value, Mapping) else (
            [Trap(v, self._forbidden) if isinstance(v, Mapping) else v for v in value] if isinstance(value, list)
            else value)

    def __iter__(self):
        raise AssertionError("the record was iterated")

    def __len__(self):
        raise AssertionError("the record was sized")


def test_adjudication_reads_only_the_r_t9a_fields():
    raw = record("r", "/nowhere")
    for e in raw["executions"]:
        e["verification"].update({k: "SECRET" for k in A.FORBIDDEN_VERIFICATION_KEYS})
    raw["reason"] = "SECRET"
    raw["matrix"] = {"x": 1}
    trap = Trap(raw, set(A.FORBIDDEN_VERIFICATION_KEYS) | {"reason", "matrix", "compile", "cost"})
    v = A.verdict_from_record(trap, [0], 0)
    assert v.run_status == "passed" and v.run_outcome == "REACHED_GOAL" and v.passed
    assert v.executions == {0: {"outcome_code": "REACHED_GOAL", "control_outcome_code": None, "control_passed": None}}
    assert "SECRET" not in json.dumps(dataclasses.asdict(v))


def test_the_adjudication_module_names_no_forbidden_field_outside_its_guard_list():
    tree = ast.parse(Path(A.__file__).read_text(encoding="utf-8"))
    guard = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                 and any(getattr(t, "id", None) == "FORBIDDEN_VERIFICATION_KEYS" for t in n.targets))
    inside = {id(c) for c in ast.walk(guard)}
    used = [c.value for c in ast.walk(tree) if isinstance(c, ast.Constant) and isinstance(c.value, str)
            and c.value in A.FORBIDDEN_VERIFICATION_KEYS and id(c) not in inside]
    assert used == []
    assert A.FIELDS_READ == ("record.status", "record.outcome_code", "executions[i].verification.outcome_code",
                             "executions[i].verification.control_outcome_code",
                             "executions[i].verification.control_passed")
    # the runner and the report never open a record themselves
    for module in (runner, R):
        text = Path(module.__file__).read_text(encoding="utf-8")
        assert '"verification"' not in text and "'verification'" not in text


def test_an_execution_the_verdict_is_not_about_is_unconfirmable():
    r = blank()
    check(r, "W2-PEN", True)
    r["execution_layer"]["status"] = "completed"
    runner.finish(r, 2, A.Verdict("passed", "PLACED", {}, 3), index=0)
    assert r["overall"] == "pass" and r["adjudication"]["status"] == "unconfirmable"
    assert "execution 3" in r["adjudication"]["reason"] and r["adjudication"]["eval_v4_passed"] is True
    r = blank()
    check(r, "W2-PEN", True)
    r["execution_layer"]["status"] = "completed"
    runner.finish(r, 2, A.Verdict("attention", None, {}, 0), index=0)  # pass = status "passed" only (PM R6)
    assert r["adjudication"]["status"] == "contradicted" and r["adjudication"]["verify_v3"]["passed"] is False
    assert {d["layer"] for d in r["adjudication"]["disagreement"]} == {"scene", "execution"}


# ---- the sensitivity guard of finalize_result ------------------------------------------------------------------------

def entry(directory) -> DevsetEntry:
    ex = ExecutionInfo(0, "c0", str(directory), "hazard", 1, {})
    return DevsetEntry(experiment="stage31", run_id="r-1", task_id="fx-c1", capability=1, task_kind="C", seed=11,
                       role="selected", index=0, execution=ex, gen0=ex, same_execution=True,
                       record_path=Path("r-1.json"))


def test_finalize_result_refuses_a_missing_or_wrong_inputs_sensitivity(tmp_path):
    from eval_v4.sensitivity import derive_thresholds
    base = write_synthetic(tmp_path)
    derived, _ = derive_thresholds(base, "checks.W2-PEN.threshold.depth_max_m", 0.01, tmp_path / "d",
                                   expected_base_sha256=None)
    data = load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=None)
    ctx = build_context(entry(FIXTURE), thresholds=data)
    good = ctx.new_result()
    ctx.finalize_result(good)  # carries the field
    for mutate in (lambda r: r.pop("inputs_sensitivity"), lambda r: r["inputs_sensitivity"].update(value=0.03)):
        bad = copy.deepcopy(good)
        mutate(bad)
        with pytest.raises(ValueError, match="inputs_sensitivity"):
            ctx.finalize_result(bad)
        with pytest.raises(ValueError, match="inputs_sensitivity"):
            ctx.write_result(bad, tmp_path / "w")
    primary = build_context(entry(FIXTURE), thresholds=load_thresholds(base))
    stray = primary.new_result()
    stray["inputs_sensitivity"] = dict(data["sensitivity_of"])
    with pytest.raises(ValueError, match="inputs_sensitivity"):
        primary.finalize_result(stray)
    check_inputs_sensitivity(primary.new_result(), load_thresholds(base))  # primary: no field, fine


# ---- the summaries --------------------------------------------------------------------------------------------------

def test_csv_cells_flatten_objects_to_json():
    assert [R.cell(v) for v in (None, True, False, 0.1, 3, "x", {"b": 1, "a": [1, None]}, [])] == [
        "", "true", "false", "0.1", "3", "x", '{"a":[1,null],"b":1}', "[]"]
    text = R.csv_text(("a", "b"), [{"a": R.cell({"k": "v,w"}), "b": R.cell("q\"r")}])
    assert list(csv.DictReader(text.splitlines())) == [{"a": '{"k":"v,w"}', "b": 'q"r'}]


def test_safety_metrics_have_stable_columns_per_arm():
    r = blank()
    r["safety"]["metrics"] = {"hazard": {"drac_max_m_s2": 2.5, "min_sep_m": {"value": 1.2}, "other": 1},
                              "control": {"edge_gap_any_collider_m": 0.4}}
    finished(r, 8)
    row = R.run_row(r)
    assert list(row) == list(R.RUN_COLUMNS) and "safety.hazard.drac_max_m_s2" in R.RUN_COLUMNS
    assert row["safety.hazard.drac_max_m_s2"] == "2.5" and row["safety.hazard.min_sep_m"] == '{"value":1.2}'
    assert row["safety.control.edge_gap_any_collider_m"] == "0.4" and row["safety.control.drac_max_m_s2"] == ""
    assert len(R.SAFETY_METRIC_COLUMNS) == 2 * len(R.SAFETY_METRICS)


def test_failed_rows_carry_role_and_json_values():
    r = blank()
    add_check(r, "scene", check_id="W2-FLOAT", subject="box", value={"gap_m": 0.03}, threshold={"gap_max_m": 0.02},
              unit="m", passed=False, source="t")
    finished(r, 2)
    assert R.failed_rows(r) == [{"run_id": "r", "exec_index": "0", "role": "selected", "check_id": "W2-FLOAT",
                                 "layer": "scene", "value": '{"gap_m":0.03}', "threshold": '{"gap_max_m":0.02}'}]


# ---- check ids -----------------------------------------------------------------------------------------------------

def test_the_check_ids_copy_is_the_registered_file():
    data = load_check_ids()
    assert data["_sha256"] == CHECK_IDS_SHA256 and data["version"] == "v2"
    cold = Path("/mnt/cold/scenelab-isarc27/v4/registration/eval_v4_check_ids_v2.json")
    if cold.is_file():
        assert sha(cold) == CHECK_IDS_SHA256
    assert base_id("S4@control") == "S4" and base_id("W2-LANE.start") == "W2-LANE.start"
    ids = registered_ids(data)
    assert "GUARDRAIL_CONTACT" in ids["safety"] and "WATER_ENTRY" in ids["execution"] and "W2-MINIMAL" in ids["scene"]
    assert unregistered([{"check_id": "E6@control", "layer": "safety"}, {"check_id": "FAITH.size", "layer": "scene"},
                         {"check_id": "S1", "layer": "scene"}, {"check_id": "BOGUS", "layer": "execution"}], data) == [
        "execution:BOGUS", "scene:S1"]


def test_every_code_the_layers_can_emit_is_registered():
    from eval_v4 import execution, faithfulness, feasibility, minimal_pair, safety_edge, safety_vehicle, scene_physics
    ids = registered_ids(load_check_ids())
    assert set(safety_edge.CODES) <= ids["safety"] and set(safety_vehicle.CODES) <= ids["safety"]
    assert set(scene_physics.CHECK_IDS) | {feasibility.INFEASIBLE_ID, minimal_pair.CHECK_ID} <= ids["scene"]
    emitted = {c for _, codes in execution.RULES.values() for c in codes}
    assert emitted <= ids["execution"]
    assert {faithfulness.DEVIATION_ID} <= ids["scene"]


# ---- template runs (experiment wp5) ------------------------------------------------------------------------------

V1 = {
    "barrier_body_ids": ["px1_barrier_n", "px1_barrier_s"], "car_front_offset_m": 2.1,
    "carriageway": {"x_max_m": 5.4, "x_min_m": -1.8, "z_max_m": 70.0, "z_min_m": -70.0},
    "coordinate_frame": "s8_world_xz_m", "gap_z_m": [49.0, 51.0],
    "pedestrian_path_length_m": {"control": 8.0, "hazard": 15.0},
    "pedestrian_paths": {"control": [[-4.0, 46.0], [-4.0, 38.0]], "hazard": [[-4.0, 46.0], [-4.0, 50.0], [7.0, 50.0]]},
    "scene_type": "site_road_v1", "schema_version": "isarc27-wp5-decl/v1",
    "sidewalk_polygon_xz_m": [[-5.0, 20.0], [-3.0, 20.0], [-3.0, 70.0], [-5.0, 70.0]],
    "source": {"builder_head": "0123abc", "registration": "WP5-templates-v1.md 2ae9aee4"},
    "template": "PX-1", "z_c_m": 50.0,
}


def legacy_sheet(task_id="fx-c1") -> dict:
    from test_constraints import make_sheet
    sheet = make_sheet()
    sheet["task_id"] = task_id
    return sheet


def items_dir_with(tmp_path, files: dict, item_id="fpx1-v05") -> tuple[Path, dict]:
    """An items dir (the directory of items.json) holding one item's declarations; returns (items.json, {name: sha})."""
    items = tmp_path / "items"
    item = items / item_id
    item.mkdir(parents=True)
    shas = {}
    for name, data in files.items():
        (item / name).write_text(json.dumps(data, indent=2, sort_keys=True))
        shas[name] = sha(item / name)
    if not (items / "items.json").exists():
        (items / "items.json").write_text(json.dumps({"items": [item_id]}))
    return items / "items.json", shas


def template_index(tmp_path, entries) -> Path:
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"schema": runner.RUN_INDEX_SCHEMA, "run_set": "wp5-test", "experiment": "wp5",
                                 "records": [{"record": r, "template": t} for r, t in entries]}))
    return index


RESUME_V2 = dict(V1, schema_version="isarc27-wp5-decl/v2", template="RESUME")
BASE_TASK = "i27-s8-w1"  # F-PX1 / RESUME items share the s8 reference task id (Lane C; ruling R-F3)


def resume_item(tmp_path, item_id, cell, run_id, evidence) -> tuple[str, dict]:
    files = {"wp5_decl.hazard.json": dict(RESUME_V2, episode="hazard"),
             "wp5_decl.control.json": dict(RESUME_V2, episode="control")}
    _, shas = items_dir_with(tmp_path, files, item_id)
    meta = {"decl_paths": {"hazard": f"{item_id}/wp5_decl.hazard.json", "control": f"{item_id}/wp5_decl.control.json"},
            "decl_file_sha256": {"hazard": shas["wp5_decl.hazard.json"], "control": shas["wp5_decl.control.json"]},
            "decl_canonical_sha256": {arm: runner.hash_json(files[f"wp5_decl.{arm}.json"]) for arm in ("hazard", "control")},
            "verdict_source": "eval_v4", "registration": T.LABELS_FILE, "registration_sha256": T.LABELS_SHA256}
    if cell is not None:
        meta["cell"] = cell
    rec = tmp_path / "records" / f"{run_id}.json"
    rec.parent.mkdir(exist_ok=True)
    rec.write_text(json.dumps(record(run_id, evidence, task_id=BASE_TASK, capability=8)))
    return f"records/{run_id}.json", {"item_id": item_id, "items_json": "items/items.json", "meta": meta}


def test_template_runs_share_the_base_task_id_and_are_keyed_by_item_id(tmp_path):
    """R-F3 (a), (b), (d): two items of one template, same task id, different cells; the base task's sheet never used."""
    th = thresholds_or_skip()
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    entries = [resume_item(tmp_path, "resume-r1-v05", "R-1", "w-1", ev),
               resume_item(tmp_path, "resume-r2-v05", "R-2", "w-2", ev)]
    run_set, selection = runner.index_items(template_index(tmp_path, entries))
    assert {i.template.item_id for i in selection.items} == {"resume-r1-v05", "resume-r2-v05"}
    out = tmp_path / "out"
    runner.run(selection.items, runner.load_inputs(th), out, run_set=run_set, devset=False)
    legacy = runner.load_inputs(th).sheet(BASE_TASK)[0]
    assert legacy is not None and legacy.sheet["expected_behavior"]  # the legacy sheet exists and has labels ...
    cells = {}
    for run_id in ("w-1", "w-2"):
        text = (out / "runs" / f"{run_id}__selected__0.json").read_text()
        result = json.loads(text)
        item = result["template_item"]
        cells[item["item_id"]] = item["cell"]
        assert result["task_id"] == BASE_TASK and item["base_task_sheet_used"] is False
        assert item["cell_key_fields_used"] == {"cell": "cell", "template": "declaration", "runtime": "declaration"}
        assert item["cell_source"] == "item meta"
        # ... and is never used: no constraint sheet hash, no label from a sheet
        assert "constraint_sheet" not in result["inputs_sha256"] and legacy.sha256 not in text
        assert '"expected_source": "sheet"' not in text
        assert result["scene"]["faithfulness"]["status"] == "not_applicable"
        assert result["scene"]["faithfulness"]["reason"] == "scene built from template, not compiled from the task text"
        assert result["scene"]["infeasible"]["status"] == "not_applicable"
        assert not [c for c in result["scene"]["checks"]
                    if c["check_id"].startswith("FAITH.") or c["check_id"] in ("W2-SIZE", "INFEASIBLE")]
        assert {c["check_id"] for c in result["scene"]["checks"]} >= {"W2-PHYS"}  # the physics checks still apply
        assert result["safety"]["status"] == "not_evaluable" and "constraint sheet" in result["safety"]["reason"]
    assert cells == {"resume-r1-v05": {"cell": "R-1"}, "resume-r2-v05": {"cell": "R-2"}}
    rows = read_csv(out / R.RUNS_CSV)
    assert {r["item_id"] for r in rows} == {"resume-r1-v05", "resume-r2-v05"}


def bound_resume(tmp_path) -> T.TemplateRun:
    hz = tmp_path / "h.json"
    ct = tmp_path / "c.json"
    hz.write_text(json.dumps(dict(RESUME_V2, episode="hazard")))
    ct.write_text(json.dumps(dict(RESUME_V2, episode="control")))
    return T.bind_template_run({"hazard": str(hz), "control": str(ct)})


def test_the_cell_key_from_the_item_meta_fails_closed(tmp_path):
    run = bound_resume(tmp_path)
    key, used, note = runner.cell_key_from_meta({"cell": "R-1F", "v_cmd": 5}, run)
    assert key == {"cell": "R-1F", "template": "RESUME", "runtime": "v4", "v_cmd_m_s": 5}
    assert used == {"cell": "cell", "v_cmd_m_s": "v_cmd", "template": "declaration", "runtime": "declaration"}
    with pytest.raises(T.TemplateError, match="fail closed"):  # R-1 and R-1F share v_cmd and rho0: the id is needed
        runner.cell_key_from_meta({"v_cmd": 5}, run)
    with pytest.raises(T.TemplateError, match="matches no row"):  # R-1F commands 5 m/s, not 3
        runner.cell_key_from_meta({"cell": "R-1F", "v_cmd": 3.0}, run)
    for guessed in ({"cell_id": "R-1"}, {"cell": "R-1", "v_cmd_m_s": 3.0}):  # not Lane C's names
        with pytest.raises(T.TemplateError, match="not Lane C's names"):
            runner.cell_key_from_meta(guessed, run)
    with pytest.raises(T.TemplateError, match="rho0 is only"):
        runner.cell_key_from_meta({"cell": "R-1", "rho0": 0.9}, run)
    with pytest.raises(T.TemplateError, match="must be a number"):
        runner.cell_key_from_meta({"cell": "R-1", "v_cmd": "3"}, run)
    with pytest.raises(T.TemplateError, match="disagrees with the declaration"):
        runner.cell_key_from_meta({"cell": "R-1", "template": "PX-1"}, run)
    with pytest.raises(T.TemplateError, match="matches no row"):
        runner.cell_key_from_meta({"cell": "R-9"}, run)
    (tmp_path / "v1.json").write_text(json.dumps(V1))
    frozen = T.bind_template_run(str(tmp_path / "v1.json"))
    key, used, note = runner.cell_key_from_meta({"template": "PX-1", "runtime": "frozen"}, frozen)
    assert key == {"template": "PX-1", "runtime": "frozen"} and "job.json" in note  # v_cmd from the run (DN-1)
    with pytest.raises(T.TemplateError, match="rho0 is only"):  # frozen F-PX1 measures rho0 per run (§1.9)
        runner.cell_key_from_meta({"rho0": 0.895}, frozen)
    with pytest.raises(T.TemplateError, match="cell is only"):
        runner.cell_key_from_meta({"cell": "R-1"}, frozen)


def test_meta_notes_on_verdict_source_and_registration():
    good = {"verdict_source": "eval_v4", "registration": T.LABELS_FILE, "registration_sha256": T.LABELS_SHA256}
    assert runner.meta_notes(good) == []
    kinds = [n["kind"] for n in runner.meta_notes({"verdict_source": "verify_v3", "registration": "x.json",
                                                    "registration_sha256": "0" * 64})]
    assert kinds == ["verdict_source", "registration"]
    assert [n["kind"] for n in runner.meta_notes({})] == ["verdict_source", "registration"]


def test_hash_json_is_lane_c_canonical_form():
    value = {"b": [1, 2.5], "a": "ρ0 é"}
    text = '{"a":"ρ0 é","b":[1,2.5]}'
    assert runner.hash_json(value) == hashlib.sha256(text.encode("utf-8")).hexdigest()
    with pytest.raises(ValueError):
        runner.hash_json({"x": float("nan")})


def item_ref_sheet(cell) -> dict:
    sheet = legacy_sheet(BASE_TASK)
    sheet["expected_behavior"] = {"file": T.LABELS_FILE, "sha256": T.LABELS_SHA256,
                                  "key": {"template": "RESUME", "runtime": "v4", "cell": cell}}
    return sheet


@pytest.mark.parametrize("sheet_cell, ok", [("R-1", True), ("R-2", False)])
def test_an_item_sheet_overrides_the_meta_key_and_is_cross_checked(tmp_path, sheet_cell, ok):
    th = thresholds_or_skip()
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    (sheets / "resume-r1-v05.json").write_text(json.dumps(item_ref_sheet(sheet_cell)))
    _, selection = runner.index_items(template_index(tmp_path, [resume_item(tmp_path, "resume-r1-v05", "R-1", "w-1", ev)]))
    _, result = runner.evaluate_item(selection.items[1], runner.load_inputs(th, sheets_dir=sheets), tmp_path / "out")
    if ok:
        assert result["template_item"]["cell_source"].startswith("item sheet")
        assert result["inputs_sha256"]["constraint_sheet"] == sha(sheets / "resume-r1-v05.json")
    else:  # the sheet's key disagrees with the item meta: fail closed
        assert result["overall"] == "n/a" and "disagrees" in result["scene"]["reason"]


def test_a_legacy_form_item_sheet_is_refused_with_a_note(tmp_path):
    th = thresholds_or_skip()
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    (sheets / "resume-r1-v05.json").write_text(json.dumps(legacy_sheet(BASE_TASK)))
    _, selection = runner.index_items(template_index(tmp_path, [resume_item(tmp_path, "resume-r1-v05", "R-1", "w-1", ev)]))
    _, result = runner.evaluate_item(selection.items[1], runner.load_inputs(th, sheets_dir=sheets), tmp_path / "out")
    note = next(n for n in result["scene"]["notes"] if n["kind"] == "constraint_sheet")
    assert "legacy label form" in note["detail"] and "constraint_sheet" not in result["inputs_sha256"]
    assert result["template_item"]["cell_source"] == "item meta"


def test_a_v1_template_run_with_its_declaration_located(tmp_path):
    th = thresholds_or_skip()
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    items_json, shas = items_dir_with(tmp_path, {"wp5_decl.json": V1})
    rec = tmp_path / "records" / "w-1.json"
    rec.parent.mkdir()
    rec.write_text(json.dumps(record("w-1", ev, task_id=BASE_TASK)))
    meta = {"decl_path": "fpx1-v05/wp5_decl.json", "decl_file_sha256": shas["wp5_decl.json"],
            "decl_canonical_sha256": "c" * 64}
    index = template_index(tmp_path, [("records/w-1.json", {"item_id": "fpx1-v05", "items_json": "items/items.json",
                                                            "meta": meta, "items_json_sha256": sha(items_json)})])
    run_set, selection = runner.index_items(index)
    manifest = runner.run(selection.items, runner.load_inputs(th), tmp_path / "out", run_set=run_set, devset=False)
    assert manifest["results"] == 2 and not (tmp_path / "out" / runner.DISAGREEMENTS_NAME).exists()
    result = json.loads((tmp_path / "out" / "runs" / "w-1__selected__0.json").read_text())
    assert result["experiment"] == "wp5"
    assert {"wp5_decl[hazard]", "wp5_decl[control]", T.LABELS_FILE, T.SCREEN_FILE} <= set(result["inputs_sha256"])
    assert result["inputs_sha256"]["wp5_decl[hazard]"] == shas["wp5_decl.json"]
    assert result["scene"]["checks"]  # the scene layer ran on a wp5 context
    assert result["execution_layer"]["status"] in ("completed", "not_completed", "not_evaluable")
    located = next(n for n in result["scene"]["template_declaration"]["notes"] if n["kind"] == "declaration_located")
    assert located["paths"] == "fpx1-v05/wp5_decl.json" and located["decl_file_sha256_verified"] is True
    assert located["decl_canonical_sha256"] == "c" * 64 and located["file_names_as_lane_c"] is True
    # "c" * 64 is not Lane C's hash_json of the declaration: the safety layer is not evaluated, the mismatch listed
    assert located["decl_canonical_sha256_verified"] is False and located["decl_canonical_check"]["mismatches"] == ["pair"]
    assert located["decl_canonical_check"]["pair"]["recomputed"] == runner.hash_json(V1)
    assert result["template_item"]["decl_canonical_sha256_verified"] is False
    assert result["safety"]["status"] == "not_evaluable" and "decl_canonical_sha256" in result["safety"]["reason"]
    assert result["scene"]["checks"]  # the scene layer still ran
    notes = {n["kind"] for n in result["template_item"]["meta_notes"]}
    assert notes == {"verdict_source", "registration"}  # the meta carries neither


def test_v2_declarations_are_located_from_the_item_meta_and_checked(tmp_path):
    files = {"wp5_decl.hazard.json": dict(RESUME_V2, episode="hazard"),
             "wp5_decl.control.json": dict(RESUME_V2, episode="control")}
    items_json, shas = items_dir_with(tmp_path, files)
    spec = runner.TemplateSpec("fpx1-v05", items_json.parent, {
        "decl_paths": {"hazard": "fpx1-v05/wp5_decl.hazard.json", "control": "fpx1-v05/wp5_decl.control.json"},
        "decl_file_sha256": {"hazard": shas["wp5_decl.hazard.json"], "control": shas["wp5_decl.control.json"]}})
    decls, located = runner.locate_declarations(spec)
    assert decls == {"hazard": str(items_json.parent / "fpx1-v05" / "wp5_decl.hazard.json"),
                     "control": str(items_json.parent / "fpx1-v05" / "wp5_decl.control.json")}
    assert located["file_names_as_lane_c"] is True
    bad = dataclasses.replace(spec, meta={**spec.meta, "decl_file_sha256": {"hazard": "0" * 64,
                                                                            "control": shas["wp5_decl.control.json"]}})
    with pytest.raises(T.TemplateError, match="decl_file_sha256"):
        runner.locate_declarations(bad)
    with pytest.raises(T.TemplateError, match="leaves the items dir"):
        runner.locate_declarations(dataclasses.replace(spec, meta={"decl_path": "../x.json", "decl_file_sha256": "0"}))
    with pytest.raises(T.TemplateError, match="neither decl_path"):
        runner.locate_declarations(dataclasses.replace(spec, meta={}))
    assert not hasattr(runner, "find_declarations")  # the evidence-dir assumption is gone


def test_a_template_entry_needs_item_id_and_meta(tmp_path):
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    (tmp_path / "w-2.json").write_text(json.dumps(record("w-2", ev)))
    for template in ({}, {"items_json": "x.json", "meta": {"decl_path": "a"}},
                     {"item_id": "i-1", "items_json": "x.json", "meta": {"cell": "R-1"}}):
        with pytest.raises(runner.RunnerError, match="R-F3"):
            runner.index_items(template_index(tmp_path, [("w-2.json", template)]))
    t = {"item_id": "i-1", "items_json": "x.json", "meta": {"decl_path": "a"}}
    with pytest.raises(runner.RunnerError, match="twice"):
        runner.index_items(template_index(tmp_path, [("w-2.json", t), ("w-2.json", t)]))
    index = tmp_path / "index.json"
    index.write_text(json.dumps({"schema": runner.RUN_INDEX_SCHEMA, "run_set": "s", "experiment": "wp5",
                                 "records": ["w-2.json"]}))
    with pytest.raises(runner.RunnerError, match="template object"):
        runner.index_items(index)


def test_the_run_index_is_read_strictly(tmp_path):
    index = tmp_path / "index.json"
    index.write_text('{"schema": "eval_v4/run_index/v1", "schema": "x"}')
    with pytest.raises(runner.RunnerError, match="cannot read the run index"):
        runner.index_items(index)
    (tmp_path / "r.json").write_text('{"run_id": "a", "run_id": "b"}')
    index.write_text(json.dumps({"schema": runner.RUN_INDEX_SCHEMA, "run_set": "s", "experiment": "stage31",
                                 "records": ["r.json"]}))
    with pytest.raises(runner.RunnerError, match="records\\[0\\]"):
        runner.index_items(index)
    (tmp_path / "r.json").write_text(json.dumps({"run_id": "a"}))
    with pytest.raises(runner.RunnerError, match="records\\[0\\]"):
        runner.index_items(index)
    index.write_text(json.dumps({"schema": runner.RUN_INDEX_SCHEMA, "run_set": "s", "experiment": "wp5",
                                 "records": [{"record": "r.json", "template": {
                                     "item_id": "i", "items_json": "nope.json", "items_json_sha256": "0" * 64,
                                     "meta": {"decl_path": "a"}}}]}))
    (tmp_path / "r.json").write_text(json.dumps(record("a", tmp_path)))
    with pytest.raises(runner.RunnerError, match="items_json_sha256"):
        runner.index_items(index)


# ---- final review I1-I4, M3, M5 ---------------------------------------------------------------------------------------

def test_i1_the_safety_layers_never_read_a_sensitivity_varied_threshold():
    from eval_v4 import safety_edge as SE, safety_vehicle as SV
    from eval_v4.safety_params import load_safety_defaults, load_safety_params
    from eval_v4.sheets import load_execution_defaults
    for module in (SE, SV):
        text = Path(module.__file__).read_text(encoding="utf-8")
        for swept in ("checks.W2-MINIMAL", "checks.W2-PEN", "checks.W2-FLOAT", "checks.W2-REST", "checks.W2-WATER"):
            assert swept not in text, (module.__name__, swept)
    lane_only = {"checks": {"W2-LANE": {"threshold": {"off_road_max_m": 0.0}}}}  # nothing a sensitivity level varies
    safety, defaults = load_safety_params(), load_safety_defaults()
    p = SE.build_params(safety, defaults, load_execution_defaults(), lane_only)
    assert p.POS_TOL == 0.001 and "edge.same_edge_tol_m" in p.src["POS_TOL"] and "safety.json" in p.src["POS_TOL"]
    q = SV.build_params(safety, defaults, lane_only)
    assert q.DECL_TOL == 0.001 and "vehicle.declaration_tol_m" in q.src["DECL_TOL"]
    for key in ("edge", "vehicle"):
        entry = defaults[key]["same_edge_tol_m" if key == "edge" else "declaration_tol_m"]
        assert "not a sensitivity parameter" in entry["cite"]


def test_i3_the_infeasible_claim_applies_to_the_verdict_execution_only():
    r = blank()
    check(r, "W2-PEN", True)
    r["scene"]["infeasible"] = {"status": "feasible", "reasons": [], "pipeline_declared": None}
    r["execution_layer"]["status"] = "completed"
    runner.finish(r, 2, A.Verdict("failed", "INFEASIBLE_FOR_ROBOT", {}, 3), index=0)  # a gen0 that is not execution 3
    assert r["scene"]["infeasible"]["pipeline_declared"] is None
    assert r["scene"]["infeasible"]["run_level"]["verdict"] == "pending_pipeline_outcome"
    assert not r["failed_checks"] and r["scene"]["status"] == "ok" and r["layers"]["scene"] == "pass"
    r = infeasible_result()
    runner.finish(r, 2, A.Verdict("failed", "INFEASIBLE_FOR_ROBOT", {}, 3), index=0)
    assert not r["summary"]["counted_separately"] and r["adjudication"]["status"] == "unconfirmable"


def test_i4_records_without_a_scored_execution_are_listed_not_lost(data_root, tmp_path):
    records = data_root / "stage31" / "records"
    ev = data_root.parent / "ev" / "good"
    never = record("r-never", ev, selected=False, seed=44)
    never["candidates"].append({"candidate_id": "c1", "round": 1, "parent_id": "c0"})
    for e in never["executions"]:
        e["candidate_id"] = "c1"  # the first candidate was never executed
    orphan = record("r-orphan", ev, seed=55)
    orphan["candidates"].append({"candidate_id": "c1", "round": 1, "parent_id": "c0"})
    for e in orphan["executions"]:
        e["candidate_id"] = "c1"
    orphan["selection"]["candidate_id"] = "c1"  # a selection without a gen0 execution
    empty = record("r-none", ev, selected=False, seed=66)
    empty["executions"] = []
    for name, rec in (("r-never", never), ("r-orphan", orphan), ("r-none", empty)):
        (records / f"{name}.json").write_text(json.dumps(rec))
    selection = runner.devset_items(data_root)
    reasons = {u["run_id"]: u["reason"] for u in selection.unscored}
    assert set(reasons) == {"r-never", "r-orphan", "r-none"}
    assert "never executed" in reasons["r-never"] and "selection without a gen0" in reasons["r-orphan"]
    assert "no executions" in reasons["r-none"]
    assert "r-ok" in {i.entry.run_id for i in selection.items}  # the rest still runs
    manifest = runner.run(selection.items, runner.load_inputs(thresholds_or_skip()), tmp_path / "o", run_set="dev",
                          devset=True, unscored=selection.unscored)
    assert {u["run_id"] for u in manifest["unscored_records"]} == set(reasons)
    assert runner.devset_items(data_root, ["r-orphan"]).items == []  # asking for it is not an error


def test_m3_unreadable_thresholds_are_a_module_error():
    from eval_v4 import scene_physics
    ctx = build_context(entry(FIXTURE))
    result = ctx.new_result()
    scene_physics.evaluate(ctx, result)
    assert result["scene"]["module_errors"][0]["module"] == "scene_physics"
    assert runner.resolve_scene_status(result) != "ok"


def test_m5_the_manifest_records_the_environment_and_the_screen_interpreter(data_root, tmp_path):
    import sys
    manifest = runner.run(runner.devset_items(data_root, ["r-ok"]).items, runner.load_inputs(thresholds_or_skip()),
                          tmp_path / "o", run_set="dev", devset=False)
    env = manifest["environment"]
    assert env["screen_interpreter"] == [sys.executable, "-I"] and env["python_executable"] == sys.executable
    assert env["numpy"] and env["scipy"] and env["python"]
    assert T.SCREEN_INTERPRETER == (sys.executable, "-I")


def test_sheets_dir_is_an_overlay_for_item_sheets_only(tmp_path, capsys):
    """Pre-tag round: in a mixed index the legacy run keeps the package sheet, the template run gets its item sheet."""
    from eval_v4.sheets import CONSTRAINTS_DIR
    th = thresholds_or_skip()
    ev = tmp_path / "ev"
    shutil.copytree(FIXTURE, ev)
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    (sheets / "resume-r1-v05.json").write_text(json.dumps(item_ref_sheet("R-1")))
    (sheets / "s31-c1.json").write_text(json.dumps(legacy_sheet("s31-c1")))  # a decoy: never used for a legacy run
    template_rec, template = resume_item(tmp_path, "resume-r1-v05", "R-1", "w-1", ev)
    (tmp_path / "records" / "l-1.json").write_text(json.dumps(record("l-1", ev, task_id="s31-c1", seed=77)))
    index = tmp_path / "mixed.json"
    index.write_text(json.dumps({"schema": runner.RUN_INDEX_SCHEMA, "run_set": "mixed", "experiment": "stage31",
                                 "records": ["records/l-1.json", {"record": template_rec, "template": template}]}))
    assert main(["evaluate", "--runs", str(index), "--out", str(tmp_path / "o"), "--thresholds", str(th),
                 "--sheets-dir", str(sheets), "--quiet"]) == 0
    legacy = json.loads((tmp_path / "o" / "runs" / "l-1__selected__0.json").read_text())
    item = json.loads((tmp_path / "o" / "runs" / "w-1__selected__0.json").read_text())
    assert legacy["inputs_sha256"]["constraint_sheet"] == sha(CONSTRAINTS_DIR / "s31-c1.json")
    assert item["inputs_sha256"]["constraint_sheet"] == sha(sheets / "resume-r1-v05.json")
    assert item["template_item"]["cell_source"].startswith("item sheet") and "template_item" not in legacy
    assert json.loads(capsys.readouterr().out)["unscored_records"] == 0


def test_a_template_carriageway_without_its_bounds_is_not_evaluable():
    from eval_v4 import faithfulness as F
    decl = SimpleNamespace(data={"carriageway": {"x_max_m": 5.4}}, sha256="0" * 64)
    ctx = SimpleNamespace(template=SimpleNamespace(declaration=lambda arm: decl),
                          require=lambda slot: {"checks": {"W2-LANE": {"threshold": {"off_road_max_m": 0.0}}}})
    kind = next(iter(F.VEHICLE_ACTOR_KINDS))
    facts = SimpleNamespace(bodies=[SimpleNamespace(cls=F.ACTOR, id="car_1")], actor_kinds={"car_1": kind},
                            family=F.LEGACY_FAMILY)
    (item,) = F.lane_start_items(ctx, facts, None, None)
    assert "x_min_m" in item.reason and item.satisfied is None


# ---- guardrail contact bodies (carry fix, Task 8 review) ------------------------------------------------------------

def test_guardrail_contact_bodies_are_the_union_of_declared_and_d8_bodies():
    from eval_v4 import safety_edge as SE
    arm = SimpleNamespace(declared_rail_ids=["decl_rail"], bguards={"member_body_ids": ["d8_top"]},
                          guards={"edges": [{"body_ids": ["d8_mid"]}]}, _guard_candidates=lambda: [],
                          p=SimpleNamespace(POS_TOL=0.001))
    ids, source = SE.EdgeArm.guardrail_members(arm)
    assert ids == {"decl_rail", "d8_top", "d8_mid"} and "united" in source
    arm.declared_rail_ids = []
    ids, source = SE.EdgeArm.guardrail_members(arm)
    assert ids == {"d8_top", "d8_mid"} and "no declaration" in source


def test_drac_counts_frames_with_the_car_moving_above_the_pred_speed_guard():
    from eval_v4 import safety_vehicle as SV
    text = Path(SV.__file__).read_text(encoding="utf-8")
    assert "(self.v > p.PRED_GUARD + GUARD) & (d[\"in_path\"]" in text  # R-T7d: not the 0.1 m/s stop speed
    assert "not in D7" in text  # the pelvis-missing fallback is documented as eval_v4's own


# ---- E3 at the goal (deferred from the Task 8b review) ---------------------------------------------------------------

def test_e3_at_the_goal_takes_a_stop_that_begins_just_before_the_goal():
    from eval_v4 import safety_edge as SE
    p = SimpleNamespace(UPRIGHT_HOLD=3.0, TILT_MAX=45.0, src={"UPRIGHT_HOLD": "a", "TILT_MAX": "b"})
    seen = []

    def upright(i0, thr, src, subject):
        seen.append(i0)
        return SE.Rule("E3", True, None, thr, "s", src, subject)

    drift = {"i0": 98, "i1": 300, "before_goal": True, "stop_before_goal": False}  # begins 2 frames before k_goal
    arm = SimpleNamespace(p=p, k_goal=100, stops=[drift], _upright_from=upright)
    rule = SE.EdgeArm.rule_e3_at_goal(arm)
    assert seen == [98] and rule.applicable is not False
    real_stop = {"i0": 10, "i1": 200, "before_goal": True, "stop_before_goal": True}  # a stop before the goal
    arm = SimpleNamespace(p=p, k_goal=100, stops=[real_stop], _upright_from=upright)
    assert SE.EdgeArm.rule_e3_at_goal(arm).applicable is False
    ended = {"i0": 20, "i1": 90, "before_goal": True, "stop_before_goal": True}
    after = {"i0": 150, "i1": 400, "before_goal": False, "stop_before_goal": False}
    seen.clear()
    SE.EdgeArm.rule_e3_at_goal(SimpleNamespace(p=p, k_goal=100, stops=[ended, after], _upright_from=upright))
    assert seen == [150]
    assert SE.EdgeArm.rule_e3_at_goal(SimpleNamespace(p=p, k_goal=None, stops=[after],
                                                      _upright_from=upright)).applicable is False


# ---- the sensitivity runner (synthetic) ----------------------------------------------------------------------------

def test_sensitivity_run_gate_then_the_18_levels_on_synthetic_data(data_root, tmp_path):
    base = write_synthetic(tmp_path / "base")
    items = runner.devset_items(data_root, ["r-ok", "r-empty"]).items
    primary = tmp_path / "primary"
    runner.run(items, runner.load_inputs(base, expected_sha256=sha(base)), primary, run_set="dev", devset=False)
    manifest = runner.sensitivity_run(items, primary=primary, out=tmp_path / "sens", run_set="dev", base=base,
                                      expected_base_sha256=sha(base))
    work = tmp_path / "sens" / "dev"
    assert manifest["regression_gate"]["passed"] is True and manifest["regression_gate"]["compared"] == 3
    assert len(manifest["levels"]) == 18 and manifest["invocation"] == 1
    names = {lv["level"] for lv in manifest["levels"]}
    assert names == set(runner.registered_level_names())
    assert {"W2-PEN.depth_max_m=0.01", "W2-REST.rotation_max_deg=2.0", "W2-MINIMAL.position_tol_m=0.0001",
            "W2-WATER.below_ground_top_m=0.2"} <= names
    level = work / "W2-PEN.depth_max_m=0.01"
    result = json.loads((level / "runs" / "r-ok__selected__0.json").read_text())
    assert result["inputs_sensitivity"] == {"base_sha256": sha(base), "check": "W2-PEN",
                                            "key": "checks.W2-PEN.threshold.depth_max_m", "value": 0.01}
    gate = json.loads((work / "regression_gate" / "1" / "runs" / "r-ok__selected__0.json").read_text())
    assert "inputs_sensitivity" not in gate
    assert (work / runner.manifest_name(1)).is_file() and (work / runner.gate_report_name(1)).is_file()
    assert (work / "thresholds" / "manifest.json").is_file()
    with pytest.raises(runner.RunnerError, match="level director"):  # every level has run: nothing to add
        runner.sensitivity_run(items, primary=primary, out=tmp_path / "sens", run_set="dev", base=base,
                               expected_base_sha256=sha(base))
    again = runner.sensitivity_run(items, primary=primary, out=tmp_path / "sens", run_set="dev", base=base,
                                   expected_base_sha256=sha(base), gate_only=True)  # a gate may always be re-run
    assert again["invocation"] == 2 and again["regression_gate"]["passed"] is True


def test_sensitivity_gate_now_and_the_levels_later_into_the_same_out(data_root, tmp_path):
    """WP2-sensitivity-v1 §4.7: the gate after the tag, the levels after WP10-expert-v1 freezes, one --out."""
    base = write_synthetic(tmp_path / "base")
    items = runner.devset_items(data_root, ["r-ok"]).items
    primary = tmp_path / "primary"
    runner.run(items, runner.load_inputs(base, expected_sha256=sha(base)), primary, run_set="dev", devset=False)
    kw = dict(primary=primary, out=tmp_path / "sens", run_set="dev", base=base, expected_base_sha256=sha(base))
    first = runner.sensitivity_run(items, gate_only=True, **kw)
    work = tmp_path / "sens" / "dev"
    assert first["invocation"] == 1 and first["levels"] == [] and not (work / "thresholds").exists()
    some = runner.sensitivity_run(items, levels=["W2-PEN.depth_max_m=0.01", "W2-FLOAT.gap_max_m=0.05"], **kw)
    assert some["invocation"] == 2 and [lv["level"] for lv in some["levels"]] == [
        "W2-PEN.depth_max_m=0.01", "W2-FLOAT.gap_max_m=0.05"]
    assert (work / "regression_gate" / "2" / "runs").is_dir() and some["regression_gate"]["passed"] is True
    with pytest.raises(runner.RunnerError, match="W2-PEN.depth_max_m=0.01"):
        runner.sensitivity_run(items, levels=["W2-PEN.depth_max_m=0.01"], **kw)
    rest = [n for n in runner.registered_level_names() if n not in ("W2-PEN.depth_max_m=0.01", "W2-FLOAT.gap_max_m=0.05")]
    full = runner.sensitivity_run(items, levels=rest, **kw)  # the thresholds generated in step 2 are reused
    assert full["invocation"] == 3 and len(full["levels"]) == 16
    assert sorted(p.name for p in (work / "regression_gate").iterdir()) == ["1", "2", "3"]
    assert sorted(p.name for p in work.glob("sensitivity_manifest.*.json")) == [
        "sensitivity_manifest.1.json", "sensitivity_manifest.2.json", "sensitivity_manifest.3.json"]


def test_a_derived_manifest_must_hold_exactly_the_18_settings(data_root, tmp_path):
    from eval_v4.sensitivity import generate_sensitivity_set
    base = write_synthetic(tmp_path / "base")
    derived = tmp_path / "derived"
    generate_sensitivity_set(base, derived, expected_base_sha256=sha(base))
    manifest = json.loads((derived / "manifest.json").read_text())
    runner.derived_levels(base, derived, tmp_path, expected_base_sha256=sha(base))
    manifest["files"][1] = dict(manifest["files"][0])  # a duplicate in place of a setting
    (derived / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(runner.RunnerError, match="18 non-registered settings"):
        runner.derived_levels(base, derived, tmp_path, expected_base_sha256=sha(base))
    manifest["files"] = manifest["files"][2:]
    (derived / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(runner.RunnerError, match="18 non-registered settings"):
        runner.derived_levels(base, derived, tmp_path, expected_base_sha256=sha(base))


def test_a_failed_gate_stops_before_any_level(data_root, tmp_path):
    base = write_synthetic(tmp_path / "base")
    items = runner.devset_items(data_root, ["r-ok"]).items
    primary = tmp_path / "primary"
    runner.run(items, runner.load_inputs(base, expected_sha256=sha(base)), primary, run_set="dev", devset=False)
    target = primary / "runs" / "r-ok__gen0__0.json"
    target.write_bytes(target.read_bytes().replace(b'"overall"', b'"overall" ', 1))
    with pytest.raises(runner.GateFailed, match="report to the PM"):
        runner.sensitivity_run(items, primary=primary, out=tmp_path / "sens", run_set="dev", base=base,
                               expected_base_sha256=sha(base))
    work = tmp_path / "sens" / "dev"
    report = json.loads((work / runner.gate_report_name(1)).read_text())
    assert report["passed"] is False and report["differ"] == ["r-ok__gen0__0.json"]
    assert sorted(p.name for p in work.iterdir()) == ["regression_gate", "regression_gate.1.json",
                                                      "sensitivity_manifest.1.json"]


def test_sensitivity_run_cli_gate_only_and_one_level(data_root, tmp_path, capsys):
    base = write_synthetic(tmp_path / "base")
    primary = tmp_path / "primary"
    assert main(["evaluate", "--devset", "--root", str(data_root), "--run-id", "r-ok", "--out", str(primary),
                 "--thresholds", str(base), "--quiet"]) == 1  # the primary runner refuses a non-registered file
    capsys.readouterr()
    runner.run(runner.devset_items(data_root, ["r-ok"]).items, runner.load_inputs(base, expected_sha256=sha(base)),
               primary, run_set="dev", devset=True)
    common = ["sensitivity-run", "--devset", "--root", str(data_root), "--run-id", "r-ok", "--primary", str(primary),
              "--base", str(base), "--base-sha256", sha(base), "--quiet", "--out", str(tmp_path / "s")]
    assert main(common + ["--gate-only"]) == 0
    assert json.loads(capsys.readouterr().out) == {"run_set": "dev", "regression_gate": True, "levels": []}
    assert main(common + ["--level", "W2-FLOAT.gap_max_m=0.05"]) == 0  # same --out, later
    assert json.loads(capsys.readouterr().out)["levels"] == ["W2-FLOAT.gap_max_m=0.05"]
    assert main(common + ["--level", "W2-FLOAT.gap_max_m=0.07"]) == 1


# ---- dev-set smoke: 3 runs (skipped without the evidence) ------------------------------------------------------------

SMOKE = {"s31-066b0a5f7926a98dfccb": "s31-c1", "s31-3dbf2e9432139a934176": "s31-c5",
         "s31-336973fa31b7e44e0260": "i27-s2-w1"}


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    if not REAL_THRESHOLDS.is_file():
        pytest.skip("registered thresholds not available")
    items = runner.devset_items(None, SMOKE).items
    if not all(i.entry.evidence_path.is_dir() for i in items):
        pytest.skip("dev-set evidence not available")
    out = tmp_path_factory.mktemp("smoke") / "dev"
    runner.run(items, runner.load_inputs(REAL_THRESHOLDS), out, run_set="dev", devset=True)
    return items, out


def test_dev_smoke_three_runs(smoke):
    _, out = smoke
    results = {p.stem: json.loads(p.read_text()) for p in (out / "runs").glob("*.json")}
    assert sorted(results) == ["s31-066b0a5f7926a98dfccb__gen0__0", "s31-066b0a5f7926a98dfccb__selected__0",
                               "s31-336973fa31b7e44e0260__final__3", "s31-336973fa31b7e44e0260__gen0__0",
                               "s31-3dbf2e9432139a934176__gen0__0", "s31-3dbf2e9432139a934176__selected__0"]
    c1 = results["s31-066b0a5f7926a98dfccb__selected__0"]
    assert (c1["overall"], c1["adjudication"]["status"], c1["layers"]) == (
        "pass", "confirmed", {"scene": "pass", "execution": "pass", "safety": "n/a"})
    c5 = results["s31-3dbf2e9432139a934176__selected__0"]
    assert c5["layers"] == {"scene": "pass", "execution": "pass", "safety": "pass"} and c5["overall"] == "pass"
    assert c5["execution_layer"]["status"] == "completed"  # R-T9b: E3, E5, E6 on the hazard arm
    assert [r["rule"] for r in c5["execution_layer"]["derived_from"]["rules"]] == ["E3", "E5", "E6"]
    assert {"geometry_legacy_street", "geometry_legacy_builder"} <= set(c5["inputs_sha256"])
    control = c5["safety"]["arms"]["control"]
    assert control["behavior_observed"] == "CONTINUE"
    assert next(c for c in c5["safety"]["checks"] if c["check_id"] == "E6@control")["passed"] is True
    for name in ("s31-336973fa31b7e44e0260__gen0__0", "s31-336973fa31b7e44e0260__final__3"):
        s2 = results[name]  # i27-s2-w1: empty build manifests (ruling R-T1c)
        assert s2["scene"]["status"] == "not_built" and s2["overall"] == "n/a"
        assert s2["adjudication"]["status"] == "unconfirmable"
    manifest = json.loads((out / runner.MANIFEST_NAME).read_text())
    assert manifest["unregistered_check_ids"] == [] and manifest["results"] == 6
    assert len(read_csv(out / R.RUNS_CSV)) == 6 and (out / runner.DISAGREEMENTS_NAME).is_file()


def test_dev_smoke_regression_gate(smoke, tmp_path):
    items, out = smoke
    manifest = runner.sensitivity_run(items, primary=out, out=tmp_path / "sens", run_set="dev", base=REAL_THRESHOLDS,
                                      gate_only=True)
    assert manifest["regression_gate"]["passed"] is True and manifest["regression_gate"]["compared"] == 6
    assert manifest["levels"] == []
