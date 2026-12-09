from __future__ import annotations

import json

import pytest
from scripts.verify_stage31_job import main

from scenelab.paths import repo_root

# the lock pins the five RC0 switches strict; these tests verify bundles retained from before the RC0 records
pytestmark = pytest.mark.usefixtures("retained_pre_rc0")


def test_committed_capability_one_evidence_recomputes_to_pass(capsys) -> None:
    evidence = repo_root() / "artifacts" / "stage31-cap1-e2e-r1"

    # The bundle predates the perturbation block and the applied pair table, so it is read as a retained
    # bundle; as a counted bundle it fails closed on both (LR-5, LR-8; see the test below).
    argv = ["--job", str(evidence / "job.json"), "--evidence", str(evidence)]
    assert main([*argv, "--retained"]) == 0

    result = json.loads(capsys.readouterr().out)
    assert result["passed"] is True
    assert result["compile_fidelity"] is True
    assert result["metrics"]["restitution"] == 0.5500000916285416
    assert result["metrics"]["rebound_apex_m"] == 0.324214


def test_committed_capability_one_evidence_is_not_a_counted_bundle(capsys) -> None:
    evidence = repo_root() / "artifacts" / "stage31-cap1-e2e-r1"

    assert main(["--job", str(evidence / "job.json"), "--evidence", str(evidence)]) == 1

    result = json.loads(capsys.readouterr().out)
    failed = {name for name, passed in result["predicates"].items() if not passed}
    assert failed == {"material_pairs_applied", "perturbation_within_profile"}
