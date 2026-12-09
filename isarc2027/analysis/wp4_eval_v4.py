"""WP4 rebuilds scored by eval_v4 v1.1 (A18, PM R207; not registered; supplementary): ``review_v1.json`` key
``wp4_eval_v4``, tables H‴ (before the fix, after table H″) and P⁗′ (after the fix, after table P⁗).

Neither WP4 registration (WP4-before.md, WP4-after.md) nor WP3-analysis-v1 has a rule for these rebuilds; the
definitions below were written into the Lane A ledger at ``DEFINITIONS_FIXED_AT``, before anyone in Lane A looked at
an eval_v4 WP4 result, and are applied as written.

* **Unit.** Per phase (before, after) the counted launches = Lane D's adapted MANIFEST ``records`` (70 candidates x
  10 rounds), imported by ``analysis/export_wp4_eval_v4.py`` into ``data/v4/wp4_eval_v4/launches.csv``; excluded
  launches are not scored and not counted (PM R197 E). eval_v4's verdict of a launch = the ``overall`` of the role
  ``selected`` result for that (run_id, round). ``gen0`` results are never read: for 66 runs gen0 duplicates the
  launch, for the 4 evolved runs it is the archived dev gen0 (SCORING-CONTRACT.md). Every counted launch must have
  exactly one row, else ``Wp4EvalV4Error``.
* **Item 1, stability across rebuilds (per candidate).** k = launches with overall PASS (eval_v4 writes ``pass``);
  n = launches with overall PASS or FAIL; every other value counted per value, apart, not in n. Majority: WP4-before's
  rule (PASS if 2k > n, FAIL if 2k < n, TIE otherwise), ``none`` when n = 0. Class: ``flipping`` when 0 < k < n;
  else ``stable`` when n >= 1 and no other value; else ``other`` (n = 0, or other values present). Beside it the
  candidate's registered verify_v3 k/n (``wp4_before`` / ``wp4_after`` candidates) and T (WP4-after.md 6.1: distinct
  tuples of the trajectories of all arms over the counted launches; before from ``wp4_after.candidates[].before.T``,
  after from ``wp4_after.candidates[].T``).
* **Item 2, agreement matrices.** (a) per launch: rows = the launch's own verify_v3 verdict from D's record
  (``passed`` -> PASS, ``failed`` -> FAIL, other values as they are), columns = eval_v4 ``overall`` (PASS, FAIL,
  unconfirmable, not_evaluable, other values as they are). (b) per candidate: rows = verify_v3 majority over the
  same record verdicts, columns = eval_v4 majority (PASS, FAIL, TIE, none).
* **Item 3, named candidates.** The 7 candidates that flipped before the fix (``wp4_after.before_flip_run_ids``,
  registered section 6.5) and the 5 car candidates of R184 (``CAR_R184``). Per candidate and phase: eval_v4 k/n,
  other values, majority; verify_v3 k/n and T; and eval_v4 v1.0's ``overall`` on the dev run (archive reference).
  ``data/v4/eval_v4_dev_v1_0`` (A15) holds the edge gaps only, so by the controller's ruling the value comes from
  its source ``eval_v4_runs.csv`` (A15's pinned sha256), the row eval_v4 scored by WP10 section 3.2 (selected or
  final, else gen0), imported for the named runs only into ``data/v4/wp4_eval_v4/dev_v1_0_overall.csv``; the import
  must hold exactly the named run ids.
* **T.** The registered ``wp4_before`` has only the hazard arm's T (``distinct_trajectory``); both phases here use
  the all-arm T of WP4-after.md 6.1.
* **Cross-checks (listed, not decided).** Every launch's verify_v3 verdict in D's record against the registered
  per-launch ``passed`` of ``data/v4/wp4_before`` / ``wp4_after`` ``launches.csv``; D's counted set (run_id, round,
  attempt) and excluded set (with the exclusion) against the registered ones. A registered row that is neither
  counted nor carries an exclusion is refused (run id, round), not dropped.
* **Converter.** The scoring is written "eval_v4 v1.1 + converter 251f9dd" (PM R197). The exporter checks the
  converter commit the adapted MANIFEST records (0be49dc) and that the pinned SCORING-CONTRACT.md names 251f9dd and
  says the two give the same outputs; that 0be49dc is an ancestor of 251f9dd was checked once by hand with git
  (A18), the code does not check it.

Descriptive counts only; no paper macros. Registered outputs are read, never changed.
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

LABEL: Final = "not registered; supplementary"
APPROVAL: Final = "PM R207"
SCORING: Final = "eval_v4 v1.1 + converter 251f9dd"
DEFINITIONS_FIXED_AT: Final = "2026-11-12 10:23:31 +1100"
IMPORT_DIR: Final = "data/v4/wp4_eval_v4"
REGISTERED_LAUNCHES: Final = {"before": "data/v4/wp4_before/launches.csv", "after": "data/v4/wp4_after/launches.csv"}
PHASES: Final = ("before", "after")
CANDIDATES: Final = 70
ROUNDS: Final = 10
CAR_R184: Final = ("8d523aa7", "a674f76b", "b22676b3", "98b15a91", "ee096e4a")  # R184, in its order
LAUNCH_FIELDS: Final = ("phase", "run_id", "round", "attempt", "experiment", "exec_index", "overall", "selected_json",
                        "selected_json_sha256", "verify_v3_status", "record_sha256")
EXCLUDED_FIELDS: Final = ("phase", "run_id", "round", "attempt", "status", "exclusion")
EVAL_V4_NAMES: Final = {"pass": "PASS", "fail": "FAIL"}
VERIFY_V3_NAMES: Final = {"passed": "PASS", "failed": "FAIL"}
EVAL_V4_COLUMNS: Final = ("PASS", "FAIL", "unconfirmable", "not_evaluable")
VERIFY_V3_ROWS: Final = ("PASS", "FAIL")
MAJORITIES: Final = ("PASS", "FAIL", "TIE", "none")
CLASSES: Final = ("stable", "flipping", "other")
SECTION: Final = {"before": "H‴", "after": "P⁗′"}  # H‴ after H″; P⁗′ after P⁗
TITLE: Final = {"before": 'WP4 "before the fix"', "after": 'WP4 "after the fix"'}
ROLE_NOTE: Final = ("role selected only: one selected result per counted launch, the launch's own evidence "
                    "(SCORING-CONTRACT.md)")
GEN0_NOTE: Final = ("gen0 ignored: for 66 runs it duplicates the launch (same evidence, would count it twice); for "
                    "the 4 evolved runs (3ba031d8, 4daea7a5, 8d523aa7, b22676b3) it is the archived dev gen0, not a "
                    "WP4 result (SCORING-CONTRACT.md)")
DEV_FIELDS: Final = ("run_id", "experiment", "role", "exec_index", "overall")
DEV_SOURCE_SHA256: Final = "b9559882338620a5f1d42097771a933bafb544ff8e34ac7e1c883438f6b2b28d"  # A15's pin
DEV_V1_0_NOTE: Final = (f"eval_v4 1.0.0 on the dev run, `overall` of the execution eval_v4 scored (WP10 3.2: role "
                        f"selected or final, else gen0) from its eval_v4_runs.csv (sha256 {DEV_SOURCE_SHA256[:16]}..., "
                        "A15's pin; A15's edge-gap import has no verdicts), imported for these 12 runs into "
                        "data/v4/wp4_eval_v4/dev_v1_0_overall.csv; one value per run, the same in both phases")


class Wp4EvalV4Error(ValueError):
    """The import or the registered inputs do not fit the fixed definitions."""


def _rows(text: str, fields: Sequence[str], name: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(text))
    if tuple(reader.fieldnames or ()) != tuple(fields):
        raise Wp4EvalV4Error(f"{name}: columns {reader.fieldnames}, not {list(fields)}")
    return list(reader)


def _int(value: str, name: str) -> int:
    if not value.isdigit():
        raise Wp4EvalV4Error(f"{name}: {value!r} is not a non-negative integer")
    return int(value)


def parse_launches(text: str, run_ids: Sequence[str]) -> dict[str, dict[tuple[str, int], dict]]:
    """``launches.csv`` by phase and (run_id, round): every one of ``run_ids`` x rounds 1..ROUNDS once per phase."""
    out: dict[str, dict[tuple[str, int], dict]] = {p: {} for p in PHASES}
    for i, row in enumerate(_rows(text, LAUNCH_FIELDS, "launches.csv"), 2):
        where = f"launches.csv line {i}"
        if row["phase"] not in out:
            raise Wp4EvalV4Error(f"{where}: phase {row['phase']!r}")
        slot = (row["run_id"], _int(row["round"], where))
        if slot in out[row["phase"]]:
            raise Wp4EvalV4Error(f"{where}: a second selected result for {row['phase']} {slot}")
        if not row["overall"]:
            raise Wp4EvalV4Error(f"{where}: no overall")
        if not row["verify_v3_status"]:
            raise Wp4EvalV4Error(f"{where}: no verify_v3 status")
        out[row["phase"]][slot] = {**row, "round": slot[1], "attempt": _int(row["attempt"], where)}
    want = {(r, n) for r in run_ids for n in range(1, ROUNDS + 1)}
    for phase, slots in out.items():
        missing, extra = sorted(want - set(slots)), sorted(set(slots) - want)
        if missing:
            raise Wp4EvalV4Error(f"{phase}: no selected result for {len(missing)} counted launches, the first "
                                 f"{missing[0]}")
        if extra:
            raise Wp4EvalV4Error(f"{phase}: a result for {extra[0]}, not a counted launch of the 70 candidates")
    return out


def majority(k: int, n: int) -> str:
    """WP4-before's majority rule over n PASS-or-FAIL verdicts; ``none`` when there is none."""
    if n == 0:
        return "none"
    return "PASS" if 2 * k > n else ("FAIL" if 2 * k < n else "TIE")


