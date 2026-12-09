#!/usr/bin/env python3
"""Derive the K2 hard output caps from measured development model calls.

Reads every ``calls.jsonl`` (``ProviderModelCall``'s record: role, output_tokens, outcome,
usage_known, stop_reason) under the given directories and prints the proposal: per role the
nearest-rank 99.9th percentile of output tokens, rounded up to a multiple of 1024, next to the
starting cap.  A role with a call that stopped at its cap is flagged.  Nothing is written to a
lock; the proposal is reviewed at K2 and then frozen into ``config/models.stage31.lock.json``.

    uv run --frozen python scripts/stage31_derive_output_caps.py artifacts/stage31-compile-smoke-r5 \
        artifacts/stage31-smoke-r2 --out artifacts/stage31-k2/output-caps.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from scenelab.stage31.calibration import OUTPUT_CAP_START, output_cap_proposal


def collect(
    roots: list[Path], model_id: str | None = None
) -> tuple[dict[str, list[int]], dict[str, int], dict[str, int]]:
    samples: dict[str, list[int]] = defaultdict(list)
    truncated: dict[str, int] = defaultdict(int)
    skipped: dict[str, int] = defaultdict(int)
    for root in roots:
        for path in sorted(root.rglob("calls.jsonl")):
            if not (path.parent / "cap-state.json").is_file():
                # only the Stage 3.1 pipeline (HardCapModelCall) writes this next to its call log;
                # the stage 3 campaigns use the same role names with their own caps
                skipped["other_pipeline_logs"] += 1
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:  # a log removed while scanning (a temporary test run)
                skipped["unreadable_logs"] += 1
                continue
            for line in lines:
                if not line.strip():
                    continue
                row = json.loads(line)
                role = str(row.get("role") or "")
                if role not in OUTPUT_CAP_START:
                    skipped["other_role_calls"] += 1  # the stage 3 roles have their own caps
                    continue
                if model_id is not None and row.get("model_id") != model_id:
                    skipped["other_model_calls"] += 1
                    continue
                if row.get("outcome") not in {"ok", "refused"} or not row.get("usage_known"):
                    skipped["unusable_calls"] += 1
                    continue
                if int(row["output_tokens"]) <= 0:
                    # a refusal or an empty reply carries no size to fit a cap to
                    skipped["zero_output_calls"] += 1
                    continue
                samples[role].append(int(row["output_tokens"]))
                if row.get("stop_reason") in {"max_tokens", "length"}:
                    truncated[role] += 1
    return dict(samples), dict(truncated), dict(skipped)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--model-id",
        default=None,
        help="only calls served by this model (a configuration's caps are fitted to its own model)",
    )
    args = parser.parse_args(argv)
    samples, truncated, skipped = collect(args.roots, args.model_id)
    if not samples:
        print("no usable model calls found", file=sys.stderr)
        return 2
    proposal = output_cap_proposal(samples, truncated_by_role=truncated)
    proposal["inputs"] = {"roots": [str(root) for root in args.roots], **skipped}
    text = json.dumps(proposal, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
