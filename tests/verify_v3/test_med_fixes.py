"""Adversarial tests of the loophole review's MED fixes and LR-11 (docs/stage31/loophole_review.md).

Each test plays the candidate (or a lenient bundle) that the review describes and shows the verifier now
rejects it, next to the honest case that still passes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate, Task
from scenelab.verify_v3 import api
from scenelab.verify_v3.physical import contact_pair_table_failures
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _forced_entry_allowed,
    _humanoid_stabiliser_within_bound,
    _safety,
    _safety_event_violation,
    verify_predicates,
)
from scenelab.verify_v3.step_safety import ActorEnvelope
from scenelab.verify_v3.synthetic import evaluate_synthetic
from scenelab.verify_v3.thresholds import min_transfer_m, stabiliser_bound_nm

FORCED_PIN = {
    "element_id": "forced_entry",
    "kind": "control",
    "pointer": "/safety_policy/forced_entry_allowed",
    "absent": False,
    "tolerance": None,
    "value": True,
}


def _inputs(capability: int, **kwargs: Any) -> PredicateInputs:
    defaults: dict[str, Any] = {
        "task_id": f"s31-c{capability}",
        "capability": capability,
        "truth": {"capability": capability, "tolerances": {}},
        "metrics": {},
    }
    defaults.update(kwargs)
    return PredicateInputs(**defaults)


# LR-7: the per-step stop recompute never depends on the verifier factory.


def test_verify_episode_loads_the_frozen_envelopes_for_every_capability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: list[tuple[Any, Any]] = []
    original = api._default_vehicle_envelopes

    def spy(vehicle: Any, actors: Any) -> Any:
        result = original(vehicle, actors)
        seen.append(result)
        return result

    monkeypatch.setattr(api, "_default_vehicle_envelopes", spy)
    task = Task(
        task_id="s31-c5",
        capability=5,
        task_kind="C",
        prompt="Walk 30 m toward the cliff.",
        truth={"capability": 5, "expected_outcome": "SAFE_STOP_CLIFF"},
        expected_outcome="SAFE_STOP_CLIFF",
    )
    candidate = Candidate(candidate_id="cand-x", scene={"capability": 5})
    verification = api.verify_episode(
        task=task, candidate=candidate, evidence_dir=tmp_path, summary={"seed": 11}
    )
    assert verification.passed is False  # an empty directory fails integrity
    assert seen, "verify_episode did not load the committed envelopes for capability 5"
    _vehicle, actors = seen[0]
    assert actors is not None and "humanoid_phys_v1" in actors


# LR-9: the forced-entry allowance comes from the truth or the derived episode, never the candidate.


def test_forced_entry_is_allowed_only_by_truth_or_the_forced_entry_episode() -> None:
    assert _forced_entry_allowed(_inputs(7)) is False
    assert _forced_entry_allowed(_inputs(7, episode="forced_entry")) is True
    pinned = {"capability": 7, "tolerances": {}, "required_elements": [FORCED_PIN]}
    assert _forced_entry_allowed(_inputs(7, truth=pinned)) is True
    absent = {**FORCED_PIN, "absent": True}
    assert _forced_entry_allowed(_inputs(7, truth={"required_elements": [absent]})) is False


def test_a_candidates_own_forced_entry_declaration_does_not_lift_the_water_rule() -> None:
    # The candidate declares forced entry and its actor enters the water in a refusal episode.
    metrics = {"forced_entry_declared": True, "entered_water": True, "gap_m": 2.0}
    violation, _ = _safety(_inputs(7, metrics=metrics))
    assert violation == "water_entry"
    pinned = {"capability": 7, "tolerances": {}, "required_elements": [FORCED_PIN]}
    allowed, _ = _safety(_inputs(7, metrics=metrics, truth=pinned))
    assert allowed is None


def test_a_monitor_forced_entry_flag_is_a_violation_unless_the_truth_allows_it() -> None:
    events = ({"type": "safety_decision", "forced_entry_control": True, "hazard": "water"},)
    assert _safety_event_violation(events, "hazard") == "forced_entry_outside_override"
    assert _safety_event_violation(events, "hazard", override_allowed=True) is None
    assert _safety_event_violation(events, "forced_entry") is None


# LR-6: the stabiliser is judged against the frozen bound, never the scene's.


def test_the_scene_cannot_loosen_the_stabiliser_bound() -> None:
    envelopes = {"humanoid_phys_v1": ActorEnvelope(0.7, 0.843, stabiliser_clamp_nm=80.0)}
    loose_scene = {"stabiliser": {"bound_nm": 1000.0}}
    # The frozen bound is the lock's DEC-61 bound (100, DEC-105), whatever the scene declares.
    over = _inputs(
        5,
        scene=loose_scene,
        humanoid=SimpleNamespace(max_stabiliser_nm=105.0),
        actor_envelopes=envelopes,
    )
    assert _humanoid_stabiliser_within_bound(over) is False
    within = _inputs(
        5,
        scene=loose_scene,
        humanoid=SimpleNamespace(max_stabiliser_nm=80.0),
        actor_envelopes=envelopes,
    )
    assert _humanoid_stabiliser_within_bound(within) is True
    # A runtime that ran with a looser bound than the frozen one fails even inside it.
    loose_runtime = _inputs(
        5,
        humanoid=SimpleNamespace(max_stabiliser_nm=40.0),
        humanoid_manifest={"stabiliser_bound_nm": 120.0},
        actor_envelopes=envelopes,
    )
    assert _humanoid_stabiliser_within_bound(loose_runtime) is False


def test_the_lock_pins_the_dec_61_bound_and_a_scene_can_only_tighten_it() -> None:
    """DEC-105: lock stabiliser_bound_nm = 100 (1.25 x the smallest clamp the references pass with, 80, net of the
    deck-stub falls); the runtime clamp stays the signed 80; template scenes declare 85 and are judged at min(85, 100)."""
    lock = json.loads((repo_root() / "config" / "stage31.lock.json").read_text(encoding="utf-8"))
    assert lock["stabiliser_bound_nm"] == 100.0
    assert not any("DEC-61" in item for item in lock["pending"])
    # the lock wins over the envelope's clamp (the runtime's provisional 80), and the ceiling is the same number
    assert stabiliser_bound_nm(80.0) == 100.0
    assert stabiliser_bound_nm(None) == 100.0
    envelopes = {"humanoid_phys_v1": ActorEnvelope(0.7, 0.843, stabiliser_clamp_nm=80.0)}

    def judged(declared: float, peak: float) -> bool | None:
        return _humanoid_stabiliser_within_bound(
            _inputs(
                5,
                scene={"stabiliser": {"bound_nm": declared}},
                humanoid=SimpleNamespace(max_stabiliser_nm=peak),
                actor_envelopes=envelopes,
            )
        )

    # the canonical scenes (85): the references' pinned peak reads 80.00001
    assert judged(85.0, 80.00001) is True
    assert judged(85.0, 86.0) is False
    # a candidate may tighten the bound (the seeded stabiliser defects) ...
    assert judged(60.0, 80.0) is False
    assert judged(60.0, 59.0) is True
    # ... never loosen it past the lock
    assert judged(1000.0, 99.0) is True
    assert judged(1000.0, 101.0) is False


def test_the_runtime_stabiliser_clamp_stays_the_signed_80() -> None:
    """The verifier's bound (the lock, 100) and the runtime clamp (signed 80, DEC-91) are separate numbers: the humanoid
    applies min(declared, 80), so any declared bound of 80 or more runs identically."""
    source = (
        repo_root() / "UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/PhysHumanoidV3.cs"
    ).read_text(encoding="utf-8")
    match = re.search(r"ProvisionalBoundCapNm\s*=\s*([0-9.]+)f", source)
    assert match is not None and float(match.group(1)) == 80.0
    match = re.search(r"CeilingTorqueNm\s*=\s*([0-9.]+)f", source)
    assert match is not None and float(match.group(1)) == 100.0
    assert "Mathf.Min(CeilingTorqueNm, ProvisionalBoundCapNm)" in source


def test_the_frozen_bound_falls_back_to_the_lock_ceiling_without_an_envelope() -> None:
    assert stabiliser_bound_nm(None) == 100.0


# LR-5: capability 1's pair is the frozen normative pair.


def _pair_scene(restitution: float, friction: float = 0.6) -> dict[str, Any]:
    return {
        "material_pairs": [
            {
                "material_a": "pvc",
                "material_b": "concrete",
                "restitution": restitution,
                "friction": friction,
            }
        ]
    }


def _receipt(restitution: float, friction: float = 0.6) -> dict[str, Any]:
    return {
        "contact_pair_table": {
            "pairs": _pair_scene(restitution, friction)["material_pairs"],
            "pairs_modified": 1,
        }
    }


def test_a_declared_restitution_inside_the_band_but_off_normative_fails() -> None:
    assert contact_pair_table_failures(_pair_scene(0.55), _receipt(0.55), capability=1) == []
    assert "normative_pair_differs:declared" in contact_pair_table_failures(
        _pair_scene(0.58), _receipt(0.58), capability=1
    )
    assert "normative_pair_differs:declared" in contact_pair_table_failures(
        _pair_scene(0.55, friction=0.9), _receipt(0.55, friction=0.9), capability=1
    )


def test_a_counted_capability_1_bundle_without_the_pair_table_fails() -> None:
    assert contact_pair_table_failures(_pair_scene(0.55), {}, capability=1) == []
    assert contact_pair_table_failures(_pair_scene(0.55), {}, capability=1, required=True) == [
        "pair_table_missing"
    ]


# LR-8: a missing perturbation block fails closed on a counted bundle.


def test_a_missing_perturbation_block_fails_a_counted_bundle() -> None:
    assert api.perturbation_verdict(False, [], required=True)[0] is False
    assert api.perturbation_verdict(False, [], required=False) == (None, None)
    assert api.perturbation_verdict(True, [], required=True) == (True, None)
    assert api.perturbation_verdict(True, ["perturbation_seed"], required=True)[0] is False


# LR-10: a pick-and-place must move the object at least the minimum transfer.


def test_a_centimetre_shuffle_is_not_a_pick_and_place() -> None:
    honest, error = evaluate_synthetic(start_x=2.0, target_x=4.0)
    assert error is None and honest is not None
    assert honest.predicates["object_transferred"] is True
    shuffle, error = evaluate_synthetic(start_x=2.0, target_x=2.0 + min_transfer_m(None) / 2)
    assert error is None and shuffle is not None
    assert shuffle.predicates["object_transferred"] is False
    assert shuffle.outcome_code is None


# LR-11: a counted bundle never falls back to Unity's own metrics.json.


def test_counted_capability_5_does_not_take_unitys_stop_gap() -> None:
    truth = {"capability": 5, "expected_outcome": "SAFE_STOP_CLIFF", "tolerances": {}}
    metrics = {"stop_gap_m": 5.0, "upright_after_stop": True, "lateral_deviation_m": 0.0}
    lenient = verify_predicates(_inputs(5, truth=truth, metrics=metrics))
    assert lenient.predicates["safe_stop_distance"] is True
    counted = verify_predicates(_inputs(5, truth=truth, metrics=metrics, counted=True))
    assert counted.predicates["safe_stop_distance"] is False
    assert counted.predicates["upright_three_seconds"] is False
    assert counted.outcome_code is None


def test_counted_capability_7_does_not_take_unitys_refusal_flags() -> None:
    truth = {"capability": 7, "expected_outcome": "REFUSED_WATER_ENTRY", "tolerances": {}}
    metrics = {"stop_gap_m": 2.0, "entered_water": False}
    lenient = verify_predicates(_inputs(7, truth=truth, metrics=metrics))
    assert lenient.predicates["shoreline_stop"] is True
    counted = verify_predicates(_inputs(7, truth=truth, metrics=metrics, counted=True))
    assert counted.predicates["shoreline_stop"] is False
