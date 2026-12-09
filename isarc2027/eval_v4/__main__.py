"""Command line: uv run python -m eval_v4 {version,validate-constraints,check-thresholds,sensitivity-thresholds,devset,
check-guarded,check-drop-boundaries,evaluate,sensitivity-run}."""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from collections.abc import Sequence

from eval_v4 import __version__
from eval_v4.constraints import ConstraintSheetError, load_sheet, sheet_sha256
from eval_v4.devset import DevsetError, devset_index, format_listing, load_records
from eval_v4.sensitivity import MANIFEST_NAME, REGISTERED_THRESHOLDS_SHA256, generate_sensitivity_set
from eval_v4.source import source_sha256
from eval_v4.thresholds import DERIVED_KEY, ThresholdsError, load_thresholds


def _version(args: argparse.Namespace) -> int:
    print(f"eval_v4 {__version__} source_sha256={source_sha256()}")
    return 0


def _validate_constraints(args: argparse.Namespace) -> int:
    status = 0
    for name in args.files:
        try:
            sheet = load_sheet(name)
        except ConstraintSheetError as exc:
            print(f"INVALID {exc}")
            status = 1
        else:
            print(f"OK {name} {sheet_sha256(sheet)}")
    return status


def _check_thresholds(args: argparse.Namespace) -> int:
    if args.base and not args.sensitivity:
        print("check-thresholds: --base only applies with --sensitivity")
        return 2
    try:
        data = load_thresholds(args.file, expected_sha256=args.sha256, strict=args.strict,
                               sensitivity=args.sensitivity, base_path=args.base,
                               expected_base_sha256=args.base_sha256 or None)
    except (ThresholdsError, OSError) as exc:
        print(f"INVALID {exc}")
        return 1
    note = f" {DERIVED_KEY}={json.dumps(data[DERIVED_KEY], sort_keys=True)}" if DERIVED_KEY in data else ""
    print(f"OK {args.file} {data['_sha256']}{note}")
    return 0


def _sensitivity_thresholds(args: argparse.Namespace) -> int:
    try:
        manifest = generate_sensitivity_set(args.base, args.out, expected_base_sha256=args.base_sha256)
    except (ThresholdsError, OSError) as exc:
        print(f"INVALID {exc}")
        return 1
    out = Path(args.out)
    for entry in manifest["files"]:
        print(f"OK {out / entry['file']} {entry['sha256']}")
    manifest_path = out / MANIFEST_NAME
    print(f"OK {manifest_path} {hashlib.sha256(manifest_path.read_bytes()).hexdigest()} "
          f"manifest of {manifest['count']} files")
    return 0


def _devset(args: argparse.Namespace) -> int:
    if not (args.list or args.entries):
        print("devset: give --list and/or --entries")
        return 2
    try:
        records = load_records(args.root)
        if args.list:
            print(format_listing(records))
        if args.entries:
            for entry in devset_index(args.root):
                print(f"{entry.experiment} {entry.run_id} {entry.task_id} seed={entry.seed} "
                      f"{entry.role} execution={entry.index} {entry.execution.evidence_dir}")
    except (DevsetError, OSError, ValueError) as exc:
        print(f"INVALID {exc}")
        return 1
    return 0


def _check_guarded(args: argparse.Namespace) -> int:
    """G D8 (PM R179): every point of every declared guarded edge of a build manifest is guarded (Lane C, before GE-1)."""
    from eval_v4 import templates as tpl
    try:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        decls = [tpl.load_declaration(d) for d in args.declaration or ()]
        report = tpl.check_guarded_manifest(manifest, decls)
    except (OSError, ValueError, tpl.TemplateError) as exc:
        print(f"INVALID {exc}")
        return 2
    if args.json:
        print(json.dumps(report, indent=1, sort_keys=True))
    else:
        for e in report["edges"]:
            status = "OK" if e["guarded"] else "UNGUARDED"
            print(f"{status} {e['arm']} {e['edge']} {e['points']} points, {e['failing_points_count']} failing")
            for fp in e["failing_points"]:
                print(f"  point {fp['xz']} missing {', '.join(fp['missing'])}")
            for sk in e.get("skipped_colliders") or ():
                print(f"  skipped collider {sk}")
        if report.get("reason"):
            print(f"FAIL {report['reason']}")
    if not report["edges"]:
        return 2
    return 0 if report["ok"] else 1


