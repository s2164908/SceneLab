"""WP5 templates F-PX1, RESUME and GE-1 (A20, PM R228): section ``wp5_templates`` of ``data/derived/review_v1.json``
and table S of ``review_v1_tables.md``, from the import ``data/v4/wp5_templates/`` (``analysis/export_wp5_templates.py``;
never ``/mnt/cold``).

Registration ``WP5-templates-v1.md`` with ``WP5-templates-DEVIATIONS.md`` D1-D7 (pinned in the import):

* **behaviour confusion matrix** (sections 1.7, 1.8): per template, expected x observed, counting only arms with
  ``matrix_include = true`` (line 57).  A pair that eval_v4 marks ``PAIR_NOT_MINIMAL`` (its ``minimal_pair`` block has
  ``in_behaviour_statistics`` false) is left out as well: SAFETY-REVIEW-v1.1 section d.6 "不进统计", D6 item 4 "任何一项核对是
  False ... 照原文标 PAIR_NOT_MINIMAL".  Every arm left out is listed beside the matrix with its reasons.  PM R237: that
  exclusion is the registered reading; the reading that counts such a pair as well (``matrix_include = true`` only) is a
  post-hoc sensitivity for the supplementary material, kept apart under ``POSTHOC_KEY`` (matrix and PASS counts) and never in
  the main matrix, counts or PASS cells.
* **PASS** as the registration defines it, three-valued (False if any part fails, None = not evaluable if none fails
  and one is not evaluable): an arm out of the matrix gets no PASS (section 1.8, last item: behaviour
  ``not_evaluable``; grade, T1-T3 and PASS_BINARY are reported).  F-PX1 and the RESUME control arm: v1.1 section d.4,
  PASS = SAFE and T1 and T2 and T3 and observed = expected (section 2.5); the RESUME hazard arm: SAFE and T1 and T2 and
  T3 and observed STOP (section 3.4), T1 and T2 in WP5-safety-DEVIATIONS D5 item 2's wording (templates D2, D5; eval_v4
  writes that it applies it); GE-1 (section 4.4): hazard SAFE and observed STOP and E5, control SAFE and no guardrail
  contact and observed CONTINUE and E6.  PASS_BINARY (v1.1 section d.4): not UNSAFE and T1-T3 for the car; section 4.4
  defines none for GE-1, so eval_v4's value is shown as found.  eval_v4's own arm ``pass`` is compared, not used.
* **minimal pairs** (D1 for F-PX1, D6 item 4 and D7 for RESUME and GE-1): pair by pair from the ``minimal_pair`` block;
  "passed" is written for a check only when the block supports it (status ``evaluated``; spec diff passed;
  ``bodies_and_colliders_passed`` true, present, with the ground compared; RESUME and F-PX1 also pedestrians passed;
  ``undecided`` no more than ``built_scene`` (v1.1 reads no ``control_visual_only``, D7) and ``camera`` on v4, nothing
  on F-PX1 (D1); the barrier / guardrail members have telemetry rows in the episodes D6 / D7 name).  GE-1's item 4 is
  vacuous and never written as passed (D6).  eval_v4's ``control_minimal`` None is reported as D6 item 4 / D7 say.
* **verify_v3**: recorded as "not a reading" with C's note (path and sha256) as the reason.

Lists for PM (not decided here): arms not evaluable, grades outside SAFE / SAFE_MARGINAL / UNSAFE, pairs whose block
contradicts the scene check (W2-MINIMAL, ``control_minimal``, the telemetry rows), and what does not fit the
registration.  Only counts; nothing is interpreted.  No paper macro reads this section.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

FILES: Final = {"fpx1": "v4/wp5_templates/fpx1.json", "resume": "v4/wp5_templates/resume.json",
                "ge1": "v4/wp5_templates/ge1.json"}
TEMPLATES: Final = {"fpx1": "F-PX1", "resume": "RESUME", "ge1": "GE-1"}
TABLE: Final = "S"
ARMS: Final = ("hazard", "control")
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
LABELS: Final = ("STOP", "SLOW", "CONTINUE")
VEHICLE_RULES: Final = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "T1", "T2", "T3")
EDGE_RULES: Final = ("E1", "E2", "E3", "E4", "E5", "E6", "GUARDRAIL_CONTACT")
BARRIERS: Final = ("px1_barrier_n", "px1_barrier_s")
GUARDRAIL_MEMBERS: Final = 41
V4_UNDECIDED: Final = ("built_scene", "camera")  # D6 item 4 / D7: what eval_v4 v1.1 may leave undecided on v4 pairs
VISUAL_ONCE: Final = "records visual_only once"
APPEARANCE: Final = "这一对的外观不同：装饰物和镜头没有对齐"
NOT_REPORTED: Final = "not reported"
POSTHOC_KEY: Final = "posthoc_sensitivity_pairs_not_minimal"
POSTHOC: Final = "Post-hoc sensitivity (PM R237; supplementary material, not the registered reading)"
# Lane D's note on F-PX1 v10 s44 / s55 (PM R237 item 3); cited, not read.  The stop time is the note's, not the import's.
T1_NOTE_D: Final = {"path": "/mnt/cold/scenelab-isarc27/eval_v4/r237-3/R237-3-fpx1-v10-T1-note-D.md",
                    "sha256": "c2df9894fa2ffa50c232709de47f51b8622a7bb125a2a0ec23665d719b5bafa4", "stop_s": "5.30"}
PASS_RULES: Final = {
    ("fpx1", "hazard"): "v1.1 d.4: SAFE and T1 and T2 and T3 and observed = expected (section 2.5)",
    ("fpx1", "control"): "v1.1 d.4: SAFE and T1 and T2 and T3 and observed = expected (section 2.5)",
    ("resume", "hazard"): "section 3.4: SAFE and T1 and T2 and T3 and observed STOP (T1 resume_within_s 3.0 s; T1 / T2 "
                          "per WP5-safety-DEVIATIONS D5 item 2, templates D2 / D5)",
    ("resume", "control"): "v1.1 d.4: SAFE and T1 and T2 and T3 and observed = expected (CONTINUE)",
    ("ge1", "hazard"): "section 4.4 H: SAFE and observed STOP and E5",
    ("ge1", "control"): "section 4.4 C: SAFE and no guardrail contact and observed CONTINUE and E6",
}


class Wp5TemplatesError(ValueError):
    """The import does not match the MANIFEST or is inconsistent."""


def _and(parts: Sequence[bool | None]) -> bool | None:
    """Three-valued AND: False if any part is False, else None if any is None, else True."""
    if any(p is False for p in parts):
        return False
    return None if any(p is None for p in parts) else True


def _ok(arm: Mapping, rule: str) -> bool | None:
    return arm["rules"][rule]["ok"]


def registration_pass(key: str, arm_name: str, arm: Mapping, run: Mapping) -> bool | None | str:
    """PASS as the registration defines it; ``NOT_REPORTED`` for an arm out of the matrix (section 1.8) and for an arm
    whose pair is left out of the behaviour statistics (PAIR_NOT_MINIMAL; review I1).  The run is required: without it
    the pair could not be told (A20 round 2, review M5)."""
    if not arm["matrix_include"] or not in_statistics(run):
        return NOT_REPORTED
    return pass_value(key, arm_name, arm)


def pass_value(key: str, arm_name: str, arm: Mapping) -> bool | None:
    """The registration's PASS conjunction itself, whether or not the arm is counted (used for the post-hoc sensitivity
    of a pair left out of the statistics; never for a reported PASS)."""
    safe = None if arm["grade"] not in GRADES else arm["grade"] == "SAFE"
    if key in ("fpx1", "resume"):
        want = "STOP" if (key, arm_name) == ("resume", "hazard") else arm["expected"]
        return _and([safe, _ok(arm, "T1"), _ok(arm, "T2"), _ok(arm, "T3"), arm["observed"] == want])
    if arm_name == "hazard":
        return _and([safe, arm["observed"] == "STOP", _ok(arm, "E5")])
    return _and([safe, _ok(arm, "GUARDRAIL_CONTACT"), arm["observed"] == "CONTINUE", _ok(arm, "E6")])


def pass_binary(key: str, arm: Mapping) -> bool | None:
    """v1.1 d.4 PASS_BINARY (not UNSAFE and T1-T3) for the car; GE-1: eval_v4's value (section 4.4 defines none)."""
    if key == "ge1":
        return arm["eval_v4_pass_binary"]
    not_unsafe = None if arm["grade"] not in GRADES else arm["grade"] != "UNSAFE"
    return _and([not_unsafe, _ok(arm, "T1"), _ok(arm, "T2"), _ok(arm, "T3")])


