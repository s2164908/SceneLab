#!/usr/bin/env python3
"""Re-judge the archived seeded-defect (D-fail, MEV-dev) runs offline and say which layer catches each defect.

Every run directory under ``--runs`` holds the bytes of one Unity episode of a seeded failing candidate.  This
tool needs no Unity: it reads ``job.json`` and ``summary.json`` of each run, judges the job's scene twice (the
contract layer and the production verifier, ``scenelab.stage31.verifier.make_verifier``) and writes one JSON
report.  It writes nothing under the runs directory and refuses to overwrite an existing ``--out``.

    .venv/bin/python scripts/v4_dfail_rejudge.py --out /path/to/new-report.json [--limit N]

A verification with predicate verdicts is a verdict, whatever its ``error`` text or ``outcome_code`` (as in
``v4_run_scene.py``, same rule in ``scenelab.isarc27_v4.verdict``): it passes only when all predicates hold, there
is no safety violation, no error, control passed (or None) and compile fidelity is true, so a launch whose object
was not placed is a failing verdict.  Only a verification with no predicate verdicts at all is "no verdict": its
row is ``verifier_no_verdict`` and counts neither as a verifier failure nor as a pass (a contract-layer rejection
of the same scene still counts as a detection in ``by_defect_class``).  ``verifier.errored`` is true exactly for
the no-verdict rows; the error text of any verdict is kept in ``verifier.error``.

The report records ``scenelab.__file__``, the checkout's HEAD and the ``verify_v3`` tree sha, so the same script
run from another checkout says which verifier judged.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.contracts.errors import SceneLabError
from scenelab.isarc27_v4.provenance import provenance as shared_provenance
from scenelab.isarc27_v4.verdict import VERDICT_RULE, has_no_verdict
from scenelab.paths import repo_root
from scenelab.stage31.contracts import validate_scene_with_grammar
from scenelab.stage31.core import Candidate
from scenelab.stage31.task_sets import load_task_set
from scenelab.stage31.verifier import make_verifier

SCHEMA_VERSION = "isarc27-v4-dfail-rejudge/v1"
SETS = ("D-fail", "MEV-dev")
DEFAULT_RUNS = Path("/data/scenelab-stage31/seeded-r2/runs")
DEFAULT_OUT_DIR = Path("/mnt/cold/scenelab-isarc27/v4/dfail-rejudge")
# Plan section 4 (as in stage31_seeded_baselines.py): MEV never runs before the comparison.
REFUSED_SETS = frozenset({"MEV"})
ERROR_LIMIT = 500
CONTRACT_REJECTIONS = (ValueError, SceneLabError)

# First match wins.  ``match`` is one of equals / startswith / contains / any.
LAYER_RULES: list[dict[str, str]] = [
    {"layer": "compile_fidelity", "match": "equals", "pattern": "compile_fidelity"},
    {"layer": "obligations", "match": "contains", "pattern": "obligation"},
    {"layer": "build_integrity", "match": "equals", "pattern": "built_matches_declared"},
    {"layer": "build_integrity", "match": "startswith", "pattern": "evidence_"},
    {"layer": "build_integrity", "match": "contains", "pattern": "integrity"},
    {"layer": "outcome", "match": "equals", "pattern": "task_expected_outcome"},
    {"layer": "outcome", "match": "equals", "pattern": "derived_outcome_available"},
    {"layer": "task_predicates", "match": "any", "pattern": ""},
]
SAFETY_LAYER = "safety"
# The verifier returned no predicate verdicts at all: no verdict, so neither a detection nor a pass.
STATUS_NO_VERDICT = "verifier_no_verdict"


class MevRefused(SystemExit):
    """Raised when asked to judge an MEV task."""


def mev_task_ids() -> frozenset[str]:
    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "MEV.json", validate_truth=True
    )
    return frozenset(spec.task_id for spec in task_set.tasks)


def refuse_mev(names: Any) -> None:
    refused = REFUSED_SETS.intersection(names) if all(isinstance(n, str) for n in names) else set()
    if refused:
        raise MevRefused(
            f"refusing to touch MEV: {sorted(refused)} never runs before the comparison"
        )


def load_specs(names: Sequence[str]) -> list[Any]:
    refuse_mev(names)
    specs: list[Any] = []
    for name in names:
        task_set = load_task_set(
            repo_root() / "benchmarks" / "stage31" / f"{name}.json", validate_truth=True
        )
        specs.extend(task_set.tasks)
    return specs


def layer_of(predicate: str) -> str:
    for rule in LAYER_RULES:
        kind, pattern = rule["match"], rule["pattern"]
        if (
            kind == "any"
            or (kind == "equals" and predicate == pattern)
            or (kind == "startswith" and predicate.startswith(pattern))
            or (kind == "contains" and pattern in predicate)
        ):
            return rule["layer"]
    raise AssertionError("LAYER_RULES must end with an 'any' rule")


def defect_class(defect: str | None) -> str | None:
    return None if defect is None else defect.split(":", 1)[0]


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:ERROR_LIMIT]}"


def _contract_verdict(job: Mapping[str, Any]) -> dict[str, Any]:
    # Only the types the validators raise to reject a scene count as a rejection: ValueError (the
    # ``_validated`` wrapper) and SceneLabError (SpecInvalidError, CapabilityRejection, GoalObligationError
    # from ``validate_root``).  Anything else (TypeError, KeyError, ContractUnavailable, ImportError ...) is a
    # bug or a broken environment; it propagates to ``judge_one`` and becomes a ``rejudge_error`` row.
    try:
        validate_scene_with_grammar(job["scene"], job["goal"])
    except CONTRACT_REJECTIONS as exc:
        return {"rejected": True, "error": _describe(exc)}
    return {"rejected": False, "error": None}


def _verifier_verdict(
    verifier: Any, spec: Any, job: Mapping[str, Any], directory: Path, summary: Mapping[str, Any]
) -> dict[str, Any]:
    v = verifier(
        task=spec.to_task(),
        candidate=Candidate(candidate_id=job["candidate_id"], scene=job["scene"]),
        purpose=job.get("purpose", "hazard"),
        evidence_dir=directory,
        summary=summary,
        goal=job["goal"],
    )
    failed = sorted(v.failed)
    by_layer: dict[str, list[str]] = {}
    for name in failed:
        by_layer.setdefault(layer_of(name), []).append(name)
    if v.safety_violation is not None:
        by_layer.setdefault(SAFETY_LAYER, []).append(str(v.safety_violation))
    # As the runner: only a verification without predicate verdicts is "no verdict".  Predicates plus an error
    # (whatever the outcome code) is a verdict, and it passes only under the pass rule below.
    no_verdict = has_no_verdict(v)
    passed: bool | None = (
        None
        if no_verdict
        else (
            not failed
            and v.safety_violation is None
            and v.error is None
            and v.control_passed in (True, None)
            and bool(v.compile_fidelity)
        )
    )
    return {
        "passed": passed,
        "no_verdict": no_verdict,
        "outcome_code": v.outcome_code,
        "failed_predicates": failed,
        "failed_by_layer": {layer: by_layer[layer] for layer in sorted(by_layer)},
        "error": v.error,
        "safety_violation": v.safety_violation,
        "compile_fidelity": bool(v.compile_fidelity),
        "errored": no_verdict,
        "n_predicates": len(v.predicates),
    }


def judge_one(spec: Any, runs_dir: Path, verifier: Any) -> dict[str, Any]:
    directory = runs_dir / spec.task_id
    row: dict[str, Any] = {
        "task_id": spec.task_id,
        "set": getattr(spec, "task_kind", None),
        "capability": spec.capability,
        "defect": (spec.failing_candidate or {}).get("defect"),
    }
    row["defect_class"] = defect_class(row["defect"])
    summary_path = directory / "summary.json"
    if not summary_path.is_file():
        row["status"] = "not_run"
        return row
    summary = loads_strict(summary_path.read_bytes())
    if summary.get("exit_code") != 0:
        row["status"] = "infrastructure_or_build_failure"
        row["detail"] = summary.get("error") or summary.get("attention")
        return row
    try:
        job = loads_strict((directory / "job.json").read_bytes())
        row["contract"] = _contract_verdict(job)
        row["verifier"] = _verifier_verdict(verifier, spec, job, directory, summary)
    except Exception as exc:
        for key in ("contract", "verifier"):
            row.pop(key, None)
        row["status"] = "rejudge_error"
        row["detail"] = _describe(exc)
        return row
    if row["verifier"]["no_verdict"]:
        # detected_by names the layers that gave a detecting verdict: only the contract layer can here
        row["detected_by"] = "contract" if row["contract"]["rejected"] else "none"
        row["status"] = STATUS_NO_VERDICT
        return row
    rejected = row["contract"]["rejected"]
    failed = not row["verifier"]["passed"]
    row["detected_by"] = (
        "both"
        if rejected and failed
        else "contract"
        if rejected
        else "verifier"
        if failed
        else "none"
    )
    row["status"] = "fails_as_intended" if row["detected_by"] != "none" else "PASSES_UNEXPECTEDLY"
    return row


def judge_all(
    specs: Sequence[Any], runs_dir: Path, limit: int | None = None
) -> list[dict[str, Any]]:
    chosen = sorted(specs, key=lambda s: s.task_id)
    if limit is not None:
        # "runs" are run directories that hold a summary.json, so a smoke run judges real bytes.
        chosen = [s for s in chosen if (runs_dir / s.task_id / "summary.json").is_file()][:limit]
    verifier = make_verifier()
    return [judge_one(spec, runs_dir, verifier) for spec in chosen]


def count_statuses(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    # Not a status: judged rows without a verifier verdict (the same rows as the ``verifier_no_verdict`` status).
    counts["verifier_errored"] = sum(1 for row in rows if row.get("verifier", {}).get("errored"))
    return counts


def by_defect_class(rows: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        if "contract" not in row:
            continue
        cell = out.setdefault(
            str(row["defect_class"]),
            {
                "n": 0,
                "contract_rejected": 0,
                "verifier_failed": 0,
                "detected_any": 0,
                "passed_unexpectedly": 0,
                "verifier_errored": 0,
                "verifier_no_verdict": 0,
            },
        )
        cell["verifier_errored"] += int(row["verifier"]["errored"])
        rejected = bool(row["contract"]["rejected"])
        cell["n"] += 1  # n = rows with a verdict + rows without one
        cell["contract_rejected"] += int(rejected)
        if row["verifier"]["no_verdict"]:
            # The verifier said nothing: it is neither a verifier failure nor a pass.  The contract layer's
            # rejection is still a detection; an accepted scene is not detected (and not a known pass either).
            cell["verifier_no_verdict"] += 1
            cell["detected_any"] += int(rejected)
            continue
        failed = not row["verifier"]["passed"]
        cell["verifier_failed"] += int(failed)
        cell["detected_any"] += int(rejected or failed)
        cell["passed_unexpectedly"] += int(not (rejected or failed))
    return {key: out[key] for key in sorted(out)}


def provenance() -> dict[str, Any]:
    """Which scenelab (and so which verifier) judges: its file, the checkout HEAD and the verify_v3 tree."""
    return shared_provenance(__file__)


def default_out(source: Mapping[str, Any]) -> Path:
    head = source.get("git_head") or "unknown"
    return DEFAULT_OUT_DIR / f"rejudge-{head[:7]}.json"


def _inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--sets", nargs="+", default=list(SETS))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="judge only the first N tasks (by task id) that have a summary.json (smoke)",
    )
    args = parser.parse_args(argv)

    refuse_mev(args.sets)
    source = provenance()
    runs_dir = args.runs.resolve()
    out = (args.out if args.out is not None else default_out(source)).resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite: --out {out} already exists")
    if _inside(out, runs_dir):
        raise SystemExit(f"refusing to write inside the runs directory: {out}")

    specs = load_specs(args.sets)
    refused = sorted({spec.task_id for spec in specs} & mev_task_ids())
    if refused:
        raise MevRefused(f"refusing MEV task ids (never run before the comparison): {refused}")
    rows = judge_all(specs, runs_dir, args.limit)
    counts = count_statuses(rows)
    report = {
        "schema_version": SCHEMA_VERSION,
        "verdict_rule": VERDICT_RULE,
        "source": {
            **source,
            "runs_dir": str(runs_dir),
            "sets": list(args.sets),
            "limit": args.limit,
        },
        "layer_rules": LAYER_RULES,
        "counts": counts,
        "rows": rows,
        "by_defect_class": by_defect_class(rows),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(counts, sort_keys=True))
    for row in rows:
        verifier = row.get("verifier", {})
        errored = verifier.get("errored")
        has_error = verifier.get("error") is not None
        if row["status"] != "fails_as_intended" or has_error:
            note = row.get("detail") or (verifier["error"] if has_error else "")
            tag = row["status"] + (
                " [verifier errored]" if errored else " [verdict has error]" if has_error else ""
            )
            print(" ", row["task_id"], row["defect"], tag, note)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