def stability_class(k: int, n: int, others: Mapping[str, int]) -> str:
    """Item 1: ``flipping`` (0 < k < n), ``stable`` (n >= 1, k = 0 or n, no other value) or ``other``."""
    if 0 < k < n:
        return "flipping"
    if n >= 1 and not any(others.values()):
        return "stable"
    return "other"


def tally(verdicts: Sequence[str]) -> dict:
    """k, n, the other values' counts (sorted), the majority and the class of a candidate's eval_v4 verdicts
    (already named: PASS / FAIL / other values as they are)."""
    k = sum(v == "PASS" for v in verdicts)
    n = sum(v in ("PASS", "FAIL") for v in verdicts)
    others = dict(sorted(Counter(v for v in verdicts if v not in ("PASS", "FAIL")).items()))
    return {"k": k, "n": n, "others": others, "majority": majority(k, n), "class": stability_class(k, n, others)}


def _named(value: str, names: Mapping[str, str]) -> str:
    return names.get(value, value)


def matrix(pairs: Sequence[tuple[str, str]], rows: Sequence[str], columns: Sequence[str]) -> dict:
    """Cells counting (row, column) pairs; values outside ``rows`` / ``columns`` are added after them, sorted."""
    row_names = list(rows) + sorted({r for r, _ in pairs} - set(rows))
    col_names = list(columns) + sorted({c for _, c in pairs} - set(columns))
    count = Counter(pairs)
    return {"rows": row_names, "columns": col_names,
            "cells": [[count[(r, c)] for c in col_names] for r in row_names], "total": len(pairs)}


