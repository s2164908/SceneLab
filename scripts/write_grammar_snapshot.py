#!/usr/bin/env python3
"""Write or check ``config/grammar_v1.snapshot.json``, the K0 baseline the grammar may only widen from.

``--check`` fails when the current grammar accepts less than the snapshot did.  ``--write`` re-snapshots
the current grammar (after a widening) and refuses to write when it would record a narrowing.
``--freeze`` marks the snapshot ``frozen_k0``; from then on ``--accept-narrowing`` is refused for good.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.common import hash_json
from scenelab.contracts.v3 import grammar
from scenelab.paths import repo_root

PATH = Path("config") / "grammar_v1.snapshot.json"
FROZEN = "frozen_k0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument(
        "--accept-narrowing",
        action="store_true",
        help="with --write: record a narrowing (allowed only before the K0 freeze, by a manager decision)",
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="with --write: mark the snapshot frozen_k0 (one way: --accept-narrowing is refused afterwards)",
    )
    parser.add_argument("--path", type=Path, default=None, help="snapshot file (tests)")
    args = parser.parse_args(argv)
    path = args.path or repo_root() / PATH
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if args.accept_narrowing and (existing or {}).get("status") == FROZEN:
        print(
            "the grammar snapshot is frozen_k0: a narrowing can no longer be accepted",
            file=sys.stderr,
        )
        return 1
    if args.freeze and not args.write:
        print("--freeze needs --write", file=sys.stderr)
        return 1
    if existing is not None:
        if existing.get("tables_sha256") != hash_json(existing.get("tables")):
            print("snapshot hash does not match its tables", file=sys.stderr)
            return 1
        problems = grammar.narrowed_against(existing["tables"])
        if problems and args.write and args.accept_narrowing:
            print("accepting a narrowing (pre-K0):\n" + "\n".join(problems))
            problems = []
        if problems:
            print("the grammar has narrowed since the snapshot:\n" + "\n".join(problems))
            return 1
    if args.check:
        print("current" if existing is not None else "no snapshot")
        return 0 if existing is not None else 1
    tables = grammar.snapshot()
    document = {
        "schema_version": "scenelab.grammar-snapshot/v1",
        "status": FROZEN if args.freeze else (existing or {}).get("status", "k0_freeze_candidate"),
        "note": "The K0 grammar tables. The grammar may only widen: "
        "tests/contracts_v3/test_grammar_freeze.py fails on any narrowing.",
        "tables": tables,
        "tables_sha256": hash_json(tables),
    }
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(document["tables_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
