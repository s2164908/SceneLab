"""WP10 human review after WP10-expert-DEVIATIONS D8 (A48): the four counts, the sampling totals, table Y.

Registration ``WP10-expert-v1`` (frozen, ``analysis.wp10.REGISTRATION_SHA256``) with ``WP10-expert-DEVIATIONS.md``
D8 (user U154-U160, PM R373, R374, R382): fewer submissions came in time than §7.3 requires, so nothing of their
content is reported or coded; the only WP10 values are four counts (D8 "改了什么" item 3): reviewers who agreed,
reviewers who withdrew, submissions in time (the before-exclusion version's size) and late ones (X5).  The response
CSV and ``key_sealed.json`` are not inputs of anything here (D8 items 4, 6, 7).  The sampling totals (disagreement runs by stratum, pages sent, the ones
not sent) come from the registration itself, the count table of WP3-analysis-DEVIATIONS D15 read through its prefix
pin, and the layer sizes are checked against Lane A's unsealed ``wp10_verdicts.json`` (PM R383 item 3).

``analysis/export_wp10_expert.py`` (run by hand on 12/01, not in ``make_all``) checks and writes
``data/v4/wp10_counts/``: ``counts.json`` (the PM's file, byte for byte), ``sampling.json`` (the D15 table as parsed,
with its pins and checks) and ``wp10_verdicts.json`` (a byte copy of the pinned verdicts file), all three in the
MANIFEST.  Before that import the directory does not exist, ``load_import`` returns ``None``, and every
macro of the import renders the 12/01 placeholder (``analysis/paper_numbers.py``).  This module holds the checks the
import and ``make_all`` share:

* ``check_counts``: the D8 item 5 gate first (``on_time`` >= 3: D8 does not apply, refused), the other hard stops
  (a count that is not a whole number >= 0, withdrew > agreed), the schema and provenance of ``counts.json``, the
  early-close stops of A49 (WP10-expert-DEVIATIONS D9: the user closed the form before the registered cutoff X5;
  ``form_closed_at``), and warnings that never stop it (the counts do not add up; the count was made before the
  form was closed; PM R384 2; and, at the import only, a time later than the import's own moment);
* ``form_closed``: the close date, its offset and its date anywhere on earth, from ``form_closed_at`` only;
* ``parse_d15_table``: the D15 count table, from the file's first ``prefix_bytes`` bytes only, refused unless they
  have the pinned sha256;
* ``wp10_stratum`` / ``verdict_rows``: WP10's layers (WP10-expert-v1 §3.3, the sampler's rule) from the verdicts file;
* ``load_import``: the ``review_v1.json`` key ``wp10_expert`` (``numbers`` for the ``WpTen*`` macros, ``warnings``
  for table Y and the supplement's build report) and the verdicts file's rows;
* ``wp10_expert_tables_md``: table Y of ``review_v1_tables.md``.

Table 3 after adjudication (WP3 3.4 with D13, D15, D16; nothing adjudicated) is ``analysis.wp3_old.post_adjudication``.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from analysis import wp10

DATA_DIR: Final = "v4/wp10_counts"
COUNTS_FILE: Final = "counts.json"
SAMPLING_FILE: Final = "sampling.json"
VERDICTS_FILE: Final = "wp10_verdicts.json"
FILES: Final = (COUNTS_FILE, SAMPLING_FILE, VERDICTS_FILE)
COUNTS_SCHEMA: Final = "wp10-counts/v2"  # A49: v2 adds form_closed_at (the early close, D9); v1 is refused
SAMPLING_SCHEMA: Final = "wp10-sampling/v1"
VERDICTS_SCHEMA: Final = "wp10-verdicts/v1"
REGISTRATION_ID: Final = "WP10-expert-v1"
DEVIATIONS_FILE: Final = "WP10-expert-DEVIATIONS.md"


@dataclass(frozen=True)
class Pins:
    """The sha256 the import checks."""

    registration: str = wp10.REGISTRATION_SHA256  # WP10-expert-v1.md, frozen
    # WP10-expert-DEVIATIONS.md is append-only, so it is pinned by prefix (the repo's practice): its first
    # deviations_prefix_bytes bytes are the file through D8 (appended 2026-11-23 06:25:47 AEDT, PM R382), which the
    # import implements.  The PM appends one more entry on 12/01 (the counts and whether D8 applies), so the whole
    # file's sha256 is recorded at import, never pinned.  Earlier prefixes: DEVIATIONS_THROUGH_D7 ... _D4.
    deviations_prefix_sha256: str = "03a97cfbdf8fda011ab2ce3029256d478b253f5f1b422ea2b7581fa51e7f1760"
    deviations_prefix_bytes: int = 91144
    verdicts: str = "bec87431c04fce0bac471aa8c5ecc42dc8509843f071f04840da9653a0c8ea34"  # wp10_verdicts.json (unsealed)
    # the sampler's renders file (Lane D's intake v2; WP10-expert-DEVIATIONS D4 item 4): its render_status says
    # whether a layer run could be rendered (WP10-expert-v1 §3.5); no verdict in it
    renders: str = "58030772a3c4c82943fdb59c706eb5c5cee4ccc1f5c2cfcc3fc53e67176df067"


PINS: Final = Pins()
DEVIATIONS_THROUGH_D8: Final = (PINS.deviations_prefix_sha256, PINS.deviations_prefix_bytes)  # sha256, bytes
DEVIATIONS_THROUGH_D7: Final = ("9dccfb52e352fc7084b14346926ab71e166c452cdb75f515ed9ca98f9ec86593", 59752)
DEVIATIONS_THROUGH_D6: Final = ("1dee3a812cb4cbc86a6e9046ca47085fd268f89109dd74c5bc622e08b5a4ad54", 50463)
DEVIATIONS_THROUGH_D5: Final = ("c97335a21708cb86d7b94f195ade3d36b732e301b390481703b0c20e85556170", 38582)
DEVIATIONS_THROUGH_D4: Final = ("eb8aade82833f62bb1dc0fc26b5534dc0a2a49fefcf823aa35247787698911d5", 28846)

# ---------------------------------------------------------------------------------------------------------------
# counts.json (the PM's file, D8 item 3; PM R383 item 1)

COUNT_KEYS: Final = ("agreed", "withdrew", "on_time", "late")
# form_closed_at (A49; WP10-expert-DEVIATIONS D9): the moment the user closed the form, before the X5 cutoff; the PM
# gives it, an ISO timestamp with an offset, at the top level (not in provenance)
COUNTS_TOP_KEYS: Final = ("late", "on_time", "provenance", "schema", "agreed", "withdrew", "form_closed_at")
PROVENANCE_KEYS: Final = ("given_by", "counted_at", "registration_entries", "sources")
# who each count comes from: agreed and withdrew as the user told the PM (U155); on time and late counted by the PM
# from the response CSV's Timestamp column, and nothing else of it (D8 item 4)
COUNT_SOURCES: Final = {"agreed": "user", "withdrew": "user", "on_time": "pm_timestamp_column",
                        "late": "pm_timestamp_column"}
SOURCE_KEYS: Final = ("by", "record")
D8_ENTRY: Final = 8  # WP10-expert-DEVIATIONS D8; the counts rest on it and on the entry the PM appends on 12/01
ENTRY_NAME: Final = re.compile(r"WP10-expert-DEVIATIONS D([1-9][0-9]*)")
# D8 item 5: D8 applies when fewer than 3 rows are in time; at 3 or more it does not, and a new deviation is needed
D8_ON_TIME_LIMIT: Final = 3
X5_CUTOFF: Final = _dt.datetime(2026, 12, 1, 11, 59, 59, tzinfo=_dt.UTC)  # 30 November 2026 AoE (WP10 §6 X5)
# The warnings the import records (sampling.json "counts_check") and make_all prints (table Y, the BUILD-REPORT)
WARN_INCONSISTENT: Final = ("the four counts do not add up: on_time + late is more than agreed - withdrew; D8 still "
                            "applies (its item 5 looks only at on_time), so the counts are reported as given (PM R384 2)")
WARN_EARLY_COUNT: Final = ("provenance.counted_at is before the form was closed (form_closed_at, or the X5 cutoff "
                           "2026-12-01T11:59:59Z if that is earlier): a submission could still have come after the count")
# A49: the import only (check_counts with now), never make_all; one warning per field (TIME_FIELDS)
WARN_FUTURE: Final = ("counts.json: {field} is later than the moment the import ran: a time in the file, or the clock "
                      "of the machine that ran the import, is wrong")
TIME_FIELDS: Final = ("form_closed_at", "provenance.counted_at")
FUTURE_WARNINGS: Final = tuple(WARN_FUTURE.format(field=f) for f in TIME_FIELDS)
IMPORT_WARNINGS: Final = "import_warnings"  # the key of the import-time warnings in sampling.json counts_check
# the moment of the import (UTC, to the second) that the future check used; recorded so that load_import recomputes
# the import-time warnings exactly without reading the clock (fix round 1)
IMPORT_NOW: Final = "import_now"
# the registered format only (fix round 1): fromisoformat alone also takes basic, week-date, minute-only, fractional
# and hour-only-offset forms, and the WpTenFormClosedAt macro prints the string as given
ISO_TIMESTAMP: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})")
# D9 ("论文要写的"): the late count stands with its reason beside it, never as an observed "no late submissions"
LATE_REASON: Final = "the form was closed before the announced cutoff, WP10-expert-DEVIATIONS D9, so none can be later"
MONTHS: Final = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December")
AOE: Final = _dt.timezone(_dt.timedelta(hours=-12))  # anywhere on earth
MINUS_SIGN: Final = "\u2212"  # the offset's minus (the paper's formatter sets it as a math minus)


class Wp10ExpertError(ValueError):
    pass


class D8NotApplicable(Wp10ExpertError):
    """``on_time`` >= 3: D8 does not apply (its item 5); stop, nothing is imported."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise Wp10ExpertError(message)


