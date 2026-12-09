"""Resolved findings, offline (lane A, 23 Oct): every logged evolution call replayed through the new filter.

For each evolution call that a committed run's ``io.jsonl`` recorded (and the replay dev run's, in its run worktree), it
reads the parent and kind asked, the live findings shown and the kind replied, then applies the rule of
``ledger.resolved`` (a blocking finding whose gate passes on the parent's report as the cell sees it is resolved for that
parent) and counts what the call would have been shown.  No model, no Unity.  Writes one JSON.

    uv run --frozen python scripts/stage3_stale_findings_offline.py artifacts/stale-findings-r1/results.json
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any
from uuid import UUID

from scenelab.contracts.v2.ledger import LedgerFinding, resolved
from scenelab.runs_v2.record import load_record
from scenelab.runs_v2.visibility import passed_gates, visible_report

EXTRA_RUN = (
    Path.home() / "Dev/projects/SceneLab-runs/lanea-replay/var/stage3-dev/ma-g-apartment-replays-r1"
)


def _docs(row: dict[str, Any]) -> list[Any]:
    docs = []
    for block in row.get("blocks") or []:
        try:
            docs.append(json.loads(block.get("text", "")))
        except (ValueError, AttributeError):
            continue
    return docs


def calls_of(run: Path) -> list[dict[str, Any]]:
    record = load_record(run / "run_record.json")
    reports = {c.candidate_id: c.report for c in record.candidates}
    out = []
    for line in (run / "io.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("role") != "evolution":
            continue
        docs = _docs(row)
        asked = next(
            (d for d in docs if isinstance(d, dict) and "kind" in d and "parent_id" in d), None
        )
        if asked is None:
            continue
        shown = next(
            (d["live_findings"] for d in docs if isinstance(d, dict) and "live_findings" in d), []
        )
        findings = [
            LedgerFinding.model_validate({k: f[k] for k in LedgerFinding.model_fields if k in f})
            for f in shown
        ]
        try:
            reply = json.loads(row.get("output") or "{}")
        except ValueError:
            reply = {}
        report = reports.get(UUID(asked["parent_id"]))
        passing = passed_gates(visible_report(report, record.cell) if report is not None else None)
        kept = [f for f in findings if not resolved(f, passing)]
        out.append(
            {
                "run": run.name,
                "cell": record.cell,
                "seq": row.get("seq"),
                "parent": asked["parent_id"][:8],
                "asked": asked["kind"],
                "replied": reply.get("kind"),
                "kind_mismatch": reply.get("kind") not in (None, asked["kind"]),
                "shown": len(findings),
                "shown_blocking": sum(f.severity == "blocking" for f in findings),
                "resolved": sorted(f.gate for f in findings if f not in kept),
                "after_rule": len(kept),
                "after_rule_blocking": sum(f.severity == "blocking" for f in kept),
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    runs = [
        p.parent
        for p in sorted(Path("artifacts").rglob("io.jsonl"))
        if (p.parent / "run_record.json").is_file()
    ]
    if (EXTRA_RUN / "io.jsonl").is_file():
        runs.append(EXTRA_RUN)
    calls = [c for run in runs for c in calls_of(run)]
    totals: Counter[str] = Counter()
    for c in calls:
        totals["evolution_calls"] += 1
        totals[f"calls:{c['run']}"] += 1
        totals["kind_mismatch"] += c["kind_mismatch"]
        totals["refine_asks"] += c["asked"] == "refine"
        totals["blocking_shown"] += c["shown_blocking"]
        totals["blocking_resolved"] += c["shown_blocking"] - c["after_rule_blocking"]
        refine_clear = (
            c["asked"] == "refine" and c["shown_blocking"] and not c["after_rule_blocking"]
        )
        totals["refine_asks_left_without_a_blocking_finding"] += bool(refine_clear)
        totals["kind_mismatch_left_without_a_blocking_finding"] += bool(
            c["kind_mismatch"] and c["shown_blocking"] and not c["after_rule_blocking"]
        )
    Path(args[0]).parent.mkdir(parents=True, exist_ok=True)
    Path(args[0]).write_text(
        json.dumps({"calls": calls, "totals": dict(totals)}, indent=1, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(dict(totals), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
