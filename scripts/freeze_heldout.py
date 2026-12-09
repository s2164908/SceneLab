"""Freeze the held-out A-F set before any held-out outcome exists (WS4 item 3, plan T19 and S7 O7.1).

    uv run --frozen python scripts/freeze_heldout.py            # write benchmarks/heldout_v1.lock.json
    uv run --frozen python scripts/freeze_heldout.py --check    # exit 1 if the lock and the repository part

The lock pins the ten prompt texts, the 180-run schedule and its preregistered 90-run fallback (order
included), the generation and evaluation seeds, the six conditions and the inputs every run would depend
on: the policy, the model lock, the runtime lock, every prompt template and the frozen visual gate V (its
rubric and calibration hashes, X1). Writing it is not an opt-in to the pilot (DEC-10): the operator's
opt-in is the separate record ``config/pilot_v1.json`` (DEC-24), and ``scenelab benchmark`` executes the
held-out suite only while that record names this lock and ``--check`` passes
(``scenelab.eval.heldout``, which computes the lock).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys

from scenelab.eval.harness import REPO
from scenelab.eval.heldout import HELDOUT_LOCK as LOCK
from scenelab.eval.heldout import lock_bytes, lock_matches

__all__ = ["LOCK", "lock_bytes", "main"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare, do not write")
    args = parser.parse_args(argv)
    shown = str(LOCK.relative_to(REPO))
    if args.check:
        ok = lock_matches(LOCK)
        print(json.dumps({"ok": ok, "lock": shown}))
        return 0 if ok else 1
    current = lock_bytes()
    LOCK.write_bytes(current)
    print(json.dumps({"written": shown, "sha256": hashlib.sha256(current).hexdigest()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
