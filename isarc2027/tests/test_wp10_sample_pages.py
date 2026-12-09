"""WP10 page sampler.  Synthetic input files only: no real run, verdict or eval_v4 output."""

import copy
import errno
import hashlib
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from study.wp10 import sample_pages as sp

REPO = Path(__file__).resolve().parents[1]
REG = "a" * 64
COMMIT = "b" * 40
CREATED = "Sun Nov 22 10:00:00 AM AEDT 2026"
PARENT_SOURCE = {"filename": "wp1_verify_v3_verdicts.json", "sha256": "c" * 64}
RENDERS_SHA = "d" * 64
VERDICTS_SHA = "e" * 64


def h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ohash(run_id: str) -> str:
    return h(f"20261120:{run_id}")


def by_hash(ids):
    return sorted(ids, key=ohash)


class Rows:
    """Builds synthetic rows (renders and verdicts keys together; `split` separates them).

    Every row gets its own block unless told otherwise.
    """

    def __init__(self, first_seed: int = 1) -> None:
        self.seeds = itertools.count(first_seed)

    def row(
        self,
        run_id,
        *,
        verify="pass",
        overall="pass",
        family="people_vehicle",
        task="i27-s2-w1",
        seed=None,
        anchor="closest",
        population="old_run",
        render="ok",
        start=0.0,
        end=20.0,
        t_star=10.0,
        distances=None,
        layer=None,
        label=None,
        role="selected",
    ):
        if distances is None:
            distances = {k: None for k in sp.HAZARD_ORDER}
            if anchor == "closest":
                distances[family] = 2.5
        excluded = overall in sp.EXCLUDED_OVERALL  # no verdict-side description
        no_execution = overall == "no_recorded_execution"  # nothing to render either
        return {
            "run_id": run_id,
            "task_id": task,
            "run_seed": next(self.seeds) if seed is None else seed,
            "population": population,
            "execution_role": None if no_execution else role,
            "verify_v3_verdict": verify,
            "eval_v4_overall": overall,
            "eval_v4_json_sha256": None if no_execution else h(f"json:{run_id}"),
            "eval_v4_disagreement_layer": None if excluded else layer,
            "telemetry_behaviour_label": None if excluded else label,
            "anchor_rule": None if no_execution else anchor,
            "t_star_s": None if no_execution or anchor == "midpoint" else t_star,
            "episode_start_s": None if no_execution else start,
            "episode_end_s": None if no_execution else end,
            "hazard_distances_m": None if no_execution else distances,
            "render_status": None if no_execution else render,
            "render_sha256": None
            if no_execution or render != "ok"
            else {k: h(f"{run_id}:{k}") for k in ("image_a", "image_b", "image_c", "clip")},
        }

    def p(self, run_id, **kw):  # verify_v3 pass, eval_v4 fail
        return self.row(
            run_id,
            verify="pass",
            overall=kw.pop("overall", "fail"),
            layer=kw.pop("layer", ["execution"]),
            **kw,
        )

    def n(self, run_id, **kw):  # verify_v3 fail, eval_v4 pass
        return self.row(run_id, verify="fail", overall="pass", **kw)

    def regular(self, run_id, family, **kw):
        return self.row(run_id, family=family, **kw)


def split(rows, parent=None):
    """(renders object, verdicts object) from combined rows; fresh copies each call."""
    rows = copy.deepcopy(list(rows))
    renders = {
        "schema": sp.RENDERS_SCHEMA,
        "rows": [{k: r[k] for k in sp.RENDERS_ROW_KEYS} for r in rows],
    }
    verdicts = {
        "schema": sp.VERDICTS_SCHEMA,
        "wp1_parent_verify_v3_source": copy.deepcopy(parent),
        "eval_v4_json_dir": "/synthetic/eval_v4/runs",
        "rows": [{k: r[k] for k in sp.VERDICTS_ROW_KEYS} for r in rows],
    }
    return renders, verdicts


def joined(rows, parent=None, *, check_population=False):
    renders, verdicts = split(rows, parent)
    return sp.join(
        sp.parse_renders(renders), sp.parse_verdicts(verdicts), check_population=check_population
    )


def sample_args(**over):
    args = dict(
        renders_sha256=RENDERS_SHA,
        verdicts_sha256=VERDICTS_SHA,
        registration_sha256=REG,
        sampler_commit=COMMIT,
        created=CREATED,
    )
    return {**args, **over}


def run(rows, parent=None):
    return sp.sample(joined(rows, parent), **sample_args())


def full_population(rows, parent=PARENT_SOURCE):
    """`rows` padded to the registered sizes: 108 old_run rows, and the 8 WP1 parent rows.

    The filler is non-site and concordant and the parents are not_evaluable, so none of it
    competes for a page.
    """
    r = Rows(first_seed=100_000)
    rows = list(rows)
    old = sum(1 for x in rows if x["population"] == "old_run")
    rows += [r.regular(f"fill{i:03d}", "edge", task="s31-fill") for i in range(108 - old)]
    rows += [
        r.row(f"parent-{t}", task=t, population="wp1_parent", overall="not_evaluable", verify=None)
        for t in sp.PARENT_TASKS
    ]
    return rows


def ids(prefix, n):
    return [f"{prefix}{i:02d}" for i in range(n)]


def normal_rows(prefix="x"):
    """6+ disagreements on each side, regular runs in all three strata, plus noise."""
    r = Rows()
    rows = []
    rows += [r.p(i, family="edge") for i in ids(f"{prefix}-P", 5)]
    rows += [r.n(i, family="people_vehicle") for i in ids(f"{prefix}-N", 5)]
    rows += [r.regular(i, "people_vehicle") for i in ids(f"{prefix}-pv", 4)]
    rows += [r.regular(i, "edge", overall="fail", verify="fail") for i in ids(f"{prefix}-ed", 4)]
    rows += [r.regular(i, "water") for i in ids(f"{prefix}-wa", 3)]
    # noise: not a site run, a midpoint anchor, excluded rows
    rows += [r.regular(f"{prefix}-s31-a", "edge", task="s31-c2")]
    rows += [r.row(f"{prefix}-mid", anchor="midpoint")]
    rows += [r.row(f"{prefix}-ne{i}", overall="not_evaluable") for i in range(3)]
    rows += [r.row(f"{prefix}-nx{i}", overall="no_recorded_execution") for i in range(2)]
    return rows


def page_ids(sealed):
    return [p["run_id"] for p in sealed["pages"]]


def kinds(sealed):
    return [p["kind"] for p in sealed["pages"]]


# ---------------------------------------------------------------- reference for the page order


def ref_arrange(scenes, regular_ids, repeat_id):
    """Section 3.4 written out naively: (final order as a list of page ids, repeat position)."""
    order = sorted(scenes, key=lambda rid: h(f"20261120:order:{rid}"))
    if regular_ids and order[0] not in regular_ids:
        first = next(rid for rid in order if rid in regular_ids)
        order.remove(first)
        order.insert(0, first)
    if repeat_id is None:
        return order, None
    own = h(f"20261120:order:{repeat_id}:repeat")
    rank = sorted([h(f"20261120:order:{rid}") for rid in scenes] + [own]).index(own) + 1
    m = len(order) + 1
    tries = list(range(rank, m + 1)) + list(range(2, rank))
    marker = f"{repeat_id}:repeat"

    def final(position):
        out = order[:]
        out.insert(position - 1, marker)
        return out

    def gap(position):
        out = final(position)
        return abs(out.index(marker) - out.index(repeat_id))

    good = [p for p in tries if p != 1 and gap(p) >= 4]
    if good:
        position = good[0]
    else:
        usable = [p for p in tries if p != 1]
        best = max(gap(p) for p in usable)
        position = next(p for p in usable if gap(p) == best)
    return final(position), position


def ref_rank(scenes, repeat_id):
    """Rank r (1-based) of the repeat page's own order hash among the M order hashes."""
    own = h(f"20261120:order:{repeat_id}:repeat")
    return sorted([h(f"20261120:order:{rid}") for rid in scenes] + [own]).index(own) + 1


# ---------------------------------------------------------------- the normal case


def test_normal_case_picks_follow_the_hash_order():
    pages, sealed = run(normal_rows())
    p_ids, n_ids = ids("x-P", 5), ids("x-N", 5)
    expected_p, expected_n = by_hash(p_ids)[:3], by_hash(n_ids)[:3]
    pv = by_hash(ids("x-pv", 4))
    ed = by_hash(ids("x-ed", 4))
    wa = by_hash(ids("x-wa", 3))
    expected_regular = {pv[0], ed[0], wa[0]}

    by_kind = {
        k: [p for p in sealed["pages"] if p["kind"] == k]
        for k in ("disagreement", "regular", "repeat")
    }
    assert sorted(p["run_id"] for p in by_kind["disagreement"] if p["stratum"] == "P") == sorted(
        expected_p
    )
    assert sorted(p["run_id"] for p in by_kind["disagreement"] if p["stratum"] == "N") == sorted(
        expected_n
    )
    assert {p["run_id"] for p in by_kind["regular"]} == expected_regular
    assert {p["run_id"]: p["stratum"] for p in by_kind["regular"]} == {
        pv[0]: "people_vehicle",
        ed[0]: "edge",
        wa[0]: "water",
    }
    assert len(by_kind["repeat"]) == 1
    original = min(expected_regular, key=lambda rid: h(f"20261120:repeat:{rid}"))
    assert by_kind["repeat"][0]["run_id"] == original
    assert len(pages["pages"]) == len(sealed["pages"]) == 10
    assert sealed["distinct_scenes"] == 9 and sealed["pages_M"] == 10
    assert sealed["fewer_than_9_scenes"] is False
    assert sealed["over_cap"] == {"P": 2, "N": 2}
    assert sealed["not_evaluable"] == 3 and sealed["no_execution_evidence"] == 2


def test_normal_case_order_matches_the_reference_and_the_gap_rule():
    _, sealed = run(normal_rows())
    scenes = [p["run_id"] for p in sealed["pages"] if p["kind"] != "repeat"]
    regular = {p["run_id"] for p in sealed["pages"] if p["kind"] == "regular"}
    repeat_id = next(p["run_id"] for p in sealed["pages"] if p["kind"] == "repeat")
    expected, position = ref_arrange(scenes, regular, repeat_id)
    got = [p["run_id"] + (":repeat" if p["kind"] == "repeat" else "") for p in sealed["pages"]]
    assert got == expected
    assert sealed["pages"][0]["kind"] == "regular"
    repeat_page = next(p for p in sealed["pages"] if p["kind"] == "repeat")
    assert repeat_page["page_no"] == position != 1
    # 3.4 step 3: order_moves is |final position - r| on the repeat page and null elsewhere
    assert repeat_page["order_moves"] == abs(position - ref_rank(scenes, repeat_id))
    assert [p["order_moves"] for p in sealed["pages"] if p["kind"] != "repeat"] == [None] * 9
    assert abs(repeat_page["page_no"] - repeat_page["repeat_of"]) >= 4
    assert sealed["pages"][repeat_page["repeat_of"] - 1]["run_id"] == repeat_id