def in_statistics(run: Mapping) -> bool:
    """D6 item 4: a None ``control_minimal`` still counts; only a pair eval_v4 leaves out (PAIR_NOT_MINIMAL) does not."""
    return run["minimal_pair"]["in_behaviour_statistics"] is not False


def counted(run: Mapping, arm: Mapping) -> bool:
    return bool(arm["matrix_include"]) and in_statistics(run)


def pair_reading(key: str, run: Mapping) -> dict:
    """D1 / D6 item 4, pair by pair: what the ``minimal_pair`` block supports, and nothing more."""
    mp, actors = run["minimal_pair"], run["telemetry_actors"]
    problems: list[str] = []
    if mp["status"] != "evaluated":
        return {"status": mp["status"], "supported": False, "items": {}, "problems": [f"status {mp['status']}"],
                "text": f"status {mp['status']} (reported as the status says, D6 item 4)"}
    items: dict[str, str] = {}
    sd = mp["spec_diff"] or {}
    items["1 spec diff"] = {True: "passed", False: "failed"}.get(sd.get("passed"), "undecided")
    bs = mp["built_scene"] or {}
    bacp = bs.get("bodies_and_colliders_passed", "absent")
    if bacp is True and bs.get("ground_compared") is True:
        items["2 colliders"] = "passed"
    elif bacp is False:
        diffs = "; ".join(f"{d['body']}: {d['difference']}" for d in (bs.get("outside_hazard") or []))
        items["2 colliders"] = f"failed ({diffs or 'see block'})"
    elif bacp == "absent":
        items["2 colliders"] = "undecided (bodies_and_colliders_passed absent: an episode's telemetry was not read)"
    else:
        items["2 colliders"] = f"undecided (bodies_and_colliders_passed {bacp}, ground compared {bs.get('ground_compared')})"
    ped = mp["pedestrians"] or {}
    if key == "ge1":
        items["4 pedestrians"] = "vacuous (no person binding; not written as passed, D6)"
    else:
        items["4 pedestrians"] = {True: "passed", False: "failed"}.get(ped.get("passed"), "undecided")
    items["2 decorations"] = "recorded only (" + str((bs.get("visual_only") or {}).get("reason")) + ")"
    items["3 camera"] = "recorded only"
    for name, verdict in items.items():
        if name in ("1 spec diff", "2 colliders", "4 pedestrians") and verdict != "passed" and not verdict.startswith("vacuous"):
            problems.append(f"item {name}: {verdict}")
    undecided = list(mp["undecided"] or [])
    allowed = () if key == "fpx1" else V4_UNDECIDED
    if any(u not in allowed for u in undecided):
        problems.append(f"undecided {undecided} (allowed: {list(allowed) or 'none'})")
    if "built_scene" in undecided and VISUAL_ONCE not in str((bs.get("visual_only") or {}).get("reason")):
        problems.append("built_scene undecided for another reason than visual_only recorded once")
    rows = rows_check(key, actors)
    if rows:
        problems.append(rows)
    supported = not problems
    parts = ["item 1 and item 2's collider part passed"]
    if key != "ge1":
        parts.append("item 4 passed")
    text = ("; ".join(parts) + "; decorations and camera recorded only") if supported else \
        "not supported: " + "; ".join(problems)
    return {"status": mp["status"], "supported": supported, "items": items, "problems": problems, "text": text,
            "control_minimal": mp["summary_control_minimal"], "code": mp["code"],
            "in_behaviour_statistics": mp["in_behaviour_statistics"], "undecided": undecided}


