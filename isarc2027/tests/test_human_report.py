"""Loading, summary and LaTeX table of the human ratings; synthetic data only (tmp_path)."""

import copy
import csv
import json
import re
from pathlib import Path

import pytest

from analysis.human import (
    BACKGROUND_QUESTION,
    GRID_DISPLAY_WIDTH_PX,
    NO,
    YES,
    Rating,
    human_summary,
    item_titles,
    load_key,
    load_ratings,
    table_human_md,
)
from analysis.stats import wilson_interval
from study import build_items as bi
from study.sample import Bundle, bundles_to_json, form_versions

REPO = Path(__file__).resolve().parents[1]
TEMPLATE = REPO / "study" / "form" / "build_form.template.js"

_FRAME_CAMERAS = ("chase", "interior_fixed", "exterior_fixed")


def _bundle(run_id: str, verdict: str, replay: int = 11) -> Bundle:
    frames = {(c, t): Path(f"/f/{run_id}/{c}_t{t}.png") for c in _FRAME_CAMERAS for t in (0, 10, 20)}
    return Bundle(run_id, "A", "heldout-01", 7, replay, verdict, frames)


def _sampled() -> list[Bundle]:
    """Two bundles per stratum."""
    return [
        _bundle(f"run-{verdict}-{k}", verdict)
        for verdict in ("fail", "abstain", "pass")
        for k in (1, 2)
    ]


_CENSUS = {
    "per_stratum": {"abstain": 1, "fail": 0, "pass": 3},
    "total": 4,
    "distinct_runs": 3,
    "pool_size": 89,
}
_SKIPPED = {
    ("p1", 11): ("pass", "reference"),
    ("p2", 22): ("pass", "within_sample"),
    ("f1", 11): ("fail", "within_sample"),
}


def _write_key(path: Path, *, used: bool = True, drop_dedupe_key: str | None = None) -> dict:
    """key.json assembled exactly as study.build_items.build() writes it (real helpers)."""
    sampled = _sampled()
    key = bi.assign_item_ids(sampled)
    versions = form_versions(list(key), n_versions=bi.N_VERSIONS, seed=bi.DEFAULT_SEED)
    dedupe = bi.dedupe_meta(
        used=used,
        skipped=_SKIPPED if used else {},
        sampled=sampled,
        census=_CENSUS if used else None,
    )
    if drop_dedupe_key:
        del dedupe[drop_dedupe_key]
    meta = {
        "sample_seed": bi.DEFAULT_SEED,
        "per_stratum": {v: sum(b.verdict == v for b in sampled) for v in bi.VERDICTS},
        "dedupe": dedupe,
    }
    doc = {"meta": meta, "items": json.loads(bundles_to_json(key)), "versions": versions}
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return doc


# What a rater answers on an item depends only on the item, never on its form position, so a
# correct unblinding recovers it whatever the version order is.
def _answers(item_id: str, version: int) -> tuple[int, int, str, str]:
    n = int(item_id[1:])
    return (n % 5 + 1, (n + version) % 5 + 1, YES if n % 2 == 0 else NO, YES if n % 3 else NO)


def _write_csv(path: Path, order: list[str], raters: int, version: int, *, bom: bool = False):
    header = ["Timestamp", "Background: field of work", "Practice: Q1"]
    for k in range(1, len(order) + 1):
        header += list(item_titles(k).values())
    rows = []
    for rater in range(raters):
        row = ["2026/11/20 10:00", "Engineer", "3"]
        for item_id in order:
            a, v, e, c = _answers(item_id, version + rater)
            row += [str(a), str(v), e, c]
        rows.append(row)
    with path.open("w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def test_load_key_reads_the_build_items_format(tmp_path):
    doc = _write_key(tmp_path / "key.json")
    key, versions, meta = load_key(tmp_path / "key.json")
    assert sorted(key) == [f"S0{k}" for k in range(1, 7)]
    assert all(isinstance(b, Bundle) for b in key.values())
    assert key["S01"].frames[("chase", 10)].name == "chase_t10.png"
    assert versions == doc["versions"] and len(versions) == 3
    assert meta["dedupe"]["reference"] == bi.DEDUPE_REFERENCE


def test_load_key_rejects_a_malformed_key(tmp_path):
    p = tmp_path / "key.json"
    p.write_text(json.dumps({"meta": {}, "items": {}}))
    with pytest.raises(ValueError, match="versions"):
        load_key(p)
    doc = _write_key(p)
    doc["versions"][1].pop()
    p.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="version 2"):
        load_key(p)