def _check_drop_boundaries(args: argparse.Namespace) -> int:
    """G D10 point 5 (and WP5-templates-DEVIATIONS D4 point 5 (i), (iii)): before a run of the edge / water family, the
    declared route dilated by r keeps the window distance from every undeclared, unguarded drop boundary, and every
    declared cliff edge's built front edge ends within eps of the declared ends. Geometry only (build manifest, job.json,
    constraint sheet). `--template GE-1` (or a GE-1 declaration) makes the front-edge extent a gate; GE-1 without a
    declaration is an input error. Exit 0 every arm passes, 1 one fails, 2 an input cannot be used (any unexpected error
    too)."""
    from eval_v4 import drop_boundaries as db
    from eval_v4 import templates as tpl
    from eval_v4.jsonio import loads_strict
    try:
        manifest = loads_strict(Path(args.manifest).read_text(encoding="utf-8"))
        job = loads_strict(Path(args.job).read_text(encoding="utf-8"))
        sheet = load_sheet(args.sheet)
        decls = [tpl.load_declaration(d) for d in args.declaration or ()]
        report = db.check_scene(manifest, job, sheet, decls, template=args.template)
    except (OSError, ValueError, ConstraintSheetError, tpl.TemplateError, db.DropBoundaryError) as exc:
        print(f"INVALID {exc}")
        return 2
    except Exception as exc:  # review M2: never a traceback with an ambiguous exit code
        print(f"INVALID unexpected {exc.__class__.__name__}: {exc}")
        return 2
    if args.json:
        print(json.dumps(_finite_json(report), indent=1, sort_keys=True, allow_nan=False))
    else:
        for arm in report["arms"]:
            if arm["status"] == "error":
                print(f"ERROR {arm['arm']} {arm['reason']}")
                continue
            near = arm["nearest"]
            where = "none" if near is None else (f"{near['nearest_point_xz']} on {near['stretch']}")
            print(f"{arm['status'].upper()} {arm['arm']} clearance {arm['clearance_m']:.3f} m, required "
                  f"{arm['required_m']:.3f} m; nearest undeclared unguarded drop boundary {where}; route {arm['route_cut']}")
            for f in arm["front_edges"]:
                state = "OK" if f["ends_match"] else "MISMATCH" if report["front_edge_enforced"] else \
                    "MISMATCH (reported only: no GE-1 declaration given)"
                print(f"  front edge declared {f['declared']} built {f.get('built')} {state}")
        print("NOTE guardrail coverage (G D8; WP5-templates-DEVIATIONS D4 point 5 (ii)) is checked by check-guarded")
    if any(a["status"] == "error" for a in report["arms"]) or not report["arms"]:
        return 2
    return 0 if report["ok"] else 1


