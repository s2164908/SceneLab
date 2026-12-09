"""DEC-131: an episode that does not reproduce can be left out of tau's spread, recorded, never silently.

S-DET on the final runtime (31 Oct) had cap 6 fresh-3's derived control fall at the far shore while the other four launches
reached the goal.  ``derive_tau`` took the spread over all five and gave the control's final heights a tau of 1.4-2.6 m.  The
exclusion is per (launch, episode); the hazard episode of the same launch still counts, the verdict comparison is
untouched, and with no exclusion nothing changes.
"""

from __future__ import annotations

import pytest

from scenelab.verify_v3.determinism import (
    MIN_SPREAD_LAUNCHES,
    EpisodeExclusion,
    check_exclusion_limits,
    derive_tau,
    episode_of,
    exclusion_from_mapping,
    is_control_predicate,
)

FLOORS = {"h.final_y_m": 0.001, "control.h.final_y_m": 0.001, "contacts.begin_count": 0.001}


def _launches() -> list[dict[str, float]]:
    # launch index 2 is the one whose control fell: 0.2 m against 0.87 m, and 173 contacts against ~140
    control_y = [0.87, 0.871, 0.2, 0.869, 0.87]
    hazard_y = [0.5, 0.501, 0.502, 0.5, 0.501]
    return [
        {
            "h.final_y_m": hazard_y[i],
            "control.h.final_y_m": control_y[i],
            "contacts.begin_count": 100.0 + i,
        }
        for i in range(5)
    ]


def _none() -> list[frozenset[str]]:
    return [frozenset() for _ in range(5)]


def _control_of_third() -> list[frozenset[str]]:
    excluded = _none()
    excluded[2] = frozenset({"control"})
    return excluded


def test_without_an_exclusion_the_spread_is_over_all_five_launches() -> None:
    tau = derive_tau(_launches(), floors=FLOORS)
    assert tau["control.h.final_y_m"] == pytest.approx(2 * (0.871 - 0.2))
    assert derive_tau(_launches(), floors=FLOORS, excluded=_none()) == tau


def test_excluding_a_launchs_control_episode_removes_it_from_the_control_spread_only() -> None:
    plain = derive_tau(_launches(), floors=FLOORS)
    tau = derive_tau(_launches(), floors=FLOORS, excluded=_control_of_third())
    assert tau["control.h.final_y_m"] == pytest.approx(2 * (0.871 - 0.869))
    # the hazard episode and the unprefixed contact count of the same launch still count
    assert tau["h.final_y_m"] == plain["h.final_y_m"]
    assert tau["contacts.begin_count"] == plain["contacts.begin_count"]


def test_the_floor_still_applies_to_the_remaining_spread() -> None:
    launches = _launches()
    for launch in launches:
        launch["control.h.final_y_m"] = 0.87
    launches[2]["control.h.final_y_m"] = 0.2
    tau = derive_tau(launches, floors=FLOORS, excluded=_control_of_third())
    assert tau["control.h.final_y_m"] == 0.001


def test_the_excluded_launch_need_not_carry_the_excluded_episodes_metrics() -> None:
    launches = _launches()
    del launches[2]["control.h.final_y_m"]
    tau = derive_tau(launches, floors=FLOORS, excluded=_control_of_third())
    assert tau["control.h.final_y_m"] == pytest.approx(0.004)


def test_five_launches_are_still_required() -> None:
    with pytest.raises(ValueError, match="exactly five"):
        derive_tau(_launches()[:4], floors=FLOORS)


def test_at_most_one_launch_may_be_excluded_per_episode() -> None:
    assert MIN_SPREAD_LAUNCHES == 4
    excluded = _control_of_third()
    excluded[3] = frozenset({"control"})
    with pytest.raises(ValueError, match="at least 4"):
        derive_tau(_launches(), floors=FLOORS, excluded=excluded)


def test_an_unknown_episode_or_a_wrong_length_is_refused() -> None:
    excluded = _none()
    excluded[0] = frozenset({"warmup"})
    with pytest.raises(ValueError, match="unknown episode"):
        derive_tau(_launches(), floors=FLOORS, excluded=excluded)
    with pytest.raises(ValueError, match="one entry per launch"):
        derive_tau(_launches(), floors=FLOORS, excluded=_none()[:4])


def test_the_episode_of_a_metric_is_its_prefix() -> None:
    assert episode_of("control.humanoid.head.final_y_m") == "control"
    assert episode_of("humanoid.head.final_y_m") == "hazard"
    assert episode_of("contacts.begin_count") == "hazard"
    assert episode_of("control.contacts.begin_count") == "control"


def test_an_exclusion_names_its_reason() -> None:
    exclusion = EpisodeExclusion(
        job="capability-6", launch="fresh-3", episode="control", reason="crest fall (DEC-130)"
    )
    assert exclusion.to_dict() == {
        "job": "capability-6",
        "launch": "fresh-3",
        "episode": "control",
        "reason": "crest fall (DEC-130)",
    }
    with pytest.raises(ValueError, match="reason"):
        EpisodeExclusion(job="capability-6", launch="fresh-3", episode="control", reason="  ")
    with pytest.raises(ValueError, match="unknown episode"):
        EpisodeExclusion(job="capability-6", launch="fresh-3", episode="x", reason="r")


def test_the_control_predicates_are_the_ones_the_verdict_merges_from_the_control_episode() -> None:
    for name in (
        "control_control_safe",
        "control_derived_control_outcome",
        "control_reaches_far_shore",
        "task_control_outcome",
        "benign_control",
    ):
        assert is_control_predicate(name), name
    for name in (
        "momentum_balance",
        "task_expected_outcome",
        "compile_fidelity",
        "no_support_loss",
    ):
        assert not is_control_predicate(name), name


def test_the_limit_is_one_launch_per_job_and_episode() -> None:
    record = {"job": "capability-6", "launch": "fresh-3", "episode": "control", "reason": "r"}
    check_exclusion_limits([exclusion_from_mapping(record)])
    check_exclusion_limits(
        [exclusion_from_mapping(record), exclusion_from_mapping({**record, "job": "capability-5"})]
    )
    check_exclusion_limits(
        [exclusion_from_mapping(record), exclusion_from_mapping({**record, "episode": "hazard"})]
    )
    with pytest.raises(ValueError, match="at least 4"):
        check_exclusion_limits(
            [
                exclusion_from_mapping(record),
                exclusion_from_mapping({**record, "launch": "fresh-4"}),
            ]
        )
    # the same launch named twice is one launch
    check_exclusion_limits([exclusion_from_mapping(record), exclusion_from_mapping(record)])


def test_a_record_needs_all_four_keys_as_strings() -> None:
    with pytest.raises(ValueError, match="job, launch, episode and reason"):
        exclusion_from_mapping({"job": "capability-6", "launch": "fresh-3"})
    with pytest.raises(ValueError, match="job, launch, episode and reason"):
        exclusion_from_mapping({"job": "c", "launch": 3, "episode": "control", "reason": "r"})
