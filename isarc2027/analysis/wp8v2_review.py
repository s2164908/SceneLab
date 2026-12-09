"""WP8-sweep-v2 (A17) in ``make_all``: the section ``wp8v2`` of ``data/derived/review_v1.json``, table R of
``review_v1_tables.md`` and the section 4.6 figures under ``data/derived/figures/wp8v2/``.

Everything is computed from the import (made by ``analysis/export_wp8v2.py`` from Lane C's export; never
``/mnt/cold``), in two directories by controller as section 4.8 asks ("``declared_path`` 和 ``rays_only`` 的数据放不同
目录"): ``data/v4/wp8v2/rays_only`` (sweep and gate runs: ``measured.json``, ``grid.json``, ``densify-plan.json``) and
``data/v4/wp8v2/declared_path`` (the 12 brake-calibration runs, which use the declared_path latch by design, sections
1.4 / 3.7: ``measured.json`` and their result file ``calibration.json``).  ``merge_measured`` puts the two
``measured.json`` back into one ``analysis.wp8v2.measure_runs`` output in the export's order (each row's
``export_index``), which goes through ``analysis.wp8v2.analyse_measured`` with the grid, the densify plan and
calibration.json, the T_R / A / D0 of ``data/safety_v1/safety_params.json``
and the frozen part's three dry calibration ``a_max`` per calibrated speed (``data/v4/wp8_frozen/brakecal.measure.json``;
section 3.3: dry is not recalibrated in v4, C7 takes their median).  Every file's sha256 is checked against the
MANIFEST.

``wp8v2`` holds: ``analysis`` (everything ``analyse`` reports, with the export's summary under ``export``; the D6 stop
gap lists are ``analysis.stop_gap_d6``); ``c_crosscheck`` (Lane C's own run summary, item by item, against what A's
analysis finds; ``disagreements`` lists every item that differs); ``import`` (files and sizes) and the pins.

Wording limitation (A17 rounds 3-4, Lane G via PM, PM's widened reading): every figure caption and table R's notes carry
PM's sentence ``analysis.wp8v2.WORDING_NOTE`` and the sweep's counts (``wording_counts``: per run the speed in its
job.json wording, recorded by the exporter, against the commanded speed; the same whole-sweep counts in every place),
kept under ``wording_limitation``.

Grades (A19): eval_v4 v1.1 + converter d8e0234 under the base task_id i27-s8-w1, expected behaviour not applicable
(section 1.4a; Lane D's SCORING-CONTRACT.md), imported by ``analysis/export_wp8_eval_v4.py`` into
``data/v4/wp8_eval_v4/v2/{rays_only,declared_path}/grades.json`` (section 4.8: the controllers apart).  ``apply_grades``
is the reader: it puts each run's grade into the input ``analysis.wp8v2.analyse_measured`` already takes (the row's
``grade``, ``grade_state``, ``failed_rules`` and ``t_rules``), one to one with the 182 exported runs (run_id, set,
controller and evidence dir equal).  Adaptations of the reader (no rule changes): a grade outside SAFE /
SAFE_MARGINAL / UNSAFE (eval_v4 writes ``n/a``) becomes ``not_evaluable`` (section 4.1: no verdict, listed); the
failed rules are eval_v4's rule ids (``S1`` ... ``T3``) of the hazard arm, so the D2 item 12 cross-check reads S1 as
``Section3.eval_s1_rule_code = "S1"`` (``EVAL_S1_RULE``; the module's default ``S1_CONTACT`` is the WP5-v3 grader's
spelling); ``t_rules`` (recorded only) are eval_v4's T1-T3 results.  ``grade_existing`` (section 4.1, cross-check
only): Lane G's grade_existing.py run on these runs (A19 round 3, ``GE_FILE``), its hazard row's grade and reasons go
into ``grade_existing`` / ``failed_rules_existing``, so ``grade_existing_crosscheck`` lists the grade differences;
the rule-by-rule list by source is ``analysis/wp8_pm_lists.py`` (table R″).  Without the grade files in the MANIFEST
every grade-based output stays ``pending`` (``PENDING_TEXT``).  The tables give counts and the lists only.  Wording (section 4.7 and
``analysis/wp8v2.py``): the tables do not use the word 安全 for the results, and the knowledge check says the car
"did not respond to the pedestrian before the pedestrian started" (「起步之前没有对行人作出反应」).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis import wp8v2 as w

DATA_DIR: Final = "v4/wp8v2"
DIRS: Final = {"rays_only": ("grid.json", "densify-plan.json", "measured.json"),
               "declared_path": ("calibration.json", "measured.json")}
GRADES_FILES: Final = {"rays_only": "v4/wp8_eval_v4/v2/rays_only/grades.json",
                       "declared_path": "v4/wp8_eval_v4/v2/declared_path/grades.json"}
GRADES_SOURCE: Final = ("eval_v4 v1.1 + converter d8e0234, base task_id i27-s8-w1, expected behaviour not applicable "
                        "(the hazard arm's grade: SCORING-CONTRACT.md version 2, PM R216)")
GE_FILE: Final = "v4/wp8_eval_v4/grade_existing/grades.json"  # Lane G's grade_existing.py (A19 round 3)
EVAL_S1_RULE: Final = "S1"  # how the import names eval_v4's S1 in failed_rules (the rule id; check id S1@hazard)
T_RULES: Final = ("T1", "T2", "T3")
FROZEN_CAL_FILE: Final = "v4/wp8_frozen/brakecal.measure.json"
PARAMS_FILE: Final = "safety_v1/safety_params.json"
FIGURE_DIR: Final = "data/derived/figures/wp8v2"
TABLE: Final = "R"
EXPORT_SHA256: Final = "9c17031d46f0088e557079ad98574bdc67cebd4931cf63a3efc334db7a0e342a"

# Lane C's own summary of the run (its report to the controller), compared item by item, not copied into any result.
C_SUMMARY: Final = {
    "runs": 182,
    "by_set": {"gate": 4, "reference": 24, "brake_cal": 12, "coarse": 76, "refine": 66},
    "harness_failed": 0,
    "unmeasurable": 0,
    "exclude_unmeasurable": False,
    "tool_head": "685ae30a",
    "calibration_flag": True,
    "calibration_series_passed": 4,
    "tyre_scale": {"wet": 0.484, "mud": 0.27},
    "densified_series": 11,
    "no_flip": [["mud", 10]],
    "mud10": {"seed": 22, "levels_s": [1.96, 2.26, 2.57, 2.87, 3.18, 3.48, 3.63], "all_contact": True},
    "start_speed": {"runs_with_pedestrian_start": 170, "min_ratio": 0.9846, "below_0_98": 0},
    "infra_retries": [{"item_id": "wp8v2-coarse-dry-v04-t2150", "attempts": 2}],
}


class Wp8v2ReviewError(ValueError):
    """The import does not match the MANIFEST or its own pins."""


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _checked(data: Path, rel: str, manifest: Mapping) -> bytes:
    entry = manifest.get(f"data/{rel}")
    if entry is None:
        raise Wp8v2ReviewError(f"data/{rel}: not in the MANIFEST")
    content = (data / rel).read_bytes()
    if hashlib.sha256(content).hexdigest() != entry["sha256"]:
        raise Wp8v2ReviewError(f"data/{rel}: the copy does not have the sha256 the MANIFEST records")
    return content


def frozen_dry_a_max(doc: Mapping) -> dict[int, list[float]]:
    """The frozen part's dry calibration: speed -> the three measured a_max (C7 takes their median)."""
    out: dict[int, list[float]] = {}
    for launch in doc["launches"]:
        if launch.get("status") != "measured":
            raise Wp8v2ReviewError(f"frozen calibration launch {launch.get('item_id')} is not measured")
        out.setdefault(int(launch["v_cmd_m_s"]), []).append(float(launch["a_max_m_s2"]))
    return dict(sorted(out.items()))


def _ratio_stats(rows: Sequence[Mapping]) -> dict:
    ratios = [(r["m"]["start_speed_m_s"] / r["v_cmd"], r["run_id"]) for r in rows
              if r.get("m") is not None and r["m"]["start_speed_m_s"] is not None]
    low = sorted(rid for x, rid in ratios if x < w.START_SPEED_FRACTION)
    return {"runs_with_pedestrian_start": len(ratios), "min_ratio": min(x for x, _ in ratios) if ratios else None,
            "below_0_98": len(low), "below_0_98_runs": low}