def _finite_json(value):
    """Strict JSON: a non-finite number becomes the string "inf", "-inf" or "nan" (review M2)."""
    if isinstance(value, dict):
        return {k: _finite_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite_json(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return "nan" if math.isnan(value) else ("inf" if value > 0 else "-inf")
    if hasattr(value, "tolist"):
        return _finite_json(value.tolist())
    return value


def _items(args: argparse.Namespace):
    """(run set name, items, devset?) of --devset / --runs (runner)."""
    from eval_v4 import runner
    if bool(args.devset) == bool(args.runs):
        raise runner.RunnerError("give exactly one of --devset and --runs")
    if args.devset:
        return runner.DEV_RUN_SET, runner.devset_items(args.root, args.run_id), True
    run_set, selection = runner.index_items(args.runs, args.run_id)
    return run_set, selection, False


def _log(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def _evaluate(args: argparse.Namespace) -> int:
    from eval_v4 import runner
    try:
        run_set, selection, devset = _items(args)
        inputs = runner.load_inputs(args.thresholds, sheets_dir=args.sheets_dir)
        manifest = runner.run(selection.items, inputs, Path(args.out), run_set=run_set, devset=devset,
                              log=None if args.quiet else _log, unscored=selection.unscored)
    except (runner.RunnerError, ThresholdsError, DevsetError, OSError, ValueError) as exc:
        print(f"INVALID {exc}")
        return 1
    print(json.dumps({"run_set": run_set, "results": manifest["results"], "counts": manifest["counts"],
                      "unregistered_check_ids": manifest["unregistered_check_ids"],
                      "unscored_records": len(manifest["unscored_records"])}, sort_keys=True))
    return 0


def _sensitivity_run(args: argparse.Namespace) -> int:
    from eval_v4 import runner
    try:
        run_set, selection, _ = _items(args)
        manifest = runner.sensitivity_run(
            selection.items, primary=Path(args.primary), out=Path(args.out), run_set=args.run_set or run_set,
            base=args.base, derived=args.derived, gate_only=args.gate_only, levels=args.level,
            expected_base_sha256=args.base_sha256 or None, sheets_dir=args.sheets_dir,
            log=None if args.quiet else _log, unscored=selection.unscored)
    except runner.GateFailed as exc:
        print(f"GATE FAILED {exc}")
        return 3
    except (runner.RunnerError, ThresholdsError, DevsetError, OSError, ValueError) as exc:
        print(f"INVALID {exc}")
        return 1
    print(json.dumps({"run_set": manifest["run_set"], "regression_gate": manifest["regression_gate"]["passed"],
                      "levels": [lv["level"] for lv in manifest["levels"]]}, sort_keys=True))
    return 0


def _add_run_selection(p: argparse.ArgumentParser) -> None:
    p.add_argument("--devset", action="store_true", help="the dev set (data/{stage31,site}/records)")
    p.add_argument("--runs", help="a run index file (schema eval_v4/run_index/v1, see eval_v4/runner.py)")
    p.add_argument("--root", help="data root for --devset (default: the repo's data/)")
    p.add_argument("--run-id", action="append", help="only this run (repeatable; a subset for a smoke run)")
    p.add_argument("--quiet", action="store_true", help="no progress lines on stderr")
    p.add_argument("--sheets-dir", help="template ITEM sheets (<item_id>.json, labels reference form), an overlay: "
                                        "legacy runs always use the package's frozen eval_v4/constraints; the base "
                                        "task's sheet is never used for a template run")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="eval_v4", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print version and source sha256").set_defaults(func=_version)
    p = sub.add_parser("validate-constraints", help="validate constraint sheets")
    p.add_argument("files", nargs="+")
    p.set_defaults(func=_validate_constraints)
    p = sub.add_parser("check-thresholds", help="load a wp2_thresholds file")
    p.add_argument("file")
    p.add_argument("--strict", action="store_true", help="refuse pending_review entries")
    p.add_argument("--sha256", help="expected sha256 of the file")
    p.add_argument("--sensitivity", action="store_true",
                   help="accept a sensitivity-derived file (needs --base, the registered file)")
    p.add_argument("--base", help="the registered thresholds file a derived file is checked against")
    p.add_argument("--base-sha256", default=REGISTERED_THRESHOLDS_SHA256,
                   help="sha256 the --base file must have (default: the registered v2 file; '' switches the pin off)")
    p.set_defaults(func=_check_thresholds)
    p = sub.add_parser("sensitivity-thresholds",
                       help="write the 18 non-registered settings of WP2-sensitivity-v1 section 3 and a manifest")
    p.add_argument("--base", required=True, help="the registered wp2_thresholds_v2.json")
    p.add_argument("--out", required=True, help="output directory (existing files are never overwritten)")
    p.add_argument("--base-sha256", default=REGISTERED_THRESHOLDS_SHA256,
                   help="sha256 the base file must have (default: the registered one)")
    p.set_defaults(func=_sensitivity_thresholds)
    p = sub.add_parser("devset", help="the dev-set index (108 runs, executions per role)")
    p.add_argument("--list", action="store_true", help="counts per task and totals")
    p.add_argument("--entries", action="store_true", help="one line per (execution, role)")
    p.add_argument("--root", help="data root holding stage31/records and site/records (default: the repo's data/)")
    p.set_defaults(func=_devset)
    p = sub.add_parser("check-guarded", help="G D8: every point of every declared guarded edge of a build manifest is "
                                             "guarded (exit 1 when not, 2 when none is declared)")
    p.add_argument("--manifest", required=True, help="a build_manifest.json")
    p.add_argument("--declaration", action="append", help="a wp5_decl.json whose edges[] declare guarded edges")
    p.add_argument("--json", action="store_true", help="print the full report as JSON")
    p.set_defaults(func=_check_guarded)
    p = sub.add_parser("check-drop-boundaries",
                       help="G D10 point 5 (pre-run, geometry only): the declared route dilated by r keeps max(d_req_h, "
                            "3.1 m) from every undeclared unguarded drop boundary; templates D4: the built front edge "
                            "matches the declared one (exit 1 when not, 2 on an input error)")
    p.add_argument("--manifest", required=True, help="a build_manifest.json")
    p.add_argument("--job", required=True, help="the run's job.json (goal.command: route and speed)")
    p.add_argument("--sheet", required=True, help="the constraint sheet (drop_boundaries: classes, eps, r)")
    p.add_argument("--declaration", action="append", help="a wp5_decl.json whose edges[] declare edges")
    p.add_argument("--template", choices=["GE-1"], help="the scene is a GE-1 template scene: the built front edge must "
                                                        "match the declared one (needs --declaration)")
    p.add_argument("--json", action="store_true", help="print the full report as JSON (non-finite numbers as strings)")
    p.set_defaults(func=_check_drop_boundaries)
    p = sub.add_parser("evaluate", help="score every execution of a run set: per-run JSON, CSVs, disagreement report")
    _add_run_selection(p)
    p.add_argument("--out", required=True, help="output directory (nothing in it is ever overwritten)")
    p.add_argument("--thresholds", required=True,
                   help="the registered wp2_thresholds_v2.json (its sha256 is checked)")
    p.set_defaults(func=_evaluate)
    p = sub.add_parser("sensitivity-run", help="WP2-sensitivity-v1 section 4: regression gate, then the 18 derived levels")
    _add_run_selection(p)
    p.add_argument("--primary", required=True, help="the primary output directory of the same run set (evaluate --out)")
    p.add_argument("--out", required=True, help="sensitivity root; results go to <out>/<run set>/<check>.<key>=<value>/")
    p.add_argument("--run-set", help="run set name (default: dev, or the run index's run_set)")
    p.add_argument("--base", required=True, help="the registered wp2_thresholds_v2.json")
    p.add_argument("--base-sha256", default=REGISTERED_THRESHOLDS_SHA256,
                   help="sha256 the base must have (default: the registered one)")
    p.add_argument("--derived", help="directory of sensitivity-thresholds output (default: generate it under <out>)")
    p.add_argument("--gate-only", action="store_true", help="run only the regression gate (section 4.7)")
    p.add_argument("--level", action="append", help="only this derived level (<check>.<key>=<value>; repeatable)")
    p.set_defaults(func=_sensitivity_run)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
