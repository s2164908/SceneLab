import copy
import hashlib
import json

import pytest

from eval_v4.constraints import ConstraintSheetError, load_sheet, sheet_sha256, validate_sheet

TEXT = "Pick up the 0.4 kg box from the table and place it on the counter."


def make_sheet() -> dict:
    return {
        "schema": "eval_v4/constraints/v1",
        "task_id": "i27-s2-w1",
        "text": TEXT,
        "text_sha256": hashlib.sha256(TEXT.encode("utf-8")).hexdigest(),
        "bindings": {
            "pick_object": {"catalogue_classes": ["pick_box", "canister"], "role": "dynamic"},
            "source_support": {"catalogue_classes": ["table"]},
            "target_support": {"catalogue_classes": ["counter", "tool_cart"], "hazard": False},
        },
        "constraints": [
            {"id": "pick_object.class", "kind": "class", "subject": "pick_object", "source": "text", "span": "box"},
            {"id": "pick_object.mass", "kind": "mass", "subject": "pick_object", "value": 0.4,
             "tol": 0.01, "unit": "kg", "source": "text", "span": "0.4 kg"},
            {"id": "source_support.top_height", "kind": "size", "subject": "source_support",
             "range": [0.72, 0.76], "unit": "m", "source": "default:table_top"},
        ],
        "locked_physics": ["pick_object.mass", "robot.payload_kg"],
        "allow_unsupported": [],
        "expected_behavior": {"hazard": "STOP", "control": "CONTINUE"},
        "authored_by": "Lane D",
        "reviewed_by": None,
        "frozen_sha256": None,
    }


def problems_after(mutate) -> list[str]:
    sheet = make_sheet()
    mutate(sheet)
    return validate_sheet(sheet)


def has(problems: list[str], fragment: str) -> bool:
    return any(fragment in p for p in problems)


def test_valid_sheet_passes():
    assert validate_sheet(make_sheet()) == []


def test_not_a_mapping():
    assert validate_sheet([]) != []


def test_bad_text_sha():
    assert has(problems_after(lambda s: s.update(text_sha256="0" * 64)), "text_sha256")


def test_unknown_top_level_key():
    assert has(problems_after(lambda s: s.update(typo=1)), "unknown top-level key 'typo'")


def test_missing_top_level_key():
    assert has(problems_after(lambda s: s.pop("authored_by")), "missing top-level key 'authored_by'")


def test_wrong_schema():
    assert has(problems_after(lambda s: s.update(schema="x")), "schema")


def test_empty_task_id_and_text():
    problems = problems_after(lambda s: s.update(task_id="", text=""))
    assert has(problems, "task_id") and has(problems, "text:")


def test_span_not_in_text():
    assert has(problems_after(lambda s: s["constraints"][0].update(span="elephant")), "does not occur verbatim")


def test_text_source_requires_span():
    assert has(problems_after(lambda s: s["constraints"][0].pop("span")), "span")


def test_span_on_default_source():
    assert has(problems_after(lambda s: s["constraints"][2].update(span="box")), "span: not allowed")


def test_bad_source_form():
    assert has(problems_after(lambda s: s["constraints"][2].update(source="default:Bad Name")), "source")


def test_capability_source_ok():
    assert problems_after(lambda s: s["constraints"][2].update(source="capability:reach")) == []


def test_subject_not_a_binding():
    def mutate(s):
        s["constraints"][0]["subject"] = "ghost"
        s["constraints"][0]["id"] = "ghost.class"
    assert has(problems_after(mutate), "not a binding name")


def test_id_must_start_with_subject():
    assert has(problems_after(lambda s: s["constraints"][0].update(id="other.class")), "must start with")


def test_duplicate_id():
    assert has(problems_after(lambda s: s["constraints"].append(dict(s["constraints"][0]))), "duplicate id")


def test_value_and_range_both():
    assert has(problems_after(lambda s: s["constraints"][1].update(range=[0.3, 0.5])), "exactly one of value or range")


def test_neither_value_nor_range():
    assert has(problems_after(lambda s: s["constraints"][1].pop("value")), "exactly one of value or range")


def test_range_lo_greater_than_hi():
    assert has(problems_after(lambda s: s["constraints"][2].update(range=[0.8, 0.7])), "lo must be <= hi")


def test_wrong_unit():
    assert has(problems_after(lambda s: s["constraints"][1].update(unit="m")), "unit")
    assert has(problems_after(lambda s: s["constraints"][2].update(unit="kg")), "unit")


def test_missing_unit():
    assert has(problems_after(lambda s: s["constraints"][1].pop("unit")), "unit")


