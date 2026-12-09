"""An end-to-end dry run of ``analyze_stage3()`` on a real campaign-v2 raw directory (S3-B20's "recompute-equality on
burn-in data", done early; dev data, never reported).

A smoke or burn-in campaign is partial by design: burn-in runs a subset of cells (06 §8.4), so the full analysis refuses
it at the confirmatory contrasts (every started run is in the denominator, 06 §4.1).  This runs the full analysis
first and records how it ends.  It then runs every section on its own, on the records that exist, with the same
inputs ``analyze_stage3()`` gives it, so each section's behaviour on real records shows.  Each section is classed as:

* ``computed``: it returned output;
* ``not run``: it said so, with its reason;
* ``refused``: a ``ValueError`` with its message (missing data, a missing input);
* ``crashed``: any other exception, which is a finding.

``empty`` marks a computed section whose every count is zero, to be read by hand: a silent empty is a finding, while an
empty section that names what it lacks is not.  Recompute-equality is checked on every record and derived record first.

    uv run --frozen python scripts/analysis_dryrun.py --raw RAW --manifest fixtures/v2/defects/manifest.json \\
        --design-size S-full --out artifacts/analysis-dryrun-r1/smoke2.json
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scenelab.eval_v2 import analyze as an
from scenelab.eval_v2 import secondary as sec
from scenelab.eval_v2 import strata as st
from scenelab.eval_v2 import variants as va
from scenelab.eval_v2 import versions as ve
from scenelab.eval_v2.confirmatory import evaluate, positive_control, status_thresholds
from scenelab.runs_v2.campaign import CampaignLedger
from scenelab.runs_v2.derived import load_derived, recompute_derived


def _counts(value: Any) -> list[int]:
    """Every count-like number in an output (n, k, runs, blocks), to spot an all-zero section."""
    out: list[int] = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("n", "k", "runs", "steps", "blocks", "records") and isinstance(v, int):
                out.append(v)
            else:
                out.extend(_counts(v))
    elif isinstance(value, list):
        for v in value:
            out.extend(_counts(v))
    return out


def _summary(value: Any, depth: int = 0) -> Any:
    if isinstance(value, dict):
        if depth >= 2:
            return f"{{{len(value)} keys}}"
        return {k: _summary(v, depth + 1) for k, v in list(value.items())[:12]}
    if isinstance(value, list):
        return f"[{len(value)} items]"
    return value


def section(name: str, fn: Callable[[], Any], summarise: bool = True) -> dict[str, Any]:
    """One section's outcome; ``summarise`` cuts a computed output to two levels (the report), else it is kept whole
    (``recompute_equality.py`` compares it byte for byte)."""
    try:
        value = fn()
    except ValueError as exc:
        return {"section": name, "status": "refused", "reason": str(exc)[:400]}
    except Exception as exc:
        return {
            "section": name,
            "status": "crashed",
            "reason": f"{type(exc).__name__}: {exc}"[:400],
            "where": traceback.format_exc().strip().splitlines()[-3][:300],
        }
    if isinstance(value, dict) and "not_run" in value:
        return {"section": name, "status": "not run", "reason": value["not_run"]}
    counts = _counts(value)
    return {
        "section": name,
        "status": "computed",
        "empty": (bool(counts) and not any(counts)) or value in ({}, [], None),
        "output": _summary(value) if summarise else value,
    }


def dry_run(
    raw: Path,
    manifest: Path,
    design_size: str,
    thresholds: Path | None = None,
    summarise: bool = True,
) -> dict[str, Any]:
    records = an.load_records(raw)
    derived = load_derived(raw)
    versions = ve.load_study_versions(raw)
    ledger = raw / "ledger.jsonl"
    deviations = CampaignLedger.read(ledger).deviations() if ledger.is_file() else []
    lint = {
        k: v["lint_class"]
        for k, v in json.loads(manifest.read_text(encoding="utf-8"))["fixtures"].items()
    }
    threshold_data = json.loads(thresholds.read_text(encoding="utf-8")) if thresholds else None
    check = an.final_check(design_size)
    parents = {r.run_id: r for r in records}
    recompute = {
        f"{r.cell} {r.track} {r.task_id} {str(r.run_id)[:8]}": check(r) or "equal" for r in records
    }
    for d in derived:
        parent = parents.get(d.parent_run_id)
        matched = parents.get(d.matched_run_id) if d.matched_run_id is not None else None
        key = f"derived {d.arm} {d.task_id}"
        recompute[key] = (
            "no parent record"
            if parent is None
            else recompute_derived(d, parent, matched) or "equal"
        )
    flags = {
        "c1_status": "confirmatory",
        "c2_status": "confirmatory",
        "manipulation_check_passed": True,
        "open_family2_on_c2_alone": True,
        "open_family2_on_c1_alone": True,
    }
    full = section(
        "analyze_stage3 (the whole analysis)",
        lambda: an.analyze_stage3(
            records,
            design_size=design_size,
            lint_class=lint,
            derived=derived,
            study_versions=versions,
            deviations=deviations,
            threshold_sensitivity=threshold_data,
            **flags,  # type: ignore[arg-type]
        ),
        summarise,
    )
    by_version = ve.partition(records, versions)
    primary = ve.primary_records(
        by_version,
        ve.v1_exclusions(deviations, ve.block_tasks(records, versions)),
        ve.split_blocks(by_version),
    )
    study1 = [r for r in primary if r.arm is None]
    prevalence = an.prevalence_arm([r for r in primary if r.arm == "prevalence"], None)
    outcomes = an.block_outcomes(study1, lint)
    family = an.block_families(study1)
    result: list[Any] = []

    def confirm() -> Any:
        result.append(
            evaluate(
                outcomes,
                c1_status="confirmatory",
                c2_status="confirmatory",
                manipulation_check_passed=True,
                pcr_positive=None,
                open_family2_on_c2_alone=True,
                open_family2_on_c1_alone=True,
            )
        )
        return {"readings": result[0].readings}

    def needs_result(fn: Callable[[Any], Any]) -> Callable[[], Any]:
        def run() -> Any:
            if not result:
                return {"not_run": "needs the confirmatory result, which was refused"}
            return fn(result[0])

        return run

    sections: list[tuple[str, Callable[[], Any]]] = [
        ("prevalence_arm", lambda: prevalence),
        ("blocks", lambda: {"blocks": len(outcomes.track), "cells": sorted(outcomes.dvc)}),
        ("h_e_estimands", lambda: an.h_e_estimands(study1, prevalence, None)),
        ("confirmatory", confirm),
        ("status_thresholds", lambda: status_thresholds(outcomes)),
        ("pc_r", lambda: positive_control(outcomes, outcome="DVC (no control bands given)")),
        ("track_r_repair", lambda: va.track_r_repair_outcomes(study1, outcomes, None)[1]),
        ("table1", needs_result(lambda res: an.table1(study1, outcomes, res, design_size, None, prevalence))),
        ("null_power", needs_result(lambda res: an.null_power(res, design_size, None) or {"none": "no null at this size"})),
        ("table1 derived rows", lambda: an.derived_rows(study1, derived, outcomes)),
        ("sensitivity c1_execution_matched", lambda: an.c1_execution_matched(outcomes, derived)),
        ("sensitivity cap_bound_exclusion", lambda: an.cap_bound_exclusion(study1, outcomes)),
        ("sensitivity c2_token_matched", lambda: an.token_matched_c2(study1, outcomes)),
        ("sensitivity thresholds", lambda: an.threshold_contrasts(study1, outcomes, threshold_data)),
        ("sensitivity dvc_heldout", lambda: va.heldout_contrasts(study1, outcomes)),
        ("sensitivity dvc_all", lambda: va.dvc_all(study1, outcomes, None)),
        ("secondary h_w", lambda: sec.h_w(outcomes)),
        ("secondary denied_repeats", lambda: sec.denied_repeats(study1)),
        ("secondary t_first", lambda: sec.t_first(study1)),
        ("secondary idr", lambda: sec.idr(study1)),
        ("secondary h_s", lambda: sec.h_s(study1, outcomes, derived)),
        ("secondary h_g", lambda: sec.h_g(study1, outcomes, derived)),
        ("secondary conformance", lambda: sec.conformance(study1)),
        ("secondary h_r", lambda: sec.h_r(study1)),
        ("secondary h_n", lambda: sec.h_n(study1)),
        ("secondary h_c", lambda: sec.h_c(study1, outcomes, None)),
        ("secondary h_k", lambda: sec.h_k(study1, outcomes, None)),
        ("strata", lambda: st.strata(study1, outcomes, family)),
        ("continuous_metrics", lambda: st.continuous(study1)),
        ("run_metrics", lambda: [an.run_metrics(r) for r in study1]),
        ("study_versions", lambda: ve.versions_section(by_version, deviations, lint, (), ve.block_tasks(records, versions))),
    ]  # fmt: skip
    return {
        "raw": str(raw),
        "design_size_assumed": design_size,
        "threshold_sensitivity": str(thresholds) if thresholds else None,
        "records": len(records),
        "derived": len(derived),
        "slots_with_slot_json": len(versions),
        "deviations": len(deviations),
        "recompute_equality": recompute,
        "full_analysis": full,
        "sections": [section(name, fn, summarise) for name, fn in sections],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, required=True, help="a campaign's raw directory")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--design-size", default="S-full")
    parser.add_argument(
        "--threshold-sensitivity",
        type=Path,
        help="scripts/stage3_threshold_sensitivity.py's output for the same records",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    out = dry_run(args.raw, args.manifest, args.design_size, args.threshold_sensitivity)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, default=str) + "\n", encoding="utf-8")
    statuses = [s["status"] + (" (empty)" if s.get("empty") else "") for s in out["sections"]]
    print(
        json.dumps(
            {"out": str(args.out), "full": out["full_analysis"]["status"], "sections": statuses}
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