def _count(doc: Mapping, key: str) -> int:
    value = doc[key]
    _need(isinstance(value, int) and not isinstance(value, bool) and value >= 0,
          f"counts.json: {key} is not a count (a whole number, 0 or more)")
    return value


def _timestamp(value: object) -> _dt.datetime | None:
    """An ISO timestamp in the registered format (``YYYY-MM-DDTHH:MM:SS+HH:MM`` or ``...Z``; ``ISO_TIMESTAMP``) with
    an offset of whole minutes, else None."""
    if not isinstance(value, str) or ISO_TIMESTAMP.fullmatch(value) is None:
        return None
    try:
        at = _dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    offset = at.utcoffset()
    return at if offset is not None and offset % _dt.timedelta(minutes=1) == _dt.timedelta(0) else None


def early_count(counted_at: _dt.datetime, form_closed_at: _dt.datetime) -> bool:
    """The PM-approved rule of the early-count warning (A49): ``counted_at`` earlier than the earlier of
    ``form_closed_at`` and the X5 cutoff."""
    return counted_at < min(form_closed_at, X5_CUTOFF)


def check_counts(doc: object, now: _dt.datetime | None = None) -> dict:
    """The four counts of ``counts.json`` after its checks.  The hard stops (PM R384 2), in this order:

    * D8 item 5 first: ``on_time`` a whole number >= 3 raises ``D8NotApplicable`` (D8 does not apply; a new
      deviation is needed), whatever else the file holds;
    * a count that is not a whole number >= 0, and withdrew > agreed (``Wp10ExpertError``);
    * the schema (``Wp10ExpertError``): exactly ``COUNTS_TOP_KEYS``, ``schema`` = ``COUNTS_SCHEMA``; the provenance:
      ``given_by`` "PM"; ``counted_at`` an ISO timestamp with an offset; ``registration_entries`` the
      WP10-expert-DEVIATIONS entries the counts rest on, D8 and at least one later entry (the one the PM appends on
      12/01), each once; ``sources`` per count ``by`` (``COUNT_SOURCES``) and a non-empty ``record``;
    * the early close (A49, WP10-expert-DEVIATIONS D9): ``form_closed_at`` missing or not an ISO timestamp with an
      offset; ``form_closed_at`` later than the X5 cutoff (then it is not an early close); ``counted_at`` earlier than
      ``form_closed_at``; ``late`` > 0 (the form closed before X5, so no Timestamp can be after X5).

    Warnings, never a stop (returned in ``warnings``, recorded by the import, printed by make_all): on_time + late >
    agreed - withdrew (``consistent`` false: D8 says nothing of a submission from anyone but a reviewer who agreed and
    did not withdraw, and D8 still applies, R384 2); ``counted_at`` earlier than min(``form_closed_at``, X5)
    (``early_count`` true; ``early_count``).  That rule is the PM-approved one and is kept, but under the stops above
    it cannot fire on a file that passes them.

    ``now`` (tz-aware) is given by the import, which reads the clock, and by ``load_import`` with the moment the
    import recorded: ``form_closed_at`` or ``counted_at`` later than it (``now`` in UTC to the second, returned as
    ``import_now``) is a warning (``WARN_FUTURE``, in ``import_warnings``, never in ``warnings``).  Without ``now`` the
    check is skipped, ``import_now`` is None and ``import_warnings`` empty."""
    if isinstance(doc, Mapping):
        on_time = doc.get("on_time")
        if isinstance(on_time, int) and not isinstance(on_time, bool) and on_time >= D8_ON_TIME_LIMIT:
            raise D8NotApplicable(
                f"counts.json: on_time is {D8_ON_TIME_LIMIT} or more, so WP10-expert-DEVIATIONS D8 does not apply (its "
                "item 5): stop, report to the PM, a new deviation is needed; nothing is imported")
    _need(isinstance(doc, Mapping), "counts.json: not an object")
    _need(all(k in doc for k in COUNT_KEYS), f"counts.json: the four counts {list(COUNT_KEYS)} are not all there")
    counts = {k: _count(doc, k) for k in COUNT_KEYS}
    _need(counts["withdrew"] <= counts["agreed"], "counts.json: more reviewers withdrew than agreed")
    _need(sorted(doc) == sorted(COUNTS_TOP_KEYS), f"counts.json: keys {sorted(doc)} are not {sorted(COUNTS_TOP_KEYS)}")
    _need(doc["schema"] == COUNTS_SCHEMA, f"counts.json: schema {doc['schema']!r} is not {COUNTS_SCHEMA}")
    prov = doc["provenance"]
    _need(isinstance(prov, Mapping) and sorted(prov) == sorted(PROVENANCE_KEYS),
          f"counts.json: provenance keys are not {sorted(PROVENANCE_KEYS)}")
    _need(prov["given_by"] == "PM", "counts.json: provenance.given_by is not PM (the PM gives the counts, R383)")
    at = _timestamp(prov["counted_at"])
    _need(at is not None,
          "counts.json: provenance.counted_at is not an ISO timestamp with an offset (YYYY-MM-DDTHH:MM:SS+HH:MM)")
    entries = prov["registration_entries"]
    _need(isinstance(entries, list) and entries and all(isinstance(e, str) for e in entries),
          "counts.json: provenance.registration_entries is not a list of entry names")
    numbers = []
    for e in entries:
        m = ENTRY_NAME.fullmatch(e)
        _need(m is not None, f"counts.json: registration entry {e!r} is not 'WP10-expert-DEVIATIONS D<n>'")
        numbers.append(int(m.group(1)))
    _need(len(set(numbers)) == len(numbers), "counts.json: a registration entry is named twice")
    _need(D8_ENTRY in numbers and any(n > D8_ENTRY for n in numbers),
          "counts.json: the counts rest on WP10-expert-DEVIATIONS D8 and the entry the PM appends after it")
    sources = prov["sources"]
    _need(isinstance(sources, Mapping) and sorted(sources) == sorted(COUNT_KEYS),
          f"counts.json: provenance.sources keys are not {sorted(COUNT_KEYS)}")
    for key, by in COUNT_SOURCES.items():
        src = sources[key]
        _need(isinstance(src, Mapping) and sorted(src) == sorted(SOURCE_KEYS),
              f"counts.json: provenance.sources.{key} keys are not {sorted(SOURCE_KEYS)}")
        _need(src["by"] == by, f"counts.json: provenance.sources.{key}.by is {src['by']!r}, not {by!r}")
        _need(isinstance(src["record"], str) and src["record"].strip(),
              f"counts.json: provenance.sources.{key}.record is empty")
    # the early close (A49, WP10-expert-DEVIATIONS D9)
    closed = _timestamp(doc.get("form_closed_at"))
    _need(closed is not None,
          "counts.json: form_closed_at is not an ISO timestamp with an offset (YYYY-MM-DDTHH:MM:SS+HH:MM)")
    _need(closed <= X5_CUTOFF, "counts.json: form_closed_at is later than the X5 cutoff, so the form was not closed "
                               "early (WP10-expert-DEVIATIONS D9)")
    _need(at >= closed, "counts.json: provenance.counted_at is earlier than form_closed_at (counted before the form was "
                        "closed)")
    _need(counts["late"] == 0, "counts.json: late is more than 0, but the form was closed (form_closed_at) before the "
                               "X5 cutoff, so no Timestamp can be after X5: the data or a time is wrong")
    import_now = None
    if now is not None:
        _need(now.utcoffset() is not None, "check_counts: now has no time zone")
        import_now = now.astimezone(_dt.UTC).isoformat(timespec="seconds")  # what is recorded is what is used
    moment = None if import_now is None else _dt.datetime.fromisoformat(import_now)
    future = [] if moment is None else [w for w, t in zip(FUTURE_WARNINGS, (closed, at), strict=True) if t > moment]
    consistent = counts["on_time"] + counts["late"] <= counts["agreed"] - counts["withdrew"]
    early = early_count(at, closed)
    warnings = [w for w, bad in ((WARN_INCONSISTENT, not consistent), (WARN_EARLY_COUNT, early)) if bad]
    return {"counts": counts, "provenance": json.loads(json.dumps(prov)), "entries": sorted(numbers),
            "form_closed_at": doc["form_closed_at"], "consistent": consistent, "early_count": early,
            "warnings": warnings, IMPORT_WARNINGS: future, IMPORT_NOW: import_now}


