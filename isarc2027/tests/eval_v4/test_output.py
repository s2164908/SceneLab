import json

import pytest

import eval_v4
from eval_v4.output import add_check, new_run_result, write_result
from eval_v4.source import source_sha256

INPUTS = {"constraint_sheet": "a" * 64, "thresholds": "b" * 64, "safety_params": "c" * 64}


def make(role="selected", index=0) -> dict:
    return new_run_result(
        run_id="r1", task_id="i27-s2-w1", experiment="e1",
        execution={"index": index, "role": role, "evidence_dir": "/ev", "evidence_sha256": {}},
        inputs_sha256=INPUTS)


def test_skeleton_shape():
    result = make()
    assert result["schema"] == "eval_v4/run/v1"
    assert result["eval_v4_version"] == eval_v4.__version__
    assert result["eval_v4_source_sha256"] == source_sha256()
    assert result["inputs_sha256"] == INPUTS
    assert result["scene"] == {"status": "not_evaluable", "checks": [], "faithfulness": None, "infeasible": None}
    assert result["execution_layer"] == {"status": "not_evaluable", "outcome_code": None, "checks": [], "events": []}
    assert result["safety"]["grade"] == "n/a" and result["safety"]["failed_rules"] == []
    assert result["layers"] == {"scene": "n/a", "execution": "n/a", "safety": "n/a"}
    assert result["overall"] == "n/a" and result["adjudication"] is None and result["summary"] == {}
    assert result["execution"] == {"index": 0, "role": "selected", "evidence_dir": "/ev", "evidence_sha256": {}}


def test_instances_do_not_share_state():
    a, b = make(), make()
    a["failed_checks"].append(1)
    assert b["failed_checks"] == []


@pytest.mark.parametrize("role", ["gen0", "selected", "final", "reference_controller"])
def test_valid_roles(role):
    assert make(role=role)["execution"]["role"] == role


@pytest.mark.parametrize("role,index", [("other", 0), ("selected", -1), ("selected", "0"), ("selected", True)])
def test_bad_role_or_index(role, index):
    with pytest.raises(ValueError):
        make(role=role, index=index)


def test_add_check_pass_and_fail():
    result = make()
    kw = dict(subject="pick_object", unit="m", source="default:x")
    add_check(result, "scene", check_id="W2-PEN", value=0.0, threshold=0.01, passed=True, **kw)
    assert result["failed_checks"] == []
    add_check(result, "execution_layer", check_id="X", value=2, threshold=1, passed=False, **kw)
    assert len(result["scene"]["checks"]) == 1 and len(result["execution_layer"]["checks"]) == 1
    assert result["failed_checks"] == [{"check_id": "X", "layer": "execution", "value": 2, "threshold": 1}]
    add_check(result, "scene", check_id="Y", value=2, threshold=1, passed=False, **kw)
    assert result["failed_checks"][-1]["layer"] == "scene"
    assert result["scene"]["checks"][-1]["source"] == "default:x"


@pytest.mark.parametrize("source", ["", "   ", None])
def test_add_check_requires_source(source):
    with pytest.raises(ValueError):
        add_check(make(), "scene", check_id="a", subject="s", value=1, threshold=1, unit=None,
                  passed=True, source=source)


def test_add_check_bad_layer():
    with pytest.raises(ValueError):
        add_check(make(), "safety", check_id="a", subject="s", value=1, threshold=1, unit=None,
                  passed=True, source="x")


def test_write_result_and_refuse_overwrite(tmp_path):
    result = make(role="gen0", index=2)
    path = write_result(result, tmp_path)
    assert path.name == "r1__gen0__2.json"
    text = path.read_text(encoding="utf-8")
    assert json.loads(text) == result
    assert text.startswith('{\n  "adjudication"')  # indent=2, sorted keys
    with pytest.raises(FileExistsError):
        write_result(result, tmp_path)


@pytest.mark.parametrize("run_id", ["../x", "a/b", ".hidden", ""])
def test_write_result_rejects_unsafe_run_ids(tmp_path, run_id):
    result = new_run_result(run_id=run_id, task_id="t", experiment="e",
                            execution={"index": 0, "role": "selected"}, inputs_sha256={})
    with pytest.raises(ValueError, match="run_id"):
        write_result(result, tmp_path)


def test_inputs_sensitivity_is_absent_unless_given():
    assert "inputs_sensitivity" not in make()
    meta = {"base_sha256": "a" * 64, "check": "W2-PEN", "key": "checks.W2-PEN.threshold.depth_max_m", "value": 0.01}
    result = new_run_result(run_id="r1", task_id="i27-s2-w1", experiment="e1", inputs_sha256=INPUTS, inputs_sensitivity=meta,
                            execution={"index": 0, "role": "selected", "evidence_dir": "/ev", "evidence_sha256": {}})
    assert result["inputs_sensitivity"] == meta and result["inputs_sensitivity"] is not meta
    without = make()
    result.pop("inputs_sensitivity")
    assert result == without