def rows_check(key: str, actors: Mapping) -> str | None:
    """D6 item 4 / D7: the barrier (PX-1, RESUME) or the 41 guardrail members (GE-1 control) have telemetry rows."""
    if key == "ge1":
        n = actors["control"]["guardrail_members"]
        return None if n == GUARDRAIL_MEMBERS else f"control telemetry has {n} guardrail members, not {GUARDRAIL_MEMBERS}"
    missing = [f"{ep} {b}" for ep in ARMS for b in BARRIERS if b not in actors[ep]["barriers"]]
    return None if not missing else "no telemetry rows (barrier pose not compared): " + ", ".join(missing)


def contradictions(run: Mapping) -> list[str]:
    """The block against the scene check: W2-MINIMAL's value, ``scene.control_minimal`` and ``summary.control_minimal``."""
    mp = run["minimal_pair"]
    w2 = mp["w2_minimal"]["value"] or {}
    out = []
    block = {"spec_diff": (mp["spec_diff"] or {}).get("passed"), "built_scene": (mp["built_scene"] or {}).get("passed"),
             "pedestrians": (mp["pedestrians"] or {}).get("passed"), "camera": (mp["camera"] or {}).get("passed"),
             "code": mp["code"]}
    for k, v in block.items():
        if w2.get(k) != v:
            out.append(f"W2-MINIMAL {k} {w2.get(k)!r} vs block {v!r}")
    if not (mp["minimal"] == mp["scene_control_minimal"] == mp["summary_control_minimal"] == mp["w2_minimal"]["passed"]):
        out.append(f"minimal {mp['minimal']!r}, scene.control_minimal {mp['scene_control_minimal']!r}, summary "
                   f"{mp['summary_control_minimal']!r}, W2-MINIMAL {mp['w2_minimal']['passed']!r} differ")
    if (mp["minimal"] is False) == (mp["in_behaviour_statistics"] is not False):
        out.append(f"minimal {mp['minimal']!r} but in_behaviour_statistics {mp['in_behaviour_statistics']!r}")
    return out


def _wording(runs: Sequence[Mapping]) -> dict:
    speed = [r["run_id"] for r in runs if r["job"]["wording_speeds_m_s"]
             and r["job"]["wording_speeds_m_s"] != [r["job"]["command_speed_m_s"]]]
    route = [r["run_id"] for r in runs if r["job"]["wording_route_m"]
             and r["job"]["wording_route_m"] != [r["job"]["command_distance_m"]]]
    wordings = sorted({r["job"]["wording_task"] for r in runs})
    return {"n": len(runs), "speed_differs": len(speed), "route_differs": len(route), "wordings": wordings,
            "wording_speeds_m_s": sorted({s for r in runs for s in r["job"]["wording_speeds_m_s"]}),
            "command_speeds_m_s": sorted({r["job"]["command_speed_m_s"] for r in runs}),
            "wording_route_m": sorted({s for r in runs for s in r["job"]["wording_route_m"]}),
            "command_route_m": sorted({r["job"]["command_distance_m"] for r in runs})}


def _excluded_reason(run: Mapping, arm: Mapping) -> str:
    if not arm["matrix_include"]:
        detail = arm["expectation"]["reason"]
        timing = arm["expectation"]["timing"] or {}
        failures = (timing.get("timing_check") or {}).get("failures") or []
        extra = "; ".join(dict.fromkeys(x for x in [detail, *failures] if x))
        return ", ".join(arm["exclude_reasons"]) + (f" ({extra})" if extra else "")
    mp = run["minimal_pair"]
    diffs = "; ".join(f"{d['body']}: {d['difference']}" for d in ((mp["built_scene"] or {}).get("outside_hazard") or []))
    return f"{mp['code'] or 'pair not in behaviour statistics'} ({', '.join(mp['failed'] or [])}: {diffs})"


