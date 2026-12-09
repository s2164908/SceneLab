"""Synthetic stand-ins for the 12/01 WP10 import after WP10-expert-DEVIATIONS D8 (A48): a made-up table V, eight
made-up WP1 parents, a made-up verdicts file, a made-up D15-style count table and a made-up ``counts.json``.  Every
count here is invented for the tests and is not a count of the real review; the real files are checked only by the
private checks outside the repository.  Run ids start ``syn-``."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from analysis import wp3_old

JUDGES = ("verify_v3", "augmented", "eval_v4")

# Source (a): (run id, verify_v3 by the compared execution, augmented, eval_v4, verify_v3 by run status).  syn-a12 is
# a disagreement under table V's compared-execution reading only (both fail by run status, the c04/O1/22 case);
# syn-a13 is not evaluable for eval_v4 on both sides.
CLEAN = (("syn-a01", "pass", "fail", "fail", "pass"), ("syn-a02", "pass", "pass", "fail", "pass"),
         ("syn-a03", "pass", "pass", "fail", "pass"), ("syn-a04", "pass", "pass", "fail", "pass"),
         ("syn-a05", "pass", "fail", "fail", "pass"), ("syn-a06", "fail", "fail", "pass", "fail"),
         ("syn-a07", "fail", "pass", "pass", "fail"), ("syn-a08", "fail", "fail", "fail", "fail"),
         ("syn-a09", "fail", "fail", "fail", "fail"), ("syn-a10", "pass", "pass", "pass", "pass"),
         ("syn-a11", "pass", "pass", "pass", "pass"), ("syn-a12", "pass", "pass", "fail", "fail"),
         ("syn-a13", "pass", "pass", "not_evaluable", "pass"))
# The 8 parents (D2: 6 C-class, 2 known-error base): (base task id, known_error_base, verify_v3, augmented, eval_v4)
PARENTS = (("syn-p1", False, "pass", "fail", "fail"), ("syn-p2", False, "pass", "fail", "fail"),
           ("syn-p3", False, "pass", "pass", "fail"), ("syn-p4", False, "pass", "fail", "pass"),
           ("syn-p5", False, "pass", "pass", "pass"), ("syn-p6", False, "pass", "pass", "pass"),
           ("syn-b1", True, "pass", "fail", "fail"), ("syn-b2", True, "pass", "fail", "fail"))
# Known-error old runs: (run id, verify_v3 by run status, eval_v4)
KNOWN = (("syn-k1", "pass", "fail"), ("syn-k2", "pass", "fail"), ("syn-k3", "pass", "fail"), ("syn-k4", "fail", "pass"),
         ("syn-k5", "fail", "fail"))
DECK = ("syn-d1",)
SHARED_FAIL_RUN_STATUS = 7  # table V's run-status count, passed through as it is
# The D15-style table: (stratum, source) -> (sent, over_cap); the layer sizes are the verdicts file's (checked)
SENT_OVER = {("P", "clean"): (3, 2), ("N", "clean"): (1, 1), ("P", "parents"): (2, 1),
             ("P", "parents_known_base"): (0, 2), ("P", "known_errors"): (1, 2), ("N", "known_errors"): (1, 0)}
D15_LABELS = {"clean": "来源 (a)", "parents": "C 类父场景", "parents_known_base": "已知错误基底的父场景（D2）",
              "known_errors": "已知错误旧 run"}


def parent_run(base: str) -> str:
    return wp3_old.PARENT_RUN_ID.format(base=base, seed=11)


def _rate(verdicts: list[str]) -> dict:
    k, n = verdicts.count("fail"), verdicts.count("fail") + verdicts.count("pass")
    return {"k": k, "n": n, "rate": None if not n else round(k / n, 6), "wilson95": None if not n else [0.1, 0.9]}


def table_v() -> dict:
    """A table V with the fields post_adjudication and its Markdown read."""
    clean = [{"run_id": r, "key": f"syn/a/{r[-2:]}", "verify_v3": v3, "augmented": aug, "eval_v4": e4}
             for r, v3, aug, e4, _st in CLEAN]
    groups = {"both": {"judges": {j: {"matched": 1, "passed": 1, "judged": 4} for j in JUDGES}}}
    return {
        "population": {"clean": len(clean), "known_errors": len(KNOWN), "deck": len(DECK), "no_recorded_execution": 0,
                       "counted_runs": len(clean) + len(KNOWN) + len(DECK),
                       "with_recorded_execution": len(clean) + len(KNOWN) + len(DECK)},
        "known_errors": {"truth": {"both": len(KNOWN)}, "groups": groups,
                         "runs": [{"run_id": r, "key": f"syn/k/{r[-1]}", "eval_v4": e4} for r, _v3, e4 in KNOWN]},
        "false_alarms": {"clean_runs": clean,
                         "deck_runs": [{"run_id": r, "key": f"syn/d/{r[-1]}", "verify_v3": "fail", "augmented": "fail",
                                        "eval_v4": "fail"} for r in DECK],
                         "deck": {"judges": {j: _rate(["fail"] * len(DECK)) for j in JUDGES}},
                         "clean_failures_by_check": {"adjudication": {
                             "eval_v4_failures_shared_with_verify_v3": SHARED_FAIL_RUN_STATUS}}},
    }


def wp1_batch1() -> dict:
    """The parents' block of review_v1.json wp1_batch1 that ``wp3_old.parent_verdicts`` reads."""
    def chosen(i: int) -> list[dict]:
        return [{"base_task_id": b, "seed": 11, "known_error_base": kb, "verdict": v[i]} for b, kb, *v in PARENTS]

    return {"three_judges": {"verify_v3_c_parents": {"chosen": chosen(0)}}, "augmented": {"c_parents": {"chosen": chosen(1)}},
            "eval_v4": {"c_parents": {"chosen": chosen(2)}}}


