"""Build the single-agent cells' system prompt from MA's frozen role prompts (S3-B15; 03 §6.2).

03 §6.2: S*'s prompt is "built from MA's frozen role prompts and rubrics", so the cells differ in context
separation, not in what they are told.  This script composes ``prompts/v2/single_agent.md`` from
``prompts/v2/_shared.md`` and every MA role prompt, verbatim, under a heading that names the role it
comes from; the only new text is a short header on the tools and the stop rule, and the shared
preamble's sentence on replying with one JSON object, which a tool-using context replaces with tool calls.
S* and S*-struct use the same prompt; S*-struct's workflow is imposed by the harness, not by the prompt.

    uv run --frozen python scripts/build_single_agent_prompt.py           # write
    uv run --frozen python scripts/build_single_agent_prompt.py --check   # fail if stale

The prompt is a study artifact: it is hashed with the other prompts in Prereg-1, after the leakage review
(no defect or gate constants, no tutorial names), like MA's.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Final

REPO: Final = Path(__file__).resolve().parents[1]
BASE: Final = REPO / "prompts" / "v2"
OUT: Final = BASE / "single_agent.md"
REPLY_SENTENCE: Final = (
    "Reply with one JSON object that matches the schema given at the\nend, and nothing else."
)
# (file, the heading it goes under): MA's roles in the order a round uses them.
SECTIONS: Final = (
    ("planner_motif.md", "Proposing a root: MA's motif-grounded planner"),
    ("planner_constraint.md", "Proposing a root: MA's constraint-decomposition planner"),
    ("planner_coverage.md", "Proposing a root: MA's coverage-expansion planner"),
    ("functional_critic.md", "Reading an executed candidate: MA's functional critic"),
    ("vision_critic.md", "Reading frames: MA's vision critic"),
    ("evolution.md", "Changing a candidate: MA's evolution role"),
    ("ranker.md", "Choosing between candidates: MA's ranker"),
)
# Role prompts in prompts/v2 that are not cell roles: the goal compiler writes the GoalSpec every cell is given (03
# §6.1), before any cell runs, so S* receives its GoalSpec, never its prompt.
NOT_CELL_ROLES: Final = frozenset({"goal_compiler.md"})
HEADER: Final = """\
You are one agent with one context and nine tools. You do every job that MA's separate roles do:
propose roots, read what each executed candidate did, change a candidate through a ScenePatch, and
choose. When the harness asks for a particular job, do that job; otherwise work in whatever order
you judge best. Act only through the tools: `list_candidates`, `validate_patch` (a ScenePatch to a
candidate, or on Track G a whole new root: the scene and no parent; it creates a pending candidate
only if it passes the shared checks), `submit_job` (one execution against the caps),
`read_gate_report`, `read_telemetry_summary`, `view_frames`, `read_mask_stats`, `read_logs` and
`submit_final(candidate_id)`. `submit_final` is accepted only for an executed candidate that passes
every gate visible to you; otherwise the run keeps the best candidate so far when a cap ends it. The
sections below are MA's own role prompts, given to you as guidance for each job; where they ask for a
JSON reply, use the matching tool instead. No tool matches a ranking: when the harness asks you to
rank, reply with the JSON object it names.
"""


def build() -> str:
    shared = (BASE / "_shared.md").read_text(encoding="utf-8")
    if REPLY_SENTENCE not in shared:
        raise SystemExit("prompts/v2/_shared.md no longer ends with the expected reply sentence")
    shared = shared.replace(
        REPLY_SENTENCE, "Act through the tools; never reply with a bare JSON\nobject."
    )
    parts = [HEADER, "## The scene, the rules and what you may change\n\n" + shared.strip() + "\n"]
    for name, heading in SECTIONS:
        parts.append(f"## {heading}\n\n" + (BASE / name).read_text(encoding="utf-8").strip() + "\n")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="fail if the committed prompt is stale"
    )
    args = parser.parse_args(argv)
    text = build()
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print("prompts/v2/single_agent.md is stale: run scripts/build_single_agent_prompt.py")
            return 1
        print("prompts/v2/single_agent.md is current")
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(REPO)} ({len(text.split())} words)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
