"""The facts behind the paper's sentence that the verdict flips on rerun (U25, PM R35/R36).

``data/stage31/mev_rerun_diag.json`` is Video Lane's V9b diagnostic summary, copied byte for byte: the
stored s31-m2-1 executions it replayed (memory_on round 3, memory_off round 2) and every replay of them.
"""

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DIAG = "data/stage31/mev_rerun_diag.json"
ON_RERUNS = ("captured_on_r3", "diag_on_r3_run1", "diag_on_r3_run2")
OFF_RERUNS = ("captured_off_r2", "diag_off_r2_run1")


def _read(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def diag():
    return _read(DIAG)


def test_schema(diag):
    assert diag["schema"] == "isarc27-video-diag-summary/v1"


def test_stored_memory_on_round3_failed(diag):
    stored = diag["stored_executions"]["memory_on_round3"]
    assert (stored["task_id"], stored["arm"], stored["round"]) == ("s31-m2-1", "memory_on", 3)
    assert stored["verdict"]["passed"] is False


def test_every_memory_on_rerun_of_the_same_job_seed_passed(diag):
    seed = diag["stored_executions"]["memory_on_round3"]["job_seed"]
    reruns = {k: r for k, r in diag["replays"].items() if r["arm"] == "memory_on"}
    assert sorted(reruns) == sorted(ON_RERUNS)
    for name, rerun in reruns.items():
        assert (rerun["task_id"], rerun["round"], rerun["job_seed"]) == ("s31-m2-1", 3, seed), name
        assert (rerun["passed"], rerun["outcome_code"]) == (True, "PLACED"), name
        assert rerun["match"] is False, name


def test_memory_off_round2_passed_stored_and_on_both_reruns(diag):
    stored = diag["stored_executions"]["memory_off_round2"]
    assert (stored["task_id"], stored["arm"], stored["round"]) == ("s31-m2-1", "memory_off", 2)
    assert stored["verdict"]["passed"] is True
    reruns = {k: r for k, r in diag["replays"].items() if r["arm"] == "memory_off"}
    assert sorted(reruns) == sorted(OFF_RERUNS)
    for name, rerun in reruns.items():
        assert (rerun["task_id"], rerun["round"], rerun["job_seed"]) == ("s31-m2-1", 2, stored["job_seed"]), name
        assert (rerun["passed"], rerun["match"]) == (True, True), name


def test_manifest_names_each_replays_tool_commit(diag):
    entry = _read("data/MANIFEST.json")["files"][DIAG]
    named = {r: c for c, info in entry["replay_tool_commits"].items() for r in info["replays"]}
    assert named == {name: r["replay_tool_commit"] for name, r in diag["replays"].items()}
