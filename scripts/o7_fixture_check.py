"""How the frozen lint suite does on the committed apartment and yard fixtures (S3-B36, after the freeze).

The suite (``config/lint_suite_v1.lock.json``) was frozen before any fixture was opened; this check reads
the fixtures only afterwards and changes no rule.  It is a description of the frozen suite on validation
scenes, not O7 (whose items are Track G MA-static winners, Track R parents and burn-in failures, W13):

* **Unity-judged** items: every judged run of the apartment validation at the 0.455 m radius
  (``artifacts/apartment-validation-r2/``) and the draft reference yard (``artifacts/yard-reference-r1/``):
  the spec, GoalSpec and catalogue each run used, and the hard gates that failed on its seeds.  Each is
  linted twice, on the spec route and on the t = 0 path the run's navtrace recorded (seed 11).
* **Development defect fixtures** (``fixtures/v2/defects/``, no Unity run): each seeded root and its
  one-field control on the canonical scenes, with the library's lintability class.

    uv run --frozen python scripts/o7_fixture_check.py            # write artifacts/lint-suite-v1-check/
    uv run --frozen python scripts/o7_fixture_check.py --check    # fail if the committed results differ
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2 import lint
from scenelab.verify_v2.defects import LIBRARY

REPO: Final = Path(__file__).resolve().parents[1]
OUT: Final = REPO / "artifacts" / "lint-suite-v1-check"
APT: Final = REPO / "artifacts" / "apartment-validation-r2"
YARD: Final = REPO / "artifacts" / "yard-reference-r1"
DEV: Final = REPO / "fixtures" / "v2" / "defects"


def _load(rel: str | Path) -> Any:
    return loads_strict((REPO / rel).read_bytes())


def _file_sha(rel: str) -> str:
    return hashlib.sha256((REPO / rel).read_bytes()).hexdigest()


def _t0_paths(trace: Path) -> dict[str, list[tuple[float, float]]]:
    """Each robot's t = 0 path from a navtrace: the corners of its sample nearest t = 0."""
    best: dict[str, tuple[float, list[tuple[float, float]]]] = {}
    for line in trace.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        gap = abs(float(row["t"]))
        if row["t"] < 0 or (row["robot_id"] in best and best[row["robot_id"]][0] <= gap):
            continue
        pts = [(c["x"], c["z"]) for c in row["corners"]] or [
            (row["position"]["x"], row["position"]["z"])
        ]
        best[row["robot_id"]] = (gap, pts)
    return {rid: pts for rid, (_, pts) in best.items()}


def _summary(report: lint.LintReport) -> dict[str, Any]:
    return {
        "caught": report.caught,
        "classes": report.classes,
        "errors": sorted({f.rule for f in report.findings if f.severity == "error"}),
        "warnings": sorted({f.rule for f in report.findings if f.severity == "warning"}),
        "findings": [
            {"rule": f.rule, "severity": f.severity, "pointer": f.pointer, "message": f.message}
            for f in report.findings
        ],
    }


def _class_of(defect_id: str | None) -> str | None:
    entry = LIBRARY.get(defect_id or "")
    if entry is not None:
        return entry.lint_class
    return {"D1": "n/a", "D5": "n/a", "D8": "n/a", "D17": "n/a"}.get(defect_id or "")


def _judged_item(
    name: str,
    run: Path,
    hard: dict[str, list[str]],
    soft: dict[str, list[str]],
    defect_id: str | None,
) -> tuple[dict[str, Any], list[lint.O7Item]]:
    summary = _load(run.relative_to(REPO) / "summary.json")
    spec = SceneSpec.model_validate(_load(summary["spec"]))
    cat = Catalogue.model_validate(_load(summary["catalogue"]))
    goal = GoalSpec.model_validate(_load(summary["goal"])) if summary.get("goal") else None
    failed = sorted({g for gates in hard.values() for g in gates})
    trace = next(iter(sorted(run.glob("seed_11/first_in_session/trace/navtrace.jsonl"))), None)
    by_route = lint.lint_scene(spec, cat, goal)
    by_trace = lint.lint_scene(spec, cat, goal, paths=_t0_paths(trace)) if trace else None
    row = {
        "item": name,
        "defect_id": defect_id,
        "library_class": _class_of(defect_id),
        "spec": summary["spec"],
        "spec_unchanged_since_run": _file_sha(summary["spec"]) == summary["spec_file_sha256"],
        "hard_failures": failed,
        "hard_failures_same_on_every_seed": len({tuple(sorted(v)) for v in hard.values()}) == 1,
        "soft_failures": sorted({g for gates in soft.values() for g in gates}),
        "spec_route": _summary(by_route),
        "t0_navtrace_path": None if by_trace is None else _summary(by_trace),
    }
    items = [lint.O7Item(name, tuple(failed), by_route)]
    if by_trace is not None:
        items.append(lint.O7Item(name, tuple(failed), by_trace))
    return row, items


