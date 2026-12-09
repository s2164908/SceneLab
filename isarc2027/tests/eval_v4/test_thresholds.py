import hashlib
import json
from pathlib import Path

import pytest

from eval_v4.thresholds import ThresholdsError, load_safety_params, load_thresholds, threshold

REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
REAL_SAFETY = Path("/mnt/cold/scenelab-isarc27/safety-review/safety_params.json")


def write(tmp_path, data, name="t.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def thresholds(**checks) -> dict:
    return {"schema": "eval_v4/wp2_thresholds/v1", "checks": checks}


def test_loads_and_adds_sha(tmp_path):
    path = write(tmp_path, thresholds(A={"threshold": {"x": 1}, "pending_review": False}))
    data = load_thresholds(path)
    assert data["_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert data["checks"]["A"]["threshold"] == {"x": 1}


def test_wrong_schema(tmp_path):
    with pytest.raises(ThresholdsError):
        load_thresholds(write(tmp_path, {"schema": "other", "checks": {}}))


def test_expected_sha_match_and_mismatch(tmp_path):
    path = write(tmp_path, thresholds())
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    assert load_thresholds(path, expected_sha256=sha)["_sha256"] == sha
    with pytest.raises(ThresholdsError, match="differs"):
        load_thresholds(path, expected_sha256="0" * 64)


def test_strict_rejects_pending_check(tmp_path):
    path = write(tmp_path, thresholds(A={"pending_review": True}, B={"pending_review": False}))
    assert "_sha256" in load_thresholds(path)
    with pytest.raises(ThresholdsError, match="A"):
        load_thresholds(path, strict=True)


def test_strict_rejects_pending_constant(tmp_path):
    consts = {"L_m": {"value": 1.0, "pending_review": True}, "z": {"value": 2, "pending_review": False}}
    path = write(tmp_path, thresholds(R={"constants": consts, "pending_review": False}))
    with pytest.raises(ThresholdsError, match="R.constants.L_m"):
        load_thresholds(path, strict=True)


def test_strict_passes_when_nothing_pending(tmp_path):
    consts = {"z": {"value": 2, "pending_review": False}}
    path = write(tmp_path, thresholds(R={"constants": consts, "pending_review": False}, S={}))
    assert load_thresholds(path, strict=True)["checks"]["S"] == {}


def test_not_json(tmp_path):
    path = tmp_path / "t.json"
    path.write_text("nope", encoding="utf-8")
    with pytest.raises(ThresholdsError):
        load_thresholds(path)


def test_safety_params(tmp_path):
    path = write(tmp_path, {"schema": "eval_v4/safety_params/v1", "humanoid_edge": {"stop_min_m": 1}})
    data = load_safety_params(path)
    assert data["_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ThresholdsError):
        load_safety_params(path, expected_sha256="1" * 64)
    with pytest.raises(ThresholdsError):
        load_safety_params(write(tmp_path, thresholds(), "u.json"))


def test_real_files_load_if_present():
    if not (REAL_THRESHOLDS.exists() and REAL_SAFETY.exists()):
        pytest.skip("real threshold files not available")
    assert load_thresholds(REAL_THRESHOLDS)["schema"] == "eval_v4/wp2_thresholds/v1"
    assert load_safety_params(REAL_SAFETY)["schema"] == "eval_v4/safety_params/v1"


def test_duplicate_keys_are_rejected(tmp_path):
    path = tmp_path / "t.json"
    path.write_text('{"schema": "eval_v4/wp2_thresholds/v1", "checks": {}, "checks": {"x": {}}}')
    with pytest.raises(ThresholdsError, match="duplicate key"):
        load_thresholds(path)


def test_threshold_accessor():
    data = thresholds(**{"W2-PEN": {"threshold": {"depth_max_m": 0.02}}, "W2-SIZE": {"threshold": {"h": [0.72, 0.76]}},
                         "R": {"worked_values": {"r_0.3985_pick_max_m": 0.18}}})
    assert threshold(data, "checks.W2-PEN.threshold.depth_max_m") == 0.02
    assert threshold(data, "checks.W2-PEN.threshold") == {"depth_max_m": 0.02}
    assert threshold(data, "checks.W2-SIZE.threshold.h") == [0.72, 0.76]
    assert threshold(data, ["checks", "R", "worked_values", "r_0.3985_pick_max_m"]) == 0.18  # a key with a dot
    assert threshold(data, ("schema",)) == "eval_v4/wp2_thresholds/v1"


@pytest.mark.parametrize("path", [
    "checks.W2-NOPE.threshold.depth_max_m", "checks.W2-PEN.threshold.nope", "checks.W2-PEN.nope.depth_max_m",
    "checks.W2-PEN.threshold.depth_max_m.deeper", "checks.W2-SIZE.threshold.h.0", "nope", "checks..W2-PEN",
    "", [], ["checks", ""]])
def test_threshold_accessor_raises_on_a_missing_path(path):
    data = thresholds(**{"W2-PEN": {"threshold": {"depth_max_m": 0.02}}, "W2-SIZE": {"threshold": {"h": [0.72]}}})
    with pytest.raises(ThresholdsError):
        threshold(data, path)


def test_threshold_accessor_message_names_the_missing_segment():
    data = thresholds(**{"W2-PEN": {"threshold": {}}})
    with pytest.raises(ThresholdsError, match=r"'depth_max_m' is missing under checks\.W2-PEN\.threshold"):
        threshold(data, "checks.W2-PEN.threshold.depth_max_m")


def test_threshold_accessor_reads_the_registered_file_if_present():
    if not REAL_THRESHOLDS.exists():
        pytest.skip("real threshold file not available")
    data = load_thresholds(REAL_THRESHOLDS)
    assert threshold(data, "checks.W2-PEN.threshold.depth_max_m") == 0.02
    assert threshold(data, "checks.W2-REST.threshold.rotation_max_deg") == 5.0
    assert threshold(data, "checks.W2-MINIMAL.threshold.position_tol_m") == 0.001


def test_primary_loader_rejects_any_sensitivity_of_field(tmp_path):
    data = thresholds(A={"threshold": {"x": 1.0}})
    data["sensitivity_of"] = {"base_sha256": "0" * 64, "check": "A", "key": "checks.A.threshold.x", "value": 1.0}
    path = write(tmp_path, data)
    with pytest.raises(ThresholdsError, match="sensitivity"):
        load_thresholds(path)
    with pytest.raises(ThresholdsError, match="base_path"):  # sensitivity mode without the registered file to compare
        load_thresholds(path, sensitivity=True)


def test_sensitivity_mode_on_a_plain_file_is_the_primary_loader(tmp_path):
    path = write(tmp_path, thresholds(A={"threshold": {"x": 1.0}, "pending_review": False}))
    assert load_thresholds(path, sensitivity=True) == load_thresholds(path)
    assert load_thresholds(path, sensitivity=True, base_path=path, expected_base_sha256=None) == load_thresholds(path)
    with pytest.raises(ValueError):
        load_thresholds(path, base_path=path, expected_base_sha256=None)
