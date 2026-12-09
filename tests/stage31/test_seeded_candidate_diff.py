from __future__ import annotations

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.reference_factory import build_reference
from scenelab.stage31.scene_factory import (
    DEFECT_TOUCHES,
    candidate_diff,
    scene_for_mapping,
    undeclared_changes,
)
from scenelab.stage31.task_sets import load_task_set

SEEDED_SETS = ("D-fail", "MEV-dev", "MEV")


def _seeded_tasks():
    for name in SEEDED_SETS:
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json", validate_truth=True
        )
        for spec in task_set.tasks:
            if spec.failing_candidate is not None:
                yield spec


@pytest.mark.parametrize("spec", list(_seeded_tasks()), ids=lambda spec: spec.task_id)
def test_a_seeded_candidate_is_its_reference_plus_exactly_its_named_defect(spec) -> None:
    reference = build_reference(spec.to_task())["scene"]
    candidate = scene_for_mapping(spec.failing_candidate)
    changed = candidate_diff(reference, candidate)
    defect = spec.failing_candidate["defect"]
    assert changed, f"{spec.task_id}: the defect {defect} changed nothing"
    stray = undeclared_changes(defect, changed)
    assert stray == [], f"{spec.task_id} ({defect}) also changes {stray[:6]}"


def test_every_defect_in_the_public_sets_declares_what_it_touches() -> None:
    used = {spec.failing_candidate["defect"].partition(":")[0] for spec in _seeded_tasks()}
    assert used <= set(DEFECT_TOUCHES), sorted(used - set(DEFECT_TOUCHES))


def test_a_change_outside_the_declared_fields_is_reported() -> None:
    changed = ["/hazards/0/height_m", "/hazards/0/position/x"]
    assert undeclared_changes("hurdle_height_over", changed) == ["/hazards/0/position/x"]
