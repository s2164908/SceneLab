"""CLI of the eval_v4 adapters (see tools/eval_v4_adapters/convert.py). Prints paths, counts and sha256 only: never a
verdict value (ruling W10-2)."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from eval_v4.devset import DevsetError
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp4 as W
from tools.eval_v4_adapters import wp5 as W5
from tools.eval_v4_adapters import wp6 as W6
from tools.eval_v4_adapters import wp17s2 as W17


def _converter(args) -> dict | None:
    state = C.git_state()
    if state.get("dirty") is not False and not args.allow_dirty:
        print(f"error: the converter's repository is dirty or unknown ({state}); commit first or pass --allow-dirty",
              file=sys.stderr)
        return None
    return state


def _out_dir(args) -> Path | None:
    """<out_root>/<batch>, refused before anything is built when it exists (the writers refuse it again)."""
    out_dir = Path(args.out_root) / args.batch
    if os.path.lexists(out_dir):
        print(f"error: {out_dir} exists: refusing to overwrite", file=sys.stderr)
        return None
    return out_dir


def _data_root(args) -> tuple[bool, str | None]:
    """(ok, --data-root): another dev-set data root than eval_v4's data/ only with --allow-test-data-root."""
    if args.data_root is not None and not args.allow_test_data_root:
        print("error: --data-root is for tests only (the dev records are eval_v4's data/); pass "
              "--allow-test-data-root to use it", file=sys.stderr)
        return False, None
    return True, args.data_root


def _report(out_dir: Path, manifest: dict) -> None:
    """Paths, sha256 and counts (flat counts, then one-level count tables such as by experiment); never a verdict."""
    print(f"wrote {out_dir}")
    for idx in manifest["indices"]:
        print(f"  {idx['file']}  run_set {idx['run_set']}  records {idx['records']}  sha256 {idx['sha256']}")
    print(f"  {C.MANIFEST_NAME}  sha256 {C.sha256_file(out_dir / C.MANIFEST_NAME)}")
    counts = manifest["counts"]
    tables = [f"{k.replace('_', ' ')} " + (", ".join(f"{a} {b}" for a, b in v.items()) or "none")
              for k, v in counts.items()
              if isinstance(v, dict) and not any(isinstance(x, dict) for x in v.values())]
    print("  counts " + ", ".join(f"{k} {v}" for k, v in counts.items() if not isinstance(v, dict))
          + "".join(f"; {t}" for t in tables))


def _results(args) -> int:
    converter, out_dir = _converter(args), _out_dir(args)
    if converter is None or out_dir is None:
        return 2
    batch = C.build_batch(args.kind, args.results, C.task_infos(), batch=args.batch, items_path=args.items,
                          manifest_path=args.evidence_manifest)
    manifest = C.write_batch(batch, out_dir, converter=converter)
    _report(out_dir, manifest)
    return 0


def _wp10(args) -> int:
    converter, out_dir = _converter(args), _out_dir(args)
    if converter is None or out_dir is None:
        return 2
    manifest = C.write_wp10(args.parents_results, args.parents_batch, out_dir, converter=converter)
    _report(out_dir, manifest)
    return 0


def _wp4(args) -> int:
    ok, root = _data_root(args)
    converter, out_dir = _converter(args), _out_dir(args)
    if not ok or converter is None or out_dir is None:
        return 2
    batch = W.build_batch(args.phase, args.input, batch=args.batch, root=root)
    _report(out_dir, W.write_batch(batch, out_dir, converter=converter))
    return 0


def _wp5(args) -> int:
    ok, root = _data_root(args)
    converter, out_dir = _converter(args), _out_dir(args)
    if not ok or converter is None or out_dir is None:
        return 2
    batch = W5.build_batch(args.input, args.sheets_dir, batch=args.batch, tasks=C.task_infos(root))
    _report(out_dir, W5.write_batch(batch, out_dir, converter=converter))
    print(f"  item sheets {batch.sheets['dir']}  SHA256SUMS sha256 {batch.sheets['sha256sums_sha256']}")
    return 0


def _wp6(args) -> int:
    ok, root = _data_root(args)
    converter, out_dir = _converter(args), _out_dir(args)
    if not ok or converter is None or out_dir is None:
        return 2
    batch = W6.build_batch(args.export, args.other_export, batch=args.batch, tasks=C.task_infos(root), root=root)
    _report(out_dir, W6.write_batch(batch, out_dir, converter=converter))
    return 0


def _wp17s2(args) -> int:
    ok, root = _data_root(args)
    converter, out_dir = _converter(args), _out_dir(args)
    if not ok or converter is None or out_dir is None:
        return 2
    batch = W17.build_batch(args.export, args.other_export, batch=args.batch, tasks=C.task_infos(root), root=root)
    _report(out_dir, W17.write_batch(batch, out_dir, converter=converter))
    return 0


