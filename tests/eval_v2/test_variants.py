"""06 §4.2's DVC variants as contrasts (``eval_v2.variants``; the review's N4, N5 and N6): C1 and C2 on DVC-heldout by
component, DVC-all from rater session 1's demotions, and Track R repair from the control bands for PC-R, H-T and H-S."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.contracts.v2.gates import GateReport
from scenelab.eval_v2.variants import protected_intact
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import G, R, campaign
from tests.eval_v2.test_sensitivities import analysis
from tests.runs_v2.test_record import edit


def _heldout(rec: RunRecordV2, **per_seed: bool) -> RunRecordV2:
    seeds = {"44": True, "55": True, "66": True} | {k.lstrip("s"): v for k, v in per_seed.items()}
    return edit(rec, dvc_heldout={"valid": all(seeds.values()), "per_seed": seeds})


def test_c1_and_c2_on_dvc_heldout_overall_and_by_component() -> None:
    runs = [
        _heldout(r, s66=False) if (r.cell, r.task_id) == ("MA", G[0]) else r for r in campaign()
    ]
    out = analysis(runs)["sensitivities"]["dvc_heldout"]
    assert out["components"] == {
        "overall": [44, 55, 66],
        "jitter_only": [44, 55],
        "controller_swap": [66],
    }
    # MA passes every held-out seed but seed 66 on one block; MA-static and S*-struct pass none
    assert out["jitter_only"]["c1"]["delta"] == 1.0 and out["jitter_only"]["c1"]["n"] == len(G)
    assert out["controller_swap"]["c1"]["delta"] == pytest.approx(5 / 6)
    assert out["overall"]["c2_track_g"]["n"] == len(G)  # DVC-heldout is a Track G outcome
    assert (
        out["overall"]["by_cell"]["MA"]["k"] == 5 and out["jitter_only"]["by_cell"]["MA"]["k"] == 6
    )
    assert "descriptive" in out["p_value_reading"]


def test_a_carrying_track_g_run_without_dvc_heldout_is_refused() -> None:
    runs = [
        edit(r, dvc_heldout=None) if (r.cell, r.task_id) == ("MA-static", G[0]) else r
        for r in campaign()
    ]
    with pytest.raises(ValueError, match="MA-static has no DVC"):
        analysis(runs)


def _failing(report: GateReport, gate: str) -> GateReport:
    results = [
        r.model_copy(update={"passed": False}) if r.gate == gate else r for r in report.results
    ]
    return report.model_copy(update={"results": results})


def test_dvc_all_puts_the_demoted_gates_back() -> None:
    runs = campaign()
    target = next(r for r in runs if (r.cell, r.task_id) == ("MA", G[0]))
    replays = dict(target.replays) | {"22": _failing(target.replays["22"], "H.soft_exposure")}
    runs = [
        edit(r, replays={s: rep.model_dump(mode="json") for s, rep in replays.items()})
        if r is target
        else r
        for r in runs
    ]
    assert "rater session 1" in analysis(runs)["sensitivities"]["dvc_all"]["not_run"]
    out = analysis(runs, demoted_gates=["H.soft_exposure", "H.no_such_gate"])["sensitivities"][
        "dvc_all"
    ]
    assert out["dvc_flipped"] == 1 and out["flipped_runs"][0]["task_id"] == G[0]
    assert (
        out["c1"]["delta"] == pytest.approx(5 / 6) and out["by_cell"]["MA"]["k"] == len(G + R) - 1
    )
    assert out["unseen_gates"] == ["H.no_such_gate"] and out["still_hard_in_reports"] == []
    assert analysis(runs, demoted_gates=[])["sensitivities"]["dvc_all"]["dvc_flipped"] == 0


def bands(**override: Any) -> dict[str, dict[str, Any]]:
    """Every Track R block's band on the stuck gate's value (0.0 on the fixture's replays)."""
    out = {b: {"detecting_gate": "H.dyn_stuck", "band": [0.0, 0.5], "defect": "D4"} for b in R}
    out[R[0]]["defect"] = "D11"
    for b, entry in override.items():
        out[b] = out[b] | entry
    return out


def test_track_r_repair_needs_the_band_and_feeds_pcr_ht_and_hs() -> None:
    runs = campaign()
    plain = analysis(runs)
    assert "control bands" in plain["track_r_repair"]["not_run"]
    assert plain["secondary"]["h_s"]["outcome"].startswith("DVC")
    out = analysis(runs, control_bands=bands())
    ma = out["track_r_repair"]["by_cell"]["MA"]
    assert ma["repaired"]["k"] == len(R) and ma["by_class"]["D11"]["n"] == 1
    assert ma["by_class"]["dev-seen"]["n"] == len(R) - 1 and ma["components"]["intact"] == len(R)
    assert out["confirmatory"]["family2_gate"]["h_t_outcome"] == "Track R repair"
    assert out["secondary"]["h_s"]["outcome"].startswith("Track R repair")
    # a metric outside its band on one block: MA's repair fails there although its DVC holds
    narrow = analysis(runs, control_bands=bands(**{R[1]: {"band": [0.1, 0.2]}}))
    assert narrow["track_r_repair"]["by_cell"]["MA"]["repaired"]["k"] == len(R) - 1
    assert narrow["confirmatory"]["family2"]["H-T"]["discordant"]["a_only"] == len(R) - 1
    assert narrow["confirmatory"]["c2"]["discordant"]["a_only"] == len(G + R)  # C2 stays on DVC
    with pytest.raises(ValueError, match="no control band"):
        analysis(runs, control_bands={R[0]: bands()[R[0]]})


def test_protected_ids_intact_follow_the_validators_locks() -> None:
    rec = campaign()[0]
    assert protected_intact(rec) is True
    assert protected_intact(edit(rec, protected_ids=None)) is None
    assert protected_intact(edit(rec, protected_ids=["no_such_object"])) is False


def test_h_g_reads_b_k1_against_a_on_track_r_repair_and_dvc_only_without_bands() -> None:
    from scenelab.eval_v2.analyze import derived_rows
    from scenelab.eval_v2.confirmatory import BlockOutcomes
    from scenelab.eval_v2.secondary import h_g
    from scenelab.runs_v2.record import load_record
    from tests.runs_v2.test_derived import B3_DEV, b_k1

    parent = edit(
        load_record(B3_DEV), protected_ids=[]
    )  # a record from before protected ids were kept
    derived = b_k1(parent)  # its stuck gate's value is 7.4 on every replay
    block = parent.task_id
    outcomes = BlockOutcomes(
        dvc={"MA": {block: 1}, "A": {block: 0}, "B3": {block: 1}},
        track={block: "R"},
        lint_class={block: "EMERGENT"},
    )

    def on_repair(band: list[float], records: list[RunRecordV2] | None = None) -> dict[str, Any]:
        entry = {"detecting_gate": "H.dyn_stuck", "band": band, "defect": "D15"}
        return h_g(records or [parent], outcomes, [derived], outcomes, {block: entry})

    inside = on_repair([0.0, 10.0])
    assert inside["outcome"].startswith("Track R repair") and inside["b_k1"]["k"] == 1
    assert (
        inside["b_k1_minus_a"]["delta"] == 1.0 and inside["b_k1_minus_a"]["p_delta_positive"] > 0.5
    )
    assert (
        on_repair([0.0, 5.0])["b_k1"]["k"] == 0
    )  # its metric outside the band: DVC holds, repair does not
    plain = h_g([parent], outcomes, [derived])
    assert plain["outcome"].startswith("DVC: no control bands") and plain["b_k1"]["k"] == 1
    with pytest.raises(ValueError, match="keeps no protected ids"):
        on_repair([0.0, 10.0], [edit(parent, protected_ids=None)])
    # Table 1's derived row keeps its DVC difference from MA only: H-G is not a Table 1 column
    row = {r["cell"]: r for r in derived_rows([parent], [derived], outcomes)}["B(k = 1)"]
    assert "delta_vs_a" not in row and row["delta_vs_ma"]["ma_minus_cell"] == 0.0


def test_r01_is_repaired_only_when_dm4a_soft_is_back_in_its_clean_band() -> None:
    """DEC-59 (26 Oct): R01 (RR5) is scored by DM4a, soft, against its clean band.  A clean humanoid's DM4a (about
    0.19) fails the soft 0.10 limit, so the pass flag is not the band: inside the band is repaired whatever the flag,
    the seeded level (0.554) is not, and an RR5 entry naming another gate or no band is refused."""
    from scenelab.contracts.v2.gates import GateResult
    from scenelab.eval_v2.analyze import block_outcomes
    from scenelab.eval_v2.variants import track_r_repair_outcomes

    def skating(record: RunRecordV2, value: float) -> RunRecordV2:
        doc = record.model_dump(mode="json")
        dm4a = GateResult(
            gate="H.dyn_foot_skating",
            kind="dynamic",
            hard=False,
            passed=value <= 0.10,
            value=value,
            threshold=0.10,
        ).model_dump(mode="json")
        for rep in doc["replays"].values():
            rep["results"].append(dm4a)
        return RunRecordV2.model_validate(doc)

    runs = campaign()
    lint = {b: "LINT-spec" for b in R}
    rr5 = {"detecting_gate": "H.dyn_foot_skating", "band": [0.15, 0.27], "defect": "RR5"}
    entries = bands(**{R[0]: rr5})

    def ma_repaired(value: float, entry: dict[str, Any] | None = None) -> int:
        recs = [skating(r, value) if r.task_id == R[0] else r for r in runs]
        given = entries if entry is None else entries | {R[0]: entry}
        repaired, _ = track_r_repair_outcomes(recs, block_outcomes(recs, lint), given)
        assert repaired is not None
        return repaired.dvc["MA"][R[0]]

    assert (
        ma_repaired(0.196078) == 1
    )  # a clean walk: in band, although the soft gate's flag is False
    assert (
        ma_repaired(0.554) == 0
    )  # still skating at the seeded level: DVC holds, the repair does not
    with pytest.raises(ValueError, match="DEC-59"):
        ma_repaired(
            0.196078, rr5 | {"detecting_gate": "H.dyn_limb_penetration"}
        )  # the library's DM2b
    with pytest.raises(ValueError, match="DEC-59"):
        ma_repaired(0.196078, rr5 | {"band": None})