def deviation_entries(text: str) -> list[int]:
    """The entry numbers of the ``## D<n>`` headings of a DEVIATIONS file (``## D8（...``, ``## D15，...``)."""
    return [int(m.group(1)) for m in re.finditer(r"(?m)^## D([1-9][0-9]*)(?=[（，(,\s])", text)]


# ---------------------------------------------------------------------------------------------------------------
# the D15 count table (WP3-analysis-DEVIATIONS D15, "更正后的计数表"; PM R383 item 3)

D15_HEADING: Final = "\n## D15，"
D15_HEADER: Final = ("层", "来源", "层的大小", "送审", "`over_cap`")
# D15 item 5: the four sources of disagreement runs, in the table's words
D15_SOURCES: Final = {"来源 (a)": "clean", "C 类父场景": "parents", "已知错误基底的父场景（D2）": "parents_known_base",
                      "已知错误旧 run": "known_errors"}
SOURCES: Final = ("clean", "parents", "parents_known_base", "known_errors")
STRATA: Final = ("P", "N")
D15_TOTAL: Final = ("合计", "")
COLUMNS: Final = ("layer", "sent", "over_cap")


def _prefix(raw: bytes, prefix_bytes: int, prefix_sha256: str, what: str) -> bytes:
    _need(len(raw) >= prefix_bytes and hashlib.sha256(raw[:prefix_bytes]).hexdigest() == prefix_sha256,
          f"{what}: the file does not start with the pinned prefix ({prefix_bytes} bytes, sha256 {prefix_sha256})")
    return raw[:prefix_bytes]