def test_load_key_needs_exactly_three_versions(tmp_path):
    p = tmp_path / "key.json"
    doc = _write_key(p)
    for versions in (doc["versions"][:2], doc["versions"] + [doc["versions"][0]], []):
        p.write_text(json.dumps({**doc, "versions": versions}))
        with pytest.raises(ValueError, match=f"exactly 3 versions.*{len(versions)}"):
            load_key(p)


def test_load_ratings_unblinds_each_version_in_its_own_order(tmp_path):
    _write_key(tmp_path / "key.json")
    key, versions, _ = load_key(tmp_path / "key.json")
    assert len({tuple(v) for v in versions}) == 3  # three different orders
    paths = []
    for i, order in enumerate(versions, start=1):
        paths.append(tmp_path / f"ratings_v{i}.csv")
        _write_csv(paths[-1], order, raters=2, version=i * 10)
    ratings = load_ratings(paths, versions, key)
    assert len(ratings) == 3 * 2 * 6
    for r in ratings:
        i = int(r.rater[1])  # "v1-01"
        j = int(r.rater[3:])
        assert re.fullmatch(r"v[123]-0[12]", r.rater)
        a, v, e, c = _answers(r.item_id, i * 10 + j - 1)
        assert (r.adherence, r.visibility, r.enough, r.accept) == (a, v, e == YES, c == YES)
        assert r.run_id == key[r.item_id].run_id
    # every (rater, item) pair appears once: the answers landed on distinct items
    assert len({(r.rater, r.item_id) for r in ratings}) == len(ratings)
    # an item sits at different positions in the versions yet its answers follow the item
    positions = {item: [v.index(item) for v in versions] for item in key}
    assert any(len(set(p)) == 3 for p in positions.values())


def test_load_ratings_tolerates_a_bom_and_an_empty_version(tmp_path):
    _write_key(tmp_path / "key.json")
    key, versions, _ = load_key(tmp_path / "key.json")
    paths = [tmp_path / f"ratings_v{i}.csv" for i in (1, 2, 3)]
    _write_csv(paths[0], versions[0], raters=1, version=0, bom=True)
    _write_csv(paths[1], versions[1], raters=0, version=0)  # header only
    _write_csv(paths[2], versions[2], raters=1, version=0, bom=True)
    ratings = load_ratings(paths, versions, key)
    assert {r.rater for r in ratings} == {"v1-01", "v3-01"}
    assert len(ratings) == 12


def test_load_ratings_needs_one_csv_per_version(tmp_path):
    _write_key(tmp_path / "key.json")
    key, versions, _ = load_key(tmp_path / "key.json")
    with pytest.raises(ValueError, match="3 versions"):
        load_ratings([tmp_path / "ratings_v1.csv"], versions, key)


def test_load_ratings_reports_a_bad_answer_with_its_file(tmp_path):
    _write_key(tmp_path / "key.json")
    key, versions, _ = load_key(tmp_path / "key.json")
    paths = [tmp_path / f"ratings_v{i}.csv" for i in (1, 2, 3)]
    for i, p in enumerate(paths, start=1):
        _write_csv(p, versions[i - 1], raters=1, version=i)
    text = paths[1].read_text().replace(YES, "Maybe")
    paths[1].write_text(text)
    with pytest.raises(ValueError, match="ratings_v2.csv"):
        load_ratings(paths, versions, key)


# --- summary: hand-computed case.  Items i1..i6, six raters (v1: 3, v2: 2, v3: 1).
_VERDICTS = {"i1": "pass", "i2": "pass", "i3": "fail", "i4": "fail", "i5": "abstain", "i6": "pass"}
_VOTES = {"i1": 5, "i2": 3, "i3": 1, "i4": 4, "i5": 0, "i6": 2}  # accept votes of 6
_RATERS = ["v1-01", "v1-02", "v1-03", "v2-01", "v2-02", "v3-01"]
_KEY6 = {
    item: Bundle(f"run-{item}", "A", "c", 0, 11, verdict, {}) for item, verdict in _VERDICTS.items()
}


def _ratings(raters=_RATERS) -> list[Rating]:
    return [
        Rating(item, f"run-{item}", rater, 1 + (j + n) % 5, 1 + (j * n) % 5, j % 2 == 0, j < votes)
        for n, (item, votes) in enumerate(_VOTES.items())
        for j, rater in enumerate(_RATERS)
        if rater in raters
    ]


