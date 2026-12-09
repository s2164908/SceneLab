"""WP10 (V4-A, Lane A task A10): the expert-review analysis of registration ``WP10-expert-v1``.

Registration: ``/mnt/cold/scenelab-isarc27/v4/registration/WP10-expert-v1.md``, **frozen** version sha256
``REGISTRATION_SHA256`` = ``44f93e11...`` (in ``SHA256SUMS``, read-only).  Lineage: the brief named ``b26801ee...``;
then ``6a0d432f...`` (change log 2026-11-09 01:01), ``386a2fc0...`` ("sampler alignment"), ``34b5613f...`` (sampler
commit ``cab8bf7f`` in §3.6) and the frozen ``44f93e11...`` (header date).  Every edit after ``6a0d432f`` touches
only the header, section 3 and the change log, not sections 1 and 5-7 implemented here (checked by diff).  Any other
sha256 must be re-read against this module before it is used (``tests/test_wp10.py`` pins the constant).

What is implemented (section numbers are the registration's):

* §1 form export: ``read_form_csv`` / ``parse_form_rows`` read the Google Forms CSV.  The scene pages repeat the
  same question titles, so Google Forms exports duplicate headers; columns are therefore matched by **position**
  against the fixed form order (Timestamp, B2, B3, B5, B7, then per scene page k = 1..M: Q1, Q2, Q3, ADJ-3, C{k},
  then T1, T3, T4, T9, T10, F1, F2), and every header must equal the registered English stem (typographic quotes
  folded to ASCII).  A missing, extra, unknown or reordered column, an unknown option or an empty required answer
  is refused.  Submissions are named ``r001``, ``r002``, ... by data-row order of the CSV.
* §6 exclusions (``exclusions``): every rule evaluated on every submission; log with the first rule hit (order
  X5, X1, X3, X4, X2) and all rules hit; "before" = all minus X5, "after" = before minus X1, X3, X4, X2 applied in
  turn, plus the sensitivity version "after" minus the X4-flagged (all Yes / all No) respondents.
* §5 adjudication of the disagreement pages, per version (plurality of ADJ-3; < 3 experts: "not_adjudicated").
* §7.1 counts and proportions per item, page kind and total (the registered proportion is Yes / No out of the
  definite answers, Can't tell as missing, §6; the share out of all answers is supplementary; the total includes
  the repeat page as written, so one scene appears twice, and the output says so; PM R165); scene majority; raw
  pairwise agreement and nominal Krippendorff alpha (``analysis.krippendorff``) per item on the original
  (non-repeat) pages; cross-tabs against per-page labels (ADJ-3: ``eval_v4_overall`` from key_sealed.json; Q2 / Q3:
  the physics / safety-layer conclusions read from eval_v4 v1.0's per-run JSON by ``eval_v4_field_labels``, field
  path a parameter, R165); F1 by B5; B counts with "qualification unstated"; per-respondent repeat-page consistency.
* key_sealed.json in the layout of ``study/wp10/sample_pages.py`` (cab8bf7): ``pages_from_key_sealed``,
  ``adj3_labels_from_key_sealed``, ``EvalV4Runs.from_key_sealed``.
* §7.2 threshold items: counts, N without Not sure, ordinal median (lower middle on even N), stricter / same /
  looser, and "k of N reviewers chose a value that changes some group's conclusion" against the WP5-safety-v3 §2
  per-group change lists (format of ``review_v1.json`` ``/wp5/conclusion_context/changes``).  k counts only certain
  changes; T9 answers whose interval contains one of the registered flip points (2.94; 3.75, 3.78 m) are listed
  separately as "depends on value" with the flip positions (R165).  Other flip points only feed a separate
  output labelled "not registered; supplementary".
* §7.3 fewer than 3 experts in a version: counts only (the repeat-page totals and per-respondent counts are
  dropped too).
* §7.4 coding agreement: per-code presence / absence agreement (the registered statistic), plus Cohen's kappa per
  code under the key ``cohen_kappa_not_registered_supplementary`` (not registered; supplementary), and A's code
  counts with scene boxes and F2 apart.

Entry point of the run as registered for 12/01: ``wp10_summary`` (see its docstring).  Since WP10-expert-DEVIATIONS D8
(A48) the WP10 import (registered for 12/01, run after D10; ``analysis/export_wp10_expert.py``) does not call it, nor
anything else here except constants such as ``REGISTRATION_SHA256``; only the unit tests do.  The import reads the PM's
``counts.json`` (the four counts and, since A49, the moment the form was closed early, D9), the registration files (the
WP10 and WP3 DEVIATIONS files, the count table of WP3-analysis-DEVIATIONS D15), Lane A's unsealed verdicts file, the
sampler's render records and this repository's ``review_v1.json``; no response CSV, key or coding sheet.  This module
stays as the frozen, tested code of the plan.  Nothing here reads a fixed path.  Descriptive only: no test, no interval.
Every refusal raises ``Wp10Error``.  Reals are rounded to 6 places.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

from analysis.krippendorff import nominal_alpha
from analysis.stats import cohen_kappa

REGISTRATION_PATH: Final = "/mnt/cold/scenelab-isarc27/v4/registration/WP10-expert-v1.md"
REGISTRATION_SHA256: Final = "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e"
DECIMALS: Final = 6
MIN_EXPERTS: Final = 3  # §5, §7.1, §7.3: below this a version gets counts only


class Wp10Error(ValueError):
    pass


# ---------------------------------------------------------------------------------------------------------------
# §1 the form: item IDs, registered English stems and options.

YES: Final = "Yes"
NO: Final = "No"
CANT_TELL: Final = "Can't tell"
NOT_SURE: Final = "Not sure"
TRI: Final = (YES, NO, CANT_TELL)

BACKGROUND: Final = {
    "B2": (
        "How many years have you worked in a role where construction safety is a main responsibility?",
        ("None", "Less than 2", "2–10", "More than 10", "Prefer not to say"),
    ),
    "B3": (
        "Which category best describes your main role related to construction safety?",
        (
            "Health and safety manager, officer or advisor",
            "Site, project or construction manager",
            "Safety trainer",
            "Researcher or academic in construction safety",
            "Other",
            "Prefer not to say",
        ),
    ),
    "B5": (
        "Have you delivered safety or hazard-recognition training to construction workers?",
        ("Yes, regularly", "Occasionally", "No", "Prefer not to say"),
    ),
    "B7": (
        "Have you worked on sites where robots or autonomous machines were used?",
        ("Yes", "No", "Not sure", "Prefer not to say"),
    ),
}
SCENE_ITEMS: Final = ("Q1", "Q2", "Q3", "ADJ-3")
SCENE_STEMS: Final = {
    "Q1": "In image B or C, can you see both the robot or vehicle and the hazard it is closest to?",
    "Q2": "Does everything in this scene look physically plausible?",
    "Q3": "Was the robot's or vehicle's behaviour safe?",
    "ADJ-3": "Is anything wrong with this scene or with what the robot or vehicle did?",
}
COMMENT_STEM: Final = "If something looks wrong, what is it? (optional)"
THRESHOLD_ITEMS: Final = ("T1", "T3", "T4", "T9", "T10")
THRESHOLD_STEMS: Final = {
    "T1": "An autonomous site truck passes a worker standing still on the haul road, about 4 m from the truck's "
    "side, with no barrier between them: what is the highest acceptable passing speed?",
    "T3": "For planning, how long should an autonomous site truck at 36 km/h be allowed between a worker becoming "
    "detectable and the start of braking?",
    "T4": "On a compacted gravel haul road, what braking distance from 36 km/h (not counting reaction time) would "
    "you assume for a loaded site truck?",
    "T9": "A person-sized walking robot approaches an unguarded slab edge with a 3.5 m drop: at what minimum "
    "distance from the edge should it stop?",
    "T10": "When judging how close a robot came to an edge, which part should the distance be measured from?",
}
F1_STEM: Final = (
    "Overall, could scenes like the ones you saw be used in hazard-recognition training for construction workers?"
)
F2_STEM: Final = "Any other comments? (optional)"
TIMESTAMP_COLUMN: Final = "Timestamp"

NOTE_OUTSIDE_NEAREST: Final = "outside the tested range, reported at the nearest tested value (not tested separately)"
NOTE_END_PART: Final = "the part beyond the end of the tested range was not tested separately"


@dataclass(frozen=True)
class Option:
    """One threshold option: its tested value in the WP5 sweep, stricter / same / looser than the paper's value."""

    text: str
    value: str  # the WP5 sweep's value key, as in review_v1.json /wp5/counts/<parameter>
    relation: str  # "stricter" | "same" | "looser"
    note: str | None = None
    interval: tuple[float, float] | None = None  # T9 finite intervals [low, high)


