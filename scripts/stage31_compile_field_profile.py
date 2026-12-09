#!/usr/bin/env python3
"""What the three compile samples of one task disagree on, leaf by leaf, from the recorded replies.

For each run directory (``io.jsonl``) of one task with exactly three compiler replies, parse the
replies and tabulate the values each hazard leaf takes: the path points, the policy gap and the
commanded speed.  It answers "substance, ordering or representation" for a disagreement that the
vote saw as one whole ``hazards`` list.

    uv run --frozen python scripts/stage31_compile_field_profile.py s31-d8-3 \\
        'artifacts/stage31-refusal-d-r*/s31-d8-3' 'artifacts/stage31-d83-repeat-r1/s31-d8-3-*'
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scenelab.models.reply_parse import parse_first_object


def _compiler_objects(directory: Path) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for line in (directory / "io.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("role") == "compiler":
            try:
                objects.append(parse_first_object(row["output"]).obj)
            except ValueError:
                return []
    return objects


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_id")
    parser.add_argument("patterns", nargs="+", help="run directories (globs) holding io.jsonl")
    args = parser.parse_args(argv)
    directories = sorted({Path(p) for pattern in args.patterns for p in glob.glob(pattern)})
    triples = 0
    differences: Counter[str] = Counter()
    values: dict[str, Counter[str]] = defaultdict(Counter)
    for directory in directories:
        if not (directory / "io.jsonl").is_file():
            continue
        objects = _compiler_objects(directory)
        if len(objects) != 3:
            continue
        triples += 1
        paths, gaps = [], []
        for obj in objects:
            hazards = [h for h in obj.get("hazards") or [] if h.get("kind") == "protected_actor"]
            hazard = hazards[0] if hazards else {}
            paths.append(json.dumps([[p.get("x"), p.get("z")] for p in hazard.get("path") or []]))
            gaps.append(hazard.get("policy_gap_m"))
            values["path"][paths[-1]] += 1
            values["policy_gap_m"][str(gaps[-1])] += 1
            values["command.speed_m_s"][str((obj.get("command") or {}).get("speed_m_s"))] += 1
        if len(set(paths)) > 1:
            differences["path differs"] += 1
        if len(set(gaps)) > 1:
            differences["policy_gap_m differs"] += 1
        if len(set(paths)) > 1 or len(set(gaps)) > 1:
            differences["any protected_actor difference"] += 1
        if len(set(paths)) == 3 or len(set(gaps)) == 3:
            differences["three-way split on a leaf"] += 1
    print(f"{args.task_id}: {triples} triples", dict(differences))
    for leaf, counter in values.items():
        print(leaf, dict(counter.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
