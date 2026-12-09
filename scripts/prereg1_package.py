"""The Prereg-1 package manifest: every item Prereg-1 freezes, hashed where it exists (S3-B20).

Walks ``docs/stage3/prereg1_checklist.md``'s fourteen frozen items and six leakage checks and records,
for each, the files that make it up with their SHA-256 (line endings normalised), or ``pending`` with its
owner and date when it does not exist yet (a burn-in memo, a rater session, a signature).  Leakage checks
also carry their verdict where a report exists.  Run it any time to see what is left; the operator's
package for OSF at G3 (Fri 11 Dec) is this manifest regenerated at the signed Study 1 tag.

    uv run --frozen python scripts/prereg1_package.py --out var/prereg1/manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[1]

# (item, what, files or globs, owner and date when not ready)
ITEMS: Final[tuple[tuple[str, str, tuple[str, ...], str | None], ...]] = (
    (
        "1",
        "Hypotheses C1 and C2, readings, SESOI, Holm, gatekeeping",
        (
            "src/scenelab/eval_v2/confirmatory.py",
            "docs/stage3/06_evaluation_protocol.md",
        ),
        "Prereg text: E1, operator signs (W6 Thu)",
    ),
    ("2", "C1 status from burn-in and projected power", (), "Burn-in memo: E1 (Thu 10 Dec)"),
    (
        "3",
        "Outcome code: DVC, DVC-heldout, DVC-all, Track R repair (analyze_stage3())",
        (
            "src/scenelab/eval_v2/analyze.py",
            "src/scenelab/eval_v2/confirmatory.py",
            "src/scenelab/eval_v2/stats.py",
            "src/scenelab/eval_v2/run_metrics.py",
            "src/scenelab/runs_v2/record.py",
            "src/scenelab/contracts/v2/episode.py",
        ),
        "recompute-equality on burn-in: E1 (Fri 11 Dec)",
    ),
    (
        "4",
        "Gate registry per family x robot, obligations, visual gate",
        (
            "src/scenelab/verify_v2/registry.py",
            "src/scenelab/verify_v2/obligations.py",
            "src/scenelab/verify_v2/verifier.py",
            "config/visual_gate_v2.json",
        ),
        "capture profiles, OD-13 shadow branch, exposure decision: E1 + E2, operator (G2b)",
    ),
    ("5", "Per-gate acceptance results", (), "Rater session 1 (Thu 10 Dec)"),
    (
        "6",
        "Replay and held-out jitter, in-loop seed policy",
        (
            "src/scenelab/runs_v2/replay.py",
            "src/scenelab/contracts/v2/episode.py",
            "config/heldout_replay_v1.json",
            "src/scenelab/runs_v2/heldout.py",
        ),
        None,
    ),
    (
        "7",
        "Task hashes, lintability labels, held-out classes, block order",
        (
            "fixtures/v2/defects/manifest.json",
            "src/scenelab/verify_v2/defects.py",
        ),
        "Track G prompts and Track R review: RA, RB (S3-B39, Fri 4 Dec); GoalSpec sign-off",
    ),
    (
        "8",
        "Cell configs: caps, stop and selection, Q_det, S* variant and masking",
        (
            "src/scenelab/runs_v2/caps.py",
            "src/scenelab/runs_v2/visibility.py",
            "src/scenelab/runs_v2/scheduler.py",
            "src/scenelab/runs_v2/ma_roles.py",
            "src/scenelab/runs_v2/single_agent.py",
            "src/scenelab/runs_v2/struct_roles.py",
            "src/scenelab/runs_v2/context.py",
            "src/scenelab/runs_v2/btl.py",
            "prompts/v2/*.md",
        ),
        "OD-14 design size: operator (Thu 10 Dec)",
    ),
    ("9", "Stage 3 models lock", ("config/models.stage3.lock.json",), None),
    (
        "10",
        "Study 1 build tag, shared modules, template and catalogue hashes",
        (
            "config/study_shared_modules.lock.json",
            "fixtures/v2/catalogues/*.json",
        ),
        "signed tag and snapshot hashes: E1 + E2 + ops (Fri 11 Dec)",
    ),
    (
        "11",
        "Lint suite and L-sim (offline study O7)",
        (
            "config/lint_suite_v1.lock.json",
            "src/scenelab/eval_v2/lint.py",
            "src/scenelab/eval_v2/lsim.py",
        ),
        None,
    ),
    ("12", "FM and MAST codebook", ("docs/stage3/fm_mast_codebook.md",), None),
    (
        "13",
        "Rater protocol, blinding rule",
        (
            "docs/stage3/agent_raters.md",
            "docs/stage3/rater_instructions/*.md",
        ),
        None,
    ),
    (
        "14",
        "Run handling, deviations, fallbacks, ladders, kill criteria",
        (
            "docs/stage3/06_evaluation_protocol.md",
            "docs/stage3/07_work_plan_timeline_and_risks.md",
        ),
        "Prereg text: E1, operator signs (W6 Thu)",
    ),
)
CHECKS: Final[tuple[tuple[str, str, tuple[str, ...], str | None], ...]] = (
    ("L1", "L-gate v2", ("reports/lgate_v2.json", "config/lgate_v2.json"), None),
    ("L2", "Differential canary", ("reports/canary_v2.json",), "frozen run on the frozen prompts"),
    (
        "L3",
        "Rubric-to-defect-class audit",
        ("docs/stage3/rubric_defect_audit.md",),
        "operator's review",
    ),
    ("L4", "Held-out classes absent", ("src/scenelab/eval/lgate_v2.py",), None),
    ("L5", "Defect-blind Track R GoalSpecs", (), "RB + E2 (S3-B39)"),
    ("L6", "A sees nothing extra", ("tests/runs_v2/test_visibility.py",), None),
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _files(patterns: tuple[str, ...], root: Path) -> tuple[dict[str, str], list[str]]:
    found: dict[str, str] = {}
    missing: list[str] = []
    for pattern in patterns:
        matches = sorted(p for p in root.glob(pattern) if p.is_file())
        if not matches:
            missing.append(pattern)
        for p in matches:
            found[p.relative_to(root).as_posix()] = _sha(p)
    return found, missing


def _verdict(files: dict[str, str], root: Path) -> str | None:
    for rel in files:
        if rel.startswith("reports/") and rel.endswith(".json"):
            body = json.loads((root / rel).read_text(encoding="utf-8"))
            if isinstance(body, dict) and "verdict" in body:
                return str(body["verdict"])
    return None


def build(root: Path = REPO) -> dict[str, Any]:
    def entry(row: tuple[str, str, tuple[str, ...], str | None]) -> dict[str, Any]:
        key, what, patterns, pending = row
        files, missing = _files(patterns, root)
        out: dict[str, Any] = {"item": key, "what": what, "files": files}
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
    checks = [entry(r) for r in CHECKS]
    from scenelab.eval.lgate_v2 import held_out_check

    for c in checks:
        if c["item"] == "L4":
            problems = held_out_check(root)
            c["verdict"] = "pass" if not problems else "fail"
            if problems:
                c["problems"] = problems
        if "verdict" in c and c["verdict"] != "pass":
            c["ready"] = False
    return {
        "schema_version": "1.0",
        "items": items,
        "leakage_checks": checks,
        "ready": sum(e["ready"] for e in items + checks),
        "total": len(items) + len(checks),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=None, help="write the manifest here")
    args = parser.parse_args(argv)
    manifest = build()
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    left = [e["item"] for e in manifest["items"] + manifest["leakage_checks"] if not e["ready"]]
    print(json.dumps({"ready": manifest["ready"], "total": manifest["total"], "not_ready": left}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
