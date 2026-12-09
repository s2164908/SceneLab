"""A48: Table 3 after human adjudication with no page adjudicated (WP3 3.4 with deviations D13, D15, D16;
WP10-expert-DEVIATIONS D8), ``analysis.wp3_old.post_adjudication``.

The rules are tested on the synthetic layout of ``tests/wp10_counts_synth.py`` (a made-up table V, eight made-up WP1
parents, a made-up verdicts file and a made-up D15-style count table); every expected value is computed here from that
layout.  The only tests that read real files read Lane A's own, unsealed ``wp10_verdicts.json`` (the layer sizes, as
before A48) and the registration's prefix pins; which runs were sent, and the real count table, are not in this file
(A40c, PM R383)."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest

from analysis import wp3_old
from analysis import wp10_expert as we
from tests import wp10_counts_synth as syn

REPO = Path(__file__).resolve().parents[1]
VERDICTS = Path("/mnt/cold/scenelab-isarc27/lane-a/wp10/wp10_verdicts.json")
REGISTRATION = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP3-analysis-DEVIATIONS.md")
SOURCES = wp3_old.POST_SOURCES
MOVABLE = wp3_old.MOVABLE


def _expert(table: dict | None = None) -> dict:
    """The review_v1.json wp10_expert block as far as post_adjudication reads it."""
    if table is None:
        raw, n, sha = syn.wp3_deviations()
        table = we.parse_d15_table(raw, n, sha)["table"]
    return {"sampling": {"d15": {"table": table}, "unrenderable": 0}}


@pytest.fixture()
def syn_inputs():
    w = syn.table_v()
    parents = wp3_old.parent_verdicts(syn.wp1_batch1())
    rows = we.verdict_rows(syn.verdict_bytes())
    return w, parents, rows


def _kn(rows, judge: str) -> tuple[int, int]:
    verdicts = [r[judge] for r in rows]
    return verdicts.count("fail"), verdicts.count("fail") + verdicts.count("pass")


def _judges_kn(block) -> dict:
    return {j: (block["judges"][j]["k"], block["judges"][j]["n"]) for j in wp3_old.JUDGES}


def test_the_synthetic_layout_is_consistent(syn_inputs):
    """The layout: the verdicts file's strata are the layout's, the count table's layer column is its layer sizes, the
    sources cover all four, and the two readings of verify_v3 differ on the c04/O1/22 stand-in only."""
    w, parents, rows = syn_inputs
    lay = syn.layers()
    assert {r: e["stratum"] for r, e in rows.items() if e["stratum"]} == {r: s for (s, _src), runs in lay.items()
                                                                          for r in runs}
    assert {src for _s, src in lay} == set(SOURCES)
    assert all(len(lay[k]) == sum(syn.SENT_OVER[k]) for k in syn.SENT_OVER)
    assert [r for r, v3, _a, _e, st in syn.CLEAN if v3 != st] == ["syn-a12"]
    assert len(parents) == 8 and sum(p["known_error_base"] for p in parents.values()) == 2


def test_set_i_takes_every_disagreement_run_of_the_movable_sources_and_set_ii_none(syn_inputs):
    """D13 (i) with D16: none was adjudicated, so every layer run of source (a) and of the C-class parents leaves the
    denominator (sent or not); set (ii) is table V's source (a) row and Table 2's C-class parents row; the cap-only row
    is set (i); the known errors and the deck runs never change; the W block is empty."""
    w, parents, rows = syn_inputs
    post = wp3_old.post_adjudication(w, _expert(), rows, parents)
    lay = syn.layers()
    clean = {r["run_id"]: r for r in w["false_alarms"]["clean_runs"]}
    gone = {src: {r for (s, c), runs in lay.items() if c == src for r in runs} for src in MOVABLE}
    left = [clean[r] for r in clean if r not in gone["clean"]]
    reg, kept = post["sets"]["registered"], post["sets"]["kept"]
    assert _judges_kn(reg["false_alarms"]["clean"]) == {j: _kn(left, j) for j in wp3_old.JUDGES}
    assert reg["false_alarms"]["clean"]["runs"] == len(clean) - len(gone["clean"]) == reg["population"]["clean"]
    assert _judges_kn(kept["false_alarms"]["clean"]) == {j: _kn(clean.values(), j) for j in wp3_old.JUDGES}
    c_parents = {r: p for r, p in parents.items() if not p["known_error_base"]}
    p_left = [c_parents[r] for r in c_parents if r not in gone["parents"]]
    assert _judges_kn(reg["false_alarms"]["parents"]) == {j: _kn(p_left, j) for j in wp3_old.JUDGES}
    assert _judges_kn(kept["false_alarms"]["parents"]) == {j: _kn(c_parents.values(), j) for j in wp3_old.JUDGES}
    assert kept["false_alarms"]["parents"]["runs"] == len(c_parents) == 6
    assert post["cap_only"] == {src: reg["false_alarms"][src] for src in MOVABLE}  # D13's extra row = set (i)
    # how many leave, and of them how many the cap took: D15's columns
    for src in MOVABLE:
        over = sum(syn.SENT_OVER.get((s, src), (0, 0))[1] for s in ("P", "N"))
        sent = sum(syn.SENT_OVER.get((s, src), (0, 0))[0] for s in ("P", "N"))
        assert reg["removed"][src] == {"not_adjudicated": len(gone[src]), "over_cap": over, "sent_not_adjudicated": sent,
                                       "to_w": 0, "unresolved": 0}
        assert post["removed"][src] == len(gone[src]) == over + sent
        assert kept["removed"][src]["not_adjudicated"] == 0
    assert post["cap_removed"] == sum(syn.SENT_OVER.get((s, src), (0, 0))[1] for s in ("P", "N") for src in MOVABLE)
    assert post["cap_removed"] != sum(v[1] for v in syn.SENT_OVER.values())  # fixed-truth runs not sent stay
    assert post["w_block"]["runs"] == 0 and post["unresolved"] == {"clean": 0, "parents": 0, "keys": []}
    for name in wp3_old.POST_SETS:
        assert post["sets"][name]["known_errors"]["groups"] == w["known_errors"]["groups"]
        assert post["sets"][name]["false_alarms"]["deck"] == w["false_alarms"]["deck"]
        assert "counted_runs" not in post["sets"][name]["population"]
    # the not-adjudicated count block: every sent page, by source; not sent by layer and source
    assert post["not_adjudicated"] == {src: sum(syn.SENT_OVER.get((s, src), (0, 0))[0] for s in ("P", "N"))
                                       for src in SOURCES}
    assert post["over_cap"] == {s: {src: syn.SENT_OVER.get((s, src), (0, 0))[1] for src in SOURCES} for s in ("P", "N")}
    assert post["shared_fail_not_sent"]["run_status"] == syn.SHARED_FAIL_RUN_STATUS
    assert post["shared_fail_not_sent"]["compared_execution"] == sum(
        r["verify_v3"] == "fail" and r["eval_v4"] == "fail" for r in clean.values())
    # c04/O1/22's stand-in: a disagreement under table V's reading only, in place in both sets, and the one run of
    # set (i) on which verify_v3 and eval_v4 still disagree (D16: equal or nearly equal by construction)
    assert post["wp3_reading_only_disagreements"] == ["syn/a/12"]
    assert post["by_construction"] == {"clean": ["syn/a/12"], "parents": []}
    assert post["version"] == "before" and "D16" in post["citation"] and "D16" in post["version_note"]


def test_the_table_v4_text_shows_both_sets_the_count_block_and_the_construction_note(syn_inputs):
    w, parents, rows = syn_inputs
    w = {**w, "post_adjudication": wp3_old.post_adjudication(w, _expert(), rows, parents)}
    text = "\n".join(wp3_old.post_adjudication_md(w))
    assert text.startswith("**V4. After human adjudication: no page adjudicated**")
    assert "| (i) verify_v3 |" in text and "| (ii) verify_v3 |" in text
    assert "W block (D13): empty, no page was adjudicated" in text
    assert "this is a construction, not a reviewer's judgement" in text
    assert "source (a) syn/a/12; C-class parents none" in text
    assert "| P | source (a) | 5 | 3 | 2 |" in text  # the synthetic count table, by layer and source
    assert "only one WP10-expert-DEVIATIONS D8 builds" in text


def test_refuses_layers_that_are_not_the_count_table(syn_inputs):
    """The layer column of D15's table must be the verdicts file's layers by stratum and source."""
    w, parents, rows = syn_inputs
    table = copy.deepcopy(_expert()["sampling"]["d15"]["table"])
    table["P"]["clean"]["layer"] += 1
    table["P"]["clean"]["over_cap"] += 1
    with pytest.raises(wp3_old.Wp3OldError, match="not D15's count table"):
        wp3_old.post_adjudication(w, _expert(table), rows, parents)
    moved = copy.deepcopy(rows)
    moved["syn-a10"]["stratum"] = "P"  # a run the table does not count in the layer
    with pytest.raises(wp3_old.Wp3OldError, match="not D15's count table"):
        wp3_old.post_adjudication(w, _expert(), moved, parents)


def test_refuses_a_deck_run_or_a_run_in_no_source_as_a_disagreement(syn_inputs):
    w, parents, rows = syn_inputs
    bad = copy.deepcopy(rows)
    bad["syn-d1"].update({"verify_v3_verdict": "pass", "stratum": "P"})
    with pytest.raises(wp3_old.Wp3OldError, match="deck"):
        wp3_old.layer_sources(w, bad, parents)
    bad = copy.deepcopy(rows)
    bad["syn-nowhere"] = {"population": "old_run", "verify_v3_verdict": "pass", "eval_v4_overall": "fail",
                          "stratum": "P"}
    with pytest.raises(wp3_old.Wp3OldError, match="no source"):
        wp3_old.layer_sources(w, bad, parents)
    with pytest.raises(wp3_old.Wp3OldError, match="not 8 and 6"):
        wp3_old.post_adjudication(w, _expert(), rows, {r: p for r, p in parents.items() if not r.endswith("p6-s11")})


# ------------------------------------------------------------------- the required check: Table 3's eval_v4 is WP10's


def test_a_planted_eval_v4_mismatch_on_source_a_is_refused(syn_inputs):
    """Table 3's eval_v4 on a source (a) run must be the verdicts file's v1.0 verdict (replaces the key check)."""
    w, parents, rows = syn_inputs
    wp3_old.check_eval_v4_is_wp10s(w, rows, parents)  # the layout passes
    bad = copy.deepcopy(rows)
    bad["syn-a10"]["eval_v4_overall"] = "fail"  # v1.0 fails a run Table 3's eval_v4 passes
    with pytest.raises(wp3_old.Wp3OldError, match="source \\(a\\).*syn/a/10"):
        wp3_old.check_eval_v4_is_wp10s(w, bad, parents)
    gone = {r: e for r, e in rows.items() if r != "syn-a11"}
    with pytest.raises(wp3_old.Wp3OldError, match="not in the WP10 verdicts file"):
        wp3_old.check_eval_v4_is_wp10s(w, gone, parents)


def test_not_evaluable_on_one_side_only_is_refused(syn_inputs):
    """``not_evaluable`` must not split them: a run WP10 left out of its candidates as not evaluable is out of
    eval_v4's denominator in Table 3, and the other way round."""
    w, parents, rows = syn_inputs
    bad = copy.deepcopy(rows)
    bad["syn-a13"]["eval_v4_overall"] = "fail"  # Table 3: not evaluable; v1.0: a failure
    with pytest.raises(wp3_old.Wp3OldError, match="syn/a/13"):
        wp3_old.check_eval_v4_is_wp10s(w, bad, parents)
    bad = copy.deepcopy(rows)
    bad["syn-a08"]["eval_v4_overall"] = "not_evaluable"  # v1.0 not evaluable, Table 3 a judged failure
    with pytest.raises(wp3_old.Wp3OldError, match="syn/a/08"):
        wp3_old.check_eval_v4_is_wp10s(w, bad, parents)
    infeasible = copy.deepcopy(rows)
    infeasible["syn-a08"]["eval_v4_overall"] = "infeasible_for_robot"  # not passed: a failure on both sides
    wp3_old.check_eval_v4_is_wp10s(w, infeasible, parents)


