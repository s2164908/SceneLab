#!/usr/bin/env python3
"""Pre-check for the night vehicle runs: does an episode receipt carry an APPLIED perturbation?

Seeds without a perturbation are one trial.  A receipt qualifies when it has a ``perturbation`` block (lane C's
``EpisodePerturbationV3`` receipt) with at least one drawn entity and a 64-hex ``profile_sha256`` equal to the
receipt's own ``perturbation_profile_sha256``.  Exit 0 =
qualifies; exit 1 = no, with the reason on stdout (the night unit logs it and skips).

    uv run --frozen python scripts/stage31_perturbation_precheck.py <episode_receipt.json> [...]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def check(receipt: dict) -> str | None:
    """None when the receipt qualifies, else the reason it does not."""
    perturbation = receipt.get("perturbation")
    if not isinstance(perturbation, dict):
        return "the receipt has no perturbation object (the seed applied nothing)"
    entities = perturbation.get("entities")
    if not isinstance(entities, dict) or not entities:
        return "the perturbation object holds no drawn entity"
    digest = perturbation.get("profile_sha256")
    if not isinstance(digest, str) or not HEX64.match(digest):
        return "the perturbation carries no profile_sha256"
    if receipt.get("perturbation_profile_sha256") != digest:
        return "the perturbation's profile hash differs from the receipt's"
    return None


def main(argv: list[str] | None = None) -> int:
    paths = [Path(arg) for arg in (argv if argv is not None else sys.argv[1:])]
    if not paths:
        print("no receipt given")
        return 1
    for path in paths:
        try:
            receipt = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"{path}: cannot read: {exc}")
            return 1
        reason = check(receipt) if isinstance(receipt, dict) else "receipt is not an object"
        if reason is not None:
            print(f"{path}: {reason}")
            return 1
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