def _registered_rows(text: str, name: str) -> tuple[dict, set]:
    """The registered launch table's counted rows {(run_id, round, attempt): passed} and excluded rows
    {(run_id, round, attempt, exclusion)}."""
    counted, excluded = {}, set()
    for i, row in enumerate(csv.DictReader(io.StringIO(text)), 2):
        key = (row["run_id"], _int(row["round"], f"{name} line {i}"), _int(row["attempt"], f"{name} line {i}"))
        if row["counted"] == "True":
            if row["passed"] not in ("True", "False"):
                raise Wp4EvalV4Error(f"{name} line {i}: passed {row['passed']!r}")
            counted[key] = row["passed"] == "True"
        elif row["counted"] == "False":
            if not row["exclusion"]:
                raise Wp4EvalV4Error(f"{name} line {i}: run {key[0]} round {key[1]} (attempt {key[2]}) is neither "
                                     "counted nor excluded (empty exclusion)")
            excluded.add((*key, row["exclusion"]))
        else:
            raise Wp4EvalV4Error(f"{name} line {i}: counted {row['counted']!r}")
    return counted, excluded


def crosscheck(launches: Mapping[tuple[str, int], Mapping], excluded: Sequence[Mapping], registered: str,
               name: str) -> dict:
    """Item 3 of the deliverable: the lists of differences between D's batch and the registered launch table."""
    counted, reg_excluded = _registered_rows(registered, name)
    ours = {(r["run_id"], r["round"], r["attempt"]): r for r in launches.values()}
    verdicts = []
    for key in sorted(set(ours) & set(counted)):
        status = ours[key]["verify_v3_status"]
        if status not in VERIFY_V3_NAMES or (status == "passed") != counted[key]:
            verdicts.append({"run_id": key[0], "round": key[1], "attempt": key[2], "record": status,
                             "registered_passed": counted[key]})
    d_excluded = {(x["run_id"], int(x["round"]), int(x["attempt"]), x["exclusion"]) for x in excluded}
    return {
        "verdict_differences": verdicts,
        "verdicts_compared": len(set(ours) & set(counted)),
        "counted_only_in_d": [list(k) for k in sorted(set(ours) - set(counted))],
        "counted_only_registered": [list(k) for k in sorted(set(counted) - set(ours))],
        "excluded_d": len(d_excluded),
        "excluded_registered": len(reg_excluded),
        "excluded_only_in_d": [list(k) for k in sorted(d_excluded - reg_excluded)],
        "excluded_only_registered": [list(k) for k in sorted(reg_excluded - d_excluded)],
    }


