"""Read-only scan of the Unity editor logs for editor hangs (OD-14's capacity evidence; HANDOFF §7): every build,
EditMode and PlayMode log under the run roots, deduplicated by content, classified by the suite's own rule.

A launch without a normal exit is a hang when it stalled at start-up (``unity_v2_suite.hung_before_load``'s build rule:
nothing after the last "Unloading N Unused Serialized files" but the kill's shutdown noise) and, for a test launch,
never logged the load marker. A launch that exited on its own (compiler errors, a crash) is abnormal, not a hang. The
counts are by launch type, by day and before and after an onset, with exact 95 % intervals.

    uv run --frozen python scripts/editor_hang_scan.py --out artifacts/editor-hangs-r1/summary.json

The denominators count only the launches whose logs were kept: a workspace removed without a copy of its logs is not
counted. A hung launch's logs are kept by the harness and the lanes' re-run evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from math import comb
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ROOTS = (
    Path("/home/user/Dev/projects/SceneLab-runs"),
    Path("/data/scenelab-evidence"),
    Path("/home/user/Dev/projects/SceneLab/.claude/worktrees"),
)
NAMES = {"editor.log": "build", "editmode.log": "editmode", "playmode.log": "playmode"}
NORMAL_EXIT = "Checking for leaked weakptr"


def _suite() -> Any:
    spec = importlib.util.spec_from_file_location(
        "unity_v2_suite", REPO / "scripts" / "unity_v2_suite.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def classify(suite: Any, path: Path, text: str, kind: str) -> str:
    """The suite applies hung_before_load only to launches it stopped, and a log alone does not say whether its
    launch was stopped, so every type must show the stall itself (the build rule) and a test launch no load marker."""
    if NORMAL_EXIT in text:
        return "normal_exit"
    if suite.hung_before_load(path, "build") and (kind == "build" or suite.LOAD_MARKER not in text):
        return "hang"
    return "abnormal_other"


def group(path: Path) -> str:
    s = str(path)
    if s.startswith("/data/scenelab-evidence/"):
        return "data:" + s.split("/")[3]
    if "/SceneLab-runs/" in s:
        return "runs:" + s.split("/SceneLab-runs/")[1].split("/")[0]
    return "worktrees"


def _cdf(k: int, n: int, p: float) -> float:
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    def solve(f: Any) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if f(mid) else (mid, hi)
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else solve(lambda p: 1 - _cdf(k - 1, n, p) >= alpha / 2)
    upper = 1.0 if k == n else solve(lambda p: _cdf(k, n, p) <= alpha / 2)
    return lower, upper


def rate(k: int, n: int) -> dict[str, Any]:
    lower, upper = clopper_pearson(k, n) if n else (0.0, 1.0)
    return {
        "k": k,
        "n": n,
        "rate": k / n if n else None,
        "exact95": [round(lower, 6), round(upper, 6)],
    }


def scan(roots: tuple[Path, ...], since: datetime) -> list[dict[str, Any]]:
    suite = _suite()
    seen: dict[str, dict[str, Any]] = {}
    for root in roots:
        for dirpath, _, files in os.walk(root):
            for name in files:
                if name not in NAMES:
                    continue
                path = Path(dirpath) / name
                try:
                    st = path.stat()
                    if st.st_mtime < since.timestamp():
                        continue
                    data = path.read_bytes()
                except OSError:
                    continue
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen:
                    continue
                text = data.decode("utf-8", errors="replace")
                seen[digest] = {
                    "path": str(path),
                    "type": NAMES[name],
                    "class": classify(suite, path, text, NAMES[name]),
                    "mtime": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                    "group": group(path),
                }
    return list(seen.values())


def summarise(rows: list[dict[str, Any]], since: datetime, onset: datetime) -> dict[str, Any]:
    by_type: dict[str, Counter[str]] = defaultdict(Counter)
    by_day: dict[str, Counter[str]] = defaultdict(Counter)
    windows: dict[str, dict[str, Counter[str]]] = {
        "before": defaultdict(Counter),
        "after": defaultdict(Counter),
    }
    groups_after: dict[str, Counter[str]] = defaultdict(Counter)
    for r in rows:
        when = datetime.fromisoformat(r["mtime"])
        side = "after" if when >= onset else "before"
        by_type[r["type"]][r["class"]] += 1
        day = r["mtime"][:10]
        by_day[day]["launches"] += 1
        by_day[day][r["class"]] += 1
        for key in (r["type"], "all"):
            windows[side][key]["launches"] += 1
            windows[side][key][r["class"]] += 1
        if side == "after":
            groups_after[r["group"]]["launches"] += 1
            groups_after[r["group"]][r["class"]] += 1
    window_rates = {
        side: {t: rate(c["hang"], c["launches"]) for t, c in sorted(counts.items())}
        for side, counts in windows.items()
    }
    k_after = windows["after"]["all"]["hang"]
    k_all = k_after + windows["before"]["all"]["hang"]
    n_after, n_all = (
        windows["after"]["all"]["launches"],
        windows["after"]["all"]["launches"] + windows["before"]["all"]["launches"],
    )
    share = n_after / n_all if n_all else 0.0
    return {
        "since": since.isoformat(timespec="minutes"),
        "onset": onset.isoformat(timespec="minutes"),
        "unique_logs": len(rows),
        "by_type": {k: dict(v) for k, v in sorted(by_type.items())},
        "by_day": {k: dict(v) for k, v in sorted(by_day.items())},
        "hang_rates": window_rates,
        "after_onset_equal_rates_p": {
            "reading": "P(at least the observed hangs after the onset | equal rates), given all hangs; one-sided; "
            "optimistic when the onset was chosen after seeing the hangs",
            "hangs": k_all,
            "after": k_after,
            "after_share_of_launches": round(share, 4),
            "p": round(1 - _cdf(k_after - 1, k_all, share), 6) if k_after else 1.0,
        },
        "groups_after_onset": {k: dict(v) for k, v in sorted(groups_after.items())},
        "hangs": sorted(
            (
                {k: r[k] for k in ("mtime", "type", "group", "path")}
                for r in rows
                if r["class"] == "hang"
            ),
            key=lambda r: r["mtime"],
        ),
        "denominator_caveat": "launches whose logs were kept; a workspace removed without a copy of its logs is "
        "not counted, while a hung launch's logs are kept",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--since", default="2026-10-16", help="the first day scanned (stage 3 began 16 Oct)"
    )
    parser.add_argument(
        "--onset", default="2026-10-22T12:00", help="the split for before and after"
    )
    parser.add_argument(
        "--root", type=Path, action="append", help="a run root (repeatable; default the three)"
    )
    parser.add_argument("--out", type=Path, required=True, help="the summary JSON")
    args = parser.parse_args(argv)
    since, onset = datetime.fromisoformat(args.since), datetime.fromisoformat(args.onset)
    rows = scan(tuple(args.root) if args.root else ROOTS, since)
    summary = summarise(rows, since, onset)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {k: summary[k] for k in ("unique_logs", "hang_rates", "after_onset_equal_rates_p")},
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