def parse_d15_table(raw: bytes, prefix_bytes: int, prefix_sha256: str) -> dict:
    """D15's count table from the first ``prefix_bytes`` bytes of WP3-analysis-DEVIATIONS.md (refused unless they have
    ``prefix_sha256``): {"table": {stratum: {source: {layer, sent, over_cap}}}, "total": {layer, sent, over_cap}}.
    Only the D15 entry is read (D13's table, which D15 corrects, is never parsed).  A (stratum, source) the table has
    no row for is 0 (D15: "层 N 没有父场景").  Refused: no D15 entry, not exactly one table with D15's header, a row
    whose stratum or source is not D15's, a row given twice, a cell that is not a count, a row whose layer is not
    sent + over_cap, a total that is not the sum of the rows."""
    text = _prefix(raw, prefix_bytes, prefix_sha256, "WP3-analysis-DEVIATIONS.md").decode("utf-8")
    start = text.find(D15_HEADING)
    _need(start >= 0, "WP3-analysis-DEVIATIONS.md: no D15 entry in the pinned prefix")
    end = text.find("\n## ", start + len(D15_HEADING))
    section = text[start:end if end >= 0 else len(text)]
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    for line in section.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s[1:-1].split("|")]
            if current is None:
                current = []
                tables.append(current)
            current.append(cells)
        else:
            current = None
    tables = [t for t in tables if t and tuple(t[0]) == D15_HEADER]
    _need(len(tables) == 1, f"WP3-analysis-DEVIATIONS.md D15: {len(tables)} tables with the count table's header, not 1")
    rows = tables[0][1:]
    _need(rows and all(set(c) <= set("-: ") for c in rows[0]), "D15 count table: no separator row")
    table = {s: {src: dict.fromkeys(COLUMNS, 0) for src in SOURCES} for s in STRATA}
    seen: set[tuple[str, str]] = set()
    total = None
    for cells in rows[1:]:
        _need(len(cells) == len(D15_HEADER), f"D15 count table: a row with {len(cells)} cells")
        try:
            values = dict(zip(COLUMNS, (int(c) for c in cells[2:]), strict=True))
        except ValueError:
            raise Wp10ExpertError(f"D15 count table: row {cells[:2]}: a cell is not a count") from None
        _need(all(v >= 0 for v in values.values()), f"D15 count table: row {cells[:2]}: a negative count")
        _need(values["layer"] == values["sent"] + values["over_cap"],
              f"D15 count table: row {cells[:2]}: the layer is not sent + over_cap")
        if tuple(cells[:2]) == D15_TOTAL:
            _need(total is None, "D15 count table: two total rows")
            total = values
            continue
        stratum, label = cells[0], cells[1]
        _need(stratum in STRATA, f"D15 count table: stratum {stratum!r} is not P or N")
        _need(label in D15_SOURCES, f"D15 count table: source {label!r} is not one of D15's four")
        key = (stratum, D15_SOURCES[label])
        _need(key not in seen, f"D15 count table: row {cells[:2]} given twice")
        seen.add(key)
        table[stratum][D15_SOURCES[label]] = values
    _need(total is not None, "D15 count table: no total row")
    sums = {c: sum(table[s][src][c] for s in STRATA for src in SOURCES) for c in COLUMNS}
    _need(sums == total, "D15 count table: the total row is not the sum of the rows")
    return {"table": table, "total": total}


