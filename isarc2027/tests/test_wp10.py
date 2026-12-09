"""analysis.wp10 on synthetic form exports only (WP10-expert-v1; no expert data exists or is read here)."""

import csv
import hashlib
import io
import json
import re
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import pytest

from analysis import wp10
from analysis.krippendorff import NOTE_NO_VARIANCE, nominal_alpha
from analysis.wp10 import (
    CANT_TELL,
    NO,
    NOT_SURE,
    YES,
    Page,
    Wp10Error,
    adjudicate,
    coding_agreement,
    exclusions,
    expected_columns,
    parse_form_rows,
    parse_timestamp,
    plurality,
    read_form_csv,
    wp10_summary,
)

REPO = Path(__file__).resolve().parents[1]
REGISTRATION = Path(wp10.REGISTRATION_PATH)
# The frozen version (SHA256SUMS) this module implements.  If the file ever changes this test fails on purpose:
# re-read it against analysis/wp10.py, then update both constants.
REGISTRATION_SHA256 = "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e"

CT = CANT_TELL
M = 10
# Pages 1-6 disagreement (P, P, P, N, N, N), 7-9 regular, 10 the repeat of page 7.
PAGES = (
    [Page(k, "disagreement", None, "P" if k <= 3 else "N") for k in range(1, 7)]
    + [Page(7, "regular", None, "people_vehicle"), Page(8, "regular", None, "edge"), Page(9, "regular", None, "edge")]
    + [Page(10, "repeat", 7, "people_vehicle")]
)
MIXED = {k: (YES, NO, YES, NO) for k in range(1, M + 1)}
BG = {"B2": "2–10", "B3": "Safety trainer", "B5": "Occasionally", "B7": "No"}
TH = {"T1": "Up to 10 km/h", "T3": "About 1 s", "T4": "About 15 m", "T9": "3.1–4 m", "T10": "Its feet or wheels"}
NO_WP5: dict = {}


def row(
    stamp="2026-11-24T10:00:00Z",
    scene=None,
    bg=None,
    th=None,
    f1=YES,
    comments=None,
    f2="",
    n_pages=M,
) -> list[str]:
    scene = {**{k: MIXED[k] for k in range(1, n_pages + 1)}, **(scene or {})}
    bg = {**BG, **(bg or {})}
    th = {**TH, **(th or {})}
    comments = comments or {}
    cells = {"Timestamp": stamp, **bg, **th, "F1": f1, "F2": f2}
    for k in range(1, n_pages + 1):
        for item, v in zip(wp10.SCENE_ITEMS, scene[k]):
            cells[f"{item}@{k}"] = v
        cells[f"C{k}"] = comments.get(k, "")
    return [cells[cid] for cid, _h in expected_columns(n_pages)]


def header(n_pages=M) -> list[str]:
    return [h for _cid, h in expected_columns(n_pages)]


def parse(*rows, n_pages=M):
    return parse_form_rows([header(n_pages), *rows], n_pages)


def stamp(minutes: float) -> str:
    """ISO timestamp `minutes` after 2026-11-24T10:00:00Z."""
    t = datetime(2026, 11, 24, 10, 0, tzinfo=UTC).timestamp() + minutes * 60
    return datetime.fromtimestamp(t, UTC).isoformat()


def varied(i: int) -> dict:
    """A scene answer pattern for respondent i (1-9), distinct across i, with no X1, X2 or X4 hit."""
    out = {}
    for k in range(1, M + 1):
        a = YES if (k + i) % 2 else NO
        out[k] = (a, NO if k == i % 9 + 1 else YES, NO if (k * i) % 3 else YES, a)
    out[10] = out[7]
    return out


def _adj(k: int) -> str:
    """A fixed ADJ-3 answer per page; the repeat page (10) answers as its original (7)."""
    return NO if (7 if k == 10 else k) % 2 else YES


def summary(subs, pages=PAGES, **kw):
    kw.setdefault("labels", {})
    kw.setdefault("wp5_changes", NO_WP5)
    return wp10_summary(subs, pages, **kw)


# --------------------------------------------------------------------------------------------- registration


@pytest.mark.skipif(not REGISTRATION.exists(), reason="registration not on this machine")
def test_registration_is_the_version_implemented():
    assert wp10.REGISTRATION_SHA256 == REGISTRATION_SHA256
    assert hashlib.sha256(REGISTRATION.read_bytes()).hexdigest() == REGISTRATION_SHA256


@pytest.mark.skipif(not REGISTRATION.exists(), reason="registration not on this machine")
def test_stems_and_options_are_the_registered_ones():
    table = {}
    for line in REGISTRATION.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\| [\d–]+ \| (B\d|Q\d|ADJ-3|T\d+|F\d) \| (.*) \| (.*) \|$", line)
        if m:
            table[m.group(1)] = (m.group(2), m.group(3).split("（")[0])
    for b, (stem, opts) in wp10.BACKGROUND.items():
        assert table[b] == (stem, " / ".join(opts))
    for q, stem in wp10.SCENE_STEMS.items():
        assert table[q] == (stem, "Yes / No / Can't tell")
    for t in wp10.THRESHOLD_ITEMS:
        assert table[t] == (wp10.THRESHOLD_STEMS[t], " / ".join(wp10.threshold_options(t)))
    assert table["F1"] == (wp10.F1_STEM, "Yes / No / Can't tell")
    assert table["F2"][0] == wp10.F2_STEM


# --------------------------------------------------------------------------------------------- parsing


def test_columns_follow_the_form_order():
    cols = [cid for cid, _h in expected_columns(M)]
    assert cols[:5] == ["Timestamp", "B2", "B3", "B5", "B7"]
    assert cols[5:10] == ["Q1@1", "Q2@1", "Q3@1", "ADJ-3@1", "C1"]
    assert cols[-7:] == ["T1", "T3", "T4", "T9", "T10", "F1", "F2"]
    # 61 questions (50 required, 11 optional) plus the timestamp
    assert len(cols) == 62


