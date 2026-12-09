"""H-E's estimands in ``analyze_stage3()``, reported before C1 (06 §4.3): the gap among MA-static's Track G winners, MA's
repair rate of dynamic failures (06 §5.2's r, the same code as burn-in's) with the gap-conditioned variant, and the
prevalence-arm rate."""

from __future__ import annotations

from scenelab.eval_v2.estimands import repair_rate
from tests.eval_v2.test_analyze import G
from tests.eval_v2.test_burnin import _gate
from tests.eval_v2.test_sensitivities import analysis
from tests.eval_v2.test_threshold_sensitivity import _run, campaign


def test_the_repair_rate_counts_track_g_ma_runs_with_a_dynamically_failing_root() -> None:
    runs = campaign()  # every MA root is stuck (dynamic) and static-valid; MA repairs every block
    swap = {
        G[0]: _run("MA", G[0], False),  # not repaired
        # no dynamically failing root: outside n
        G[1]: _gate(
            _gate(_gate(_run("MA", G[1], True), 0, "dynamic", True), 1, "dynamic", True),
            2,
            "dynamic",
            True,
        ),
        # its failing roots also fail statically: in r, not in the gap-conditioned r
        G[2]: _gate(
            _gate(_gate(_run("MA", G[2], True), 0, "static", False), 1, "static", False),
            2,
            "static",
            False,
        ),
    }
    runs = [swap[r.task_id] if r.cell == "MA" and r.task_id in swap else r for r in runs]
    out = analysis(runs)
    h_e = out["h_e_estimands"]
    r = h_e["ma_repair_rate"]
    # G[1] is outside n, G[0] is not repaired, and Track R is ignored
    assert (r["k"], r["n"]) == (len(G) - 2, len(G) - 1)
    conditioned = h_e["ma_repair_rate_gap_conditioned"]
    assert (conditioned["k"], conditioned["n"]) == (len(G) - 3, len(G) - 2)
    # burn-in's r and H-E's estimand are one function
    assert h_e["ma_repair_rate"] == repair_rate(runs)
    assert set(h_e["by_family"]) == {"apartment_v1"}
    gap = h_e["static_dynamic_gap_ma_static_track_g"]
    assert (gap["k"], gap["n"]) == (len(G), len(G)) and gap["claimed"] is True
    assert h_e["prevalence_arm_rate"] == out["prevalence_arm"]["pooled"]["rate"]
    assert "OD-14" in h_e["reading"]
    keys = list(out)
    assert keys.index("h_e_estimands") < keys.index("confirmatory")  # reported before C1