def _registered_candidates(wp4_before: Mapping, wp4_after: Mapping) -> tuple[list[str], dict, dict]:
    """The 70 run ids (table H's order), and per phase the registered verify_v3 k/n and T of every candidate."""
    before = {c["run_id"]: c for c in wp4_before["candidates"]}
    after = {c["run_id"]: c for c in wp4_after["candidates"]}
    run_ids = [c["run_id"] for c in wp4_before["candidates"]]
    if len(run_ids) != CANDIDATES or set(before) != set(after) or len(before) != CANDIDATES:
        raise Wp4EvalV4Error("the registered wp4_before / wp4_after candidates are not the same 70")
    registered = {
        "before": {r: {"k": before[r]["k_pass"], "n": before[r]["n"], "T": after[r]["before"]["T"]} for r in run_ids},
        "after": {r: {"k": after[r]["k_pass"], "n": after[r]["n"], "T": after[r]["T"]} for r in run_ids},
    }
    info = {r: {"source": before[r]["source"], "capability": before[r]["capability"], "group": before[r]["group"]}
            for r in run_ids}
    return run_ids, registered, info


def named_run_ids(wp4_after: Mapping, run_ids: Sequence[str], info: Mapping) -> dict:
    """Item 3: the 7 flipped-before-the-fix run ids (registered) and the 5 R184 car run ids (prefix -> run id)."""
    flipped = list(wp4_after["before_flip_run_ids"])
    if len(flipped) != 7 or not set(flipped) <= set(run_ids):
        raise Wp4EvalV4Error(f"wp4_after.before_flip_run_ids is not 7 of the 70 candidates: {flipped}")
    car = []
    for prefix in CAR_R184:
        hits = [r for r in run_ids if r.startswith(f"s31-{prefix}")]
        if len(hits) != 1:
            raise Wp4EvalV4Error(f"R184 car candidate {prefix}: {len(hits)} matching candidates")
        if info[hits[0]]["group"] != "car":
            raise Wp4EvalV4Error(f"R184 car candidate {hits[0]} is in group {info[hits[0]]['group']!r}")
        car.append(hits[0])
    return {"flipped_before_fix": flipped, "car_r184": car}