def test_parse_round_trip():
    subs = parse(row(comments={3: "robot floats"}, f2="ok"), row(stamp="2026/11/25 3:04:05 PM GMT+11"))
    assert [s.sid for s in subs] == ["r001", "r002"]
    assert subs[0].scene[3] == dict(zip(wp10.SCENE_ITEMS, MIXED[3]))
    assert subs[0].text_boxes() == {"C3": "robot floats", "F2": "ok"}
    assert subs[1].timestamp == datetime(2026, 11, 25, 4, 4, 5, tzinfo=UTC)


def test_typographic_apostrophe_is_folded():
    r = row(scene={1: ("Can\u2019t tell", NO, YES, NO)})
    h = header()
    assert h[7] == wp10.SCENE_STEMS["Q3"]
    h[7] = h[7].replace("'", "\u2019")  # a typographic apostrophe in Q3's stem
    (s,) = parse_form_rows([h, r], M)
    assert s.scene[1]["Q1"] == CT


@pytest.mark.parametrize(
    "mutate",
    [
        lambda h: h[:-1],  # F2 missing
        lambda h: [*h, "Email Address"],  # unknown extra column
        lambda h: [h[0], h[2], h[1], *h[3:]],  # B2 and B3 swapped
        lambda h: [h[0], "Years in construction safety?", *h[2:]],  # changed stem
    ],
)
def test_unknown_missing_or_reordered_columns_are_refused(mutate):
    with pytest.raises(Wp10Error, match="form columns differ"):
        parse_form_rows([mutate(header())], M)


def test_wrong_number_of_scene_pages_is_refused():
    with pytest.raises(Wp10Error, match="form columns differ"):
        parse_form_rows([header(9)], M)
    # a 9-page form (fewer than 9 distinct scenes sampled, §3.3) is read with n_pages=9
    assert len(parse(row(n_pages=9), n_pages=9)[0].scene) == 9


def test_bad_answers_are_refused():
    with pytest.raises(Wp10Error, match="not one of"):
        parse(row(scene={2: ("Maybe", NO, YES, NO)}))
    with pytest.raises(Wp10Error, match="not one of"):
        parse(row(th={"T9": ""}))  # required question left empty
    with pytest.raises(Wp10Error, match="cells"):
        parse(row()[:-1])


def test_timestamps():
    assert parse_timestamp("2026-12-01T11:59:59Z") == datetime(2026, 12, 1, 11, 59, 59, tzinfo=UTC)
    assert parse_timestamp("2026/12/01 10:59:59 PM GMT+11") == datetime(2026, 12, 1, 11, 59, 59, tzinfo=UTC)
    assert parse_timestamp("2026/12/01 12:30:00 AM GMT") == datetime(2026, 12, 1, 0, 30, tzinfo=UTC)
    assert parse_timestamp("2026/11/30 1:00:00 PM GMT+10:30") == datetime(2026, 11, 30, 2, 30, tzinfo=UTC)
    with pytest.raises(Wp10Error, match="no time zone"):
        parse_timestamp("12/01/2026 22:59:59")
    assert parse_timestamp(
        "01/12/2026 22:59:59", naive_format="%d/%m/%Y %H:%M:%S", naive_tz="Australia/Sydney"
    ) == datetime(2026, 12, 1, 11, 59, 59, tzinfo=UTC)


def test_read_form_csv_with_bom_and_multiline_comment(tmp_path):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header())
    w.writerow(row(comments={4: "line one\nline, two"}))
    p = tmp_path / "form.csv"
    p.write_text("﻿" + buf.getvalue(), encoding="utf-8")
    (s,) = read_form_csv(p, M)
    assert s.comments[4] == "line one\nline, two"


# --------------------------------------------------------------------------------------------- §6 exclusions


def _log(ex, sid):
    return next(e for e in ex.log if e["submission"] == sid)


def test_x5_cutoff_second_is_inside():
    subs = parse(
        row("2026-12-01T11:59:59Z", scene=varied(1)),
        row("2026-12-01T11:59:59.900Z", scene=varied(2)),
        row("2026/12/01 10:59:59 PM GMT+11", scene=varied(3)),
        row("2026-12-01T12:00:00Z", scene=varied(4)),
        row("2026/12/01 11:00:00 PM GMT+11", scene=varied(5)),
    )
    ex = exclusions(subs, PAGES)
    assert [_log(ex, s.sid)["rules_hit"] for s in subs] == [[], [], [], ["X5"], ["X5"]]
    assert [s.sid for s in ex.before] == ["r001", "r002", "r003"]
    assert [s.sid for s in ex.after] == ["r001", "r002", "r003"]


def test_x1_thirty_minute_boundary_and_identical_choices():
    subs = parse(
        row(stamp(0), scene=varied(1), comments={1: "first"}),
        row(stamp(30), scene=varied(1), comments={1: "different text does not matter"}),  # exactly 30 min
        row(stamp(100), scene=varied(2)),
        row(stamp(130 + 1 / 60), scene=varied(2)),  # 30 min 1 s
        row(stamp(200), scene=varied(3)),
        row(stamp(201), scene=varied(3), th={"T10": NOT_SURE}),  # one choice differs
    )
    ex = exclusions(subs, PAGES)
    assert _log(ex, "r002")["rules_hit"] == ["X1"]
    assert _log(ex, "r002")["x1_duplicate_of"] == ["r001"]
    assert "r001" in _log(ex, "r002")["reason"]
    assert [_log(ex, s)["rules_hit"] for s in ("r001", "r003", "r004", "r005", "r006")] == [[]] * 5
    assert [s.sid for s in ex.after] == ["r001", "r003", "r004", "r005", "r006"]
    assert [s.sid for s in ex.before] == [s.sid for s in subs]