def _meta(used: bool = True) -> dict:
    sampled = [_bundle(f"s{k}", v) for k, v in enumerate(_VERDICTS.values())]
    return {
        "dedupe": bi.dedupe_meta(
            used=used,
            skipped=_SKIPPED if used else {},
            sampled=sampled,
            census=_CENSUS if used else None,
        )
    }


def _responses(n: int) -> dict:
    """An apply_exclusions record with nothing excluded."""
    return {
        "rows": n,
        "test_rows": 0,
        "received": n,
        "excluded": 0,
        "analysed": n,
        "excluded_responses": [],
        "test_responses": [],
        "max_same_scenes_kept": 4,
    }


def _summary(ratings, meta=None, responses=None) -> dict:
    n = len({r.rater for r in ratings})
    return human_summary(
        ratings,
        _KEY6,
        _meta() if meta is None else meta,
        responses=_responses(n) if responses is None else responses,
        background={"question": BACKGROUND_QUESTION, YES: n, NO: 0},
    )


def test_summary_raters_and_minimum():
    s = _summary(_ratings(), _meta())
    assert s["raters"] == {
        "total": 6,
        "per_version": [3, 2, 1],
        "minimum_required": 6,
        "meets_minimum": True,
    }
    five = _summary(_ratings(_RATERS[:5]), _meta())
    assert five["raters"]["total"] == 5
    assert five["raters"]["per_version"] == [3, 2, 0]
    assert five["raters"]["meets_minimum"] is False


def test_summary_items_and_agreement_keys():
    s = _summary(_ratings(), _meta())
    assert s["items"] == {"total": 6, "rated": 6}
    assert set(s["agreement"]) == {"adherence", "visibility", "enough", "accept"}
    unrated = _summary([r for r in _ratings() if r.item_id != "i6"], _meta())
    assert unrated["items"] == {"total": 6, "rated": 5}


def test_summary_v_vs_human_matches_hand_computation():
    v = _summary(_ratings(), _meta())["v_vs_human"]
    # human: i1 A, i2 tie, i3 R, i4 A, i5 R, i6 R.  V: i1 A, i3 R, i4 R, i5 R, i6 A
    assert (v["n_items"], v["n_ties"], v["n_compared"], v["n_agree"]) == (6, 1, 5, 3)
    assert v["agreement_rate"] == pytest.approx(3 / 5)
    assert v["kappa"] == pytest.approx(1 / 6)  # po .6, pe .52
    assert v["abstain_as"] == "reject"
    assert v["strata"]["pass"] == {
        "n": 3,
        "ties": 1,
        "accepted": 1,
        "proportion": 0.5,
        "ci": list(wilson_interval(1, 2)),
        "overturned": 0.5,  # pass: share rejected
    }
    assert v["strata"]["fail"]["accepted"] == 1 and v["strata"]["fail"]["n"] == 2
    assert v["strata"]["abstain"]["proportion"] == 0.0
    # fail and abstain: share accepted
    assert v["strata"]["fail"]["overturned"] == 0.5 and v["strata"]["abstain"]["overturned"] == 0.0


def test_summary_never_emits_the_exclude_variant():
    v = _summary(_ratings(), _meta())["v_vs_human"]
    assert v["abstain_as"] == "reject"
    assert "exclude" not in json.dumps(v)


def test_summary_is_strict_json_with_none_for_undefined():
    s = _summary(_ratings(), _meta())
    json.dumps(s, allow_nan=False)
    assert json.loads(json.dumps(s)) == s
    empty = _summary([], _meta())
    json.dumps(empty, allow_nan=False)
    assert empty["raters"]["total"] == 0 and empty["raters"]["meets_minimum"] is False
    assert empty["items"] == {"total": 6, "rated": 0}
    assert empty["agreement"] == dict.fromkeys(("adherence", "visibility", "enough", "accept"))
    assert empty["v_vs_human"]["agreement_rate"] is None
    assert empty["v_vs_human"]["kappa"] is None
    assert empty["v_vs_human"]["strata"]["pass"]["proportion"] is None


def test_summary_copies_dedupe_meta():
    meta = _meta()
    d = _summary(_ratings(), meta)["dedupe"]
    src = meta["dedupe"]
    for k in (
        "used",
        "threshold",
        "metric",
        "reference",
        "reference_near_in_pool",
        "per_stratum",
        "skipped_when_reached_total",
    ):
        assert d[k] == src[k]
    assert d["reference_near_in_pool"] == _CENSUS
    assert d["skipped_when_reached_total"] == 3
    assert d["per_stratum"]["pass"]["skipped_when_reached_vs_reference"] == 1
    off = _summary(_ratings(), _meta(used=False))["dedupe"]
    assert off["used"] is False and off["reference_near_in_pool"] is None


