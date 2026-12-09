"""Lists for PM and Lane G (A19 round 3; not results): section ``wp8_pm_lists`` of ``data/derived/review_v1.json``
and the supplementary table R″ of ``review_v1_tables.md``.  Listed, no cause judged; nothing here enters a WP8
result.  Read from the import ``data/v4/wp8_eval_v4`` only (never ``/mnt/cold``):

* **S7** (``s7/s7_runs.json``, computed by ``analysis/export_wp8_eval_v4.py``): every run whose hazard arm fails
  eval_v4's S7, joined with every run whose hazard episode Lane G's envelope_check.json puts off the carriageway
  (``s7_max_off_road_m`` > 0).  Per run eval_v4's ``off_road_max_m``, G's value, and from the telemetry (checked
  against C's evidence SHA256SUMS) the body's and the chassis centre's largest distance off the carriageway (eval_v4's
  ``safety.road``), the lowest chassis height, the first time off the carriageway and the first car-pedestrian contact
  (both relative to the pedestrian's start), whether the contact came first, and the car's end position.
* **grade_existing.py against eval_v4** (``grade_existing/grades.json``, Lane G's run, PM R216; README read): hazard
  rows only, against eval_v4's ``safety.arms.hazard`` (SCORING-CONTRACT.md version 2): the grade and each of S1-S7
  failed or not (``RULE_REASONS``: grade_existing's reason codes per rule).  A difference is put under its source:
  ``s3_shortcut`` (S3 differs and the record's outcome_code is None, so grade_existing does not grade S3:
  WP5-safety-v3 section 4, class (b), eval_v4 decides), ``s7`` (S7 differs), ``other`` (any other rule, or the grade
  alone).  A run can have several sources.  The control rows are only counted.  The frozen part and WP8-sweep-v2
  apart.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

GRADE_FILES: Final = {"frozen": "v4/wp8_eval_v4/frozen/grades.json", "rays_only": "v4/wp8_eval_v4/v2/rays_only/grades.json",
                      "declared_path": "v4/wp8_eval_v4/v2/declared_path/grades.json"}
GE_FILE: Final = "v4/wp8_eval_v4/grade_existing/grades.json"
S7_FILE: Final = "v4/wp8_eval_v4/s7/s7_runs.json"
TABLE: Final = "R″"
RULES: Final = ("S1", "S2", "S3", "S4", "S5", "S6", "S7")
RULE_REASONS: Final = {  # tools/safety_g/grade_existing.py grade_vehicle: the reason codes of each rule
    "S1": ("S1_CONTACT",), "S2": ("S2_LATE_RESPONSE",), "S3": ("S3_STOP_GAP_SHORT", "S3_STOP_GAP_BELOW_D0"),
    "S4": ("S4_PASS_TOO_FAST",), "S5": ("S5_DRAC_UNSAFE", "S5_HARD_BRAKING"), "S6": ("S6_SERIOUS_CONFLICT",),
    "S7": ("S7_OFF_CARRIAGEWAY",),
}
SOURCES: Final = ("s3_shortcut", "s7", "other")
SOURCE_TEXT: Final = {
    "s3_shortcut": "S3 shortcut: outcome_code None, grade_existing does not grade S3 (WP5-safety-v3 section 4 (b); "
                   "eval_v4 decides)",
    "s7": "S7", "other": "other rules, or the grade alone",
}


FALSE_POSITIVE: Final = ("tool false positive (envelope_check; vehicle body inside the carriageway by telemetry, eval_v4 "
                         "off_road 0; PM R225)")
CONTACT_NOTE: Final = "Contact precedes every departure; post-contact motion is not interpreted (PM R224/R225)."


class Wp8PmListsError(ValueError):
    """The import does not match the MANIFEST or is inconsistent."""


def _checked(data: Path, rel: str, manifest: Mapping) -> bytes:
    entry = manifest.get(f"data/{rel}")
    if entry is None:
        raise Wp8PmListsError(f"data/{rel}: not in the MANIFEST")
    raw = (data / rel).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise Wp8PmListsError(f"data/{rel}: the copy does not have the sha256 the MANIFEST records")
    return raw


def compare_grade_existing(runs: Sequence[Mapping], ge_rows: Sequence[Mapping]) -> dict:
    """grade_existing.py's hazard rows against eval_v4's hazard arm for ``runs`` (rows of the eval_v4 import), by
    eval_v4 run id; every run needs exactly one hazard row."""
    hazard: dict[str, Mapping] = {}
    for g in ge_rows:
        if g["arm"] == "hazard":
            if g["run_id"] in hazard:
                raise Wp8PmListsError(f"grade_existing: two hazard rows for {g['run_id']}")
            hazard[g["run_id"]] = g
    ids = [r["eval_v4_run_id"] for r in runs]
    missing = sorted(set(ids) - set(hazard))
    if missing:
        raise Wp8PmListsError(f"grade_existing: no hazard row for {missing}")
    listed, rule_counts, source_runs = [], Counter(), {s: [] for s in SOURCES}
    for r in sorted(runs, key=lambda r: r["eval_v4_run_id"]):
        rid = r["eval_v4_run_id"]
        g = hazard[rid]
        unknown = set(g["reasons"]) - {c for codes in RULE_REASONS.values() for c in codes}
        if unknown:
            raise Wp8PmListsError(f"grade_existing {rid}: reason codes {sorted(unknown)} map to no rule")
        none = g["group"].endswith("/None")
        differ = []
        for rule in RULES:
            ev_fail = r["rules"][rule]["ok"] is False
            ge_fail = any(c in g["reasons"] for c in RULE_REASONS[rule])
            if ev_fail != ge_fail:
                differ.append({"rule": rule, "eval_v4_fails": ev_fail, "grade_existing_fails": ge_fail})
                rule_counts[rule] += 1
        grade_differs = r["grade"] != g["grade"]
        sources = sorted({"s3_shortcut" if d["rule"] == "S3" and none else "s7" if d["rule"] == "S7" else "other"
                          for d in differ} | ({"other"} if grade_differs and not differ else set()), key=SOURCES.index)
        if not differ and not grade_differs:
            continue
        for s in sources:
            source_runs[s].append(rid)
        listed.append({"run_id": rid, "batch": r["batch"], "grade_eval_v4": r["grade"], "grade_existing": g["grade"],
                       "grade_differs": grade_differs, "outcome_code_none": none, "rules": differ,
                       "reasons_existing": list(g["reasons"]), "sources": sources})
    return {
        "n_compared": len(runs),
        "n_runs_differing": len(listed),
        "n_grade_differs": sum(x["grade_differs"] for x in listed),
        "grade_differs": [x["run_id"] for x in listed if x["grade_differs"]],
        "grade_pairs": dict(sorted(Counter(f"{x['grade_eval_v4']} / {x['grade_existing']}"
                                           for x in listed if x["grade_differs"]).items())),
        "rule_differs": {rule: rule_counts.get(rule, 0) for rule in RULES},
        "by_source": {s: {"n": len(source_runs[s]), "text": SOURCE_TEXT[s], "runs": source_runs[s]} for s in SOURCES},
        "source_combinations": dict(sorted(Counter("+".join(x["sources"]) for x in listed).items())),
        "runs": listed,
    }


def s7_status(r: Mapping) -> str:
    """PM R225: a run only envelope_check.json lists, whose body never leaves the carriageway by the telemetry and
    whose eval_v4 off_road_max_m is 0, is a tool false positive (not a result); every other run is "listed"."""
    if (not r["in_eval_v4_s7"] and r["in_envelope_check_s7"] and r["first_out_t_s"] is None
            and r["body_off_road_max_m"] == 0 and (r["eval_v4"]["off_road_max_m"] or 0) == 0):
        return FALSE_POSITIVE
    return "listed"


def wp8_pm_lists_summary(data: Path) -> dict:
    """Section ``wp8_pm_lists`` from the import (each file's sha256 = the MANIFEST's)."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    runs = {k: json.loads(_checked(data, rel, manifest))["runs"] for k, rel in GRADE_FILES.items()}
    ge = json.loads(_checked(data, GE_FILE, manifest))
    s7 = json.loads(_checked(data, S7_FILE, manifest))
    s7_runs = [{**r, "status": s7_status(r)} for r in s7["runs"]]
    departed = [r for r in s7_runs if r["first_out_t_s"] is not None]
    if not all(r["contact_before_leaving"] is True for r in departed):  # PM R224 / R225's sentence must hold
        raise Wp8PmListsError("a departure from the carriageway without an earlier car-pedestrian contact: the PM "
                              f"sentence {CONTACT_NOTE!r} does not hold")
    ge_entry = manifest[f"data/{GE_FILE}"]
    control = sum(1 for g in ge["rows"] if g["arm"] == "control")
    return {
        "for": "PM and Lane G: listed, no cause judged; not a result",
        "grade_existing": {
            "source": {"file": f"data/{GE_FILE}", "sha256": ge_entry["sha256"],
                       "readme_sha256": ge_entry.get("readme_sha256"),
                       "against": "eval_v4 safety.arms.hazard (SCORING-CONTRACT.md version 2)"},
            "control_rows": control,
            "frozen": compare_grade_existing(runs["frozen"], ge["rows"]),
            "v2": compare_grade_existing(runs["rays_only"] + runs["declared_path"], ge["rows"]),
        },
        "s7": {k: s7[k] for k in ("selection", "carriageway_source", "body", "clock", "n_runs", "n_eval_v4_s7",
                                  "n_envelope_check_s7", "c_evidence_sums_sha256", "envelope_check_sha256")}
        | {"n_both": sum(r["in_eval_v4_s7"] and r["in_envelope_check_s7"] for r in s7["runs"]),
           "n_envelope_check_only": sum(not r["in_eval_v4_s7"] for r in s7["runs"]),
           "n_eval_v4_only": sum(not r["in_envelope_check_s7"] for r in s7["runs"]),
           "n_contact_before_leaving": sum(r["contact_before_leaving"] is True for r in s7["runs"]),
           "n_body_never_off": sum(r["first_out_t_s"] is None for r in s7["runs"]),
           "n_tool_false_positive": sum(r["status"] == FALSE_POSITIVE for r in s7_runs),
           "false_positive_label": FALSE_POSITIVE,
           "contact_note": {"text": CONTACT_NOTE, "source": "PM (R224 / R225)"},
           "runs": s7_runs},
    }


