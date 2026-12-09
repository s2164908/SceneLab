"""The centre-of-mass re-runs against the earlier validation runs, per seed: DVC validity, hard failures and the gate values D10a moves.

Usage (from the repository root): uv run --frozen python artifacts/spec-apply-audit-r1/scripts/com_compare.py <the re-runs' root> [out.json]
The re-runs' root holds <family>/<run>/seed_<n>/episode_check.json (unity_v2_episode_check.py's output); the earlier runs are the
committed evidence of artifacts/apartment-validation-r2/ and artifacts/yard-validation-r1/."""
import json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]
NEW = Path(sys.argv[1])
OLD = {"apartment_v1": REPO / "artifacts/apartment-validation-r2/runs/judged", "street_yard_v1": REPO / "artifacts/yard-validation-r1/runs/judged"}
RUNS = [("apartment_v1", "apt-d10a-seeded"), ("apartment_v1", "apt-d10a-control"), ("apartment_v1", "var-ramp20"),
        ("street_yard_v1", "yard-d10a-seeded"), ("street_yard_v1", "var-ramp20"), ("street_yard_v1", "ref")]
GATES = ("H.dyn_tipover", "H.dyn_arrival", "H.dyn_stuck")
out = []
def read(p):
    if not p.is_file():
        return None
    d = json.loads(p.read_text())
    g = d.get("gates", {})
    return {"dvc_valid": d.get("dvc_valid"), "hard_failures": sorted(d.get("hard_failures") or []),
            **{k: {"value": g.get(k, {}).get("value"), "t_first_s": g.get(k, {}).get("t_first_s")} for k in GATES}}
for fam, run in RUNS:
    for seed in (11, 22, 33):
        old = read(OLD[fam] / run / f"seed_{seed}" / "episode_check.json")
        new = read(NEW / fam / run / f"seed_{seed}" / "episode_check.json")
        out.append({"family": fam, "run": run, "seed": seed, "before": old, "after": new,
                    "same_outcome": None if old is None or new is None else (old["dvc_valid"] == new["dvc_valid"] and old["hard_failures"] == new["hard_failures"])})
for r in out:
    b, a = r["before"] or {}, r["after"] or {}
    fmt = lambda x: "missing" if not x else f"dvc={x['dvc_valid']} fails={','.join(f.replace('H.dyn_','') for f in x['hard_failures']) or '-'} tip={x['H.dyn_tipover']['value']}@{x['H.dyn_tipover']['t_first_s']} arr={x['H.dyn_arrival']['value']}"
    print(f"{r['family'][:4]} {r['run']:18} {r['seed']} | before {fmt(b)} | after {fmt(a)} | same={r['same_outcome']}")
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
