from __future__ import annotations

from collections import Counter

from scenelab.stage31.matrix import (
    CAPABILITIES,
    OFFICIAL_TASKS,
    REHEARSAL_TASKS,
    STAGE31_SEEDS,
    calibration_cells,
    matrix_counts,
    official_matrix,
    rehearsal_matrix,
)


def test_the_official_matrix_is_exactly_81_independent_runs() -> None:
    matrix = official_matrix()
    assert len(matrix.cells) == 81
    assert len(set(matrix.cells)) == 81
    assert set(matrix.cells) == set(matrix.order)
    counts = matrix_counts(matrix)
    assert counts["capability"] == Counter({str(c): 9 for c in CAPABILITIES})
    assert counts["task"] == Counter({t: 27 for t in OFFICIAL_TASKS})
    assert counts["seed"] == Counter({str(s): 27 for s in STAGE31_SEEDS})


def test_the_order_is_interleaved_across_all_nine_capabilities() -> None:
    matrix = official_matrix()
    assert len(matrix.order) % 9 == 0
    for start in range(0, len(matrix.order), 9):
        block = matrix.order[start : start + 9]
        assert {cell.capability for cell in block} == set(CAPABILITIES)


def test_the_order_and_hash_are_stable_and_the_seed_changes_it() -> None:
    a = official_matrix()
    b = official_matrix()
    c = official_matrix(order_seed=32)
    assert a.order == b.order and a.order_sha256 == b.order_sha256
    assert a.order != c.order and a.order_sha256 != c.order_sha256


def test_rehearsal_uses_r_variants_and_the_same_81_shape() -> None:
    matrix = rehearsal_matrix()
    assert matrix.tasks == REHEARSAL_TASKS
    assert len(matrix.cells) == 81
    assert set(matrix.tasks) == {"C", "R1", "R2"}
    assert matrix.order_sha256 != official_matrix().order_sha256


def test_calibration_is_the_nine_canonical_tasks_on_seed_11() -> None:
    cells = calibration_cells()
    assert len(cells) == 9
    assert [(c.capability, c.task, c.seed) for c in cells] == [
        (capability, "C", 11) for capability in CAPABILITIES
    ]