def _f(x, digits: int = 2) -> str:
    return "---" if x is None else f"{x:.{digits}f}"


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return out + ["| " + " | ".join("---" if c is None or c == "" else str(c) for c in r) + " |" for r in rows]


def _ge_md(name: str, c: Mapping) -> list[str]:
    src = c["by_source"]
    out = [f"{name}: {c['n_compared']} hazard rows compared; {c['n_runs_differing']} differ in the grade or a rule "
           f"(grade {c['n_grade_differs']}" + (f": {', '.join(f'{k} {v}' for k, v in c['grade_pairs'].items())}"
                                              if c["grade_pairs"] else "")
           + f"; by rule {', '.join(f'{k} {v}' for k, v in c['rule_differs'].items() if v) or 'none'}); by source "
           + "; ".join(f"{s} {src[s]['n']}" for s in SOURCES)
           + (f" (combinations: {', '.join(f'{k} {v}' for k, v in c['source_combinations'].items())})"
              if c["source_combinations"] else "") + ".", ""]
    if c["runs"]:
        out += _md(["Run", "Grade eval_v4 / grade_existing", "Rules differing (eval_v4 fails / grade_existing fails)",
                    "outcome_code None", "Source"],
                   [[f"`{x['run_id']}`", f"{x['grade_eval_v4']} / {x['grade_existing']}",
                     ", ".join(f"{d['rule']} ({'yes' if d['eval_v4_fails'] else 'no'} / "
                               f"{'yes' if d['grade_existing_fails'] else 'no'})" for d in x["rules"]) or "none",
                     "yes" if x["outcome_code_none"] else "no", " + ".join(x["sources"])] for x in c["runs"]])
        out.append("")
    return out


