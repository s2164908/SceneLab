"""Write ``data/v4/census/author_check.json``: the scored author check (task D-4; ``data/v4/census/RULES.md`` section 5).

The filled answer sheet is committed as received (``study/author_check/answers/author_check_form_filled.csv``) and
scored by ``study.author_check.score`` unchanged (committed before the answers were seen).  This module adds what
the score leaves to the report and nothing that changes it:

- for every disagreement, one sentence saying where the two sides differ, read from the rule's own facts (the
  vehicle's x range against the carriageway, or the table top against its range); neither side is changed;
- the ``not applicable`` mismatches in both directions, listed apart from agreement and disagreement: the author
  answered ``not applicable`` where the rule gives a result, or answered yes / no where the rule is not applicable;
- the question 3 notes split into distinct observations (``study/author_check/q3_observations.json``), each with
  the pages it appears on and a check read from the spec and ``build_manifest.json`` only, one of
  ``holds in the spec/build``, ``form or sketch artefact``, ``not checkable from the spec``, ``not checked``;
  they are not scored and enter no rate;
- what is known about the rater and the form: the paper's author, not an independent expert; the pack was revised
  (RULES.md A6) while the sheet was being filled, with the questions, page order, sample and answer sheet unchanged,
  and the sheet does not record which pages were answered on which version.

    uv run python -m study.author_check.report [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.export_census import REPO_SLUG, check_clean
from analysis.manifest import add_entry
from study.author_check import sample as S
from study.author_check import score as K

SHEET: Final = "study/author_check/answers/author_check_form_filled.csv"
OBSERVATIONS: Final = "study/author_check/q3_observations.json"
OUTPUT: Final = "data/v4/census/author_check.json"
MANIFEST: Final = "data/MANIFEST.json"
SCHEMA: Final = "isarc27-author-check/v1"
VERDICTS: Final = ("holds in the spec/build", "form or sketch artefact", "not checkable from the spec", "not checked")
# the pack the author received, before and after RULES.md A6 (author_check.html; the answer sheet is the same file)
PACK_VERSIONS: Final = (
    {"version": 1, "html_sha256": "551eafaab527bd4f0eefec12425c632408235cd8031ab5ce0eb04d95d14654ad",
     "facts_table": "spec values only (the robot row from base_scene.robots, the vehicle's spec collider)"},
    {"version": 2, "html_sha256": "50252207e93a7f5fd1aea86be3278122e1db80f6b8958363f6805fa331fc5777",
     "facts_table": "RULES.md A6: the robot and vehicle rows show what was built; spec fields the builder does not "
                    "read on grey rows"},
)
FORM_CSV_SHA256: Final = "ff676afa78acb37facc7c551ca38786932f95572130b8bd8df937ad523c72f6d"


class ReportError(ValueError):
    pass


def _m(value) -> str:
    return "?" if value is None else f"{round(float(value), 3):g}"


def why_q1(answer: str, rule: Mapping, carriageway: Sequence[float], half_width: float) -> str:
    """One sentence: rule 4's vehicle x range against the carriageway, and what the author answered.

    ``carriageway`` and ``half_width`` are the census header constants ``carriageway_x_m`` and
    ``half_vehicle_width_m`` (the values rule 4 used).
    """
    lo, hi = carriageway
    vehicles = rule.get("vehicles") or []
    parts = [f"vehicle {v.get('actor_id')} at x = {_m(v.get('x'))} m spans [{_m(v.get('x_minus_w'))}, "
             f"{_m(v.get('x_plus_w'))}] m" + (f", {_m(v.get('off_road_m'))} m outside" if v.get("off_road_m") else "")
             for v in vehicles]
    side = "rule 4 is hit" if rule["vehicle_within"] is False else "rule 4 is not hit"
    said = "entirely within" if answer == "yes" else "not entirely within"
    return (f"{side} ({'; '.join(parts) or 'no vehicle listed'}; carriageway [{_m(lo)}, {_m(hi)}] m, half width "
            f"{_m(half_width)} m); the author answered that the vehicle is {said} the carriageway")


def why_q2(answer: str, rule: Mapping) -> str:
    """One sentence: the table top against rule 5's range, and what the author answered."""
    lo, hi = rule["range"]
    where = "inside" if rule["table_in_range"] else "outside"
    said = "plausible" if answer == "yes" else "not plausible"
    return (f"the table top is {_m(rule['table_top_m'])} m, {where} rule 5's range [{_m(lo)}, {_m(hi)}] m; the "
            f"author judged the table height {said}")


def mismatches(pages: Sequence[Mapping], scored: Mapping, q: str) -> dict:
    """``not applicable`` answered where the rule has a result, and yes / no answered where it has none."""
    key = {"q1": "q1_vs_rule4", "q2": "q2_vs_rule5_table"}[q]
    author_na = [{k: i[k] for k in ("page", "batch", "run_id")} | {"rule_status": i["rule"]["status"]}
                 for i in scored[key]["not_applicable_but_rule_has_result"]]
    rule_none = [{k: p[k] for k in ("page", "batch", "run_id")} | {"answer": p[q]["answer"],
                                                                   "rule_status": p[q]["rule_status"]}
                 for p in pages if p[q]["outcome"] == "rule_no_result"]
    return {"author_not_applicable_rule_has_result": author_na, "author_yes_no_rule_has_no_result": rule_none}


