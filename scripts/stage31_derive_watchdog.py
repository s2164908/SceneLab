#!/usr/bin/env python3
"""Derive the K2 load watchdog and job timeout (p99.9 x 1.5) from measured Unity suite runs.

Reads every ``stage31-unity-suite/v1`` ``summary.json`` under the given directories. Healthy
runs only (the episode test passed in playmode-results.xml, no stopped stage; a bundle that ran more than the episode tests is REFUSED and named, never silently dropped). Job times are the suite wall seconds; load times are the
per-launch ``load_s`` the suite records (0.5 s resolution; earlier summaries lack it). Prints the
proposal and, with ``--policy`` and ``--out-policy``, writes a copy of the infrastructure policy
with the bounds frozen. The committed policy is never edited in place.

    uv run --frozen python scripts/stage31_derive_watchdog.py /data/scenelab-stage31/sdet-probe \
        artifacts --out artifacts/stage31-k2/watchdog.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.stage31.calibration import (
    BUNDLE_DIR_KEY,
    CALIBRATION_SCHEMA,
    CalibrationError,
    freeze_infra_policy_document,
    timeout_bound,
    watchdog_samples,
)

SUITE_SCHEMA = "stage31-unity-suite/v1"


def load_summaries(roots: list[Path]) -> list[dict]:
    found: list[dict] = []
    for root in roots:
        for path in sorted(root.rglob("summary.json")):
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(doc, dict) and doc.get("schema_version") == SUITE_SCHEMA:
                doc[BUNDLE_DIR_KEY] = str(path.parent)
                found.append(doc)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument("--out-policy", type=Path, default=None)
    args = parser.parse_args(argv)
    summaries = load_summaries(args.roots)
    samples = watchdog_samples(summaries)
    for message in samples["refused_bundles"]:  # type: ignore[attr-defined]
        print("REFUSED", message, file=sys.stderr)
    try:
        job = timeout_bound(samples["job_times_s"])  # type: ignore[arg-type]
        load = timeout_bound(samples["load_times_s"])  # type: ignore[arg-type]
    except CalibrationError as exc:
        print(f"cannot derive the bounds yet: {exc}", file=sys.stderr)
        print(
            json.dumps(
                {k: (len(v) if isinstance(v, list) else v) for k, v in samples.items()},
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2
    calibration = {
        "schema": CALIBRATION_SCHEMA,
        "load_watchdog": load.as_dict(),
        "job_timeout": job.as_dict(),
        "inputs": {
            "summaries": len(summaries),
            "unhealthy_runs_skipped": samples["unhealthy_runs_skipped"],
            "unchecked_runs": samples["unchecked_runs"],
            "refused_bundles": samples["refused_bundles"],
            "stages_without_load_s": samples["stages_without_load_s"],
            "load_resolution_s": 0.5,
            "p99_9_is_sample_max": min(load.samples, job.samples) < 1000,
        },
    }
    text = json.dumps(calibration, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    if args.policy and args.out_policy:
        frozen = freeze_infra_policy_document(
            json.loads(args.policy.read_text(encoding="utf-8")),
            calibration,
            evidence=[str(args.out)] if args.out else ["K2 calibration"],
        )
        args.out_policy.write_text(json.dumps(frozen, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