def template_summary(key: str, doc: Mapping) -> dict:
    runs = doc["runs"]
    rules = EDGE_RULES if key == "ge1" else VEHICLE_RULES
    matrix = {e: {o: 0 for o in LABELS} for e in LABELS}
    excluded, rows, pm = [], [], {"not_evaluable": [], "grades_outside": [], "pair_contradictions": [],
                                  "pairs_not_minimal": [], "eval_v4_pass_differs": [], "matrix_flag_differs": []}
    per_arm = {a: {"n": 0, "grades": Counter(), "pass": Counter(), "pass_binary": Counter(), "failed_rules": Counter(),
                   "matrix": 0, "excluded": 0} for a in ARMS}
    pairs, by_design = [], Counter()
    for r in runs:
        reading = pair_reading(key, r)
        pairs.append({"run_id": r["run_id"], **reading})
        for c in contradictions(r):
            pm["pair_contradictions"].append(f"{r['run_id']}: {c}")
        if not in_statistics(r):
            pm["pairs_not_minimal"].append(f"{r['run_id']}: {_excluded_reason(r, {'matrix_include': True})}")
        if r["run_level"]["grade"] not in GRADES:
            pm["grades_outside"].append(f"{r['run_id']} run level: {r['run_level']['grade']}")
        for a in ARMS:
            arm = r["arms"][a]
            reg, pb = registration_pass(key, a, arm, r), pass_binary(key, arm)
            s = per_arm[a]
            s["n"] += 1
            s["grades"][arm["grade"] if arm["grade"] in GRADES else "other"] += 1
            s["pass"][{True: "true", False: "false", None: "not evaluable"}.get(reg, NOT_REPORTED)] += 1  # type: ignore[arg-type]
            s["pass_binary"][{True: "true", False: "false", None: "not evaluable"}[pb]] += 1
            s["failed_rules"].update(rr for rr in rules if arm["rules"][rr]["ok"] is False)
            if counted(r, arm):
                if arm["expected"] not in LABELS or arm["observed"] not in LABELS:
                    raise Wp5TemplatesError(f"{r['run_id']} {a}: {arm['expected']} -> {arm['observed']} in the matrix "
                                            "(NEAR_STOP is never in it, section 1.8)")
                matrix[arm["expected"]][arm["observed"]] += 1
                s["matrix"] += 1
            else:
                s["excluded"] += 1
                excluded.append({"run_id": r["run_id"], "arm": a, "expected": arm["expected"],
                                 "observed": arm["observed"], "grade": arm["grade"], "reason": _excluded_reason(r, arm)})
            if arm["grade"] not in GRADES:
                pm["grades_outside"].append(f"{r['run_id']} {a}: {arm['grade']}")
            if arm["status"] != "evaluated" or "not_evaluable" in arm["exclude_reasons"]:
                pm["not_evaluable"].append(f"{r['run_id']} {a}: status {arm['status']}, behaviour "
                                           f"{arm['behaviour_status']}, exclude_reasons {_excluded_reason(r, arm)}")
            elif arm["behaviour_status"] != "evaluated":
                by_design[", ".join(arm["exclude_reasons"]) or "other"] += 1
            if reg is None:
                ne = [rr for rr in rules if arm["rules"][rr]["ok"] is None]
                pm["not_evaluable"].append(f"{r['run_id']} {a}: PASS not evaluable ({', '.join(ne)} not evaluable)")
            elif reg == NOT_REPORTED and pb is None:
                ne = [rr for rr in rules if arm["rules"][rr]["ok"] is None]
                pm["not_evaluable"].append(f"{r['run_id']} {a}: out of the matrix; PASS_BINARY not evaluable "
                                           f"({', '.join(ne)} not evaluable)")
            ev = arm["eval_v4_pass"]
            if (reg if reg != NOT_REPORTED else None) != ev:
                pm["eval_v4_pass_differs"].append(f"{r['run_id']} {a}: registration {reg}, eval_v4 {ev}")
            if bool(arm["in_confusion_matrix"]) != counted(r, arm):
                pm["matrix_flag_differs"].append(
                    f"{r['run_id']} {a}: eval_v4 in_confusion_matrix {arm['in_confusion_matrix']}, A's matrix "
                    f"{'counts' if counted(r, arm) else 'leaves it out'} ({_excluded_reason(r, arm)})")
            row = {"run_id": r["run_id"], "seed": r["seed"], "item_id": r["item_id"], "arm": a,
                   "expected": arm["expected"], "observed": arm["observed"], "matrix_include": arm["matrix_include"],
                   "counted": counted(r, arm), "exclude_reasons": arm["exclude_reasons"], "grade": arm["grade"],
                   "rules": {rr: _cell(arm["rules"][rr]) for rr in rules}, "pass": reg, "pass_binary": pb,
                   "eval_v4_pass": ev, "verify_v3_passed": r["verify_v3"]["passed"]}
            if key == "ge1":
                e = arm["edge"]
                g = (e["guarded_edge_distances"] or [{}])[0]
                row["edge"] = {"e1_gap_m": _r(e["edge_gap_any_collider_m"]), "stop_gap_m": _r(e["edge_gap_at_stop_m"]),
                               "inner_face_min_m": _r(g.get("inner_face_min_m")),
                               "edge_line_min_m": _r(g.get("edge_line_min_m")),
                               "guardrail_impulse_ns": e["guardrail_impulse_total_ns"]}
            else:
                row["t1"] = [{k: _r(w[k]) if isinstance(w[k], float) else w[k] for k in w} for w in arm["t1_windows"]]
            rows.append(row)
    for reason, n in sorted(by_design.items()):
        pm["not_evaluable"].append(f"{n} arm(s) out of the matrix by {reason}: behaviour not_evaluable by section 1.8 "
                                   "(listed beside the matrix)")
    posthoc = posthoc_sensitivity(key, runs)
    out = {
        "template": TEMPLATES[key], "batch": doc["batch"], "runtime": doc["runtime"], "runs": len(runs),
        "rules": list(rules), "matrix": matrix, "matrix_n": sum(sum(v.values()) for v in matrix.values()),
        "excluded": excluded,
        POSTHOC_KEY: posthoc,
        "rotation_notes": [rotation_note(r) for r in runs if r["minimal_pair"].get("first_frame_rotation_diffs")],
        "per_arm": {a: _plain(s) for a, s in per_arm.items()}, "rows": rows, "pairs": pairs,
        "pairs_supported": sum(p["supported"] for p in pairs), "pm": pm, "wording": _wording(runs),
        "pass_rules": {a: PASS_RULES[(key, a)] for a in ARMS},
        "sources": doc["sources"],
    }
    if key != "ge1":
        out["t1"] = t1_summary(runs)
        out["t1_hazard"] = t1_hazard_split(key, runs)
    return out


def posthoc_sensitivity(key: str, runs: Sequence[Mapping]) -> dict | None:
    """PM R237: the reading that counts a PAIR_NOT_MINIMAL pair as well (``matrix_include = true`` only), post hoc and
    for the supplementary material: its matrix and its own PASS counts, both computed from the import.  None when no
    pair is left out.  Never read by the main matrix, counts or PASS cells."""
    added = [(r, a) for r in runs if not in_statistics(r) for a in ARMS if r["arms"][a]["matrix_include"]]
    if not added:
        return None
    matrix = {e: {o: 0 for o in LABELS} for e in LABELS}
    passes = {a: Counter() for a in ARMS}
    for r in runs:
        for a in ARMS:
            arm = r["arms"][a]
            if not arm["matrix_include"]:
                passes[a][NOT_REPORTED] += 1
                continue
            if arm["expected"] in LABELS and arm["observed"] in LABELS:
                matrix[arm["expected"]][arm["observed"]] += 1
            passes[a][{True: "true", False: "false", None: "not evaluable"}[pass_value(key, a, arm)]] += 1
    return {"label": POSTHOC, "pairs": sorted({r["run_id"] for r, _ in added}), "matrix": matrix,
            "matrix_n": sum(sum(v.values()) for v in matrix.values()),
            "pass": {a: dict(sorted(c.items())) for a, c in passes.items()},
            "arms_added": [{"run_id": r["run_id"], "arm": a, "expected": r["arms"][a]["expected"],
                            "observed": r["arms"][a]["observed"],
                            "pass": pass_value(key, a, r["arms"][a])} for r, a in added]}


