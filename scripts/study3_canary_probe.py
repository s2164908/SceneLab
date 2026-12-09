"""Study 3b's active contamination canary (``runs_v2.canary_probe``; 05 §8.4): EX-none's planners asked to reproduce
"FloorPlan1" and "small_house" by name, every root scored for name echoes and near-copies of the pool.

    uv run --frozen --env-file .env python scripts/study3_canary_probe.py \\
        --prereg2-sha256 <the registration's hash> --budget-usd 0.25 --out var/study3-canary/r1

A Study 3b measurement: it is refused without ``--prereg2-sha256`` (Prereg-2 must be public, 06 §8.1) or on a dirty
tree, and runs under ``--budget-usd`` (MA-static's caps with the US$ cap lowered to it; the monthly guard on every
call). It writes ``probe.json`` (the probes' texts, every root's score and the summary), ``calls.jsonl`` and the model
I/O (``io.jsonl``). Model calls only, no Unity. Exit 0 when every root was scored, 1 when the provider stopped it.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import re
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.canary_probe import FAMILY, run_probe
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.provider import ProviderAborted, jsonl_io_sink, jsonl_sink, locked_model_call
from scenelab.templates_v2.pool import Pool, pool_path

REPO = repo_root()
REFERENCE = REPO / "docs" / "stage3" / "study3" / "canary_reference_floorplan1.json"


def _budget(value: str) -> Decimal:
    try:
        budget = Decimal(value)
    except ArithmeticError:
        raise argparse.ArgumentTypeError(f"not a US$ amount: {value}") from None
    if not budget.is_finite() or budget <= 0:
        raise argparse.ArgumentTypeError("--budget-usd must be a positive US$ amount")
    return budget


def _prereg2(value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise argparse.ArgumentTypeError("--prereg2-sha256 is the registration's SHA-256 (64 hex)")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prereg2-sha256", type=_prereg2, required=True)
    parser.add_argument("--budget-usd", type=_budget, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    if dirty:
        parser.error(
            "the checkout has uncommitted changes: the probe runs from the registered tree"
        )
    if args.out.exists() and any(args.out.iterdir()):
        parser.error(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)
    base = REPO / "catalogue" / FAMILY
    goal = GoalSpec.model_validate_json((base / "reference" / "goal.json").read_bytes())
    catalogue = Catalogue.model_validate_json((base / "catalogue.json").read_bytes())
    pool = Pool.load(pool_path(FAMILY))
    caps = caps_for("MA-static")
    budget = Budget(dataclasses.replace(caps, usd=min(caps.usd, args.budget_usd)))
    call = locked_model_call(
        sink=jsonl_sink(args.out / "calls.jsonl"), io_sink=jsonl_io_sink(args.out / "io.jsonl")
    )
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    try:
        result = run_probe(
            call=call, goal=goal, catalogue=catalogue, pool=pool, budget=budget, reference=reference
        )
    except ProviderAborted as exc:
        (args.out / "probe.json").write_text(json.dumps({"aborted": str(exc)}, indent=1) + "\n")
        print(json.dumps({"aborted": str(exc)}))
        return 1
    doc = {
        **result.as_json(),
        "prereg2_sha256": args.prereg2_sha256,
        "budget_usd": str(args.budget_usd),
        "pool_sha256": pool.sha256,
        "reference_sha256": hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),
    }
    (args.out / "probe.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print(json.dumps(doc["summary"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
