#!/usr/bin/env python3
"""Unintended-contact calibration, analysis half (docs/stage31/contact_calibration.md, DEC-82).

    python3 scripts/stage31_contact_calibration.py BUNDLE_DIR [BUNDLE_DIR ...] [--write report.json]

Reads the contact-life rows (`end` rows and the closing `persist` rows, per-step normal impulses)
of the calibration bundles and, per contact class (actor family, part group, kind of the other body),
computes the noise ceiling N_P (the largest per-step peak over class A and B rows), the threshold

    theta_P = max(ceil_2sf(2 * N_P), 0.4 kg * g * dt = 0.01962 N s), the floor unrounded

and reports N_T (the largest total per second, report only).  Row membership:

* A: a resting contact of an allowed kind (wheel or foot on the ground);
* B: any other contact whose realised separation (`separation_m` on the row) is at least
  TOUCH_SEPARATION_M (0.1 mm): a pair inside the 0.01 m contact offset that does not touch;
* touch: separation below 0.1 mm (a loaded contact, such as a tilting head pinned by the plate, or a
  pelvis resting on furniture: calib r1 read a pelvis on a shelf at 1e-6 m with 2.9 N s per step for
  30 s, which a "> 0" rule had binned as near-touch noise): listed and excluded from the noise
  ceiling, because it is a contact, not noise.

Classes without a calibration row are listed as unmeasured; their threshold is the strictest of the
actor family.  Class D (pushes) is not in these bundles: the detection statement says so.
Nothing here reads a counted run.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from scenelab.verify_v3.contact_classes import (
    ceil_2sf,
    classify,
    contact_facts,
    floor_ns,
    life_rows,
)
from scenelab.verify_v3.contacts import ContactError, ContactStream

FLOOR_NS = floor_ns()  # m_light g dt, 0.0196 N s (the lock)
FACTOR = 2.0
SCHEMA = "stage31-contact-calibration/v1"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _bundle_facts(bundle: Path) -> tuple[dict[str, str], dict[str, str]]:
    """(actor id -> family, body id -> ground / static / object) from the job and the build manifest."""
    job = _load(bundle / "job.json") if (bundle / "job.json").is_file() else {}
    manifest = (
        _load(bundle / "build_manifest.json") if (bundle / "build_manifest.json").is_file() else {}
    )
    return contact_facts(job.get("scene"), manifest)


def analyse(bundles: list[Path]) -> dict[str, Any]:
    classes: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"A": [], "B": [], "touch": [], "total_per_s": []}
    )
    unreadable: list[str] = []
    for bundle in bundles:
        families, other = _bundle_facts(bundle)
        try:
            stream = ContactStream.parse(bundle / "contacts.jsonl")
        except ContactError as error:
            unreadable.append(f"{bundle.name}: {error}")
            continue
        for contact in life_rows(stream):
            label, membership = classify(contact, families, other)
            peak = contact.impulse_peak_ns or 0.0
            record = {
                "bundle": bundle.name,
                "pair": f"{contact.actor_a}.{contact.part_a}|{contact.actor_b}.{contact.part_b}",
                "peak_ns": peak,
                "separation_m": contact.separation_m,
                "life_s": contact.life_s,
            }
            classes[label][membership].append(record)
            if membership in {"A", "B"} and contact.impulse_total_ns and contact.life_s:
                classes[label]["total_per_s"].append(contact.impulse_total_ns / contact.life_s)
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "floor_ns": FLOOR_NS,
        "factor": FACTOR,
        "classes": {},
    }
    for label in sorted(classes):
        data = classes[label]
        noise = max((r["peak_ns"] for r in (*data["A"], *data["B"])), default=None)
        entry: dict[str, Any] = {
            "rows_A": len(data["A"]),
            "rows_B": len(data["B"]),
            "touch_rows_excluded": len(data["touch"]),
            "touch_peak_max_ns": max((r["peak_ns"] for r in data["touch"]), default=None),
            "N_P_ns": noise,
            "N_T_per_s_max": max(data["total_per_s"], default=None),
            "set_by_noise": noise is not None and FACTOR * noise > FLOOR_NS,
        }
        entry["theta_P_ns"] = None if noise is None else max(ceil_2sf(FACTOR * noise), FLOOR_NS)
        report["classes"][label] = entry
    thetas = [e["theta_P_ns"] for e in report["classes"].values() if e["theta_P_ns"] is not None]
    report["family_fallback_theta_ns"] = min(thetas) if thetas else None
    report["unreadable_bundles"] = unreadable
    report["detection"] = "not measured: no class D bundles"
    return report


def lock_table(report: dict[str, Any], *, minimum_rows: int = 20) -> dict[str, Any]:
    """The RC1 data for ``THRESHOLDS["unintended_contact_class_theta_ns"]`` from a calibration report.

    One entry per measured class (a class with no A or B row has no threshold and stays out: the verifier
    then falls back to the family's strictest, else the floor).  DEC-82 6.6: a class whose threshold is set
    by noise needs n = 20, so one with fewer than ``minimum_rows`` rows is listed in ``problems``.
    """
    table: dict[str, float] = {}
    problems: list[str] = []
    for label, entry in sorted(report["classes"].items()):
        theta = entry["theta_P_ns"]
        if theta is None:
            continue
        table[label] = round(float(theta), 6)
        rows = entry["rows_A"] + entry["rows_B"]
        if entry["set_by_noise"] and rows < minimum_rows:
            problems.append(f"{label}: set by noise with {rows} rows, needs {minimum_rows}")
    return {
        "unintended_contact_class_theta_ns": table,
        "problems": problems,
        "detection": report["detection"],
        "floor_ns": report["floor_ns"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bundles", nargs="+", type=Path)
    parser.add_argument("--write", type=Path, default=None)
    parser.add_argument(
        "--lock-table",
        type=Path,
        default=None,
        help="write the class threshold table for the lock (RC1 data) to this file",
    )
    args = parser.parse_args(argv)
    report = analyse([bundle for bundle in args.bundles if (bundle / "contacts.jsonl").is_file()])
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(text, encoding="utf-8")
    if args.lock_table is not None:
        table = lock_table(report)
        args.lock_table.parent.mkdir(parents=True, exist_ok=True)
        args.lock_table.write_text(
            json.dumps(table, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        for problem in table["problems"]:
            print(f"LOCK TABLE PROBLEM: {problem}", file=sys.stderr)
    print(text)
    for label, entry in report["classes"].items():
        print(
            f"{label}: A {entry['rows_A']} B {entry['rows_B']} touch {entry['touch_rows_excluded']} "
            f"N_P {entry['N_P_ns']} theta_P {entry['theta_P_ns']}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