def by_stratum(table: Mapping) -> dict:
    """{column: {P, N, total}} of a D15-shaped table."""
    out = {}
    for c in COLUMNS:
        per = {s: sum(table[s][src][c] for src in SOURCES) for s in STRATA}
        out[c] = {**per, "total": sum(per.values())}
    return out


def cross_check_layers(table: Mapping, sizes: Mapping) -> None:
    """Refused unless the layer column of D15's table is, by stratum and source, the layer sizes recomputed from the
    unsealed verdicts file (``sizes``: {stratum: {source: count}})."""
    got = {s: {src: table[s][src]["layer"] for src in SOURCES} for s in STRATA}
    want = {s: {src: sizes.get(s, {}).get(src, 0) for src in SOURCES} for s in STRATA}
    extra = sorted(set(sizes) - set(STRATA)) + sorted(
        f"{s}/{src}" for s in sizes for src in sizes[s] if src not in SOURCES)
    _need(not extra, f"the verdicts file's layers have runs outside D15's strata and sources: {extra}")
    bad = [f"{s}/{src}" for s in STRATA for src in SOURCES if got[s][src] != want[s][src]]
    _need(not bad, f"D15's layer sizes are not the verdicts file's for {bad}: refused")


# ---------------------------------------------------------------------------------------------------------------
# WP10's layers (WP10-expert-v1 §3.3 as study/wp10/sample_pages.py reads it; WP10-expert-DEVIATIONS D2)