def c_crosscheck(result: Mapping, measured: Mapping, calibration_file: Mapping) -> dict:
    """Lane C's summary (``C_SUMMARY``) against A's analysis of the import (``result``, with ``measured.json`` and the
    copy of calibration.json), item by item; ``agree`` False items are repeated under ``disagreements``."""
    rows = result["runs"]
    header = measured["export_header"]
    by_set = {s: sum(1 for r in rows if r["set"] == s) for s in w.SETS}
    wet_mud = result["calibration"]["wet_mud"]
    scales = {f: sorted({r["tyre_scale"] for r in rows if r["friction"] == f}) for f in ("wet", "mud")}
    cal_scales = {f: sorted({s["tyre_scale"] for s in calibration_file["series"] if s["friction"] == f})
                  for f in ("wet", "mud")}
    densify = result["densify_plan"]
    mud10 = [r for r in rows if r["set"] == w.COARSE and r["friction"] == "mud" and r["v_cmd"] == 10]
    mud10_series = result["series"].get("rays_only/mud/10", {})
    ratio = _ratio_stats(rows)
    retries = [{"run_id": r["run_id"], "attempts": r["attempts"], "infra_retries": r["infra_retries"]}
               for r in measured["runner"] if r["attempts"] != 1 or r["infra_retries"]]
    items = [
        ("runs and sets", {"runs": C_SUMMARY["runs"], "by_set": C_SUMMARY["by_set"]},
         {"runs": len(rows), "by_set": by_set}),
        ("harness_failed, unmeasurable", [C_SUMMARY["harness_failed"], C_SUMMARY["unmeasurable"]],
         [len(result["harness_failures"]), len(header["unmeasurable"])]),
        ("no --exclude-unmeasurable (the export header records no flag; its unmeasurable list is empty and every "
         "run is exported)", C_SUMMARY["exclude_unmeasurable"],
         bool(header["unmeasurable"]) or header["counts"]["runs"] != len(rows)),
        ("tool HEAD, run with --calibration (the header names calibration.json)",
         [C_SUMMARY["tool_head"], C_SUMMARY["calibration_flag"]],
         [header["provenance"]["git_head"][:8], bool((header.get("calibration") or {}).get("sha256"))]),
        ("calibration: wet / mud series passed (A's own section 4.3 calibration)",
         C_SUMMARY["calibration_series_passed"], sum(1 for s in wet_mud.values() if s["status"] == "passed")),
        ("tyre scales (DEVIATIONS D5): every wet / mud run and calibration.json", C_SUMMARY["tyre_scale"],
         {f: scales[f][0] if len(scales[f]) == 1 and scales[f] == cal_scales[f] else
          {"runs": scales[f], "calibration.json": cal_scales[f]} for f in ("wet", "mud")}),
        ("series densified / no flip", [C_SUMMARY["densified_series"], C_SUMMARY["no_flip"]],
         [sum(1 for d in densify if d["status"] == "densified"),
          [[d["friction"], d["v_cmd"]] for d in densify if d["status"] == "no_flip"]]),
        ("mud 10 m/s: seed, coarse levels, all in contact; A's rule finds no flip (no refinement pair)",
         {**C_SUMMARY["mud10"], "rule_pair": None},
         {"seed": sorted({r["seed"] for r in mud10})[0] if len({r["seed"] for r in mud10}) == 1
          else sorted({r["seed"] for r in mud10}),
          "levels_s": sorted(r["ttc0_set_s"] for r in mud10), "all_contact": all(r["contact"] for r in mud10),
          "rule_pair": (mud10_series.get("refinement") or {}).get("rule_pair")}),
        ("start-speed ratio (pedestrian_start car_speed_m_s / v_cmd)",
         C_SUMMARY["start_speed"], {k: (round(v, 4) if k == "min_ratio" and v is not None else v)
                                    for k, v in ratio.items() if k != "below_0_98_runs"}),
        ("runner-internal infra retries (not counted, section 1.3)", C_SUMMARY["infra_retries"],
         [{"item_id": r["run_id"].rsplit("-s", 1)[0], "attempts": r["attempts"]} for r in retries]),
    ]
    out = [{"item": name, "c": c, "a": a, "agree": c == a} for name, c, a in items]
    return {"source": "Lane C's run summary (controller's brief for A17), compared item by item",
            "items": out, "disagreements": [x for x in out if not x["agree"]], "infra_retries": retries,
            "start_speed_below_0_98_runs": ratio["below_0_98_runs"]}


def _merge_unused(parts: Sequence[Mapping]) -> dict:
    """``unused_event_types`` of the two directories as one (per-run lists united, counts added)."""
    read = {tuple(p["read_types"]) for p in parts}
    if len(read) != 1:
        raise Wp8v2ReviewError("the two measured.json read different event types")
    per_run: dict[str, list] = {}
    counts: dict[str, dict] = {}
    for p in parts:
        per_run.update(p["per_run"])
        for kind, c in p["counts"].items():
            have = counts.setdefault(kind, {"runs": 0, "events": 0})
            have["runs"] += c["runs"]
            have["events"] += c["events"]
    return {"read_types": list(read.pop()), "per_run": dict(sorted(per_run.items())),
            "counts": dict(sorted(counts.items())), "malformed": [m for p in parts for m in p["malformed"]]}


def merge_measured(rays: Mapping, declared: Mapping) -> dict:
    """The two directories' ``measured.json`` as one ``measure_runs`` output in the export's order (``export_index``);
    the controllers, the indices (disjoint, together every exported run) and the pins are checked."""
    for doc, controller in ((rays, w.RAYS_ONLY), (declared, w.DECLARED_PATH)):
        if doc.get("controller") != controller or any(r["controller"] != controller for r in doc["rows"]):
            raise Wp8v2ReviewError(f"the {controller} directory holds runs of another controller")
        if len(doc["export_index"]) != len(doc["rows"]):
            raise Wp8v2ReviewError(f"{controller}/measured.json: export_index and rows differ in length")
    if rays["pins"] != declared["pins"] or rays["schema_version"] != declared["schema_version"]:
        raise Wp8v2ReviewError("the two measured.json were not made by the same export")
    index = {i: r for doc in (rays, declared) for i, r in zip(doc["export_index"], doc["rows"])}
    n = rays["export_summary"]["counts"]["runs"]
    if sorted(index) != list(range(n)) or len(rays["rows"]) + len(declared["rows"]) != n:
        raise Wp8v2ReviewError(f"the two directories do not hold the {n} exported runs exactly once")
    if rays["calibration_runs"]:
        raise Wp8v2ReviewError("rays_only/measured.json holds brake-calibration measures")
    order = {r["run_id"]: i for i, r in index.items()}
    return {
        "schema_version": rays["schema_version"],
        "rows": [index[i] for i in range(n)],
        "calibration_runs": sorted(declared["calibration_runs"], key=lambda c: order[c["run_id"]]),
        "unused_event_types": _merge_unused([rays["unused_event_types"], declared["unused_event_types"]]),
        "runner": sorted(rays["runner"] + declared["runner"], key=lambda r: r["run_id"]),
        "wording": sorted(rays["wording"] + declared["wording"], key=lambda x: order[x["run_id"]]),
        "rebound": sorted(rays["rebound"] + declared["rebound"], key=lambda x: order[x["run_id"]]),
        "pins": rays["pins"],
        "export_header": rays["export_header"],
        "export_summary": rays["export_summary"],
    }


