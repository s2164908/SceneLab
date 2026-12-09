"""The design-size ladder, capacity and the size rule (``eval_v2.ladder``): the port reproduces the plan's own tables."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from scenelab.eval_v2.ladder import SIZE_BY_NAME, SIZES, capacity, demand, duty_factor, size_rule
from scenelab.eval_v2.stats import power_holm

# 06 §2.3's demand table (worker-hours at 100 / 149 / 170 / 200 s), the FB5 row's † values included
DEMAND = {
    "S-plus": (310, 371, 397, 434),
    "S-full": (274, 328, 351, 383),
    "S-mid": (251, 299, 320, 350),
    "S-lean": (213, 256, 275, 301),
    "S-min": (177, 213, 229, 251),
    "S-min/FB5": (149, 180, 193, 212),
}
JOB_TIMES = (100, 149, 170, 200)


def test_demand_reproduces_06s_design_size_table() -> None:
    for name, row in DEMAND.items():
        assert tuple(round(demand(SIZE_BY_NAME[name], js)["total"]) for js in JOB_TIMES) == row, (
            name
        )
    full = demand(SIZE_BY_NAME["S-full"], 100)
    # 06 §2.3 at S-full and 100 s: Study 1 197 h, Study 2 49 h, Study 3b 7 h, replay extras 21 h
    assert [round(full[k]) for k in ("s1", "s2", "s3b", "extras")] == [197, 49, 7, 21]
    assert [(s.c1_n, s.c2_n) for s in SIZES] == [
        (40, 56),
        (32, 48),
        (32, 48),
        (32, 48),
        (24, 40),
        (24, 40),
    ]


@pytest.mark.parametrize(
    ("c", "expected"),
    [
        (390, ("S-plus", "S-mid", "S-lean", "S-lean")),  # 06 §2.4 / 07 §6.3 worked cases
        (285, ("S-lean", "S-min", "S-min/FB5", "S-min/FB5")),
        (180, (None, None, None, None)),  # 07 §4.4's slip table
        (240, ("S-min", "S-min/FB5", None, None)),
        (330, ("S-mid", "S-lean", "S-min", "S-min")),
    ],
)
def test_the_size_rule_gives_the_plans_worked_cases(
    c: float, expected: tuple[str | None, ...]
) -> None:
    got = tuple(size_rule(js, c)["size"] for js in JOB_TIMES)
    assert got == expected
    no_fit = size_rule(170, 180)
    assert no_fit["size"] is None and "no-fit rule" in str(no_fit["no_fit"])
    assert size_rule(100, 390)["budget_h"] == pytest.approx(312)


def test_capacity_clamps_normal_and_holiday_weeks_per_scenario() -> None:
    high = capacity(0.5)
    assert high["C"] == pytest.approx(390)  # every week at its ceiling
    low = capacity(0.3)
    # normal weeks 0.9 x 0.3 x 158 = 42.66 -> 45 (floor); holiday weeks 0.75 x 42.66 = 32.0 (inside [30, 45])
    assert low["C"] == pytest.approx(5 * 45 + 2 * 0.75 * 0.9 * 0.3 * 158)
    assert capacity(0.0)["C"] == pytest.approx(285)  # the floor
    assert capacity(0.0, "slip")["C"] == pytest.approx(240)
    assert capacity(1.0, "slip")["C"] == pytest.approx(330)
    assert capacity(0.0, "second-slip")["C"] == pytest.approx(180)
    assert capacity(1.0, "second-slip")["C"] == pytest.approx(240)
    mid = capacity(0.38, maintenance_h={"W10": 8.0})
    assert mid["weeks"]["W10"]["H"] == 150 and mid["weeks"]["W11"]["H"] == 158
    with pytest.raises(ValueError, match="unknown scenario"):
        capacity(0.5, "late")


def test_the_duty_factor_is_the_worker_logs_busy_union_in_the_window() -> None:
    t0 = datetime.fromisoformat("2026-12-04T18:00:00+11:00")

    def at(h: float) -> str:
        return (t0 + timedelta(hours=h)).isoformat()

    log = [
        f"{at(-1)} START s3-campaign slot-a",  # starts before the window: clipped
        f"{at(2)} END s3-campaign slot-a rc=0",
        f"{at(3)} QUEUE s3-lanea x (waiting for the worker lock)",
        f"{at(3)} START s3-lanea x",
        f"{at(4)} END s3-lanea x rc=1",
        f"{at(5)} START s3-ipf y",  # no END: ends at the next START
        f"{at(7)} START s3-campaign slot-b",
        f"{at(9)} END s3-campaign slot-b rc=0",
    ]
    window = (t0, t0 + timedelta(hours=10))
    u = duty_factor(log, window)
    assert u["busy_hours"] == pytest.approx(2 + 1 + 2 + 2)
    assert u["u"] == pytest.approx(0.7) and len(u["unmatched_starts"]) == 1
    # the operators' empty-queue time comes out of both the busy and the window hours
    cut = duty_factor(log, window, [(t0 + timedelta(hours=9), t0 + timedelta(hours=10))])
    assert cut["window_hours"] == pytest.approx(9) and cut["u"] == pytest.approx(7 / 9)


def test_power_holm_takes_a_p01_per_contrast_and_keeps_its_default() -> None:
    both = power_holm(32, 0.30, 48, 0.25, 0.05)
    assert power_holm(32, 0.30, 48, 0.25, 0.05, p01_c2=0.05) == both
    assert [round(x, 2) for x in both] == [0.73, 0.81]  # 06 §6.2's planning table
    assert power_holm(32, 0.30, 48, 0.25, 0.05, p01_c2=0.15)[1] < both[1]
