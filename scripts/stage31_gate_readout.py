#!/usr/bin/env python3
"""The gate-week readout in one command: every cell re-verified from raw bytes, a table by capability, the failures.

A benchmark run directory (the rehearsal, the official run, or the night's reference runs):

    uv run --frozen python scripts/stage31_gate_readout.py --out <run dir> \
        --tasks <revealed>/R1.json --tasks <revealed>/R2.json \
        --write-json <readout.json> --write-md <readout.md>

Bare evidence directories (the RC0 re-count):

    uv run --frozen python scripts/stage31_gate_readout.py \
        --evidence '/data/scenelab-stage31/runs/recount/s31-c*-s*' --write-md <readout.md>

The public task sets (C, D, D-fail, MEV-dev, MEV) are always read; the sealed sets come in with ``--tasks``. The matrix
is taken from the cells (``--matrix auto``): O1/O2 means the official one, R1/R2 the rehearsal. The command writes no
gate record and signs nothing; its outputs are write-once and a second run must produce the same bytes. See
``docs/stage31/gate_readout.md``.

Exit status: 0 when no cell is a defect and no problem is open; 1 otherwise (``--require-complete`` also fails on a
pending cell); 2 when the verifier is lenient and ``--allow-lenient`` is not given.
"""

from __future__ import annotations

import argparse
import glob
import sys
from pathlib import Path

import stage31_gate_readout_lib as gr
from scenelab.paths import repo_root
from scenelab.stage31.matrix import Matrix, official_matrix, rehearsal_matrix


def _write_once(path: Path, text: str) -> None:
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise SystemExit(f"{path} already exists with different bytes (outputs are write-once)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _matrix(choice: str, keys: list[str]) -> Matrix | None:
    if choice == "official":
        return official_matrix()
    if choice == "rehearsal":
        return rehearsal_matrix()
    if choice == "none":
        return None
    return gr.detect_matrix(keys)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--out", type=Path, help="a benchmark run directory (holds ledger.jsonl)")
    source.add_argument(
        "--evidence",
        action="append",
        help="bare evidence directories (job.json + summary.json); a path or a glob, repeatable",
    )
    parser.add_argument(
        "--retained", action="store_true", help="evidence from before the counted rules"
    )
    parser.add_argument("--tasks", type=Path, action="append", default=[], help="a sealed task set")
    parser.add_argument(
        "--matrix", choices=("auto", "official", "rehearsal", "none"), default="auto"
    )
    parser.add_argument("--jobs", type=int, default=2, help="worker processes (each ~0.5 GB)")
    parser.add_argument("--write-json", type=Path, default=None)
    parser.add_argument("--write-md", type=Path, default=None)
    parser.add_argument(
        "--write-draft",
        type=Path,
        default=None,
        help="a draft class and the predicate evidence for each failing cell (Markdown, write-once)",
    )
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument(
        "--stored-from-older-code",
        action="store_true",
        help=(
            "stand-in runs whose stored verdicts come from older code: a difference in metrics alone is reported"
            " as drift, not a defect (a difference in a predicate, outcome or safety field still is one)"
        ),
    )
    parser.add_argument(
        "--allow-lenient",
        action="store_true",
        help="a stand-in run on a lenient verifier; the readout says so and cannot back a gate input",
    )
    args = parser.parse_args(argv)

    try:
        lenient = gr.check_strictness(allow_lenient=args.allow_lenient)
    except gr.ReadoutRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    root = repo_root()
    if args.out is not None:
        loaded = gr.load_run_directory(args.out)
    else:
        found = sorted(
            Path(match)
            for pattern in args.evidence
            for match in glob.glob(pattern)
            if Path(match).is_dir()
        )
        loaded = gr.load_evidence_directories(found, retained=args.retained)

    task_paths = [root / "benchmarks" / "stage31" / f"{name}.json" for name in gr.PUBLIC_TASK_SETS]
    task_paths += list(args.tasks)
    readout = gr.build_readout(
        loaded,
        reverify=gr.RealReverifier(task_paths),
        matrix=_matrix(args.matrix, [c.key for c in loaded.cells]),
        jobs=args.jobs,
        metrics_drift_allowed=args.stored_from_older_code,
    )
    readout["provenance"] = {**gr.provenance(root), "strictness_problems": lenient}

    document = gr.dumps(readout)
    markdown = gr.render_markdown(readout)
    if args.write_json is not None:
        _write_once(args.write_json, document)
    if args.write_md is not None:
        _write_once(args.write_md, markdown)
    if args.write_draft is not None:
        _write_once(args.write_draft, gr.render_draft_classification(readout))
    print(markdown, end="")

    open_problems = bool(readout["problems"]) or readout["totals"]["defect"] > 0
    incomplete = args.require_complete and readout["pending_cells"] > 0
    return 1 if open_problems or incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