def judged() -> tuple[list[dict[str, Any]], list[lint.O7Item], list[lint.O7Item]]:
    table = _load(APT.relative_to(REPO) / "validation_apartment.json")
    rows: list[dict[str, Any]] = []
    route_items: list[lint.O7Item] = []
    trace_items: list[lint.O7Item] = []
    for name, fx in sorted(table["fixtures"].items()):
        run = APT / "runs" / "judged" / name
        hard = {s: v.get("hard_failures", []) for s, v in fx["per_seed"].items()}
        soft = {s: v.get("soft_failing_gates", []) for s, v in fx["per_seed"].items()}
        row, items = _judged_item(name, run, hard, soft, fx.get("defect_id"))
        rows.append({"source": "apartment-validation-r2", **row})
        route_items.append(items[0])
        if len(items) > 1:
            trace_items.append(items[1])
    hard, soft = {}, {}
    for seed in sorted(YARD.glob("seed_*")):
        check = _load(seed.relative_to(REPO) / "episode_check.json")
        hard[seed.name] = list(check["hard_failures"])
        soft[seed.name] = sorted(
            g for g, r in check["gates"].items() if not r["hard"] and r["passed"] is False
        )
    row, items = _judged_item("yard-ref", YARD, hard, soft, None)
    rows.append({"source": "yard-reference-r1", **row})
    route_items.append(items[0])
    trace_items.extend(items[1:])
    return rows, route_items, trace_items


def development() -> list[dict[str, Any]]:
    manifest = _load(DEV.relative_to(REPO) / "manifest.json")
    rows = []
    for task, entry in sorted(manifest["fixtures"].items()):
        family = "street_yard" if task.endswith("-yard") else "apartment"
        cat = Catalogue.model_validate(_load(f"fixtures/v2/catalogues/{family}_dev.json"))
        goal = GoalSpec.model_validate(_load(f"fixtures/v2/goals/{family}_canonical.json"))
        out = {"task": task, "library_class": entry["lint_class"], "pointer": entry["pointer"]}
        for which in ("seeded_root", "control"):
            spec = SceneSpec.model_validate(_load(f"fixtures/v2/defects/{task}/{which}.json"))
            out[which] = _summary(lint.lint_scene(spec, cat, goal))
        out["separates"] = out["seeded_root"]["caught"] and not out["control"]["caught"]
        rows.append(out)
    return rows


def build() -> dict[str, Any]:
    rows, route_items, trace_items = judged()
    dev = development()
    return {
        "schema_version": "1.0",
        "suite": lint.SUITE_ID,
        "suite_sha256": lint.suite_sha256(),
        "note": "Read after the freeze; no rule changed. Descriptive: validation scenes, not O7's items.",
        "unity_judged": rows,
        "scores_spec_route": lint.o7_scores(route_items),
        "scores_t0_navtrace_path": lint.o7_scores(trace_items),
        "development_fixtures": dev,
    }


def _mark(b: bool) -> str:
    return "yes" if b else "no"


def markdown(body: dict[str, Any]) -> str:
    lines = [
        "# Lint suite v1 on the committed fixtures (generated by `scripts/o7_fixture_check.py`)",
        "",
        f"Suite `{body['suite']}`, sha256 `{body['suite_sha256']}`. {body['note']}",
        "",
        "## Unity-judged runs",
        "",
        "| Item | Defect (class) | Hard failures in Unity | Caught, spec route (errors) | Caught, t = 0 navtrace path (errors) |",
        "|---|---|---|---|---|",
    ]
    for r in body["unity_judged"]:
        route, trace = r["spec_route"], r["t0_navtrace_path"]
        defect = f"{r['defect_id']} ({r['library_class']})" if r["defect_id"] else "clean"
        fails = ", ".join(g.removeprefix("H.") for g in r["hard_failures"]) or "none"
        a = f"{_mark(route['caught'])} ({', '.join(route['errors']) or '-'})"
        b = (
            "n/a"
            if trace is None
            else f"{_mark(trace['caught'])} ({', '.join(trace['errors']) or '-'})"
        )
        lines.append(f"| {r['item']} | {defect} | {fails} | {a} | {b} |")
    for key, title in (
        ("scores_spec_route", "spec route"),
        ("scores_t0_navtrace_path", "t = 0 navtrace path"),
    ):
        s = body[key]
        lines += [
            "",
            f"Scores on the {title}: {s['dynamic_failures']} runs with a hard dynamic failure, "
            f"{s['passes']} clean runs, {s['other_failures']} with static failures only.",
            "",
            "| Reading | k / n | Wilson 95% |",
            "|---|---|---|",
        ]
        for reading in (
            "recall_any_error",
            "recall_gate_matched",
            "recall_any_finding",
            "flagged_passes",
        ):
            r = s[reading]
            lo, hi = r["wilson95"]
            lines.append(f"| {reading} | {r['k']} / {r['n']} | {lo:.2f} to {hi:.2f} |")
    lines += [
        "",
        "## Development defect fixtures (no Unity run)",
        "",
        "| Task | Library class | Seeded root caught (errors) | Control caught (errors) | Separates |",
        "|---|---|---|---|---|",
    ]
    for r in body["development_fixtures"]:
        s, c = r["seeded_root"], r["control"]
        lines.append(
            f"| {r['task']} | {r['library_class']} | {_mark(s['caught'])} ({', '.join(s['errors']) or '-'}) | "
            f"{_mark(c['caught'])} ({', '.join(c['errors']) or '-'}) | {_mark(r['separates'])} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the committed results")
    args = parser.parse_args(argv)
    body = build()
    files = {
        "results.json": json.dumps(body, indent=2, sort_keys=True) + "\n",
        "results.md": markdown(body),
    }
    if args.check:
        stale = [n for n, text in files.items() if (OUT / n).read_text(encoding="utf-8") != text]
        print(json.dumps({"stale": stale}))
        return 1 if stale else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print(json.dumps({"wrote": sorted(files), "dir": OUT.relative_to(REPO).as_posix()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
