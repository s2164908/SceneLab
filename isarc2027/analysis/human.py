"""Human spot-check: form question titles, unblinding of Google Forms rows, exclusions, consensus."""

import csv
import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from analysis.stats import cohen_kappa, krippendorff_alpha, wilson_interval
from study.sample import Bundle, bundles_from_json

YES = "Yes"
NO = "No"

SCALE = range(1, 6)

# Single source of truth for the form's question titles (the Apps Script generator imports it).
# Titles must be unique: Google Forms exports one CSV column per question title.
_TITLE_FORMATS = {
    "adherence": "Scene {k:02d} - Q1 Prompt adherence (1-5)",
    "visibility": "Scene {k:02d} - Q2 Robot visibility in the expected views (1-5)",
    "enough": "Scene {k:02d} - Q3 Enough to judge?",
    "accept": "Scene {k:02d} - Q4 Accept overall?",
}


@dataclass(frozen=True)
class Rating:
    item_id: str
    run_id: str
    rater: str
    adherence: int
    visibility: int
    enough: bool
    accept: bool


def item_titles(position: int) -> dict[str, str]:
    """The four question titles of the scene at 1-based form position `position`."""
    return {name: fmt.format(k=position) for name, fmt in _TITLE_FORMATS.items()}


def _cell(row: Mapping[str, str], column: str) -> str:
    if column not in row:
        raise ValueError(f"missing column: {column!r}")
    return row[column].strip()


def _scale(row: Mapping[str, str], column: str) -> int:
    raw = _cell(row, column)
    if not raw.isdigit() or int(raw) not in SCALE:
        raise ValueError(f"column {column!r}: expected 1-5, got {raw!r}")
    return int(raw)


def _yes_no(row: Mapping[str, str], column: str) -> bool:
    raw = _cell(row, column)
    if raw not in (YES, NO):
        raise ValueError(f"column {column!r}: expected {YES!r} or {NO!r}, got {raw!r}")
    return raw == YES


def unblind(
    rows: Sequence[dict[str, str]],
    version: Sequence[str],
    key: Mapping[str, Bundle],
    *,
    rater_prefix: str = "r",
) -> list[Rating]:
    """Map each rater's answers back to items; `version` is the item order that form showed."""
    ratings = []
    for i, row in enumerate(rows, start=1):
        rater = f"{rater_prefix}{i:02d}"
        for k, item_id in enumerate(version, start=1):
            if item_id not in key:
                raise ValueError(f"item {item_id!r} is not in the key")
            titles = item_titles(k)
            ratings.append(
                Rating(
                    item_id=item_id,
                    run_id=key[item_id].run_id,
                    rater=rater,
                    adherence=_scale(row, titles["adherence"]),
                    visibility=_scale(row, titles["visibility"]),
                    enough=_yes_no(row, titles["enough"]),
                    accept=_yes_no(row, titles["accept"]),
                )
            )
    return ratings


def consensus(votes: Sequence[bool]) -> Literal["accept", "reject", "tie"]:
    """Strict majority of accept votes; an even split is a tie."""
    if not votes:
        raise ValueError("no votes")
    yes = sum(votes)
    no = len(votes) - yes
    if yes > no:
        return "accept"
    if no > yes:
        return "reject"
    return "tie"


# (field, Krippendorff level); booleans are coded 0/1.
_AGREEMENT_FIELDS = (
    ("adherence", "ordinal"),
    ("visibility", "ordinal"),
    ("enough", "nominal"),
    ("accept", "nominal"),
)


def agreement(ratings: Sequence[Rating]) -> dict[str, float | None]:
    """Krippendorff's alpha per question; None where no disagreement is possible."""
    raters = sorted({r.rater for r in ratings})
    items = sorted({r.item_id for r in ratings})
    cell: dict[tuple[str, str], Rating] = {}
    for r in ratings:
        if (r.rater, r.item_id) in cell:
            raise ValueError(f"duplicate rating: rater {r.rater!r}, item {r.item_id!r}")
        cell[(r.rater, r.item_id)] = r
    out: dict[str, float | None] = {}
    for name, level in _AGREEMENT_FIELDS:
        matrix = [
            [
                None if (rater, item) not in cell else int(getattr(cell[(rater, item)], name))
                for item in items
            ]
            for rater in raters
        ]
        out[name] = krippendorff_alpha(matrix, level)
    return out