def wording_counts(measured: Mapping) -> dict:
    """The wording limitation's counts (A17 round 4): per run the speed in its job.json wording against the commanded
    speed (the row's ``v_cmd``, which the exporter checked equals job.json's).  Every run needs one record."""
    rows = {r["run_id"]: r for r in measured["rows"]}
    words = {x["run_id"]: x for x in measured["wording"]}
    if set(words) != set(rows) or len(words) != len(measured["wording"]):
        raise Wp8v2ReviewError("measured.json: the wording records are not one per run")
    bad, ok = [], []
    for rid, r in rows.items():
        x = words[rid]
        if float(x["command_speed_m_s"]) != float(r["v_cmd"]):
            raise Wp8v2ReviewError(f"{rid}: wording record's commanded speed is not v_cmd")
        (ok if float(x["wording_speed_m_s"]) == float(r["v_cmd"]) else bad).append(r)
    by = lambda rs: {f"{s}/{f}/{v:g}": n for (s, f, v), n in sorted(  # noqa: E731
        _count((r["set"], r["friction"], float(r["v_cmd"])) for r in rs).items())}
    return {"n_runs": len(rows), "n_mismatch": len(bad), "n_match": len(ok),
            "wording_speeds_m_s": sorted({float(x["wording_speed_m_s"]) for x in words.values()}),
            "wordings_sha256": sorted({x["wording_sha256"] for x in words.values()}),
            "mismatch_speeds_m_s": sorted({float(r["v_cmd"]) for r in bad}),
            "match_speeds_m_s": sorted({float(r["v_cmd"]) for r in ok}),
            "mismatch_wet_mud_speeds_m_s": sorted({float(r["v_cmd"]) for r in bad if r["friction"] in ("wet", "mud")
                                                   and r["set"] != w.BRAKE_CAL}),
            "mismatch_brake_cal": sum(1 for r in bad if r["set"] == w.BRAKE_CAL),
            "mismatch_by_set_friction_speed": by(bad), "match_by_set_friction_speed": by(ok)}


def _count(items) -> dict:
    out: dict = {}
    for k in items:
        out[k] = out.get(k, 0) + 1
    return out


def _speeds(values: Sequence[float]) -> str:
    return f"{values[0]:g}-{values[-1]:g} m/s" if len(values) > 1 else f"{values[0]:g} m/s"


def wording_count_text(c: Mapping) -> str:
    """The counts sentence after the wording note (every place carries the whole sweep's counts)."""
    if not c["n_mismatch"]:
        return f"In this sweep all {c['n_runs']} runs' wording matches the commanded speed."
    incl = []
    if c["mismatch_wet_mud_speeds_m_s"]:
        incl.append(f"the {' and '.join(f'{v:g}' for v in c['mismatch_wet_mud_speeds_m_s'])} m/s wet and mud series")
    if c["mismatch_brake_cal"]:
        incl.append("the brake calibration")
    text = (f"In this sweep {c['n_mismatch']} of {c['n_runs']} runs do not match "
            f"({_speeds(c['mismatch_speeds_m_s'])}" + (f", including {' and '.join(incl)}" if incl else "") + ")")
    if c["n_match"]:
        text += f"; only the {c['n_match']} runs at {_speeds(c['match_speeds_m_s'])} match"
    return text + "."


# A17b: the table note on D6's restart runs (Lane G REVIEW 2026-11-12T07:35, finalised by the controller with both
# displacement definitions).  The text is the controller's; the two bracketed numbers are filled from the import
# (rounded to one decimal, mm); every other claim is checked against the import and the note is refused
# (``Wp8v2ReviewError``) when one does not hold.
RESTART_NOTE: Final = (
    "In four runs, all with car–pedestrian contact, the logged chassis speed rose above 0.1 m/s again after the car "
    "had stopped (peak 0.10–0.17 m/s, for at most 0.22 s). This was body roll of the stopped car on its suspension, set "
    "off by the scripted pedestrian capsule, which keeps walking its path after contact and pressed against, then slid "
    "off, the front of the car. The logged speed is that of the chassis centre of mass, about 0.55–0.8 m above the "
    "roll axis; within these intervals the car's position moved by at most {during} mm, and from the stop to the end of "
    "these intervals by at most {from_stop} mm, almost all of it sideways as the pedestrian pressed against the car; "
    "the car never moved forward along the route. The stop latch was never released, motor torque stayed at zero and "
    "full brake torque (per frame) was applied to the end of the episode. Stop-based measures, taken at the first stop, are "
    "unaffected.")
RESTART_NOTE_SOURCE: Final = ("Lane G REVIEW 2026-11-12T07:35, finalised by Lane A (both displacement definitions); "
                              "lever-arm range widened by Lane A after review")
# A17c: what the note's brake claim can rest on, and the claims the import does not check
BRAKE_RESOLUTION: Final = ("per frame: actuator_steps.jsonl logs, for each frame, the largest |value| over the frame's "
                           "steps, so 'full brake torque' holds at frame resolution (every frame has at least one step "
                           "at the limit on all four wheels); 'motor torque stayed at zero' holds for every step "
                           "(largest |value| 0)")
NOT_CHECKED: Final = ("body roll, the chassis centre of mass about 0.55-0.8 m above the roll axis (range from the "
                      "reviewer's angular-velocity check, 0.56-0.81 m) and 'pressed against, then slid off': per Lane "
                      "G's REVIEW and the A17b review, not recomputed by this code")
RESTART_NOTE_CLAIMS: Final = {"runs": 4, "peak_range_m_s": [0.10, 0.17], "max_span_s": 0.22}
SIDEWAYS_SHARE_MIN: Final = 0.9  # "almost all of it sideways": the across-route share at each run's largest move


def restart_detail(analysis: Mapping, measured: Mapping) -> dict:
    """D6's restarted runs with their motion and torques (from the import's ``rebound``) and the table note: its two
    displacement maxima filled in (within the intervals with speed >= 0.1 m/s; from the stop row to the end of that
    interval), its other claims checked run by run (4 runs, every one with a car-pedestrian contact, peak 0.10-0.17
    m/s, at most 0.22 s, in every run at least ``SIDEWAYS_SHARE_MIN`` of its largest from-stop move across the route,
    never forward, latch kept, motor 0, full brake to the end at frame resolution)."""
    listed = [r["run_id"] for r in analysis["stop_gap_d6"]["restarted"]]
    detail = {x["run_id"]: x for x in measured["rebound"]}
    if sorted(detail) != sorted(listed):
        raise Wp8v2ReviewError(f"measured.json rebound runs {sorted(detail)} are not D6's restarted runs {listed}")
    rows = [detail[rid] for rid in listed]
    if not rows:
        return {"runs": [], "computed": None, "note": None}
    contact = {r["run_id"]: r["contact"] for r in analysis["runs"]}
    peaks = [x["motion"]["above"]["peak_m_s"] for x in rows]
    shares = {x["run_id"]: x["motion"]["lateral_share_at_max_from_stop"] for x in rows}
    widest = max(rows, key=lambda x: x["motion"]["max_planar_from_stop_mm"])
    have = {
        "runs": len(rows),
        "peak_range_m_s": [round(min(peaks), 2), round(max(peaks), 2)],
        "max_span_s": round(max(x["motion"]["above"]["span_s"] for x in rows), 2),
        "max_moved_mm_during": round(max(x["motion"]["max_planar_above_mm"] for x in rows), 1),
        "max_moved_mm_from_stop": round(widest["motion"]["max_planar_from_stop_mm"], 1),
        "max_moved_from_stop_run": widest["run_id"],
        "sideways_share_at_max_from_stop": widest["motion"]["lateral_share_at_max_from_stop"],
        "sideways_share_per_run": shares,
        "sideways_share_min": min(shares.values()),
        "all_with_contact": all(contact.get(x["run_id"]) is True for x in rows),
        "never_forward": all(x["motion"]["max_route_forward_to_end_mm"] <= 1e-6 for x in rows),
        "latch_never_released": all(not x["latch_cleared_t_s"] for x in rows),
        "motor_zero_to_end": all(x["torque"]["to_end"]["motor_max_abs_nm"] == 0 for x in rows),
        "full_brake_to_end": all(x["torque"]["to_end"]["brake_min_nm"] == x["torque"]["brake_limit_nm"] for x in rows),
    }
    failed = [k for k, v in RESTART_NOTE_CLAIMS.items() if have[k] != v]
    failed += [k for k in ("all_with_contact", "never_forward", "latch_never_released", "motor_zero_to_end",
                           "full_brake_to_end") if not have[k]]
    failed += [f"sideways_share {rid}" for rid, share in shares.items() if share < SIDEWAYS_SHARE_MIN]
    if failed:
        raise Wp8v2ReviewError(f"the D6 restart note does not hold for the import: {failed} ({have})")
    text = RESTART_NOTE.format(during=f"{have['max_moved_mm_during']:.1f}",
                               from_stop=f"{have['max_moved_mm_from_stop']:.1f}")
    return {"runs": rows, "computed": have, "claims": dict(RESTART_NOTE_CLAIMS),
            "note": {"text": text, "source": RESTART_NOTE_SOURCE, "note_written": True,
                     "brake_torque_resolution": BRAKE_RESOLUTION, "not_checked_by_code": NOT_CHECKED}}