@pytest.mark.parametrize(
    "meta",
    [
        {},
        {"dedupe": None},
        *[
            {"dedupe": {k: v for k, v in _meta()["dedupe"].items() if k != missing}}
            for missing in (
                "used",
                "threshold",
                "metric",
                "reference",
                "reference_near_in_pool",
                "per_stratum",
                "skipped_when_reached_total",
            )
        ],
    ],
)
def test_summary_fails_loudly_without_dedupe_meta(meta):
    with pytest.raises(ValueError, match="dedupe"):
        _summary(_ratings(), meta)


def test_summary_rejects_rater_ids_without_a_version_prefix():
    bad = [Rating("i1", "run-i1", "r01", 3, 3, True, True)]
    with pytest.raises(ValueError, match="r01"):
        _summary(bad, _meta())


def test_summary_display_constants():
    d = _summary(_ratings(), _meta())["display"]
    assert d["grid_px"] == [1920, 1080] and d["tile_px"] == [640, 360]
    assert (d["grid_cols"], d["grid_rows"]) == (3, 3)
    assert d["form_max_width_px"] == GRID_DISPLAY_WIDTH_PX == 740
    assert d["form_frame_px"] == [247, 139]  # 740 / 3 wide, 16:9
    assert d["v_frames"] == 9 and d["v_frame_px"] == [1280, 720]


def test_form_template_width_matches_the_constant():
    template = TEMPLATE.read_text()
    assert f".setWidth({GRID_DISPLAY_WIDTH_PX})" in template
    assert template.count(".setWidth(") == 1


# --- table
def _table(raters=_RATERS, meta=None) -> str:
    return table_human_md(_summary(_ratings(raters), meta or _meta()))


def test_table_is_markdown_not_latex():
    t = _table()
    assert t.startswith("<!-- Generated by analysis.make_all")
    assert "# Human check of the visual gate V" in t
    for latex in ("\\", "$", "\\begin", "\\label", "\\multicolumn"):
        assert latex not in t, latex
    header, *rest = t.splitlines()
    assert "--" not in header.removeprefix("<!--").removesuffix("-->")  # valid HTML comment
    text_lines = [line for line in rest if not line.startswith("|---")]
    assert not any("--" in line for line in text_lines)  # ranges use an en dash, not TeX's --
    assert "| V verdict | Scenes | Ties | Accepted (95% CI) | Overturned |" in t
    assert "| Krippendorff α | Q1 | Q2 | Q3 | Q4 |" in t
    # every table row has the column count of its header
    for block in t.split("\n\n"):
        rows = [r for r in block.splitlines() if r.startswith("|")]
        if rows:
            assert len({r.count("|") for r in rows}) == 1, block


def test_table_cells_come_from_the_summary():
    t = _table()
    lo, hi = wilson_interval(1, 2)
    cell = f"1/2 ({lo:.2f}–{hi:.2f})"
    assert t.count(cell) == 2  # pass and fail strata
    lo0, hi0 = wilson_interval(0, 1)
    assert f"0/1 ({lo0:.2f}–{hi0:.2f})" in t
    assert "| Agreement, k/n | 3/5 (0.60) |" in t
    assert "| Cohen's κ | 0.17 |" in t  # kappa 1/6


def test_table_overturned_column_reads_the_summary():
    s = _summary(_ratings(), _meta())
    t = table_human_md(s)
    for name in ("pass", "fail", "abstain"):
        st = s["v_vs_human"]["strata"][name]
        row = next(r for r in t.splitlines() if r.startswith(f"| {name.capitalize()} |"))
        expected = "—" if st["overturned"] is None else f"{st['overturned']:.2f}"
        assert row.endswith(f"| {expected} |"), row


def test_table_caption_states_raters_dedupe_and_display():
    t = _table()
    assert "6 responses were received, leaving 6 raters (3/2/1 per form)" in t
    assert "planned" not in t and "fewer than the minimum" not in t
    assert "mean absolute" in t and "cal-05" in t
    assert "skipped when reached in the seeded order" in t
    assert "3×3 grid" in t
    assert "1 near the reference" in t and "2 near a chosen scene" in t
    assert "740" in t and "247×139" in t and "1280×720" in t


def test_table_says_plainly_when_fewer_than_six_completed():
    t = _table(_RATERS[:5])
    assert "leaving 5 raters (3/2/0 per form), fewer than the minimum of 6" in t
    t1 = _table(_RATERS[:1])
    assert "leaving 1 raters (1/0/0 per form), fewer than the minimum of 6" in t1