def check_observations(doc: Mapping, notes: Mapping[int, str]) -> list[dict]:
    """Validate the question 3 observations against the notes: every noted page covered, no other page named."""
    observations = doc["observations"]
    problems, ids, covered = [], set(), set()
    for o in observations:
        oid = o.get("id")
        if oid in ids:
            problems.append(f"{oid}: id appears twice")
        ids.add(oid)
        pages = o.get("pages") or []
        if not pages:
            problems.append(f"{oid}: no pages")
        if "verdict" in o and "per_page" in o:
            problems.append(f"{oid}: both verdict and per_page")
        for p in pages:
            if p not in notes:
                problems.append(f"{oid}: page {p} has no question 3 note")
        covered |= set(pages)
        verdicts = [o["verdict"]] if "verdict" in o else list((o.get("per_page") or {}).values())
        if not verdicts or any(v not in VERDICTS for v in verdicts):
            problems.append(f"{oid}: verdict not one of {VERDICTS}")
        if "per_page" in o and {int(p) for p in o["per_page"]} != set(pages):
            problems.append(f"{oid}: per_page does not name exactly its pages")
        if not o.get("observation") or not o.get("reason"):
            problems.append(f"{oid}: observation and reason are required")
    missing = sorted(set(notes) - covered)
    if missing:
        problems.append(f"noted pages no observation covers: {missing}")
    if problems:
        raise ReportError("; ".join(problems))
    return list(observations)


def build(root: Path = S.REPO_ROOT) -> dict:
    sheet_raw = (root / SHEET).read_bytes()
    doc = K.run(sheet_raw, root)
    census = json.loads((root / S.CENSUS).read_bytes())
    constants = census["header"]["constants"]
    carriageway = constants["carriageway_x_m"]["value"]
    half_width = constants["half_vehicle_width_m"]["value"]
    for item in doc["q1_vs_rule4"]["disagreements"]:
        item["why"] = why_q1(item["answer"], item["rule"], carriageway, half_width)
    for item in doc["q2_vs_rule5_table"]["disagreements"]:
        item["why"] = why_q2(item["answer"], item["rule"])
    obs_raw = (root / OBSERVATIONS).read_bytes()
    notes = {n["page"]: n["note"] for n in doc["q3"]["notes"] if n["note"]}
    observations = check_observations(json.loads(obs_raw), notes)
    doc["inputs"]["score_schema"] = doc.pop("schema")
    doc.update(
        schema=SCHEMA,
        description="the author check of the census classification (RULES.md section 5): the filled answer sheet "
                    "scored by study/author_check/score.py, with a sentence per disagreement, the not-applicable "
                    "mismatches, and the question 3 notes as observations checked against the spec and "
                    "build_manifest.json (not scored); made by study/author_check/report.py",
        rater={"who": "one of the paper's authors, not an independent expert",
               "raters": 1,
               "note": "a single rater, so no inter-rater agreement; the pages do not show the rule "
                       "classification (RULES.md section 5)"},
        form={"versions": list(PACK_VERSIONS),
              "answer_sheet_sha256": FORM_CSV_SHA256,
              "unchanged_between_versions": ["the three questions", "the page order", "the sample",
                                             "the sketches", "the answer sheet"],
              "note": "the pack was revised (RULES.md A6) while the author was filling in the sheet; the sheet "
                      "does not record which pages were answered on which version"},
        not_applicable_mismatch={q: mismatches(doc["pages"], doc, q) for q in ("q1", "q2")},
    )
    doc["inputs"].update(sheet=SHEET, scorer="study/author_check/score.py", observations=OBSERVATIONS,
                         observations_sha256=hashlib.sha256(obs_raw).hexdigest())
    doc["q3"]["observations"] = observations
    doc["q3"]["observations_note"] = ("question 3 is not scored: the notes are listed and split into distinct "
                                      "observations, each checked by reading the spec and build_manifest.json only; "
                                      "no rule class is added and no observation enters a rate")
    return doc


def dumps(doc: object) -> bytes:
    return K.dumps(doc).encode("utf-8")


def register(root: Path) -> None:
    add_entry(root / MANIFEST, root / OUTPUT, repo=REPO_SLUG,
              ref="Lane D task D-4 author check, study/author_check/report.py: the filled answer sheet scored by "
                  "study/author_check/score.py against data/v4/census/census.json",
              original_path=f"made by study/author_check/report.py from {SHEET}, {OBSERVATIONS} and "
                            f"{S.CENSUS}",
              extra={"exporter": "study/author_check/report.py"})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=S.REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        raw = dumps(build(args.root))
    except (K.SheetError, ReportError, OSError, ValueError, KeyError) as error:
        print(f"report: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    if check_clean(raw):
        print("report: machine paths in the output", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    if args.check:
        if not out.is_file() or out.read_bytes() != raw:
            print("report: --check: the recomputed author check differs from the committed file", file=sys.stderr)
            return 1
        print("report: --check: 0 differences")
        return 0
    out.write_bytes(raw)
    register(args.root)
    doc = json.loads(raw)
    print(f"report: q1 {doc['q1_vs_rule4']['agree']}/{doc['q1_vs_rule4']['compared']}, q2 "
          f"{doc['q2_vs_rule5_table']['agree']}/{doc['q2_vs_rule5_table']['compared']} agree -> {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