def test_a_parent_whose_table_2_verdict_is_not_v1_0_is_refused(syn_inputs):
    w, parents, rows = syn_inputs
    bad = copy.deepcopy(rows)
    bad[syn.parent_run("syn-p5")]["eval_v4_overall"] = "fail"
    with pytest.raises(wp3_old.Wp3OldError, match="parents.*D15 \\(b\\)"):
        wp3_old.check_eval_v4_is_wp10s(w, bad, parents)


# ---------------------------------------------------------------------------------------- the real layers (sizes only)


@pytest.fixture(scope="module")
def review():
    return json.loads((REPO / "data/derived/review_v1.json").read_text())


@pytest.fixture(scope="module")
def real_rows():
    if not VERDICTS.exists():
        pytest.skip("the WP10 verdicts file is not on this machine")
    raw = VERDICTS.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == we.PINS.verdicts
    return we.verdict_rows(raw)


def test_real_layer_sizes_are_d15s(review, real_rows):
    """D15's table: P 55 = source (a) 32 + C-class parents 4 + known-error-base parents 2 + known-error old runs 17;
    N 1 = source (a) 1 (from the verdicts file; the layer sizes, public since A39b)."""
    layers = wp3_old.layer_sources(review["wp3_old_runs"], real_rows, wp3_old.parent_verdicts(review["wp1_batch1"]))
    assert wp3_old.layer_sizes(layers) == {
        "P": {"clean": 32, "parents": 4, "parents_known_base": 2, "known_errors": 17},
        "N": {"clean": 1, "parents": 0, "parents_known_base": 0, "known_errors": 0}}
    assert wp3_old.C04_O1_22 not in layers