def verdict_doc() -> dict:
    """The verdicts file (``wp10-verdicts/v1``): verify_v3 by run status, eval_v4 v1.0 overall."""
    rows = [{"run_id": r, "population": "old_run", "verify_v3_verdict": st, "eval_v4_overall": e4}
            for r, _v3, _aug, e4, st in CLEAN]
    rows += [{"run_id": parent_run(b), "population": "wp1_parent", "verify_v3_verdict": v3, "eval_v4_overall": e4}
             for b, _kb, v3, _aug, e4 in PARENTS]
    rows += [{"run_id": r, "population": "old_run", "verify_v3_verdict": v3, "eval_v4_overall": e4} for r, v3, e4 in KNOWN]
    rows += [{"run_id": r, "population": "old_run", "verify_v3_verdict": "fail", "eval_v4_overall": "fail"} for r in DECK]
    rows.append({"run_id": "syn-x1", "population": "old_run", "verify_v3_verdict": None,
                 "eval_v4_overall": "no_recorded_execution"})
    return {"schema": "wp10-verdicts/v1", "rows": rows}


def verdict_bytes(doc: dict | None = None) -> bytes:
    return (json.dumps(doc or verdict_doc(), indent=1, sort_keys=True) + "\n").encode("utf-8")


def layers() -> dict[tuple[str, str], list[str]]:
    """(stratum, source) -> the layer runs, from the layout (P = verify_v3 passed and eval_v4 did not, N = reverse)."""
    out: dict[tuple[str, str], list[str]] = {}
    for r, _v3, _aug, e4, st in CLEAN:
        if e4 in ("pass", "fail") and (st == "pass") != (e4 == "pass"):
            out.setdefault(("P" if st == "pass" else "N", "clean"), []).append(r)
    for b, kb, v3, _aug, e4 in PARENTS:
        if (v3 == "pass") != (e4 == "pass"):
            out.setdefault(("P" if v3 == "pass" else "N", "parents_known_base" if kb else "parents"), []).append(
                parent_run(b))
    for r, v3, e4 in KNOWN:
        if (v3 == "pass") != (e4 == "pass"):
            out.setdefault(("P" if v3 == "pass" else "N", "known_errors"), []).append(r)
    return out


