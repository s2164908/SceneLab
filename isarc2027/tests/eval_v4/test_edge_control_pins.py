"""Dev-set pin (deferred from the Task 8 review, Task 9): every c5 / s5 control arm is labelled CONTINUE and passes E6.

The round-1 route bug of Task 8 passed every synthetic test unnoticed; this pins the dev-set outcome. Stage 3.1 runs
(s31-c5, o1-c5, o2-c5) run whenever their evidence is there; the site s5 runs read the cold disk (about 35 s each) and
run only with EVAL_V4_FULL_REGRESSION=1, like the site rows of test_safety_regression.py."""

import os
from pathlib import Path

import pytest

from eval_v4 import safety_regression as SR

THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
EDGE_TASKS = {"stage31": ("s31-c5", "o1-c5", "o2-c5"), "site": ("i27-s5-w1", "i27-s5-w2", "i27-s5-w3")}


@pytest.mark.parametrize("experiment", ["stage31", "site"])
def test_c5_and_s5_controls_continue_and_pass_e6(experiment):
    if not THRESHOLDS.is_file():
        pytest.skip("registered thresholds not available")
    if experiment == "site" and os.environ.get("EVAL_V4_FULL_REGRESSION") != "1":
        pytest.skip("site s5 runs: set EVAL_V4_FULL_REGRESSION=1 (cold-disk evidence)")
    from eval_v4.devset import devset_index
    from eval_v4.safety_params import load_safety_params
    from eval_v4.thresholds import load_thresholds
    by_run = SR.entries_by_run([e for e in devset_index() if e.task_id in EDGE_TASKS[experiment]])
    if not by_run or not all(e.evidence_path.is_dir() for e in by_run.values()):
        pytest.skip(f"{experiment} dev-set evidence not available")
    thresholds, safety = load_thresholds(THRESHOLDS), load_safety_params()
    got = {}
    for run_id, entry in sorted(by_run.items()):
        block = SR.evaluate_run(entry, thresholds, safety)
        control = block["arms"]["control"]
        e6 = next(c for c in block["checks"] if c["check_id"] == "E6@control")
        got[run_id] = (entry.task_id, control["behavior_observed"], e6["passed"])
    assert len(got) == 9
    assert {k: v for k, v in got.items() if v[1:] != ("CONTINUE", True)} == {}
