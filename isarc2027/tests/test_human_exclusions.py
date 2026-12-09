"""The exclusion rule (apply_exclusions) on synthetic rows, and on the real data/human/ files."""

import copy
import re
from pathlib import Path

import pytest

from analysis.human import (
    BACKGROUND_QUESTION,
    HANDOVER_COUNTS,
    NO,
    RATINGS_FILES,
    YES,
    ExpectedCounts,
    HumanDataError,
    apply_exclusions,
    human_outputs,
    item_titles,
    load_exclusions,
    load_key,
    read_rows,
    same_answer_scenes,
    unblind_versions,
)

REPO = Path(__file__).resolve().parents[1]
HUMAN = REPO / "data" / "human"
N = 30
_BASE = ("3", "3", YES, YES)


def _row(stamp: str, same: int) -> dict[str, str]:
    """A response whose most frequent (Q1..Q4) tuple covers exactly `same` of 30 scenes (same >= 1)."""
    row = {"Timestamp": stamp, BACKGROUND_QUESTION: YES}
    for k in range(1, N + 1):
        j = k - 1
        # the other scenes get pairwise distinct tuples, none equal to _BASE (Q3 is No)
        answers = _BASE if k <= same else (str(1 + j % 5), str(1 + (j // 5) % 5), NO, YES if j < 25 else NO)
        row.update(dict(zip(item_titles(k).values(), answers)))
    return row


# v1: test row, A (29, listed), B (10); v2: C (30, listed), D (5); v3: E (27)
_ROWS = {
    "ratings_v1.csv": [_row("T", 30), _row("A", 29), _row("B", 10)],
    "ratings_v2.csv": [_row("C", 30), _row("D", 5)],
    "ratings_v3.csv": [_row("E", 27)],
}
_LIST = [
    {"file": "ratings_v1.csv", "timestamp": "T", "reason": "test response by the author (not a rater)"},
    {"file": "ratings_v1.csv", "timestamp": "A", "reason": "same Q1-Q4 answers on 29 of 30 scenes"},
    {"file": "ratings_v2.csv", "timestamp": "C", "reason": "same Q1-Q4 answers on 30 of 30 scenes"},
]
_EXPECTED = ExpectedCounts(received=5, excluded=2, analysed=3, per_version=(1, 1, 1), max_same_scenes_kept=28)


def _apply(rows=None, listed=None, expected=_EXPECTED):
    return apply_exclusions(_ROWS if rows is None else rows, _LIST if listed is None else listed, N, expected=expected)


def test_same_answer_scenes_counts_the_most_frequent_tuple():
    for same in (1, 5, 27, 29, 30):
        assert same_answer_scenes(_row("x", same), N) == same


def test_synthetic_list_passes_and_keeps_the_rest_in_order():
    kept, record = _apply()
    assert [[r["Timestamp"] for r in rows] for rows in kept] == [["B"], ["D"], ["E"]]
    assert record == {
        "rows": 6,
        "test_rows": 1,
        "received": 5,
        "excluded": 2,
        "analysed": 3,
        "excluded_responses": [
            {**_LIST[1], "same_answer_scenes": 29},
            {**_LIST[2], "same_answer_scenes": 30},
        ],
        "test_responses": [_LIST[0]],
        "max_same_scenes_kept": 27,
    }


def _with(i: int, **change) -> list[dict]:
    listed = copy.deepcopy(_LIST)
    listed[i].update(change)
    return listed


@pytest.mark.parametrize(
    ("listed", "match"),
    [
        # a listed rule-2 row the rule does not catch (B has 10)
        (_LIST + [{"file": "ratings_v1.csv", "timestamp": "B", "reason": "same Q1-Q4 answers on 29 of 30 scenes"}],
         "rule 2"),
        # a real row the rule catches but the list omits
        (_LIST[:2], "rule 2"),
        # listed count differs from the computed one
        (_with(1, reason="same Q1-Q4 answers on 30 of 30 scenes"), "says 30 same scenes, the data say 29"),
        # zero or two test rows
        (_LIST[1:], "test row"),
        (_LIST + [{"file": "ratings_v3.csv", "timestamp": "E", "reason": "test response, again"}], "test row"),
        # a listed timestamp that matches no response, a repeated entry, an unknown file
        (_with(1, timestamp="Z"), "matches no response"),
        (_LIST + [_LIST[1]], "repeats"),
        (_with(1, file="ratings_v4.csv"), "unknown file"),
        # unknown reasons
        (_with(1, reason="looked lazy"), "unknown reason"),
        (_with(1, reason="same Q1-Q4 answers on 29 of 31 scenes"), "unknown reason"),
        (_with(1, reason="Same Q1-Q4 answers on 29 of 30 scenes"), "unknown reason"),
    ],
)
def test_inconsistent_list_fails_closed(listed, match):
    with pytest.raises(HumanDataError, match=re.escape(match)):
        _apply(listed=listed)


def test_a_timestamp_matching_two_rows_fails_closed():
    rows = {**_ROWS, "ratings_v2.csv": _ROWS["ratings_v2.csv"] + [_row("D", 3)]}
    with pytest.raises(HumanDataError, match="'D' occurs more than once"):
        _apply(rows=rows)


def test_counts_must_equal_the_hand_over():
    for wrong in (
        ExpectedCounts(5, 2, 3, (2, 1, 0), 28),
        ExpectedCounts(6, 2, 3, (1, 1, 1), 28),
        ExpectedCounts(5, 1, 3, (1, 1, 1), 28),
    ):
        with pytest.raises(HumanDataError, match="hand-over"):
            _apply(expected=wrong)
    with pytest.raises(HumanDataError, match="27 same scenes, above 26"):
        _apply(expected=ExpectedCounts(5, 2, 3, (1, 1, 1), 26))


def test_the_three_files_are_required():
    with pytest.raises(HumanDataError, match="expected the files"):
        _apply(rows={k: v for k, v in _ROWS.items() if k != "ratings_v3.csv"})


def test_hand_over_constants():
    assert HANDOVER_COUNTS == ExpectedCounts(13, 2, 11, (4, 4, 3), 28)


# --- the real data (data/human/, registered in data/MANIFEST.json)


def _real():
    rows = {name: read_rows(HUMAN / name) for name in RATINGS_FILES}
    return rows, load_exclusions(HUMAN / "excluded_responses.csv")


def test_real_exclusion_list_matches_the_rule():
    rows, listed = _real()
    kept, record = apply_exclusions(rows, listed, N)
    assert (record["rows"], record["test_rows"], record["received"]) == (14, 1, 13)
    assert (record["excluded"], record["analysed"], record["max_same_scenes_kept"]) == (2, 11, 27)
    assert [len(k) for k in kept] == [4, 4, 3]
    assert [e["same_answer_scenes"] for e in record["excluded_responses"]] == [29, 30]
    # the test row also has 30 identical scenes, but rule 1 takes it first
    test = record["test_responses"][0]
    stamp_rows = [r for r in rows[test["file"]] if r["Timestamp"] == test["timestamp"]]
    assert same_answer_scenes(stamp_rows[0], N) == 30
    key, versions, _ = load_key(HUMAN / "key.json")
    raters = {r.rater for r in unblind_versions(kept, versions, key, RATINGS_FILES)}
    assert raters == {f"v{i}-{n:02d}" for i, k in ((1, 4), (2, 4), (3, 3)) for n in range(1, k + 1)}


def test_real_list_altered_fails_closed():
    rows, listed = _real()
    with pytest.raises(HumanDataError, match="rule 2"):
        apply_exclusions(rows, [e for e in listed if e["file"] != "ratings_v2.csv"], N)


def test_real_summary_key_numbers():
    s = human_outputs(HUMAN)
    assert s["raters"]["total"] == 11 and s["raters"]["per_version"] == [4, 4, 3]
    assert s["raters"]["meets_minimum"] is True and "planned" not in s["raters"]
    assert s["responses"]["received"] == 13 and s["responses"]["excluded"] == 2
    assert s["exclusion"]["max_same_scenes_kept"] == 27
    assert s["items"] == {"total": 30, "rated": 30}
    assert s["agreement"]["enough"] is None
    assert s["answer_counts"]["enough"] == {YES: 330, NO: 0}
    v = s["v_vs_human"]
    assert (v["n_ties"], v["n_compared"], v["n_agree"]) == (0, 30, 13)
    assert v["kappa"] == pytest.approx(0.105, abs=1e-3)
    strata = v["strata"]
    assert [(strata[k]["accepted"], strata[k]["n"]) for k in ("pass", "fail", "abstain")] == [
        (10, 10), (9, 10), (8, 10),
    ]
    assert [strata[k]["overturned"] for k in ("pass", "fail", "abstain")] == [0.0, 0.9, 0.8]
    assert s["background"] == {"question": BACKGROUND_QUESTION, YES: 9, NO: 2}


def test_real_human_files_hold_only_answers():
    """No free-text column (only Timestamp and answer columns) and no home-directory path."""
    for name in RATINGS_FILES:
        rows = read_rows(HUMAN / name)
        columns = set(rows[0])
        free = {c for c in columns if c not in ("Timestamp", BACKGROUND_QUESTION)}
        assert all(c.startswith(("Practice - ", "Scene ")) for c in free)
        assert {v for row in rows for c, v in row.items() if c != "Timestamp"} <= {"1", "2", "3", "4", "5", YES, NO}
    assert "/home/" not in (HUMAN / "key.json").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "line", ["ratings_v1.csv,01/11/2026 10:00:00", "ratings_v1.csv,01/11/2026 10:00:00,why,extra"]
)
def test_malformed_exclusion_line_fails_closed(tmp_path, line):
    path = tmp_path / "excluded_responses.csv"
    path.write_text("file,timestamp,reason\n" + line + "\n", encoding="utf-8")
    with pytest.raises(HumanDataError, match="line 2"):
        load_exclusions(path)