def test_key_sealed_describes_each_page():
    _, sealed = run(normal_rows())
    by_id = {p["run_id"]: p for p in sealed["pages"] if p["kind"] != "repeat"}
    some_p = next(p for p in sealed["pages"] if p["stratum"] == "P")
    assert some_p["verify_v3_verdict"] == "pass" and some_p["eval_v4_overall"] == "fail"
    assert some_p["eval_v4_disagreement_layer"] == ["execution"]
    assert some_p["hazard_family"] == "edge" and some_p["closest_distance_m"] == 2.5
    assert some_p["block"][0] == "i27-s2-w1" and isinstance(some_p["block"][1], int)
    some_n = next(p for p in sealed["pages"] if p["stratum"] == "N")
    assert some_n["verify_v3_verdict"] == "fail" and some_n["eval_v4_overall"] == "pass"
    assert some_n["eval_v4_disagreement_layer"] is None
    assert set(some_p) == {
        "page_no",
        "run_id",
        "kind",
        "repeat_of",
        "stratum",
        "block",
        "execution_role",
        "hazard_family",
        "closest_distance_m",
        "verify_v3_verdict",
        "eval_v4_overall",
        "eval_v4_disagreement_layer",
        "telemetry_behaviour_label",
        "order_moves",
    }
    assert len(by_id) == 9


def test_sealed_lists_candidates_hashes_and_ordered_strata():
    rows = normal_rows()
    _, sealed = run(rows)
    population = [r for r in rows if r["eval_v4_overall"] in sp.EVALUABLE_OVERALL]
    assert sealed["candidates"] == [
        {"run_id": rid, "hash": ohash(rid)} for rid in by_hash(r["run_id"] for r in population)
    ]
    lists = sealed["ordered_lists"]
    assert lists["P"] == by_hash(ids("x-P", 5))
    assert lists["N"] == by_hash(ids("x-N", 5))
    assert lists["people_vehicle"] == by_hash(ids("x-pv", 4))
    assert lists["edge"] == by_hash(ids("x-ed", 4))
    assert lists["water"] == by_hash(ids("x-wa", 3))
    assert sealed["counts"]["regular_pool_removed"] == {
        "disagreement": 10,
        "not_site_run": 1,
        "midpoint": 1,
    }
    assert sealed["counts"]["population"] == len(population)
    assert sealed["seed"] == "20261120"
    assert (sealed["registration_sha256"], sealed["sampler_commit"], sealed["created"]) == (
        REG,
        COMMIT,
        CREATED,
    )
    assert sealed["renders_sha256"] == RENDERS_SHA
    assert sealed["verdicts_sha256"] == VERDICTS_SHA
    assert sealed["eval_v4_runs"]["dir"] == "/synthetic/eval_v4/runs"
    manifest = sealed["eval_v4_runs"]["json_sha256"]
    assert manifest["x-P00"] == h("json:x-P00") and "x-nx0" not in manifest and "x-ne0" in manifest


def test_ordering_trace_has_the_hashes_used():
    _, sealed = run(normal_rows())
    trace = sealed["ordering"]
    assert [e["hash"] for e in trace["page_order_hashes"]] == sorted(
        e["hash"] for e in trace["page_order_hashes"]
    )
    assert all(e["hash"] == h(f"20261120:order:{e['page_id']}") for e in trace["page_order_hashes"])
    assert trace["repeat"]["order_hash"] == h(f"20261120:order:{trace['repeat']['run_id']}:repeat")
    assert all(e["hash"] == h(f"20261120:repeat:{e['run_id']}") for e in trace["repeat_hashes"])
    repeat_page = next(p for p in sealed["pages"] if p["kind"] == "repeat")
    assert trace["repeat"]["position"] == repeat_page["page_no"]
    assert trace["repeat"]["order_moves"] == repeat_page["order_moves"]
    assert repeat_page["order_moves"] == abs(repeat_page["page_no"] - trace["repeat"]["rank_r"])
    assert isinstance(trace["repeat"]["moves"], int) and trace["repeat"]["moves"] >= 0  # trials


# ---------------------------------------------------------------- the filling rule