def parse_dev(text: str, named: Sequence[str]) -> dict[str, dict]:
    """``dev_v1_0_overall.csv`` by run_id: exactly the named run ids, once each, with a role and an overall."""
    out: dict[str, dict] = {}
    for i, row in enumerate(_rows(text, DEV_FIELDS, "dev_v1_0_overall.csv"), 2):
        where = f"dev_v1_0_overall.csv line {i}"
        if row["run_id"] in out:
            raise Wp4EvalV4Error(f"{where}: run {row['run_id']} twice")
        if row["role"] not in ("selected", "final", "gen0") or not row["overall"]:
            raise Wp4EvalV4Error(f"{where}: role {row['role']!r}, overall {row['overall']!r}")
        out[row["run_id"]] = {"overall": row["overall"], "role": row["role"],
                              "exec_index": _int(row["exec_index"], where)}
    if sorted(out) != sorted(set(named)):
        raise Wp4EvalV4Error(f"dev_v1_0_overall.csv: runs {sorted(out)} are not the named {sorted(set(named))}")
    return out


def phase_summary(launches: Mapping[tuple[str, int], Mapping], run_ids: Sequence[str],
                  registered: Mapping, info: Mapping) -> dict:
    per_launch = [(_named(r["verify_v3_status"], VERIFY_V3_NAMES), _named(r["overall"], EVAL_V4_NAMES))
                  for _, r in sorted(launches.items())]
    candidates = []
    for run_id in run_ids:
        rows = [launches[(run_id, n)] for n in range(1, ROUNDS + 1)]
        ev = tally([_named(r["overall"], EVAL_V4_NAMES) for r in rows])
        v3 = tally([_named(r["verify_v3_status"], VERIFY_V3_NAMES) for r in rows])
        candidates.append({
            "run_id": run_id, **info[run_id], "eval_v4": ev,
            "verify_v3_record": {"k": v3["k"], "n": v3["n"], "others": v3["others"], "majority": v3["majority"]},
            "verify_v3_registered": dict(registered[run_id]),
        })
    classes = Counter(c["eval_v4"]["class"] for c in candidates)
    stable = [c["eval_v4"] for c in candidates if c["eval_v4"]["class"] == "stable"]
    values = Counter(r["overall"] for r in launches.values())
    return {
        "launches": len(launches),
        "overall_values": dict(sorted(values.items())),
        "classes": {c: classes[c] for c in CLASSES},
        "stable_all_pass": sum(t["k"] == t["n"] for t in stable),
        "stable_all_fail": sum(t["k"] == 0 for t in stable),
        "matrix_launch": matrix(per_launch, VERIFY_V3_ROWS, EVAL_V4_COLUMNS),
        "matrix_candidate": matrix(
            [(c["verify_v3_record"]["majority"], c["eval_v4"]["majority"]) for c in candidates], MAJORITIES, MAJORITIES),
        "candidates": candidates,
    }