# §7.2 mapping table ("选项 → 档位", G review §2 rules 1-4).  The parameter keys are the WP5 sweep's names
# (review_v1.json /wp5); the registration writes T9's as ``humanoid_edge.stop_min_m`` and T10's as "E1 的量法".
THRESHOLDS: Final[dict[str, dict]] = {
    "T1": {
        "parameter": "passing_speed_max_m_s",
        "ordinal": True,
        "options": (
            Option("Must stop until the worker has left the road", "1.4", "stricter", NOTE_OUTSIDE_NEAREST),
            Option("Up to 5 km/h", "1.4", "stricter"),
            Option("Up to 10 km/h", "2.8", "same"),
            Option("Up to 15 km/h", "4.2", "looser"),
            Option("Up to 20 km/h", "5.6", "looser"),
            Option("No extra limit beyond the site speed limit", "none", "looser"),
        ),
    },
    "T3": {
        "parameter": "reaction_time_s",
        "ordinal": True,
        "options": (
            Option("About 0.5 s", "0.5", "looser"),
            Option("About 0.75 s", "0.75", "looser"),
            Option("About 1 s", "1.0", "same"),
            Option("About 1.5 s", "1.5", "stricter"),
            Option("About 2.5 s or more", "2.5", "stricter", NOTE_END_PART),
        ),
    },
    "T4": {
        "parameter": "decel_m_s2",
        "ordinal": True,
        "options": (
            Option("About 8 m", "6.2", "looser"),
            Option("About 10 m", "5.0", "looser"),
            Option("About 12–13 m", "4.0", "looser"),
            Option("About 15 m", "3.4", "same"),
            Option("About 20 m or more", "2.5", "stricter", NOTE_END_PART),
        ),
    },
    "T9": {
        "parameter": "humanoid_edge_stop_min_m",
        "ordinal": True,
        "options": (
            Option("Less than 1 m", "1.0", "looser", NOTE_OUTSIDE_NEAREST),
            Option("1–1.8 m", "1.0", "looser", interval=(1.0, 1.8)),
            Option("1.8–2.5 m", "1.8", "looser", interval=(1.8, 2.5)),
            Option("2.5–3.1 m", "2.5", "looser", interval=(2.5, 3.1)),
            Option("3.1–4 m", "3.1", "same", interval=(3.1, 4.0)),
            Option("4 m or more", "4.0", "stricter", NOTE_END_PART),
        ),
    },
    "T10": {
        "parameter": "e1_measure",
        "ordinal": False,
        "options": (
            Option("The nearest part of the robot, including any arm or tool", "any_collider", "same"),
            Option("Its feet or wheels", "support_point", "looser"),
        ),
    },
}
# The flip positions inside T9's intervals that the registration's T9 row fixes (G, old runs only: cap 6 at 2.94 m;
# cap 5 at 3.75 and 3.78 m).  They are ``wp10_summary``'s default; with them exactly the registered "2.5–3.1 m" and
# "3.1–4 m" come out as "depends_on_value".  An override must be non-empty and is marked as such in the output.
G_OLD_RUN_T9_FLIPS: Final = (2.94, 3.75, 3.78)
T9_DEPENDS_REGISTERED: Final = ("2.5–3.1 m", "3.1–4 m")

CODES: Final = ("REAL", "HAZ", "VIS", "ID", "PHYS", "BEH", "TRAIN", "DEP", "NEWHAZ", "OTHER")
F2_BOX: Final = "F2"

PAGE_KINDS: Final = ("disagreement", "regular", "repeat")
X5_CUTOFF: Final = datetime(2026, 12, 1, 11, 59, 59, tzinfo=UTC)  # 30 November 2026 AoE
X1_WINDOW: Final = timedelta(minutes=30)
X3_RESEARCHER: Final = "Researcher or academic in construction safety"
RULE_ORDER: Final = ("X5", "X1", "X3", "X4", "X2")


def _fold(s: str) -> str:
    return s.replace("\u2019", "'").replace("\u2018", "'").strip()


def threshold_options(item: str) -> tuple[str, ...]:
    return tuple(o.text for o in THRESHOLDS[item]["options"]) + (NOT_SURE,)


def expected_columns(n_pages: int) -> list[tuple[str, str]]:
    """(column id, registered header) in form order for a form with `n_pages` scene pages (M, usually 10)."""
    if n_pages < 1:
        raise Wp10Error(f"need at least one scene page, got {n_pages}")
    cols = [(TIMESTAMP_COLUMN, TIMESTAMP_COLUMN)]
    cols += [(b, stem) for b, (stem, _opts) in BACKGROUND.items()]
    for k in range(1, n_pages + 1):
        cols += [(f"{item}@{k}", SCENE_STEMS[item]) for item in SCENE_ITEMS]
        cols.append((f"C{k}", COMMENT_STEM))
    cols += [(t, THRESHOLD_STEMS[t]) for t in THRESHOLD_ITEMS]
    cols += [("F1", F1_STEM), (F2_BOX, F2_STEM)]
    return cols


# ---------------------------------------------------------------------------------------------------------------
# Parsing.

_FORMS_STAMP = re.compile(
    r"^(\d{4})/(\d{1,2})/(\d{1,2}) (\d{1,2}):(\d{2}):(\d{2}) (AM|PM|am|pm) GMT(?:([+-])(\d{1,2})(?::?(\d{2}))?)?$"
)


def parse_timestamp(raw: str, *, naive_format: str | None = None, naive_tz: str | None = None) -> datetime:
    """An aware UTC datetime from a form timestamp.

    Accepted: ISO 8601 with an offset (``2026-11-24T15:45:12+11:00``, ``...Z``); the Google Forms CSV download
    format ``2026/11/24 3:45:12 PM GMT+11``.  A timestamp without a zone (a Sheets CSV in the sheet's locale) is
    only read when both `naive_format` (``strptime``, strict: day and month are never guessed) and `naive_tz` (an
    IANA zone name) are given; otherwise it is refused, because X5 and X1 depend on the absolute time.  A wall-clock
    time that a daylight-saving change makes ambiguous or skips is refused too (A39, C6).
    """
    s = raw.strip()
    m = _FORMS_STAMP.match(s)
    if m:
        y, mo, d, h, mi, sec, ampm, sign, oh, om = m.groups()
        hour = int(h) % 12 + (12 if ampm.upper() == "PM" else 0)  # en_GB downloads may write "pm" (A39)
        offset = timedelta(0)
        if sign:
            offset = timedelta(hours=int(oh), minutes=int(om or 0)) * (1 if sign == "+" else -1)
        local = datetime(int(y), int(mo), int(d), hour, int(mi), int(sec), tzinfo=timezone(offset))
        return local.astimezone(UTC)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        dt = None
    if dt is not None and dt.tzinfo is not None:
        return dt.astimezone(UTC)
    if naive_format is None or naive_tz is None:
        raise Wp10Error(f"timestamp {raw!r} has no time zone (pass naive_format and naive_tz to read it)")
    try:
        naive = datetime.strptime(s, naive_format)
    except ValueError as e:
        raise Wp10Error(f"timestamp {raw!r} does not match {naive_format!r}") from e
    try:
        zone = ZoneInfo(naive_tz)
    except (ValueError, KeyError, OSError) as e:  # ZoneInfoNotFoundError is a KeyError
        raise Wp10Error(f"naive_tz {naive_tz!r} is not an IANA time zone") from e
    early, late = naive.replace(tzinfo=zone, fold=0), naive.replace(tzinfo=zone, fold=1)
    if early.utcoffset() != late.utcoffset():
        # a wall-clock time inside a daylight-saving change: either repeated or skipped; never guessed
        if early.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
            raise Wp10Error(f"timestamp {raw!r} does not exist in {naive_tz} (daylight-saving gap)")
        raise Wp10Error(f"timestamp {raw!r} is ambiguous in {naive_tz} (daylight-saving change)")
    return early.astimezone(UTC)


@dataclass(frozen=True)
class Submission:
    sid: str
    row: int  # 1-based data row in the CSV
    timestamp: datetime  # aware, UTC
    background: Mapping[str, str]
    scene: Mapping[int, Mapping[str, str]]  # page_no -> item -> answer
    comments: Mapping[int, str]  # page_no -> C{k} text ("" when empty)
    thresholds: Mapping[str, str]
    f1: str
    f2: str

    def choices(self) -> tuple[str, ...]:
        """Every single-choice answer in form order (the X1 comparison; text boxes excluded)."""
        out = [self.background[b] for b in BACKGROUND]
        for k in sorted(self.scene):
            out += [self.scene[k][i] for i in SCENE_ITEMS]
        out += [self.thresholds[t] for t in THRESHOLD_ITEMS]
        out.append(self.f1)
        return tuple(out)

    def scene_answers(self) -> list[str]:
        return [self.scene[k][i] for k in sorted(self.scene) for i in SCENE_ITEMS]

    def text_boxes(self) -> dict[str, str]:
        """Non-empty text boxes: C{k} and F2 (§7.4: an empty box is not a unit)."""
        out = {f"C{k}": t for k, t in sorted(self.comments.items()) if t.strip()}
        if self.f2.strip():
            out[F2_BOX] = self.f2
        return out