def disagreement_rows(n_p, n_n, regular=12):
    r = Rows()
    rows = [r.p(i, family="edge") for i in ids("P", n_p)]
    rows += [r.n(i, family="edge") for i in ids("N", n_n)]
    rows += [
        r.regular(i, f) for k, f in enumerate(sp.HAZARD_ORDER) for i in ids(f"R{k}-", regular // 3)
    ]
    return rows


@pytest.mark.parametrize(
    ("n_p", "n_n", "want_p", "want_n"),
    [
        (5, 5, 3, 3),
        (1, 8, 1, 5),  # P short: N goes on to six in total
        (8, 1, 5, 1),  # N short: P goes on
        (0, 7, 0, 6),
        (7, 0, 6, 0),
        (2, 5, 2, 4),
        (5, 2, 4, 2),
        (2, 2, 2, 2),  # fewer than six in all: take what there is
        (0, 0, 0, 0),
        (1, 1, 1, 1),
    ],
)
def test_fill_rule(n_p, n_n, want_p, want_n):
    _, sealed = run(disagreement_rows(n_p, n_n))
    got = [p["stratum"] for p in sealed["pages"] if p["kind"] == "disagreement"]
    assert (got.count("P"), got.count("N")) == (want_p, want_n)
    # the picks are the lowest hashes of their layer
    for layer, prefix, count in (("P", "P", want_p), ("N", "N", want_n)):
        picked = {p["run_id"] for p in sealed["pages"] if p["stratum"] == layer}
        assert picked == set(by_hash(ids(prefix, n_p if layer == "P" else n_n))[:count])
    # regular pages complete the nine scenes; 12 regular runs are available
    assert sealed["distinct_scenes"] == 9 and sealed["pages_M"] == 10
    assert sealed["over_cap"] == {"P": n_p - want_p, "N": n_n - want_n}  # layer size - taken


def test_no_disagreements_means_nine_regular_pages_round_robin():
    _, sealed = run(disagreement_rows(0, 0, regular=30))
    regular = [p for p in sealed["pages"] if p["kind"] == "regular"]
    assert len(regular) == 9
    strata = [p["stratum"] for p in regular]
    assert {s: strata.count(s) for s in sp.HAZARD_ORDER} == {s: 3 for s in sp.HAZARD_ORDER}
    for k, family in enumerate(sp.HAZARD_ORDER):
        expected = by_hash(ids(f"R{k}-", 10))[:3]
        assert {p["run_id"] for p in regular if p["stratum"] == family} == set(expected)


# ---------------------------------------------------------------- strata running out


def test_strata_run_out_before_nine_scenes():
    r = Rows()
    rows = [r.regular(i, "people_vehicle") for i in ids("pv", 2)]
    rows += [r.regular(i, "edge") for i in ids("ed", 1)]
    pages, sealed = run(rows)
    regular = [p for p in sealed["pages"] if p["kind"] == "regular"]
    assert len(regular) == 3
    assert (
        sealed["distinct_scenes"] == 3 and sealed["pages_M"] == 4 and sealed["fewer_than_9_scenes"]
    )
    assert [p["stratum"] for p in regular].count("people_vehicle") == 2
    assert [p["page_no"] for p in pages["pages"]] == [1, 2, 3, 4]
    assert [p["form_page"] for p in pages["pages"]] == [3, 4, 5, 6]
    assert sum(1 for p in sealed["pages"] if p["kind"] == "repeat") == 1
    # file names carry the page number, so the repeat page has its own names
    names = [list(p["files"]) for p in pages["pages"]]
    assert names[3] == ["p04_a.png", "p04_b.png", "p04_c.png", "clip_04.mp4"]


def test_round_robin_skips_an_exhausted_stratum():
    r = Rows()
    rows = [r.regular(i, "people_vehicle") for i in ids("pv", 4)]
    rows += [r.regular(i, "edge") for i in ids("ed", 1)]
    rows += [r.regular(i, "water") for i in ids("wa", 2)]
    _, sealed = run(rows)
    assert sealed["distinct_scenes"] == 7
    pv = by_hash(ids("pv", 4))
    picked = {p["run_id"] for p in sealed["pages"] if p["kind"] == "regular"}
    assert picked == set(pv) | set(ids("ed", 1)) | set(ids("wa", 2))


def test_a_nearly_full_draw_stops_mid_round_at_nine():
    r = Rows()
    rows = [r.p(i) for i in ids("P", 3)] + [r.n(i) for i in ids("N", 3)]
    rows += [r.regular(i, "edge") for i in ids("ed", 4)]
    rows += [r.regular(i, "people_vehicle") for i in ids("pv", 1)]
    _, sealed = run(rows)
    regular = [p for p in sealed["pages"] if p["kind"] == "regular"]
    # six disagreements, three regular pages: pv, edge, then pv is out so edge again; water empty
    assert [p["stratum"] for p in regular].count("people_vehicle") == 1
    assert [p["stratum"] for p in regular].count("edge") == 2
    assert sealed["distinct_scenes"] == 9


def test_no_regular_page_means_no_repeat_and_no_first_page_rule():
    r = Rows()
    rows = [r.p(i) for i in ids("P", 2)] + [r.n(i) for i in ids("N", 2)]
    rows += [r.regular("mid", "edge", anchor="midpoint"), r.regular("other", "edge", task="s31-c5")]
    pages, sealed = run(rows)
    assert kinds(sealed) == ["disagreement"] * 4
    assert sealed["pages_M"] == 4 and sealed["fewer_than_9_scenes"]
    order = sorted(ids("P", 2) + ids("N", 2), key=lambda rid: h(f"20261120:order:{rid}"))
    assert page_ids(sealed) == order
    assert [p["order_moves"] for p in sealed["pages"]] == [None] * 4
    assert len(pages["pages"]) == 4


def test_m_zero_is_refused():
    with pytest.raises(sp.NoPagesError, match="M = 0"):
        run([])
    r = Rows()
    # nothing drawable: only a concordant non-site run and an excluded one
    with pytest.raises(sp.NoPagesError):
        run(
            [
                r.regular("a", "edge", task="s31-c2"),
                r.row("b", overall="not_evaluable", verify=None),
            ]
        )


# ---------------------------------------------------------------- ties


@pytest.mark.parametrize(
    ("distances", "family"),
    [
        ({"people_vehicle": 2.0, "edge": 2.0, "water": None}, "people_vehicle"),
        ({"people_vehicle": None, "edge": 1.5, "water": 1.5}, "edge"),
        ({"people_vehicle": 1.5, "edge": 1.5, "water": 1.5}, "people_vehicle"),
        ({"people_vehicle": 3.0, "edge": 2.0, "water": 2.0}, "edge"),
        ({"people_vehicle": 3.0, "edge": 2.5, "water": 0.4}, "water"),
        ({"people_vehicle": 0.0, "edge": 0.0, "water": None}, "people_vehicle"),
    ],
)
def test_equal_hazard_distances_go_people_vehicle_then_edge_then_water(distances, family):
    r = Rows()
    _, sealed = run([r.row("only", distances=distances)])
    page = sealed["pages"][0]
    assert page["kind"] == "regular" and page["stratum"] == family == page["hazard_family"]
    assert page["closest_distance_m"] == min(d for d in distances.values() if d is not None)


def test_a_tied_run_competes_in_its_assigned_stratum_only():
    r = Rows()
    tied = {"people_vehicle": 2.0, "edge": 2.0, "water": None}
    rows = [r.row("tied", distances=tied), r.regular("e1", "edge")]
    _, sealed = run(rows)
    assert sealed["ordered_lists"]["people_vehicle"] == ["tied"]
    assert sealed["ordered_lists"]["edge"] == ["e1"]


# ---------------------------------------------------------------- blocks


def test_a_block_is_used_once_across_all_pages():
    r = Rows()
    rows = [
        r.p("P-a", task="i27-s2-w1", seed=7),
        r.p("P-b", task="i27-s2-w1", seed=7),  # same block as P-a
        r.p("P-c"),
        r.regular("reg-same-as-n", "edge", task="i27-s5-w1", seed=3),
        r.n("N-a", task="i27-s5-w1", seed=3),  # same block as the regular candidate
        r.regular("reg-free", "edge"),
    ]
    _, sealed = run(rows)
    taken = {p["run_id"] for p in sealed["pages"]}
    blocks = [tuple(p["block"]) for p in sealed["pages"] if p["kind"] != "repeat"]
    assert len(blocks) == len(set(blocks))
    first_p = by_hash(["P-a", "P-b"])[0]
    assert first_p in taken
    conflict_ids = {c["run_id"] for c in sealed["block_conflicts"]}
    assert ({"P-a", "P-b"} - {first_p}) <= conflict_ids
    assert "N-a" in taken  # disagreement pages are picked before the regular ones
    assert "reg-same-as-n" in conflict_ids and "reg-same-as-n" not in taken
    c = next(c for c in sealed["block_conflicts"] if c["run_id"] == "reg-same-as-n")
    assert c["held_by"] == "N-a" and c["block"] == ["i27-s5-w1", 3] and c["stratum"] == "edge"


def test_a_parent_scene_and_an_old_run_with_the_same_block_are_one_block():
    r = Rows()
    rows = [
        r.p("old", task="s31-c2", seed=5),
        r.p("parent", task="s31-c2", seed=5, population="wp1_parent"),
    ]
    _, sealed = run(rows, parent=PARENT_SOURCE)
    assert len([p for p in sealed["pages"] if p["kind"] == "disagreement"]) == 1
    assert sealed["wp1_parent_verify_v3_source"] == PARENT_SOURCE


def test_a_different_seed_or_task_is_a_different_block():
    r = Rows()
    rows = [r.p("a", task="t1", seed=1), r.p("b", task="t1", seed=2), r.p("c", task="t2", seed=1)]
    _, sealed = run(rows)
    assert len([p for p in sealed["pages"] if p["kind"] == "disagreement"]) == 3
    assert sealed["block_conflicts"] == []


# ---------------------------------------------------------------- exclusions and unrenderable runs


def test_not_evaluable_and_no_execution_rows_are_counted_and_never_picked():
    r = Rows()
    rows = [
        r.row(f"ne{i}", overall="not_evaluable", verify="pass" if i % 2 else "fail")
        for i in range(4)
    ]
    rows += [r.row(f"nx{i}", overall="no_recorded_execution") for i in range(3)]
    rows += [r.regular("ok1", "edge")]
    _, sealed = run(rows)
    assert sealed["not_evaluable"] == 4 and sealed["no_execution_evidence"] == 3
    assert page_ids(sealed).count("ok1") == 2  # regular + repeat
    assert [c["run_id"] for c in sealed["candidates"]] == ["ok1"]
    assert sealed["counts"]["rows"] == 8 and sealed["counts"]["population"] == 1


def test_infeasible_for_robot_counts_as_not_passed():
    r = Rows()
    rows = [
        r.row("pass-infeasible", verify="pass", overall="infeasible_for_robot", layer=["scene"]),
        r.row("fail-infeasible", verify="fail", overall="infeasible_for_robot", family="edge"),
    ]
    _, sealed = run(rows)
    assert sealed["ordered_lists"]["P"] == ["pass-infeasible"]
    assert sealed["ordered_lists"]["N"] == []
    assert sealed["ordered_lists"]["edge"] == ["fail-infeasible"]  # agreement: a regular candidate
    p = next(p for p in sealed["pages"] if p["run_id"] == "pass-infeasible")
    assert p["eval_v4_overall"] == "infeasible_for_robot" and p["stratum"] == "P"


def test_regular_pool_leaves_out_non_site_runs_midpoint_anchors_and_disagreements():
    r = Rows()
    rows = [
        r.regular("site", "edge"),
        r.regular("s31", "edge", task="s31-c5"),
        r.row("mid", anchor="midpoint"),
        r.p("P1", family="edge", task="s31-c6"),  # a disagreement may be any task or anchor
        r.n("N1", anchor="midpoint"),
        r.p("P-extra", family="edge"),
    ]
    _, sealed = run(rows)
    assert sealed["ordered_lists"]["edge"] == ["site"]
    assert sealed["ordered_lists"]["people_vehicle"] == []
    by = {p["run_id"]: p for p in sealed["pages"] if p["kind"] != "repeat"}
    assert by["P1"]["kind"] == "disagreement" and by["N1"]["kind"] == "disagreement"
    assert by["N1"]["hazard_family"] is None and by["N1"]["closest_distance_m"] is None
    assert "s31" not in by and "mid" not in by
    assert sealed["counts"]["regular_pool_removed"] == {
        "disagreement": 3,
        "not_site_run": 1,
        "midpoint": 1,
    }


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"render": "render_failed"}, "render_failed"),
        ({"render": "leak_scan_failed"}, "leak_scan_failed"),
        ({"end": 7.9, "t_star": 3.0}, "episode_shorter_than_8s"),
        (
            {"render": "render_failed", "end": 5.0, "t_star": 3.0},
            "render_failed",
        ),  # first reason in 3.5 order
        ({"render": "leak_scan_failed", "end": 5.0, "t_star": 3.0}, "episode_shorter_than_8s"),
    ],
)
def test_unrenderable_runs_are_skipped_logged_and_do_not_take_their_block(kwargs, reason):
    r = Rows()
    bad, good = by_hash(["u", "v"])  # `bad` is met first in its layer, `good` shares its block
    rows = [r.p(bad, task="t1", seed=1, **kwargs), r.p(good, task="t1", seed=1), r.p("other")]
    _, sealed = run(rows)
    taken = {p["run_id"] for p in sealed["pages"]}
    assert bad not in taken and good in taken
    assert sealed["skipped"] == [{"run_id": bad, "stratum": "P", "reason": reason}]
    assert sealed["block_conflicts"] == []


def test_a_candidate_whose_block_is_taken_is_never_rendered_so_never_logged_as_skipped():
    r = Rows()
    good, bad = by_hash(["u", "v"])
    rows = [r.p(good, task="t1", seed=1), r.p(bad, task="t1", seed=1, render="render_failed")]
    _, sealed = run(rows)
    assert sealed["skipped"] == []
    assert [c["run_id"] for c in sealed["block_conflicts"]] == [bad]


def test_an_unrenderable_first_choice_is_skipped_and_the_next_taken():
    r = Rows()
    order = by_hash(ids("P", 6))
    rows = [r.p(rid, render="render_failed" if rid == order[0] else "ok") for rid in ids("P", 6)]
    rows += [r.n(i) for i in ids("N", 3)]
    rows += [r.regular(i, "edge") for i in ids("ed", 12)]
    _, sealed = run(rows)
    picked = [p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"]
    assert sorted(picked) == sorted(order[1:4])
    assert sealed["skipped"] == [{"run_id": order[0], "stratum": "P", "reason": "render_failed"}]
    # layer size minus pages taken: the skipped order[0] and the unreached order[4], order[5]
    assert sealed["over_cap"]["P"] == 3


def test_skips_are_logged_for_regular_strata_in_the_order_met():
    r = Rows()
    order = by_hash(ids("ed", 3))
    rows = [r.regular(rid, "edge", render="leak_scan_failed") for rid in order[:2]]
    rows += [r.regular(order[2], "edge")]
    _, sealed = run(rows)
    assert [(s["run_id"], s["stratum"], s["reason"]) for s in sealed["skipped"]] == [
        (order[0], "edge", "leak_scan_failed"),
        (order[1], "edge", "leak_scan_failed"),
    ]
    assert {p["run_id"] for p in sealed["pages"]} == {order[2]}
    assert sealed["distinct_scenes"] == 1 and sealed["pages_M"] == 2


def test_over_cap_is_layer_size_minus_pages_taken_so_skipped_and_blocked_runs_count():
    """Walking P: one run fails to render, one is blocked, three are taken, one is never reached.

    The layer has 6 runs and 3 pages came from it, so 3 were not sent. (Counting only the runs
    the walk never reached would give 1.)
    """
    r = Rows()
    order = by_hash(ids("P", 6))
    rows = [
        r.p(order[0], render="render_failed"),
        r.p(order[1], task="t-b", seed=1),
        r.p(order[2], task="t-b", seed=1),  # blocked by order[1]
        r.p(order[3]),
        r.p(order[4]),
        r.p(order[5]),  # never reached
    ]
    rows += [r.n(i) for i in ids("N", 3)] + [r.regular(i, "edge") for i in ids("ed", 5)]
    _, sealed = run(rows)
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"} == {
        order[1],
        order[3],
        order[4],
    }
    assert [s["run_id"] for s in sealed["skipped"]] == [order[0]]
    assert [c["run_id"] for c in sealed["block_conflicts"]] == [order[2]]
    assert sealed["over_cap"] == {"P": 3, "N": 0}
    assert sealed["counts"]["disagreement"] == {"P": 6, "N": 3}


def test_runs_that_are_never_reached_are_not_logged_as_skipped():
    r = Rows()
    order = by_hash(ids("P", 8))
    bad_late = set(order[4:])  # past the third pick, never selected
    rows = [r.p(rid, render="render_failed" if rid in bad_late else "ok") for rid in ids("P", 8)]
    rows += [r.n(i) for i in ids("N", 3)] + [r.regular(i, "edge") for i in ids("ed", 5)]
    _, sealed = run(rows)
    assert sealed["skipped"] == []
    assert sealed["over_cap"] == {"P": 5, "N": 0}


# ---------------------------------------------------------------- anchor window


