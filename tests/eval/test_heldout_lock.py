"""The held-out A-F set is frozen before any held-out outcome exists (WS4 item 3)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from scenelab.agents import visual_gate
from scenelab.eval import heldout
from scenelab.eval.harness import HELDOUT_SUITE, load_suite

REPO = Path(__file__).resolve().parents[2]
LOCK = REPO / "benchmarks" / "heldout_v1.lock.json"


def _script():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "freeze_heldout", REPO / "scripts" / "freeze_heldout.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_committed_lock_is_the_repository_as_it_is():
    """The ten prompts, the schedule and every pinned input still match the preregistered lock.

    A failure means the held-out preregistration and the repository have parted: re-freezing is a new
    preregistration, decided before any held-out outcome, never an edit to make this test pass.
    """
    assert LOCK.read_bytes() == _script().lock_bytes()
    assert _script().main(["--check"]) == 0


def test_the_lock_pins_the_frozen_v_and_the_ten_prompts():
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    suite = load_suite(HELDOUT_SUITE)
    assert [case["case_id"] for case in lock["suite"]["cases"]] == [c.case_id for c in suite.cases]
    assert len(lock["suite"]["cases"]) == 10
    assert lock["schedule"]["runs"] == 180 and lock["fallback"]["schedule"]["runs"] == 90
    assert lock["fallback"]["case_ids"] == [c.case_id for c in suite.cases[:5]]
    assert lock["conditions"] == ["A", "B", "C", "D", "E", "F"]
    assert lock["frozen_inputs"]["visual_gate_rubric_sha256"] == visual_gate.FROZEN_RUBRIC_SHA256
    assert (
        lock["frozen_inputs"]["visual_gate_calibration_sha256"]
        == visual_gate.FROZEN_CALIBRATION_SHA256
    )


def test_changing_a_prompt_breaks_the_lock(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    module = _script()
    edited = tmp_path / "heldout_v1.jsonl"
    rows = HELDOUT_SUITE.read_text(encoding="utf-8").splitlines()
    first = json.loads(rows[0])
    first["prompt"] += " Make the robot red."
    edited.write_text("\n".join([json.dumps(first), *rows[1:]]) + "\n", encoding="utf-8")
    monkeypatch.setattr(heldout, "HELDOUT_SUITE", edited)
    monkeypatch.setattr(heldout, "REPO", tmp_path)
    assert module.lock_bytes() != LOCK.read_bytes()
    assert not heldout.lock_matches(LOCK)
    assert module.main(["--check"]) == 1