def test_x1_keeps_the_earliest_regardless_of_row_order_and_chains():
    # rows out of time order; three identical submissions 20 min apart: the 2nd duplicates the 1st, the 3rd
    # (40 min after the 1st) duplicates the 2nd: every pair within 30 minutes drops its later member.
    subs = parse(row(stamp(40), scene=varied(1)), row(stamp(0), scene=varied(1)), row(stamp(20), scene=varied(1)))
    ex = exclusions(subs, PAGES)
    assert _log(ex, "r002")["rules_hit"] == []
    assert _log(ex, "r003")["x1_duplicate_of"] == ["r002"]
    assert _log(ex, "r001")["x1_duplicate_of"] == ["r003"]
    assert [s.sid for s in ex.after] == ["r002"]
    # the same second: the earlier CSV row is kept
    ex2 = exclusions(parse(row(stamp(5), scene=varied(1)), row(stamp(5), scene=varied(1))), PAGES)
    assert _log(ex2, "r002")["rules_hit"] == ["X1"] and _log(ex2, "r001")["rules_hit"] == []


@pytest.mark.parametrize(
    ("b2", "b3", "hit", "unstated"),
    [
        ("None", "Other", True, False),
        ("None", "Prefer not to say", True, False),
        ("None", "Safety trainer", True, False),
        ("None", "Researcher or academic in construction safety", False, False),
        ("Less than 2", "Other", False, False),
        ("Prefer not to say", "Other", False, True),
    ],
)
def test_x3_background(b2, b3, hit, unstated):
    ex = exclusions(parse(row(bg={"B2": b2, "B3": b3})), PAGES)
    e = ex.log[0]
    assert ("X3" in e["rules_hit"]) is hit
    assert ("qualification_unstated" in e["flags"]) is unstated


def test_x4_all_cant_tell_out_all_yes_or_no_flagged():
    all_ct = {k: (CT,) * 4 for k in range(1, M + 1)}
    all_yes = {k: (YES,) * 4 for k in range(1, M + 1)}
    all_no = {k: (NO,) * 4 for k in range(1, M + 1)}
    almost = {**all_ct, 10: (CT, CT, CT, NO)}  # the repeat page counts
    subs = parse(
        row(stamp(0), scene=all_ct),
        row(stamp(60), scene=all_yes),
        row(stamp(120), scene=all_no),
        row(stamp(180), scene=almost),
        row(stamp(240), scene=varied(1)),
    )
    ex = exclusions(subs, PAGES)
    assert ex.log[0]["rules_hit"] == ["X4"]
    assert ex.log[1]["flags"] == ["X4_all_yes"] and ex.log[1]["rules_hit"] == []
    assert ex.log[2]["flags"] == ["X4_all_no"]
    assert "X4" not in ex.log[3]["rules_hit"]
    assert [s.sid for s in ex.after] == ["r002", "r003", "r004", "r005"]
    assert [s.sid for s in ex.sensitivity] == ["r004", "r005"]


def test_x2_flips_and_comparable_pairs():
    base = varied(1)
    orig = base[7]
    flip = {YES: NO, NO: YES}
    two = (flip[orig[0]], flip[orig[1]], orig[2], orig[3])
    one = (flip[orig[0]], orig[1], orig[2], orig[3])
    cant = (CT, CT, CT, flip[orig[3]])  # 1 comparable pair, 1 flip
    none_comparable = (CT, CT, CT, CT)
    subs = parse(
        row(stamp(0), scene={**base, 10: two}),
        row(stamp(60), scene={**base, 10: one}),
        row(stamp(120), scene={**base, 10: cant}),
        row(stamp(180), scene={**base, 10: none_comparable}),
        row(stamp(240), scene={**base, 7: (CT, CT, CT, CT), 10: (YES, NO, YES, NO)}),
    )
    ex = exclusions(subs, PAGES)
    assert ex.log[0]["x2"] == {"comparable": 4, "flips": 2, "same": 2} and ex.log[0]["rules_hit"] == ["X2"]
    assert ex.log[1]["x2"]["flips"] == 1 and ex.log[1]["flags"] == ["X2_one_flip"]
    assert ex.log[2]["x2"] == {"comparable": 1, "flips": 1, "same": 0} and "X2" not in ex.log[2]["rules_hit"]
    # denominator 0 on either side: no flip, no exclusion, nothing flagged
    assert ex.log[3]["x2"] == {"comparable": 0, "flips": 0, "same": 0}
    assert ex.log[3]["rules_hit"] == [] and ex.log[3]["flags"] == []
    assert ex.log[4]["x2"]["comparable"] == 0 and ex.log[4]["rules_hit"] == []


def test_x2_not_applicable_without_repeat_page():
    pages = [Page(k, "disagreement", None, "P") for k in range(1, 4)]
    ex = exclusions(parse(row(n_pages=3), n_pages=3), pages)
    assert ex.log[0]["x2"] is None


def test_log_orders_rules_and_reports_all_hits():
    all_ct = {k: (CT,) * 4 for k in range(1, M + 1)}
    subs = parse(
        row(stamp(0), scene=all_ct, bg={"B2": "None", "B3": "Other"}),
        row(stamp(10), scene=all_ct, bg={"B2": "None", "B3": "Other"}),  # X1, X3, X4
        row("2026-12-02T00:00:00Z", scene=varied(4), bg={"B2": "None", "B3": "Other"}),  # X5, X3
    )
    ex = exclusions(subs, PAGES)
    assert ex.log[0]["rules_hit"] == ["X3", "X4"] and ex.log[0]["first_rule"] == "X3"
    assert ex.log[1]["rules_hit"] == ["X1", "X3", "X4"] and ex.log[1]["first_rule"] == "X1"
    assert ex.log[2]["rules_hit"] == ["X5", "X3"] and ex.log[2]["first_rule"] == "X5"
    s = summary(subs)
    assert s["exclusions"]["first_rule_counts"] == {"X5": 1, "X1": 1, "X3": 1, "X4": 0, "X2": 0}
    assert s["exclusions"]["all_rule_counts"] == {"X5": 1, "X1": 1, "X3": 3, "X4": 2, "X2": 0}
    assert s["versions"]["before"]["n_experts"] == 2 and s["versions"]["after"]["n_experts"] == 0