@pytest.mark.parametrize(
    ("t_star", "start", "end", "window"),
    [
        (10.0, 0.0, 20.0, (5.0, 13.0, 0.0)),  # no shift
        (2.0, 0.0, 20.0, (0.0, 8.0, 3.0)),  # shifted later at the start
        (19.0, 0.0, 20.0, (12.0, 20.0, -2.0)),  # shifted earlier at the end
        (4.0, 0.0, 8.0, (0.0, 8.0, 1.0)),  # an episode of exactly 8 s
        (5.0, 0.0, 20.0, (0.0, 8.0, 0.0)),  # window touches the start exactly: no shift
        (17.0, 0.0, 20.0, (12.0, 20.0, 0.0)),  # touches the end exactly
        (0.0, 0.0, 20.0, (0.0, 8.0, 5.0)),
        (30.5, 22.0, 45.0, (25.5, 33.5, 0.0)),  # episode not starting at 0
    ],
)
def test_clip_window_keeps_eight_seconds_inside_the_episode(t_star, start, end, window):
    assert sp.clip_window(t_star, start, end) == window


def test_clip_window_never_shortens():
    assert sp.clip_window(3.0, 0.0, 7.99) is None
    assert sp.clip_window(3.0, 0.0, 7.9999999) == (
        0.0,
        8.0,
        2.0,
    )  # float noise below 1e-6 s is not a shortfall


def test_pages_carry_anchor_rule_t_star_and_window():
    r = Rows()
    rows = [
        r.regular("early", "edge", t_star=2.0),
        r.row("mid-run", verify="pass", overall="fail", anchor="midpoint", start=4.0, end=24.0),
    ]
    pages, _ = run(rows)
    by = {p["run_id"]: p for p in pages["pages"]}
    assert by["early"]["anchor_rule"] == "closest" and by["early"]["t_star_s"] == 2.0
    assert (
        by["early"]["window_start_s"],
        by["early"]["window_end_s"],
        by["early"]["window_shift_s"],
    ) == (0.0, 8.0, 3.0)
    assert by["mid-run"]["anchor_rule"] == "midpoint" and by["mid-run"]["t_star_s"] == 14.0
    assert (by["mid-run"]["window_start_s"], by["mid-run"]["window_end_s"]) == (9.0, 17.0)


# ---------------------------------------------------------------- page order and the gap rule


def test_repeat_position_always_exists_for_ten_pages():
    for original_index in range(9):
        for rank in range(1, 11):
            position, moves, gap = sp.repeat_position(9, original_index, rank)
            assert position != 1 and gap >= 4
            tries = list(range(rank, 11)) + list(range(2, rank))
            assert tries[moves] == position
            # nothing earlier in the trial order would have done
            for earlier in tries[:moves]:
                assert earlier == 1 or sp._position_gap(9, original_index, earlier) < 4


def ref_gap(n, original_index, position):
    """Final distance between the repeat and its original, by inserting into a real list."""
    order = [f"s{i}" for i in range(n)]
    order.insert(position - 1, "rep")
    return abs(order.index("rep") - order.index(f"s{original_index}"))


@pytest.mark.parametrize("n", range(1, 9))
def test_repeat_position_takes_the_largest_gap_when_four_is_out_of_reach(n):
    for original_index in range(n):
        for rank in range(1, n + 2):
            position, _, gap = sp.repeat_position(n, original_index, rank)
            tries = [p for p in list(range(rank, n + 2)) + list(range(2, rank)) if p != 1]
            gaps = {p: ref_gap(n, original_index, p) for p in tries}
            good = [p for p in tries if gaps[p] >= 4]
            expected = good[0] if good else next(p for p in tries if gaps[p] == max(gaps.values()))
            assert (position, gap) == (expected, gaps[expected])


def _rows_for_order(prefix, n_p=3, n_n=3):
    r = Rows()
    rows = [r.p(i) for i in ids(f"{prefix}P", n_p)] + [r.n(i) for i in ids(f"{prefix}N", n_n)]
    for k, fam in enumerate(sp.HAZARD_ORDER):
        rows += [r.regular(i, fam) for i in ids(f"{prefix}{k}r", 3)]
    return rows


@pytest.mark.parametrize("prefix", [f"v{i}-" for i in range(40)])
def test_page_order_invariants_and_reference(prefix):
    _, sealed = run(_rows_for_order(prefix))
    pages = sealed["pages"]
    assert len(pages) == 10
    assert pages[0]["kind"] == "regular"
    repeat = next(p for p in pages if p["kind"] == "repeat")
    assert repeat["page_no"] != 1
    assert abs(repeat["page_no"] - repeat["repeat_of"]) >= 4
    scenes = [p["run_id"] for p in pages if p["kind"] != "repeat"]
    regular = {p["run_id"] for p in pages if p["kind"] == "regular"}
    expected, position = ref_arrange(scenes, regular, repeat["run_id"])
    assert [p["run_id"] + (":repeat" if p["kind"] == "repeat" else "") for p in pages] == expected
    assert repeat["page_no"] == position
    assert repeat["order_moves"] == abs(position - ref_rank(scenes, repeat["run_id"]))
    assert all(p["order_moves"] is None for p in pages if p["kind"] != "repeat")


def test_order_moves_after_a_wrap_round():
    """M = 10, the original is the 7th of the nine scenes and the repeat's rank is r = 5.

    Positions 5 to 10 are all too close to the original, so the search wraps round to 2, the
    sixth position tried: it moved 3 places from r, and 3 is what `order_moves` records (the
    count of positions tried, 6, stays in `ordering`).
    """
    assert sp.repeat_position(9, 6, 5)[:2] == (2, 6)  # (position 2, six positions tried)
    _, sealed = run(_rows_for_order("w147-"))
    repeat = next(p for p in sealed["pages"] if p["kind"] == "repeat")
    trace = sealed["ordering"]["repeat"]
    assert sealed["pages_M"] == 10
    assert (trace["rank_r"], repeat["page_no"], repeat["repeat_of"]) == (5, 2, 8)
    assert repeat["order_moves"] == trace["order_moves"] == 3
    assert trace["moves"] == 6
    assert abs(repeat["page_no"] - repeat["repeat_of"]) >= 4
    assert all(p["order_moves"] is None for p in sealed["pages"] if p["kind"] != "repeat")


def test_the_first_page_rule_actually_moves_a_page():
    moved = []
    for i in range(40):
        _, sealed = run(_rows_for_order(f"m{i}-"))
        scenes = [p["run_id"] for p in sealed["pages"] if p["kind"] != "repeat"]
        plain = sorted(scenes, key=lambda rid: h(f"20261120:order:{rid}"))
        first_kind = next(
            p["kind"] for p in sealed["pages"] if p["run_id"] == plain[0] and p["kind"] != "repeat"
        )
        if first_kind != "regular":
            moved.append(sealed)
    assert moved, "no synthetic table started with a disagreement page in hash order"
    for sealed in moved:
        assert sealed["pages"][0]["kind"] == "regular"
        assert sealed["ordering"]["first_page_moved"] == sealed["pages"][0]["run_id"]
        # the moved page is only named in `ordering`: order_moves is for the repeat page alone
        assert [p["order_moves"] for p in sealed["pages"] if p["kind"] != "repeat"] == [None] * 9


@pytest.mark.parametrize("regular", [1, 2, 3, 4, 5, 6])
def test_few_pages_still_get_a_repeat_that_is_not_first_and_as_far_as_possible(regular):
    r = Rows()
    rows = [r.regular(f"q{i}", sp.HAZARD_ORDER[i % 3]) for i in range(regular)]
    _, sealed = run(rows)
    pages = sealed["pages"]
    assert len(pages) == regular + 1
    repeat = next(p for p in pages if p["kind"] == "repeat")
    assert repeat["page_no"] != 1
    scenes = [p["run_id"] for p in pages if p["kind"] != "repeat"]
    expected, position = ref_arrange(scenes, set(scenes), repeat["run_id"])
    assert [p["run_id"] + (":repeat" if p["kind"] == "repeat" else "") for p in pages] == expected
    assert repeat["page_no"] == position


# ---------------------------------------------------------------- key_pages.json hides kinds


def test_key_pages_has_exactly_the_allowed_fields():
    pages, _ = run(normal_rows())
    assert list(pages) == [
        "seed",
        "registration_sha256",
        "sampler_commit",
        "created",
        "renders_sha256",
        "pages",
    ]
    assert pages["renders_sha256"] == RENDERS_SHA
    assert pages["seed"] == "20261120"
    for page in pages["pages"]:
        assert list(page) == [
            "page_no",
            "form_page",
            "run_id",
            "anchor_rule",
            "t_star_s",
            "window_start_s",
            "window_end_s",
            "window_shift_s",
            "files",
        ]
        assert len(page["files"]) == 4 and all(len(v) == 64 for v in page["files"].values())
    assert [p["page_no"] for p in pages["pages"]] == list(range(1, 11))
    assert [p["form_page"] for p in pages["pages"]] == list(range(3, 13))


def test_key_pages_text_has_no_kind_stratum_or_verdict():
    pages, sealed = run(normal_rows())
    text = sp.dumps(pages).lower()
    for word in (
        "disagreement",
        "regular",
        "repeat",
        "stratum",
        "verdict",
        "verify",
        "eval_v4",
        "overall",
        "people_vehicle",
        "hazard",
        "layer",
        "behaviour",
        "block",
        "skipped",
        "over_cap",
        "pass",
        "fail",
    ):
        assert word not in text, word
    for sealed_only in ("kind", "repeat_of", "closest_distance_m", "order_moves"):
        assert sealed_only not in text


def test_repeat_and_original_entries_look_alike():
    pages, sealed = run(normal_rows())
    repeat_page = next(p for p in sealed["pages"] if p["kind"] == "repeat")
    a = pages["pages"][repeat_page["repeat_of"] - 1]
    b = pages["pages"][repeat_page["page_no"] - 1]
    for key in (
        "run_id",
        "anchor_rule",
        "t_star_s",
        "window_start_s",
        "window_end_s",
        "window_shift_s",
    ):
        assert a[key] == b[key]
    assert list(a["files"].values()) == list(b["files"].values())  # a copy: same content
    assert set(a["files"]) != set(b["files"])  # named by the repeat page's own number
    assert b["files"] == {
        f"p{b['page_no']:02d}_a.png": a["files"][f"p{a['page_no']:02d}_a.png"],
        f"p{b['page_no']:02d}_b.png": a["files"][f"p{a['page_no']:02d}_b.png"],
        f"p{b['page_no']:02d}_c.png": a["files"][f"p{a['page_no']:02d}_c.png"],
        f"clip_{b['page_no']:02d}.mp4": a["files"][f"clip_{a['page_no']:02d}.mp4"],
    }


# ---------------------------------------------------------------- fill rule: usable picks, blocks


