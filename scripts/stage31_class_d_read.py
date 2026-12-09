#!/usr/bin/env python3
"""Read the DEC-82 class-D bundles: per box the true impulse (m x its own change of momentum), what the logger read for
the part it hit, and whether the part's threshold caught it. Pass criterion: docs/stage31/contact_detection_plan.md.

    stage31_class_d_read.py artifacts/stage31-class-d-r1 [--out report.json]

Per box (plan.json of its bundle): J_true = m |v_final - v_launch| (horizontal, from telemetry/actors.csv; the launch
velocity is the plan's), the logger total of the pair box-part (rows with actor_a == the box, `end` and the closing
`persist` rows; one side of the pair, the reader's convention), the largest per-step peak of that pair, and
detected = peak > theta. A box that never touched its part is a miss (reported, not counted).

Per class: ratio = logged total / J_true (median over hits at k >= 1, accept 0.75..1.25); detection rate per level k;
k* = the smallest level with a rate >= 0.9 (pass: k* <= 3); false alarms at k = 0.3 (pass: at most 1 in 10 above theta).
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

# lane E's calibration report (stage31_contact_calibration.py) names a class "family/part->kind"; class D names it
# "family.part". The pad and arm classes have no calibrated entry: the report's family fallback (the floor) applies.
REPORT_KEYS = {
    "jackal.wheel": "jackal/wheel->ground",
    "jackal.chassis": "jackal/chassis->static",
    "humanoid.foot": "humanoid/foot->ground",
    "humanoid.head": "humanoid/head->static",
    "humanoid.pelvis": "humanoid/pelvis->static",
}
RATIO_RANGE = (0.75, 1.25)
DETECTION_RATE = 0.9
KSTAR_MAX = 3.0
FALSE_ALARM_MAX = 0.1


def _box_velocity(actors_csv: Path, body_id: str) -> tuple[float, float] | None:
    last: tuple[float, float] | None = None
    with actors_csv.open() as handle:
        for row in csv.DictReader(handle):
            if row["actor_id"] == body_id and float(row["t"]) >= 0.0:
                last = (float(row["vx"]), float(row["vz"]))
    return last


def read_box(bundle: Path, box: dict[str, Any]) -> dict[str, Any]:
    body_id, part = box["body_id"], box["part"]
    totals: dict[str, float] = defaultdict(float)
    peak_target = 0.0
    lives = 0
    for line in (bundle / "contacts.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row.get("actor_a") != body_id:
            continue
        if row.get("event") not in ("end", "persist"):
            continue
        if row.get("event") == "persist" and not row.get("at_episode_end"):
            continue
        total = float(row.get("impulse_total_ns", 0.0))
        totals[str(row.get("part_b"))] += total
        if row.get("part_b") == part:
            peak_target = max(peak_target, float(row.get("impulse_peak_ns", 0.0)))
            lives += 1
    final = _box_velocity(bundle / "telemetry" / "actors.csv", body_id)
    launch = (box["direction"][0] * box["speed_m_s"], box["direction"][2] * box["speed_m_s"])
    j_true = (
        0.0
        if final is None
        else box["mass_kg"] * ((final[0] - launch[0]) ** 2 + (final[1] - launch[1]) ** 2) ** 0.5
    )
    logged_target = totals.get(part, 0.0)
    return {
        "bundle": bundle.name,
        "body_id": body_id,
        "class": box["class"],
        "part": part,
        "k": box["k"],
        "theta_ns": box["theta_ns"],
        "j_nominal_ns": box["impulse_nominal_ns"],
        "j_true_ns": j_true,
        "logged_total_target_ns": logged_target,
        "logged_total_all_ns": sum(totals.values()),
        "collateral_parts": sorted(p for p in totals if p != part),
        "peak_target_ns": peak_target,
        "lives": lives,
        "hit": lives > 0,
        "ratio": logged_target / j_true if j_true > 0 and lives > 0 else None,
        "detected": peak_target > box["theta_ns"],
    }


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    classes: dict[str, Any] = {}
    for cls in sorted({r["class"] for r in rows}):
        mine = [r for r in rows if r["class"] == cls]
        levels: dict[str, Any] = {}
        for k in sorted({r["k"] for r in mine}):
            at = [r for r in mine if r["k"] == k]
            hits = [r for r in at if r["hit"]]
            levels[f"{k:g}"] = {
                "boxes": len(at),
                "hits": len(hits),
                "misses": len(at) - len(hits),
                "detected": sum(r["detected"] for r in hits),
                "rate": (sum(r["detected"] for r in hits) / len(hits)) if hits else None,
                "median_ratio": statistics.median(r["ratio"] for r in hits if r["ratio"])
                if hits
                else None,
                "median_peak_over_total": statistics.median(
                    r["peak_target_ns"] / r["logged_total_target_ns"]
                    for r in hits
                    if r["logged_total_target_ns"] > 0
                )
                if any(r["logged_total_target_ns"] > 0 for r in hits)
                else None,
                "j_true_over_theta_median": statistics.median(
                    r["j_true_ns"] / r["theta_ns"] for r in hits
                )
                if hits
                else None,
            }
        ratios = [r["ratio"] for r in mine if r["hit"] and r["k"] >= 1 and r["ratio"]]
        median_ratio = statistics.median(ratios) if ratios else None
        kstar = next(
            (
                float(k)
                for k, v in levels.items()
                if v["rate"] is not None and v["rate"] >= DETECTION_RATE
            ),
            None,
        )
        low = levels.get("0.3")
        false_alarm = (low["detected"] / low["hits"]) if low and low["hits"] else None
        classes[cls] = {
            "levels": levels,
            "median_ratio_k_ge_1": median_ratio,
            "ratio_ok": median_ratio is not None
            and RATIO_RANGE[0] <= median_ratio <= RATIO_RANGE[1],
            "k_star": kstar,
            "detection_ok": kstar is not None and kstar <= KSTAR_MAX,
            "false_alarm_rate_k0p3": false_alarm,
            "false_alarm_ok": false_alarm is None or false_alarm <= FALSE_ALARM_MAX,
        }
        classes[cls]["pass"] = bool(
            classes[cls]["ratio_ok"]
            and classes[cls]["detection_ok"]
            and classes[cls]["false_alarm_ok"]
        )
    return classes


def thetas_from_report(report_path: Path) -> dict[str, float]:
    """theta (N s per step) per class-D class from a calibration report (RC1 reads the thresholds by script)."""
    report = json.loads(report_path.read_text())
    fallback = float(report["family_fallback_theta_ns"])
    classes = report["classes"]
    result: dict[str, float] = {}
    for cls in (
        "jackal.wheel",
        "jackal.chassis",
        "jackal.arm",
        "jackal.pad",
        "humanoid.foot",
        "humanoid.head",
        "humanoid.pelvis",
    ):
        entry = classes.get(REPORT_KEYS.get(cls, ""))
        result[cls] = float(entry["theta_P_ns"]) if entry and "theta_P_ns" in entry else fallback
    return result


def apply_thetas(rows: list[dict[str, Any]], thetas: dict[str, float]) -> None:
    """Judge the same peaks against other thresholds; the level labels stay the planned k, the effective level is
    j_true / theta (reported per level as j_true_over_theta_median)."""
    for row in rows:
        theta = thetas.get(row["class"])
        if theta is None:
            continue
        row["planned_theta_ns"] = row["theta_ns"]
        row["theta_ns"] = theta
        row["detected"] = row["peak_target_ns"] > theta


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--theta-report",
        type=Path,
        default=None,
        help="a calibration report (artifacts/stage31-contact-calib-<run>-report.json): judge the peaks against its thetas",
    )
    args = parser.parse_args()
    rows: list[dict[str, Any]] = []
    for bundle in sorted(args.directory.glob("*-s*-l*")):
        plan_path = bundle / "plan.json"
        if not plan_path.is_file() or not (bundle / "contacts.jsonl").is_file():
            continue
        for box in json.loads(plan_path.read_text())["boxes"]:
            rows.append(read_box(bundle, box))
    thetas = None
    if args.theta_report:
        thetas = thetas_from_report(args.theta_report)
        apply_thetas(rows, thetas)
    report = {
        "directory": str(args.directory),
        "theta_report": str(args.theta_report) if args.theta_report else None,
        "thetas_ns": thetas,
        "boxes": rows,
        "classes": summarise(rows),
    }
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.write_text(text)
    for cls, result in report["classes"].items():
        print(
            f"{cls:18s} pass={result['pass']} ratio={result['median_ratio_k_ge_1']} "
            f"k*={result['k_star']} false_alarm={result['false_alarm_rate_k0p3']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
