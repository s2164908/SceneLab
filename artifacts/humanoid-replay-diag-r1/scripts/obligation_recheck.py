"""OB-MOVE and OB-PROX before and after the 22 Oct correction (the episode's object samples only, t >= 0), on recorded episodes.

Usage (from the repository root): uv run --frozen python artifacts/humanoid-replay-diag-r1/scripts/obligation_recheck.py <out.json>

The episodes are the full run directories behind the committed apartment validation r2 and yard validation r1
(`runs/runs_index.json` names each judged run's source; the roots are under ~/Dev/projects/SceneLab-runs/archive/2026-10-22/) and
the spec-apply audit's own runs (`spec-apply-com-r1`, `spec-apply-r2` in ~/Dev/projects/SceneLab-runs/spec-apply-run). "Before"
evaluates with every object sample (the pre-roll included), "after" with the verifier as it is now.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2 import obligations
from scenelab.verify_v2.traces import EpisodeTrace, load_trace

REPO = Path(__file__).resolve().parents[3]
RUNS = Path.home() / "Dev/projects/SceneLab-runs"
ARCHIVE = RUNS / "archive/2026-10-22"
ROOTS = {
    "val-r7": ARCHIVE / "s3-radius-run/var/unity-v2/val-r7",
    "val-r9": ARCHIVE / "s3-radius-run8/var/unity-v2/val-r9",
    "val-d6b": ARCHIVE / "s3-radius-run9/var/unity-v2/val-d6b",
    "yard-val-r1": ARCHIVE / "s3-yard-run/var/unity-v2/yard-val-r1",
    "yard-val-r1-d14": ARCHIVE / "s3-yard-run2/var/unity-v2/yard-val-r1-d14",
}
AUDIT = RUNS / "spec-apply-run/var/unity-v2"
A02_RUNS = {  # the spec-apply audit's read-back runs: (spec, goal, catalogue)
    "apt-ref": ("catalogue/apartment_v1/reference/scene.json", "catalogue/apartment_v1/reference/goal.json", "catalogue/apartment_v1/catalogue.json"),
    "apt-humanoid": ("fixtures/v2/apartment_v1/variants/humanoid/scene.json", "fixtures/v2/apartment_v1/variants/humanoid/goal.json", "catalogue/apartment_v1/catalogue.json"),
    "yard-ref": ("catalogue/street_yard_v1/reference/scene.json", "catalogue/street_yard_v1/reference/goal.json", "catalogue/street_yard_v1/catalogue.json"),
    "apt-canonical": ("fixtures/v2/scenes/apartment_canonical.json", "fixtures/v2/goals/apartment_canonical.json", "fixtures/v2/catalogues/apartment_dev.json"),
    "apt-headlamp": ("fixtures/v2/scenes/apartment_headlamp.json", "fixtures/v2/goals/apartment_canonical.json", "fixtures/v2/catalogues/apartment_dev.json"),
    "yard-canonical": ("fixtures/v2/scenes/street_yard_canonical.json", "fixtures/v2/goals/street_yard_canonical.json", "fixtures/v2/catalogues/street_yard_dev.json"),
}


def _plan(family: str) -> dict[str, dict[str, Any]]:
    out = subprocess.run(
        [sys.executable, "scripts/stage3_apartment_validation.py", "--family", family, "plan"],
        cwd=REPO, capture_output=True, text=True, check=True,
    ).stdout
    return {r["run_id"]: r for r in json.loads(out)}


def _evaluate(spec: SceneSpec, goal: GoalSpec, trace: EpisodeTrace, cat: Catalogue, *, all_samples: bool) -> dict[str, Any]:
    original = obligations.episode_samples
    if all_samples:
        obligations.episode_samples = lambda tr, oid: tr.object_samples(oid)  # type: ignore[assignment]
    try:
        results = obligations.evaluate_obligations(goal, spec, trace, cat)
    finally:
        obligations.episode_samples = original  # type: ignore[assignment]
    out = {}
    for r in results:
        if r.obligation.startswith(("OB-MOVE", "OB-PROX")):
            values = {k: v.get("min_distance_m") for k, v in r.subjects.items() if isinstance(v, dict)}
            out[r.obligation] = {"verdict": r.verdict, "min_distance_m": values}
    return out


def _episodes() -> list[tuple[str, Path, Path, Path, Path]]:
    """(label, episode dir, spec, goal, catalogue)."""
    eps: list[tuple[str, Path, Path, Path, Path]] = []
    for index, family in (("artifacts/apartment-validation-r2/runs/runs_index.json", "apartment_v1"), ("artifacts/yard-validation-r1/runs/runs_index.json", "street_yard_v1")):
        plan = _plan(family)
        for run_id, entry in sorted(json.loads((REPO / index).read_text())["judged_runs"].items()):
            root, run = entry["from"].split("/")
            item = plan[run_id]
            for seed in (11, 22, 33):
                ep = ROOTS[root] / run / f"seed_{seed}" / "first_in_session"
                eps.append((f"{family}/{run_id}/seed_{seed} ({root})", ep, REPO / item["spec"], REPO / item["goal"], REPO / item["catalogue"]))
    for family in ("apartment_v1", "street_yard_v1"):
        plan = _plan(family)
        for run_dir in sorted((AUDIT / "spec-apply-com-r1" / family).iterdir()):
            item = plan[run_dir.name]
            for seed_dir in sorted(run_dir.glob("seed_*")):
                eps.append((f"com-r1 {family}/{run_dir.name}/{seed_dir.name}", seed_dir / "first_in_session", REPO / item["spec"], REPO / item["goal"], REPO / item["catalogue"]))
    for run, (spec, goal, cat) in A02_RUNS.items():
        for seed_dir in sorted((AUDIT / "spec-apply-r2" / run).glob("seed_*")):
            eps.append((f"readback-r2 {run}/{seed_dir.name}", seed_dir / "first_in_session", REPO / spec, REPO / goal, REPO / cat))
    return eps


def main(out_path: str) -> int:
    rows = []
    flips = 0
    for label, ep, spec_p, goal_p, cat_p in _episodes():
        if not (ep / "trace" / "objects.jsonl").is_file():
            rows.append({"episode": label, "error": "no objects.jsonl"})
            continue
        spec = SceneSpec.model_validate_json(spec_p.read_bytes())
        goal = GoalSpec.model_validate_json(goal_p.read_bytes())
        cat = Catalogue.model_validate_json(cat_p.read_bytes())
        trace = load_trace(ep / "trace")
        before = _evaluate(spec, goal, trace, cat, all_samples=True)
        after = _evaluate(spec, goal, trace, cat, all_samples=False)
        for ob in sorted(before):
            flip = before[ob]["verdict"] != after[ob]["verdict"]
            flips += flip
            rows.append({"episode": label, "obligation": ob, "before": before[ob], "after": after[ob], "verdict_flips": flip,
                         "value_changes": before[ob]["min_distance_m"] != after[ob]["min_distance_m"]})
    Path(out_path).write_text(json.dumps({"flips": flips, "rows": rows}, indent=1, sort_keys=True) + "\n")
    changed = [r for r in rows if r.get("value_changes")]
    errors = [r for r in rows if "error" in r]
    print(f"{len(rows) - len(errors)} obligation results on {len({r['episode'] for r in rows})} episodes; {flips} verdict flips; "
          f"{len(changed)} value changes; {len(errors)} episodes without a trace")
    for r in changed + errors:
        print(" ", r)
    return 1 if flips else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
