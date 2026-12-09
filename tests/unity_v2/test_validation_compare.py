"""The validation comparison (``scripts/stage3_validation_compare.py``): a perturbed table against a nominal one, row by row."""

from __future__ import annotations

import runpy
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage3_validation_compare.py"


def _table(stuck_value: float, clean_hard: list[str], inputs: str) -> dict[str, Any]:
    per = lambda hard, v: {  # noqa: E731
        s: {"hard_failures": hard, "values": {"H.dyn_stuck": v}} for s in ("11", "22", "33")
    }
    return {
        "fixtures": {
            "ref": {"role": "reference", "per_seed": per(clean_hard, 0.1)},
            "apt-x-seeded": {"role": "seeded", "per_seed": per(["H.dyn_stuck"], stuck_value)},
        },
        "validation": [
            {
                "task_id": "apt-x",
                "defect_id": "D6",
                "status": "run",
                "evaluation": "recall 3 of 3 seeds",
                "detecting_gates": ["H.dyn_stuck"],
                "seeded": {"detected_on_seeds": 3},
                "control": {
                    "run": "ref",
                    "clean_on_seeds": 3 if not clean_hard else 0,
                    "episode_inputs": inputs,
                },
                "control_bands": {"H.dyn_stuck": {"min": 0.1, "max": 0.1, "samples": 3}},
            }
        ],
    }


def test_the_comparison_lists_each_row_beside_the_old_one_and_every_clean_run_that_changed() -> (
    None
):
    module = runpy.run_path(str(SCRIPT))
    old = _table(24.0, [], "none")
    new = _table(23.5, ["H.dyn_arrival"], "v2")
    result = module["compare"](old, new)
    (row,) = result["rows"]
    assert row["detected"] == row["detected_before"] == 3 and row["episode_inputs"] == "v2"
    assert row["seeded_values"] == {"H.dyn_stuck": [23.5, 23.5, 23.5]}
    assert row["seeded_values_before"] == {"H.dyn_stuck": [24.0, 24.0, 24.0]}
    assert row["control_clean"] == 0 and row["control_clean_before"] == 3
    (change,) = result["clean_runs_whose_hard_gates_changed"]
    assert change["run"] == "ref" and change["hard_failures"]["11"] == ["H.dyn_arrival"]
    text = module["markdown"](result)
    assert (
        "`apt-x`" in text
        and "[0.1, 0.1]" in text
        and "Clean runs whose hard failures changed: 1." in text
    )


def test_a_clean_run_the_older_table_lacks_is_listed_as_new_not_as_changed() -> None:
    module = runpy.run_path(str(SCRIPT))
    old = _table(24.0, [], "v2")
    new = _table(24.0, [], "v2")
    new["fixtures"]["var-gate"] = {
        "role": "variant_reference",
        "per_seed": {s: {"hard_failures": [], "values": {}} for s in ("11", "22", "33")},
    }
    result = module["compare"](old, new)
    assert result["clean_runs_whose_hard_gates_changed"] == []
    (fresh,) = result["clean_runs_new_in_this_table"]
    assert fresh["run"] == "var-gate"
    text = module["markdown"](result)
    assert "Clean runs whose hard failures changed: 0." in text
    assert "- `var-gate`: no hard failure on any seed" in text