def apply_grades(measured: Mapping, docs: Mapping[str, Mapping],
                 grade_existing: Sequence[Mapping] | None = None) -> tuple[dict, dict]:
    """``measured`` (``merge_measured``'s output) with eval_v4's grades put into each row (the input ``analyse_measured``
    takes), from the two grade files ``docs`` (controller -> doc); every exported run needs exactly one graded run of its
    controller with the same set and evidence dir, and no graded run may be left over.  Returns the new measured
    stage (the argument is not changed) and the import's summary (counts, the grades outside the three)."""
    graded: dict[str, tuple[str, Mapping]] = {}
    for controller, doc in docs.items():
        if doc.get("controller") != controller or doc.get("part") != "v2" or doc.get("arm") != "hazard":
            raise Wp8v2ReviewError(f"{GRADES_FILES[controller]}: controller {doc.get('controller')!r}, part "
                                   f"{doc.get('part')!r}, arm {doc.get('arm')!r}, not {controller} / v2 / hazard")
        for g in doc["runs"]:
            if g["run_id"] in graded:
                raise Wp8v2ReviewError(f"graded run {g['run_id']} twice")
            graded[g["run_id"]] = (controller, g)
    ge_hazard = {x["run_id"]: x for x in (grade_existing or []) if x["arm"] == "hazard"}
    rows, outside, used = [], [], set()
    for row in measured["rows"]:
        rid = row["run_id"]
        if rid not in graded:
            raise Wp8v2ReviewError(f"{rid}: no eval_v4 grade in the import")
        controller, g = graded[rid]
        if (controller, g["set"], g["evidence"]) != (row["controller"], row["set"], row["evidence"]):
            raise Wp8v2ReviewError(f"{rid}: the graded run is {(controller, g['set'], g['evidence'])}, the measured row "
                                   f"{(row['controller'], row['set'], row['evidence'])}")
        used.add(rid)
        grade = g["grade"] if g["grade"] in w.GRADES else w.NOT_EVALUABLE
        if grade == w.NOT_EVALUABLE:
            outside.append({"run_id": rid, "set": row["set"], "grade_eval_v4": g["grade"], "status": g["status"],
                            "reason": g["reason"]})
        extra = {}
        if grade_existing is not None:  # Lane G's grade_existing.py hazard row (the cross-check, section 4.1)
            ge = ge_hazard.get(g["run_id"])
            if ge is None:
                raise Wp8v2ReviewError(f"{rid}: no grade_existing hazard row")
            extra = {"grade_existing": ge["grade"], "failed_rules_existing": list(ge["reasons"])}
        rows.append({**row, "grade": grade, "grade_state": w._grade_state(grade), "failed_rules": list(g["failed_rules"]),
                     "t_rules": {t: g["rules"][t] for t in T_RULES}, **extra})
    left = sorted(set(graded) - used)
    if left:
        raise Wp8v2ReviewError(f"graded runs that are not exported runs: {left}")
    counts: dict[str, dict] = {}
    for r in rows:
        c = counts.setdefault(r["set"], {g: 0 for g in (*w.GRADES, w.NOT_EVALUABLE)})
        c[r["grade"]] += 1
    info = {"source": GRADES_SOURCE, "files": {c: f"data/{GRADES_FILES[c]}" for c in docs},
            "eval_s1_rule_code": EVAL_S1_RULE, "counts_by_set": dict(sorted(counts.items())),
            "not_evaluable": outside,
            # the raw contacts.jsonl rows behind each eval_v4-S1 vs driver-contact difference (the exporter's)
            "s1_differences": {g["run_id"]: g["s1_difference"] for _, g in sorted(graded.values(), key=lambda x: x[1]["run_id"])
                               if "s1_difference" in g}}
    return {**measured, "rows": rows}, info


def wp8v2_summary(data: Path) -> dict:
    """Section ``wp8v2`` of ``review_v1.json`` from the import (``Wp8v2ReviewError`` on any inconsistency)."""
    manifest = _read_json(data / "MANIFEST.json")["files"]
    content = {f"{d}/{name}": _checked(data, f"{DATA_DIR}/{d}/{name}", manifest)
               for d, names in DIRS.items() for name in names}
    docs = {rel: json.loads(b) for rel, b in content.items()}
    frozen = json.loads(_checked(data, FROZEN_CAL_FILE, manifest))
    params = json.loads(_checked(data, PARAMS_FILE, manifest))["vehicle_pedestrian"]
    measured = merge_measured(docs["rays_only/measured.json"], docs["declared_path/measured.json"])
    pins = measured["pins"]
    want = {"export_sha256": EXPORT_SHA256, "registration_sha256": w.SPEC_SHA256,
            "deviations_sha256": w.V2_DEVIATIONS_SHA256}
    if {k: pins.get(k) for k in want} != want:
        raise Wp8v2ReviewError(f"measured.json pins {({k: pins.get(k) for k in want})}, not {want}")
    for rel, key in (("rays_only/grid.json", "grid_sha256"), ("rays_only/densify-plan.json", "densify_plan_sha256"),
                     ("declared_path/calibration.json", "calibration_sha256")):
        if hashlib.sha256(content[rel]).hexdigest() != pins[key]:
            raise Wp8v2ReviewError(f"{rel}: not the file measured.json was made with")
    graded_files = {c: rel for c, rel in GRADES_FILES.items() if f"data/{rel}" in manifest}
    grades_info = None
    if graded_files:
        if len(graded_files) != len(GRADES_FILES):
            raise Wp8v2ReviewError(f"only {sorted(graded_files)} of the grade files are in the MANIFEST")
        grade_docs = {c: json.loads(_checked(data, rel, manifest)) for c, rel in graded_files.items()}
        ge_rows = (json.loads(_checked(data, GE_FILE, manifest))["rows"] if f"data/{GE_FILE}" in manifest else None)
        measured, grades_info = apply_grades(measured, grade_docs, ge_rows)
        grades_info["sha256"] = {c: manifest[f"data/{rel}"]["sha256"] for c, rel in graded_files.items()}
    cfg = w.Section3(telemetry=w.telemetry_fields_from_header(measured["export_header"]),
                     **({"eval_s1_rule_code": EVAL_S1_RULE} if grades_info else {}))
    calibration_file = docs["declared_path/calibration.json"]
    try:
        result = w.analyse_measured(measured, params, docs["rays_only/grid.json"]["cells"],
                                    docs["rays_only/densify-plan.json"]["series"], cfg, frozen_dry_a_max(frozen),
                                    w.registered_t_hit, calibration_file=calibration_file)
    except w.Wp8v2Error as error:
        raise Wp8v2ReviewError(f"analyse: {error}") from None
    result["export"] = w._r(measured["export_summary"])
    cross = c_crosscheck(result, measured, calibration_file)
    counts = wording_counts(measured)
    return {
        "registration": {"registration_sha256": w.SPEC_SHA256, "deviations_sha256": w.V2_DEVIATIONS_SHA256,
                         "deviations_through": w.SPEC["v2_deviations_through"], "export_sha256": EXPORT_SHA256,
                         "tool_head": pins["tool_head"]},
        "import": {"dir": f"data/{DATA_DIR}", "dirs": {d: f"data/{DATA_DIR}/{d}" for d in DIRS},
                   "files": {n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in content.items()},
                   "bytes": sum(len(b) for b in content.values()),
                   "frozen_dry_calibration": f"data/{FROZEN_CAL_FILE}", "params": f"data/{PARAMS_FILE}"},
        "pending": w.PENDING_TEXT if result["grades_pending"] else None,
        "grades_import": grades_info,
        "d6_restart_detail": w._r(restart_detail(result, measured)),
        "wording_limitation": {"text": w.WORDING_NOTE, "counts_text": wording_count_text(counts), "counts": counts,
                               "source": w.WORDING_NOTE_SOURCE, "pm_text": w.WORDING_NOTE_PM,
                               "round3_pm_text": w.WORDING_NOTE_PM_ROUND3},
        "analysis": result,
        "c_crosscheck": w._r(cross),
    }


