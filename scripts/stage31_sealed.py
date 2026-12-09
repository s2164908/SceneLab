#!/usr/bin/env python3
"""Validate sealed R/O task directories without printing prompts or truth records."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.stage31.sealed import SEALED_SETS, SealedTaskError, validate_sealed_directory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--set", dest="sets", action="append", choices=SEALED_SETS)
    args = parser.parse_args(argv)
    try:
        index = validate_sealed_directory(
            args.directory,
            sets=tuple(args.sets) if args.sets else SEALED_SETS,
        )
    except (OSError, ValueError, SealedTaskError) as exc:
        # The blind surface deliberately reports no path, prompt or truth detail.
        print(json.dumps({"pass": False, "sha256": None, "error": type(exc).__name__}))
        return 1
    print(json.dumps({"pass": True, "sha256": index}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