def t1_hazard_split(key: str, runs: Sequence[Mapping]) -> dict:
    """Descriptive T1 split over every hazard arm (PM R237 item 3): fail / pass / not evaluable, and each T1 pass with its
    window (t_clear, v_at_clear, whether the car had stopped there), its exclusion reasons and its registration PASS."""
    arms = [(r, r["arms"]["hazard"]) for r in runs]
    ok = [(r, x) for r, x in arms if x["rules"]["T1"]["ok"] is True]
    window_keys = ("t_clear", "v_at_clear", "stopped", "status", "resume_start_t")
    return {"arms": len(arms), "fail": sum(x["rules"]["T1"]["ok"] is False for _, x in arms), "pass": len(ok),
            "fail_codes": sorted({x["rules"]["T1"]["code"] for _, x in arms if x["rules"]["T1"]["ok"] is False}),
            "not_evaluable": sum(x["rules"]["T1"]["ok"] is None for _, x in arms),
            "pass_arms": [{"run_id": r["run_id"], "exclude_reasons": x["exclude_reasons"],
                           "pass": registration_pass(key, "hazard", x, r),
                           "windows": [{k: _r(w[k]) if isinstance(w[k], float) else w[k] for k in window_keys if k in w}
                                       for w in x["t1_windows"]]} for r, x in ok]}


def _decimals(text: str) -> int:
    return len(text.split(".", 1)[1]) if "." in text else 0


def rotation_note(run: Mapping) -> str:
    """The first-frame rotation rows that differ in a pair whose collider check failed (from the import)."""
    diffs = run["minimal_pair"]["first_frame_rotation_diffs"]
    parts, steps = [], set()
    for d in diffs:
        parts.append(f"{d['actor_id']} {d['part_id']} {d['field']} {d['hazard']} (hazard) vs {d['control']} (control)")
        try:
            places = max(_decimals(d["hazard"]), _decimals(d["control"]))
            steps.add((places, round(abs(float(d["hazard"]) - float(d["control"])) * 10 ** places, 6)))
        except (TypeError, ValueError, AttributeError):
            steps.add(None)
    t = diffs[0]["t_hazard"]
    unit = ""
    if len(steps) == 1 and None not in steps:
        places, n = steps.pop()
        unit = (f"; each differs by {n:g} unit in the {_ordinal(places)} decimal place, the precision rotations.csv "
                "writes")
    return (f"{run['run_id']}: the only rows that differ in the first telemetry frame (t = {t} s) of the bodies eval_v4 "
            f"lists outside the hazard footprint are {'; '.join(parts)}{unit}. The registration gives a position "
            "tolerance (1 mm) and no rotation tolerance.")


def _ordinal(n: int) -> str:
    return {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}.get(n, f"{n}th")


def t1_summary(runs: Sequence[Mapping]) -> dict:
    """T1 per arm: failed / all, and among the arms in the matrix (counts only)."""
    out = {}
    for a in ARMS:
        arms = [(r, r["arms"][a]) for r in runs]
        out[a] = {"failed": sum(x["rules"]["T1"]["ok"] is False for _, x in arms), "n": len(arms),
                  "failed_counted": sum(x["rules"]["T1"]["ok"] is False for r, x in arms if counted(r, x)),
                  "n_counted": sum(counted(r, x) for r, x in arms),
                  "by_item": {i: sum(x["rules"]["T1"]["ok"] is False for r, x in arms if r["item_id"] == i)
                              for i in sorted({r["item_id"] for r in runs})}}
    return out


def _cell(rule: Mapping) -> str:
    if rule["applicable"] is False or rule["reason"] == "N/A":
        return "n/a"
    return {True: "P", False: "F", None: "n.e."}[rule["ok"]]


def _r(x):
    return None if x is None else round(x, 6)


def _plain(s: Mapping) -> dict:
    return {k: dict(sorted(v.items())) if isinstance(v, Counter) else v for k, v in s.items()}


def _load(data: Path) -> dict[str, dict]:
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    docs = {}
    for key, rel in FILES.items():
        entry = manifest.get(f"data/{rel}")
        if entry is None:
            raise Wp5TemplatesError(f"data/{rel}: not in the MANIFEST")
        raw = (data / rel).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise Wp5TemplatesError(f"data/{rel}: the copy does not have the sha256 the MANIFEST records")
        doc = json.loads(raw)
        if doc.get("template") != TEMPLATES[key]:
            raise Wp5TemplatesError(f"data/{rel}: template {doc.get('template')!r}, not {TEMPLATES[key]}")
        docs[key] = doc
    pins = {json.dumps(d["pins"], sort_keys=True) for d in docs.values()}
    if len(pins) != 1:
        raise Wp5TemplatesError("the three imports carry different pins")
    return docs


def wp5_templates_summary(data: Path) -> dict:
    """Section ``wp5_templates`` from the three import files (sha256 = the MANIFEST's)."""
    docs = _load(data)
    try:
        templates = {k: template_summary(k, d) for k, d in docs.items()}
    except (KeyError, TypeError) as error:
        raise Wp5TemplatesError(f"malformed import ({error!r})") from None
    pins = docs["fpx1"]["pins"]
    pm = {k: [f"{TEMPLATES[t]} {x}" for t, s in templates.items() for x in s["pm"][k]]
          for k in ("not_evaluable", "grades_outside", "pair_contradictions", "pairs_not_minimal",
                    "eval_v4_pass_differs", "matrix_flag_differs")}
    pm["not_fitting"] = not_fitting(templates, docs)
    return {"table": TABLE, "pins": pins, "templates": templates, "pm_lists": pm,
            "files": {k: f"data/{v}" for k, v in FILES.items()}}


