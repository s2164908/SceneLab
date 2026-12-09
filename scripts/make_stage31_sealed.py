#!/usr/bin/env python3
"""Load, validate and hash the firewalled Stage 3.1 rehearsal and official task sets.

Nothing in git determines a sealed task.  The R1/R2/O1/O2 sets and their spares are authored by
a firewalled session and stored outside git (default `/data/scenelab-stage31/sealed`, directory
mode 0700, files mode 0600).  This tool only loads those files, checks the TaskTruthV3 schema and
the one-task-per-capability shape, and writes the prompt-free SHA-256 index.  Console output
contains only hashes, counts and pass/fail.
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path
from typing import Final

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.sealed import (
    SEALED_SETS,
    SealedSet,
    SealedTaskError,
    validate_sealed_directory,
)

DEFAULT_SEALED_DIR: Final = Path("/data/scenelab-stage31/sealed")
INDEX_NAME: Final = "sealed_index.json"


def sealed_filenames(sets: tuple[SealedSet, ...] = SEALED_SETS) -> list[str]:
    return [f"{name}.{suffix}" for name in sets for suffix in ("json", "spare.json")]


def check_permissions(directory: Path) -> None:
    """Refuse a sealed directory that other users can read or that lies inside git."""
    if _is_within(directory, repo_root()):
        raise SealedTaskError("sealed directory must be outside git")
    if stat.S_IMODE(directory.stat().st_mode) != 0o700:
        raise SealedTaskError("sealed directory must have mode 0700")
    for filename in sealed_filenames():
        path = directory / filename
        if not path.is_file():
            raise SealedTaskError("a sealed set or spare is missing")
        if stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise SealedTaskError("sealed files must have mode 0600")


def build_index(directory: Path) -> dict[str, dict[str, str]]:
    """Validate all eight files and return the prompt-free hash index."""
    check_permissions(directory)
    return validate_sealed_directory(directory)


def write_index(directory: Path, *, committed: Path | None = None) -> dict[str, dict[str, str]]:
    """Write the hash index next to the sealed files and, optionally, to a path in git."""
    index = build_index(directory)
    text = json.dumps(index, indent=2, sort_keys=True) + "\n"
    targets = [directory / INDEX_NAME]
    if committed is not None:
        targets.append(committed)
    for target in targets:
        temporary = target.with_name(f".{target.name}.tmp")
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.chmod(temporary, 0o600 if target.parent == directory else 0o644)
        temporary.replace(target)
    return index


def check_index(directory: Path, index_path: Path) -> dict[str, dict[str, str]]:
    """Fail unless the sealed files hash to the recorded index."""
    expected = loads_strict(index_path.read_bytes())
    index = build_index(directory)
    if expected != index:
        raise SealedTaskError("sealed files differ from the recorded index")
    return index


def index_sha256(index: dict[str, dict[str, str]]) -> str:
    return hash_json(index)


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory", type=Path, default=DEFAULT_SEALED_DIR)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write-index", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument(
        "--index",
        type=Path,
        default=None,
        help="with --write-index: also write the index here; with --check: compare against it",
    )
    args = parser.parse_args(argv)
    if _is_within(args.directory, repo_root()):
        print(json.dumps({"ok": False, "error": "--directory must be outside git"}))
        return 2
    try:
        if args.write_index:
            index = write_index(args.directory, committed=args.index)
        elif args.index is not None:
            index = check_index(args.directory, args.index)
        else:
            index = build_index(args.directory)
    except (OSError, ValueError, SealedTaskError) as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}))
        return 1
    print(
        json.dumps(
            {
                "ok": True,
                "index_sha256": index_sha256(index),
                "files": sorted(index),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