STRATA = ("pass", "fail", "abstain")


def v_vs_human(
    ratings: Sequence[Rating],
    key: Mapping[str, Bundle],
    *,
    abstain_as: Literal["reject", "exclude"] = "reject",
) -> dict[str, object]:
    """Agreement of the automated gate's verdict (V) with the human accept/reject consensus.

    V is binarised as pass -> accept, fail -> reject, abstain -> `abstain_as` ("reject", or
    "exclude" to drop abstain items from the agreement rate and kappa).  Items whose human
    consensus is a tie are excluded from both and counted.  `strata` gives, per V verdict, the
    share of non-tie items humans accepted, with a Wilson interval.
    """
    if abstain_as not in ("reject", "exclude"):
        raise ValueError(f"abstain_as must be 'reject' or 'exclude', got {abstain_as!r}")
    votes: dict[str, list[bool]] = {}
    for r in ratings:
        if r.item_id not in key:
            raise ValueError(f"item {r.item_id!r} is not in the key")
        votes.setdefault(r.item_id, []).append(r.accept)
    human = {item: consensus(v) for item, v in sorted(votes.items())}

    v_labels: list[str] = []
    h_labels: list[str] = []
    stats = {s: {"n": 0, "ties": 0, "accepted": 0} for s in STRATA}
    for item, label in human.items():
        verdict = key[item].verdict
        if verdict not in stats:
            raise ValueError(f"item {item!r} has unknown verdict {verdict!r}")
        stratum = stats[verdict]
        stratum["n"] += 1
        if label == "tie":
            stratum["ties"] += 1
            continue
        stratum["accepted"] += label == "accept"
        if verdict == "abstain" and abstain_as == "exclude":
            continue
        v_labels.append("accept" if verdict == "pass" else "reject")
        h_labels.append(label)

    strata: dict[str, dict[str, object]] = {}
    for name, st in stats.items():
        decided = st["n"] - st["ties"]
        strata[name] = {
            **st,
            "proportion": st["accepted"] / decided if decided else None,
            "ci": list(wilson_interval(st["accepted"], decided)) if decided else None,
        }
    n_compared = len(v_labels)
    n_agree = sum(v == h for v, h in zip(v_labels, h_labels))
    return {
        "n_items": len(human),
        "n_ties": sum(label == "tie" for label in human.values()),
        "n_compared": n_compared,
        "n_agree": n_agree,
        "agreement_rate": n_agree / n_compared if n_compared else None,
        "kappa": cohen_kappa(v_labels, h_labels) if n_compared else None,
        "abstain_as": abstain_as,
        "strata": strata,
    }


# ---------- loading the returned data ----------


