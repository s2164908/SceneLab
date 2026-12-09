"""The verifier's strictness switches are pinned in the lock and an official run refuses while lenient
(S1 loophole review H4)."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scenelab.commands.verify_stage31 import _run as verify_stage31_run
from scenelab.paths import repo_root
from scenelab.stage31.lock import THRESHOLDS, lock_document, public_task_set_paths, write_lock
from scenelab.verify_v3 import strictness
from scenelab.verify_v3.strictness import (
    FLAGS,
    VerifierNotStrict,
    effective_flags,
    pinned_flags,
    require_strict,
    strict_value,
    strictness_problems,
)


def test_every_switch_is_pinned_in_the_lock_and_the_modules_match_it() -> None:
    assert set(THRESHOLDS["strictness"]) == set(FLAGS)
    assert effective_flags() == dict(pinned_flags())
    assert strict_value("REQUIRE_COVERAGE") is True
    assert strict_value("ALLOW_PENDING_ENVELOPES") is False


def test_a_lenient_verifier_is_named_switch_by_switch_and_refuses() -> None:
    problems = strictness_problems()
    pinned = pinned_flags()
    for flag in FLAGS:
        lenient_in_lock = pinned[flag] != strict_value(flag)
        assert any(p.startswith(f"{flag}: lenient") for p in problems) == lenient_in_lock
    if problems:
        with pytest.raises(VerifierNotStrict, match="the benchmark run refused"):
            require_strict("the benchmark run")


def test_a_module_that_differs_from_the_lock_is_a_problem(monkeypatch) -> None:
    from scenelab.verify_v3 import obligations

    monkeypatch.setattr(obligations, "REQUIRE_COVERAGE", not pinned_flags()["REQUIRE_COVERAGE"])
    assert any(
        p.startswith("REQUIRE_COVERAGE: module") and "differs from the lock" in p
        for p in strictness_problems()
    )


def test_strict_switches_and_no_pending_envelope_pass(monkeypatch) -> None:
    import importlib

    table = {flag: strict_value(flag) for flag in FLAGS}
    monkeypatch.setitem(THRESHOLDS, "strictness", table)
    for flag, module in FLAGS.items():
        monkeypatch.setattr(importlib.import_module(module), flag, strict_value(flag))
    monkeypatch.setattr(strictness, "pending_envelopes", lambda: [])
    assert strictness_problems() == []
    require_strict("the benchmark run")  # does not raise
    monkeypatch.setattr(strictness, "pending_envelopes", lambda: ["jackal_arm_v1"])
    assert strictness_problems() == ["envelope pending: jackal_arm_v1"]


def test_the_gate_check_reports_strictness_and_a_lenient_gate_is_not_signed(
    tmp_path, capsys
) -> None:
    out = tmp_path / "raw"
    out.mkdir()
    target = tmp_path / "gate.json"
    # a draft lock from the public sets: the committed RC1 lock is frozen and needs the sealed sets and the memory freeze
    lock = tmp_path / "stage31.lock.json"
    write_lock(lock, lock_document(task_sets=public_task_set_paths(repo_root())))
    args = SimpleNamespace(
        out=out,
        write=target,
        tasks=[],
        lock=lock,
        memory_ledger=None,
        adversarial_report=None,
        memory_comparison=None,
        clean_replay_report=None,
        spend_ledger=None,
        require_complete=False,
    )
    code = verify_stage31_run(args)
    result = json.loads(capsys.readouterr().out)
    check = next(c for c in result["checks"] if c["check_id"] == "verifier_strictness")
    assert check["passed"] is (not strictness_problems())
    if strictness_problems():
        assert code != 0 and not target.exists()
        assert "gate record not written" in result["error"]
        assert check["detail"]["problems"] == strictness_problems()


@pytest.mark.parametrize("action", ["benchmark", "rehearse"])
def test_the_official_and_rehearsal_runs_refuse_a_lenient_verifier(action: str) -> None:
    from scenelab.commands.stage31 import _load_inputs

    args = SimpleNamespace(action=action, validate_only=False, tasks=[], config="x")
    if strictness_problems():
        with pytest.raises(VerifierNotStrict, match=f"the {action} run refused"):
            _load_inputs(args)


def test_the_lock_pins_all_eight_switches_strict() -> None:
    # RC0 flip (31 Oct): the five switches whose records every counted bundle carries; RC1 flip (31 Oct): the other three
    table = THRESHOLDS["strictness"]
    assert {flag for flag, value in table.items() if value} == {
        "REQUIRE_RUNTIME_PHYSICS_SETTINGS",
        "REQUIRE_GRASP_SEPARATION",
        "REQUIRE_JOINT_TORQUE_LOG",
        "REQUIRE_PREROLL_IMPACT_METRIC",
        "REQUIRE_LIBRARY_CACHE_RECORD",
        "REQUIRE_PART_MATERIALS",
        "REQUIRE_COVERAGE",
        "REQUIRE_CALIBRATED_UNINTENDED_CONTACT",
    }
    assert table["ALLOW_PENDING_ENVELOPES"] is False  # strict since the Jackal envelope was pinned
    assert not strictness_problems()