def test_the_real_layers_join_table_v_with_an_artificial_count_table(review, real_rows):
    """The real layers and the real table V join without a refusal, Table 3's eval_v4 is WP10's run by run, and
    c04/O1/22 stays in place.  The count table here is artificial (every layer run not sent), not D15's."""
    w = review["wp3_old_runs"]
    parents = wp3_old.parent_verdicts(review["wp1_batch1"])
    sizes = wp3_old.layer_sizes(wp3_old.layer_sources(w, real_rows, parents))
    table = {s: {src: {"layer": n, "sent": 0, "over_cap": n} for src, n in d.items()} for s, d in sizes.items()}
    post = wp3_old.post_adjudication(w, _expert(table), real_rows, parents)
    assert post["wp3_reading_only_disagreements"] == ["c04/O1/22"]
    assert post["by_construction"]["clean"] == ["c04/O1/22"] and post["by_construction"]["parents"] == []
    assert post["shared_fail_not_sent"] == {"run_status": 16, "compared_execution": 15}
    assert post["sets"]["kept"]["false_alarms"]["clean"]["judges"] == {
        j: {**{k: w["false_alarms"]["clean"]["judges"][j][k] for k in ("k", "n", "rate", "wilson95")},
            "not_evaluable": post["sets"]["kept"]["false_alarms"]["clean"]["judges"][j]["not_evaluable"]}
        for j in wp3_old.JUDGES}  # set (ii) is table V's source (a) row


