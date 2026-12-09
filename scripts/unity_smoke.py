"""Run T00 against an explicit pinned, licensed GPU worker and owned smoke template."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scenelab.cli import emit
from scenelab.workers.runtime import load_runtime_lock, run_smoke


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--warm-library",
        type=Path,
        default=None,
        help="optional Library snapshot from an earlier run, copied into the disposable workspace",
    )
    args = parser.parse_args(argv)
    try:
        lock = load_runtime_lock(args.lock)
    except (OSError, ValueError) as exc:
        print(f"Invalid runtime lock {args.lock}: {exc}", file=sys.stderr)
        return 2
    report = run_smoke(lock, args.out, warm_library=args.warm_library)
    # JSON-mode dump escapes non-ASCII; a raw model_dump_json can crash on a cp1252 console when a
    # Windows error message carries localized characters.
    emit(report.model_dump(mode="json"))
    return 0 if report.valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
