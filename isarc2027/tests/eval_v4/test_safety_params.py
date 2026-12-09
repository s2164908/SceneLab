"""The safety parameter file: the startup check of DESIGN 2.5.1, the defaults of G's text, the pair notes."""

import ast
import copy
import hashlib
import json
from pathlib import Path

import pytest

from eval_v4 import safety_params as SP
from eval_v4.sheets import DataFileError
from eval_v4.thresholds import ThresholdsError

COLD = Path("/mnt/cold/scenelab-isarc27/safety-review/safety_params.json")


def real() -> dict:
    return json.loads(SP.SAFETY_PARAMS_PATH.read_text(encoding="utf-8"))


def write(tmp_path, data, name="sp.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def refused(tmp_path, data, needle: str):
    with pytest.raises(SP.SafetyParamsError) as info:
        SP.load_safety_params(write(tmp_path, data), expected_sha256=None)
    assert needle in str(info.value), str(info.value)


def test_the_package_copy_is_gs_file_byte_for_byte():
    raw = SP.SAFETY_PARAMS_PATH.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SP.REGISTERED_SAFETY_PARAMS_SHA256
    if COLD.is_file():
        assert COLD.read_bytes() == raw


def test_the_registered_file_passes_the_startup_check():
    data = SP.load_safety_params()
    assert data["_sha256"] == SP.REGISTERED_SAFETY_PARAMS_SHA256
    assert SP.param(data, "vehicle_pedestrian.margin_m") == 2.0
    assert SP.param(data, "extensions.vehicle_pedestrian.passing_speed_tolerance_m_s") == 0.2


def test_a_wrong_sha_is_refused(tmp_path):
    with pytest.raises(ThresholdsError):
        SP.load_safety_params(write(tmp_path, real()))  # default expects the registered sha256


def test_unknown_keys_are_refused(tmp_path):
    data = real()
    data["extensions"]["vehicle_pedestrian"]["new_rule_m"] = 1.0
    refused(tmp_path, data, "unknown key 'extensions.vehicle_pedestrian.new_rule_m'")
    data = real()
    data["extensions"]["cranes"] = {"swing_m": 3.0}
    refused(tmp_path, data, "unknown extensions section 'cranes'")
    data = real()
    data["vehicle_pedestrian"]["horn_s"] = 1.0
    refused(tmp_path, data, "unknown key 'vehicle_pedestrian.horn_s'")
    data = real()
    data["extra"] = {}
    refused(tmp_path, data, "unknown top-level key 'extra'")


def test_a_missing_implemented_extension_key_is_refused(tmp_path):
    for key in ("response_decel_m_s2", "episode_margin_s", "carriageway_x_m"):
        data = real()
        del data["extensions"]["vehicle_pedestrian"][key]
        refused(tmp_path, data, f"missing implemented key 'extensions.vehicle_pedestrian.{key}'")
    data = real()
    del data["vehicle_pedestrian"]["clear_hold_s"]
    refused(tmp_path, data, "missing implemented key 'vehicle_pedestrian.clear_hold_s'")


def test_a_recognised_but_unimplemented_key_may_be_absent(tmp_path):
    data = real()
    del data["vehicle_pedestrian"]["passing_lateral_m"]  # kept for reference only (DESIGN 2.5.1)
    del data["extensions"]["intermediate"]
    SP.load_safety_params(write(tmp_path, data), expected_sha256=None)


def test_requires_extensions_must_be_true(tmp_path):
    data = real()
    data["requires_extensions"] = False
    refused(tmp_path, data, "requires_extensions must be true")


def test_a_changed_model_text_is_refused(tmp_path):
    data = real()
    data["extensions"]["vehicle_pedestrian"]["time_limit_formula"] = "L_route / v_cmd * time_limit_factor"
    refused(tmp_path, data, "time_limit_formula: the model text differs")


def test_types_are_checked(tmp_path):
    data = real()
    data["extensions"]["vehicle_pedestrian"]["accel_m_s2"] = "1.5"
    refused(tmp_path, data, "accel_m_s2: expected a number")
    data = real()
    data["extensions"]["vehicle_pedestrian"]["carriageway_x_m"] = [5.4, -1.8]
    refused(tmp_path, data, "carriageway_x_m: expected a pair")


def test_a_sources_entry_must_name_a_parameter(tmp_path):
    data = real()
    data["sources"]["extensions.vehicle_pedestrian.ghost"] = {"kind": "假设", "ref": "x"}
    refused(tmp_path, data, "sources entry 'extensions.vehicle_pedestrian.ghost'")


def test_param_reads_only_implemented_keys():
    data = SP.load_safety_params()
    with pytest.raises(SP.SafetyParamsError):
        SP.param(data, "vehicle_pedestrian.passing_lateral_m")


def test_param_source_cites_gs_sources_entry():
    data = SP.load_safety_params()
    text = SP.param_source(data, "extensions.vehicle_pedestrian.ttc_serious_s")
    assert text.startswith("safety_params.json:extensions.vehicle_pedestrian.ttc_serious_s (文献: Swedish")
    assert SP.param_source(data, "extensions.vehicle_pedestrian.on_zone") == \
        "safety_params.json:extensions.vehicle_pedestrian.on_zone"


def test_every_key_of_gs_file_is_recognised_and_every_recognised_key_is_in_it():
    data = real()
    present = set()
    for section in SP.RECOGNISED:
        node = SP._section(data, section)
        present |= {f"{section}.{k}" for k in node}
    assert present == SP.recognised_paths()


def test_safety_defaults_name_their_wording():
    defaults = SP.load_safety_defaults()
    value, source = SP.default_value(defaults, "vehicle.decel_window_s")
    assert value == 0.1 and "defaults/safety.json" in source and "§d.2" in source
    for key in ("heading_update_speed_m_s", "initial_heading_xz", "evasive_onset_after_s", "evasive_onset_window_s"):
        SP.default_value(defaults, f"vehicle.{key}")


def test_safety_defaults_must_name_the_registered_files(tmp_path):
    data = json.loads(SP.SAFETY_DEFAULTS_PATH.read_text(encoding="utf-8"))
    bad = copy.deepcopy(data)
    bad["safety_params"]["sha256"] = "0" * 64
    with pytest.raises(DataFileError):
        SP.load_safety_defaults(write(tmp_path, bad))
    bad = copy.deepcopy(data)
    del bad["vehicle"]["decel_window_s"]["cite"]
    with pytest.raises(DataFileError):
        SP.load_safety_defaults(write(tmp_path, bad, "b.json"))


def test_pair_notes_flag_the_condition_flip_pairs_and_the_o2_c9_note():
    notes = SP.load_pair_notes()
    for task in ("s31-c6", "o1-c6-s", "o2-c6"):
        assert SP.pair_note(notes, task)["condition_flip_pair"] is True
    o2c9 = SP.pair_note(notes, "o2-c9")
    assert o2c9["condition_flip_pair"] is False and "lane change" in o2c9["note"] and o2c9["note_arm"] == "hazard"
    assert SP.pair_note(notes, "s31-c8") == {**SP.pair_note(notes, "s31-c8"), "condition_flip_pair": False,
                                            "note": None}
    text = (SP.PACKAGE_DIR / "constraints" / "SOURCES.md").read_text(encoding="utf-8")
    for task in notes["condition_flip_pairs"]:
        row = next(line for line in text.splitlines() if line.startswith(f"| {task} |"))
        assert "condition-flip pair" in row


def test_the_loader_holds_no_threshold_number():
    tree = ast.parse(Path(SP.__file__).read_text(encoding="utf-8"))
    numbers = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
               and not isinstance(n.value, bool)}
    assert numbers <= {0, 1, 2}, numbers
