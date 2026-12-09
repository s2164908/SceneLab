from __future__ import annotations

import importlib.util
import sys

from scenelab.paths import repo_root


def _module():
    spec = importlib.util.spec_from_file_location(
        "stage31_compile_open_values", repo_root() / "scripts" / "stage31_compile_open_values.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # the script's dataclass resolves its annotations through it
    spec.loader.exec_module(module)
    return module


def test_a_unanimous_triple_has_no_disagreeing_field_and_a_majority() -> None:
    goal = {"command": {"speed_m_s": 1.2, "distance_m": 30}, "hazards": [{"kind": "cliff"}]}
    stats = _module().triple_stats([goal, dict(goal), dict(goal)])
    assert stats.paths == [] and stats.no_majority is False


def test_one_different_sample_names_the_field_and_the_majority_holds() -> None:
    a = {"command": {"speed_m_s": 1.2, "distance_m": 30}, "parameters": {"hurdle_height_m": 0.2}}
    b = {"command": {"speed_m_s": 1.2, "distance_m": 30}, "parameters": {"hurdle_height_m": 0.25}}
    stats = _module().triple_stats([a, a, b])
    assert stats.paths == ["/parameters/hurdle_height_m"] and stats.no_majority is False


def test_three_different_values_of_one_field_are_no_strict_majority() -> None:
    goals = [{"command": {"speed_m_s": s}} for s in (1.0, 1.2, 1.4)]
    stats = _module().triple_stats(goals)
    assert stats.paths == ["/command/speed_m_s"] and stats.no_majority is True
    assert stats.no_majority_paths == ["/command/speed_m_s"]


def test_a_compile_copied_into_several_run_directories_counts_once() -> None:
    module = _module()
    key = module.compile_key("s31-d4-2", ["a", "b", "c"])
    assert key == module.compile_key("s31-d4-2", ["a", "b", "c"])
    assert key != module.compile_key("s31-d4-2", ["a", "b", "d"])
    assert key != module.compile_key("s31-d4-3", ["a", "b", "c"])
