#!/usr/bin/env python3
"""List the Library-cache mode and hit of every bundle: a hit means the run is not counted.

python3 scripts/stage31_cache_audit.py DIR [DIR ...]

A DIR is a bundle, a folder of bundles, or a folder whose summary.json is the reference runner's\nlist of per-task entries (each entry's `evidence` bundle is audited).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def _entry_bundle(root: Path, entry: object) -> Path | None:
    """A reference-runner entry names its bundle in `evidence`; fall back to the folder beside the list."""
    if not isinstance(entry, dict):
        return None
    evidence = entry.get("evidence")
    if isinstance(evidence, str) and evidence:
        recorded = Path(evidence)
        for candidate in (recorded, root / recorded.name):
            if (candidate / "summary.json").is_file():
                return candidate
        return root / recorded.name
    task, seed = entry.get("task_id"), entry.get("seed")
    if task is not None and seed is not None:
        return root / f"{task}-s{seed}"
    return None


def bundles(root: Path) -> list[Path]:
    """Bundles under a path: one bundle, a folder of bundles, or a runner's list-shaped summary.json."""
    summary = root / "summary.json"
    if summary.is_file():
        try:
            top = json.loads(summary.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return [root]
        if isinstance(top, list):
            found = [_entry_bundle(root, entry) for entry in top]
            return [bundle for bundle in found if bundle is not None]
        return [root]
    return sorted(path.parent for path in root.glob("*/summary.json"))


def audit(roots: list[Path]) -> int:
    hits = 0
    for root in roots:
        for bundle in bundles(root):
            try:
                record = json.loads((bundle / "summary.json").read_text(encoding="utf-8")).get(
                    "library_cache"
                )
            except (OSError, ValueError, AttributeError):
                record = None
            if not isinstance(record, dict) or not isinstance(record.get("hit"), bool):
                status = "NOT RECORDED"
            elif record["hit"]:
                status = "HIT: not counted"
                hits += 1
            else:
                status = f"ok (mode {record.get('mode')}, hit false)"
            print(f"{bundle.name}: {status}")
    return hits


if __name__ == "__main__":
    sys.exit(1 if audit([Path(arg) for arg in sys.argv[1:]]) else 0)
