#!/usr/bin/env python3
"""Generate mutant (scene, goal) pairs from a registered operator file (WP1), offline.

    .venv/bin/python scripts/v4_mutants.py generate --operators FILE --out NEW_DIR [--only OP_ID ...]

Each operator (``isarc27-wp1-operators/v1``) is applied to the reference scene of each of its base tasks in each
of its placements.  ``--out`` must not exist; it receives ``<mutant_id>/{scene.json,goal.json}`` and a
``manifest.json`` (``isarc27-wp1-mutants/v1``) that records which scenelab / verify_v3 produced it.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from scenelab.isarc27_v4.mutants import generate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="build the mutants of an operator file")
    gen.add_argument("--operators", type=Path, required=True)
    gen.add_argument("--out", type=Path, required=True)
    gen.add_argument("--only", nargs="+", default=None, metavar="OP_ID")
    args = parser.parse_args(argv)

    manifest = generate(args.operators, args.out, args.only, script=__file__)
    rows = manifest["rows"]
    counts = Counter(row["status"] for row in rows)
    rejected = sum(1 for row in rows if row["contract"]["rejected"])
    unchecked = sum(
        1 for row in rows if row["status"] == "generated" and row["contract"]["rejected"] is None
    )
    print(
        f"{len(rows)} mutants: {dict(sorted(counts.items()))}; contract rejected {rejected}, "
        f"pre-check errored {unchecked}"
    )
    for row in rows:
        if row["status"] != "generated":
            print(" ", row["mutant_id"], row["status"], row["reason"])
    print(f"wrote {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