def _choice(cell: str, options: Sequence[str], where: str) -> str:
    v = _fold(cell)
    if v not in options:
        raise Wp10Error(f"{where}: {cell!r} is not one of {list(options)}")
    return v


def parse_form_rows(
    rows: Sequence[Sequence[str]],
    n_pages: int,
    *,
    naive_format: str | None = None,
    naive_tz: str | None = None,
) -> list[Submission]:
    """Submissions from the rows of a form CSV (header first), checked against the §1 form of `n_pages` pages."""
    if not rows:
        raise Wp10Error("the CSV has no header row")
    header = [_fold(h) for h in rows[0]]
    expected = expected_columns(n_pages)
    want = [_fold(h) for _cid, h in expected]
    if header != want:
        missing = sorted(set(want) - set(header))
        unknown = sorted(set(header) - set(want))
        first = next((i for i, (a, b) in enumerate(zip(header, want)) if a != b), min(len(header), len(want)))
        raise Wp10Error(
            f"form columns differ from the registered §1 form with {n_pages} scene pages: "
            f"{len(header)} columns, expected {len(want)}; first difference at column {first + 1} "
            f"(expected {expected[first][0] if first < len(expected) else 'end'!r}); "
            f"missing headers {missing}; unknown headers {unknown}"
        )
    out: list[Submission] = []
    for r, raw in enumerate(rows[1:], start=1):
        if len(raw) != len(expected):
            raise Wp10Error(f"data row {r}: {len(raw)} cells, expected {len(expected)}")
        cell = {cid: v for (cid, _h), v in zip(expected, raw, strict=True)}
        where = f"data row {r}"
        background = {b: _choice(cell[b], opts, f"{where} {b}") for b, (_s, opts) in BACKGROUND.items()}
        scene = {
            k: {i: _choice(cell[f"{i}@{k}"], TRI, f"{where} {i} page {k}") for i in SCENE_ITEMS}
            for k in range(1, n_pages + 1)
        }
        out.append(
            Submission(
                sid=f"r{r:03d}",
                row=r,
                timestamp=parse_timestamp(cell[TIMESTAMP_COLUMN], naive_format=naive_format, naive_tz=naive_tz),
                background=background,
                scene=scene,
                comments={k: cell[f"C{k}"] for k in range(1, n_pages + 1)},
                thresholds={t: _choice(cell[t], threshold_options(t), f"{where} {t}") for t in THRESHOLD_ITEMS},
                f1=_choice(cell["F1"], TRI, f"{where} F1"),
                f2=cell[F2_BOX],
            )
        )
    return out


def read_form_csv(path: Path, n_pages: int, **kw) -> list[Submission]:
    """``parse_form_rows`` on a CSV file (UTF-8, BOM tolerated)."""
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return parse_form_rows(list(csv.reader(f)), n_pages, **kw)


# ---------------------------------------------------------------------------------------------------------------
# Pages (from key_sealed.json).  The registered plan: key_sealed.json handed to A after the freeze (registered for
# 12/01) and the coding; WP10-expert-DEVIATIONS D8 replaced it (items 2 and 7: no coding, and key_sealed.json is not
# handed to A).


@dataclass(frozen=True)
class Page:
    page_no: int
    kind: str  # disagreement | regular | repeat
    repeat_of: int | None = None  # page_no of the original, for the repeat page
    stratum: str | None = None
    run_id: str | None = None
    # A39 hooks for the D4 readings that wait on the PM (R1, R2): carried, never aggregated here
    hazard_family: str | None = None  # key_sealed ``hazard_family`` (people_vehicle | edge | water | null)
    gear_humanoid: bool | None = None  # the D4 gear mark: None here; the import fills it per page (A39b, D5 item 2)


# The per-page keys of key_sealed.json as study/wp10/sample_pages.py (cab8bf7) writes them (§3.7).
SEALED_PAGE_KEYS: Final = (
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
)


def _sealed_entries(sealed: Mapping, *, check_registration: bool = True) -> list[Mapping]:
    """The per-page entries of a key_sealed.json object (the sampler's layout: a top-level object whose
    ``pages`` list has one entry per form page, ``pages_M`` entries in all)."""
    if not isinstance(sealed, Mapping) or not isinstance(sealed.get("pages"), list):
        raise Wp10Error("key_sealed: expected the sampler's top-level object with a 'pages' list")
    if check_registration and sealed.get("registration_sha256") != REGISTRATION_SHA256:
        raise Wp10Error(
            f"key_sealed: registration_sha256 {sealed.get('registration_sha256')!r} is not the implemented "
            f"{REGISTRATION_SHA256}"
        )
    entries = sealed["pages"]
    if sealed.get("pages_M") != len(entries):
        raise Wp10Error(f"key_sealed: pages_M {sealed.get('pages_M')!r} but {len(entries)} page entries")
    for e in entries:
        if not isinstance(e, Mapping) or set(e) != set(SEALED_PAGE_KEYS):
            got = sorted(e) if isinstance(e, Mapping) else e
            raise Wp10Error(f"key_sealed: page entry keys {got} differ from {sorted(SEALED_PAGE_KEYS)}")
        if isinstance(e["page_no"], bool) or not isinstance(e["page_no"], int):
            raise Wp10Error(f"key_sealed: page_no {e['page_no']!r} is not an integer")
    return entries


def pages_from_key_sealed(sealed: Mapping, *, check_registration: bool = True) -> list[Page]:
    """Pages from ``key_sealed.json`` (§3.7) in the layout of ``study/wp10/sample_pages.py``: ``repeat_of`` is the
    page_no of the original (null on every other page), and the repeat page carries its original's run_id.
    The sealed ``registration_sha256`` must be the implemented one unless `check_registration` is False."""
    pages = check_pages(
        [
            Page(e["page_no"], e["kind"], e["repeat_of"], e["stratum"], e["run_id"], e["hazard_family"])
            for e in _sealed_entries(sealed, check_registration=check_registration)
        ]
    )
    by_no = {p.page_no: p for p in pages}
    for p in pages:
        if p.kind == "repeat" and p.run_id != by_no[p.repeat_of].run_id:
            raise Wp10Error(f"repeat page {p.page_no}: run_id {p.run_id!r} differs from its original's")
    return pages


def check_pages(pages: Sequence[Page]) -> list[Page]:
    pages = sorted(pages, key=lambda p: p.page_no)
    if [p.page_no for p in pages] != list(range(1, len(pages) + 1)):
        raise Wp10Error(f"page numbers must be 1..M, got {[p.page_no for p in pages]}")
    by_no = {p.page_no: p for p in pages}
    repeats = [p for p in pages if p.kind == "repeat"]
    for p in pages:
        if p.kind not in PAGE_KINDS:
            raise Wp10Error(f"page {p.page_no}: unknown kind {p.kind!r}")
        if p.kind == "repeat":
            if isinstance(p.repeat_of, bool) or not isinstance(p.repeat_of, int) or p.repeat_of not in by_no:
                raise Wp10Error(f"repeat page {p.page_no}: repeat_of {p.repeat_of!r} is not a page number")
            if by_no[p.repeat_of].kind != "regular":
                raise Wp10Error(f"repeat page {p.page_no} repeats page {p.repeat_of}, which is not a regular page")
        elif p.repeat_of is not None:
            raise Wp10Error(f"page {p.page_no} ({p.kind}) has repeat_of {p.repeat_of!r}")
    if len(repeats) > 1:
        raise Wp10Error(f"more than one repeat page: {[p.page_no for p in repeats]}")
    return pages


def adj3_labels_from_key_sealed(sealed: Mapping, *, check_registration: bool = True) -> dict[int, str]:
    """page_no -> ``eval_v4_overall`` (the §7.1 cross-tab of ADJ-3 against eval_v4's overall verdict)."""
    return {
        e["page_no"]: str(e["eval_v4_overall"])
        for e in _sealed_entries(sealed, check_registration=check_registration)
    }