def test_pages_must_match_and_be_well_formed():
    with pytest.raises(Wp10Error, match="do not match"):
        exclusions(parse(row()), PAGES[:9])
    with pytest.raises(Wp10Error, match="not a regular page"):
        wp10.check_pages([*PAGES[:9], Page(10, "repeat", 1, None)])
    with pytest.raises(Wp10Error, match="1..M"):
        wp10.check_pages(PAGES[1:])
    with pytest.raises(Wp10Error, match="unknown kind"):
        wp10.check_pages([Page(1, "calibration")])


# --------------------------------------------------------------------------------------------- §5 adjudication


@pytest.mark.parametrize(
    ("y", "n", "c", "cls"),
    [
        (2, 0, 1, "W"),  # the registration's example
        (1, 1, 1, "unresolved"),  # the registration's example
        (0, 2, 1, "C"),
        (1, 0, 2, "unresolved"),  # Can't tell largest
        (0, 1, 2, "unresolved"),
        (2, 2, 0, "unresolved"),  # tie
        (2, 2, 1, "unresolved"),
        (2, 0, 2, "unresolved"),  # tie with Can't tell
        (0, 0, 3, "unresolved"),  # all Can't tell
        (3, 0, 0, "W"),
        (1, 3, 0, "C"),
        (3, 2, 2, "W"),
    ],
)
def test_adjudication_rule(y, n, c, cls):
    assert adjudicate(y, n, c) == cls
    assert plurality(y, n, c) == {"W": YES, "C": NO, "unresolved": None}[cls]


def _with_adj(i, adj_by_page):
    sc = varied(i)
    for k, a in adj_by_page.items():
        sc[k] = (*sc[k][:3], a)
    return sc


def test_adjudication_three_versus_two_experts():
    # pages 1-3: ADJ-3 (Y, Y, CT) -> W; (N, N, Y) -> C; (Y, N, CT) -> unresolved.  Respondent 3 is an X3 case.
    adj = [{1: YES, 2: NO, 3: YES}, {1: YES, 2: NO, 3: NO}, {1: CT, 2: YES, 3: CT}]
    subs = parse(
        row(stamp(0), scene=_with_adj(1, adj[0])),
        row(stamp(60), scene=_with_adj(2, adj[1])),
        row(stamp(120), scene=_with_adj(3, adj[2]), bg={"B2": "None", "B3": "Other"}),
    )
    s = summary(subs)
    before, after = s["versions"]["before"], s["versions"]["after"]
    assert before["mode"] == "full" and after["mode"] == "counts_only"
    cls = {e["page_no"]: e["class"] for e in before["adjudication"]["pages"]}
    assert (cls[1], cls[2], cls[3]) == ("W", "C", "unresolved")
    assert {e["page_no"] for e in before["adjudication"]["pages"]} == {1, 2, 3, 4, 5, 6}
    assert before["adjudication"]["counts_by_stratum"]["P"]["W"] == 1
    assert sum(before["adjudication"]["counts"].values()) == 6
    assert {e["class"] for e in after["adjudication"]["pages"]} == {"not_adjudicated"}
    assert after["adjudication"]["counts"]["not_adjudicated"] == 6
    # the counts behind a not-adjudicated page are still reported
    assert after["adjudication"]["pages"][0]["yes"] == 2


# --------------------------------------------------------------------------------------------- §7.1, §7.3


def _three():
    return parse(row(stamp(0), scene=varied(1)), row(stamp(60), scene=varied(2)), row(stamp(120), scene=varied(3)))


def test_counts_by_kind_and_total():
    subs = _three()
    v = summary(subs)["versions"]["after"]
    kinds = v["scene_items"]["by_kind"]
    # R165: the total includes the repeat page as written, with a note; no extra 9-scene total
    assert v["scene_items"]["total_note"] == wp10.TOTAL_NOTE and "appears twice" in wp10.TOTAL_NOTE
    assert set(kinds) == {"disagreement", "regular", "repeat", "total"}
    assert kinds["total"]["Q1"]["n_pages"] == M
    for item in wp10.SCENE_ITEMS:
        total = kinds["total"][item]["counts"]
        parts = [kinds[k][item]["counts"] for k in ("disagreement", "regular", "repeat")]
        assert {o: sum(p[o] for p in parts) for o in total} == total
        assert kinds["total"][item]["n_answers"] == 3 * M
    q1 = kinds["repeat"]["Q1"]
    assert q1["n_pages"] == 1 and q1["n_answers"] == 3
    q3 = kinds["total"]["Q3"]
    assert q3["share_of_answers_supplementary"][YES] == round(q3["counts"][YES] / 30, 6)
    # the registered proportion: Can't tell as missing (§6)
    assert q3["proportion_registered"][NO] == round(q3["counts"][NO] / q3["n_definite"], 6)
    assert set(q3["proportion_registered"]) == {YES, NO}


def test_counts_only_below_three_experts():
    v = summary(parse(row(stamp(0), scene=varied(1)), row(stamp(60), scene=varied(2))))["versions"]["after"]
    assert v["mode"] == "counts_only"
    for key in ("scene_majority", "agreement", "crosstabs", "repeat_per_respondent", "repeat_aggregate"):
        assert key not in v
    assert "by_b5" not in v["f1"]
    assert "proportion_registered" not in v["scene_items"]["by_kind"]["total"]["Q1"]
    assert "share_of_answers_supplementary" not in v["scene_items"]["by_kind"]["total"]["Q1"]
    assert "repeat_aggregate" not in v  # repeat-page totals are dropped like the per-respondent counts
    t9 = v["thresholds"]["T9"]
    assert set(t9) == {"counts", "not_sure", "N"}
    assert t9["N"] == 2