def wp8v2_figures(doc: Mapping) -> dict[str, str]:
    """Figure path (relative to the repository root) -> SVG text (section 4.6, ``analysis.wp8v2.figures``)."""
    notes = (doc["wording_limitation"]["text"] + ".", doc["wording_limitation"]["counts_text"])
    return {f"{FIGURE_DIR}/{name}": svg for name, svg in w.figures(doc["analysis"], notes).items()}


# ---------- table R ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join("---" if c is None or c == "" else str(c) for c in row) + " |" for row in rows]
    return lines


def _f(x, digits: int = 3) -> str:
    return "---" if x is None else f"{x:.{digits}f}"


def _signed(x, digits: int = 3) -> str:
    return "---" if x is None else f"{x:+.{digits}f}"


def _pending_or(value: Mapping, text) -> str:
    return f"pending ({value['pending']})" if isinstance(value, Mapping) and "pending" in value else text(value)


def _gap(g: Mapping) -> str:
    if "pending" in g:
        return f"pending ({g['pending']})"
    kind = g["kind"]
    if kind == "interval":
        return f"({g['lower_s']:+.3f}, {g['upper_s']:+.3f}] s (set {g['set_s']:+.3f})"
    if kind == "greater_than":
        return f"> {g['lower_s']:+.3f} s (set {g['set_s']:+.3f})"
    if kind == "at_most":
        return f"<= {g['upper_s']:+.3f} s (set {g['set_s']:+.3f})"
    return "undetermined"


def _boundary(b: Mapping) -> str:
    if "pending" in b:
        return f"pending ({b['pending']})"
    flags = "; ".join(b.get("flag_text") or [])
    return b["text"] + (f" [{flags}]" if flags else "")


def _seg(d: Mapping) -> str:
    return f"{d['before']} / {d['within']} / {d['after']}"


def _ids(items: Sequence) -> str:
    ids = [x if isinstance(x, str) else x["run_id"] for x in items]
    return ", ".join(f"`{i}`" for i in ids) if ids else "none"


def _set_split(per_run: Sequence[Mapping]) -> str:
    """'166 sweep + 4 gate': the D6 per-run list by sweep and gate runs."""
    gate = sum(1 for r in per_run if r["set"] == w.GATE)
    return f"{len(per_run) - gate} sweep + {gate} gate"


def _split(f: Mapping) -> str:
    """D7's split of the main count (and the same-frame runs counted apart)."""
    sp = f["ray_miss_split"]
    return (f"{sp['no_hit']['n']} with no in-corridor hit in the whole episode + {sp['hit_after_contact']['n']} first "
            f"hit after the contact; same frame (同一帧，先后不可分, counted apart) {sp['same_frame']['n']}")


def _class(r: Mapping) -> str:
    """A failure row's D7 class: counted in D7's main count or not."""
    c = r.get("ray_miss_class")
    if c is None:
        return "---"
    counted = c in w.RAY_MISS_COUNTED
    return f"{r['ray_miss_class_text']} ({'counted' if counted else 'apart' if c == 'same_frame' else 'not counted'})"


def _series(a: Mapping) -> list[Mapping]:
    return [s for s in a["series"].values() if s["status"] == "analysed"]


def s1_reason(d: Mapping) -> str:
    """Why eval_v4's S1 and the driver's contact differ for one run, from the import's ``s1_difference`` (the run's
    contacts.jsonl rows and eval_v4's S1 value); every number is read from the data."""
    b, e, v = d["begin"], d["end"], d["eval_v4_s1"]
    if b is None:
        return f"contacts.jsonl has no car-pedestrian begin row; eval_v4 S1 overlap_frames {v['overlap_frames']}"
    text = (f"contacts.jsonl car-pedestrian begin row at t = {b['t']:g} s with impulse {b['impulse']:g} and separation "
            f"{b['separation_m']:.3f} m")
    if e is not None:
        text += f"; end at t = {e['t']:g} s, impulse_total_ns {e['impulse_total_ns']:g}, life {e['life_s']:g} s"
    return (text + f"; eval_v4 S1: {v['impulse_contacts']} contacts with impulse > 0, {v['overlap_frames']} telemetry "
            "overlap frames. eval_v4's S1 needs impulse > 0 or a telemetry overlap; the driver counts any begin row")


def _safe_alt_md(a: Mapping) -> list[str]:
    """R2b (supplementary; DEVIATIONS D9, PM R220 / R223): R217's reading of TTC*_safe (the lower end also counts the
    refinement and seed-added runs, section 4.3 (c)) as a post-hoc sensitivity beside the main reading (R2: coarse only,
    DEVIATIONS D2 item 9).  Both window readings (section 4.2), both versions; per series and reading the lower end,
    the interval and the gap TTC*_safe - TTC_env under both, which of them differ, and the run the sensitivity's lower
    end comes from.  Added after the results were seen; no test; it changes no conclusion of the main text."""
    series = [s for s in _series(a) if s.get("safe_lower_sensitivity")]
    if not series:
        return []
    rows, summary = [], []
    versions = (("safe", "SAFE"), ("safe_or_marginal", "SAFE or MARGINAL"))
    for s in series:
        marks = []
        for reading in w.READINGS:
            for condition, name in versions:
                sens = s["safe_lower_sensitivity"][reading][condition]
                main = s["boundaries"][reading][condition]
                what = [k for k, f in (("interval", sens["interval_differs"]), ("gap", sens["gap_differs"])) if f]
                if what:
                    marks.append(f"{reading} {name}: {' and '.join(what)}")
                b = sens["boundary"]
                diff = (None if main["lower_s"] is None or b["lower_s"] is None
                        else f"{b['lower_s'] - main['lower_s']:+.6f}")
                rows.append([f"{s['friction']} {s['v_cmd']:g}", reading, name, _boundary(main),
                             f"`{main['lower_run']}`" if main["lower_run"] else "---",
                             _gap(s["gaps"][reading][condition]), _boundary(b),
                             f"`{b['lower_run']}`" if b["lower_run"] else "---", _gap(sens["gap"]), diff,
                             ", ".join(what) or "same"])
        summary.append(f"{s['friction']} {s['v_cmd']:g} m/s: " + ("; ".join(marks) if marks else "same"))
    differ = [x.split(":")[0] for x in summary if not x.endswith(": same")]
    out = ["", f"### R2b. TTC*_safe lower end: {w.SAFE_LOWER_SENS_LABEL} (supplementary)", "",
           "DEVIATIONS D9 (PM R220 / R223). Main reading (R2): D2 item 9, TTC*_safe at coarse resolution, its lower end "
           "from coarse runs only. This sensitivity, R217's reading, was added after the results were seen: the lower "
           "end also counts the refinement and seed-added runs (section 4.3 (c)); the upper end and the definition value "
           "are the same. Both window readings (section 4.2) and both versions are computed. Not a test; it changes no "
           "conclusion of the main text.", "",
           f"Series where the two readings differ ({len(differ)} of {len(summary)}: {', '.join(differ) or 'none'}), "
           "with what differs (version, interval, gap):", ""]
    out += [f"- {x}" for x in summary]
    out += ["", "Every series, window reading and version:", ""]
    out += _md(["Series", "Window reading", "Version", "Main: coarse only (D2 item 9)", "Main lower-end run",
                "Main gap - TTC_env", "Sensitivity (R217): with refinement runs", "Sensitivity lower-end run",
                "Sensitivity gap - TTC_env", "Lower end sensitivity - main (s)", "Differs"], rows)
    return out


def _counts(items: Sequence[Mapping], key: str) -> dict:
    return {s: sum(1 for i in items if i[key] == s) for s in w.SEGMENTS}