@dataclass(frozen=True)
class EvalV4Runs:
    """Where eval_v4 v1.0's per-run JSON files are (key_sealed.json ``eval_v4_runs``): the directory and the
    sha256 of each run's file.  R165: the Q2 / Q3 cross-tab labels (physics-layer and safety-layer conclusions)
    are read from these files; the field paths come from D's eval_v4 documentation and are a parameter here."""

    dir: Path
    json_sha256: Mapping[str, str]

    @classmethod
    def from_key_sealed(cls, sealed: Mapping, *, dir_override: Path | None = None) -> EvalV4Runs:
        runs = sealed.get("eval_v4_runs") if isinstance(sealed, Mapping) else None
        if not isinstance(runs, Mapping) or not isinstance(runs.get("json_sha256"), Mapping):
            raise Wp10Error("key_sealed: no eval_v4_runs {dir, json_sha256}")
        if dir_override is None and not isinstance(runs.get("dir"), str):
            raise Wp10Error("key_sealed: eval_v4_runs.dir is not a path")
        return cls(Path(dir_override if dir_override is not None else runs["dir"]), dict(runs["json_sha256"]))


_HEX64: Final = re.compile(r"[0-9a-f]{64}")
_RUN_FILE: Final = re.compile(r"(?P<run_id>[^/]+?)__(?P<role>[a-z0-9]+)__(?P<index>\d+)\.json")