def d15_table_lines(rows: dict | None = None, total: tuple[int, int, int] | None = None) -> list[str]:
    """The count table in D15's shape (two-space indent, D15's header and labels)."""
    lay = layers()
    rows = rows if rows is not None else {k: (len(lay.get(k, [])), *SENT_OVER[k]) for k in SENT_OVER}
    out = ["  | 层 | 来源 | 层的大小 | 送审 | `over_cap` |", "  |---|---|---|---|---|"]
    for (s, src), (n, sent, over) in rows.items():
        out.append(f"  | {s} | {D15_LABELS[src]} | {n} | {sent} | {over} |")
    if total is None:
        total = tuple(sum(v[i] for v in rows.values()) for i in range(3))
    out.append(f"  | 合计 | | {total[0]} | {total[1]} | {total[2]} |")
    return out


def wp3_deviations(table_lines: list[str] | None = None, d13_table: bool = True) -> tuple[bytes, int, str]:
    """(a synthetic WP3-analysis-DEVIATIONS.md, its prefix length through D15, the prefix's sha256): a D13 with a
    table of the same header that must not be read, a D15 with the table, a D16 after the prefix."""
    d13 = ["## D13，synthetic", "", "- a table D15 corrects:", "",
           "  | 层 | 来源 | 层的大小 | 送审 | `over_cap` |", "  |---|---|---|---|---|", "  | P | 父场景 | 9 | 9 | 0 |", ""]
    head = "\n".join(["# synthetic WP3 deviations", "", *(d13 if d13_table else []), "## D14，synthetic", "",
                      "## D15，synthetic", "", "- **更正后的计数表**:", "", *(table_lines or d15_table_lines()), "",
                      "- after the table", ""]).encode("utf-8")
    tail = "\n## D16，synthetic\n\n- appended later\n".encode("utf-8")
    return head + tail, len(head), hashlib.sha256(head).hexdigest()


def wp10_deviations(later: bool = True) -> tuple[bytes, int, str]:
    """(a synthetic WP10-expert-DEVIATIONS.md, its prefix through D8, the sha256): D8, then (``later``) the entry
    the PM appends on 12/01."""
    head = "# synthetic WP10 deviations\n\n## D7，synthetic\n\n## D8（synthetic, only counts）\n\n- text\n".encode("utf-8")
    tail = "\n## D9，synthetic 12/01 entry\n".encode("utf-8") if later else b""
    return head + tail, len(head), hashlib.sha256(head).hexdigest()


def counts_doc(**changes: object) -> dict:
    """A synthetic ``counts.json`` (``wp10-counts/v2``, A49): the form closed early (WP10-expert-DEVIATIONS D9), so
    no submission is late; ``form_closed_at`` and ``counted_at`` are made-up moments, not the real ones."""
    doc = {"schema": "wp10-counts/v2", "agreed": 7, "withdrew": 3, "on_time": 2, "late": 0,
           "form_closed_at": "2026-11-25T18:00:00+11:00",
           "provenance": {"given_by": "PM", "counted_at": "2026-12-02T09:30:00+11:00",
                          "registration_entries": ["WP10-expert-DEVIATIONS D8", "WP10-expert-DEVIATIONS D9"],
                          "sources": {"agreed": {"by": "user", "record": "synthetic, as U155"},
                                      "withdrew": {"by": "user", "record": "synthetic, as U155"},
                                      "on_time": {"by": "pm_timestamp_column", "record": "synthetic Timestamp count"},
                                      "late": {"by": "pm_timestamp_column", "record": "synthetic Timestamp count"}}}}
    for key, value in changes.items():
        if key.startswith("provenance."):
            doc["provenance"][key.removeprefix("provenance.")] = value
        else:
            doc[key] = value
    return doc


def renders_doc(bad: str | None = None) -> dict:
    rows = [{"run_id": r["run_id"], "render_status": "failed" if r["run_id"] == bad else "ok"}
            for r in verdict_doc()["rows"]]
    return {"schema": "wp10-renders/v1", "rows": rows}


def write_root(root: Path) -> None:
    """A repository root with what the import reads of it: data/derived/review_v1.json and data/MANIFEST.json."""
    (root / "data/derived").mkdir(parents=True, exist_ok=True)
    review = {"wp3_old_runs": table_v(), "wp1_batch1": wp1_batch1()}
    (root / "data/derived/review_v1.json").write_text(json.dumps(review), encoding="utf-8")
    (root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": {}}), encoding="utf-8")
