"""Recompute-equality of the analysis (06 §14; 07 §5's "recompute-equality report byte-equal"): ``analyze_stage3()``
regenerates every number from the raw records, and regenerating gives byte-identical output.

For each campaign raw directory, the analysis is regenerated twice, each time in a fresh Python process with a
different ``PYTHONHASHSEED`` (so an output that depends on set or hash order shows), and the two outputs are compared
byte for byte.  What is regenerated is ``analysis_dryrun.dry_run`` with every output kept whole: each record's and each
derived record's recompute-equality, the whole analysis (its output, or its refusal), and every section on its own,
the derived rows included.  A partial campaign (a smoke, the burn-in) is refused by the whole analysis by design, and
its sections still compute.  The report gives each output's sha256 and size, whether they are identical and, if not,
the first JSON path where they differ.

    uv run --frozen python scripts/recompute_equality.py check \\
        --case smoke1=/data/scenelab-evidence/stage3-burnin-smoke-2026-10-23/raw \\
        --case smoke2=/data/.../raw,artifacts/analysis-dryrun-r1/thresholds-smoke2.json \\
        --manifest fixtures/v2/defects/manifest.json --out artifacts/recompute-equality-r1/report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.analysis_dryrun import dry_run  # noqa: E402 (the dry run's sections, kept whole)

HASH_SEEDS = (0, 1)


def emit(raw: Path, manifest: Path, design_size: str, thresholds: Path | None) -> bytes:
    """The regenerated analysis of ``raw``, canonical JSON (sorted keys)."""
    out = dry_run(raw, manifest, design_size, thresholds, summarise=False)
    return (json.dumps(out, indent=1, sort_keys=True, default=str) + "\n").encode("utf-8")


def regenerate(
    raw: Path, manifest: Path, design_size: str, thresholds: Path | None, hash_seed: int
) -> bytes:
    """``emit`` in a fresh process under ``PYTHONHASHSEED=hash_seed``."""
    argv = [
        sys.executable,
        str(Path(__file__).resolve()),
        "emit",
        "--raw",
        str(raw),
        "--manifest",
        str(manifest),
    ]
    argv += ["--design-size", design_size] + (
        ["--threshold-sensitivity", str(thresholds)] if thresholds else []
    )
    env = {**os.environ, "PYTHONHASHSEED": str(hash_seed)}
    return subprocess.run(argv, env=env, capture_output=True, check=True, cwd=REPO).stdout


def first_difference(a: Any, b: Any, path: str = "$") -> str | None:
    """The first JSON path where ``a`` and ``b`` differ, or None."""
    if type(a) is not type(b):
        return path
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                return f"{path}.{k}"
            if (found := first_difference(a[k], b[k], f"{path}.{k}")) is not None:
                return found
        return None
    if isinstance(a, list):
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            if (found := first_difference(x, y, f"{path}[{i}]")) is not None:
                return found
        return None if len(a) == len(b) else f"{path}[{min(len(a), len(b))}]"
    return None if a == b else path


def check_case(
    raw: Path, manifest: Path, design_size: str, thresholds: Path | None
) -> dict[str, Any]:
    outputs = [regenerate(raw, manifest, design_size, thresholds, s) for s in HASH_SEEDS]
    identical = len(set(outputs)) == 1
    doc = json.loads(outputs[0])
    sections = {s["section"]: s["status"] for s in [doc["full_analysis"], *doc["sections"]]}
    return {
        "raw": str(raw),
        "threshold_sensitivity": str(thresholds) if thresholds else None,
        "hash_seeds": list(HASH_SEEDS),
        "sha256": [hashlib.sha256(o).hexdigest() for o in outputs],
        "bytes": [len(o) for o in outputs],
        "identical": identical,
        "first_difference": None
        if identical
        else first_difference(*(json.loads(o) for o in outputs)),
        "records": doc["records"],
        "derived": doc["derived"],
        "record_recompute": doc["recompute_equality"],
        "sections": sections,
    }


def _case(text: str) -> tuple[str, Path, Path | None]:
    name, _, rest = text.partition("=")
    raw, _, thresholds = rest.partition(",")
    if not name or not raw:
        raise argparse.ArgumentTypeError(f"{text!r} is not NAME=RAW[,THRESHOLDS]")
    return name, Path(raw), Path(thresholds) if thresholds else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("emit", help="print one regeneration (the child process)")
    one.add_argument("--raw", type=Path, required=True)
    one.add_argument("--threshold-sensitivity", type=Path)
    many = sub.add_parser("check", help="regenerate each case twice and compare")
    many.add_argument(
        "--case", type=_case, action="append", required=True, help="NAME=RAW[,THRESHOLDS]"
    )
    many.add_argument("--out", type=Path, required=True)
    for p in (one, many):
        p.add_argument("--manifest", type=Path, required=True)
        p.add_argument("--design-size", default="S-full")
    args = parser.parse_args(argv)
    if args.command == "emit":
        sys.stdout.buffer.write(
            emit(args.raw, args.manifest, args.design_size, args.threshold_sensitivity)
        )
        return 0
    cases = {
        name: check_case(raw, args.manifest, args.design_size, t) for name, raw, t in args.case
    }
    report = {
        "rule": "each case regenerated twice in fresh processes (PYTHONHASHSEED 0 and 1), compared byte for byte",
        "design_size_assumed": args.design_size,
        "manifest": str(args.manifest),
        "identical": all(c["identical"] for c in cases.values()),
        "cases": cases,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({name: c["identical"] for name, c in cases.items()}))
    return 0 if report["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())
