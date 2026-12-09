"""Score a filled author-check answer sheet against the census rules (``data/v4/census/RULES.md`` section 5).

The page -> run mapping is recomputed from ``census.json`` and the seed (``study.author_check.sample.draw``); no key
file is read.  Question 1 is compared with rule 4 (``是`` agrees with rule 4 not hit, ``否`` with rule 4 hit);
question 2 with the table half of rule 5 only (``是`` agrees with the table top inside its range, ``否`` with it
outside; the deck is not compared).  Counted separately, never as agreement or disagreement: the answers ``看不出``
and ``不适用``, and pages on which the rule gives no result for the question (the rule is not applicable to the task,
not evaluable, or, for question 2, the table has no top height).  Question 3 is tabulated with its notes.  This is
the author's own check, not an independent expert's, and the output says so.

The sheet must have the header ``page,q1,q2,q3,q3_note`` and one row for each page 1..N; q1 and q2 must be one of
是 / 否 / 看不出 / 不适用 and q3 one of 是 / 否 / 看不出.  Anything else is refused with the list of problems
(exit status 2).  The sheet is read as UTF-8 (with or without BOM), else as GB18030 (a sheet Excel saved in the
Chinese ANSI code page); the encoding used is reported.

    uv run python -m study.author_check.score FILLED.csv [--out PATH]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from study.author_check import sample as S

YES, NO, CANNOT_TELL, NOT_APPLICABLE = "是", "否", "看不出", "不适用"
Q12_VALUES: Final = (YES, NO, CANNOT_TELL, NOT_APPLICABLE)
Q3_VALUES: Final = (YES, NO, CANNOT_TELL)
HEADER: Final = ("page", "q1", "q2", "q3", "q3_note")
SCHEMA: Final = "isarc27-author-check-score/v1"
ANSWER_KEYS: Final = {YES: "yes", NO: "no", CANNOT_TELL: "cannot_tell", NOT_APPLICABLE: "not_applicable"}


class SheetError(ValueError):
    def __init__(self, problems: Sequence[str]):
        super().__init__("; ".join(problems))
        self.problems = list(problems)


def decode(raw: bytes) -> tuple[str, str]:
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("gb18030"), "gb18030"
    except UnicodeDecodeError as error:
        raise SheetError([f"the file is neither UTF-8 nor GB18030 text ({error})"]) from None


def read_sheet(text: str, n_pages: int) -> dict[int, dict[str, str]]:
    """page -> {q1, q2, q3, q3_note}; raises SheetError listing every problem."""
    rows = [r for r in csv.reader(io.StringIO(text))]
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()  # trailing empty lines
    if not rows:
        raise SheetError(["the file is empty"])
    header = tuple(c.strip() for c in rows[0])
    if header != HEADER:
        raise SheetError([f"header is {list(header)}, expected {list(HEADER)}"])
    problems, out = [], {}
    for line, cells in enumerate(rows[1:], start=2):
        if not any(c.strip() for c in cells):
            problems.append(f"line {line}: empty row")
            continue
        if len(cells) != len(HEADER):
            problems.append(f"line {line}: {len(cells)} columns, expected {len(HEADER)}")
            continue
        page_text, q1, q2, q3, note = (c.strip() for c in cells)
        try:
            page = int(page_text)
        except ValueError:
            problems.append(f"line {line}: page {page_text!r} is not a number")
            continue
        if not 1 <= page <= n_pages:
            problems.append(f"line {line}: page {page} is not a page of the pack (1..{n_pages})")
            continue
        if page in out:
            problems.append(f"line {line}: page {page} appears twice")
            continue
        for name, value, allowed in (("q1", q1, Q12_VALUES), ("q2", q2, Q12_VALUES), ("q3", q3, Q3_VALUES)):
            if value not in allowed:
                shown = "empty" if not value else repr(value)
                problems.append(f"page {page}: {name} is {shown}, expected one of {' / '.join(allowed)}")
        out[page] = {"q1": q1, "q2": q2, "q3": q3, "q3_note": note}
    missing = [p for p in range(1, n_pages + 1) if p not in out]
    if missing:
        problems.append(f"pages missing: {missing}")
    if problems:
        raise SheetError(problems)
    return out


# ---- the rule side of each question ---------------------------------------------------------------------

def rule_q1(row: Mapping) -> dict:
    """Rule 4 as question 1 sees it: ``vehicle_within`` True (not hit), False (hit) or None (no result)."""
    r4 = row["rule4"]
    status = r4["status"]
    within = {"hit": False, "not_hit": True}.get(status)
    vehicles = [{k: v.get(k) for k in ("actor_id", "x", "x_minus_w", "x_plus_w", "off_road_m")}
                for v in r4.get("vehicles") or ()]
    return {"rule": "rule4", "status": status, "vehicle_within": within, "reason": r4.get("reason"),
            "vehicles": vehicles}


def rule_q2(row: Mapping) -> dict:
    """The table half of rule 5: ``table_in_range`` True / False, or None (no result for the table)."""
    r5 = row["rule5"]
    status = r5["status"]
    out = {"rule": "rule5 (table)", "status": status, "table_in_range": None, "table_top_m": None,
           "range": None, "reason": r5.get("reason")}
    if status in ("hit", "not_hit"):
        table = r5["bodies"]["table"]
        out.update(table_top_m=table["top_m"], range=table["range"])
        if table["out_of_range"] is None:
            out.update(status="table_not_evaluable", reason=table.get("not_evaluable"))
        else:
            out["table_in_range"] = not table["out_of_range"]
    return out


def compare(answer: str, rule_value: bool | None) -> str:
    """cannot_tell | not_applicable | rule_no_result | agree | disagree."""
    if answer == CANNOT_TELL:
        return "cannot_tell"
    if answer == NOT_APPLICABLE:
        return "not_applicable"
    if rule_value is None:
        return "rule_no_result"
    return "agree" if (answer == YES) == rule_value else "disagree"


def question_summary(items: Sequence[dict], key: str) -> dict:
    counts = Counter(i["outcome"] for i in items)
    compared = counts["agree"] + counts["disagree"]
    return {
        "pages": len(items),
        "compared": compared,
        "agree": counts["agree"],
        "disagree": counts["disagree"],
        "agreement": None if compared == 0 else counts["agree"] / compared,
        "cannot_tell": counts["cannot_tell"],
        "not_applicable_answered": counts["not_applicable"],
        "rule_no_result_answered_yes_no": counts["rule_no_result"],
        "rule_no_result_pages": sum(i["rule"][key] is None for i in items),
        "rule_no_result_by_status": dict(sorted(Counter(i["rule"]["status"] for i in items
                                                         if i["rule"][key] is None).items())),
        "answers": {ANSWER_KEYS[a]: n for a, n in sorted(Counter(i["answer"] for i in items).items(),
                                                         key=lambda kv: Q12_VALUES.index(kv[0]))},
        "disagreements": [{"page": i["page"], "batch": i["batch"], "run_id": i["run_id"],
                           "answer": ANSWER_KEYS[i["answer"]], "rule": i["rule"]}
                          for i in items if i["outcome"] == "disagree"],
        "not_applicable_but_rule_has_result": [{"page": i["page"], "batch": i["batch"], "run_id": i["run_id"],
                                                 "rule": i["rule"]} for i in items
                                                if i["outcome"] == "not_applicable" and i["rule"][key] is not None],
    }


def score(answers: Mapping[int, Mapping[str, str]], pages: Sequence[S.Page]) -> dict:
    q1, q2, q3 = [], [], []
    per_page = []
    for p in pages:
        a, row = answers[p.page], p.row
        base = {"page": p.page, "batch": row["batch"], "run_id": row["run_id"]}
        r1, r2 = rule_q1(row), rule_q2(row)
        i1 = {**base, "answer": a["q1"], "rule": r1, "outcome": compare(a["q1"], r1["vehicle_within"])}
        i2 = {**base, "answer": a["q2"], "rule": r2, "outcome": compare(a["q2"], r2["table_in_range"])}
        q1.append(i1)
        q2.append(i2)
        q3.append({**base, "answer": a["q3"], "note": a["q3_note"]})
        per_page.append({**base, "stratum": p.stratum, "task_id": row["task_id"], "family": row["family"],
                         "q1": {"answer": ANSWER_KEYS[a["q1"]], "outcome": i1["outcome"],
                                "rule_status": r1["status"]},
                         "q2": {"answer": ANSWER_KEYS[a["q2"]], "outcome": i2["outcome"],
                                "rule_status": r2["status"]},
                         "q3": {"answer": ANSWER_KEYS[a["q3"]], "note": a["q3_note"]}})
    q3_counts = Counter(i["answer"] for i in q3)
    return {
        "q1_vs_rule4": question_summary(q1, "vehicle_within"),
        "q2_vs_rule5_table": question_summary(q2, "table_in_range"),
        "q3": {"answers": {ANSWER_KEYS[v]: q3_counts[v] for v in Q3_VALUES},
               "notes": [{"page": i["page"], "batch": i["batch"], "run_id": i["run_id"],
                          "answer": ANSWER_KEYS[i["answer"]], "note": i["note"]}
                         for i in q3 if i["note"] or i["answer"] == YES]},
        "pages": per_page,
    }


def run(sheet_raw: bytes, root: Path = S.REPO_ROOT) -> dict:
    census_raw = (root / S.CENSUS).read_bytes()
    rows = json.loads(census_raw)["rows"]
    pages = S.draw(rows)
    text, encoding = decode(sheet_raw)
    answers = read_sheet(text, len(pages))
    return {
        "schema": SCHEMA,
        "note": "the author's own check of the census classification (RULES.md section 5), not an independent "
                "expert's",
        "inputs": {"census": S.CENSUS, "census_sha256": hashlib.sha256(census_raw).hexdigest(), "seed": S.SEED,
                   "sheet_sha256": hashlib.sha256(sheet_raw).hexdigest(), "sheet_encoding": encoding},
        "sample": S.summary(rows, pages),
        "rules": {"q1": "yes agrees with rule 4 not hit, no with rule 4 hit",
                  "q2": "yes agrees with the table top inside its rule 5 range, no with it outside (deck not "
                        "compared)",
                  "separate": "cannot_tell and not_applicable answers; rule_no_result: yes / no answered on a page "
                              "where the rule gives no result for the question (not applicable, not evaluable, "
                              "or no table top)"},
        **score(answers, pages),
    }


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=1, sort_keys=True, allow_nan=False, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("sheet", type=Path, help="the filled author_check_form.csv")
    parser.add_argument("--out", type=Path, help="write the JSON here instead of stdout")
    parser.add_argument("--root", type=Path, default=S.REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        doc = run(args.sheet.read_bytes(), args.root)
    except SheetError as error:
        print("score: the answer sheet is refused:", file=sys.stderr)
        for problem in error.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"score: {error}", file=sys.stderr)
        return 1
    text = dumps(doc)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