def wp4_eval_v4_summary(data: Path, wp4_before: Mapping, wp4_after: Mapping) -> dict:
    """``review_v1.json`` key ``wp4_eval_v4`` from the import under ``data`` (``<root>/data``) and the registered
    summaries ``wp4_before`` / ``wp4_after`` (already computed by ``analysis.review_v1``)."""
    data_root = data.parent
    try:
        launches_text = (data_root / IMPORT_DIR / "launches.csv").read_text(encoding="utf-8")
        excluded_text = (data_root / IMPORT_DIR / "excluded.csv").read_text(encoding="utf-8")
        dev_text = (data_root / IMPORT_DIR / "dev_v1_0_overall.csv").read_text(encoding="utf-8")
        registered_text = {p: (data_root / f).read_text(encoding="utf-8") for p, f in REGISTERED_LAUNCHES.items()}
    except OSError as error:
        raise Wp4EvalV4Error(f"cannot read the import ({error})") from None
    run_ids, registered, info = _registered_candidates(wp4_before, wp4_after)
    launches = parse_launches(launches_text, run_ids)
    excluded = _rows(excluded_text, EXCLUDED_FIELDS, "excluded.csv")
    if any(x["phase"] not in PHASES for x in excluded):
        raise Wp4EvalV4Error("excluded.csv: unknown phase")
    named = named_run_ids(wp4_after, run_ids, info)
    dev = parse_dev(dev_text, [*named["flipped_before_fix"], *named["car_r184"]])
    phases = {}
    for phase in PHASES:
        summary = phase_summary(launches[phase], run_ids, registered[phase], info)
        reg_majority = {c["run_id"]: c["majority"] for c in
                        (wp4_before if phase == "before" else wp4_after)["candidates"]}
        summary["registered_majority_differences"] = [
            {"run_id": c["run_id"], "record": c["verify_v3_record"]["majority"], "registered": reg_majority[c["run_id"]]}
            for c in summary["candidates"] if c["verify_v3_record"]["majority"] != reg_majority[c["run_id"]]]
        summary["excluded"] = sum(x["phase"] == phase for x in excluded)
        summary["crosscheck"] = crosscheck(launches[phase], [x for x in excluded if x["phase"] == phase],
                                           registered_text[phase], REGISTERED_LAUNCHES[phase])
        by_id = {c["run_id"]: c for c in summary["candidates"]}
        summary["named"] = [
            {"run_id": r, "why": why, "group": info[r]["group"], "eval_v4": by_id[r]["eval_v4"],
             "verify_v3_registered": by_id[r]["verify_v3_registered"], "eval_v4_v1_0_dev": dev[r]}
            for why, ids in (("flipped before the fix", named["flipped_before_fix"]), ("car, R184", named["car_r184"]))
            for r in ids]
        phases[phase] = summary
    return {
        "label": LABEL,
        "approval": APPROVAL,
        "scoring": SCORING,
        "definitions_fixed_at": DEFINITIONS_FIXED_AT,
        "role": ROLE_NOTE,
        "gen0": GEN0_NOTE,
        "named_run_ids": named,
        "eval_v4_v1_0_dev_overall": DEV_V1_0_NOTE,
        "tables": dict(SECTION),
        "phases": phases,
    }


# ---------- Markdown ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _others(others: Mapping[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in others.items()) or "---"


def _matrix_md(m: Mapping, corner: str) -> list[str]:
    return _md([corner, *m["columns"], "Total"],
               [[r, *cells, sum(cells)] for r, cells in zip(m["rows"], m["cells"])]
               + [["Total", *(sum(col) for col in zip(*m["cells"])), m["total"]]])


def _list(items: Sequence[Sequence[object]]) -> str:
    return "; ".join(" ".join(map(str, x)) for x in items) or "none"


