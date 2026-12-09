#!/usr/bin/env python3
"""Recompute the Stage 3.1 adversarial closure from retained evidence and write the report.

Gate condition 9 consumes this report; ``verify-stage31`` re-runs the same cases itself, so the
report cannot be written by hand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.verify_v3.closure import run_closure


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    report = run_closure()
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        args.write.write_text(text, encoding="utf-8")
    print(f"closed {len(report['closed'])}/{len(report['required_cases'])}; pending:")
    for case in report["pending"]:
        print("  ", case)
    print("failures:", len(report["failures"]))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
