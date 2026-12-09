"""Usage: python replay_diff.py <replay_dump dir>.

First diverging row and the columns that differ, between replay dumps (replay_dump/run_<k>/telemetry/<robot>.csv), metric_us aside;
also the traces (objects.jsonl, navtrace.jsonl, lights.jsonl) line by line."""
import csv, json, sys
from pathlib import Path
dump = Path(sys.argv[1])
runs = sorted(p for p in dump.glob("run_*") if p.is_dir())
def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f))
for tel in sorted((runs[0] / "telemetry").glob("*.csv")):
    base = rows(tel)
    for other in runs[1:]:
        cmp = rows(other / "telemetry" / tel.name)
        first = None; cols = {}
        for i, (a, b) in enumerate(zip(base, cmp)):
            diff = {k: (a[k], b[k]) for k in a if k != "metric_us" and a[k] != b[k]}
            if diff:
                if first is None:
                    first = (i, a["step"], a["t"], diff)
                for k, (x, y) in diff.items():
                    try:
                        d = abs(float(x) - float(y))
                    except ValueError:
                        d = float("nan")
                    c = cols.setdefault(k, [0, 0.0, i])
                    c[0] += 1; c[1] = max(c[1], d)
        print(f"{tel.stem}: {runs[0].name} vs {other.name}: rows {len(base)}/{len(cmp)}")
        if first is None:
            print("  identical"); continue
        i, step, t, diff = first
        print(f"  first diverging row {i} (step {step}, t {t}): " + "; ".join(f"{k} {x} vs {y}" for k, (x, y) in sorted(diff.items())))
        for k, (n, worst, at) in sorted(cols.items(), key=lambda kv: kv[1][2]):
            print(f"    {k:22} differs on {n} rows, first at row {at}, max |diff| {worst:.6g}")
for name in ("objects.jsonl", "navtrace.jsonl", "lights.jsonl"):
    a = (runs[0] / "trace" / name).read_text().splitlines()
    for other in runs[1:]:
        b = (other / "trace" / name).read_text().splitlines()
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        print(f"{name}: {runs[0].name} vs {other.name}: {'identical' if first is None and len(a) == len(b) else f'first diverging line {first}'}")
        if first is not None:
            print("   ", a[first][:300]); print("   ", b[first][:300])
