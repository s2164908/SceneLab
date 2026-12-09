#!/usr/bin/env python3
"""Check sealed task readiness using only prompt-free filenames, IDs, counts and hashes."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.stage31.sealed import (
    SealedTaskError,
    check_sealed_readiness,
    validate_sealed_directory,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument(
        "--index",
        type=Path,
        default=None,
        help="optional committed prompt-free hash index to compare",
    )
    args = parser.parse_args(argv)
    try:
        report = check_sealed_readiness(args.directory)
        if args.index is not None:
            expected = loads_strict(args.index.read_bytes())
            report["index_matches"] = expected == validate_sealed_directory(args.directory)
    except (OSError, ValueError, SealedTaskError) as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    passed = report.get("passed") is True and report.get("index_matches", True) is True
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
