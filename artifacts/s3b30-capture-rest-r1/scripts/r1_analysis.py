"""S3-B30 r1 analysis: DM1a per caster under the parts proxy and the catalogue box, DM1b, the triplets."""
import json, statistics, sys, copy
from pathlib import Path
import numpy as np
from PIL import Image
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.shadows import evaluate_shadows
from scenelab.verify_v2.traces import load_trace
from scenelab.verify_v2 import capture_frames as CF

root = Path(sys.argv[1]); out_root = Path(sys.argv[2]); runs = sys.argv[3].split(",")
RUNS = {
    "yard-ref": ("catalogue/street_yard_v1/reference/scene.json", "catalogue/street_yard_v1/reference/goal.json", "catalogue/street_yard_v1/catalogue.json"),
    "yard-ref-d1": ("catalogue/street_yard_v1/reference/scene.json", "catalogue/street_yard_v1/reference/goal.json", "catalogue/street_yard_v1/catalogue.json"),
    "yard-ref-d17": ("catalogue/street_yard_v1/reference/scene.json", "catalogue/street_yard_v1/reference/goal.json", "catalogue/street_yard_v1/catalogue.json"),
    "yard-canon": ("fixtures/v2/scenes/street_yard_canonical.json", "fixtures/v2/goals/street_yard_canonical.json", "fixtures/v2/catalogues/street_yard_dev.json"),
    "yard-canon-d1": ("fixtures/v2/scenes/street_yard_canonical.json", "fixtures/v2/goals/street_yard_canonical.json", "fixtures/v2/catalogues/street_yard_dev.json"),
    "apt-ref": ("catalogue/apartment_v1/reference/scene.json", "catalogue/apartment_v1/reference/goal.json", "catalogue/apartment_v1/catalogue.json"),
}

def strip_parts(capture: Path, tmp: Path) -> Path:
    """A copy of frames.json without the logged parts (the catalogue-box proxy), next to the same images."""
    frames = json.loads((capture / "frames.json").read_text())
    for s in frames["samples"]:
        s.pop("casters", None)
    tmp.mkdir(parents=True, exist_ok=True)
    for child in capture.iterdir():
        link = tmp / child.name
        if child.name != "frames.json" and not link.exists():
            link.symlink_to(child)
    (tmp / "frames.json").write_text(json.dumps(frames))
    return tmp

def per_camera(verdict):
    by = {}
    for c in verdict.casters:
        by.setdefault((c.caster, c.camera), []).append(c)
    out = {}
    for (k, cam), cs in sorted(by.items()):
        m = sorted(c.presence for c in cs if c.status == "measured")
        st = {}
        for c in cs: st[c.status] = st.get(c.status, 0) + 1
        out[f"{k}/{cam}"] = {
            "measured": len(m), "statuses": st,
            "min": m[0] if m else None, "p05": m[int(0.05 * len(m))] if m else None,
            "median": statistics.median(m) if m else None, "max": m[-1] if m else None,
        }
    ghosts = {}
    for g in verdict.ghosts:
        if g.share is not None:
            ghosts[g.camera] = max(ghosts.get(g.camera, 0.0), g.share)
    return out, ghosts

def srgb8(x):
    x = np.clip(x, 0, 1)
    return np.round(np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055) * 255)

result = {}
for run in runs:
    spec_p, goal_p, cat_p = RUNS[run]
    spec = SceneSpec.model_validate_json((root / spec_p).read_bytes())
    goal = GoalSpec.model_validate_json((root / goal_p).read_bytes())
    cat = Catalogue.model_validate_json((root / cat_p).read_bytes())
    run_dir = out_root / run
    if not (run_dir / "summary.json").exists():
        continue
    summary = json.loads((run_dir / "summary.json").read_text())
    entry = {"passed": summary.get("passed"), "seeds": {}}
    for seed_dir in sorted(run_dir.glob("seed_*")):
        ep = seed_dir / "first_in_session"
        cap = ep / "capture"
        if not (cap / "frames.json").exists():
            entry["seeds"][seed_dir.name] = {"error": "no capture"}
            continue
        trace = load_trace(ep / "trace")
        parts = evaluate_shadows(cap, spec=spec, goal=goal, catalogue=cat, trace=trace)
        box = evaluate_shadows(strip_parts(cap, Path("tmp_box") / run / seed_dir.name), spec=spec, goal=goal, catalogue=cat, trace=trace)
        pc, pg = per_camera(parts); bc, bg = per_camera(box)
        index = CF.load_index(cap)
        frames = CF.canonical_frames(cap, index)
        trip = []
        for f in frames:
            png = np.asarray(Image.open(f.png).convert("RGB"), dtype=float)
            exr = CF.read_exr(f.exr)
            d = np.abs(srgb8(exr) - png)
            mask = CF.read_mask(f.mask)
            trip.append({"frame": f.label, "exr_bytes": f.exr.stat().st_size, "png_vs_srgb_exr_max": float(d.max()),
                         "png_vs_srgb_exr_mean": round(float(d.mean()), 4), "labels": {k: v["pixels"] for k, v in CF.label_stats(mask).items()}})
        n_parts = {rid: len((s.get("casters") or {}).get(rid, [])) for s in index["samples"][:1] for rid in spec.robots}
        inj = (seed_dir / "injection.json")
        entry["seeds"][seed_dir.name] = {
            "parts": {"summary": parts.summary(), "per_camera": pc, "max_ghost_by_camera": pg},
            "box": {"summary": box.summary(), "per_camera": bc, "max_ghost_by_camera": bg},
            "parts_per_robot": n_parts,
            "part_names": [p["part"] for s in index["samples"][:1] for rid in spec.robots for p in (s.get("casters") or {}).get(rid, [])],
            "triplets": trip,
            "view_regions": CF.view_regions(cap, goal),
            "capture_problems": index.get("problems"), "wall_seconds": index.get("wall_seconds"),
            "injection": json.loads(inj.read_text()) if inj.exists() else None,
        }
    result[run] = entry
json.dump(result, open("r1_analysis.json", "w"), indent=1, default=str)
for run, e in result.items():
    print("==", run, "passed", e["passed"])
    for s, d in e["seeds"].items():
        if "error" in d: print(s, d["error"]); continue
        print(" ", s, "parts", d["parts_per_robot"], "DM1a parts", d["parts"]["summary"]["dm1a_value"], "box", d["box"]["summary"]["dm1a_value"],
              "DM1b parts", d["parts"]["summary"]["dm1b_value"], "wall_s", d["wall_seconds"], "problems", d["capture_problems"])
        for k, v in d["parts"]["per_camera"].items():
            b = d["box"]["per_camera"].get(k, {})
            print(f"     {k:28s} parts n={v['measured']:3d} min={v['min']} med={v['median']} | box n={b.get('measured')} min={b.get('min')} med={b.get('median')}")
        print("     ghosts", d["parts"]["max_ghost_by_camera"])
