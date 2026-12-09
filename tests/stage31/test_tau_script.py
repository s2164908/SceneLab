"""scripts/stage31_tau.py: the lock's flat tau map and the DEC-96 acceptance check."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_tau.py"
spec = importlib.util.spec_from_file_location("stage31_tau", SCRIPT)
assert spec and spec.loader
tau_script = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tau_script
spec.loader.exec_module(tau_script)


def _job(tau: dict[str, float], completed: int = 5, one_draw: bool = True) -> dict:
    return {"completed": completed, "launches": completed, "one_draw": one_draw, "tau": tau}


def test_merge_takes_the_largest_tau_per_metric_and_names_its_source() -> None:
    report = {
        "jobs": {
            "capability-5": _job({"humanoid.hand_l.path_length_m": 0.2, "a": 0.001}),
            "capability-6": _job({"humanoid.hand_l.path_length_m": 0.5, "b": 0.002}),
        }
    }
    merged = tau_script.merge_taus([report])
    assert merged["tau"] == {"a": 0.001, "b": 0.002, "humanoid.hand_l.path_length_m": 0.5}
    assert merged["source_job_of_largest"]["humanoid.hand_l.path_length_m"] == "0:capability-6"
    assert merged["problems"] == []
    assert len(merged["tau_sha256"]) == 64


def test_merge_reports_incomplete_jobs_and_a_missing_common_draw() -> None:
    report = {
        "jobs": {
            "capability-1": _job({"a": 0.1}, completed=4),
            "capability-2": _job({"a": 0.1}, one_draw=False),
            "capability-3": _job({"a": float("nan")}),
        }
    }
    problems = " | ".join(tau_script.merge_taus([report])["problems"])
    assert "capability-1: needs 5 completed launches" in problems
    assert "capability-2: launches did not share one perturbation draw" in problems
    assert "capability-3:a:" in problems


def test_pairs_within_tau_pass_and_one_outlier_fails() -> None:
    launches = [{"m": 1.00}, {"m": 1.01}, {"m": 1.02}, {"m": 1.00}, {"m": 1.01}]
    assert tau_script.pair_failures(launches, {"m": 0.05}) == []
    launches[2] = {"m": 1.20}
    failures = tau_script.pair_failures(launches, {"m": 0.05})
    assert failures and all(":2-" in f or "-2:" in f for f in failures)
    assert tau_script.pair_failures([{"x": 1.0}, {"x": 1.0}], {}) == ["x:0-1:no_tau"]


def test_a_verdict_flip_is_named() -> None:
    same = [(True, "SAFE_STOP_CLIFF")] * 3
    assert tau_script.verdict_flips(same) == []
    flipped = [*same, (False, None)]
    assert tau_script.verdict_flips(flipped) == [f"launch 3: (False, None) != {same[0]}"]