def _check(args) -> int:
    ok, root = _data_root(args)
    if not ok:
        return 2
    for published in args.published:
        counts = C.identity_check(published, root=root)
        print(f"identical {published}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m tools.eval_v4_adapters", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("results", help="convert one Lane C results.json (every row) into records + run indices")
    p.add_argument("--kind", required=True, choices=C.KINDS)
    p.add_argument("--results", required=True, help="results.json (isarc27-v4-run-results/v1)")
    p.add_argument("--items", help="Lane C's item definitions to cross-check (mutants manifest.json or items.json)")
    p.add_argument("--evidence-manifest", default=None,
                   help="kind wp8-v2 only (required): Lane C's WP8-v2 export/evidence-manifest.json, the run_ids")
    p.add_argument("--batch", required=True, help="output batch name (a directory under --out-root)")
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--allow-dirty", action="store_true", help="convert from an uncommitted converter (tests only)")
    p.set_defaults(func=_results)
    p = sub.add_parser("wp10", help="the WP10 combined run indices: 108 dev-set runs + the 8 WP1 parents (D1)")
    p.add_argument("--parents-results", required=True, help="the WP1 batch1 raw-parents results.json")
    p.add_argument("--parents-batch", required=True, help="the converted parents batch directory")
    p.add_argument("--batch", required=True)
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(func=_wp10)
    p = sub.add_parser("wp4", help="WP4 rebuild launches (Lane E wp4-before / wp4-after): the counted launches as "
                                   "legacy records of the dev run_ids, one run index per (round, experiment)")
    p.add_argument("--phase", required=True, choices=sorted(W.PHASES))
    p.add_argument("--input", required=True, help="the phase directory (launches.csv, launches/, the phase manifest)")
    p.add_argument("--batch", required=True)
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--data-root", default=None, help="dev-set data root (default: eval_v4's data/; tests only)")
    p.add_argument("--allow-test-data-root", action="store_true", help="accept --data-root (tests only)")
    p.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(func=_wp4)
    p = sub.add_parser("wp5", help="a WP5 template batch (Lane C v4/wp5-*, e.g. F-PX1): records + one eval_v4 template "
                                   "run index per seed (experiment wp5), every entry bound with its item sheet")
    p.add_argument("--input", required=True, help="the batch directory (items/items.json, raw/results.json, "
                                                   "run_info.json, raw/<item>/s<seed>-l1/)")
    p.add_argument("--sheets-dir", required=True, help="the frozen item sheets (<item_id>.json + SHA256SUMS)")
    p.add_argument("--batch", required=True)
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--data-root", default=None, help="dev-set data root (default: eval_v4's data/; tests only)")
    p.add_argument("--allow-test-data-root", action="store_true", help="accept --data-root (tests only)")
    p.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(func=_wp5)
    p = sub.add_parser("wp6", help="the WP6 rerun (Lane C's 27 cells): normal runs indexed in place, a run ended by the "
                                   "reachability hook given a record synthesized from its evidence launch; one run "
                                   "index per experiment")
    p.add_argument("--export", required=True, help="Lane C's export (isarc27-v4-wp6-runs/v1): one row per attempt")
    p.add_argument("--other-export", action="append", default=[],
                   help="another batch's export (e.g. the smoke batch), only for the disjointness check; repeatable")
    p.add_argument("--batch", default=W6.DEFAULT_BATCH)
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--data-root", default=None, help="dev-set data root (default: eval_v4's data/; tests only)")
    p.add_argument("--allow-test-data-root", action="store_true", help="accept --data-root (tests only)")
    p.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(func=_wp6)
    p = sub.add_parser("wp17s2", help="WP17 s2 (Lane C's 21 runs i27-s2-w4 ... w10, PM R308): the wp6 conversion of an "
                                      "export of the WP6 layout, task infos from the base task i27-s2-w1")
    p.add_argument("--export", required=True, help="Lane C's export (isarc27-v4-wp17s2-runs/v1): one row per attempt")
    p.add_argument("--other-export", action="append", default=[],
                   help="another batch's export (e.g. WP6's), only for the disjointness check; repeatable")
    p.add_argument("--batch", default=W17.DEFAULT_BATCH)
    p.add_argument("--out-root", default=str(C.OUT_ROOT))
    p.add_argument("--data-root", default=None, help="dev-set data root (default: eval_v4's data/; tests only)")
    p.add_argument("--allow-test-data-root", action="store_true", help="accept --data-root (tests only)")
    p.add_argument("--allow-dirty", action="store_true")
    p.set_defaults(func=_wp17s2)
    p = sub.add_parser("check", help="rebuild published batches in memory and compare every record and index byte "
                                     "for byte with the files and their MANIFEST sha256")
    p.add_argument("published", nargs="+", help="a published batch directory")
    p.add_argument("--data-root", default=None, help="dev-set data root (default: eval_v4's data/; tests only)")
    p.add_argument("--allow-test-data-root", action="store_true", help="accept --data-root (tests only)")
    p.set_defaults(func=_check)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (C.AdapterError, DevsetError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
