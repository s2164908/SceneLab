"""The K0 freeze: the capability grammar may only widen (plan section 1)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3 import grammar
from scenelab.contracts.v3.scene import JointSpec
from scenelab.paths import repo_root

SNAPSHOT = repo_root() / "config" / "grammar_v1.snapshot.json"


def _frozen() -> dict:
    return json.loads(Path(SNAPSHOT).read_text(encoding="utf-8"))


def test_snapshot_hash_matches_its_tables() -> None:
    document = _frozen()
    assert document["tables_sha256"] == hash_json(document["tables"])


def test_the_grammar_has_not_narrowed_since_the_snapshot() -> None:
    assert grammar.narrowed_against(_frozen()["tables"]) == []


def test_narrowing_is_detected() -> None:
    frozen = _frozen()["tables"]
    narrowed = copy.deepcopy(frozen)
    narrowed["actions_by_actor"]["car_v1"].remove("lane_change")
    narrowed["parameter_ranges"]["drop_height_m"] = [0.8, 1.5]
    narrowed["speed_ranges_m_s"]["humanoid_phys_v1"] = [[0.8, 1.3], [3.0, 3.5]]
    narrowed["ranges_m"]["cliff_edge"] = [10.0, 20.0]
    narrowed["required_hazards"]["1"] = ["cliff"]
    problems = grammar.narrowed_against(frozen, narrowed)
    assert any("actions_by_actor[car_v1]" in problem for problem in problems)
    assert any("drop_height_m" in problem for problem in problems)
    assert any("speed_ranges_m_s[humanoid_phys_v1]" in problem for problem in problems)
    assert any("cliff_edge" in problem for problem in problems)
    assert any("required_hazards[1]" in problem for problem in problems)


def test_widening_is_allowed() -> None:
    frozen = _frozen()["tables"]
    wider = copy.deepcopy(frozen)
    wider["actions_by_actor"]["car_v1"].append("reverse")
    wider["parameter_ranges"]["drop_height_m"] = [0.1, 3.0]
    wider["speed_ranges_m_s"]["humanoid_phys_v1"] = [[0.5, 3.5]]
    wider["required_hazards"]["5"] = []
    assert grammar.narrowed_against(frozen, wider) == []


def test_the_snapshot_holds_the_cap4_reach_constants_and_the_schema_bounds() -> None:
    tables = _frozen()["tables"]
    assert tables["reach_m"] == {
        "shoulder_height": 1.355,
        "arm_reach": 0.56,
        "box_reach": 0.50,
        "min_forward": 0.38,
        "max_lateral": 0.30,
        "hurdle_runout": 6.0,
    }
    assert tables["reach_enforced"] is True
    assert tables["obligation_tolerances"] == {
        "tolerance_m": 0.05,
        "fine_tolerance_m": 0.01,
        "mass_tolerance_kg": 0.01,
    }
    assert tables["schema_bounds"]["HurdleHazard.height_m.minimum"] == 0.1
    assert tables["schema_bounds"]["SceneSpecV3.bodies.maxItems"] == 128


def test_a_smaller_reach_a_larger_min_forward_or_a_longer_runout_is_narrowing() -> None:
    frozen = _frozen()["tables"]
    for key, value in (
        ("arm_reach", 0.50),
        ("box_reach", 0.45),
        ("max_lateral", 0.25),
        ("min_forward", 0.40),
        ("hurdle_runout", 7.0),
        ("shoulder_height", 1.30),
    ):
        narrowed = copy.deepcopy(frozen)
        narrowed["reach_m"][key] = value
        problems = grammar.narrowed_against(frozen, narrowed)
        assert any(f"reach_m[{key}]" in problem for problem in problems), key


def test_a_wider_reach_a_smaller_min_forward_or_a_shorter_runout_is_allowed() -> None:
    frozen = _frozen()["tables"]
    wider = copy.deepcopy(frozen)
    wider["reach_m"].update(
        arm_reach=0.6, box_reach=0.55, max_lateral=0.35, min_forward=0.30, hurdle_runout=5.0
    )
    wider["reach_enforced"] = False
    assert grammar.narrowed_against(frozen, wider) == []


def test_switching_the_cap4_reach_check_on_after_it_was_off_is_narrowing() -> None:
    frozen = copy.deepcopy(_frozen()["tables"])
    frozen["reach_enforced"] = False
    problems = grammar.narrowed_against(frozen, _frozen()["tables"])
    assert any("reach_enforced" in problem for problem in problems)


def test_a_snapshot_from_before_the_reach_section_is_not_narrowed_by_it() -> None:
    old = copy.deepcopy(_frozen()["tables"])
    for key in ("reach_m", "reach_enforced", "schema_bounds", "obligation_tolerances"):
        del old[key]
    assert grammar.narrowed_against(old) == []


def test_a_tighter_schema_bound_a_new_bound_or_a_tighter_tolerance_is_narrowing() -> None:
    frozen = _frozen()["tables"]
    narrowed = copy.deepcopy(frozen)
    narrowed["schema_bounds"]["HurdleHazard.height_m.minimum"] = 0.12  # a minimum may only fall
    narrowed["schema_bounds"]["SceneSpecV3.bodies.maxItems"] = 64  # a maximum may only rise
    narrowed["obligation_tolerances"]["tolerance_m"] = 0.02
    narrowed["schema_bounds"]["SceneSpecV3.hazards.minItems"] = 1
    problems = grammar.narrowed_against(frozen, narrowed)
    assert any("HurdleHazard.height_m.minimum" in problem for problem in problems)
    assert any("SceneSpecV3.bodies.maxItems" in problem for problem in problems)
    assert any("tolerance_m" in problem for problem in problems)
    assert any("SceneSpecV3.hazards.minItems" in problem for problem in problems)
    widened = copy.deepcopy(frozen)
    widened["schema_bounds"]["HurdleHazard.height_m.minimum"] = 0.05
    widened["schema_bounds"]["SceneSpecV3.bodies.maxItems"] = 256
    del widened["schema_bounds"]["SceneSpecV3.hazards.maxItems"]
    widened["obligation_tolerances"]["tolerance_m"] = 0.1
    assert grammar.narrowed_against(frozen, widened) == []


def test_a_closed_list_of_a_model_field_may_only_gain_values() -> None:
    frozen = _frozen()["tables"]
    key = next(name for name, values in frozen["schema_enums"].items() if len(values) > 1)
    narrowed = copy.deepcopy(frozen)
    narrowed["schema_enums"][key] = frozen["schema_enums"][key][:1]
    problems = grammar.narrowed_against(frozen, narrowed)
    assert any(f"schema_enums[{key}]" in problem for problem in problems)
    widened = copy.deepcopy(frozen)
    widened["schema_enums"][key].append("a value added later")
    assert grammar.narrowed_against(frozen, widened) == []


def test_a_plain_bool_is_a_closed_list_of_two_values_so_losing_true_is_narrowing() -> None:
    frozen = _frozen()["tables"]
    key = next(
        name
        for name, values in frozen["schema_enums"].items()
        if sorted(values, key=str) == [False, True]
    )
    narrowed = copy.deepcopy(frozen)
    narrowed["schema_enums"][key] = [False]  # what Literal[False] exports
    problems = grammar.narrowed_against(frozen, narrowed)
    assert any(f"schema_enums[{key}]" in problem and "True" in problem for problem in problems)


def test_a_declared_joint_is_fixed_the_only_kind_the_runtime_can_build_faithfully() -> None:
    assert _frozen()["tables"]["schema_enums"]["JointSpec.kind"] == ["fixed"]
    for kind in ("revolute", "prismatic", "spherical"):
        with pytest.raises(ValidationError):
            JointSpec(joint_id="j1", kind=kind, body_a="a", body_b="b")  # type: ignore[arg-type]
    assert JointSpec(joint_id="j1", kind="fixed", body_a="a", body_b="b").kind == "fixed"


def test_a_declared_joint_exists_from_t0_and_is_never_removed_on_release() -> None:
    enums = _frozen()["tables"]["schema_enums"]
    assert enums["JointSpec.created_after_contact"] == [False]
    assert enums["JointSpec.removed_on_release"] == [False]
    for flag in ("created_after_contact", "removed_on_release"):
        with pytest.raises(ValidationError):
            JointSpec(joint_id="j1", kind="fixed", body_a="a", body_b="b", **{flag: True})
    spec = JointSpec(joint_id="j1", kind="fixed", body_a="a", body_b="b")
    assert (spec.created_after_contact, spec.removed_on_release) == (False, False)


# ---- the K0 freeze marker ----------------------------------------------------------------------------


def test_the_grammar_is_marked_frozen_k0_in_the_module_and_the_snapshot() -> None:
    assert grammar.STATUS == "frozen_k0"
    assert _frozen()["status"] == "frozen_k0"


def _snapshot_script():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "write_grammar_snapshot", repo_root() / "scripts" / "write_grammar_snapshot.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wider_snapshot(path: Path, status: str) -> bytes:
    """A snapshot that accepts one value more than the grammar does, so the grammar has 'narrowed'."""
    document = _frozen()
    tables = copy.deepcopy(document["tables"])
    key = next(name for name, values in tables["schema_enums"].items() if len(values) > 1)
    tables["schema_enums"][key].append("a value the grammar no longer accepts")
    document.update(status=status, tables=tables, tables_sha256=hash_json(tables))
    data = json.dumps(document, indent=2, sort_keys=True).encode() + b"\n"
    path.write_bytes(data)
    return data


def test_a_frozen_snapshot_refuses_accept_narrowing_and_stays_byte_identical(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    script = _snapshot_script()
    path = tmp_path / "snapshot.json"
    data = _wider_snapshot(path, "frozen_k0")
    assert script.main(["--write", "--accept-narrowing", "--path", str(path)]) == 1
    assert "frozen_k0" in capsys.readouterr().err
    assert path.read_bytes() == data
    # Without the flag a narrowing is refused too, as before.
    assert script.main(["--write", "--path", str(path)]) == 1
    assert path.read_bytes() == data


def test_before_the_freeze_the_same_narrowing_can_still_be_accepted(tmp_path: Path) -> None:
    script = _snapshot_script()
    path = tmp_path / "snapshot.json"
    _wider_snapshot(path, "k0_freeze_candidate")
    assert script.main(["--write", "--accept-narrowing", "--path", str(path)]) == 0
    written = json.loads(path.read_text(encoding="utf-8"))
    assert written["status"] == "k0_freeze_candidate"
    assert written["tables"] == grammar.snapshot()


def test_freeze_marks_the_snapshot_and_only_with_write(tmp_path: Path) -> None:
    script = _snapshot_script()
    path = tmp_path / "snapshot.json"
    document = _frozen()
    document["status"] = "k0_freeze_candidate"
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    assert script.main(["--check", "--freeze", "--path", str(path)]) == 1
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "k0_freeze_candidate"
    assert script.main(["--write", "--freeze", "--path", str(path)]) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "frozen_k0"