def _grades_md(doc: Mapping) -> list[str]:
    """R8: the grade counts per set and the lists for PM (section 4.1, DEVIATIONS D2 item 12); nothing decided."""
    a, gi = doc["analysis"], doc["grades_import"]
    s1, ge = a["s1_crosscheck"], a["grade_existing_crosscheck"]
    out = ["", f"### R8. Grades ({gi['source']}) and the lists for PM", "",
           "Grades per set (SAFE / SAFE_MARGINAL / UNSAFE / not_evaluable); the gate and the brake calibration enter "
           "no grade-based output (section 4.1).", ""]
    out += _md(["Set", "SAFE", "SAFE_MARGINAL", "UNSAFE", "not_evaluable"],
               [[k, c["SAFE"], c["SAFE_MARGINAL"], c["UNSAFE"], c[w.NOT_EVALUABLE]] for k, c in gi["counts_by_set"].items()])
    why = gi.get("s1_differences") or {}

    def item(r: Mapping) -> str:
        text = f"`{r['run_id']}` ({r['grade']}; {', '.join(r['failed_rules']) or 'no failed rule'})"
        return text + (f": {s1_reason(why[r['run_id']])}" if r["run_id"] in why else "")
    out += [""]
    out += _md(["List (for PM)", "Runs"], [
        ["eval_v4 not_evaluable or a grade outside the three (section 4.1: no verdict for grade-based outputs)",
         ", ".join(f"`{x['run_id']}` ({x['grade_eval_v4']}: {x['reason']})" for x in gi["not_evaluable"]) or "none"],
        ["Series only partly graded (their grade-based outputs stay pending)",
         ", ".join(f"`{k}`" for k in a["partly_graded_series"] + a["not_graded_series"]) or "none"],
        [f"Driver contact, eval_v4 S1 passes (D2 item 12; {s1['n_compared']} sweep runs compared)",
         ", ".join(item(r) for r in s1["driver_contact_eval_s1_pass"]) or "none"],
        ["No driver contact, eval_v4 S1 fails (D2 item 12)",
         ", ".join(item(r) for r in s1["driver_no_contact_eval_s1_fail"]) or "none"],
        ["grade_existing.py vs eval_v4 (section 4.1)",
         f"{ge['n_compared']} compared, the grade differs in {len(ge['differ'])}"
         + (": " + ", ".join(f"`{x['run_id']}` ({x['grade_eval_v4']} / {x['grade_existing']})" for x in ge["differ"])
            if ge["differ"] else "") + "; rule by rule, by source, in R″2" if ge["available"] else
         "nothing to compare: no grade_existing.py grade exists for these runs in any input"],
    ])
    out += ["", "The contact-based outputs keep the driver's S1; eval_v4's S1 enters only through the grade (D2 item 12).",
            ""]
    return out