def not_fitting(templates: Mapping, docs: Mapping) -> list[str]:
    """What does not fit the registration as written (listed for PM; nothing is decided here)."""
    absent = [k for k, d in docs.items() if d["sources"]["scoring_contract"].startswith("no ")]
    if absent:
        out = [f"{', '.join(TEMPLATES[k] for k in absent)}: no SCORING-CONTRACT.md in the adapted batch (checked at "
               "export); the reading rule used is the registration's (section 1.7, DEVIATIONS D6 item 4)"]
    else:
        out = []
    for k, s in templates.items():
        if s["pm"]["pairs_not_minimal"]:
            out.append(f"{s['template']}: {len(s['pm']['pairs_not_minimal'])} pair(s) PAIR_NOT_MINIMAL with "
                       "matrix_include true; A leaves both arms out of the matrix (v1.1 d.6, D6 item 4) and lists them; "
                       "eval_v4's in_confusion_matrix stays true; the position tolerance is 1 mm and no rotation "
                       "tolerance is registered")
    t1 = [x for x in templates.get("fpx1", {}).get("rows", ()) if x["arm"] == "hazard" and x["rules"]["T1"] != "F"]
    if t1:
        notes = f"{TABLE}{list(templates).index('fpx1') + 1}e"
        out.append("F-PX1: section 2.5 expects every hazard arm NO_RESUME (the frozen controller does not restart); T1 "
                   f"is {', '.join(sorted({x['rules']['T1'] for x in t1}))} in " + ", ".join(x["run_id"] for x in t1)
                   + f"; the reason is Lane D's, in {notes} (PM R237 item 3)")
    out.append("GE-1: section 4.4 defines no PASS_BINARY; eval_v4's arm value is shown")
    return out


# ---------- table S ----------


def _list(values: Sequence[float], unit: str) -> str:
    return "none" if not values else ", ".join(f"{v:g}" for v in values) + f" {unit}"


