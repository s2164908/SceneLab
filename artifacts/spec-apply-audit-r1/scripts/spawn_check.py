"""Per run and seed: the first pre-roll row against the effective spawn, the light gain and the receipt's urp record.

Usage: python spawn_check.py <a suite root of run directories> (each run: seed_<n>/episode_inputs.json and first_in_session/)."""
import csv, json, math, sys
from pathlib import Path
root = Path(sys.argv[1])
for run in sorted(p for p in root.iterdir() if p.is_dir()):
    for seed in sorted(run.glob("seed_*")):
        inp = json.loads((seed / "episode_inputs.json").read_text()) if (seed / "episode_inputs.json").exists() else None
        rec = json.loads((seed / "first_in_session" / "episode_receipt.json").read_text()) if (seed / "first_in_session" / "episode_receipt.json").exists() else {}
        for tel in sorted((seed / "first_in_session" / "telemetry").glob("*.csv")):
            rid = tel.stem
            first = next(csv.DictReader(tel.open()))
            x, z, yaw = float(first["robot_x"]), float(first["robot_z"]), float(first["robot_yaw_deg"])
            if inp:
                r = inp["robots"][rid]; e = r["effective_spawn"]
                off = math.hypot(x - e["position"]["x"], z - e["position"]["z"])
                turn = abs((yaw - e["yaw_deg"] + 180) % 360 - 180)
                print(f"{run.name} {seed.name} {rid} lateral {r['lateral_m']:+.4f} yaw {r['yaw_deg']:+.3f} | first row vs effective {off*1000:.3f} mm {turn:.4f} deg | gain {inp['light_gain']:.4f} | urp {rec.get('urp', {}).get('shadow_distance_m')} m {rec.get('urp', {}).get('cascade_count')} applied={rec.get('urp', {}).get('applied')}")