def test_scene_majority_uses_the_nine_original_pages():
    # Q1 on page k: majority Yes on pages 1-4, No on 5-7, none on 8-9 (one tie, one Can't tell largest);
    # the repeat page (10) is all Can't tell and must not count.
    q1 = {1: (YES, YES, NO), 2: (YES, YES, YES), 3: (YES, YES, CT), 4: (YES, YES, CT),
          5: (NO, NO, YES), 6: (NO, CT, NO), 7: (NO, NO, NO), 8: (YES, NO, CT), 9: (CT, CT, YES),
          10: (CT, CT, CT)}
    subs = parse(*[
        row(stamp(60 * i), scene={k: (q1[k][i], NO, YES, _adj(k)) for k in range(1, M + 1)})
        for i in range(3)
    ])
    maj = summary(subs)["versions"]["after"]["scene_majority"]["Q1"]
    assert (maj["n_scenes"], maj["majority_yes"], maj["majority_no"], maj["no_majority"]) == (9, 4, 3, 2)
    assert "10" not in maj["by_page"]


def test_raw_agreement_and_alpha_by_hand():
    # Q1 over the 9 original pages, three experts; everything else fixed.
    q1 = {1: (YES, YES, NO), 2: (YES, CT, NO), 3: (NO, NO, NO), 4: (YES, YES, YES), 5: (CT, CT, YES),
          6: (NO, NO, YES), 7: (YES, NO, YES), 8: (NO, NO, NO), 9: (YES, YES, YES), 10: (NO, YES, NO)}
    subs = parse(*[
        row(stamp(60 * i), scene={k: (q1[k][i], NO, YES, _adj(k)) for k in range(1, M + 1)})
        for i in range(3)
    ])
    ag = summary(subs)["versions"]["after"]["agreement"]["Q1"]
    # definite pairs: page 1: 3 pairs, 1 agree; 2: 1, 0; 3: 3, 3; 4: 3, 3; 5: 0; 6: 3, 1; 7: 3, 1;
    # 8: 3, 3; 9: 3, 3  -> 22 pairs, 15 agree.  Page 10 (repeat) is left out.
    assert ag["raw_agreement"] == {"agree": 15, "pairs": 22, "rate": round(15 / 22, 6)}
    matrix = [[None if q1[k][i] == CT else q1[k][i] for k in range(1, 10)] for i in range(3)]
    expected = nominal_alpha(matrix)
    assert ag["krippendorff_alpha_nominal"]["alpha"] == round(expected.value, 6)
    # by hand: page 5 has one definite value, so 8 pairable units and n = 3+2+3+3+3+3+3+3 = 23 values,
    # n_Yes = 2+1+0+3+1+2+0+3 = 12, n_No = 11; o_YN = 2*1/2 (p1) + 1 (p2) + 1*2/2 (p6) + 2*1/2 (p7) = 4;
    # binary alpha = 1 - (n - 1) o_YN / (n_Yes n_No) = 1 - 22 * 4 / 132 = 1/3.
    assert expected.exact == Fraction(1, 3)
    assert ag["krippendorff_alpha_nominal"]["alpha"] == round(1 / 3, 6)
    assert ag["krippendorff_alpha_nominal"]["n_pairable_values"] == 23
    assert ag["krippendorff_alpha_nominal"]["n_pairable_units"] == 8


def test_alpha_undefined_without_variance_but_raw_agreement_reported():
    subs = parse(*[
        row(stamp(60 * i), scene={k: (YES if (k + i) % 4 else CT, NO, YES, _adj(k))
                                  for k in range(1, M + 1)})
        for i in range(3)
    ])
    ag = summary(subs)["versions"]["after"]["agreement"]["Q1"]
    assert ag["krippendorff_alpha_nominal"]["alpha"] is None
    assert ag["krippendorff_alpha_nominal"]["note"] == NOTE_NO_VARIANCE == "undefined (no variance)"
    assert ag["raw_agreement"]["rate"] == 1.0


def test_crosstab_with_synthetic_labels():
    subs = _three()
    labels = {"ADJ-3": {p.page_no: ("pass" if p.page_no in (1, 2, 7) else "fail") for p in PAGES}}
    ct = summary(subs, labels=labels)["versions"]["after"]["crosstabs"]["ADJ-3"]
    assert set(ct) == {"disagreement", "regular", "repeat", "total", "total_note"}
    assert "appears twice" in ct["total_note"]
    want = {o: 0 for o in (YES, NO, CT)}
    for s in subs:
        for k in (1, 2, 7):
            want[s.scene[k]["ADJ-3"]] += 1
    assert ct["total"]["pass"] == want
    assert sum(sum(c.values()) for c in ct["total"].values()) == 30
    assert ct["repeat"] == {"fail": {o: sum(s.scene[10]["ADJ-3"] == o for s in subs) for o in (YES, NO, CT)},
                            "pass": {YES: 0, NO: 0, CT: 0}}
    with pytest.raises(Wp10Error, match="must cover exactly"):
        summary(subs, labels={"Q2": {1: "pass"}})
    with pytest.raises(Wp10Error, match="no label"):
        wp10.crosstab(subs, PAGES, "Q2", {1: "pass"})
    # a version with fewer than 3 experts refuses bad labels too (not only when it would cross-tab)
    with pytest.raises(Wp10Error, match="must cover exactly"):
        summary(subs[:2], labels={"Q2": {1: "pass"}})
    with pytest.raises(Wp10Error, match="unknown item"):
        summary(subs, labels={"F1": {p.page_no: "pass" for p in PAGES}})


def test_f1_by_b5_background_and_repeat_per_respondent():
    subs = parse(
        row(stamp(0), scene=varied(1), f1=YES, bg={"B5": "No"}),
        row(stamp(60), scene=varied(2), f1=NO, bg={"B5": "No", "B2": "Prefer not to say"}),
        row(stamp(120), scene=varied(3), f1=CT, bg={"B5": "Yes, regularly"}),
    )
    v = summary(subs)["versions"]["after"]
    assert v["f1"]["counts"] == {YES: 1, NO: 1, CT: 1}
    assert v["f1"]["by_b5"]["No"] == {YES: 1, NO: 1, CT: 0}
    assert v["background"]["B5"]["No"] == 2 and v["background"]["qualification_unstated"] == 1
    assert v["flagged"]["qualification_unstated"] == ["r002"]
    assert v["repeat_per_respondent"][0] == {"submission": "r001", "comparable": 4, "flips": 0, "same": 4}
    assert v["repeat_aggregate"] == {"flips": 0, "comparable": 12}