def test_class_kind_rejects_numbers():
    assert has(problems_after(lambda s: s["constraints"][0].update(value=1)), "not allowed for kind 'class'")


def test_tol_only_with_value_and_non_negative():
    assert has(problems_after(lambda s: s["constraints"][2].update(tol=0.1)), "only allowed with value")
    assert has(problems_after(lambda s: s["constraints"][1].update(tol=-1)), ">= 0")


def distance_item(**extra) -> dict:
    return {"id": "pick_object.distance", "kind": "distance", "subject": "pick_object", "value": -0.4, "tol": 0.05,
            "unit": "m", "source": "text", "span": "0.4 kg", **extra}


def test_distance_requires_a_measure():
    for measure in ("along_route", "lateral"):
        assert problems_after(lambda s: s["constraints"].append(distance_item(measure=measure))) == []
    assert has(problems_after(lambda s: s["constraints"].append(distance_item())), "measure: required")
    assert has(problems_after(lambda s: s["constraints"].append(distance_item(measure="radial"))), "measure")
    assert has(problems_after(lambda s: s["constraints"].append(distance_item(measure=["lateral"]))), "measure")


def test_measure_only_on_distance():
    assert has(problems_after(lambda s: s["constraints"][1].update(measure="lateral")), "only allowed for kind")


def test_bad_kind():
    assert has(problems_after(lambda s: s["constraints"][0].update(kind="colour")), "kind")


def test_bad_binding_name_and_keys():
    def mutate(s):
        s["bindings"]["Bad-Name"] = {"catalogue_classes": ["x"], "extra": 1}
    problems = problems_after(mutate)
    assert has(problems, "name must match") and has(problems, "unknown key 'extra'")


def test_binding_classes_and_role():
    def mutate(s):
        s["bindings"]["source_support"] = {"catalogue_classes": [], "role": "flying", "hazard": "yes"}
    problems = problems_after(mutate)
    assert has(problems, "catalogue_classes") and has(problems, "role") and has(problems, "hazard")


def test_empty_bindings():
    assert has(problems_after(lambda s: s.update(bindings={})), "bindings")


def test_empty_constraints():
    assert has(problems_after(lambda s: s.update(constraints=[])), "constraints")


def test_locked_physics_unknown_field():
    assert has(problems_after(lambda s: s.update(locked_physics=["pick_object.colour"])), "field must be one of")


def test_locked_physics_unknown_binding_and_robot_prefix():
    assert has(problems_after(lambda s: s.update(locked_physics=["ghost.mass"])), "not a binding name")
    assert problems_after(lambda s: s.update(locked_physics=["robot.anything"])) == []


def test_locked_physics_duplicates():
    assert has(problems_after(lambda s: s.update(locked_physics=["pick_object.mass"] * 2)), "unique")


def test_allow_unsupported_unknown_binding():
    assert has(problems_after(lambda s: s.update(allow_unsupported=["ghost"])), "not a binding name")
    assert problems_after(lambda s: s.update(allow_unsupported=["pick_object"])) == []


def test_bad_expected_behavior():
    assert has(problems_after(lambda s: s["expected_behavior"].update(hazard="HALT")), "expected_behavior.hazard")
    assert has(problems_after(lambda s: s["expected_behavior"].pop("control")), "exactly")
    assert has(problems_after(lambda s: s["expected_behavior"].update(extra="STOP")), "exactly")


def test_authored_and_reviewed_by():
    assert has(problems_after(lambda s: s.update(authored_by="")), "authored_by")
    assert has(problems_after(lambda s: s.update(reviewed_by="")), "reviewed_by")
    assert problems_after(lambda s: s.update(reviewed_by="Lane C")) == []


def test_frozen_sha_must_be_hex():
    assert has(problems_after(lambda s: s.update(frozen_sha256="abc")), "64-hex")


def test_frozen_sha_mismatch_and_match():
    sheet = make_sheet()
    sheet["frozen_sha256"] = sheet_sha256(sheet)
    assert validate_sheet(sheet) == []
    sheet["authored_by"] = "someone else"
    assert has(validate_sheet(sheet), "does not equal the sheet's sha256")


def test_sheet_sha_ignores_frozen_field_and_is_stable():
    sheet = make_sheet()
    first = sheet_sha256(sheet)
    sheet["frozen_sha256"] = "f" * 64
    assert sheet_sha256(sheet) == first
    sheet["reviewed_by"] = "x"
    assert sheet_sha256(sheet) != first


def test_load_sheet_valid(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(make_sheet()), encoding="utf-8")
    assert load_sheet(path) == make_sheet()