def test_the_fill_counts_usable_picks_not_rows_in_the_layer():
    """Three P rows, but one is blocked by another: only two usable, so N fills up to six."""
    r = Rows()
    order = by_hash(ids("P", 3))
    rows = [
        r.p(order[0], task="t-a", seed=1),
        r.p(order[1], task="t-a", seed=1),  # same block as order[0]
        r.p(order[2]),
    ]
    rows += [r.n(i) for i in ids("N", 8)] + [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    picked_p = {p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"}
    picked_n = [p["run_id"] for p in sealed["pages"] if p["stratum"] == "N"]
    assert picked_p == {order[0], order[2]}
    assert sorted(picked_n) == sorted(by_hash(ids("N", 8))[:4])  # 3 + 1 filling
    assert [c["run_id"] for c in sealed["block_conflicts"]] == [order[1]]
    assert sealed["over_cap"] == {"P": 1, "N": 4}  # the blocked P row counts as not sent
    assert sum(1 for p in sealed["pages"] if p["kind"] == "disagreement") == 6


def test_the_fill_counts_usable_picks_when_a_render_fails():
    r = Rows()
    order = by_hash(ids("P", 3))
    rows = [r.p(rid, render="render_failed" if rid == order[0] else "ok") for rid in ids("P", 3)]
    rows += [r.n(i) for i in ids("N", 8)] + [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"} == set(order[1:])
    assert len([p for p in sealed["pages"] if p["stratum"] == "N"]) == 4
    assert [s["run_id"] for s in sealed["skipped"]] == [order[0]]


def test_the_fill_of_p_counts_usable_n_picks_not_n_rows():
    """Three N rows, one of them unrenderable: N has two usable picks, so P goes on to six."""
    r = Rows()
    n_order = by_hash(ids("N", 3))
    rows = [
        r.n(rid, render="leak_scan_failed" if rid == n_order[1] else "ok") for rid in ids("N", 3)
    ]
    rows += [r.p(i) for i in ids("P", 8)] + [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "N"} == {n_order[0], n_order[2]}
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"} == set(
        by_hash(ids("P", 8))[:4]
    )
    assert sealed["skipped"] == [
        {"run_id": n_order[1], "stratum": "N", "reason": "leak_scan_failed"}
    ]


def test_the_fill_goes_on_past_a_block_conflict_in_the_other_layer():
    """P is short; the filling walks N on from where it stopped and steps over a blocked row."""
    r = Rows()
    p_rows = [r.p("P-a", task="t-p", seed=1), r.p("P-b", task="t-p", seed=2)]
    n_order = by_hash(ids("N", 8))
    n_rows = [
        r.n(rid, task="t-p", seed=1) if rid == n_order[3] else r.n(rid) for rid in ids("N", 8)
    ]  # n_order[3] is the first row the filling meets; it shares the block of P-a
    rows = p_rows + n_rows + [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    picked_n = [p["run_id"] for p in sealed["pages"] if p["stratum"] == "N"]
    assert len(picked_n) == 4
    assert set(picked_n) == set(n_order[:3]) | {n_order[4]}
    conflict = next(c for c in sealed["block_conflicts"] if c["run_id"] == n_order[3])
    assert conflict["block"] == ["t-p", 1] and conflict["held_by"] == "P-a"
    assert sealed["over_cap"] == {"P": 0, "N": 4}  # 8 rows, 4 taken (the blocked one is not sent)
    assert sum(1 for p in sealed["pages"] if p["kind"] == "disagreement") == 6


def test_the_other_way_round_the_fill_of_p_steps_over_a_block_taken_by_n():
    r = Rows()
    p_order = by_hash(ids("P", 8))
    p_rows = [
        r.p(rid, task="t-n", seed=1) if rid == p_order[3] else r.p(rid) for rid in ids("P", 8)
    ]
    n_rows = [r.n("N-a", task="t-n", seed=1), r.n("N-b")]
    rows = p_rows + n_rows + [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    picked_p = [p["run_id"] for p in sealed["pages"] if p["stratum"] == "P"]
    assert set(picked_p) == set(p_order[:3]) | {p_order[4]}
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "N"} == {"N-a", "N-b"}
    assert sealed["block_conflicts"][0]["held_by"] == "N-a"


def test_n_is_walked_after_p_so_p_wins_a_shared_block():
    r = Rows()
    p_order = by_hash(ids("P", 5))
    n_order = by_hash(ids("N", 5))
    rows = [r.p(rid, task="t-s", seed=1) if rid == p_order[0] else r.p(rid) for rid in ids("P", 5)]
    rows += [r.n(rid, task="t-s", seed=1) if rid == n_order[0] else r.n(rid) for rid in ids("N", 5)]
    rows += [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    assert p_order[0] in page_ids(sealed) and n_order[0] not in page_ids(sealed)
    assert {p["run_id"] for p in sealed["pages"] if p["stratum"] == "N"} == set(n_order[1:4])


def test_pick_order_is_p_then_n_then_the_filling():
    r = Rows()
    rows = [r.p(i) for i in ids("P", 1)] + [r.n(i) for i in ids("N", 8)]
    rows += [r.regular(i, "edge") for i in ids("ed", 6)]
    _, sealed = run(rows)
    picks = sealed["ordering"]["pick_order"]
    assert [p["stratum"] for p in picks[:6]] == ["P", "N", "N", "N", "N", "N"]
    assert [p["run_id"] for p in picks[1:6]] == by_hash(ids("N", 8))[:5]
    assert [p["kind"] for p in picks[6:]] == ["regular"] * 3


# ---------------------------------------------------------------- round-robin order


def strata_of_regular_picks(sealed):
    return [p["stratum"] for p in sealed["ordering"]["pick_order"] if p["kind"] == "regular"]


def test_regular_pages_are_taken_people_vehicle_then_edge_then_water_each_round():
    r = Rows()
    rows = []
    for k, fam in enumerate(sp.HAZARD_ORDER):
        rows += [r.regular(i, fam) for i in ids(f"s{k}-", 5)]
    _, sealed = run(rows)
    assert strata_of_regular_picks(sealed) == list(sp.HAZARD_ORDER) * 3
    for k, fam in enumerate(sp.HAZARD_ORDER):
        expected = by_hash(ids(f"s{k}-", 5))[:3]
        picks = [p["run_id"] for p in sealed["ordering"]["pick_order"] if p["stratum"] == fam]
        assert picks == expected  # and in hash order within the stratum


def test_each_round_takes_the_next_usable_one_and_logs_skips_in_visiting_order():
    r = Rows()
    rows = []
    bad = []
    for k, fam in enumerate(sp.HAZARD_ORDER):
        order = by_hash(ids(f"s{k}-", 4))
        bad.append(order[0])
        rows += [
            r.regular(rid, fam, render="render_failed" if rid == order[0] else "ok")
            for rid in ids(f"s{k}-", 4)
        ]
    _, sealed = run(rows)
    assert [s["run_id"] for s in sealed["skipped"]] == bad  # round 1 visits pv, edge, water
    assert [s["stratum"] for s in sealed["skipped"]] == list(sp.HAZARD_ORDER)
    assert strata_of_regular_picks(sealed) == list(sp.HAZARD_ORDER) * 3


def test_an_exhausted_stratum_is_skipped_in_later_rounds():
    r = Rows()
    rows = [r.regular(i, "people_vehicle") for i in ids("pv", 3)]
    rows += [r.regular(i, "edge") for i in ids("ed", 1)]
    _, sealed = run(rows)
    assert strata_of_regular_picks(sealed) == [
        "people_vehicle",
        "edge",
        "people_vehicle",
        "people_vehicle",
    ]


def test_the_draw_stops_in_the_middle_of_a_round():
    r = Rows()
    rows = [r.p(i) for i in ids("P", 3)] + [r.n(i) for i in ids("N", 3)]
    rows += [r.regular(i, "people_vehicle") for i in ids("pv", 3)]
    rows += [r.regular(i, "edge") for i in ids("ed", 3)]
    _, sealed = run(rows)  # six disagreements, three regular pages, water empty
    assert strata_of_regular_picks(sealed) == ["people_vehicle", "edge", "people_vehicle"]


def test_a_blocked_row_is_stepped_over_when_its_stratum_comes_round_again():
    r = Rows()
    pv = by_hash(ids("pv", 4))
    ed = by_hash(ids("ed", 4))
    rows = []
    for rid in ids("pv", 4):  # pv[1] shares its block with ed[0], which is taken in round 1
        same = rid == pv[1]
        rows.append(
            r.regular(rid, "people_vehicle", **({"task": "i27-x", "seed": 7} if same else {}))
        )
    for rid in ids("ed", 4):
        same = rid == ed[0]
        rows.append(r.regular(rid, "edge", **({"task": "i27-x", "seed": 7} if same else {})))
    rows += [r.regular(i, "water") for i in ids("wa", 4)]
    _, sealed = run(rows)
    picks = sealed["ordering"]["pick_order"]
    assert [p["run_id"] for p in picks if p["stratum"] == "people_vehicle"] == [pv[0], pv[2], pv[3]]
    assert [p["run_id"] for p in picks if p["stratum"] == "edge"] == ed[:3]
    assert strata_of_regular_picks(sealed) == list(sp.HAZARD_ORDER) * 3
    assert sealed["block_conflicts"] == [
        {"run_id": pv[1], "stratum": "people_vehicle", "block": ["i27-x", 7], "held_by": ed[0]}
    ]


# ---------------------------------------------------------------- execution role


def test_execution_role_goes_to_the_sealed_pages_only():
    r = Rows()
    rows = [
        r.regular("a", "edge", role="selected"),
        r.regular("b", "water", role="final"),
        r.regular("c", "people_vehicle", role="gen0"),
    ]
    pages, sealed = run(rows)
    roles = {p["run_id"]: p["execution_role"] for p in sealed["pages"]}
    assert roles == {"a": "selected", "b": "final", "c": "gen0"}
    assert "execution_role" not in sp.dumps(pages) and "gen0" not in sp.dumps(pages)


# ---------------------------------------------------------------- the split input


def valid_inputs():
    r = Rows()
    rows = [
        r.p("p1", label="STOPPED"),
        r.n("n1"),
        r.regular("g1", "edge"),
        r.row("mid", anchor="midpoint"),
        r.row("ne", overall="not_evaluable", verify=None),
        r.row("nx", overall="no_recorded_execution", verify=None),
    ]
    return split(rows)


def first(obj, run_id):
    return next(r for r in obj["rows"] if r["run_id"] == run_id)


def parse_both(renders, verdicts):
    return sp.join(sp.parse_renders(renders), sp.parse_verdicts(verdicts), check_population=False)


def test_the_valid_inputs_parse_and_join():
    table = parse_both(*valid_inputs())
    assert len(table.rows) == 6
    by = {c.run_id: c for c in table.rows}
    assert by["p1"].verify_v3_verdict == "pass" and by["p1"].anchor_rule == "closest"
    assert by["ne"].verify_v3_verdict is None and by["ne"].render_status == "ok"
    assert by["nx"].execution_role is None and by["nx"].render_status is None


def test_the_join_does_not_depend_on_row_order():
    renders, verdicts = valid_inputs()
    verdicts["rows"].reverse()
    assert {c.run_id for c in parse_both(renders, verdicts).rows} == {
        r["run_id"] for r in renders["rows"]
    }
    a = sp.sample(parse_both(*valid_inputs()), **sample_args())
    b = sp.sample(parse_both(renders, verdicts), **sample_args())
    assert sp.dumps(a[0]) == sp.dumps(b[0]) and sp.dumps(a[1]) == sp.dumps(b[1])


def test_a_run_missing_from_the_verdicts_is_an_error():
    renders, verdicts = valid_inputs()
    verdicts["rows"] = [r for r in verdicts["rows"] if r["run_id"] != "g1"]
    with pytest.raises(sp.CandidateTableError, match=r"in renders only \(1\) \['g1'\]"):
        parse_both(renders, verdicts)


def test_a_run_missing_from_the_renders_is_an_error():
    renders, verdicts = valid_inputs()
    renders["rows"] = [r for r in renders["rows"] if r["run_id"] != "n1"]
    with pytest.raises(sp.CandidateTableError, match=r"in verdicts only \(1\) \['n1'\]"):
        parse_both(renders, verdicts)


def test_extra_runs_on_both_sides_are_both_reported():
    renders, verdicts = valid_inputs()
    renders["rows"].append(dict(first(renders, "g1"), run_id="only-renders"))
    verdicts["rows"].append(dict(first(verdicts, "g1"), run_id="only-verdicts"))
    with pytest.raises(sp.CandidateTableError) as exc:
        parse_both(renders, verdicts)
    assert "['only-renders']" in str(exc.value) and "['only-verdicts']" in str(exc.value)


def test_a_long_list_of_missing_runs_is_cut_short_in_the_message():
    renders, verdicts = valid_inputs()
    verdicts["rows"] = []
    with pytest.raises(sp.CandidateTableError, match="in renders only \\(6\\)"):
        parse_both(renders, verdicts)
    r = Rows()
    renders, verdicts = split([r.regular(f"q{i:02d}", "edge") for i in range(20)])
    verdicts["rows"] = []
    with pytest.raises(sp.CandidateTableError, match="and 12 more"):
        parse_both(renders, verdicts)


def test_a_run_id_is_unique_within_each_file():
    renders, verdicts = valid_inputs()
    renders["rows"].append(copy.deepcopy(first(renders, "g1")))
    with pytest.raises(sp.CandidateTableError, match=r"renders\.rows\[6\]\.run_id.*repeats"):
        sp.parse_renders(renders)
    verdicts["rows"].append(copy.deepcopy(first(verdicts, "g1")))
    with pytest.raises(sp.CandidateTableError, match=r"verdicts\.rows\[6\]\.run_id.*repeats"):
        sp.parse_verdicts(verdicts)


def test_population_must_agree_between_the_files():
    renders, verdicts = valid_inputs()
    first(verdicts, "n1")["population"] = "wp1_parent"
    verdicts["wp1_parent_verify_v3_source"] = PARENT_SOURCE
    with pytest.raises(sp.CandidateTableError, match="population is 'old_run' in renders"):
        parse_both(renders, verdicts)


def test_no_recorded_execution_and_a_null_execution_role_go_together():
    renders, verdicts = valid_inputs()
    first(verdicts, "g1")["eval_v4_overall"] = "no_recorded_execution"
    first(verdicts, "g1")["eval_v4_json_sha256"] = None
    first(verdicts, "g1")["verify_v3_verdict"] = None
    with pytest.raises(sp.CandidateTableError, match="go together"):
        parse_both(renders, verdicts)
    renders, verdicts = valid_inputs()
    row = first(renders, "nx")
    row.update(execution_role="selected")
    for key in sp.EXECUTION_KEYS:
        row[key] = first(renders, "ne")[key]
    with pytest.raises(sp.CandidateTableError, match="go together"):
        parse_both(renders, verdicts)


@pytest.mark.parametrize(
    "key", [k for k in sp.VERDICTS_ROW_KEYS if k not in ("run_id", "population")]
)
def test_the_renders_file_cannot_carry_a_verdict_field(key):
    renders, _ = valid_inputs()
    first(renders, "p1")[key] = "pass"
    with pytest.raises(sp.CandidateTableError, match="unknown field"):
        sp.parse_renders(renders)


@pytest.mark.parametrize(
    "key", [k for k in sp.RENDERS_ROW_KEYS if k not in ("run_id", "population")]
)
def test_the_verdicts_file_cannot_carry_a_render_field(key):
    _, verdicts = valid_inputs()
    first(verdicts, "p1")[key] = "x"
    with pytest.raises(sp.CandidateTableError, match="unknown field"):
        sp.parse_verdicts(verdicts)


def test_the_two_files_cannot_be_swapped():
    renders, verdicts = valid_inputs()
    with pytest.raises(sp.CandidateTableError):
        sp.parse_renders(verdicts)
    with pytest.raises(sp.CandidateTableError):
        sp.parse_verdicts(renders)


def test_verify_v3_verdict_may_be_null_only_on_the_two_excluded_kinds():
    _, verdicts = valid_inputs()
    sp.parse_verdicts(verdicts)  # `ne` and `nx` have null verdicts
    for run_id in ("p1", "n1", "g1", "mid"):
        bad = copy.deepcopy(verdicts)
        first(bad, run_id)["verify_v3_verdict"] = None
        with pytest.raises(sp.CandidateTableError, match="null is only allowed"):
            sp.parse_verdicts(bad)
    for run_id in ("ne", "nx"):
        ok = copy.deepcopy(verdicts)
        first(ok, run_id)["verify_v3_verdict"] = "fail"
        sp.parse_verdicts(ok)


def test_sealed_pages_never_have_a_null_verdict():
    _, sealed = run(normal_rows())
    assert all(p["verify_v3_verdict"] in ("pass", "fail") for p in sealed["pages"])


# ---------------------------------------------------------------- population sizes


def test_registered_population_sizes_are_accepted():
    rows = full_population(normal_rows())
    table = joined(rows, PARENT_SOURCE, check_population=True)
    assert sum(1 for c in table.rows if c.population == "old_run") == 108
    assert sorted(c.task_id for c in table.rows if c.population == "wp1_parent") == sorted(
        sp.PARENT_TASKS
    )


def test_the_eight_base_tasks_are_the_ones_in_section_3_2():
    assert set(sp.PARENT_TASKS) == {
        "i27-s2-w1", "i27-s5-w1", "i27-s8-w1", "s31-c2", "s31-c5", "s31-c6", "s31-c7", "s31-c8",
    }  # fmt: skip
    assert sp.EXPECTED_OLD_RUNS == 108


@pytest.mark.parametrize("delta", [-1, 1, -108])
def test_old_run_rows_must_number_exactly_108(delta):
    rows = full_population(normal_rows())
    if delta < 0:
        old = [r for r in rows if r["population"] == "old_run" and r["run_id"].startswith("fill")]
        drop = (
            {r["run_id"] for r in old[:-delta]}
            if delta > -108
            else {r["run_id"] for r in rows if r["population"] == "old_run"}
        )
        rows = [r for r in rows if r["run_id"] not in drop]
    else:
        rows.append(Rows(first_seed=900_000).regular("one-more", "edge", task="s31-fill"))
    with pytest.raises(
        sp.CandidateTableError, match=rf"expected 108 old_run rows.*got {108 + delta}"
    ):
        joined(rows, PARENT_SOURCE, check_population=True)


def test_a_small_table_fails_the_default_check():
    with pytest.raises(sp.CandidateTableError, match="108"):
        joined(normal_rows(), None, check_population=True)


def test_a_missing_parent_task_is_an_error():
    rows = [
        r
        for r in full_population(normal_rows())
        if r["task_id"] != "s31-c8" or r["population"] != "wp1_parent"
    ]
    with pytest.raises(sp.CandidateTableError, match=r"missing \['s31-c8'\]"):
        joined(rows, PARENT_SOURCE, check_population=True)


def test_a_parent_task_that_is_not_a_base_task_is_an_error():
    rows = full_population(normal_rows())
    next(r for r in rows if r["population"] == "wp1_parent")["task_id"] = "s31-c9"
    with pytest.raises(sp.CandidateTableError, match=r"not a base task \['s31-c9'\]"):
        joined(rows, PARENT_SOURCE, check_population=True)


def test_two_parent_runs_of_one_task_are_an_error():
    rows = full_population(normal_rows())
    rows.append(
        Rows(first_seed=900_000).row("parent-again", task="s31-c2", population="wp1_parent")
    )
    with pytest.raises(sp.CandidateTableError, match=r"repeated \['s31-c2'\]"):
        joined(rows, PARENT_SOURCE, check_population=True)


def test_population_counts_are_in_the_sealed_counts():
    rows = full_population(normal_rows())
    _, sealed = sp.sample(joined(rows, PARENT_SOURCE, check_population=True), **sample_args())
    by = sealed["counts"]["by_population"]
    assert by["old_run"]["rows"] == 108
    assert by["wp1_parent"] == {
        "rows": 8, "evaluable": 0, "not_evaluable": 8, "no_recorded_execution": 0,
    }  # fmt: skip
    assert by["old_run"]["not_evaluable"] == 3 and by["old_run"]["no_recorded_execution"] == 2
    assert by["old_run"]["evaluable"] + 5 == 108
    assert sealed["counts"]["rows"] == 116
    assert sealed["wp1_parent_verify_v3_source"] == PARENT_SOURCE


# ---------------------------------------------------------------- determinism and files


def test_same_inputs_in_any_row_order_give_identical_outputs():
    import random

    rows = normal_rows()
    first_run = [sp.dumps(d) for d in run(rows)]
    renders, verdicts = split(rows)
    random.Random(5).shuffle(renders["rows"])
    random.Random(6).shuffle(verdicts["rows"])
    table = parse_both(renders, verdicts)
    second = [sp.dumps(d) for d in sp.sample(table, **sample_args())]
    assert first_run == second


def write_inputs(tmp_path, rows, parent=PARENT_SOURCE, stem="in"):
    renders, verdicts = split(rows, parent)
    rp, vp = tmp_path / f"{stem}_renders.json", tmp_path / f"{stem}_verdicts.json"
    rp.write_text(json.dumps(renders, indent=1), encoding="utf-8")
    vp.write_text(json.dumps(verdicts, indent=1), encoding="utf-8")
    return rp, vp


def argv_for(tmp_path, renders, verdicts, pages="pages.json", sealed="sealed.json"):
    return [
        "--renders", str(renders),
        "--verdicts", str(verdicts),
        "--pages-out", str(tmp_path / pages),
        "--sealed-out", str(tmp_path / sealed),
        "--registration-sha256", REG,
        "--sampler-commit", COMMIT,
        "--created", CREATED,
    ]  # fmt: skip


def cli(tmp_path, rows=None, *, inputs=None, pages="pages.json", sealed="sealed.json"):
    if inputs is None:
        inputs = write_inputs(tmp_path, full_population(normal_rows() if rows is None else rows))
    return sp.main(argv_for(tmp_path, *inputs, pages=pages, sealed=sealed))


def test_cli_is_deterministic_and_records_both_input_hashes(tmp_path, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    assert cli(tmp_path, inputs=inputs, pages="p1.json", sealed="s1.json") == 0
    out = capsys.readouterr().out
    assert cli(tmp_path, inputs=inputs, pages="p2.json", sealed="s2.json") == 0
    capsys.readouterr()
    assert (tmp_path / "p1.json").read_bytes() == (tmp_path / "p2.json").read_bytes()
    assert (tmp_path / "s1.json").read_bytes() == (tmp_path / "s2.json").read_bytes()
    renders_sha = hashlib.sha256(inputs[0].read_bytes()).hexdigest()
    verdicts_sha = hashlib.sha256(inputs[1].read_bytes()).hexdigest()
    sealed = json.loads((tmp_path / "s1.json").read_text())
    assert (sealed["renders_sha256"], sealed["verdicts_sha256"]) == (renders_sha, verdicts_sha)
    # D sees the renders hash and nothing about the verdicts file
    pages_text = (tmp_path / "p1.json").read_text()
    pages = json.loads(pages_text)
    assert pages["renders_sha256"] == renders_sha
    assert verdicts_sha not in pages_text and "verdicts" not in pages_text
    assert len(pages["pages"]) == 10
    assert (tmp_path / "s1.json").stat().st_mode & 0o777 == 0o400
    # the console shows the page count and the two file hashes, nothing about kinds or runs
    assert "scene pages M = 10" in out
    assert hashlib.sha256((tmp_path / "p1.json").read_bytes()).hexdigest() in out
    assert hashlib.sha256((tmp_path / "s1.json").read_bytes()).hexdigest() in out
    for word in ("disagreement", "regular", "repeat", "verify", "x-P0", "x-N0", "stratum"):
        assert word not in out


def test_cli_says_when_there_are_fewer_than_nine_scenes(tmp_path, capsys):
    r = Rows()
    assert cli(tmp_path, [r.regular("a", "edge")]) == 0
    out = capsys.readouterr().out
    assert "scene pages M = 2" in out and "deviation" in out


def test_json_output_is_utf8_with_final_newline(tmp_path):
    assert cli(tmp_path) == 0
    text = (tmp_path / "pages.json").read_text(encoding="utf-8")
    assert text.endswith("}\n") and json.loads(text)


def test_pages_are_never_overwritten(tmp_path, capsys):
    (tmp_path / "pages.json").write_text("keep me")
    assert cli(tmp_path) == 1
    assert "already exists" in capsys.readouterr().err
    assert (tmp_path / "pages.json").read_text() == "keep me"
    assert not (tmp_path / "sealed.json").exists()


def test_sealed_is_never_overwritten_and_pages_is_not_left_behind(tmp_path, capsys):
    (tmp_path / "sealed.json").write_text("keep me")
    assert cli(tmp_path) == 1
    assert "already exists" in capsys.readouterr().err
    assert (tmp_path / "sealed.json").read_text() == "keep me"
    assert not (tmp_path / "pages.json").exists()


def test_two_runs_into_the_same_paths_refuse_the_second(tmp_path, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    assert cli(tmp_path, inputs=inputs) == 0
    before = (tmp_path / "pages.json").read_bytes(), (tmp_path / "sealed.json").read_bytes()
    assert cli(tmp_path, inputs=inputs) == 1
    after = (tmp_path / "pages.json").read_bytes(), (tmp_path / "sealed.json").read_bytes()
    assert after == before
    capsys.readouterr()


def test_one_path_for_both_outputs_is_refused(tmp_path, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    argv = argv_for(tmp_path, *inputs, pages="x.json", sealed="x.json")
    assert sp.main(argv) == 1
    assert not (tmp_path / "x.json").exists()
    assert "same path" in capsys.readouterr().err


def test_a_dangling_symlink_counts_as_taken(tmp_path):
    os.symlink(tmp_path / "nowhere", tmp_path / "pages.json")
    assert cli(tmp_path) == 1
    assert not (tmp_path / "nowhere").exists() and not (tmp_path / "sealed.json").exists()


@pytest.mark.parametrize("which", [0, 1])
def test_an_input_file_is_not_a_valid_output_path(tmp_path, which):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    before = inputs[which].read_bytes()
    argv = argv_for(tmp_path, *inputs)
    argv[argv.index("--pages-out") + 1] = str(inputs[which])
    assert sp.main(argv) == 1
    assert inputs[which].read_bytes() == before
    assert not (tmp_path / "sealed.json").exists()


# ---------------------------------------------------------------- partial writes are removed


class FailingHandle:
    """Wraps a real text handle: half of the text goes in, then the disk is 'full'."""

    def __init__(self, handle):
        self.handle = handle

    def __enter__(self):
        self.handle.__enter__()
        return self

    def __exit__(self, *exc):
        return self.handle.__exit__(*exc)

    def write(self, text):
        self.handle.write(text[: len(text) // 2])
        self.handle.flush()
        raise OSError(errno.ENOSPC, "No space left on device")


def fail_write_number(monkeypatch, n):
    real = os.fdopen
    calls = []

    def fake(fd, *args, **kwargs):
        calls.append(fd)
        handle = real(fd, *args, **kwargs)
        return FailingHandle(handle) if len(calls) == n else handle

    monkeypatch.setattr(sp.os, "fdopen", fake)
    return calls


def test_a_failed_sealed_write_removes_both_files(tmp_path, monkeypatch, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    calls = fail_write_number(monkeypatch, 2)
    assert cli(tmp_path, inputs=inputs) == 1
    assert len(calls) == 2  # pages was written, sealed failed halfway
    assert "No space left" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists() and not (tmp_path / "sealed.json").exists()


def test_a_failed_pages_write_removes_it_and_sealed_is_never_created(tmp_path, monkeypatch):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    calls = fail_write_number(monkeypatch, 1)
    assert cli(tmp_path, inputs=inputs) == 1
    assert len(calls) == 1
    assert not (tmp_path / "pages.json").exists() and not (tmp_path / "sealed.json").exists()


def test_cleanup_after_a_failed_write_leaves_other_files_alone(tmp_path, monkeypatch):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    (tmp_path / "other.json").write_text("mine")
    fail_write_number(monkeypatch, 2)
    assert cli(tmp_path, inputs=inputs) == 1
    assert (tmp_path / "other.json").read_text() == "mine"
    assert all(p.exists() for p in inputs)


def test_write_outputs_removes_a_partial_file_even_for_an_unexpected_error(tmp_path, monkeypatch):
    class Boom(Exception):
        pass

    real = os.fdopen

    def fake(fd, *args, **kwargs):
        handle = real(fd, *args, **kwargs)
        handle.close()  # the next write fails with ValueError: I/O on closed file
        return handle

    monkeypatch.setattr(sp.os, "fdopen", fake)
    with pytest.raises(ValueError):
        sp.write_outputs(tmp_path / "a.json", tmp_path / "b.json", "{}", "{}")
    assert not (tmp_path / "a.json").exists() and not (tmp_path / "b.json").exists()


# ---------------------------------------------------------------- M = 0 writes nothing


def test_cli_refuses_when_no_page_can_be_drawn(tmp_path, capsys):
    # the registered sizes, but nothing drawable: only concordant non-site runs and excluded ones
    assert cli(tmp_path, []) == 1
    assert "M = 0" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists() and not (tmp_path / "sealed.json").exists()


def test_cli_refuses_a_table_of_the_wrong_size_and_writes_nothing(tmp_path, capsys):
    inputs = write_inputs(tmp_path, normal_rows(), parent=None)
    assert cli(tmp_path, inputs=inputs) == 1
    assert "108" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists() and not (tmp_path / "sealed.json").exists()


@pytest.mark.parametrize(
    "missing",
    [
        "--renders",
        "--verdicts",
        "--pages-out",
        "--sealed-out",
        "--registration-sha256",
        "--sampler-commit",
        "--created",
    ],
)
def test_every_parameter_is_required_and_no_output_has_a_default(tmp_path, missing):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    argv = argv_for(tmp_path, *inputs, pages="p.json", sealed="s.json")
    i = argv.index(missing)
    del argv[i : i + 2]
    with pytest.raises(SystemExit) as exc:
        sp.main(argv)
    assert exc.value.code == 2
    assert not (tmp_path / "p.json").exists() and not (tmp_path / "s.json").exists()


def test_the_old_single_candidates_parameter_is_gone(tmp_path):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    argv = argv_for(tmp_path, *inputs) + ["--candidates", str(inputs[0])]
    with pytest.raises(SystemExit):
        sp.main(argv)


def test_bad_registration_hash_or_commit_is_an_error(tmp_path, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    for flag, value in (("--registration-sha256", "xyz"), ("--sampler-commit", "abc123")):
        argv = argv_for(tmp_path, *inputs, pages="p.json", sealed="s.json")
        argv[argv.index(flag) + 1] = value
        assert sp.main(argv) == 1
        assert not (tmp_path / "p.json").exists()
    capsys.readouterr()


def test_runs_as_a_module(tmp_path):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "study.wp10.sample_pages",
            *argv_for(tmp_path, *inputs, "p.json", "s.json"),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert (tmp_path / "p.json").exists() and (tmp_path / "s.json").exists()


def test_cli_reports_schema_errors_and_writes_nothing(tmp_path, capsys):
    rows = full_population(normal_rows())
    renders, verdicts = split(rows, PARENT_SOURCE)
    first(renders, "x-P00")["capability"] = "1"
    rp, vp = tmp_path / "r.json", tmp_path / "v.json"
    rp.write_text(json.dumps(renders))
    vp.write_text(json.dumps(verdicts))
    assert cli(tmp_path, inputs=(rp, vp)) == 1
    assert "renders.rows" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists() and not (tmp_path / "sealed.json").exists()


def test_cli_reports_a_join_error_and_writes_nothing(tmp_path, capsys):
    rows = full_population(normal_rows())
    renders, verdicts = split(rows, PARENT_SOURCE)
    verdicts["rows"] = [r for r in verdicts["rows"] if r["run_id"] != "x-P00"]
    rp, vp = tmp_path / "r.json", tmp_path / "v.json"
    rp.write_text(json.dumps(renders))
    vp.write_text(json.dumps(verdicts))
    assert cli(tmp_path, inputs=(rp, vp)) == 1
    assert "x-P00" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists()


def test_cli_reports_a_missing_input_file(tmp_path, capsys):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    assert cli(tmp_path, inputs=(tmp_path / "nope.json", inputs[1])) == 1
    assert "error" in capsys.readouterr().err
    assert not (tmp_path / "pages.json").exists()


# ---------------------------------------------------------------- strict schema


BAD_RENDERS = {
    "unknown top-level key": (lambda t: t.update(extra=1), "unknown field"),
    "missing top-level key": (lambda t: t.pop("rows"), "missing field"),
    "wrong schema": (lambda t: t.update(schema="wp10-renders/v0"), "renders.schema"),
    "rows not a list": (lambda t: t.update(rows={}), "renders.rows"),
    "unknown row field": (lambda t: first(t, "p1").update(capability="1"), "unknown field"),
    "missing row field": (lambda t: first(t, "p1").pop("anchor_rule"), "missing field"),
    "run_id empty": (lambda t: first(t, "p1").update(run_id=""), "run_id"),
    "run_id padded": (lambda t: first(t, "p1").update(run_id=" p1"), "run_id"),
    "task_id missing value": (lambda t: first(t, "p1").update(task_id=None), "task_id"),
    "run_seed a bool": (lambda t: first(t, "p1").update(run_seed=True), "run_seed"),
    "run_seed a float": (lambda t: first(t, "p1").update(run_seed=1.5), "run_seed"),
    "run_seed a string": (lambda t: first(t, "p1").update(run_seed="3"), "run_seed"),
    "population unknown": (lambda t: first(t, "p1").update(population="dev"), "population"),
    "execution_role unknown": (
        lambda t: first(t, "p1").update(execution_role="reference_controller"),
        "execution_role",
    ),
    "anchor unknown": (lambda t: first(t, "p1").update(anchor_rule="start"), "anchor_rule"),
    "t_star missing for closest": (lambda t: first(t, "p1").update(t_star_s=None), "t_star_s"),
    "t_star a string": (lambda t: first(t, "p1").update(t_star_s="3"), "t_star_s"),
    "t_star a bool": (lambda t: first(t, "p1").update(t_star_s=True), "t_star_s"),
    "t_star outside the episode": (
        lambda t: first(t, "p1").update(t_star_s=25.0),
        "outside the episode",
    ),
    "t_star given for midpoint": (lambda t: first(t, "mid").update(t_star_s=10.0), "midpoint"),
    "episode empty": (
        lambda t: first(t, "p1").update(episode_end_s=0.0),
        "after episode_start_s",
    ),
    "episode start missing": (
        lambda t: first(t, "p1").update(episode_start_s=None),
        "episode_start_s",
    ),
    "distance negative": (
        lambda t: first(t, "p1")["hazard_distances_m"].update(edge=-1.0),
        "hazard_distances_m",
    ),
    "distance a string": (
        lambda t: first(t, "p1")["hazard_distances_m"].update(edge="1"),
        "hazard_distances_m",
    ),
    "distance unknown kind": (
        lambda t: first(t, "p1")["hazard_distances_m"].update(crane=1.0),
        "unknown field",
    ),
    "distance kind missing": (
        lambda t: first(t, "p1")["hazard_distances_m"].pop("water"),
        "missing field",
    ),
    "closest without a hazard": (
        lambda t: first(t, "p1").update(hazard_distances_m=dict.fromkeys(sp.HAZARD_ORDER)),
        "needs a hazard",
    ),
    "midpoint with a hazard": (
        lambda t: first(t, "mid").update(
            hazard_distances_m={"people_vehicle": 1.0, "edge": None, "water": None}
        ),
        "no clear hazard",
    ),
    "render status unknown": (
        lambda t: first(t, "p1").update(render_status="episode_shorter_than_8s"),
        "render_status",
    ),
    "render ok without hashes": (
        lambda t: first(t, "p1").update(render_sha256=None),
        "render_sha256",
    ),
    "render hash key missing": (
        lambda t: first(t, "p1")["render_sha256"].pop("clip"),
        "missing field",
    ),
    "render hash malformed": (
        lambda t: first(t, "p1")["render_sha256"].update(clip="zz"),
        "render_sha256.clip",
    ),
    "render failed with hashes": (
        lambda t: first(t, "p1").update(render_status="render_failed"),
        "must be null",
    ),
    "null role with an anchor": (
        lambda t: first(t, "nx").update(anchor_rule="closest"),
        "must be null when execution_role is null",
    ),
    "null role with a window": (
        lambda t: first(t, "nx").update(episode_end_s=9.0),
        "must be null when execution_role is null",
    ),
    "null role with hashes": (
        lambda t: first(t, "nx").update(render_sha256={}),
        "must be null when execution_role is null",
    ),
}


@pytest.mark.parametrize("name", list(BAD_RENDERS))
def test_strict_renders_schema_rejects(name):
    fn, fragment = BAD_RENDERS[name]
    renders, _ = valid_inputs()
    fn(renders)
    with pytest.raises(sp.CandidateTableError, match=fragment):
        sp.parse_renders(renders)


BAD_VERDICTS = {
    "unknown top-level key": (lambda t: t.update(extra=1), "unknown field"),
    "missing top-level key": (lambda t: t.pop("eval_v4_json_dir"), "missing field"),
    "wrong schema": (lambda t: t.update(schema="wp10-verdicts/v0"), "verdicts.schema"),
    "rows not a list": (lambda t: t.update(rows={}), "verdicts.rows"),
    "unknown row field": (lambda t: first(t, "p1").update(task_id="x"), "unknown field"),
    "missing row field": (
        lambda t: first(t, "p1").pop("telemetry_behaviour_label"),
        "missing field",
    ),
    "run_id empty": (lambda t: first(t, "p1").update(run_id=""), "run_id"),
    "population unknown": (lambda t: first(t, "p1").update(population="dev"), "population"),
    "verdict unknown": (
        lambda t: first(t, "p1").update(verify_v3_verdict="passed"),
        "verify_v3_verdict",
    ),
    "verdict null on an evaluable run": (
        lambda t: first(t, "p1").update(verify_v3_verdict=None),
        "null is only allowed",
    ),
    "overall unknown": (lambda t: first(t, "p1").update(eval_v4_overall="n/a"), "eval_v4_overall"),
    "json sha malformed": (
        lambda t: first(t, "p1").update(eval_v4_json_sha256="abc"),
        "eval_v4_json_sha256",
    ),
    "json sha upper case": (
        lambda t: first(t, "p1").update(eval_v4_json_sha256="A" * 64),
        "eval_v4_json_sha256",
    ),
    "json sha null on an evaluable run": (
        lambda t: first(t, "p1").update(eval_v4_json_sha256=None),
        "null is only allowed for no_recorded_execution",
    ),
    "json sha null on not_evaluable": (
        lambda t: first(t, "ne").update(eval_v4_json_sha256=None),
        "null is only allowed for no_recorded_execution",
    ),
    "layer unknown": (
        lambda t: first(t, "p1").update(eval_v4_disagreement_layer=["render"]),
        "eval_v4_disagreement_layer",
    ),
    "layer empty list": (
        lambda t: first(t, "p1").update(eval_v4_disagreement_layer=[]),
        "eval_v4_disagreement_layer",
    ),
    "layer duplicated": (
        lambda t: first(t, "p1").update(eval_v4_disagreement_layer=["scene", "scene"]),
        "distinct",
    ),
    "layer out of order": (
        lambda t: first(t, "p1").update(eval_v4_disagreement_layer=["safety", "scene"]),
        "distinct",
    ),
    "layer given on a run that agrees": (
        lambda t: first(t, "g1").update(eval_v4_disagreement_layer=["scene"]),
        "agree",
    ),
    "layer given on an excluded run": (
        lambda t: first(t, "ne").update(eval_v4_disagreement_layer=["scene"]),
        "must be null",
    ),
    "label given on an excluded run": (
        lambda t: first(t, "nx").update(telemetry_behaviour_label="STOPPED"),
        "must be null",
    ),
    "behaviour label empty": (
        lambda t: first(t, "p1").update(telemetry_behaviour_label=""),
        "telemetry_behaviour_label",
    ),
    "parent rows without a source": (
        lambda t: first(t, "p1").update(population="wp1_parent"),
        "wp1_parent_verify_v3_source",
    ),
    "source without parent rows": (
        lambda t: t.update(wp1_parent_verify_v3_source=PARENT_SOURCE),
        "no row has population",
    ),
    "eval_v4_json_dir empty": (lambda t: t.update(eval_v4_json_dir=""), "eval_v4_json_dir"),
}


@pytest.mark.parametrize("name", list(BAD_VERDICTS))
def test_strict_verdicts_schema_rejects(name):
    fn, fragment = BAD_VERDICTS[name]
    _, verdicts = valid_inputs()
    fn(verdicts)
    with pytest.raises(sp.CandidateTableError, match=fragment):
        sp.parse_verdicts(verdicts)


def test_parent_source_is_validated():
    _, verdicts = valid_inputs()
    first(verdicts, "p1")["population"] = "wp1_parent"
    bad_sources = (
        {"filename": "f"},
        {"filename": "", "sha256": "c" * 64},
        {"filename": "f", "sha256": "c" * 63},
        {"filename": "f", "sha256": "c" * 64, "extra": 1},
        "f",
    )
    for bad in bad_sources:
        verdicts["wp1_parent_verify_v3_source"] = bad
        with pytest.raises(sp.CandidateTableError):
            sp.parse_verdicts(verdicts)
    verdicts["wp1_parent_verify_v3_source"] = PARENT_SOURCE
    assert sp.parse_verdicts(verdicts).wp1_parent_verify_v3_source == PARENT_SOURCE


@pytest.mark.parametrize(
    "text",
    [
        '{"schema": "wp10-renders/v1", "schema": "wp10-renders/v1"}',  # duplicate key
        "[NaN]",
        '{"x": Infinity}',
        "not json",
        "",
    ],
)
def test_json_text_problems_are_errors(text):
    with pytest.raises(sp.CandidateTableError):
        sp.parse_json(text.encode())


def test_duplicate_keys_in_a_row_are_errors_and_name_the_file(tmp_path):
    inputs = write_inputs(tmp_path, full_population(normal_rows()))
    text = inputs[1].read_text()
    inputs[1].write_text(
        text.replace('"run_id": "x-P00"', '"run_id": "x-P00", "run_id": "x-P00"', 1)
    )
    with pytest.raises(sp.CandidateTableError, match="verdicts file.*duplicate key"):
        sp.load_inputs(*inputs)


def test_non_utf8_is_an_error():
    with pytest.raises(sp.CandidateTableError, match="UTF-8"):
        sp.parse_json(b"\xff\xfe{}")


def test_sample_rejects_bad_header_values():
    table = parse_both(*valid_inputs())
    for key, value in (
        ("registration_sha256", "q"),
        ("sampler_commit", "q" * 40),
        ("created", " "),
        ("renders_sha256", "q"),
        ("verdicts_sha256", "q" * 64 + "0"),
    ):
        with pytest.raises(ValueError):
            sp.sample(table, **sample_args(**{key: value}))


def test_hash_strings_are_the_four_registered_ones():
    assert sp.order_hash("run-1") == h("20261120:run-1")
    assert sp.repeat_hash("run-1") == h("20261120:repeat:run-1")
    assert sp.page_order_hash("run-1") == h("20261120:order:run-1")
    assert sp.page_order_hash("run-1:repeat") == h("20261120:order:run-1:repeat")
    assert sp.SEED == "20261120"