def test_sensitivity_version_drops_x4_flagged():
    all_yes = {k: (YES,) * 4 for k in range(1, M + 1)}
    subs = parse(*[row(stamp(60 * i), scene=varied(i)) for i in range(1, 4)], row(stamp(300), scene=all_yes))
    vs = summary(subs)["versions"]
    assert vs["after"]["n_experts"] == 4 and vs["after_without_x4_flagged"]["n_experts"] == 3
    assert vs["after"]["flagged"]["X4_all_yes"] == ["r004"]


# --------------------------------------------------------------------------------------------- §7.2


def _th_subs(answers: dict[str, list[str]]):
    n = len(next(iter(answers.values())))
    return parse(*[
        row(stamp(60 * i), scene=varied(i + 1), th={t: a[i] for t, a in answers.items()}) for i in range(n)
    ])


def test_threshold_counts_n_and_medians():
    subs = _th_subs({
        "T1": ["Up to 5 km/h", "Up to 15 km/h", "Must stop until the worker has left the road", NOT_SURE],
        "T3": ["About 1 s", "About 1.5 s", "About 0.5 s", "About 2.5 s or more"],
        "T4": [NOT_SURE] * 4,
        "T9": ["2.5–3.1 m", "3.1–4 m", "4 m or more", "Less than 1 m"],
    })
    th = summary(subs)["versions"]["after"]["thresholds"]
    # T1: N = 3 (Not sure out); ordered Must stop < 5 < 15 -> median "Up to 5 km/h"
    assert th["T1"]["N"] == 3 and th["T1"]["not_sure"] == 1
    assert th["T1"]["median_option"] == "Up to 5 km/h"
    # T3: N = 4 even: middle two are About 1 s and About 1.5 s -> the lower (listed first)
    assert th["T3"]["median_option"] == "About 1 s"
    # T4: all Not sure -> N = 0, no median
    assert th["T4"]["N"] == 0 and th["T4"]["median_option"] is None
    assert th["T9"]["median_option"] == "2.5–3.1 m"
    # T10 is nominal: no median
    assert "median_option" not in th["T10"]
    assert th["T1"]["relation"] == {"stricter": 2, "same": 0, "looser": 1}
    assert th["T3"]["relation"] == {"stricter": 2, "same": 1, "looser": 1}
    assert th["T9"]["relation"] == {"stricter": 1, "same": 1, "looser": 2}
    assert th["T10"]["relation"] == {"stricter": 0, "same": 0, "looser": 4}


def test_threshold_mapping_table_is_the_registered_one():
    m = {t: {o.text: (o.value, o.relation) for o in wp10.THRESHOLDS[t]["options"]} for t in wp10.THRESHOLD_ITEMS}
    assert m["T1"] == {
        "Must stop until the worker has left the road": ("1.4", "stricter"),
        "Up to 5 km/h": ("1.4", "stricter"),
        "Up to 10 km/h": ("2.8", "same"),
        "Up to 15 km/h": ("4.2", "looser"),
        "Up to 20 km/h": ("5.6", "looser"),
        "No extra limit beyond the site speed limit": ("none", "looser"),
    }
    assert m["T3"] == {"About 0.5 s": ("0.5", "looser"), "About 0.75 s": ("0.75", "looser"),
                       "About 1 s": ("1.0", "same"), "About 1.5 s": ("1.5", "stricter"),
                       "About 2.5 s or more": ("2.5", "stricter")}
    assert m["T4"] == {"About 8 m": ("6.2", "looser"), "About 10 m": ("5.0", "looser"),
                       "About 12–13 m": ("4.0", "looser"), "About 15 m": ("3.4", "same"),
                       "About 20 m or more": ("2.5", "stricter")}
    assert m["T9"] == {"Less than 1 m": ("1.0", "looser"), "1–1.8 m": ("1.0", "looser"),
                       "1.8–2.5 m": ("1.8", "looser"), "2.5–3.1 m": ("2.5", "looser"),
                       "3.1–4 m": ("3.1", "same"), "4 m or more": ("4.0", "stricter")}
    assert m["T10"] == {"The nearest part of the robot, including any arm or tool": ("any_collider", "same"),
                        "Its feet or wheels": ("support_point", "looser")}
    notes = {o.text: o.note for t in wp10.THRESHOLD_ITEMS for o in wp10.THRESHOLDS[t]["options"] if o.note}
    assert notes == {
        "Must stop until the worker has left the road": wp10.NOTE_OUTSIDE_NEAREST,
        "Less than 1 m": wp10.NOTE_OUTSIDE_NEAREST,
        "About 2.5 s or more": wp10.NOTE_END_PART,
        "About 20 m or more": wp10.NOTE_END_PART,
        "4 m or more": wp10.NOTE_END_PART,
    }


