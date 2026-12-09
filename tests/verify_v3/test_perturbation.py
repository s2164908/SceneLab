from __future__ import annotations

import copy

from scenelab.stage31.perturbation_profile import load_profile, profile_sha256
from scenelab.verify_v3.physical import perturbation_draws_consistent, perturbation_failures

PROFILE = load_profile()["1"]
SHA = profile_sha256()


def _receipt(seed: int = 11, *, ball_x: float = 0.003, delay: int = 1) -> dict:
    return {
        "perturbation_profile_sha256": SHA,
        "perturbation": {
            "schema_version": "stage31-perturbation/v2",
            "seed": seed,
            "capability": 1,
            "profile_sha256": SHA,
            "start_delay_frames": delay,
            "entities": {
                "pvc_ball_v1": {
                    "group": "actor",
                    "lateral_m": ball_x,
                    "along_m": -0.002,
                    "yaw_deg": 1.0,
                    "release_height_m": 0.004,
                    "release_velocity_m_s": [0.0, 0.0, 0.0],
                },
                "steel_pipe": {
                    "group": "fixture",
                    "lateral_m": 0.01,
                    "along_m": -0.01,
                    "yaw_deg": 2.0,
                },
            },
        },
    }


def _check(receipt: dict, seed: int = 11):
    return perturbation_failures(
        receipt, capability=1, seed=seed, profile=PROFILE, profile_sha256=SHA
    )


def test_a_draw_inside_the_frozen_profile_passes() -> None:
    assert _check(_receipt()) == (True, [])


def test_a_receipt_without_a_perturbation_block_is_reported_absent() -> None:
    assert _check({"seed": 11}) == (False, [])


def test_a_draw_larger_than_the_profile_is_a_new_task_and_fails() -> None:
    present, failures = _check(_receipt(ball_x=0.03))
    assert present and any("pvc_ball_v1.lateral_m" in f for f in failures)


def test_the_profile_hash_must_match_the_receipt_and_the_lock() -> None:
    receipt = _receipt()
    receipt["perturbation"]["profile_sha256"] = "0" * 64
    _present, failures = _check(receipt)
    assert "perturbation_profile_hash_receipt" in failures
    assert "perturbation_profile_hash_lock" in failures


def test_the_block_must_belong_to_this_seed() -> None:
    _present, failures = _check(_receipt(seed=22), seed=11)
    assert "perturbation_seed" in failures


def test_start_delay_cannot_exceed_the_profile() -> None:
    _present, failures = _check(_receipt(delay=50))
    assert any(f.startswith("start_delay_frames") for f in failures)


def test_different_seeds_must_draw_differently_and_a_replay_identically() -> None:
    base = {
        ("s31-c1", 11, "run"): _receipt(11),
        ("s31-c1", 22, "run"): _receipt(22, ball_x=-0.002, delay=2),
        ("s31-c1", 33, "run"): _receipt(33, ball_x=0.004, delay=0),
        ("s31-c1", 11, "replay"): _receipt(11),
    }
    assert perturbation_draws_consistent(base) == (True, [])
    same = copy.deepcopy(base)
    same[("s31-c1", 22, "run")] = _receipt(22)
    ok, failures = perturbation_draws_consistent(same)
    assert not ok and any("draw_identically" in f for f in failures)
    drifted = copy.deepcopy(base)
    drifted[("s31-c1", 11, "replay")] = _receipt(11, ball_x=0.001)
    ok, failures = perturbation_draws_consistent(drifted)
    assert not ok and any("same_seed_draws_differ" in f for f in failures)


# ---- the draws of the launches that share a seed ----------------------------------------------
# A control scene may move an entity's base position (the pedestrian off the lane) or leave out an
# entity the hazard scene has (a fixture the draw leaves at zero offset). The draw is the start
# delay and each entity's offsets (along, lateral, yaw, release); `position` is where the entity
# ended up (base + draw), so it is not part of the draw.


def _with_position(receipt: dict, entity: str, position: list[float]) -> dict:
    receipt = copy.deepcopy(receipt)
    receipt["perturbation"]["entities"][entity]["position"] = position
    return receipt


def _launches(overrides: dict | None = None) -> dict:
    hazard = _with_position(_receipt(11), "steel_pipe", [-5.0, 0.5, 40.0])
    control = _with_position(_receipt(11), "steel_pipe", [5.0, 0.5, 40.0])
    launches = {("t", 11, "0:hazard"): hazard, ("t", 11, "0:control"): control}
    launches.update(overrides or {})
    return launches


def test_a_control_with_a_moved_base_position_draws_the_same() -> None:
    assert perturbation_draws_consistent(_launches()) == (True, [])


def test_an_entity_missing_from_the_control_with_zero_offsets_passes() -> None:
    hazard = _receipt(11)
    hazard["perturbation"]["entities"]["obstruction"] = {
        "group": "fixture",
        "lateral_m": 0.0,
        "along_m": -0.0,
        "yaw_deg": 0.0,
        "position": [0.0, 0.5, 38.6],
    }
    control = _receipt(11)
    assert perturbation_draws_consistent(
        {("t", 11, "0:hazard"): hazard, ("t", 11, "0:control"): control}
    ) == (
        True,
        [],
    )


def test_an_entity_missing_from_one_launch_with_a_real_offset_fails() -> None:
    hazard = _receipt(11)
    hazard["perturbation"]["entities"]["pedestrian"] = {
        "group": "actor",
        "lateral_m": 0.01,
        "along_m": 0.02,
        "yaw_deg": 0.5,
        "position": [0.0, 0.9, 45.0],
    }
    ok, failures = perturbation_draws_consistent(
        {("t", 11, "0:hazard"): hazard, ("t", 11, "0:control"): _receipt(11)}
    )
    assert not ok and failures == ["t:11:same_seed_draws_differ"]


def test_a_real_offset_difference_between_launches_of_one_seed_still_fails() -> None:
    moved = _with_position(_receipt(11, ball_x=0.001), "steel_pipe", [5.0, 0.5, 40.0])
    ok, failures = perturbation_draws_consistent(_launches({("t", 11, "0:control"): moved}))
    assert not ok and failures == ["t:11:same_seed_draws_differ"]


def test_a_different_start_delay_between_launches_of_one_seed_still_fails() -> None:
    late = _with_position(_receipt(11, delay=3), "steel_pipe", [5.0, 0.5, 40.0])
    ok, failures = perturbation_draws_consistent(_launches({("t", 11, "0:control"): late}))
    assert not ok and failures == ["t:11:same_seed_draws_differ"]


def test_two_seeds_whose_draws_differ_only_in_position_still_draw_identically() -> None:
    first = _with_position(_receipt(11), "steel_pipe", [1.0, 0.5, 40.0])
    second = _with_position(_receipt(22), "steel_pipe", [2.0, 0.5, 40.0])
    ok, failures = perturbation_draws_consistent(
        {("t", 11, "0:hazard"): first, ("t", 22, "0:hazard"): second}
    )
    assert not ok and any("draw_identically" in f for f in failures)
