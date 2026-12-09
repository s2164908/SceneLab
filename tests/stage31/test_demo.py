from __future__ import annotations

import pytest

from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.stage31.demo import (
    ALL_DEMO_ITEMS,
    CAPABILITY_DEMOS,
    SUPPORTING_DEMOS,
    DemoOutcome,
    build_demo_report,
    demo_manifest,
    outcomes_from_capability_records,
    supporting_demo_specs,
    unsupported_prompt_suite,
)


def test_demo_inventory_has_all_nine_capabilities_and_three_supporting_items() -> None:
    assert {item.capability for item in CAPABILITY_DEMOS} == set(range(1, 10))
    assert len(SUPPORTING_DEMOS) == 3
    manifest = demo_manifest()
    assert manifest["item_count"] == 12
    assert manifest["outside_gate"] is True
    assert len(manifest["sha256"]) == 64


def test_demo_report_requires_every_item_and_marks_partial_runs_incomplete() -> None:
    outcomes = {
        item.item_id: DemoOutcome(
            item_id=item.item_id,
            status="passed",
        )
        for item in ALL_DEMO_ITEMS
    }
    report = build_demo_report(outcomes)
    assert report.complete
    assert len(report.items) == 12

    outcomes["humanoid-fall"] = DemoOutcome(
        item_id="humanoid-fall",
        status="not_run",
        reason="supporting Unity scene not executed",
    )
    assert not build_demo_report(outcomes).complete

    del outcomes["unsupported-prompt-suite"]
    with pytest.raises(ValueError, match="missing"):
        build_demo_report(outcomes)


def test_demo_outcomes_make_missing_support_explicit() -> None:
    records = {
        capability: {
            "status": "passed" if capability % 2 else "failed",
            "outcome_code": "REACHED_GOAL" if capability % 2 else None,
            "record_path": f"/evidence/{capability}.json",
        }
        for capability in range(1, 10)
    }

    outcomes = outcomes_from_capability_records(records, supporting_reason="not run")
    report = build_demo_report(outcomes)

    assert not report.complete
    assert all(
        outcome.status == "not_run" and outcome.reason == "not run"
        for outcome in outcomes.values()
        if outcome.item_id in {item.item_id for item in SUPPORTING_DEMOS}
    )


def test_unsupported_prompt_suite_requires_typed_grammar_rejections() -> None:
    suite = unsupported_prompt_suite()

    assert suite["passed"]
    assert len(suite["cases"]) == 5
    assert all(case["rejection"]["code"] == "UNSUPPORTED_CAPABILITY" for case in suite["cases"])


def test_supporting_demo_specs_are_deterministic_executable_scenes() -> None:
    first = supporting_demo_specs()
    second = supporting_demo_specs()

    assert first == second
    assert set(first) == {"humanoid-fall", "vehicle-collision-response"}
    fall = SceneSpecV3.model_validate(first["humanoid-fall"]["scene"])
    collision = SceneSpecV3.model_validate(first["vehicle-collision-response"]["scene"])
    assert fall.stabiliser is not None and fall.stabiliser.bound_nm == 0.01
    assert any(body.body_id == "demo_crate" for body in collision.bodies)


def _write_evidence(path, *, metrics, contacts=(), steps=()):
    import json

    path.mkdir(parents=True, exist_ok=True)
    (path / "metrics.json").write_text(json.dumps(metrics))
    (path / "contacts.jsonl").write_text(
        "\n".join(json.dumps(row) for row in [{"type": "header"}, *contacts]) + "\n"
    )
    (path / "humanoid_steps.jsonl").write_text(
        "\n".join(json.dumps(row) for row in steps) + ("\n" if steps else "")
    )


def test_scripted_demo_items_are_judged_from_the_retained_bytes(tmp_path) -> None:
    from scenelab.stage31.demo_support import measure

    specs = supporting_demo_specs()
    crash = {
        "type": "contact",
        "actor_a": "demo_crate",
        "actor_b": "car",
        "t": 0.7,
        "impulse": 74.1,
    }
    ok = tmp_path / "ok"
    _write_evidence(ok, metrics={"demo_operation_applied_t": 0.205}, contacts=[crash])
    found = measure("vehicle-collision-response", specs["vehicle-collision-response"], ok)
    assert found["passed"] and found["max_pair_impulse_ns"] == 74.1

    # the event never happened, or the pair never touched: not a pass
    for name, metrics, contacts in (
        ("no-event", {"demo_operation_applied_t": -1.0}, [crash]),
        ("no-contact", {"demo_operation_applied_t": 0.205}, []),
        ("weak", {"demo_operation_applied_t": 0.205}, [{**crash, "impulse": 0.01}]),
    ):
        bad = tmp_path / name
        _write_evidence(bad, metrics=metrics, contacts=contacts)
        assert not measure("vehicle-collision-response", specs["vehicle-collision-response"], bad)[
            "passed"
        ]

    fall = tmp_path / "fall"
    _write_evidence(
        fall,
        metrics={"demo_operation_applied_t": 1.0},
        steps=[{"tilt_deg": 2.0}, {"tilt_deg": 71.5}],
    )
    assert measure("humanoid-fall", specs["humanoid-fall"], fall)["passed"]
    upright = tmp_path / "upright"
    _write_evidence(upright, metrics={"demo_operation_applied_t": 1.0}, steps=[{"tilt_deg": 4.0}])
    assert not measure("humanoid-fall", specs["humanoid-fall"], upright)["passed"]


def test_a_declared_operation_is_refused_outside_the_demo_purpose(tmp_path) -> None:
    from scenelab.stage31.core import Candidate, Task
    from scenelab.stage31.demo_support import _support_verifier
    from scenelab.stage31.execute import UnityV3Executor

    executor = UnityV3Executor(
        verifier=_support_verifier, operation={"kind": "push", "target_actor_id": "humanoid"}
    )
    task = Task(
        task_id="t",
        capability=3,
        task_kind="C",
        prompt="p",
        truth={},
        expected_outcome="REACHED_GOAL",
    )
    with pytest.raises(ValueError, match="only for demo"):
        executor.execute(
            task=task,
            candidate=Candidate(candidate_id="c", scene={}),
            seed=1,
            purpose="hazard",
            evidence_dir=str(tmp_path),
        )