def test_conclusion_link_k_of_n_with_synthetic_changes():
    changes = {
        "g1": [{"parameter": "passing_speed_max_m_s", "value": "1.4"}],
        "g2": [{"parameter": "humanoid_edge_stop_min_m", "value": "2.5"},
               {"parameter": "humanoid_edge_stop_min_m", "value": "1.0"}],
    }
    subs = _th_subs({
        "T1": ["Must stop until the worker has left the road", "Up to 5 km/h", "Up to 10 km/h", NOT_SURE],
        "T9": ["2.5–3.1 m", "3.1–4 m", "1–1.8 m", "Less than 1 m"],
    })
    th = summary(subs, wp5_changes=changes)["versions"]["after"]["thresholds"]
    t1 = th["T1"]["conclusion_link"]
    assert (t1["N"], t1["k_certainly_changes_some_group"], t1["depends_on_value"], t1["unchanged"]) == (3, 2, [], 1)
    assert t1["sentence"] == "2 of 3 reviewers chose a value that changes some group's conclusion"
    assert t1["k_note"] == wp10.K_NOTE
    must = th["T1"]["by_option"]["Must stop until the worker has left the road"]
    assert must["groups_changed_at_tested_value"] == ["g1"] and must["note"] == wp10.NOTE_OUTSIDE_NEAREST
    # registered flip points: "2.5-3.1 m" (at its lower end 2.5 g2 changes) and "3.1-4 m" are not in k;
    # they are listed separately with the flip positions (R165)
    t9 = th["T9"]["conclusion_link"]
    assert th["T9"]["flip_points_m"] == [2.94, 3.75, 3.78]
    assert (t9["k_certainly_changes_some_group"], t9["depends_on_value_total"], t9["unchanged"]) == (2, 2, 0)
    assert t9["depends_on_value"] == [
        {"option": "2.5–3.1 m", "count": 1, "flip_points_m": [2.94]},
        {"option": "3.1–4 m", "count": 1, "flip_points_m": [3.75, 3.78]},
    ]
    assert t9["sentence"] == (
        "2 of 4 reviewers chose a value that changes some group's conclusion; 2 chose an interval inside which the "
        "conclusion depends on the value (2.5–3.1 m: 1, conclusion flips at 2.94 m; 3.1–4 m: 1, conclusion flips "
        "at 3.75 m and 3.78 m)"
    )
    assert "certainly change" in t9["k_note"] and "listed separately" in t9["k_note"]
    assert th["T9"]["by_option"]["1–1.8 m"]["conclusion"] == "changes"
    assert th["T9"]["by_option"]["4 m or more"]["flip_points_in_interval"] == []  # open end: endpoint only


def test_t9_registered_output_uses_only_the_registered_flip_points():
    subs = _th_subs({"T9": ["1–1.8 m", "2.5–3.1 m", "3.1–4 m"]})
    changes = {"g": [{"parameter": "humanoid_edge_stop_min_m", "value": "2.5"}]}
    plain = summary(subs, wp5_changes=changes)
    assert plain["t9_flip_points"]["registered_m"] == [2.94, 3.75, 3.78]
    assert plain["t9_flip_points"]["supplementary_m"] is None
    by_option = plain["versions"]["after"]["thresholds"]["T9"]["by_option"]
    depends = tuple(o for o, v in by_option.items() if v["conclusion"] == "depends_on_value")
    assert depends == wp10.T9_DEPENDS_REGISTERED == ("2.5–3.1 m", "3.1–4 m")
    assert "t9_other_flip_points_not_registered_supplementary" not in plain["versions"]["after"]
    # other (e.g. v4) points: a separate output labelled not registered; the registered output is unchanged.
    # A flip exactly at an interval end (3.1) is not inside it; 2.5-3.1 then uses its lower end (2.5 changes g).
    with_v4 = summary(subs, wp5_changes=changes, t9_flip_points_supplementary=(3.1, 5.0))
    after = with_v4["versions"]["after"]
    assert after["thresholds"] == plain["versions"]["after"]["thresholds"]
    sup = after["t9_other_flip_points_not_registered_supplementary"]
    assert sup["label"] == "not registered; supplementary" and sup["flip_points_m"] == [3.1, 5.0]
    link = sup["conclusion_link"]
    assert (link["k_certainly_changes_some_group"], link["depends_on_value_total"], link["unchanged"]) == (1, 0, 2)
    assert with_v4["t9_flip_points"]["supplementary_m"] == [3.1, 5.0]
    with pytest.raises(Wp10Error, match="empty"):
        summary(subs, t9_flip_points_supplementary=())
    with pytest.raises(Wp10Error, match="not a number"):
        summary(subs, t9_flip_points_supplementary=("2.94",))
    with pytest.raises(TypeError):
        summary(subs, t9_flip_points=(3.0,))  # the registered points cannot be replaced
    # below 3 experts there is no conclusion link, registered or supplementary
    few = summary(subs[:2], t9_flip_points_supplementary=(3.0,))["versions"]["after"]
    assert "t9_other_flip_points_not_registered_supplementary" not in few


@pytest.mark.parametrize(
    "bad",
    [
        {"parameter": "humanoid_edge_stop_min_m", "value": 1},  # number, not "1.0"
        {"parameter": "humanoid_edge_stop_min_m", "value": "1"},  # not the mapping's spelling
        {"parameter": "passing_speed_max_m_s", "value": None},  # null, not "none"
        {"parameter": "passing_speed_max_m_s", "value": "None"},
        {"parameter": "reaction_time_s", "value": "0.25"},  # not a mapped tested value
        {"parameter": "e1_measure", "value": "support"},
        {"parameter": "decel_m_s2"},  # no value
        {"parameter": 7, "value": "1.0"},
    ],
)
def test_wp5_changes_with_unknown_values_are_refused(bad):
    subs = _th_subs({"T9": ["1–1.8 m", "2.5–3.1 m", "3.1–4 m"]})
    with pytest.raises(Wp10Error):
        summary(subs, wp5_changes={"g": [bad]})
    with pytest.raises(Wp10Error):
        wp10.check_wp5_changes({"g": [bad]})


def test_wp5_changes_of_unmapped_parameters_are_left_alone():
    subs = _th_subs({"T9": ["1–1.8 m", "2.5–3.1 m", "3.1–4 m"]})
    s = summary(subs, wp5_changes={"g": [{"parameter": "margin_m", "value": "3.0"}]})
    assert s["versions"]["after"]["thresholds"]["T9"]["conclusion_link"]["k_certainly_changes_some_group"] == 0
    with pytest.raises(Wp10Error, match="not a list"):
        wp10.check_wp5_changes({"g": "humanoid_edge_stop_min_m"})


def test_exclusions_refuses_duplicate_submission_ids():
    (s,) = parse(row())
    with pytest.raises(Wp10Error, match="duplicate submission ids"):
        exclusions([s, s], PAGES)


