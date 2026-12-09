"""06 §5.3's "any null at S-lean, S-min or S-min/FB5 is printed beside its projected power" (``analyze.null_power``; the
review's N9), and E3 with behaviour unchanged: ``stats.newcombe10`` (Newcombe's method 10 as published) beside the plan's
``newcombe_uncorrected_phi``, which the ``newcombe`` alias and every output keep until item 13 is decided."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

from scenelab.eval_v2 import confirmatory, stats
from scenelab.eval_v2.analyze import analyze_stage3
from scenelab.eval_v2.stats import Z95, Paired, newcombe, newcombe10, newcombe_uncorrected_phi
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import GATES, LINT, c1, campaign

POWER = {"C1 n 24 / C2 n 40": {"measured": {"holm": {"point": {"0.10": [0.31, 0.42]}}}}}


def at(size: str, runs: list[RunRecordV2], **kw: Any) -> dict[str, Any]:
    return analyze_stage3(
        runs,
        lint_class=LINT,
        c1_status="confirmatory",
        manipulation_check_passed=True,
        derived=c1(runs),
        design_size=size,
        check=lambda r: [],
        **GATES,
        **kw,
    )


def test_a_null_at_a_small_size_is_printed_beside_its_projected_power() -> None:
    nulls = campaign(winner_ok=False)  # MA fails every block: both tests null
    out = at("S-min", nulls, power_table=POWER)["confirmatory"]
    assert set(out["null_power"]) == {"C1", "C2"}
    assert out["null_power"]["C1"] == {
        "design": "C1 n 24 / C2 n 40",
        "projected_power": POWER["C1 n 24 / C2 n 40"],
    }
    assert "C1 null at S-min: printed beside its Prereg-1 projected power" in out["readings"][-2]
    missing = at("S-min/FB5", nulls)["confirmatory"]["null_power"]["C2"]["projected_power"]
    assert "not_given" in missing
    with pytest.raises(ValueError, match="no entry 'C1 n 24 / C2 n 40'"):
        at("S-min", nulls, power_table={"C1 n 32 / C2 n 48": {}})


def test_no_power_is_printed_at_the_larger_sizes_or_beside_a_rejection() -> None:
    assert (
        at("S-full", campaign(winner_ok=False), power_table=POWER)["confirmatory"]["null_power"]
        == {}
    )
    rejected = at("S-lean", campaign(), power_table={"C1 n 32 / C2 n 48": {}})["confirmatory"]
    assert rejected["rejected"] == {"C1": True, "C2": True} and rejected["null_power"] == {}


# --- E3 -----------------------------------------------------------------------------------------------------------
# The published tables of tests/eval_v2/test_equivalence_interval.py (its comment gives the sources).
AHR, CAVO = Paired(1, 1, 7, 12), Paired(59, 6, 16, 80)
PRINTED = 5e-5


def test_newcombe10_reproduces_the_published_values_and_the_default_is_unchanged() -> None:
    assert newcombe10(AHR, Z95) == pytest.approx((-0.5069, -0.0256), abs=PRINTED)
    assert newcombe10(CAVO, Z95) == pytest.approx((-0.1186, -0.0046), abs=PRINTED)
    assert newcombe10(Paired(1, 0, 0, 1), Z95) == pytest.approx((-0.5734, 0.5734), abs=PRINTED)
    assert newcombe is newcombe_uncorrected_phi and confirmatory.paired_interval is stats.newcombe
    assert newcombe(AHR, Z95) == pytest.approx((-0.5017, -0.0361), abs=PRINTED)
    assert "pending operator bundle item 13" in confirmatory.PAIRED_INTERVAL
    assert at("S-full", campaign())["confirmatory"]["interval"] == confirmatory.PAIRED_INTERVAL


def test_newcombe10_matches_the_studys_own_published_newcombe_on_every_small_table() -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "equivalence_interval_study.py"
    spec = importlib.util.spec_from_file_location("equivalence_interval_study", script)
    assert spec is not None and spec.loader is not None
    study = importlib.util.module_from_spec(spec)
    sys.modules["equivalence_interval_study"] = study
    spec.loader.exec_module(study)
    for n in range(1, 13):
        for a in range(n + 1):
            for b in range(n - a + 1):
                for c in range(n - a - b + 1):
                    p = Paired(a, b, c, n - a - b - c)
                    assert newcombe10(p, Z95) == study.newcombe_published(p, Z95)