def test_table_marks_undefined_cells_and_never_prints_nan():
    s = _summary(_ratings(), _meta())
    s = copy.deepcopy(s)
    s["v_vs_human"]["strata"]["abstain"].update(proportion=None, ci=None, accepted=0, ties=1, n=1, overturned=None)
    s["v_vs_human"]["kappa"] = None
    s["agreement"]["accept"] = None
    t = table_human_md(s)
    assert t.count("—") >= 4
    low = t.lower()
    for bad in ("nan", "inf", "none"):
        assert not re.search(rf"(?<![a-z]){bad}(?![a-z])", low), bad
    empty = table_human_md(_summary([], _meta()))
    assert "leaving 0 raters (0/0/0 per form), fewer than the minimum of 6" in empty
    assert empty.count("—") >= 8
    assert not re.search(r"\b(nan|inf|None)\b", empty)


def test_table_without_dedupe_says_so_and_is_deterministic():
    t = _table(meta=_meta(used=False))
    assert "No near-duplicate rule" in t
    assert "near the reference" not in t
    assert _table() == _table()
    s = _summary(_ratings(), _meta())
    assert table_human_md(s) == table_human_md(copy.deepcopy(s))


# --- study record: responses, exclusion rule, collection, answer counts, background
_EXCLUDED = {
    **_responses(6),
    "rows": 9,
    "test_rows": 1,
    "received": 8,
    "excluded": 2,
    "excluded_responses": [
        {"file": "ratings_v1.csv", "timestamp": "t1", "reason": "r", "same_answer_scenes": 29},
        {"file": "ratings_v2.csv", "timestamp": "t2", "reason": "r", "same_answer_scenes": 30},
    ],
    "test_responses": [{"file": "ratings_v1.csv", "timestamp": "t0", "reason": "test response"}],
    "max_same_scenes_kept": 27,
}


def test_summary_carries_the_study_record():
    s = _summary(_ratings(), responses=_EXCLUDED)
    assert s["responses"] == {k: v for k, v in _EXCLUDED.items() if k != "max_same_scenes_kept"}
    assert s["exclusion"]["max_same_scenes_kept"] == 27
    rule = s["exclusion"]["rule"]
    assert (rule["min_same_scenes"], rule["of"], rule["set_after_data_collection"]) == (29, 6, True)
    assert rule["questions"] == ["Q1", "Q2", "Q3", "Q4"] and rule["note"]
    assert s["collection"] == {
        "distribution": "links posted in group chats, one form version per group",
        "closed": "2026-11-03T23:18+11:00",
        "planned_deadline": "2026-11-10",
        "reminder_sent": False,
    }
    assert s["background"] == {"question": BACKGROUND_QUESTION, YES: 6, NO: 0}
    accept_yes = sum(_VOTES.values())
    assert s["answer_counts"]["accept"] == {YES: accept_yes, NO: 36 - accept_yes}
    assert s["answer_counts"]["enough"] == {YES: 18, NO: 18}  # j % 2 == 0
    json.dumps(s, allow_nan=False)


def test_summary_refuses_a_record_that_disagrees_with_the_ratings():
    from analysis.human import HumanDataError

    with pytest.raises(HumanDataError, match="5 analysed"):
        _summary(_ratings(), responses=_responses(5))
    with pytest.raises(HumanDataError, match="background"):
        human_summary(
            _ratings(),
            _KEY6,
            _meta(),
            responses=_responses(6),
            background={"question": BACKGROUND_QUESTION, YES: 4, NO: 1},
        )


def test_table_caption_states_the_exclusions():
    t = table_human_md(_summary(_ratings(), responses=_EXCLUDED))
    assert (
        "8 responses were received; 2 with the same Q1–Q4 answers on at least 29 of 6 scenes "
        "were excluded (rule set after data collection), leaving 6 raters (3/2/1 per form)"
    ) in t


def test_table_explains_an_alpha_undefined_by_identical_answers():
    ratings = [Rating(r.item_id, r.run_id, r.rater, r.adherence, r.visibility, True, r.accept) for r in _ratings()]
    s = _summary(ratings)
    assert s["agreement"]["enough"] is None
    assert s["answer_counts"]["enough"] == {YES: 36, NO: 0}
    t = table_human_md(s)
    assert "Q3 α is undefined: all 36 answers were Yes." in t
    assert "is undefined" not in _table()