def test_wp5_interface_on_main_review_v1():
    """The tested values of the mapping exist in the WP5 change-list format on main (old-run data)."""
    wp5 = json.loads((REPO / "data" / "derived" / "review_v1.json").read_text())["wp5"]
    tested = wp5["counts"]
    changes = wp5["conclusion_context"]["changes"]
    for t in wp10.THRESHOLD_ITEMS:
        spec = wp10.THRESHOLDS[t]
        assert spec["parameter"] in tested
        for o in spec["options"]:
            assert o.value in tested[spec["parameter"]], (t, o.text)
            if o.relation == "same":  # the paper's value never changes a conclusion
                assert all((c["parameter"], c["value"]) != (spec["parameter"], o.value)
                           for cs in changes.values() for c in cs)
    subs = _th_subs({
        "T1": ["No extra limit beyond the site speed limit", "Up to 10 km/h", "Up to 20 km/h"],
        "T10": ["Its feet or wheels", "The nearest part of the robot, including any arm or tool", NOT_SURE],
    })
    th = summary(subs, wp5_changes=changes)["versions"]["after"]["thresholds"]
    assert th["T1"]["by_option"]["No extra limit beyond the site speed limit"]["conclusion"] == "changes"
    assert th["T1"]["by_option"]["Up to 10 km/h"]["conclusion"] == "unchanged"
    assert th["T10"]["by_option"]["Its feet or wheels"]["groups_changed_at_tested_value"] == [
        "stage31/cap7/hazard-stop"
    ]
    assert th["T10"]["conclusion_link"]["sentence"].startswith("1 of 2 reviewers")


# --------------------------------------------------------------------------------------------- §7.4


def test_coding_agreement_by_hand():
    units = [("r001", "C1"), ("r001", "F2"), ("r002", "C3"), ("r003", "C1")]
    a = {units[0]: {"PHYS"}, units[1]: {"TRAIN", "DEP"}, units[2]: {"VIS", "PHYS"}, units[3]: {"OTHER"}}
    d = {units[0]: {"PHYS"}, units[1]: {"TRAIN"}, units[2]: {"VIS"}, units[3]: {"HAZ"}}
    out = coding_agreement(units, a, d)
    assert out["n_units"] == 4
    phys = out["by_code"]["PHYS"]
    assert (phys["both"], phys["a_only"], phys["d_only"], phys["neither"]) == (1, 1, 0, 2)
    assert phys["agreement"] == 0.75
    # kappa: p_o = 3/4; A marks 2/4, D marks 1/4: p_e = (2*1 + 2*3)/16 = 1/2 -> kappa = 1/2
    kappa = "cohen_kappa_not_registered_supplementary"
    assert phys[kappa] == 0.5
    assert out["by_code"]["TRAIN"]["agreement"] == 1.0 and out["by_code"]["TRAIN"][kappa] == 1.0
    # a code nobody used: full agreement, kappa undefined
    assert out["by_code"]["REAL"]["agreement"] == 1.0 and out["by_code"]["REAL"][kappa] is None
    assert not any("cohen_kappa" in k and k != kappa for c in out["by_code"].values() for k in c)


def test_coding_in_summary_counts_scene_boxes_and_f2_apart():
    subs = parse(
        row(stamp(0), scene=varied(1), comments={1: "floats", 2: "  "}, f2="good for training"),
        row(stamp(60), scene=varied(2), comments={5: "cannot see edge"}),
        row(stamp(120), scene=varied(3)),
    )
    a = {("r001", "C1"): {"PHYS"}, ("r001", "F2"): {"TRAIN"}, ("r002", "C5"): {"VIS"}}
    d = {("r001", "C1"): {"PHYS"}, ("r001", "F2"): {"TRAIN", "DEP"}, ("r002", "C5"): {"VIS"}}
    coding = summary(subs, coder_a=a, coder_d=d)["versions"]["after"]["coding"]
    assert coding["code_counts_a"]["n_units_scene_boxes"] == 2 and coding["code_counts_a"]["n_units_f2"] == 1
    assert coding["code_counts_a"]["scene_boxes"]["PHYS"] == 1 and coding["code_counts_a"]["f2"]["TRAIN"] == 1
    assert coding["agreement_a_vs_d"]["by_code"]["DEP"]["agreement"] == round(2 / 3, 6)
    with pytest.raises(Wp10Error, match="not coded"):
        summary(subs, coder_a={k: v for k, v in a.items() if k[1] != "F2"}, coder_d=d)
    with pytest.raises(Wp10Error, match="not non-empty text boxes"):
        summary(subs, coder_a={**a, ("r001", "C2"): {"OTHER"}}, coder_d=d)  # C2 is whitespace only
    with pytest.raises(Wp10Error, match="unknown codes"):
        summary(subs, coder_a={**a, ("r001", "C1"): {"PHYSICS"}}, coder_d=d)
    with pytest.raises(Wp10Error, match="both coders"):
        summary(subs, coder_a=a)


# --------------------------------------------------------------------------------------------- entry point


def test_summary_is_json_ready_and_deterministic():
    subs = parse(*[row(stamp(60 * i), scene=varied(i), comments={2: "x"}) for i in range(1, 6)])
    codes = {(s.sid, "C2"): {"OTHER"} for s in subs}
    labels = {"Q2": {p.page_no: "pass" for p in PAGES}, "ADJ-3": {p.page_no: "fail" for p in PAGES}}
    kw = dict(labels=labels, coder_a=codes, coder_d=codes)
    first = json.dumps(summary(subs, **kw), sort_keys=True, ensure_ascii=False)
    assert first == json.dumps(summary(subs, **kw), sort_keys=True, ensure_ascii=False)
    s = json.loads(first)
    assert s["registration"]["sha256"] == REGISTRATION_SHA256
    assert set(s["versions"]) == {"before", "after", "after_without_x4_flagged"}
    assert s["versions"]["after"]["mode"] == "full"


def test_make_all_does_not_use_wp10():
    src = (REPO / "analysis" / "make_all.py").read_text()
    assert "wp10" not in src
