"""Run a derived replay-only arm of one run (``runs_v2.derived``) on the Unity worker.

Reads the parent's run record, picks the arm's candidate from it (MA-1shot: MA's round-0 leader), replays it
on the arm's seeds with their EpisodeInputsV2 (fresh launches, each job a fair turn on the worker lock) into
``<candidates>/<candidate>/replays_<arm>/``, and writes the write-once ``derived_<arm>.json`` beside the parent's
record.  No model call.  It prints no outcome (06 §7: per-cell outcomes stay blind until the ledger freeze):
only which candidate ran, how many replays were recorded and where the record is.

    DISPLAY=:2 uv run --frozen python scripts/stage3_derived_replay.py --arm MA-1shot \\
        --record var/stage3-dev/ma-g-apartment-replays-r1/run_record.json \\
        --catalogue fixtures/v2/catalogues/apartment_dev.json

C1-exec-matched also takes the block's MA-static record (``--matched-record``), and runs no job when its selection is
MA's own.  ``--synthetic-executions K`` forces the cut instead, for a dev check only: the record says it has no
matched run and never passes recompute.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.runs_v2.derived import ARMS, derived_path, write_derived
from scenelab.runs_v2.record import load_record
from scenelab.runs_v2.unity_exec import UnityV2Executor, replay_derived


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arm", choices=sorted(ARMS), required=True)
    parser.add_argument("--record", type=Path, required=True, help="the parent's run_record.json")
    parser.add_argument("--catalogue", type=Path, required=True, help="the catalogue the run used")
    parser.add_argument(
        "--candidates",
        type=Path,
        default=None,
        help="the run's candidate directories (default: candidates/ beside the record); each holds its goal.json",
    )
    parser.add_argument("--lane", default="s3-dev", help="the worker-lock lane of the replay jobs")
    parser.add_argument(
        "--matched-record",
        type=Path,
        default=None,
        help="C1-exec-matched: the block's MA-static run_record.json",
    )
    parser.add_argument(
        "--synthetic-executions",
        type=int,
        default=None,
        help="C1-exec-matched dev check only: a forced cut instead of a matched run (never analysed)",
    )
    args = parser.parse_args(argv)

    parent = load_record(args.record)
    out = derived_path(args.record.parent, args.arm)
    if out.exists():
        parser.error(f"{out} exists: a derived record is written once")
    candidates = args.candidates or args.record.parent / "candidates"
    goals = sorted(candidates.glob("*/goal.json"))
    if not goals:
        parser.error(f"no goal.json under {candidates}: the run's GoalSpec is needed")
    goal = GoalSpec.model_validate_json(goals[0].read_bytes())
    catalogue = Catalogue.model_validate_json(args.catalogue.read_bytes())
    execute = UnityV2Executor(goal, catalogue, args.catalogue.resolve(), candidates, lane=args.lane)
    matched = load_record(args.matched_record) if args.matched_record else None
    derived = replay_derived(
        parent, execute, args.arm, matched=matched, synthetic_executions=args.synthetic_executions
    )
    write_derived(out, derived)
    print(
        json.dumps(
            {
                "arm": derived.arm,
                "parent_run_id": str(derived.parent_run_id),
                "candidate_id": str(derived.candidate_id) if derived.candidate_id else None,
                "same_as_parent_selection": derived.same_as_parent_selection,
                "matched_executions": derived.matched_executions,
                "synthetic": derived.matched_executions is not None
                and derived.matched_run_id is None,
                "replays_recorded": sorted(derived.replays),
                "receipts_recorded": sorted(derived.replay_receipts),
                "out": str(out),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