@pytest.mark.skipif(not REGISTRATION.exists(), reason="registration not on this machine")
def test_d13_d15_and_d16_pins_are_the_real_file():
    raw = REGISTRATION.read_bytes()
    assert hashlib.sha256(raw[:wp3_old.D16_BYTES]).hexdigest() == wp3_old.D16_SHA256
    assert (wp3_old.D16_BYTES, wp3_old.D16_SHA256) == (
        62279, "26e5139fe377abdd6e18ccf2d3277bcfbbf3d1e8fdf0c0ec205cd2bce69ab064")
    assert "\n## D16，" in raw[:wp3_old.D16_BYTES].decode()
    head = raw[:wp3_old.D15_BYTES]
    assert hashlib.sha256(head).hexdigest() == wp3_old.D15_SHA256 and "\n## D15，" in head.decode()
    assert (wp3_old.D15_BYTES, wp3_old.D15_SHA256) == (
        54256, "198ea9565f8e1069554e33fad75ba9537e695d1c29b5017ecdc8878349501414")
    assert raw[wp3_old.D15_BYTES:].startswith("\n## D16".encode())
    d13 = raw[:wp3_old.D13_BYTES]  # the named D13 check: the file through D13 is still its start
    assert hashlib.sha256(d13).hexdigest() == wp3_old.D13_SHA256 and "\n## D13，" in d13.decode()
    assert raw[wp3_old.D13_BYTES:].startswith("\n## D14".encode())
    assert hashlib.sha256(raw[:wp3_old.D12_BYTES]).hexdigest() == wp3_old.D12_SHA256