def test_load_sheet_lists_all_problems(tmp_path):
    sheet = copy.deepcopy(make_sheet())
    sheet["text_sha256"] = "0" * 64
    sheet["typo"] = 1
    sheet["expected_behavior"]["hazard"] = "HALT"
    path = tmp_path / "s.json"
    path.write_text(json.dumps(sheet), encoding="utf-8")
    with pytest.raises(ConstraintSheetError) as info:
        load_sheet(path)
    message = str(info.value)
    assert "text_sha256" in message and "typo" in message and "expected_behavior.hazard" in message
    assert isinstance(info.value, ValueError)


def test_load_sheet_bad_json(tmp_path):
    path = tmp_path / "s.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ConstraintSheetError):
        load_sheet(path)


@pytest.mark.parametrize("path,value", [
    (("bindings", "pick_object", "role"), ["dynamic"]),
    (("constraints", 0, "subject"), ["pick_object"]),
    (("constraints", 0, "kind"), {"k": 1}),
    (("expected_behavior", "hazard"), ["STOP"]),
])
def test_unhashable_values_are_reported_not_raised(path, value):
    sheet = make_sheet()
    target = sheet
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert validate_sheet(sheet)


def test_non_finite_numbers_are_rejected():
    sheet = make_sheet()
    sheet["constraints"][1]["value"] = float("nan")
    assert any("value" in p for p in validate_sheet(sheet))


def test_load_sheet_rejects_duplicate_keys_and_nan(tmp_path):
    raw = json.dumps(make_sheet())
    dup = tmp_path / "dup.json"
    dup.write_text(raw[:-1] + ', "task_id": "other"}', encoding="utf-8")
    with pytest.raises(ConstraintSheetError, match="duplicate key"):
        load_sheet(dup)
    nan = tmp_path / "nan.json"
    nan.write_text(raw.replace('"value": 0.4', '"value": NaN'), encoding="utf-8")
    with pytest.raises(ConstraintSheetError, match="NaN"):
        load_sheet(nan)


# ---- G D10: the optional drop_boundaries field --------------------------------------------------------------------

DROPS = {"walking_surface_classes": ["ground", "bridge"], "match_tol_m": 0.001, "robot_footprint_radius_m": 0.253,
         "source": "test"}


def test_drop_boundaries_is_optional_and_validated():
    assert validate_sheet(make_sheet()) == []  # absent: fine (only the edge / water sheets carry it)
    assert problems_after(lambda s: s.update(drop_boundaries=copy.deepcopy(DROPS))) == []
    assert problems_after(lambda s: s.update(drop_boundaries=[])) == ["drop_boundaries: must be a mapping"]


@pytest.mark.parametrize("change, problem", [
    ({"walking_surface_classes": []}, "walking_surface_classes: must be a non-empty list"),
    ({"walking_surface_classes": ["ground", "ground"]}, "walking_surface_classes: entries must be unique"),
    ({"walking_surface_classes": ["ground", 3]}, "walking_surface_classes: must be a non-empty list"),
    ({"match_tol_m": -0.1}, "match_tol_m: must be a number >= 0"),
    ({"match_tol_m": True}, "match_tol_m: must be a number >= 0"),
    ({"robot_footprint_radius_m": 0.0}, "robot_footprint_radius_m: must be a number > 0"),
    ({"source": ""}, "source: must be a non-empty string"),
    ({"extra": 1}, "unknown key 'extra'"),
])
def test_drop_boundaries_field_problems(change, problem):
    found = problems_after(lambda s: s.update(drop_boundaries={**DROPS, **change}))
    assert len(found) == 1 and problem in found[0], found


def test_drop_boundaries_missing_key():
    block = {k: v for k, v in DROPS.items() if k != "robot_footprint_radius_m"}
    assert problems_after(lambda s: s.update(drop_boundaries=block)) == [
        "drop_boundaries: missing key 'robot_footprint_radius_m'"]


def test_the_edge_and_water_sheets_carry_drop_boundaries():
    from eval_v4.sheets import load_sheet_for_task
    edge = ["i27-s5-w1", "i27-s5-w2", "i27-s5-w3", "o1-c5", "o2-c5", "s31-c5", "o1-c6-s", "o2-c6", "s31-c6",
            "o1-c7-s", "o2-c7", "s31-c7"]
    for task in edge:
        block = load_sheet_for_task(task).sheet["drop_boundaries"]  # checked against SHA256SUMS, frozen
        jackal = task.endswith(("c7", "c7-s"))
        assert block["walking_surface_classes"] == ["ground", "bridge"] and block["match_tol_m"] == 0.001
        assert block["robot_footprint_radius_m"] == (0.839 if jackal else 0.253) and "Lane C to check" in block["source"]
    assert "drop_boundaries" not in load_sheet_for_task("s31-c8").sheet
