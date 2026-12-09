"""Check an explicit operator-supplied runtime lock without installing or activating Unity."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scenelab.cli import emit
from scenelab.workers.runtime import load_runtime_lock, verify_runtime


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        lock = load_runtime_lock(args.lock)
    except (OSError, ValueError) as exc:
        print(f"Invalid runtime lock {args.lock}: {exc}", file=sys.stderr)
        return 2
    report = verify_runtime(lock)
    emit(report.model_dump(mode="json"))
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