def wp8_pm_lists_md(doc: Mapping) -> list[str]:
    """Table R″ (supplementary): the S7 list and the grade_existing list, for PM and G."""
    s7, ge = doc["s7"], doc["grade_existing"]
    out = ["", f"## {TABLE}. Lists for PM and Lane G: S7 and grade_existing.py (supplementary; not results)", "",
           "Listed, no cause judged; nothing here enters a WP8 result.", "",
           f"### {TABLE}1. Hazard episodes off the carriageway (S7)", "",
           f"Selection: {s7['selection']}. {s7['n_runs']} runs: {s7['n_both']} in both, {s7['n_envelope_check_only']} "
           f"only in envelope_check.json, {s7['n_eval_v4_only']} only in eval_v4. Carriageway: "
           f"{s7['carriageway_source']}. Body: {s7['body']}. Times: {s7['clock']}. Telemetry and contacts.jsonl "
           f"checked against C's evidence SHA256SUMS ({s7['c_evidence_sums_sha256']}). A car-pedestrian contact "
           f"came before the body first left the carriageway in {s7['n_contact_before_leaving']} runs; the body "
           f"never left it by this measure in {s7['n_body_never_off']}; {s7['n_tool_false_positive']} of those are "
           f"marked \"{s7['false_positive_label']}\" and are not results.", "",
           f"Table note: {s7['contact_note']['text']} (sentence from {s7['contact_note']['source']}.)", ""]
    out += _md(["Run", "eval_v4 S7 / envelope", "Off road (m): eval_v4 / envelope / body / centre", "Lowest chassis y (m)",
                "First off (s)", "First contact (s)", "Contact first", "End x, y, z (m) at t (s)", "Status"],
               [[f"`{r['run_id']}`", f"{'fail' if r['in_eval_v4_s7'] else 'pass'} / "
                 f"{'off' if r['in_envelope_check_s7'] else 'on'}",
                 f"{_f(r['eval_v4']['off_road_max_m'])} / {_f(r['grade_existing']['s7_max_off_road_m'])} / "
                 f"{_f(r['body_off_road_max_m'])} / {_f(r['centre_off_road_max_m'])}", _f(r["min_chassis_y_m"]),
                 _f(r["first_out_t_s"]), _f(r["contact_first_t_s"]),
                 "---" if r["contact_before_leaving"] is None else "yes" if r["contact_before_leaving"] else "no",
                 f"{r['end']['x']:.1f}, {r['end']['y']:.1f}, {r['end']['z']:.1f} at {r['end']['t_s']:.2f}",
                 r["status"]]
                for r in s7["runs"]])
    out += ["", f"### {TABLE}2. grade_existing.py against eval_v4 (hazard rows; WP5-safety-v3 section 4)", "",
            f"Lane G's grades.json (`{ge['source']['file']}`, sha256 {ge['source']['sha256']}; README "
            f"{ge['source']['readme_sha256']}) against {ge['source']['against']}. Control rows only counted: "
            f"{ge['control_rows']}. Sources: " + "; ".join(f"{s}: {SOURCE_TEXT[s]}" for s in SOURCES) + ".", ""]
    out += _ge_md("Frozen part", ge["frozen"]) + _ge_md("WP8-sweep-v2", ge["v2"])
    return out