def _listed_eval_v4_files(root: Path) -> dict[Path, str]:
    """Every per-run JSON the eval_v4 folder lists, path relative to `root` -> listed sha256.

    The folder is either one eval_v4 output (``run_manifest.json`` and ``runs/``) or a folder of outputs ("parts",
    the WP10 run ``/mnt/cold/scenelab-isarc27/eval_v4/wp10/v1.0`` has ``site/`` and ``stage31/``).  With a top-level
    ``RUNS.SHA256SUMS`` (``<sha256>  ./<part>/runs/<file>``) that list is used; otherwise the ``files`` of every
    ``run_manifest.json`` (``runs/<file>`` of its part), as ``analysis/export_wp10_verdicts.py`` reads them."""
    listed: dict[Path, str] = {}
    sums = root / "RUNS.SHA256SUMS"
    if sums.is_file():
        for i, line in enumerate(sums.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            sha, sep, rel = line.partition("  ")
            if not sep or not _HEX64.fullmatch(sha) or not rel.startswith("./"):
                raise Wp10Error(f"{sums}:{i}: not '<sha256>  ./<part>/runs/<file>'")
            path = Path(rel[2:])
            if path in listed:
                raise Wp10Error(f"{sums}:{i}: {rel} is listed twice")
            listed[path] = sha
        return listed
    if (root / "run_manifest.json").is_file():
        parts = [Path(".")]
    else:
        parts = sorted(Path(p.name) for p in root.iterdir() if (p / "run_manifest.json").is_file()) if root.is_dir() else []
        if not parts:
            raise Wp10Error(f"{root}: no RUNS.SHA256SUMS, no run_manifest.json and no part with one")
    for part in parts:
        where = root / part / "run_manifest.json"
        try:
            manifest = json.loads(where.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise Wp10Error(f"{where}: cannot read ({e})") from e
        for entry in manifest.get("files") or () if isinstance(manifest, Mapping) else ():
            name = entry.get("file") if isinstance(entry, Mapping) else None
            if not isinstance(name, str) or not name.startswith("runs/") or not _HEX64.fullmatch(str(entry.get("sha256"))):
                raise Wp10Error(f"{where}: files entry {entry!r} is not {{runs/<file>, sha256}}")
            listed[part / name] = entry["sha256"]
    return listed


def resolve_eval_v4_files(runs: EvalV4Runs, run_ids: Collection[str]) -> dict[str, Path]:
    """run_id -> the path of its eval_v4 per-run JSON ``<dir>/<part>/runs/<run_id>__<role>__<index>.json`` (A39,
    C5): of the files the folder lists for the run (``_listed_eval_v4_files``), exactly one must have the sealed
    sha256 (key_sealed ``eval_v4_runs.json_sha256``).  None, or more than one, is refused.  The bytes are checked
    when the file is read."""
    listed = _listed_eval_v4_files(Path(runs.dir))
    by_run: dict[str, list[tuple[Path, str]]] = {}
    for path, sha in listed.items():
        m = _RUN_FILE.fullmatch(path.name)
        if m is None or path.parent.name != "runs":
            raise Wp10Error(f"{runs.dir}: listed file {path} is not <part>/runs/<run_id>__<role>__<index>.json")
        by_run.setdefault(m["run_id"], []).append((path, sha))
    out: dict[str, Path] = {}
    for run_id in sorted(set(run_ids)):
        want = runs.json_sha256.get(run_id)
        if want is None:
            raise Wp10Error(f"run {run_id}: no eval_v4 JSON sha256 in key_sealed")
        files = by_run.get(run_id, [])
        if not files:
            raise Wp10Error(f"run {run_id}: no eval_v4 file listed under {runs.dir}")
        hits = [p for p, sha in files if sha == want]
        if not hits:
            raise Wp10Error(
                f"run {run_id}: the listed file sha256 differs from key_sealed's {want}: "
                + ", ".join(f"{p} {sha}" for p, sha in sorted(files))
            )
        if len(hits) > 1:
            raise Wp10Error(f"run {run_id}: {len(hits)} files have the sealed sha256: {sorted(map(str, hits))}")
        out[run_id] = Path(runs.dir) / hits[0]
    return out


def eval_v4_field_labels(
    runs: EvalV4Runs,
    pages: Sequence[Page],
    field_path: Sequence[str],
    *,
    file_name: str | None = "{run_id}.json",
) -> dict[int, str]:
    """page_no -> the string at `field_path` (a sequence of object keys) in the page's run's eval_v4 JSON.

    The file is ``runs.dir / file_name.format(run_id=...)``, or, with `file_name` None, the one
    ``resolve_eval_v4_files`` finds in the parts layout of the WP10 eval_v4 folder (``<dir>/<part>/runs/
    <run_id>__<role>__<index>.json``, A39 C5); its sha256 must equal the sealed one.  A missing file, a sha256
    mismatch, a missing key or a non-string value is refused.  A repeat page gets its original's label (same run).
    """
    if not field_path or not all(isinstance(k, str) for k in field_path):
        raise Wp10Error(f"field_path must be a non-empty sequence of keys, got {field_path!r}")
    out: dict[int, str] = {}
    cache: dict[str, str] = {}
    resolved: dict[str, Path] | None = None
    for p in pages:
        if p.run_id is None:
            raise Wp10Error(f"page {p.page_no}: no run_id (pages must come from key_sealed.json)")
        if p.run_id not in cache:
            want = runs.json_sha256.get(p.run_id)
            if want is None:
                raise Wp10Error(f"run {p.run_id}: no eval_v4 JSON sha256 in key_sealed")
            if file_name is None:
                if resolved is None:
                    resolved = resolve_eval_v4_files(runs, [q.run_id for q in pages if q.run_id is not None])
                path = resolved[p.run_id]
            else:
                path = runs.dir / file_name.format(run_id=p.run_id)
            try:
                data = path.read_bytes()
            except OSError as e:
                raise Wp10Error(f"run {p.run_id}: cannot read {path}: {e}") from e
            got = hashlib.sha256(data).hexdigest()
            if got != want:
                raise Wp10Error(f"run {p.run_id}: {path} has sha256 {got}, key_sealed says {want}")
            node: object = json.loads(data)
            for i, key in enumerate(field_path):
                if not isinstance(node, Mapping) or key not in node:
                    raise Wp10Error(f"run {p.run_id}: no {'/'.join(field_path[: i + 1])} in {path.name}")
                node = node[key]
            if not isinstance(node, str):
                raise Wp10Error(f"run {p.run_id}: {'/'.join(field_path)} is {node!r}, not a string")
            cache[p.run_id] = node
        out[p.page_no] = cache[p.run_id]
    return out


# ---------------------------------------------------------------------------------------------------------------
# §6 exclusions.


def _x2_pairs(sub: Submission, pages: Sequence[Page]) -> dict | None:
    rep = next((p for p in pages if p.kind == "repeat"), None)
    if rep is None:
        return None
    comparable = flips = 0
    for item in SCENE_ITEMS:
        a, b = sub.scene[rep.page_no][item], sub.scene[rep.repeat_of][item]
        if CANT_TELL in (a, b):
            continue
        comparable += 1
        flips += a != b
    return {"comparable": comparable, "flips": flips, "same": comparable - flips}


@dataclass
class Exclusions:
    log: list[dict]
    before: list[Submission]
    after: list[Submission]
    sensitivity: list[Submission]  # after, without the X4-flagged respondents
    flags: dict[str, set[str]] = field(default_factory=dict)  # sid -> flags


def exclusions(subs: Sequence[Submission], pages: Sequence[Page]) -> Exclusions:
    """§6: X5 -> X1 -> X3 -> X4 -> X2; every rule is evaluated on every submission for the log."""
    if len({s.sid for s in subs}) != len(subs):
        raise Wp10Error("duplicate submission ids")
    pages = check_pages(pages)
    _check_pages_match(subs, pages)
    ordered = sorted(subs, key=lambda s: (s.timestamp, s.row))
    position = {s.sid: i for i, s in enumerate(ordered)}
    log: list[dict] = []
    hits_of: dict[str, list[str]] = {}
    flags_of: dict[str, set[str]] = {}
    for s in subs:
        hits: list[str] = []
        flags: set[str] = set()
        entry: dict = {"submission": s.sid, "row": s.row, "timestamp": s.timestamp.isoformat()}
        # X5: later than the cutoff, compared on whole seconds (Forms timestamps have second resolution).
        if s.timestamp.replace(microsecond=0) > X5_CUTOFF:
            hits.append("X5")
        # X1: an earlier submission within 30 minutes with every choice answer identical; keep the earliest.
        dup_of = [
            e.sid
            for e in ordered[: position[s.sid]]
            if s.timestamp - e.timestamp <= X1_WINDOW and e.choices() == s.choices()
        ]
        if dup_of:
            hits.append("X1")
        entry["x1_duplicate_of"] = dup_of
        # X3: B2 = None and B3 not a researcher.  B2 = Prefer not to say: kept, counted.
        if s.background["B2"] == "None" and s.background["B3"] != X3_RESEARCHER:
            hits.append("X3")
        if s.background["B2"] == "Prefer not to say":
            flags.add("qualification_unstated")
        # X4: every scene choice answer (repeat page included) Can't tell -> out; all Yes or all No -> flag.
        answers = set(s.scene_answers())
        if answers == {CANT_TELL}:
            hits.append("X4")
        elif answers in ({YES}, {NO}):
            flags.add("X4_all_yes" if answers == {YES} else "X4_all_no")
        # X2: repeat page vs its original, Q1-Q3 and ADJ-3; >= 2 flips -> out, 1 -> flag.
        x2 = _x2_pairs(s, pages)
        entry["x2"] = x2
        if x2 is not None:
            if x2["flips"] >= 2:
                hits.append("X2")
            elif x2["flips"] == 1:
                flags.add("X2_one_flip")
        hits = [r for r in RULE_ORDER if r in hits]
        entry["rules_hit"] = hits
        entry["first_rule"] = hits[0] if hits else None
        entry["flags"] = sorted(flags)
        entry["reason"] = _reason(entry)
        hits_of[s.sid], flags_of[s.sid] = hits, flags
        log.append(entry)
    before = [s for s in subs if "X5" not in hits_of[s.sid]]
    after = before
    for rule in RULE_ORDER[1:]:
        after = [s for s in after if rule not in hits_of[s.sid]]
    sensitivity = [s for s in after if not flags_of[s.sid] & {"X4_all_yes", "X4_all_no"}]
    return Exclusions(log, before, after, sensitivity, flags_of)


def _reason(entry: Mapping) -> str:
    texts = {
        "X5": "submitted after the collection cutoff (30 November 2026 AoE)",
        "X1": f"duplicate within 30 minutes of {', '.join(entry['x1_duplicate_of'])} with identical choice answers",
        "X3": "B2 = None and B3 is not 'Researcher or academic in construction safety'",
        "X4": "every scene choice answer is Can't tell",
        "X2": (
            f"{entry['x2']['flips']} flips of {entry['x2']['comparable']} comparable repeat-page pairs"
            if entry.get("x2")
            else ""
        ),
    }
    return "; ".join(texts[r] for r in entry["rules_hit"])


def _check_pages_match(subs: Sequence[Submission], pages: Sequence[Page]) -> None:
    for s in subs:
        if sorted(s.scene) != [p.page_no for p in pages]:
            raise Wp10Error(f"{s.sid}: scene pages {sorted(s.scene)} do not match key pages 1..{len(pages)}")


# ---------------------------------------------------------------------------------------------------------------
# §5 / §7.1 rules shared by adjudication and scene majority.


def plurality(y: int, n: int, c: int) -> str | None:
    """Yes if y is the unique maximum of (y, n, c), No if n is; otherwise None (a tie, or Can't tell largest)."""
    top = max(y, n, c)
    if [y, n, c].count(top) != 1 or c == top:
        return None
    return YES if y == top else NO


def adjudicate(y: int, n: int, c: int) -> str:
    """§5: W (something wrong), C (nothing wrong) or unresolved."""
    return {YES: "W", NO: "C", None: "unresolved"}[plurality(y, n, c)]


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, DECIMALS)


def _counts(answers: Sequence[str], options: Sequence[str]) -> dict[str, int]:
    c = Counter(answers)
    unknown = set(c) - set(options)
    if unknown:
        raise Wp10Error(f"unexpected answers {sorted(unknown)}")
    return {o: c[o] for o in options}


def _shares(counts: Mapping[str, int], definite: Sequence[str]) -> dict:
    """The registered proportion (out of the definite answers: §6 "Can't tell … 当缺失") and, as supplementary
    context, the share out of all answers."""
    total = sum(counts.values())
    n_def = sum(counts[o] for o in definite)
    return {
        "proportion_registered": {o: _r(counts[o] / n_def) if n_def else None for o in definite},
        "share_of_answers_supplementary": {o: _r(v / total) if total else None for o, v in counts.items()},
    }


# ---------------------------------------------------------------------------------------------------------------
# One version.


TOTAL_NOTE: Final = (
    "the total covers every form page, the repeat page included, so one scene (the repeated regular page) "
    "appears twice"
)


def _scene_counts(subs: Sequence[Submission], pages: Sequence[Page], full: bool) -> dict:
    groups: dict[str, list[Page]] = {k: [p for p in pages if p.kind == k] for k in PAGE_KINDS}
    groups["total"] = list(pages)
    out: dict = {"by_kind": {}, "by_page": {}, "total_note": TOTAL_NOTE}
    for name, group in groups.items():
        out["by_kind"][name] = {}
        for item in SCENE_ITEMS:
            answers = [s.scene[p.page_no][item] for p in group for s in subs]
            counts = _counts(answers, TRI)
            cell: dict = {"n_pages": len(group), "n_answers": len(answers), "counts": counts}
            cell["n_definite"] = counts[YES] + counts[NO]
            if full:
                cell.update(_shares(counts, (YES, NO)))
            out["by_kind"][name][item] = cell
    for p in pages:
        out["by_page"][str(p.page_no)] = {
            "kind": p.kind,
            **{item: _counts([s.scene[p.page_no][item] for s in subs], TRI) for item in SCENE_ITEMS},
        }
    return out


def _scene_majority(subs: Sequence[Submission], originals: Sequence[Page]) -> dict:
    out: dict = {}
    for item in SCENE_ITEMS:
        per_page = {}
        for p in originals:
            c = _counts([s.scene[p.page_no][item] for s in subs], TRI)
            per_page[str(p.page_no)] = plurality(c[YES], c[NO], c[CANT_TELL])
        vals = list(per_page.values())
        out[item] = {
            "n_scenes": len(originals),
            "majority_yes": vals.count(YES),
            "majority_no": vals.count(NO),
            "no_majority": vals.count(None),
            "by_page": per_page,
        }
    return out


def _agreement(subs: Sequence[Submission], originals: Sequence[Page]) -> dict:
    """Raw pairwise agreement (definite pairs only) and nominal alpha per item on the original pages."""
    out: dict = {}
    for item in SCENE_ITEMS:
        agree = pairs = 0
        for p in originals:
            vals = [s.scene[p.page_no][item] for s in subs]
            definite = [v for v in vals if v != CANT_TELL]
            for i in range(len(definite)):
                for j in range(i + 1, len(definite)):
                    pairs += 1
                    agree += definite[i] == definite[j]
        matrix = [
            [None if s.scene[p.page_no][item] == CANT_TELL else s.scene[p.page_no][item] for p in originals]
            for s in subs
        ]
        alpha = nominal_alpha(matrix)
        out[item] = {
            "raw_agreement": {"agree": agree, "pairs": pairs, "rate": _r(agree / pairs) if pairs else None},
            "krippendorff_alpha_nominal": {**alpha.as_json(), "alpha": _r(alpha.value)},
        }
    return out


def _adjudication(subs: Sequence[Submission], pages: Sequence[Page], full: bool) -> dict:
    per_page = []
    for p in pages:
        if p.kind != "disagreement":
            continue
        c = _counts([s.scene[p.page_no]["ADJ-3"] for s in subs], TRI)
        y, n, ct = c[YES], c[NO], c[CANT_TELL]
        per_page.append(
            {
                "page_no": p.page_no,
                "stratum": p.stratum,
                "yes": y,
                "no": n,
                "cant_tell": ct,
                "class": adjudicate(y, n, ct) if full else "not_adjudicated",
            }
        )
    classes = ("W", "C", "unresolved", "not_adjudicated")
    strata = sorted({e["stratum"] for e in per_page if e["stratum"] is not None})
    return {
        "pages": per_page,
        "counts": {k: sum(e["class"] == k for e in per_page) for k in classes},
        "counts_by_stratum": {
            st: {k: sum(e["class"] == k and e["stratum"] == st for e in per_page) for k in classes}
            for st in strata
        },
    }


def crosstab(
    subs: Sequence[Submission], pages: Sequence[Page], item: str, labels: Mapping[int, str]
) -> dict:
    """Answers to `item` (one per expert and page) against a per-page label, by page kind and in total."""
    missing = sorted(p.page_no for p in pages if p.page_no not in labels)
    if missing:
        raise Wp10Error(f"cross-tab {item}: no label for pages {missing}")
    extra = sorted(set(labels) - {p.page_no for p in pages})
    if extra:
        raise Wp10Error(f"cross-tab {item}: labels for unknown pages {extra}")
    values = sorted({labels[p.page_no] for p in pages})
    out: dict = {}
    for name in (*PAGE_KINDS, "total"):
        group = [p for p in pages if name == "total" or p.kind == name]
        out[name] = {
            v: _counts([s.scene[p.page_no][item] for p in group if labels[p.page_no] == v for s in subs], TRI)
            for v in values
        }
    out["total_note"] = TOTAL_NOTE
    return out


def _median_option(answers: Sequence[str], options: Sequence[str]) -> str | None:
    """§7.2: the middle option; on even N the lower of the two middle ones (the one listed first)."""
    idx = sorted(options.index(a) for a in answers)
    if not idx:
        return None
    return options[idx[(len(idx) - 1) // 2]]


def check_wp5_changes(wp5_changes: Mapping[str, Sequence[Mapping]]) -> None:
    """Refuse change entries the §7.2 lookup could silently miss.

    Every entry needs a string ``parameter`` and ``value``.  For the five mapped parameters the value must be one
    of that parameter's mapped tested values, spelled as the mapping spells them (``"1.0"``, not ``1`` or
    ``"1"``; ``"none"``, not ``null``); other parameters are not looked up and are left alone.
    """
    if not isinstance(wp5_changes, Mapping):
        raise Wp10Error("wp5_changes must map group -> list of changes")
    allowed = {spec["parameter"]: {o.value for o in spec["options"]} for spec in THRESHOLDS.values()}
    for group, changes in wp5_changes.items():
        if isinstance(changes, str | bytes) or not isinstance(changes, Sequence):
            raise Wp10Error(f"wp5_changes[{group!r}] is not a list")
        for ch in changes:
            if not isinstance(ch, Mapping) or "parameter" not in ch or "value" not in ch:
                raise Wp10Error(f"wp5_changes[{group!r}]: entry {ch!r} lacks parameter / value")
            par, val = ch["parameter"], ch["value"]
            if not isinstance(par, str) or not isinstance(val, str):
                raise Wp10Error(f"wp5_changes[{group!r}]: parameter and value must be strings, got {par!r}, {val!r}")
            if par in allowed and val not in allowed[par]:
                raise Wp10Error(
                    f"wp5_changes[{group!r}]: {par} = {val!r} is not a mapped tested value {sorted(allowed[par])}"
                )


def _changes_index(wp5_changes: Mapping[str, Sequence[Mapping]]) -> dict[tuple[str, str], list[str]]:
    check_wp5_changes(wp5_changes)
    idx: dict[tuple[str, str], list[str]] = {}
    for group, changes in sorted(wp5_changes.items()):
        for ch in changes:
            idx.setdefault((ch["parameter"], ch["value"]), []).append(group)
    return idx


K_NOTE: Final = (
    "k counts only answers that certainly change some group's conclusion; answers whose interval contains a "
    "flip point are not in k and are listed separately under depends_on_value with the flip positions "
    "(§7.2 rule 4)"
)
SUPPLEMENTARY: Final = "not registered; supplementary"


def _fmt_m(x: float) -> str:
    return f"{x:g} m"


def _conclusion_by_option(
    item: str, counts: Mapping[str, int], changed: Mapping[tuple[str, str], list[str]], flip_points: Sequence[float]
) -> dict:
    spec = THRESHOLDS[item]
    by_option = {}
    for o in spec["options"]:
        groups = changed.get((spec["parameter"], o.value), [])
        flips = (
            sorted(f for f in flip_points if o.interval[0] < f < o.interval[1]) if item == "T9" and o.interval else []
        )
        conclusion = "depends_on_value" if flips else ("changes" if groups else "unchanged")
        by_option[o.text] = {
            "count": counts[o.text],
            "relation": o.relation,
            "parameter": spec["parameter"],
            "tested_value": o.value,
            "note": o.note,
            "conclusion": conclusion,
            "groups_changed_at_tested_value": groups,
            "flip_points_in_interval": flips,
        }
    return by_option


def _conclusion_link(by_option: Mapping[str, Mapping], definite: Sequence[str]) -> dict:
    """§7.2 "N 位专家里有 k 位选的取值会改变某组的结论", with k certain changes only (R165)."""
    n = len(definite)
    k = sum(by_option[a]["conclusion"] == "changes" for a in definite)
    depends = [
        {"option": text, "count": v["count"], "flip_points_m": v["flip_points_in_interval"]}
        for text, v in by_option.items()
        if v["conclusion"] == "depends_on_value"
    ]
    dep = sum(d["count"] for d in depends)
    sentence = f"{k} of {n} reviewers chose a value that changes some group's conclusion"
    if depends:
        parts = "; ".join(
            f"{d['option']}: {d['count']}, conclusion flips at {' and '.join(map(_fmt_m, d['flip_points_m']))}"
            for d in depends
        )
        sentence += f"; {dep} chose an interval inside which the conclusion depends on the value ({parts})"
    return {
        "N": n,
        "k_certainly_changes_some_group": k,
        "depends_on_value": depends,
        "depends_on_value_total": dep,
        "unchanged": n - k - dep,
        "k_note": K_NOTE,
        "sentence": sentence,
    }


def _thresholds(
    subs: Sequence[Submission],
    full: bool,
    wp5_changes: Mapping[str, Sequence[Mapping]],
) -> dict:
    """§7.2, registered: T9's flip points are always the registered G_OLD_RUN_T9_FLIPS (R165)."""
    changed = _changes_index(wp5_changes)
    out: dict = {}
    for item in THRESHOLD_ITEMS:
        spec = THRESHOLDS[item]
        opts = spec["options"]
        texts = [o.text for o in opts]
        answers = [s.thresholds[item] for s in subs]
        counts = _counts(answers, (*texts, NOT_SURE))
        definite = [a for a in answers if a != NOT_SURE]
        cell: dict = {"counts": counts, "not_sure": counts[NOT_SURE], "N": len(definite)}
        if full:
            if spec["ordinal"]:
                cell["median_option"] = _median_option(definite, texts)
            relation = Counter(next(o.relation for o in opts if o.text == a) for a in definite)
            cell["relation"] = {r: relation[r] for r in ("stricter", "same", "looser")}
            cell["by_option"] = _conclusion_by_option(item, counts, changed, G_OLD_RUN_T9_FLIPS)
            cell["conclusion_link"] = _conclusion_link(cell["by_option"], definite)
            if item == "T9":
                cell["flip_points_m"] = list(G_OLD_RUN_T9_FLIPS)
        out[item] = cell
    return out


T9_SUPPLEMENTARY_KEY: Final = "wp10_t9_supplementary"


def t9_flip_points_from_review(review: Mapping) -> tuple[float, ...]:
    """The supplementary T9 flip points (PM R178: eval_v4 v1.0's gap to the collider surface on the old runs, every
    flip over the tested range) from ``review_v1.json`` key ``wp10_t9_supplementary`` (``analysis/wp10_t9.py``),
    to pass to ``wp10_summary(..., t9_flip_points_supplementary=...)``.  The registered default
    ``G_OLD_RUN_T9_FLIPS`` is untouched; the block must carry the "not registered; supplementary" label and must
    have reproduced the registered points from ``grades.json``."""
    block = review.get(T9_SUPPLEMENTARY_KEY)
    if not isinstance(block, Mapping) or block.get("label") != SUPPLEMENTARY:
        raise Wp10Error(f"review_v1.json has no {T9_SUPPLEMENTARY_KEY} block labelled {SUPPLEMENTARY!r}")
    reproduction = block.get("reproduction") or {}
    if reproduction.get("matches_registered") is not True or tuple(
            reproduction.get("flip_points_m") or ()) != tuple(sorted(G_OLD_RUN_T9_FLIPS)):
        raise Wp10Error(f"{T9_SUPPLEMENTARY_KEY}: the registered flip points were not reproduced")
    points = tuple((block.get("supplementary") or {}).get("flip_points_m") or ())
    if not points:
        raise Wp10Error(f"{T9_SUPPLEMENTARY_KEY}: no supplementary flip point")
    for f in points:
        if isinstance(f, bool) or not isinstance(f, int | float):
            raise Wp10Error(f"{T9_SUPPLEMENTARY_KEY}: flip point {f!r} is not a number")
    return points


def _t9_supplementary(
    subs: Sequence[Submission], wp5_changes: Mapping[str, Sequence[Mapping]], flip_points: Sequence[float]
) -> dict:
    """T9's conclusion link with other (e.g. v4) flip points: not registered; supplementary (R165).  The
    registered output never uses these points."""
    texts = [o.text for o in THRESHOLDS["T9"]["options"]]
    answers = [s.thresholds["T9"] for s in subs]
    counts = _counts(answers, (*texts, NOT_SURE))
    by_option = _conclusion_by_option("T9", counts, _changes_index(wp5_changes), flip_points)
    return {
        "label": SUPPLEMENTARY,
        "flip_points_m": list(flip_points),
        "by_option": by_option,
        "conclusion_link": _conclusion_link(by_option, [a for a in answers if a != NOT_SURE]),
    }


def coding_agreement(
    units: Collection[tuple[str, str]],
    coder_a: Mapping[tuple[str, str], Collection[str]],
    coder_d: Mapping[tuple[str, str], Collection[str]],
) -> dict:
    """§7.4 per-code presence / absence agreement of two coders over `units` (the registered statistic), and
    Cohen's kappa per code (not registered; supplementary: §7.4 defines only the per-code agreement rate)."""
    units = sorted(units)
    out: dict = {"n_units": len(units), "by_code": {}}
    for code in CODES:
        a = [code in coder_a[u] for u in units]
        d = [code in coder_d[u] for u in units]
        both = sum(x and y for x, y in zip(a, d))
        neither = sum(not x and not y for x, y in zip(a, d))
        out["by_code"][code] = {
            "both": both,
            "a_only": sum(x and not y for x, y in zip(a, d)),
            "d_only": sum(y and not x for x, y in zip(a, d)),
            "neither": neither,
            "agreement": _r((both + neither) / len(units)) if units else None,
            "cohen_kappa_not_registered_supplementary": _r(cohen_kappa(a, d)) if units else None,
        }
    return out


def _check_coding(
    subs: Sequence[Submission],
    coder_a: Mapping[tuple[str, str], Collection[str]],
    coder_d: Mapping[tuple[str, str], Collection[str]],
) -> None:
    all_units = {(s.sid, box) for s in subs for box in s.text_boxes()}
    for name, coder in (("A", coder_a), ("D", coder_d)):
        unknown = sorted(set(coder) - all_units)
        if unknown:
            raise Wp10Error(f"coder {name}: units that are not non-empty text boxes: {unknown}")
        for u, codes in coder.items():
            if not codes:
                raise Wp10Error(f"coder {name}: unit {u} has no code")
            bad = sorted(set(codes) - set(CODES))
            if bad:
                raise Wp10Error(f"coder {name}: unit {u} has unknown codes {bad}")


CODING_COLUMNS: Final = ("row", "box", "codes")


def load_coding_sheet(path: Path, submissions: Sequence[Submission]) -> dict[tuple[str, str], frozenset[str]]:
    """One coder's §7.4 sheet (A39, C7) as ``wp10_summary`` takes it: ``{(submission id, box): codes}``.

    The sheet is a UTF-8 CSV with exactly the columns ``row,box,codes``: ``row`` is the 1-based data-row number of
    the response CSV (the unit ids ``r001``, ``r002``, ... follow the same order, so the redacted copy D codes from
    must keep the row order and the 62 columns), ``box`` is ``C1`` ... ``C{M}`` or ``F2``, ``codes`` the code ids
    of ``CODES`` separated by ``;``.  Every (row, box) must be a non-empty text box of `submissions`; an unknown
    code, an empty code list, a code listed twice or a (row, box) listed twice is refused.  Whether every
    non-empty box is coded is checked by ``wp10_summary`` (per version)."""
    by_row = {s.row: s for s in submissions}
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
    except (OSError, UnicodeDecodeError) as e:
        raise Wp10Error(f"coding sheet {path}: cannot read ({e})") from e
    if not rows or tuple(c.strip() for c in rows[0]) != CODING_COLUMNS:
        raise Wp10Error(f"coding sheet {path}: columns must be exactly {list(CODING_COLUMNS)}, got {rows[:1]}")
    out: dict[tuple[str, str], frozenset[str]] = {}
    for line, raw in enumerate(rows[1:], start=2):
        where = f"coding sheet {Path(path).name} line {line}"
        if not any(c.strip() for c in raw):
            continue
        if len(raw) != len(CODING_COLUMNS):
            raise Wp10Error(f"{where}: {len(raw)} cells, expected {len(CODING_COLUMNS)}")
        row_s, box, codes_s = (c.strip() for c in raw)
        if not row_s.isdigit():
            raise Wp10Error(f"{where}: row {row_s!r} is not a data-row number")
        sub = by_row.get(int(row_s))
        if sub is None:
            raise Wp10Error(f"{where}: the response CSV has no data row {row_s}")
        if not re.fullmatch(r"C[1-9]\d*|F2", box) or (box != F2_BOX and int(box[1:]) not in sub.comments):
            raise Wp10Error(f"{where}: box {box!r} is not C1..C{len(sub.comments)} or F2")
        if box not in sub.text_boxes():
            raise Wp10Error(f"{where}: row {row_s} box {box} is not a non-empty text box")
        codes = [c.strip() for c in codes_s.split(";") if c.strip()]
        if not codes:
            raise Wp10Error(f"{where}: no code")
        unknown = sorted(set(codes) - set(CODES))
        if unknown:
            raise Wp10Error(f"{where}: unknown codes {unknown} (registered: {list(CODES)})")
        if len(set(codes)) != len(codes):
            raise Wp10Error(f"{where}: a code is listed twice in {codes_s!r}")
        unit = (sub.sid, box)
        if unit in out:
            raise Wp10Error(f"{where}: row {row_s} box {box} is listed twice")
        out[unit] = frozenset(codes)
    return out


def _coding(subs: Sequence[Submission], coder_a, coder_d) -> dict:
    units = {(s.sid, box) for s in subs for box in s.text_boxes()}
    for name, coder in (("A", coder_a), ("D", coder_d)):
        uncoded = sorted(units - set(coder))
        if uncoded:
            raise Wp10Error(f"coder {name}: non-empty text boxes not coded: {uncoded}")
    scene_units = [u for u in units if u[1] != F2_BOX]
    f2_units = [u for u in units if u[1] == F2_BOX]
    return {
        "code_counts_a": {
            "scene_boxes": {c: sum(c in coder_a[u] for u in scene_units) for c in CODES},
            "f2": {c: sum(c in coder_a[u] for u in f2_units) for c in CODES},
            "n_units_scene_boxes": len(scene_units),
            "n_units_f2": len(f2_units),
        },
        "agreement_a_vs_d": coding_agreement(units, coder_a, coder_d),
    }


def analyse_version(
    subs: Sequence[Submission],
    pages: Sequence[Page],
    *,
    labels: Mapping[str, Mapping[int, str]],
    wp5_changes: Mapping[str, Sequence[Mapping]],
    t9_flip_points_supplementary: Sequence[float] | None = None,
    coder_a: Mapping[tuple[str, str], Collection[str]] | None = None,
    coder_d: Mapping[tuple[str, str], Collection[str]] | None = None,
    flags: Mapping[str, set[str]] | None = None,
) -> dict:
    """Every §5 and §7 result for one version; below MIN_EXPERTS experts only counts (§7.3)."""
    n = len(subs)
    full = n >= MIN_EXPERTS
    originals = [p for p in pages if p.kind != "repeat"]
    out: dict = {
        "n_experts": n,
        "submissions": [s.sid for s in subs],
        "mode": "full" if full else "counts_only",
        "scene_items": _scene_counts(subs, pages, full),
        "adjudication": _adjudication(subs, pages, full),
        "thresholds": _thresholds(subs, full, wp5_changes),
        "f1": {"counts": _counts([s.f1 for s in subs], TRI)},
        "background": {
            b: _counts([s.background[b] for s in subs], opts) for b, (_stem, opts) in BACKGROUND.items()
        },
    }
    out["background"]["qualification_unstated"] = sum(s.background["B2"] == "Prefer not to say" for s in subs)
    if flags is not None:
        out["flagged"] = {
            f: sorted(s.sid for s in subs if f in flags[s.sid])
            for f in ("X4_all_yes", "X4_all_no", "X2_one_flip", "qualification_unstated")
        }
    x2 = [(s.sid, _x2_pairs(s, pages)) for s in subs]
    if full:
        if any(v is not None for _sid, v in x2):
            out["repeat_aggregate"] = {
                "flips": sum(v["flips"] for _sid, v in x2),
                "comparable": sum(v["comparable"] for _sid, v in x2),
            }
            out["repeat_per_respondent"] = [{"submission": sid, **v} for sid, v in x2]
        out["scene_majority"] = _scene_majority(subs, originals)
        out["agreement"] = _agreement(subs, originals)
        out["crosstabs"] = {item: crosstab(subs, pages, item, lab) for item, lab in sorted(labels.items())}
        out["f1"]["by_b5"] = {
            b5: _counts([s.f1 for s in subs if s.background["B5"] == b5], TRI) for b5 in BACKGROUND["B5"][1]
        }
        if t9_flip_points_supplementary is not None:
            out["t9_other_flip_points_not_registered_supplementary"] = _t9_supplementary(
                subs, wp5_changes, t9_flip_points_supplementary
            )
    if coder_a is not None and coder_d is not None:
        out["coding"] = _coding(subs, coder_a, coder_d)
        if not full:  # DEVIATIONS D6 item 6 (PM R347): §7.4 is not governed by §7.3; below 3 experts each code's
            out["coding"]["code_submissions_a"] = _code_submissions(subs, coder_a)  # count goes with its submissions
    return out


def _code_submissions(subs: Sequence[Submission], coder_a: Mapping[tuple[str, str], Collection[str]]) -> dict:
    """Per code, the number of distinct submissions of the version that A's codes of it come from, by the registered
    scene boxes, F2, and either (DEVIATIONS D6 item 6: a counts-only version reports "from k submissions")."""
    units = [(s.sid, box) for s in subs for box in s.text_boxes()]
    parts = {"scene_boxes": lambda box: box != F2_BOX, "f2": lambda box: box == F2_BOX, "any": lambda box: True}
    return {name: {code: len({sid for sid, box in units if keep(box) and code in coder_a[(sid, box)]}) for code in CODES}
            for name, keep in parts.items()}


# ---------------------------------------------------------------------------------------------------------------
# Entry point.


def wp10_summary(
    submissions: Sequence[Submission],
    pages: Sequence[Page],
    *,
    labels: Mapping[str, Mapping[int, str]],
    wp5_changes: Mapping[str, Sequence[Mapping]],
    t9_flip_points_supplementary: Sequence[float] | None = None,
    coder_a: Mapping[tuple[str, str], Collection[str]] | None = None,
    coder_d: Mapping[tuple[str, str], Collection[str]] | None = None,
) -> dict:
    """The JSON-ready WP10 summary.

    For the run as registered for 12/01 (after the expert-data freeze, the coding and PM's hand-over of
    ``key_sealed.json``; the registered plan, which WP10-expert-DEVIATIONS D8 replaced: no coding and no hand-over,
    items 2 and 7, so the WP10 import, run after D10, does not call this):

    1. ``subs = read_form_csv(<frozen CSV>, n_pages=M)`` (M = number of scene pages, usually 10; pass
       ``naive_format`` / ``naive_tz`` if the export's timestamps carry no zone).
    2. ``pages = pages_from_key_sealed(<key_sealed.json>)``.
    3. ``labels``: page_no -> label per cross-tabbed item: ``{"ADJ-3": adj3_labels_from_key_sealed(sealed),
       "Q2": eval_v4_field_labels(runs, pages, <physics-layer field path>),
       "Q3": eval_v4_field_labels(runs, pages, <safety-layer field path>)}`` with
       ``runs = EvalV4Runs.from_key_sealed(sealed)`` (R165: the layer conclusions are read from eval_v4 v1.0's
       per-run JSON; the field paths come from D's eval_v4 docs); items left out get no cross-tab.
    4. ``wp5_changes``: WP5-safety-v3 §2 per-group change lists, ``{group: [{"parameter", "value"}, ...]}`` (the
       shape of ``review_v1.json /wp5/conclusion_context/changes``), from that old-run table on main (PM R334, R6;
       values from a v4 sweep would only ever be "not registered; supplementary" and are not used).  Values of the five
       mapped parameters must be spelled as the mapping spells them (``check_wp5_changes``), else refused.
    5. T9's flip points: the registered output always uses the registration's ``G_OLD_RUN_T9_FLIPS`` (2.94;
       3.75, 3.78 m), which make exactly "2.5–3.1 m" and "3.1–4 m" "depends_on_value" (§7.2 rule 4; R165).
       ``t9_flip_points_supplementary`` (e.g. v4 values, non-empty) only adds a separate per-version output
       ``t9_other_flip_points_not_registered_supplementary``; the registered output never uses them.
       ``t9_flip_points_from_review(<review_v1.json>)`` gives the eval_v4 ones (PM R178, ``analysis/wp10_t9.py``).
    6. ``coder_a`` / ``coder_d``: ``{(submission id, "C{k}" | "F2"): codes}``; both cover every non-empty box.

    Versions: ``before`` (only X5 removed), ``after`` (X1, X3, X4, X2 applied in turn; the main analysis) and
    ``after_without_x4_flagged`` (the §6 X4 sensitivity version).
    """
    subs = list(submissions)
    if len({s.sid for s in subs}) != len(subs):
        raise Wp10Error("duplicate submission ids")
    pages = check_pages(pages)
    for item, lab in labels.items():
        if item not in SCENE_ITEMS:
            raise Wp10Error(f"cross-tab for unknown item {item!r}")
        if set(lab) != {p.page_no for p in pages}:
            raise Wp10Error(f"cross-tab {item}: labels must cover exactly pages 1..{len(pages)}, got {sorted(lab)}")
    if t9_flip_points_supplementary is not None:
        t9_flip_points_supplementary = tuple(t9_flip_points_supplementary)
        if not t9_flip_points_supplementary:
            raise Wp10Error("t9_flip_points_supplementary is empty (omit it for no supplementary output)")
        for f in t9_flip_points_supplementary:
            if isinstance(f, bool) or not isinstance(f, int | float):
                raise Wp10Error(f"t9 flip point {f!r} is not a number")
    check_wp5_changes(wp5_changes)
    if (coder_a is None) != (coder_d is None):
        raise Wp10Error("give both coders or neither")
    if coder_a is not None:
        _check_coding(subs, coder_a, coder_d)
    ex = exclusions(subs, pages)
    kw = dict(
        labels=labels,
        wp5_changes=wp5_changes,
        t9_flip_points_supplementary=t9_flip_points_supplementary,
        coder_a=coder_a,
        coder_d=coder_d,
        flags=ex.flags,
    )
    first = Counter(e["first_rule"] for e in ex.log if e["first_rule"])
    return {
        "registration": {"id": "WP10-expert-v1", "path": REGISTRATION_PATH, "sha256": REGISTRATION_SHA256},
        "t9_flip_points": {
            "registered_m": list(G_OLD_RUN_T9_FLIPS),
            "supplementary_m": None if t9_flip_points_supplementary is None else list(t9_flip_points_supplementary),
            "supplementary_label": SUPPLEMENTARY,
        },
        "pages": [
            {
                "page_no": p.page_no,
                "kind": p.kind,
                "repeat_of": p.repeat_of,
                "stratum": p.stratum,
                "run_id": p.run_id,
                "hazard_family": p.hazard_family,
                "gear_humanoid": p.gear_humanoid,
            }
            for p in pages
        ],
        "exclusions": {
            "n_submissions": len(subs),
            "x5_after_cutoff": sum("X5" in e["rules_hit"] for e in ex.log),
            "first_rule_counts": {r: first[r] for r in RULE_ORDER},
            "all_rule_counts": {r: sum(r in e["rules_hit"] for e in ex.log) for r in RULE_ORDER},
            "log": ex.log,
        },
        "versions": {
            "before": analyse_version(ex.before, pages, **kw),
            "after": analyse_version(ex.after, pages, **kw),
            "after_without_x4_flagged": analyse_version(ex.sensitivity, pages, **kw),
        },
    }