EVALUABLE: Final = ("pass", "fail", "infeasible_for_robot")  # not_evaluable, no_recorded_execution: no candidate
OVERALL: Final = (*EVALUABLE, "not_evaluable", "no_recorded_execution")


def wp10_stratum(verify_v3: object, eval_v4_overall: str) -> str | None:
    """P = verify_v3 passed and eval_v4 v1.0 did not (infeasible_for_robot counts as not passed), N = the reverse,
    else None; a run eval_v4 v1.0 judges not evaluable, or with no recorded execution, is no candidate (§3.2)."""
    if eval_v4_overall not in EVALUABLE:
        return None
    v3, e4 = verify_v3 == "pass", eval_v4_overall == "pass"
    return None if v3 == e4 else ("P" if v3 else "N")


def verdict_rows(raw: bytes) -> dict[str, dict]:
    """The rows of the verdicts file by run_id (each with its ``stratum``), after its schema checks."""
    try:
        doc = json.loads(raw)
    except ValueError:
        raise Wp10ExpertError("wp10_verdicts.json: not JSON") from None
    _need(isinstance(doc, Mapping) and doc.get("schema") == VERDICTS_SCHEMA and isinstance(doc.get("rows"), list),
          f"wp10_verdicts.json: not a {VERDICTS_SCHEMA} file")
    out: dict[str, dict] = {}
    for r in doc["rows"]:
        _need(isinstance(r, Mapping) and isinstance(r.get("run_id"), str), "wp10_verdicts.json: a row without run_id")
        _need(r["run_id"] not in out, f"wp10_verdicts.json: {r['run_id']} twice")
        _need(r.get("population") in ("old_run", "wp1_parent"), f"{r['run_id']}: population {r.get('population')!r}")
        _need(r.get("eval_v4_overall") in OVERALL, f"{r['run_id']}: eval_v4_overall {r.get('eval_v4_overall')!r}")
        _need(r.get("verify_v3_verdict") in ("pass", "fail", None), f"{r['run_id']}: verify_v3_verdict")
        out[r["run_id"]] = {"population": r["population"], "verify_v3_verdict": r["verify_v3_verdict"],
                            "eval_v4_overall": r["eval_v4_overall"],
                            "stratum": wp10_stratum(r["verify_v3_verdict"], r["eval_v4_overall"])}
    return out


# ---------------------------------------------------------------------------------------------------------------
# the review key


def _read_checked(data: Path, manifest: Mapping, name: str) -> tuple[bytes, str]:
    rel = f"data/{DATA_DIR}/{name}"
    entry = manifest.get(rel)
    _need(entry is not None, f"{rel}: not in the MANIFEST")
    raw = (data / DATA_DIR / name).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    _need(sha == entry["sha256"], f"{rel}: the copy does not have the sha256 the MANIFEST records")
    return raw, sha