def wp8v2_tables_md(doc: Mapping) -> list[str]:
    """Table R (WP8-sweep-v2, rays_only): section 4.7's main-text quantities, 4.3 / 4.4 per series, the references,
    the friction comparison, the D6 stop-gap checks and the cross-checks (counts and lists; no interval, no test)."""
    a, reg, imp = doc["analysis"], doc["registration"], doc["import"]
    c = a["counts"]
    d6 = a["stop_gap_d6"]
    rep = d6["replication"]
    out = ["", "## R. WP8-sweep-v2: speed x appearance time with the ray-only controller (rays_only)", "",
           f"WP8-sweep-v2.md (sha256 {reg['registration_sha256']}) section 4 with WP8-sweep-v2-DEVIATIONS D1-"
           f"{reg['deviations_through']} (prefix sha256 {reg['deviations_sha256']}). Lane C's export "
           f"(sha256 {reg['export_sha256']}, tool {reg['tool_head'][:8]}) imported into `{imp['dirs']['rays_only']}` (sweep and gate) "
           f"and `{imp['dirs']['declared_path']}` (brake calibration, declared_path latch; section 4.8: separate "
           f"directories), {imp['bytes']} bytes. Runs: coarse {c['coarse']}, refinement {c['refine']}, out-of-window references "
           f"{c['reference']}, brake calibration {c['brake_cal']}, gate {c['gate']} (the gate only gives its five "
           f"checks); harness failures {len(a['harness_failures'])}. Controller rays_only; the frozen declared_path "
           "part is table M and is not merged here. Description only: no interval estimate, no test. " + (
               "Every grade-based output (TTC*_safe in both versions, their gaps, UNSAFE lists, grade colours) is "
               f"pending {doc['pending']}" if doc["pending"] else
               f"Grades: {doc['grades_import']['source']} (`{doc['grades_import']['files']['rays_only']}`, sha256 "
               f"{doc['grades_import']['sha256']['rays_only']}); TTC*_safe in both versions, their gaps, the UNSAFE "
               "lists and the grade colours follow section 4 as written")
           + "; contact (S1, the driver's contacts.jsonl begin rows) is reported and decides every contact-based "
           "output.", "",
           "Table notes (all of R): TTC_0 is pedestrian_start.d / v_cmd (4.9 (i)); the car's speed at the start is "
           "up to about 1.65 % below v_cmd, so TTC_0 by v_cmd reads up to about 0.066 s early. The latch-to-"
           "deceleration delay and C's brake_front_gap_m use the section 4.1 onset (0.1 m/s below the latch speed), "
           "about 0.016 s late (DEVIATIONS D6). The stop gap is A's, at 0.1 m/s (DEVIATIONS D6, V_STOP), with C's "
           f"0.05 m/s value alongside; the 0.05 m/s replication of C's values is "
           f"{'clean' if rep['clean'] else 'NOT clean (the 0.1 m/s values are held)'} ({rep['n_compared']} values, "
           f"max abs. difference {rep['max_abs_diff_m']:g} m, {len(rep['null_mismatch'])} null mismatches). Contact "
           "times have one-frame (0.02 s) resolution (4.9 (vii)). Wording: " + doc["wording_limitation"]["text"]
           + f" ({doc['wording_limitation']['source']}). " + doc["wording_limitation"]["counts_text"], ""]

    cal = a["calibration"]
    out += ["### R1. Brake calibration (section 4.3)", "",
            "Wet and mud (section 1.4, targets assumed; tyre scales wet 0.484, mud 0.27, DEVIATIONS D5): median of the "
            "valid runs within target +-0.3 m/s2.", ""]
    out += _md(["Series", "Valid / runs", "a_max per run (m/s2)", "Median", "Median - target", "t_lat (s)", "Status"],
               [[f"{s['friction']} {s['v_cmd']:g}", f"{s['n_valid']}/{s['n_runs']}",
                 " / ".join(f"{x:.3f}" for x in s["a_max_values_m_s2"]), _f(s["a_max_m_s2"]),
                 _signed(s["median_minus_target_m_s2"]), f"{s['t_lat_s']:.3f} ({s['t_lat_label_text']})",
                 s["text"] or "passed"] for s in cal["wet_mud"].values()])
    out += ["", f"Dry: {cal['dry']['source']}; {cal['dry']['rule']}.", ""]
    out += _md(["v (m/s)", "a_max (m/s2)", "Label", "From", "- 6.1 / - 6.2", "t_lat (s)"],
               [[s["v_cmd"], _f(s["a_max_m_s2"]), s["a_max_label_text"],
                 "---" if not s["a_max_from"] else " and ".join(f"{x:g}" for x in s["a_max_from"]),
                 " / ".join(f"{x:+.3f}" for x in s["minus_nominal_m_s2"]),
                 f"{s['t_lat_s']:.3f} ({s['t_lat_label_text']})"] for s in cal["dry"]["speeds"].values()])

    out += ["", "### R2. Main-text quantities (section 4.7), primary reading (each run's measured window)", "",
            "Per friction and speed: TTC*_contact (from this level up no run inside the window had a contact, coarse, refinement and seed-added runs; "
            "interval (lower, upper] of measured TTC_0), the two TTC*_safe versions, the failure gaps, the lines.", ""]
    rows = []
    for s in _series(a):
        b, g = s["boundaries"]["primary"], s["gaps"]["primary"]
        rows.append([s["friction"], f"{s['v_cmd']:g}", _boundary(b["contact"]), _boundary(b["safe"]),
                     _boundary(b["safe_or_marginal"]), _gap(g["contact"]), _gap(g["safe"]),
                     _gap(g["safe_or_marginal"]), _f(s["lines"]["ttc_phys_s"]), _f(s["lines"]["ttc_env_s"])])
    out += _md(["Friction", "v", "TTC*_contact", "TTC*_safe (SAFE)", "TTC*_safe (SAFE or MARGINAL)",
                "Gap contact - TTC_phys", "Gap safe - TTC_env", "Gap safe-or-marginal - TTC_env", "TTC_phys",
                "TTC_env"], rows)
    fg, fr = a["failures"]["grid"], a["failures"]["reference"]
    no_contact = [r for r in fg["controller_failures"] if not r["contact"]]  # the UNSAFE part (contact false)
    out += ["", "Controller failures (section 4.4; grid runs, coarse and refinement; per segment before / within / "
            "after, primary and nominal reading):", ""]
    out += _md(["List", "Runs", "Primary", "Nominal"], [
        ["Contact or UNSAFE with measured TTC_0 >= TTC_phys", len(fg["controller_failures"]),
         _seg(fg["controller_failures_counts"]["primary"]), _seg(fg["controller_failures_counts"]["nominal"])],
        ["Contact with TTC_0 < TTC_phys (physically unavoidable)", len(fg["physically_unavoidable"]),
         _seg(fg["physically_unavoidable_counts"]["primary"]), _seg(fg["physically_unavoidable_counts"]["nominal"])],
        ["UNSAFE without contact (included in the first row)",
         _pending_or(fg["unsafe_part"], lambda _: str(sum(1 for r in fg["controller_failures"] if not r["contact"]))),
         _pending_or(fg["unsafe_part"], lambda _: _seg(_counts(no_contact, "segment"))),
         _pending_or(fg["unsafe_part"], lambda _: _seg(_counts(no_contact, "segment_nominal")))],
        ["Contact with no in-corridor ray hit before the first contact (DEVIATIONS D7; main count)",
         f"{fg['ray_miss_contacts']} = {_split(fg)}", "---", "---"],
    ])

    out += _safe_alt_md(a)
    out += ["", "### R3. Per series (section 4.3)", "",
            "Table note: brake_front_gap_m is C's number at the section 4.1 onset, about 0.016 s late (DEVIATIONS D6); "
            "the stop gap is at 0.1 m/s (A, DEVIATIONS D6) with C's 0.05 m/s value alongside (R4; the D6 checks in R6). t_lat and a_max "
            "labels as in R1 (实测 measured, 插值 interpolated, 外推 extrapolated, 配置值 configured). Wet and mud "
            "a_max are assumed values (sections 1.4, 6).", ""]
    rows = []
    for s in _series(a):
        ref, pred = s["refinement"], s["prediction"]
        nom = s["boundaries"]["nominal"]["contact"]
        first = pred["first"]["primary"]["text"] if pred.get("first") else "---"
        second = pred["second"]["primary"]["text"] if pred.get("second") else "---"
        rows.append([
            f"{s['friction']} {s['v_cmd']:g}", f"{s['n']['coarse']} / {s['n']['refine']} / {s['n']['reference']}",
            f"{ref['plan_status_text']}; plan {ref['plan_pair']}; rule {ref['rule_pair']}",
            _boundary(s["boundaries"]["primary"]["contact"]), _boundary(nom),
            "yes" if s["readings_differ"] else "no", f"{first} / {second}", s["levels_measured_outside_primary"],
            f"{_signed(s['ttc0_minus_set_s']['min'])} to {_signed(s['ttc0_minus_set_s']['max'])}",
            f"{_f(s['windows']['primary']['lower']['min'])}-{_f(s['windows']['primary']['lower']['max'])} / "
            f"{_f(s['windows']['primary']['upper']['min'])}-{_f(s['windows']['primary']['upper']['max'])}",
            f"{_f(s['latch_delay_s']['median'])} ({_f(s['latch_delay_s']['min'])}-{_f(s['latch_delay_s']['max'])})",
            f"{s['lines']['t_lat_s']:.3f} {s['lines']['t_lat_label_text']}, {s['lines']['a_max_m_s2']:.3f} "
            f"{s['lines']['a_max_label_text']}"])
    out += _md(["Series", "N coarse / refine / ref", "Refinement", "TTC*_contact (primary)", "TTC*_contact (nominal)",
                "Readings differ", "事先推算 first / second (primary)", "Levels measured outside", "TTC_0 - set (s)",
                "Window lower / upper ends (s)", "Latch delay median (range, s)", "t_lat, a_max"], rows)
    out += ["", "Controller failures, every run (grid; contact or UNSAFE with TTC_0 >= TTC_phys):", ""]
    out += _md(["Run", "Friction", "v", "TTC_0 set / measured", "Segment (critical)", "Grade (failed rules)", "Contact",
                "Rel. speed", "Min dist. (m)",
                "Contact (s)", "t_hit (s)", "Ray hit vs contact (D7)", "t_det,geom (s)", "Latch (s)"],
               [[f"`{r['run_id']}`", r["friction"], r["v_cmd"], f"{r['ttc0_set_s']:g} / {r['ttc0_s']:.3f}",
                 f"{r['segment']}{' (critical)' if r['critical'] else ''}",
                 "pending" if r["grade"] is None else f"{r['grade']} ({', '.join(r['failed_rules']) or 'none'})",
                 "yes" if r["contact"] else "no", _f(r["contact_relative_speed_m_s"], 2),
                 _f(r["min_distance_m"], 2), _f(r["contact_t_s"]), "未命中" if r["t_hit_s"] is None else _f(r["t_hit_s"]),
                 _class(r), "未进入" if r["t_det_geom_s"] is None else _f(r["t_det_geom_s"]), _f(r["latch_t_s"])]
                for r in fg["controller_failures"]])
    out += ["", "Physically unavoidable (grid): " + (", ".join(f"`{r['run_id']}` ({_class(r)})"
                                                         for r in fg["physically_unavoidable"]) or "none") + ".", "",
            f"Contact with no in-corridor ray hit before the first contact (PM R201): {fg['ray_miss_rule']}. "
            f"{fg['ray_miss_contacts']} grid runs = {_split(fg)}; the class of every run is in the column above. "
            f"First hit after the contact: {_ids(fg['ray_miss_split']['hit_after_contact']['runs'])}. Same frame: "
            f"{_ids(fg['ray_miss_split']['same_frame']['runs'])}.", "",
            f"References, same two lists (section 4.5 item 2): controller failures {_ids(fr['controller_failures'])}; "
            f"physically unavoidable {_ids(fr['physically_unavoidable'])}.", ""]
    kc = a["knowledge_check"]
    out += [f"Knowledge check (section 4.4; first_stop_decision or stop_latched before t_hit or before the "
            f"pedestrian's start, before the front passed the far edge; the car 「起步之前没有对行人作出反应」 is the "
            f"expected case): {kc['count']} runs ({_ids(kc['runs'])}); after contact {len(kc['after_contact'])}, "
            f"same frame {kc['after_contact_same_frame']}; start speed below 0.98 v_cmd "
            f"{len(kc['start_speed_below_0_98'])}. latch_cleared in sweep runs: {_ids(a['latch_cleared'])}.", ""]
    mm = a["mismatch"]
    out += [f"Set inside the window, measured outside (section 4.2): primary {_ids(mm['primary']['grid_measured_outside'])}"
            f"; nominal {_ids(mm['nominal']['grid_measured_outside'])}. References measured inside: primary "
            f"{_ids(mm['primary']['reference_measured_inside'])}; nominal "
            f"{_ids(mm['nominal']['reference_measured_inside'])}.", ""]

    out += ["### R4. Out-of-window references (section 4.5 item 2; not in any boundary)", ""]
    out += _md(["Run", "Friction", "v", "Side", "TTC_0 set / measured", "Contact", "t_hit (s)", "Latch (s)",
                "Brake gap (m, C)", "Stop gap 0.1 m/s (m, A)", "Stop gap 0.05 m/s (m, C)"],
               [[f"`{r['run_id']}`", r["friction"], r["v_cmd"], r["side"],
                 f"{r['ttc0_set_s']:g} / {_f(r['ttc0_s'])}", "yes" if r["contact"] else "no",
                 "未命中" if r["t_hit_s"] is None else _f(r["t_hit_s"]), _f(r["latch_t_s"]),
                 _f(r["brake_front_gap_m"]), r["stop_front_gap_held"] or _f(r["stop_front_gap_m"]),
                 _f(r["stop_front_gap_0_05_c_m"])] for r in a["references"]])

    out += ["", "### R5. Friction at the same speed (section 4.5 item 3; 5 and 10 m/s only, no interpolation)", ""]
    rows = []
    for item in a["friction_comparison"]:
        for f in w.FRICTIONS:
            e = item.get(f)
            if not e or e.get("status") != "analysed":
                rows.append([f"{item['v_cmd']:g}", f, (e or {}).get("text") or (e or {}).get("status") or "---"]
                            + ["---"] * 6)
                continue
            rows.append([f"{item['v_cmd']:g}", f, e["ttc_contact"], _pending_or(e["ttc_safe"], str),
                         _gap(e["gap_contact"]), _gap(e["gap_safe"]), _f(e["ttc_phys_s"]), _f(e["ttc_env_s"]),
                         f"{e['a_max_m_s2']:.3f} ({e['a_max_label_text']}{', assumed target' if e['a_max_assumed_target'] else ''})"
                         f", t_lat {e['t_lat_s']:.3f} ({e['t_lat_label_text']})"])
    out += _md(["v", "Friction", "TTC*_contact", "TTC*_safe", "Gap contact", "Gap safe", "TTC_phys", "TTC_env",
                "Calibration"], rows)

    out += ["", "### R6. Stop gap: DEVIATIONS D6 checks (list only; the main reading is 0.1 m/s)", ""]
    out += _md(["Check", "Result"], [
        ["A at 0.05 m/s vs C's stop_front_gap_m (> 1e-6 m listed)",
         f"{rep['n_compared']} compared, {rep['n_both_null']} both null, max abs. difference {rep['max_abs_diff_m']:g} m; "
         f"over 1e-6 m: {_ids(rep['over_tolerance'])}; null on one side: {_ids(rep['null_mismatch'])}; stop row time "
         f"differs: {_ids(rep['stop_time_mismatch'])}"],
        ["Runs with a value at 0.1 / 0.05 m/s", f"{d6['n_with_value']['0.1']} / {d6['n_with_value']['0.05']} of "
                                                f"{d6['n_runs']} ({_set_split(d6['per_run'])}; the per-run lists "
                                                "include the gate runs, which enter no other result, section 4.1)"],
        ["Max abs. (0.1 value - 0.05 value)", f"{d6['max_abs_diff_0_1_minus_0_05_m']:.6f} m"],
        ["Abs. difference > 0.01 m", _ids(d6["over_0_01_m"])],
        ["Value at one threshold, null at the other", _ids(d6["one_null"])],
        ["Car speed back at >= 0.1 m/s after the 0.1 m/s stop row (section 1.2: not expected)",
         "; ".join(f"`{r['run_id']}` (stop {r['stop_t_0_1_s']:.3f} s after the start, max later "
                   f"{r['max_speed_after_m_s']:.3f} m/s)" for r in d6["restarted"]) or "none"],
    ])

    rd = doc["d6_restart_detail"]
    if rd["runs"]:
        out += ["", "D6 restart runs (car speed back at 0.1 m/s or more after the 0.1 m/s stop row), what the car did.",
                "", "Table note: " + rd["note"]["text"] + f" ({rd['note']['source']}.)", "",
                "Columns: (a) moved during the interval with speed >= 0.1 m/s: the largest planar distance of the car "
                "centre (telemetry rows) from the row before the first row at 0.1 m/s or more, up to the last such "
                "row; (b) moved from the stop row to the end of that interval: the largest planar distance from the "
                "0.1 m/s stop row; (c) sideways, the largest distance across the route over (b); forward: the "
                "largest advance along the route over the stop row, to the end of the episode (0 = never ahead of "
                "where it stopped). Torques from actuator_steps.jsonl (per frame the largest value over the frame's "
                "steps), from the stop row to the end of the interval and to the end of the episode.", ""]
        out += _md(["Run", "Stop row (s, episode clock)", "Rows >= 0.1 (s)", "Peak (m/s)",
                    "(a) Moved during the interval with speed >= 0.1 m/s (mm)",
                    "(b) Moved from the stop row to the end of that interval (mm)", "(c) Sideways over (b) (mm)",
                    "Forward to end (mm)", "Motor max, interval / to end (N m)", "Brake min, interval / to end (N m)",
                    "latch_cleared"],
                   [[f"`{x['run_id']}`", _f(x["motion"]["stop_row_t_s"], 2),
                     f"{x['motion']['above']['first_t_s']:.2f}-{x['motion']['above']['last_t_s']:.2f} "
                     f"({x['motion']['above']['rows']} rows)", _f(x["motion"]["above"]["peak_m_s"]),
                     _f(x["motion"]["max_planar_above_mm"], 2), _f(x["motion"]["max_planar_from_stop_mm"], 2),
                     _f(x["motion"]["max_lateral_from_stop_mm"], 2), _f(x["motion"]["max_route_forward_to_end_mm"], 1),
                     f"{x['torque']['interval']['motor_max_abs_nm']:g} / {x['torque']['to_end']['motor_max_abs_nm']:g}",
                     f"{x['torque']['interval']['brake_min_nm']:.1f} / {x['torque']['to_end']['brake_min_nm']:.1f} "
                     f"(limit {x['torque']['brake_limit_nm']:.1f})", "none" if not x["latch_cleared_t_s"] else
                     ", ".join(f"{t:g}" for t in x["latch_cleared_t_s"])] for x in rd["runs"]])
    cc = doc["c_crosscheck"]
    out += ["", "### R7. Lane C's run summary against A's analysis, and the other list-only checks", ""]
    out += _md(["Item", "C", "A", "Same"],
               [[x["item"], json.dumps(x["c"], ensure_ascii=False), json.dumps(x["a"], ensure_ascii=False),
                 "yes" if x["agree"] else "**no**"] for x in cc["items"]])
    xc = a["cross_checks"]
    unused = a["unused_event_types"]["counts"]
    out += ["", f"Disagreements: {len(cc['disagreements'])}" + (
        " (" + "; ".join(x["item"] for x in cc["disagreements"]) + ")" if cc["disagreements"] else "") + ".", ""]
    gate = a["gate"]
    out += _md(["Check", "Listed / result"], [
        ["Gate (section 1.5): checks 1, 3, 5 and 4 where required",
         f"{sum(1 for g in gate if g['check1_ttc0_within_0_10'] and g['check1_not_fired_on_first_step'] and g['check3_nothing_before_start'] and g['check3_start_speed_at_least_0_98'] and g['check4_passed'] and g['check5_no_latch_cleared'])} of {len(gate)} pass; "
         f"check 2 (start x within 0.05 m, recorded, not a failure): pedestrian "
         f"{sum(1 for g in gate if g['check2_ped_x_within_0_05'])} of {len(gate)}, car "
         f"{sum(1 for g in gate if g['check2_car_x_within_0_05'])} of {len(gate)}"],
        ["Not run (C20)", len(a["not_run"])],
        ["Densify statuses (4.9 (vi))", "; ".join(f"{d['friction']} {d['v_cmd']:g} {d['text']}" for d in a["densify_plan"])],
        ["Start frame vs C1 speed frame, >= 1 frame", len(a["start_frames"]["listed"])],
        ["TTC_0 telemetry - event > 0.02 s", len(xc["ttc0_telemetry_minus_event"]["listed"])],
        ["Event body_x / car_x vs row > 0.01 m", f"{len(xc['body_x_event_minus_row']['listed'])} / "
                                                f"{len(xc['car_x_event_minus_row']['listed'])}"],
        ["x_car* vs actual x > 0.05 m", len(xc["x_car_actual_minus_star"]["listed"])],
        ["Driver's nominal window vs A's > 0.15 s", _ids(xc["driver_window_minus_computed"]["listed"])],
        ["Block yaw vs first-row yaw > 0.01 deg (D1)", len(xc["yaw_first_row_minus_block"]["listed"])],
        ["C's yaw check vs A's > 1e-6 deg", f"{len(xc['car_yaw_c_vs_a']['listed'])} of "
                                            f"{xc['car_yaw_c_vs_a']['n_compared']}"],
        ["Tyre scale problems (D5)", len(a["tyre_scale_problems"])],
        ["calibration.json vs A's calibration", len(a["calibration_file_crosscheck"]["listed"])],
        ["Event types no rule reads", "; ".join(f"{k} ({v['runs']} runs)" for k, v in unused.items()) or "none"],
        ["Walking speed not measurable", _ids(a["walk_not_measurable"])],
        ["t_det,geom 未进入 (the capsule never entered the body-local corridor)",
         len(a["t_det_geom_not_entered"])],
        ["grade_existing vs eval_v4; driver S1 vs eval_v4 S1", f"pending {doc['pending']}" if doc["pending"]
         else "R8"],
    ])
    if not doc["pending"]:
        out += _grades_md(doc)
    out += ["", "Figures (section 4.6, deterministic SVG): `" + FIGURE_DIR + "/` strip and detection figures per "
            "series, a boundary figure per friction.", ""]
    return out
