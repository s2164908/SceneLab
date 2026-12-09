"""The Prereg-2 package manifest: every item Prereg-2 freezes for Studies 2 and 3, hashed where it exists (06 §8.1).

Walks the frozen items of ``docs/stage3/prereg2_checklist.md`` §1 (lane A's checklist: fourteen rows, numbered as
there), its signatures (§2) and the checks Prereg-2 rests on. For each item it records the files that make it up with
their SHA-256 (line endings normalised), the inputs that do not exist yet (``missing``: the Study 2 task set and its
partitions, the signatures, code still on another branch), and what is pending, with its owner. Nothing missing is
faked: an item is ``ready`` only when every file it names exists and nothing is missing or pending. The operator's
OSF package at G3b (Fri 8 Jan 2027) is this manifest regenerated at the signed Study 2 tag.

``--check`` fails when the tree is not consistent with itself (the L-gate v2 report stale or failing, the Study 2 lock
stale) and, with ``--against`` a manifest written earlier, when any file it hashed has changed or gone since.

    uv run --frozen python scripts/prereg2_package.py --out var/prereg2/manifest.json
    uv run --frozen python scripts/prereg2_package.py --check --against var/prereg2/manifest.json
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.prereg1_package import _files, _verdict  # noqa: E402 (the same hashing as Prereg-1's)

# (item, what, files or globs, inputs that do not exist yet, owner and date when not ready)
Item = tuple[str, str, tuple[str, ...], tuple[str, ...], str | None]
LANE_A: Final = "lane A's analysis branch (ws-g/study23-analysis), not merged"
ITEMS: Final[tuple[Item, ...]] = (
    (
        "1",
        "RoleWriteMap, Hi-obj included: five object owners, one per object (D6)",
        ("src/scenelab/contracts/v2/writemap.py", "src/scenelab/runs_v2/study2.py"),
        (),
        None,
    ),
    (
        "2",
        "Events, orchestrators (SC, Fn, Hi, Hi-obj, Hy, Hy-inv) and the Study 2 build tag",
        (
            "src/scenelab/contracts/v2/diffengine.py",
            "src/scenelab/runs_v2/study2.py",
            "src/scenelab/runs_v2/campaign_runners.py",
            "config/study2.lock.json",
        ),
        ("the signed Study 2 build tag",),
        "E1 with the operator (Fri 8 Jan)",
    ),
    (
        "3",
        "Information rule: every owner reads the route corridor, all light poses and the other objects' boxes",
        (
            "src/scenelab/runs_v2/study2.py",
            "prompts/v2/study2/*.md",
            "docs/stage3/prereg2/prereg2_text.md",
        ),
        ("its statement in the signed Prereg-2 text (draft 1, §7)",),
        "Operator (S2); lane E drafted the text (25 Oct)",
    ),
    (
        "4",
        "Zone partitions Z1-Z3 per base prompt; the write check holds membership to them",
        (
            "src/scenelab/runs_v2/study2.py",
            "docs/stage3/tasks/study2/records_draft.json",
            "docs/stage3/tasks/study2/seeds/*.json",
        ),
        ("the operator's signature on the DRAFT Z1-Z3 partitions (S1)",),
        "Operator (S1); lane E drafted them (DEC-53, 25 Oct)",
    ),
    (
        "5",
        "Base prompts at N in {5, 30} and the instance manifest (task -> base prompt, N, root seed)",
        (
            "src/scenelab/contracts/v2/campaign.py",
            "docs/stage3/tasks/study2/records_draft.json",
            "docs/stage3/tasks/study2/instances_draft.json",
            "docs/stage3/tasks/study2/seeds/*.json",
            "scripts/study2_task_set.py",
        ),
        (
            "the operator's signature on the DRAFT Study 2 task set (3 base prompts x N in {5, 30}, root seeds) (S1)",
            "the GoalSpecs compiled from the base prompts, and their signature",
        ),
        "Operator (S1); lane E drafted the task set (DEC-53, 25 Oct)",
    ),
    (
        "6",
        "Caps: construction 2M input / 640k output tokens per run (D1); 8 calls per root, 4 per child; executions; US$",
        (
            "src/scenelab/runs_v2/study2.py",
            "src/scenelab/runs_v2/caps.py",
            "config/study2.lock.json",
        ),
        (),
        None,
    ),
    (
        "7",
        "Wall rule: max(100 min, the slowest organisation's burn-in p90 x 1.15); burn-in's 4 configurations",
        (
            "src/scenelab/runs_v2/campaign.py",
            "src/scenelab/contracts/v2/campaign.py",
            "src/scenelab/eval_v2/study2.py",
            "docs/stage3/tasks/study2/instances_draft.json",
        ),
        (
            "the operator's signature on the DRAFT burn-in configurations (D10)",
            "the wall from the Study 2 burn-in (Tue 12 Jan)",
        ),
        "E1 (D9 settled: one wall, eval_v2.study2's calls campaign.study2_wall, shown by "
        "tests/eval_v2/test_study2.py::test_the_wall_is_campaign_study2_walls_own, ws-g/study2-wall-single)",
    ),
    (
        "8",
        "Q2 hypotheses and the single primary estimate (Q2-H1, OC1-dynamic Hi vs Hy at N = 30); OC1's rule (D4)",
        (
            "src/scenelab/eval_v2/oc1.py",
            "src/scenelab/eval_v2/study2.py",
            "docs/stage3/prereg2/prereg2_text.md",
        ),
        ("their statement in the signed Prereg-2 text (draft 1, §2 and §5.1)",),
        "Operator (S2); lane E drafted the text (25 Oct)",
    ),
    (
        "9",
        "Study 2's analysis code: Table 2, OC1 to OC5, Q2-H1 to Q2-H5",
        (
            "src/scenelab/eval_v2/study2.py",
            "src/scenelab/eval_v2/run_metrics.py",
            "src/scenelab/eval_v2/oc4.py",
        ),
        (
            "the operator's approval of checklist §3.3's OC4 judgments (settled by the manager 25 Oct)",
        ),
        "E1 (lane A)",
    ),
    (
        "10",
        "The 17 Study 2 role prompts: E2's review and the L-gate v2 scan",
        ("prompts/v2/study2/*.md", "config/study2.lock.json", "reports/lgate_v2.json"),
        ("E2's content review (D8)",),
        "E2",
    ),
    (
        "11",
        "Study 3a: the 40 needs (10 unsatisfiable, certified), arms, outcomes, scoring, the blinded check",
        (
            "docs/stage3/study3/needs_3a.json",
            "src/scenelab/runs_v2/study3a.py",
            "src/scenelab/runs_v2/study3a_run.py",
            "src/scenelab/commands/study3a.py",
            "docs/stage3/rater_instructions/study3a_check.md",
            "src/scenelab/eval_v2/study3.py",
            "config/study3.lock.json",
        ),
        ("the operator's logged search certifying the 10 unsatisfiable needs (D2)",),
        "Operator (D2); E1",
    ),
    (
        "12",
        "Study 3b: the exemplar pools, k = 4, the retrieval code, the canary, the near-duplicate threshold",
        (
            "src/scenelab/templates_v2/*.py",
            "src/scenelab/runs_v2/study3b.py",
            "src/scenelab/runs_v2/study3b_record.py",
            "exemplars/study3b/*.json",
            "config/study3.lock.json",
        ),
        ("the pools rebuilt --strict after the catalogue and constants freeze (D12)",),
        "E1",
    ),
    (
        "13",
        "Model scope: Studies 2 and 3 run Claude Haiku 5.5, and their claims are scoped to it",
        ("config/models.stage3.lock.json", "docs/stage3/dec43_model_scope_amendment.md"),
        ("the operator's decision and its Prereg-2 wording (D13)",),
        "Operator",
    ),
    (
        "14",
        "Item 13's interval for Study 3a's paired differences",
        ("src/scenelab/eval_v2/confirmatory.py",),
        ("item 13's decision (D14)",),
        "E1; operator",
    ),
)
SIGNATURES: Final[tuple[Item, ...]] = (
    (
        "S1",
        "Sign the Study 2 base prompts, partitions and GoalSpecs (P2-a)",
        (),
        ("the operator's signatures",),
        "Operator (before Fri 8 Jan)",
    ),
    ("S2", "Sign Prereg-2", (), ("the operator's signature",), "Operator (Fri 8 Jan)"),
    (
        "S3",
        "OSF registration and anonymised deposit",
        (),
        ("the registration and deposit",),
        "Operator, from this package (Fri 8 Jan)",
    ),
    (
        "S4",
        "Signed Study 2 build tag pushed",
        (),
        ("the signed tag",),
        "E1 with the operator (Fri 8 Jan)",
    ),
)
CHECKS: Final[tuple[Item, ...]] = (
    (
        "L1",
        "L-gate v2 over Study 2's and 3's surfaces",
        ("reports/lgate_v2.json", "config/lgate_v2.json"),
        (),
        None,
    ),
    (
        "L2",
        "Study 3b's pools in the L-gate (the fragment audit's rule)",
        ("config/lgate_v2.json", "src/scenelab/templates_v2/audit.py"),
        ("exemplar_pools set in config/lgate_v2.json at the freeze (D3, D12)",),
        "E1",
    ),
    (
        "L3",
        "The Study 2 lock is what the files give",
        ("config/study2.lock.json", "scripts/study2_lock.py"),
        (),
        None,
    ),
)


def _study2_lock() -> Any:
    spec = importlib.util.spec_from_file_location(
        "study2_lock", REPO / "scripts" / "study2_lock.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def build(root: Path = REPO) -> dict[str, Any]:
    def entry(row: Item) -> dict[str, Any]:
        key, what, patterns, inputs, pending = row
        files, absent = _files(patterns, root)
        out: dict[str, Any] = {"item": key, "what": what, "files": files}
        missing = [*inputs, *(f"{p} ({LANE_A})" if "eval_v2/" in p else p for p in absent)]
        if missing:
            out["missing"] = missing
        if pending is not None:
            out["pending"] = pending
        verdict = _verdict(files, root)
        if verdict is not None:
            out["verdict"] = verdict
        out["ready"] = bool(files) and not missing and pending is None
        return out

    items = [entry(r) for r in ITEMS]
    signatures = [entry(r) for r in SIGNATURES]
    checks = [entry(r) for r in CHECKS]
    for c in checks:
        if c["item"] == "L3":
            problems = _study2_lock().check(root)
            c["verdict"] = "pass" if not problems else "fail"
            if problems:
                c["problems"] = problems
        if "verdict" in c and c["verdict"] != "pass":
            c["ready"] = False
    entries = items + signatures + checks
    return {
        "schema_version": "1.0",
        "checklist": "docs/stage3/prereg2_checklist.md (lane A, ws-g/study23-analysis)",
        "items": items,
        "signatures": signatures,
        "checks": checks,
        "ready": sum(e["ready"] for e in entries),
        "total": len(entries),
    }


def check(manifest: dict[str, Any], against: dict[str, Any] | None, root: Path = REPO) -> list[str]:
    """The tree's own consistency, and drift against a manifest written earlier."""
    from scenelab.eval.lgate_v2 import REPORT_PATH, build_report

    problems: list[str] = []
    report = root / REPORT_PATH
    committed = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
    fresh = build_report(root)
    if committed != fresh:
        problems.append("reports/lgate_v2.json is not a fresh scan (scenelab lgate --v2)")
    if fresh["verdict"] != "pass":
        problems.append(f"L-gate v2: {fresh['verdict']}, {len(fresh['failing_hits'])} failing hits")
    problems += [f"Study 2 lock: {p}" for p in _study2_lock().check(root)]
    if against is not None:
        now = {
            e["item"]: e["files"]
            for e in manifest["items"] + manifest["signatures"] + manifest["checks"]
        }
        for e in against["items"] + against.get("signatures", []) + against["checks"]:
            for rel, sha in e["files"].items():
                current = now.get(e["item"], {}).get(rel)
                if current is None:
                    problems.append(f"item {e['item']}: {rel} is gone")
                elif current != sha:
                    problems.append(f"item {e['item']}: {rel} changed")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out", type=Path, default=None, help="write the manifest here")
    parser.add_argument(
        "--check", action="store_true", help="fail when the tree is inconsistent or has drifted"
    )
    parser.add_argument(
        "--against", type=Path, default=None, help="with --check: a manifest written earlier"
    )
    args = parser.parse_args(argv)
    manifest = build()
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    entries = manifest["items"] + manifest["signatures"] + manifest["checks"]
    summary: dict[str, Any] = {
        "ready": manifest["ready"],
        "total": manifest["total"],
        "not_ready": [e["item"] for e in entries if not e["ready"]],
        "missing": {e["item"]: e["missing"] for e in entries if e.get("missing")},
    }
    if args.check:
        against = json.loads(args.against.read_text(encoding="utf-8")) if args.against else None
        summary["problems"] = check(manifest, against)
        print(json.dumps(summary, indent=1))
        return 1 if summary["problems"] else 0
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