def imported(data: Path) -> bool:
    """The 12/01 import has been made (any of its files exists; ``load_import`` refuses a partial one)."""
    return any((data / DATA_DIR / name).exists() for name in FILES)


def load_import(data: Path) -> tuple[dict, dict[str, dict]] | None:
    """(the ``review_v1.json`` block, the verdicts file's rows) from ``data/v4/wp10_counts/``; None before the import."""
    if not imported(data):
        return None
    missing = [name for name in FILES if not (data / DATA_DIR / name).exists()]
    _need(not missing, f"data/{DATA_DIR}: {missing} missing (the import writes all of {list(FILES)})")
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    raw = {name: _read_checked(data, manifest, name) for name in FILES}
    sampling = json.loads(raw[SAMPLING_FILE][0])
    # every warning, the import-time ones (WARN_FUTURE) too, is recomputed with the moment the import recorded, and
    # the whole record must be the recomputed one: make_all never reads the clock (A49, fix round 1).  One call; with
    # no valid moment it runs without one, so the D8 gate and the stops still come first (fix round 2)
    record = sampling.get("counts_check") if isinstance(sampling, Mapping) else None
    moment = _timestamp(record.get(IMPORT_NOW)) if isinstance(record, Mapping) else None
    counts = check_counts(json.loads(raw[COUNTS_FILE][0]), now=moment)
    _need(moment is not None, f"{SAMPLING_FILE}: counts_check.{IMPORT_NOW} is not the moment of the import (an ISO "
                              "timestamp with an offset)")
    _need(sampling.get("schema") == SAMPLING_SCHEMA, f"{SAMPLING_FILE}: schema is not {SAMPLING_SCHEMA}")
    _need(raw[VERDICTS_FILE][1] == PINS.verdicts, f"{VERDICTS_FILE}: not the pinned verdicts file")
    _need(sampling["inputs"]["counts"]["sha256"] == raw[COUNTS_FILE][1],
          f"{SAMPLING_FILE}: written with another counts.json")
    _need(sampling["inputs"]["verdicts"]["sha256"] == raw[VERDICTS_FILE][1],
          f"{SAMPLING_FILE}: written with another verdicts file")
    _need(record == counts_check_record(counts),
          f"{SAMPLING_FILE}: its record of the counts check is not this counts.json's")
    table = sampling["d15"]["table"]
    _need(sorted(table) == sorted(STRATA) and all(sorted(table[s]) == sorted(SOURCES) for s in STRATA),
          f"{SAMPLING_FILE}: the D15 table is not by stratum and source")
    _need(by_stratum(table)["layer"]["total"] == sampling["d15"]["total"]["layer"], f"{SAMPLING_FILE}: totals")
    rows = verdict_rows(raw[VERDICTS_FILE][0])
    block = {
        "registration": {"id": REGISTRATION_ID, "sha256": wp10.REGISTRATION_SHA256,
                         "deviations": sampling["inputs"]["wp10_deviations"]},
        "sources": {name: raw[name][1] for name in FILES},
        "counts": counts["counts"],
        "provenance": counts["provenance"],
        "counts_check": sampling["counts_check"],
        "warnings": [*counts["warnings"], *counts[IMPORT_WARNINGS]],
        "sampling": {"d15": sampling["d15"], "by_stratum": by_stratum(table),
                     "unrenderable": sampling["renders"]["unrenderable_layer_runs"],
                     "wp3_deviations": sampling["inputs"]["wp3_deviations"]},
        "numbers": expert_numbers(counts["counts"], table, counts["form_closed_at"]),
    }
    return block, rows


def counts_check_record(checked: Mapping) -> dict:
    """What the import records of ``check_counts`` in ``sampling.json`` (never in counts.json, the PM's bytes).
    ``import_warnings`` are the warnings that need the clock (``WARN_FUTURE``), ``import_now`` the moment they were
    computed for; ``load_import`` recomputes the whole record with that moment and compares it exactly."""
    return {"consistent": checked["consistent"], "early_count": checked["early_count"],
            "counted_at": checked["provenance"]["counted_at"], "form_closed_at": checked["form_closed_at"],
            "x5_cutoff": X5_CUTOFF.isoformat(), "warnings": list(checked["warnings"]),
            IMPORT_WARNINGS: list(checked[IMPORT_WARNINGS]), IMPORT_NOW: checked[IMPORT_NOW]}


