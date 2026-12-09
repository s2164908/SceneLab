"""Compare two episodes the PlayMode launch wrote, to answer "is a job's first run reproducible?" (S3-B27, for S3-B33).

Every campaign job is a fresh editor launch, so every job is the first simulation of its session. ``EpisodeTelemetryTests`` therefore
writes the first episode of each session to ``first_in_session/`` next to the ``episode/`` a later test writes. This script compares

* two fresh launches: ``A/first_in_session`` against ``B/first_in_session`` (what the campaign relies on), and
* the first run of a session against a later run of the same session: ``A/first_in_session`` against ``A/episode``.

Telemetry is compared cell by cell with ``metric_us`` (wall-clock) left out; the traces line by line, and for ``objects.jsonl`` per object:
the largest difference in centre and yaw over the common samples, with the first sample (time and id) at which they differ.

    uv run --frozen python scripts/unity_v2_launch_compare.py --a <suite out A> --b <suite out B> --out launch_compare.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def compare_telemetry(a: Path, b: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for file in sorted(a.glob("*.csv")):
        other = b / file.name
        if not other.is_file():
            out[file.stem] = {"identical": False, "problem": "missing in the other episode"}
            continue
        rows_a, rows_b = _read_csv(file), _read_csv(other)
        columns = [c for c in (rows_a[0].keys() if rows_a else []) if c != "metric_us"]
        differing: dict[str, dict[str, Any]] = {}
        first: dict[str, Any] | None = None
        for i, (ra, rb) in enumerate(zip(rows_a, rows_b, strict=False)):
            for c in columns:
                if ra[c] != rb[c]:
                    entry = differing.setdefault(c, {"rows": 0, "max_abs_difference": None})
                    entry["rows"] += 1
                    try:
                        d = abs(float(ra[c]) - float(rb[c]))
                        entry["max_abs_difference"] = max(entry["max_abs_difference"] or 0.0, d)
                    except ValueError:
                        pass
                    if first is None:
                        first = {"row": i, "step": ra["step"], "column": c, "a": ra[c], "b": rb[c]}
        out[file.stem] = {
            "identical": len(rows_a) == len(rows_b) and not differing,
            "rows": [len(rows_a), len(rows_b)],
            "first_difference": first,
            "differing_columns": differing,
        }
    return out


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def compare_trace(a: Path, b: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in ("objects.jsonl", "navtrace.jsonl", "lights.jsonl"):
        fa, fb = a / name, b / name
        if not (fa.is_file() and fb.is_file()):
            out[name] = {"identical": None, "problem": "not present in both"}
            continue
        text_a, text_b = fa.read_text(encoding="utf-8"), fb.read_text(encoding="utf-8")
        entry: dict[str, Any] = {"identical": text_a == text_b}
        if text_a != text_b:
            la, lb = text_a.splitlines(), text_b.splitlines()
            entry["lines"] = [len(la), len(lb)]
            entry["first_differing_line"] = next(
                (i + 1 for i, (x, y) in enumerate(zip(la, lb, strict=False)) if x != y), None
            )
            if name == "objects.jsonl":
                key = lambda s: (round(s["t"], 6), s["id"])  # noqa: E731
                ob = {key(s): s for s in _jsonl(fb)}
                per_object: dict[str, dict[str, Any]] = {}
                for s in _jsonl(fa):
                    other = ob.get(key(s))
                    if other is None:
                        continue
                    pos = max(abs(s["center"][k] - other["center"][k]) for k in "xyz")
                    pos3 = math.dist(
                        [s["center"][k] for k in "xyz"], [other["center"][k] for k in "xyz"]
                    )
                    yaw = abs(s["yaw_deg"] - other["yaw_deg"])
                    rec = per_object.setdefault(
                        s["id"],
                        {
                            "max_centre_difference_m": 0.0,
                            "max_yaw_difference_deg": 0.0,
                            "first_t_s": None,
                        },
                    )
                    if pos3 > 0 or yaw > 0:
                        rec["first_t_s"] = (
                            key(s)[0] if rec["first_t_s"] is None else rec["first_t_s"]
                        )
                    rec["max_centre_difference_m"] = max(rec["max_centre_difference_m"], pos3, pos)
                    rec["max_yaw_difference_deg"] = max(rec["max_yaw_difference_deg"], yaw)
                entry["per_object"] = {
                    k: v for k, v in sorted(per_object.items()) if v["first_t_s"] is not None
                }
        out[name] = entry
    return out


def compare_episodes(a: Path, b: Path) -> dict[str, Any]:
    telemetry = compare_telemetry(a / "telemetry", b / "telemetry")
    trace = compare_trace(a / "trace", b / "trace")
    return {
        "identical": all(t["identical"] for t in telemetry.values())
        and all(t["identical"] is not False for t in trace.values()),
        "telemetry": telemetry,
        "trace": trace,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--a", type=Path, required=True, help="suite output directory of launch A")
    parser.add_argument("--b", type=Path, required=True, help="suite output directory of launch B")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "a": str(args.a),
        "b": str(args.b),
        "fresh_launches_first_runs": compare_episodes(
            args.a / "first_in_session", args.b / "first_in_session"
        ),
    }
    for tag, root in (("a", args.a), ("b", args.b)):
        if (root / "episode").is_dir():
            report[f"first_vs_later_in_session_{tag}"] = compare_episodes(
                root / "first_in_session", root / "episode"
            )
    args.out.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps({k: v["identical"] for k, v in report.items() if isinstance(v, dict)}, indent=1)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