def load_key(path: Path) -> tuple[dict[str, Bundle], list[list[str]], dict]:
    """Read the key.json that `study.build_items` writes: (item id -> bundle, versions, meta)."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    for name in ("meta", "items", "versions"):
        if name not in doc:
            raise ValueError(f"{path}: missing {name!r}")
    key = bundles_from_json(json.dumps(doc["items"]))
    versions = [list(v) for v in doc["versions"]]
    if len(versions) != N_VERSIONS:
        raise ValueError(f"{path}: expected exactly {N_VERSIONS} versions, got {len(versions)}")
    for i, order in enumerate(versions, start=1):
        if sorted(order) != sorted(key):
            raise ValueError(f"{path}: version {i} does not hold every item exactly once")
    return key, versions, doc["meta"]


def load_ratings(
    csv_paths: Sequence[Path], versions: Sequence[Sequence[str]], key: Mapping[str, Bundle]
) -> list[Rating]:
    """Unblind the form exports: CSV i (ratings_v{i}.csv) was answered on versions[i-1].

    Raters are named "v{i}-NN" so the three forms' respondents cannot collide.  A CSV may hold
    only the header row (no respondent yet).
    """
    if len(csv_paths) != len(versions):
        raise ValueError(f"need one CSV per version: {len(versions)} versions, {len(csv_paths)} CSVs")
    rows = [read_rows(p) for p in csv_paths]
    return unblind_versions(rows, versions, key, [Path(p).name for p in csv_paths])


def read_rows(path: Path) -> list[dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def unblind_versions(
    rows_per_version: Sequence[Sequence[dict[str, str]]],
    versions: Sequence[Sequence[str]],
    key: Mapping[str, Bundle],
    names: Sequence[str],
) -> list[Rating]:
    """Unblind the rows of each form version; raters are "v{i}-NN", numbered over the rows given."""
    ratings: list[Rating] = []
    for i, (rows, version, name) in enumerate(zip(rows_per_version, versions, names), start=1):
        try:
            ratings += unblind(rows, version, key, rater_prefix=f"v{i}-")
        except ValueError as e:
            raise ValueError(f"{name}: {e}") from e
    return ratings


# ---------- exclusion of returned responses ----------


class HumanDataError(ValueError):
    """The ratings and the exclusion list disagree; make_all writes nothing."""


RATINGS_FILES = ("ratings_v1.csv", "ratings_v2.csv", "ratings_v3.csv")
EXCLUSIONS_FILE = "excluded_responses.csv"
_EXCLUSION_COLUMNS = ["file", "timestamp", "reason"]
TIMESTAMP_COLUMN = "Timestamp"
BACKGROUND_QUESTION = "Do you have experience with Unity or computer graphics?"
_ANSWER_FIELDS = ("adherence", "visibility", "enough", "accept")  # Q1-Q4

# The exclusion rule and its threshold were set by the user AFTER the responses were in
# (2026-11-03), as were the counts below, which are the user's hand-over: the rule is applied
# here and must reproduce them exactly.  Rule 1 drops the author's own test response; rule 2
# then drops a real response if one (Q1, Q2, Q3, Q4) answer tuple covers at least
# MIN_SAME_SCENES of its scenes; every other response is kept, lenient or strict.
MIN_SAME_SCENES = 29
TEST_ROWS_EXPECTED = 1
_TEST_REASON_PREFIX = "test response"
_SAME_REASON = re.compile(r"same Q1-Q4 answers on (\d+) of (\d+) scenes")
EXCLUSION_NOTE = (
    "Set by the user after the responses were in (2026-11-03): a response is excluded when "
    "one (Q1, Q2, Q3, Q4) answer tuple covers at least 29 of its 30 scenes."
)


@dataclass(frozen=True)
class ExpectedCounts:
    received: int  # real responses (test rows not counted)
    excluded: int
    analysed: int
    per_version: tuple[int, ...]
    max_same_scenes_kept: int  # an upper bound on the kept responses' same-tuple count


HANDOVER_COUNTS = ExpectedCounts(
    received=13,
    excluded=2,
    analysed=11,
    per_version=(4, 4, 3),
    max_same_scenes_kept=MIN_SAME_SCENES - 1,
)


def same_answer_scenes(row: Mapping[str, str], n_scenes: int) -> int:
    """How many scenes share the response's most frequent (Q1, Q2, Q3, Q4) tuple.

    Answers are compared as the exported strings ("1".."5", Yes/No).
    """
    tuples = Counter(
        tuple(_cell(row, item_titles(k)[name]) for name in _ANSWER_FIELDS)
        for k in range(1, n_scenes + 1)
    )
    return max(tuples.values())


def load_exclusions(path: Path) -> list[dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != _EXCLUSION_COLUMNS:
            raise HumanDataError(
                f"{Path(path).name}: columns {reader.fieldnames}, expected {_EXCLUSION_COLUMNS}"
            )
        rows = list(reader)
    for i, row in enumerate(rows, start=2):
        if None in row or None in row.values():
            raise HumanDataError(f"{Path(path).name}: line {i} does not have exactly 3 fields")
    return rows


def apply_exclusions(
    rows_by_file: Mapping[str, Sequence[dict[str, str]]],
    exclusions: Sequence[Mapping[str, str]],
    n_scenes: int,
    *,
    expected: ExpectedCounts = HANDOVER_COUNTS,
) -> tuple[list[list[dict[str, str]]], dict]:
    """Apply the user's exclusion list, checking it against the rule; fail closed.

    Returns the kept rows per form version (file order) and the exclusion record.  Raises
    HumanDataError unless every listed row exists exactly once, exactly TEST_ROWS_EXPECTED test
    rows are listed, the listed rule-2 rows are exactly the real rows the rule catches (with the
    listed count equal to the computed one), and the counts equal `expected`.
    """
    if sorted(rows_by_file) != sorted(RATINGS_FILES):
        raise HumanDataError(f"expected the files {list(RATINGS_FILES)}, got {sorted(rows_by_file)}")
    index: dict[tuple[str, str], int] = {}
    for name in RATINGS_FILES:
        for i, row in enumerate(rows_by_file[name]):
            stamp = _cell(row, TIMESTAMP_COLUMN)
            if (name, stamp) in index:
                raise HumanDataError(f"{name}: timestamp {stamp!r} occurs more than once")
            index[(name, stamp)] = i

    tests: list[dict] = []
    listed_same: dict[tuple[str, str], int] = {}
    seen: set[tuple[str, str]] = set()
    for entry in exclusions:
        where = (entry["file"], entry["timestamp"])
        if where[0] not in RATINGS_FILES:
            raise HumanDataError(f"exclusion list names an unknown file {where[0]!r}")
        if where in seen:
            raise HumanDataError(f"exclusion list repeats {where}")
        seen.add(where)
        if where not in index:
            raise HumanDataError(f"exclusion list row {where} matches no response")
        reason = entry["reason"]
        same = _SAME_REASON.fullmatch(reason)
        if reason.startswith(_TEST_REASON_PREFIX):
            tests.append({"file": where[0], "timestamp": where[1], "reason": reason})
        elif same and int(same.group(2)) == n_scenes:
            listed_same[where] = int(same.group(1))
        else:
            raise HumanDataError(f"exclusion list row {where}: unknown reason {reason!r}")
    if len(tests) != TEST_ROWS_EXPECTED:
        raise HumanDataError(f"expected {TEST_ROWS_EXPECTED} test row(s) in the list, got {len(tests)}")

    # Rule 2 runs over the real responses only (rule 1 first).
    test_rows = {(t["file"], t["timestamp"]) for t in tests}
    counts = {
        where: same_answer_scenes(rows_by_file[where[0]][i], n_scenes)
        for where, i in index.items()
        if where not in test_rows
    }
    caught = {where for where, n in counts.items() if n >= MIN_SAME_SCENES}
    if caught != set(listed_same):
        raise HumanDataError(
            f"rule 2 (>= {MIN_SAME_SCENES} of {n_scenes} same scenes) catches {sorted(caught)}, "
            f"the list names {sorted(listed_same)}"
        )
    for where, k in listed_same.items():
        if counts[where] != k:
            raise HumanDataError(f"{where}: the list says {k} same scenes, the data say {counts[where]}")

    dropped = test_rows | caught
    kept = [
        [row for row in rows_by_file[name] if (name, _cell(row, TIMESTAMP_COLUMN)) not in dropped]
        for name in RATINGS_FILES
    ]
    kept_counts = [n for where, n in counts.items() if where not in caught]
    record = {
        "rows": len(index),
        "test_rows": len(tests),
        "received": len(counts),
        "excluded": len(caught),
        "analysed": sum(len(rows) for rows in kept),
        "excluded_responses": [
            {"file": f, "timestamp": t, "reason": r, "same_answer_scenes": counts[(f, t)]}
            for f, t, r in ((e["file"], e["timestamp"], e["reason"]) for e in exclusions)
            if (f, t) in caught
        ],
        "test_responses": tests,
        "max_same_scenes_kept": max(kept_counts) if kept_counts else None,
    }
    got = (record["received"], record["excluded"], record["analysed"], tuple(len(r) for r in kept))
    want = (expected.received, expected.excluded, expected.analysed, expected.per_version)
    if got != want:
        raise HumanDataError(
            f"(received, excluded, analysed, per version) is {got}, the hand-over says {want}"
        )
    if kept_counts and max(kept_counts) > expected.max_same_scenes_kept:
        raise HumanDataError(
            f"a kept response has {max(kept_counts)} same scenes, above {expected.max_same_scenes_kept}"
        )
    return kept, record


def background_counts(rows: Sequence[Mapping[str, str]]) -> dict:
    """The background question over the analysed raters; descriptive only."""
    answers = [_cell(row, BACKGROUND_QUESTION) for row in rows]
    bad = sorted({a for a in answers if a not in (YES, NO)})
    if bad:
        raise HumanDataError(f"background answers must be {YES!r} or {NO!r}, got {bad}")
    return {"question": BACKGROUND_QUESTION, YES: answers.count(YES), NO: answers.count(NO)}


# ---------- summary (data/derived/human.json) ----------

MINIMUM_RATERS = 6  # fewer completed raters must be reported to the user first (O9)
N_VERSIONS = 3

# How the forms went out (user's hand-over).  The planned personal invitations were replaced by
# group posts, so no planned rater count is reported.
COLLECTION = {
    "distribution": "links posted in group chats, one form version per group",
    "closed": "2026-11-03T23:18+11:00",
    "planned_deadline": "2026-11-10",
    "reminder_sent": False,
}

# What the raters saw versus what V saw.  GRID_DISPLAY_WIDTH_PX must equal the width the form
# generator gives the grid image (a test reads `.setWidth(...)` from the form template).
GRID_SIZE_PX = (1920, 1080)
GRID_TILE_PX = (640, 360)
GRID_COLUMNS = 3
GRID_ROWS = 3
GRID_DISPLAY_WIDTH_PX = 740
V_FRAME_SIZE_PX = (1280, 720)
V_FRAME_COUNT = 9

_RATER_VERSION = re.compile(r"v(\d+)-")
_DEDUPE_KEYS = (
    "used",
    "threshold",
    "metric",
    "reference",
    "reference_near_in_pool",
    "per_stratum",
    "skipped_when_reached_total",
)
_SKIP_KINDS = ("skipped_when_reached_vs_reference", "skipped_when_reached_within_sample")


def _display() -> dict:
    frame_w = GRID_DISPLAY_WIDTH_PX / GRID_COLUMNS
    frame_h = frame_w * GRID_TILE_PX[1] / GRID_TILE_PX[0]
    return {
        "grid_cols": GRID_COLUMNS,
        "grid_rows": GRID_ROWS,
        "grid_px": list(GRID_SIZE_PX),
        "tile_px": list(GRID_TILE_PX),
        "form_max_width_px": GRID_DISPLAY_WIDTH_PX,
        "form_frame_px": [round(frame_w), round(frame_h)],
        "v_frames": V_FRAME_COUNT,
        "v_frame_px": list(V_FRAME_SIZE_PX),
    }


def _dedupe(meta: Mapping) -> dict:
    d = meta.get("dedupe")
    if not isinstance(d, Mapping):
        raise ValueError("key meta has no 'dedupe' record")
    missing = [k for k in _DEDUPE_KEYS if k not in d]
    if missing:
        raise ValueError(f"key meta 'dedupe' lacks {missing}")
    out = {k: d[k] for k in _DEDUPE_KEYS}
    if out["used"]:
        if out["reference_near_in_pool"] is None or out["per_stratum"] is None:
            raise ValueError("key meta 'dedupe' is used but has no census or per-stratum counts")
        skipped = sum(out["per_stratum"][v][kind] for v in STRATA for kind in _SKIP_KINDS)
        if skipped != out["skipped_when_reached_total"]:
            raise ValueError(
                f"key meta 'dedupe': per-stratum skips sum to {skipped}, "
                f"total says {out['skipped_when_reached_total']}"
            )
    return out


def _raters_per_version(ratings: Sequence[Rating]) -> list[int]:
    """Raters of form 1, 2, 3."""
    seen: dict[int, set[str]] = {v: set() for v in range(1, N_VERSIONS + 1)}
    for rater in {r.rater for r in ratings}:
        m = _RATER_VERSION.match(rater)
        if m is None or int(m.group(1)) not in seen:
            raise ValueError(f"rater {rater!r} does not carry a v1-/v2-/v3- form prefix")
        seen[int(m.group(1))].add(rater)
    return [len(seen[v]) for v in sorted(seen)]


def _answer_counts(ratings: Sequence[Rating]) -> dict:
    """Yes/No counts of Q3 and Q4 (an all-Yes question has an undefined alpha)."""
    out = {}
    for name in ("enough", "accept"):
        yes = sum(getattr(r, name) for r in ratings)
        out[name] = {YES: yes, NO: len(ratings) - yes}
    return out


def _with_overturned(v: dict) -> dict:
    """Add per stratum the share of decided scenes on which the raters overturned V.

    pass: share the raters rejected (1 - proportion); fail and abstain: share they accepted.
    """
    strata = {}
    for name, st in v["strata"].items():
        decided = st["n"] - st["ties"]
        overturned = st["accepted"] if name != "pass" else decided - st["accepted"]
        strata[name] = {**st, "overturned": overturned / decided if decided else None}
    return {**v, "strata": strata}


def human_summary(
    ratings: Sequence[Rating],
    key: Mapping[str, Bundle],
    meta: Mapping,
    *,
    responses: Mapping,
    background: Mapping,
) -> dict:
    """The content of data/derived/human.json (strict JSON; None where undefined).

    `responses` is the record of `apply_exclusions`, `background` that of `background_counts`.
    V is compared with abstain counted as reject (user decision Q5); no other variant is emitted.
    """
    dedupe = _dedupe(meta)
    per_version = _raters_per_version(ratings)
    total = sum(per_version)
    if responses["analysed"] != total or background[YES] + background[NO] != total:
        raise HumanDataError(
            f"{total} raters in the ratings, {responses['analysed']} analysed responses, "
            f"{background[YES] + background[NO]} background answers"
        )
    record = dict(responses)
    max_kept = record.pop("max_same_scenes_kept")
    return {
        "raters": {
            "total": total,
            "per_version": per_version,
            "minimum_required": MINIMUM_RATERS,
            "meets_minimum": total >= MINIMUM_RATERS,
        },
        "responses": record,
        "exclusion": {
            "rule": {
                "min_same_scenes": MIN_SAME_SCENES,
                "of": len(key),
                "questions": ["Q1", "Q2", "Q3", "Q4"],
                "set_after_data_collection": True,
                "note": EXCLUSION_NOTE,
            },
            "max_same_scenes_kept": max_kept,
        },
        "collection": dict(COLLECTION),
        "items": {"total": len(key), "rated": len({r.item_id for r in ratings})},
        "agreement": (
            agreement(ratings) if ratings else dict.fromkeys((f for f, _ in _AGREEMENT_FIELDS))
        ),
        "answer_counts": _answer_counts(ratings),
        "v_vs_human": _with_overturned(v_vs_human(ratings, key, abstain_as="reject")),
        "background": dict(background),
        "dedupe": dedupe,
        "display": _display(),
    }


def human_outputs(data_dir: Path) -> dict:
    """data/derived/human.json from data/human/: key, the three form exports, the exclusion list.

    Every inconsistency is raised as HumanDataError, so make_all writes nothing.
    """
    data_dir = Path(data_dir)
    try:
        key, versions, meta = load_key(data_dir / "key.json")
        rows = {name: read_rows(data_dir / name) for name in RATINGS_FILES}
        kept, record = apply_exclusions(rows, load_exclusions(data_dir / EXCLUSIONS_FILE), len(key))
        ratings = unblind_versions(kept, versions, key, RATINGS_FILES)
        background = background_counts([row for rows in kept for row in rows])
        return human_summary(ratings, key, meta, responses=record, background=background)
    except HumanDataError:
        raise
    except (ValueError, KeyError) as e:
        raise HumanDataError(str(e)) from e


# ---------- table (data/derived/human_table.md) ----------

_DASH = "—"
_HEADER = "<!-- Generated by analysis.make_all from data/human/; do not edit. -->"


def _num(x: float | None) -> str:
    if x is None:
        return _DASH
    text = f"{x:.2f}"
    return text.lstrip("-") if float(text) == 0 else text


def _share(k: int, m: int, ci: Sequence[float] | None) -> str:
    if not m or ci is None:
        return _DASH
    return f"{k}/{m} ({ci[0]:.2f}–{ci[1]:.2f})"


def _raters_sentence(summary: Mapping) -> str:
    r, resp, rule = summary["raters"], summary["responses"], summary["exclusion"]["rule"]
    n = r["total"]
    split = "/".join(str(k) for k in r["per_version"])
    if resp["excluded"]:
        what = (
            f"{resp['received']} responses were received; {resp['excluded']} with the same "
            f"Q1–Q4 answers on at least {rule['min_same_scenes']} of {rule['of']} scenes were "
            f"excluded (rule set after data collection), leaving {n} raters ({split} per form)"
        )
    else:
        what = f"{resp['received']} responses were received, leaving {n} raters ({split} per form)"
    if n < r["minimum_required"]:
        what += f", fewer than the minimum of {r['minimum_required']}"
    return what


def _undefined_alpha_sentence(summary: Mapping) -> str:
    """Why a Q3/Q4 alpha is a dash: every analysed answer was the same."""
    parts = []
    for name, q in (("enough", "Q3"), ("accept", "Q4")):
        counts = summary["answer_counts"][name]
        if summary["agreement"][name] is None and 0 in (counts[YES], counts[NO]):
            only = YES if counts[YES] else NO
            parts.append(f"{q} α is undefined: all {counts[only]} answers were {only}. ")
    return "".join(parts)


def _dedupe_sentence(d: Mapping) -> str:
    if not d["used"]:
        return "No near-duplicate rule was applied when sampling the scenes"
    per = d["per_stratum"]
    ref = sum(per[v]["skipped_when_reached_vs_reference"] for v in STRATA)
    within = sum(per[v]["skipped_when_reached_within_sample"] for v in STRATA)
    census = d["reference_near_in_pool"]
    return (
        f"Scenes within a mean absolute grey difference of {d['threshold']:g} from "
        f"{d['reference']} or a chosen scene were skipped when reached in the seeded order "
        f"({ref} near the reference, {within} near a chosen scene; {census['total']} of "
        f"{census['pool_size']} pool bundles near the reference)"
    )


def _display_sentence(d: Mapping) -> str:
    fw, fh = d["form_frame_px"]
    vw, vh = d["v_frame_px"]
    return (
        f"Raters saw each scene as one {d['grid_cols']}×{d['grid_rows']} grid, at most "
        f"{d['form_max_width_px']} px wide (about {fw}×{fh} px per frame); V saw the "
        f"{d['v_frames']} frames at {vw}×{vh} px"
    )


def table_human_md(summary: Mapping) -> str:
    """The human-rating table as Markdown: V strata against the rater majority, and alphas.

    Not part of the paper (PM ruling R25; no generated .tex files): a readable record next to
    human.json, from the same summary.
    """
    v = summary["v_vs_human"]
    strata = []
    for name in STRATA:
        st = v["strata"][name]
        share = _share(st["accepted"], st["n"] - st["ties"], st["ci"])
        strata.append(
            f"| {name.capitalize()} | {st['n']} | {st['ties']} | {share} | {_num(st['overturned'])} |"
        )
    rate = (
        _DASH
        if v["agreement_rate"] is None
        else f"{v['n_agree']}/{v['n_compared']} ({_num(v['agreement_rate'])})"
    )
    a = summary["agreement"]
    alphas = " | ".join(_num(a[q]) for q in ("adherence", "visibility", "enough", "accept"))
    items = summary["items"]
    caption = (
        f"Human check of the visual gate V on {items['rated']} of {items['total']} scenes. "
        f"{_raters_sentence(summary)}. Accepted: rater-majority accepts over scenes without a "
        "tie (95% Wilson interval). Overturned: for pass, the share the majority rejects; for fail "
        "and abstain, the share it accepts. Agreement: V (pass as accept, fail and abstain as "
        "reject) against the majority. Krippendorff α per question: Q1 prompt adherence, Q2 robot "
        "visibility, Q3 enough to judge, Q4 accept overall. "
        f"{_undefined_alpha_sentence(summary)}{_dedupe_sentence(summary['dedupe'])}. "
        f"{_display_sentence(summary['display'])}."
    )
    return "\n".join(
        [
            _HEADER,
            "",
            "# Human check of the visual gate V",
            "",
            caption,
            "",
            "| V verdict | Scenes | Ties | Accepted (95% CI) | Overturned |",
            "|---|--:|--:|--:|--:|",
            *strata,
            "",
            "| Overall | Value |",
            "|---|--:|",
            f"| Agreement, k/n | {rate} |",
            f"| Cohen's κ | {_num(v['kappa'])} |",
            f"| Ties excluded | {v['n_ties']} |",
            "",
            "| Krippendorff α | Q1 | Q2 | Q3 | Q4 |",
            "|---|--:|--:|--:|--:|",
            f"| all raters | {alphas} |",
            "",
        ]
    )