def _date_text(day: _dt.date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def form_closed(form_closed_at: str) -> dict:
    """The close of the form (A49, WP10-expert-DEVIATIONS D9) from ``form_closed_at`` only: ``at`` the string as
    given, ``date`` the date in the timestamp's own offset ("25 November 2026"), ``offset`` ("UTC+11", "UTC+10:30",
    "UTC\u221205" with a real minus), ``date_aoe`` the date of the same moment at UTC-12 (anywhere on earth)."""
    at = _timestamp(form_closed_at)
    _need(at is not None, "form_closed_at is not an ISO timestamp with an offset (YYYY-MM-DDTHH:MM:SS+HH:MM)")
    minutes = int(at.utcoffset() / _dt.timedelta(minutes=1))
    hours, rest = divmod(abs(minutes), 60)
    offset = f"UTC{MINUS_SIGN if minutes < 0 else '+'}{hours:02d}" + (f":{rest:02d}" if rest else "")
    return {"at": form_closed_at, "date": _date_text(at.date()), "offset": offset,
            "date_aoe": _date_text(at.astimezone(AOE).date())}


def expert_numbers(counts: Mapping[str, int], table: Mapping, form_closed_at: str) -> dict:
    """What the ``WpTen*`` macros cite: the four counts (D8 item 3), the sampling totals of D15's table and the close
    of the form (``form_closed``, A49).  Every sent page is not adjudicated (D8 item 1, D16), so ``not_adjudicated``
    is the pages sent."""
    s = by_stratum(table)
    return {
        "experts": {k: counts[k] for k in COUNT_KEYS},
        "disagree_runs": s["layer"],
        "adjudication_pages": s["sent"]["total"],
        "not_adjudicated": s["sent"]["total"],
        "over_cap": s["over_cap"],
        "form_closed": form_closed(form_closed_at),
    }


# ---------------------------------------------------------------------------------------------------------------
# table Y


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return out + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def wp10_expert_tables_md(block: Mapping) -> list[str]:
    """Table Y: what WP10 reports after D8, the four counts, and the sampling totals by stratum."""
    c, n = block["counts"], block["numbers"]
    prov = block["provenance"]
    dev = block["registration"]["deviations"]
    out = ["", f"## Y. WP10 human review: the four counts and the sampling totals ({REGISTRATION_ID}, sha256 "
           f"{wp10.REGISTRATION_SHA256}, with {DEVIATIONS_FILE} " + ", ".join(dev["entries_used"]) + "; the file at "
           f"the import has {dev['bytes_at_import']} bytes, sha256 {dev['sha256_at_import']}; the file through D8 has "
           f"{PINS.deviations_prefix_bytes} bytes, sha256 {PINS.deviations_prefix_sha256})", "",
           "Fewer submissions came in time than section 7.3 requires (D8 item 5), and the form's first page says the "
           "answers may be reported in aggregate, so nothing of the responses is reported or coded (D8 items 1, 2): no "
           "option count, agreement, alpha, plurality, code, exclusion hit or background count, nothing per page. The four counts of D8 item 3 are the PM's (`counts.json`, given "
           f"by {prov['given_by']}, counted at {prov['counted_at']}; resting on " + ", ".join(
               prov["registration_entries"]) + "): agreed and withdrew as the user told the PM, on time and late "
           "counted by the PM from the response CSV's Timestamp column only. The response CSV and key_sealed.json are "
           "inputs of nothing here (D8 items 4, 6, 7). The form was closed no later than "
           f"{n['form_closed']['at']} (an upper bound: the form does not record when it was closed; WP10-expert-"
           f"DEVIATIONS D9), which is {n['form_closed']['date_aoe']} anywhere on earth.", ""]
    out += _md(["Agreed", "Withdrew", "Submitted in time (the before-exclusion version)",
                f"Late (X5, in no version; {LATE_REASON})"],
               [[c["agreed"], c["withdrew"], c["on_time"], c["late"]]])
    out += ["", "Warnings of the import (reported as given, not changed; PM R384 2): " + (
        "; ".join(block["warnings"]) if block["warnings"] else "none") + "."]
    dr, oc = n["disagree_runs"], n["over_cap"]
    sent = block["sampling"]["by_stratum"]["sent"]
    out += ["", "Sampling totals (WP10-expert-v1 §3.3), from the count table of WP3-analysis-DEVIATIONS D15 read "
            "through its prefix pin, the layer sizes checked against the unsealed verdicts file (sha256 "
            f"{PINS.verdicts}) by stratum and source. Every sent page is not adjudicated (D8 item 1; WP3-analysis-"
            "DEVIATIONS D16); P = verify_v3 passed and eval_v4 v1.0 did not, N = the reverse:", ""]
    out += _md(["Stratum", "Disagreement runs", "Pages sent, not adjudicated", "Not sent (over_cap)"],
               [[s, dr[s], sent[s], oc[s]] for s in STRATA] + [["total", dr["total"], sent["total"], oc["total"]]])
    return out + [""]