def wp4_eval_v4_tables_md(doc: Mapping, phase: str) -> list[str]:
    """Table H‴ (``phase`` before, placed after H″) or P⁗′ (after, placed after P⁗)."""
    p = doc["phases"][phase]
    title = TITLE[phase]
    values = ", ".join(f"`{k}` {v}" for k, v in p["overall_values"].items())
    out = ["", f"## {SECTION[phase]}. {title} scored by eval_v4 v1.1 ({LABEL})", "",
           f"{doc['label'].capitalize()} ({doc['approval']}). Scoring: {doc['scoring']}. Unit: the {p['launches']} "
           f"counted launches of Lane D's adapted batch (70 candidates x {ROUNDS} rounds; {p['excluded']} excluded "
           f"launches not scored, not counted); eval_v4's verdict of a launch = `overall` of its `selected` result, "
           f"{doc['role']}. {doc['gen0'][0].upper()}{doc['gen0'][1:]}. The definitions were fixed in the Lane A ledger "
           f"at {doc['definitions_fixed_at']}, before anyone in Lane A looked at an eval_v4 WP4 result. `overall` "
           f"values found: "
           f"{values} (eval_v4 writes `pass` / `fail`; shown as PASS / FAIL). Counts only.", "",
           "Item 1, stability across rebuilds: candidates per class (k = launches PASS, n = PASS or FAIL; stable: "
           "n >= 1, k = 0 or k = n, no other value; flipping: 0 < k < n, even when other values are present too; "
           "other: n = 0, or k = 0 or k = n with other values present).", ""]
    cls = p["classes"]
    out += _md(["Class", "Candidates"],
               [["stable, k = n (all PASS)", p["stable_all_pass"]], ["stable, k = 0 (all FAIL)", p["stable_all_fail"]],
                ["flipping", cls["flipping"]], ["other", cls["other"]],
                ["total", sum(cls.values())]])
    out += ["", "Item 2 (a), per launch: rows = the launch's own verify_v3 verdict (D's record: passed = PASS, "
            "failed = FAIL), columns = eval_v4 `overall`; cells = launches.", ""]
    out += _matrix_md(p["matrix_launch"], "verify_v3 \\ eval_v4")
    out += ["", "Item 2 (b), per candidate: rows = verify_v3 majority over the same record verdicts, columns = "
            "eval_v4 majority (WP4-before's rule: PASS if 2k > n, FAIL if 2k < n, TIE at exactly half; none when "
            "n = 0); cells = candidates.", ""]
    out += _matrix_md(p["matrix_candidate"], "verify_v3 \\ eval_v4")
    out += ["", "Item 3, named candidates: the 7 that flipped before the fix (table P″, registered WP4-after.md 6.5) "
            "and the 5 car candidates of R184. verify_v3 k/n and T (all arms, WP4-after.md 6.1) are the registered "
            f"ones. eval_v4 v1.0 dev overall: {doc['eval_v4_v1_0_dev_overall']} (eval_v4 writes `pass` / `fail`, "
            "shown as PASS / FAIL; the scored role in brackets). T: the registered `wp4_before` has only the hazard "
            "arm's T; both phases here use the all-arm T of WP4-after.md 6.1.", ""]
    out += _md(["Run", "Named as", "eval_v4 k/n", "Other values", "eval_v4 majority", "verify_v3 k/n", "T",
                "eval_v4 v1.0 dev overall"],
               [[x["run_id"], x["why"], f"{x['eval_v4']['k']}/{x['eval_v4']['n']}", _others(x["eval_v4"]["others"]),
                 x["eval_v4"]["majority"], f"{x['verify_v3_registered']['k']}/{x['verify_v3_registered']['n']}",
                 x["verify_v3_registered"]["T"],
                 f"{_named(x['eval_v4_v1_0_dev']['overall'], EVAL_V4_NAMES)} ({x['eval_v4_v1_0_dev']['role']})"]
                for x in p["named"]])
    out += ["", "Item 1 per candidate (table H's order), with the registered verify_v3 k/n and T (all arms, "
            "WP4-after.md 6.1) beside it:", ""]
    out += _md(["Run", "Group", "Capability", "eval_v4 k/n", "Other values", "eval_v4 majority", "Class",
                "verify_v3 k/n", "T"],
               [[c["run_id"], c["group"], c["capability"], f"{c['eval_v4']['k']}/{c['eval_v4']['n']}",
                 _others(c["eval_v4"]["others"]), c["eval_v4"]["majority"], c["eval_v4"]["class"],
                 f"{c['verify_v3_registered']['k']}/{c['verify_v3_registered']['n']}", c["verify_v3_registered"]["T"]]
                for c in p["candidates"]])
    x = p["crosscheck"]
    out += ["", f"Cross-checks, listed (not decided): the verify_v3 verdict in D's record against the registered "
            f"per-launch verdict (`{REGISTERED_LAUNCHES[phase]}`), {x['verdicts_compared']} launches compared, "
            f"differences: {_list([[d['run_id'], 'round', d['round'], 'record', d['record'], 'registered passed', d['registered_passed']] for d in x['verdict_differences']])}. "
            f"Counted launches (run_id, round, attempt) only in D's batch: {_list(x['counted_only_in_d'])}; only in "
            f"the registered table: {_list(x['counted_only_registered'])}. Excluded: D {x['excluded_d']}, registered "
            f"{x['excluded_registered']}; only in D: {_list(x['excluded_only_in_d'])}; only registered: "
            f"{_list(x['excluded_only_registered'])}. verify_v3 majority from D's records against the registered "
            f"majority, differences: "
            f"{_list([[d['run_id'], d['record'], d['registered']] for d in p['registered_majority_differences']])}."]
    return out