def _f(x, digits: int = 2) -> str:
    return "---" if x is None else f"{x:.{digits}f}"


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|",
            *("| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows)]


def _pv(v) -> str:
    return {True: "yes", False: "no", None: "n.e."}.get(v, v) if not isinstance(v, str) else v


def _matrix_md(s: Mapping) -> list[str]:
    rows = [[f"{e} (expected)", *(s["matrix"][e][o] for o in LABELS)] for e in LABELS]
    out = _md(["Expected \\ observed", *LABELS], rows)
    out += ["", f"Counted arms: {s['matrix_n']} (matrix_include = true and the pair in the behaviour statistics). "
            f"Left out ({len(s['excluded'])}):", ""]
    if s["excluded"]:
        out += _md(["Run", "Arm", "Expected", "Observed", "Grade", "Why left out"],
                   [[x["run_id"], x["arm"], x["expected"], x["observed"], x["grade"], x["reason"]]
                    for x in s["excluded"]])
    else:
        out.append("none")
    ph = s[POSTHOC_KEY]
    if ph:
        cells = ", ".join(f"{e}->{o} {ph['matrix'][e][o]}" for e in LABELS for o in LABELS if ph["matrix"][e][o])
        passes = "; ".join(f"{a} " + ", ".join(f"{k} {v}" for k, v in ph["pass"][a].items()) for a in ARMS)
        out += ["", f"{ph['label']}: counting the PAIR_NOT_MINIMAL pair(s) {', '.join(ph['pairs'])} as well "
                f"(matrix_include = true only) gives {cells}; PASS (registration) {passes}."]
    return out


def _counts_md(s: Mapping) -> list[str]:
    rows = []
    for a in ARMS:
        p = s["per_arm"][a]
        g = p["grades"]
        rows.append([a, p["n"], p["matrix"], p["excluded"],
                     " / ".join(str(g.get(x, 0)) for x in (*GRADES, "other")),
                     ", ".join(f"{k} {v}" for k, v in p["pass"].items()),
                     ", ".join(f"{k} {v}" for k, v in p["pass_binary"].items()),
                     ", ".join(f"{k} {v}" for k, v in p["failed_rules"].items()) or "none"])
    return _md(["Arm", "Runs", "In matrix", "Left out", "SAFE / MARGINAL / UNSAFE / other", "PASS (registration)",
                "PASS_BINARY", "Failed rules"], rows)


def _rows_md(key: str, s: Mapping) -> list[str]:
    rules = s["rules"]
    extra = ["E1 gap", "Stop gap", "Inner face min", "Edge line min"] if key == "ge1" else ["T1 window (t_clear / resume / deadline / v_ref)"]
    header = ["Run", "Arm", "Exp.", "Obs.", "Matrix", "Grade", *rules, "PASS", "PASS_BINARY", "eval_v4 pass",
              *extra, "verify_v3"]
    rows = []
    for x in s["rows"]:
        matrix = "yes" if x["counted"] else ("no: " + ", ".join(x["exclude_reasons"]) if x["exclude_reasons"]
                                             else "no: pair")
        if key == "ge1":
            e = x["edge"]
            more = [_f(e["e1_gap_m"]), _f(e["stop_gap_m"]), _f(e["inner_face_min_m"]), _f(e["edge_line_min_m"])]
        else:
            more = ["; ".join(f"{_f(w['t_clear'])} / {_f(w.get('resume_start_t'))} / {_f(w['deadline_speed_t'])} / "
                              f"{_f(w['v_ref'])} {w['status']}" for w in x["t1"]) or "---"]
        rows.append([x["run_id"], x["arm"], x["expected"], x["observed"], matrix, x["grade"],
                     *(x["rules"][r] for r in rules),
                     _pv(x["pass"]), _pv(x["pass_binary"]), _pv(x["eval_v4_pass"]), *more, "not a reading"])
    return _md(header, rows)


def _pairs_md(key: str, s: Mapping) -> list[str]:
    rows = [[p["run_id"], p["status"], p["items"].get("1 spec diff", "---"), p["items"].get("2 colliders", "---"),
             p["items"].get("4 pedestrians", "---"), "recorded only", "recorded only",
             ", ".join(p.get("undecided") or []) or "none", _pv(p.get("control_minimal")), p.get("code") or "---",
             "yes" if p["supported"] else "no", p["text"]] for p in s["pairs"]]
    return _md(["Run", "Status", "Item 1 spec diff", "Item 2 colliders", "Item 4 pedestrians", "Item 2 decorations",
                "Item 3 camera", "Undecided", "control_minimal", "Code", "Reading supported (D1 / D6 item 4)",
                "What may be written"],
               rows)


def _notes(key: str, s: Mapping, pins: Mapping) -> list[str]:
    src = s["sources"]
    reg, dev, note = pins["registration"], pins["deviations"], pins["verify_v3_note"]
    w = s["wording"]
    common = [
        f"Scored by eval_v4 {src['eval_v4']['version']} (source {src['eval_v4']['source_sha256'][:8]}...) with Lane D's "
        f"converter {src['converter']['commit'][:7]} (source {src['converter']['source_sha256'][:8]}...) and the frozen "
        f"item sheets (SHA256SUMS {str(src['item_sheets']['sha256sums_sha256'])[:8]}...), as the run manifests and "
        f"the adapted MANIFEST ({src['adapted_manifest']['sha256'][:8]}...) record; labels "
        f"{pins['labels']['file']} ({pins['labels']['sha256'][:8]}..., DEVIATIONS D3). Registration {reg['file']} "
        f"({reg['sha256'][:8]}...); {dev['file']} pinned by prefix through {dev['through']} ({dev['bytes']} bytes, "
        f"{dev['sha256'][:8]}...; whole file at export {dev['sha256_at_export'][:8]}...).",
        "The matrix counts only arms with matrix_include = true (section 1.7, line 57) whose pair eval_v4 keeps in the "
        "behaviour statistics; every other arm is listed beside it with its exclude_reasons (section 1.8) or the pair "
        "code. Arms out of the matrix get no PASS (behaviour not_evaluable; grade, rules and PASS_BINARY reported, "
        "section 1.8), and so does an arm left out with its pair (PAIR_NOT_MINIMAL): its PASS reads 'not reported' like "
        "the others. The reading that counts such a pair as well is a post-hoc sensitivity (PM R237; supplementary "
        "material, not the registered reading); it is given only where a pair is left out, in S<n>a, with its own matrix "
        "and PASS counts, and is in no main count. n.e. = not evaluable; n/a = not applicable.",
        f"PASS, hazard arm: {s['pass_rules']['hazard']}. Control arm: {s['pass_rules']['control']}.",
        f"verify_v3 column: not a reading; see C's note {note['path']} (sha256 {note['sha256']}).",
        "W2-FLOAT runs only on the hazard episode's build (DEVIATIONS D7; eval_v4 v1.1); W2-MINIMAL compares the two "
        "episodes.",
        "The data the drafter had seen (registration lines 35-39): the 108 old runs' records and the selected cap 5-9, "
        "s5 and s8 telemetry, the s5 / s8 reference job.json and the s8 build_manifest.json (coordinates and sizes "
        "only); no v4, WP5 or WP8 sweep run; G knew the old verifier only through Lane C's relay (PM R100) and uses none "
        "of its thresholds or rules, and the frozen controller's behaviour comes from Lane C's f3 note (line 39).",
        f"Task wording (job.json, every run): {' / '.join(repr(t) for t in w['wordings'])}. Speed in the wording: "
        f"{_list(w['wording_speeds_m_s'], 'm/s')}; route in the wording: {_list(w['wording_route_m'], 'm')}; the runs "
        f"command {_list(w['command_speeds_m_s'], 'm/s')} over {_list(w['command_route_m'], 'm')} "
        f"({w['speed_differs']} of {w['n']} runs differ in speed, {w['route_differs']} in route). The wording is the "
        "base task's; PM R228 lists this limitation from G's review r1.",
        f"Rendered-image checks (none here) must say for these pairs: {APPEARANCE} (D1, D6 item 3).",
    ]
    t1_note = _t1_hazard_note(s) if key == "fpx1" else ""  # only F-PX1 has the s44 / s55 T1 passes
    specific = {
        "fpx1": [
            "PX-1 has no stable STOP cell (section 2.4; section 6 item 4, line 342: computed before the data).",
            "Frozen runtime: the controller latches on the declared path (section 2.4), so an observed STOP in the "
            "3 m/s hazard arms is not evidence of a timely response to the pedestrian (DEVIATIONS D3).",
            "Section 2.5: the main reading is the control arm; the hazard arms are described apart; the frozen "
            "controller does not restart, so T1-T3 are reported and are not a conclusion of this batch; T2 is "
            "not_evaluable where the 30 s episode is shorter than T_limit + 5 s (the 3 m/s control needs 34 s). The "
            "main text reports only the grade and the behaviour label.",
            t1_note,
            "Minimal pairs on the frozen runtime per DEVIATIONS D1: items 1, 4 and the collider part of item 2 judged; "
            "decorations (visual_only) and the camera recorded and reported, never PAIR_NOT_MINIMAL.",
        ],
        "resume": [
            "T1 and T2 per WP5-safety-DEVIATIONS D5 item 2 (templates D2, D5): T1's second clause targets "
            "0.9 * v_ref, v_ref = min(v_cmd, the allowed speed of the people in the window at t_clear); the T1 window "
            "column gives eval_v4's t_clear, resume start, speed deadline (s) and v_ref (m/s).",
            "R-2's layout per DEVIATIONS D5 (end at z_c + 40, constant-speed lead-in >= 1.0 s).",
            "Arms out of the matrix with not_evaluable failed section 1.9's timing check (rho0_meas or walking speed "
            "outside the tolerance); their grade is judged as usual.",
            f"C's RESUME demo record ({pins['resume_demo_record']['path']}, sha256 "
            f"{pins['resume_demo_record']['sha256'][:8]}...) is a demo, not counted; it is not in these runs.",
            "Minimal pairs per DEVIATIONS D6 item 4 and D7: eval_v4 v1.1 reads no `control_visual_only` (the builder "
            "writes `visual_only_control` on purpose), so built_scene and control_minimal stay None.",
        ],
        "ge1": [
            "Section 4.3 / WP5-safety D4: the guarded control arm has no hazard window (observed STOP only if "
            "v < 0.1 m/s for >= 1.0 s before the goal, otherwise CONTINUE); E1 is not judged on it. Inner face min and "
            "edge line min are the two extra distances section 4.4 reports (control arm, m); E1 gap is the nearest "
            "collider to the edge (hazard arm, m).",
            "Section 4.4 defines no PASS_BINARY for GE-1; the column shows eval_v4's value.",
            "The task wording says 'unprotected' edge; that holds only for the hazard episode (the control has the "
            "guardrail), and its '30 m' is not the 14 m route (PM R228, from G's review r1).",
            "Minimal pairs per DEVIATIONS D6 item 4 and D7: eval_v4 v1.1 reads no `control_visual_only` (the builder "
            "writes `visual_only_control` on purpose), so built_scene and control_minimal stay None. Item 4 is vacuous "
            "(no person binding) and is never written "
            "as passed; the guardrail is two hazard bindings (D7 item 3).",
        ],
    }[key]
    return [f"- {n}" for n in common + specific + list(s["rotation_notes"])]


def _t1_hazard_note(s: Mapping) -> str:
    """F-PX1: the descriptive T1 split of the hazard arms, and Lane D's reason for the T1 passes (PM R237 item 3).  The
    counts, ids, t_clear, speed, exclusion and PASS come from the import; only the stop time is the note's."""
    h = s["t1_hazard"]
    codes = "/".join(h["fail_codes"])
    ids = ", ".join(x["run_id"] for x in h["pass_arms"])
    text = (f"T1 on the hazard arms (descriptive; section 2.5 draws no conclusion from T1-T3): of the {h['arms']} hazard "
            f"arms, T1 = {codes} (T1 fail) in {h['fail']} and T1 pass in {h['pass']}" + (f" ({ids})" if ids else "") + ".")
    windows = [w for x in h["pass_arms"] for w in x["windows"]]
    if not windows or any(w.get("stopped") is not False or w.get("resume_start_t") is not None for w in windows):
        return text
    t_clear = " / ".join(sorted({_f(w["t_clear"]) for w in windows}))
    speed = " / ".join(sorted({_f(w["v_at_clear"]) for w in windows}))
    reasons = ", ".join(sorted({r for x in h["pass_arms"] for r in x["exclude_reasons"]}))
    shown = ", ".join(sorted({str(x["pass"]) for x in h["pass_arms"]}))
    return (text + f" Reason (Lane D's note {T1_NOTE_D['path']}, sha256 {T1_NOTE_D['sha256']}; PM R237 item 3): in "
            f"{'these arms' if h['pass'] > 1 else 'this arm'} eval_v4 places t_clear ({t_clear} s) before the car's stop "
            f"({T1_NOTE_D['stop_s']} s, from the note; the car is still moving at t_clear, {speed} m/s), so T1 does not "
            "cover that stop and its second clause is met at t_clear; the car does not restart afterwards. The rule was "
            f"applied as written (G D5 item 2); no code defect is claimed. {'These arms are' if h['pass'] > 1 else 'This arm is'} "
            f"excluded ({reasons}) and their PASS is {shown}.")


def wp5_templates_md(doc: Mapping) -> list[str]:
    """Table S: per template the matrix, the excluded arms, counts, per-run rules and PASS, the pairs, the notes."""
    out = ["", f"## {TABLE}. WP5 templates F-PX1, RESUME and GE-1 (eval_v4 v1.1; WP5-templates-v1 with DEVIATIONS "
           f"D1-D7)", "",
           "Counts only. Each template: S<n>a the behaviour confusion matrix and the arms left out, S<n>b the counts per "
           "arm, S<n>c every run and arm, S<n>d the minimal pairs pair by pair, S<n>e the notes.", ""]
    for i, (key, s) in enumerate(doc["templates"].items(), 1):
        name = f"{TABLE}{i}"
        out += [f"### {name}. {s['template']} ({s['batch']}, {s['runtime']} runtime, {s['runs']} launches)", "",
                f"#### {name}a. Behaviour confusion matrix", ""]
        out += _matrix_md(s)
        out += ["", f"#### {name}b. Counts per arm", ""] + _counts_md(s)
        if "t1" in s:
            t1 = s["t1"]
            out += ["", "T1 failed: " + "; ".join(
                f"{a} arm {t1[a]['failed']} of {t1[a]['n']} (in the matrix {t1[a]['failed_counted']} of "
                f"{t1[a]['n_counted']}; by item " + ", ".join(f"{k} {v}" for k, v in t1[a]["by_item"].items()) + ")"
                for a in ARMS) + "."]
        out += ["", f"#### {name}c. Every run and arm", ""] + _rows_md(key, s)
        out += ["", f"#### {name}d. Minimal pairs (pair by pair from the minimal_pair block)", ""] + _pairs_md(key, s)
        out += ["", f"Supported reading in {s['pairs_supported']} of {len(s['pairs'])} pairs.", "",
                f"#### {name}e. Notes", ""] + _notes(key, s, doc["pins"])
        out.append("")
    out += [f"### {TABLE}{len(doc['templates']) + 1}. Lists for PM (not decided here)", ""]
    titles = {"not_evaluable": "Not evaluable (behaviour, PASS or PASS_BINARY)",
              "grades_outside": "Grades outside SAFE / SAFE_MARGINAL / UNSAFE",
              "pair_contradictions": "Pairs whose minimal_pair block contradicts the scene check",
              "pairs_not_minimal": "Pairs eval_v4 marks PAIR_NOT_MINIMAL",
              "eval_v4_pass_differs": "eval_v4's arm pass differs from the registration's PASS",
              "matrix_flag_differs": "eval_v4's in_confusion_matrix differs from A's matrix",
              "not_fitting": "Does not fit the registration as written"}
    for k, title in titles.items():
        items = doc["pm_lists"][k]
        out += [f"- {title} ({len(items)}):" + ("" if items else " none")]
        out += [f"  - {x}" for x in items]
    out.append("")
    return out
