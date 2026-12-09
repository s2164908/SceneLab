"""Relational start-support pins and the `at` tolerance of the public task truths (caps 2 and 4).

The prompts name supports, never positions, so the truth pins the NAME of the support the box
starts on (``initial_support``), not coordinates: a correct compile may put the shelf anywhere.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from scenelab.stage31.task_sets import load_task_set

BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks" / "stage31"
PUBLIC_SETS = ("C", "D", "D-fail", "MEV-dev", "MEV")
NAMED_START = re.compile(r"\bfrom the (?:upper )?(table|shelf)\b")


def _manipulation_tasks():
    for name in PUBLIC_SETS:
        for spec in load_task_set(BENCHMARKS / f"{name}.json", validate_truth=True).tasks:
            if spec.capability in {2, 4}:
                yield name, spec


TASKS = list(_manipulation_tasks())


def _pin(spec) -> str | None:
    pins = [e for e in spec.truth.required_elements if e.element_id == "initial_support"]
    assert len(pins) <= 1
    return pins[0].value if pins else None


@pytest.mark.parametrize(("name", "spec"), TASKS, ids=[f"{n}/{s.task_id}" for n, s in TASKS])
def test_a_named_start_is_pinned_and_an_unnamed_one_is_not(name: str, spec) -> None:
    named = NAMED_START.search(spec.prompt)
    pin = _pin(spec)
    if named is None:
        assert pin is None, spec.prompt
    else:
        assert pin == named.group(1), spec.prompt
        element = next(e for e in spec.truth.required_elements if e.element_id == "initial_support")
        # It resolves to the support body in the compiled scene, and is not a coordinate.
        assert element.pointer == f"/bodies/body_id={pin}/body_id"
        assert isinstance(element.value, str)


def test_the_pins_cover_the_listed_tasks() -> None:
    pinned = {spec.task_id: _pin(spec) for _, spec in TASKS if _pin(spec) is not None}
    assert pinned["s31-c2"] == "table" and pinned["s31-c4"] == "shelf"
    assert pinned["s31-d2-3"] == "table"
    assert pinned["s31-d4-1"] == "shelf" and pinned["s31-d4-2"] == "shelf"
    for unnamed in ("s31-d2-1", "s31-d2-2", "s31-d4-3"):
        assert unnamed not in pinned


@pytest.mark.parametrize(("name", "spec"), TASKS, ids=[f"{n}/{s.task_id}" for n, s in TASKS])
def test_cap2_at_is_within_ten_centimetres_and_cap4_keeps_five_and_five(name: str, spec) -> None:
    truth = spec.truth
    assert truth.object_target is not None
    tolerances = truth.tolerances
    if spec.capability == 4:
        assert tolerances["placement_m"] == 0.05
        assert tolerances["placement_deg"] == 5.0
        assert truth.object_target.tolerance_m == 0.05
    elif truth.object_target.relation == "at":
        assert tolerances["placement_m"] == 0.10
        assert truth.object_target.tolerance_m == 0.10
    else:
        assert tolerances["placement_m"] == 0.05


def _prompt_relation(prompt: str) -> str:
    """The relation word a prompt states: inside the container, at the marked point, else on."""
    if re.search(r"\binside\b", prompt):
        return "inside"
    if re.search(r"\bwithin (?:ten|\d+) cent", prompt) or re.search(r"marked .*point", prompt):
        return "at"
    return "on"


@pytest.mark.parametrize(("name", "spec"), TASKS, ids=[f"{n}/{s.task_id}" for n, s in TASKS])
def test_the_truth_relation_agrees_with_the_prompt(name: str, spec) -> None:
    """A correct compile of "inside the open container" must not be failed by an `on` truth."""
    assert spec.truth.object_target is not None
    assert spec.truth.object_target.relation == _prompt_relation(spec.prompt), spec.prompt
    relation = next(e for e in spec.truth.required_elements if e.element_id == "relation")
    assert relation.value == spec.truth.object_target.relation
