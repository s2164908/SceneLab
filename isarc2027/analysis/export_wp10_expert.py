"""The WP10 import (registered for 12/01, run after WP10-expert-DEVIATIONS D10) under D8 (A48) and the early close D9
(A49): run by hand, not part of ``make_all``.

    uv run python -m analysis.export_wp10_expert --counts <the PM's counts.json> \\
        [--registration-dir DIR] [--verdicts FILE] [--renders FILE] [--root DIR]

Fewer submissions came in time than §7.3 requires; nothing of them is reported or coded (D8 items 1, 2).  This reads neither the
response CSV nor ``key_sealed.json`` (D8 items 4, 6, 7; the PM keeps both); it writes the four counts of D8 item 3 and
the sampling totals, which come from the registration (PM R383 item 3).  Steps, every one refusing (exit 1, nothing
written) on a mismatch:

1. ``counts.json``, given by the PM (``--counts``): ``analysis.wp10_expert.check_counts``.  The D8 item 5 gate comes
   first: ``on_time`` >= 3 means D8 does not apply, exit 3, nothing written.  The other hard stops are a count that is
   not a whole number >= 0, withdrew > agreed, a schema or provenance error, and (A49; WP10-expert-DEVIATIONS D9: the
   user closed the form early, before the registered cutoff X5) ``form_closed_at`` missing or not a timestamp with an
   offset, later than X5, later than ``counted_at``, or any late submission (exit 1).  Counts that do not add up
   (on_time + late > agreed - withdrew) and a count made before the form was closed are warnings (PM R384 2); so is a
   ``form_closed_at`` or ``counted_at`` later than the moment of the import (the clock is read here, in ``build``, and
   only here; ``now`` is injectable for tests).  The import goes on and records them in ``sampling.json``
   ``counts_check`` (the clock-based ones under ``import_warnings``, with the moment used as ``import_now``, so that
   make_all recomputes them exactly without a clock); counts.json itself is copied byte for byte.
2. ``WP10-expert-DEVIATIONS.md`` under ``--registration-dir``: its first bytes must be the file through D8
   (``PINS.deviations_prefix_*``); every entry the counts name in ``provenance.registration_entries`` must be a
   heading of the file (the entries the PM appended after the early close, D9 and D10, included); the whole file's
   sha256 is recorded.
3. ``WP3-analysis-DEVIATIONS.md``: D15's count table is parsed from the file's first ``wp3_old.D15_BYTES`` bytes,
   which must have ``wp3_old.D15_SHA256`` (``analysis.wp10_expert.parse_d15_table``).
4. The unsealed verdicts file (``--verdicts``, Lane A's own export, pinned): WP10's layers (§3.3) by stratum and
   source (the sources of table V and the parents of Table 2, from this repository's ``data/derived/review_v1.json``)
   must be D15's layer column; Table 3's eval_v4 must be the file's v1.0 verdict run by run on source (a) and the
   parents (``wp3_old.check_eval_v4_is_wp10s``).
5. The sampler's renders file (``--renders``, pinned): every layer run's ``render_status`` must be ``ok``, so no
   disagreement run was unrenderable (§3.5; D4 records all ``ok``); otherwise the count would need the key: refused.
6. Written to ``<root>/data/v4/wp10_counts/``: ``counts.json`` (the PM's bytes, unchanged), ``sampling.json`` (the
   parsed table with every pin and check, and the counts check with its warnings) and ``wp10_verdicts.json`` (the
   verdicts file's bytes), all three in ``data/MANIFEST.json`` with their sha256.  Where the PM's file came from is
   not recorded (only its in-repo path and sha256), so no directory name of the PM's enters the repository.  Then
   ``make_all`` (twice) gives the macros and tables; a warning prints in table Y and the supplement's build report.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis import wp3_old
from analysis import wp10_expert as we
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
VERDICTS_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/lane-a/wp10/wp10_verdicts.json")
RENDERS_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp10/intake-v2/wp10_renders.json")
REVIEW_JSON: Final = "data/derived/review_v1.json"
COUNTS_IN_REPO: Final = f"data/{we.DATA_DIR}/{we.COUNTS_FILE}"  # the only path of the PM's file the repo records (A48 N4)
REF: Final = ("WP10 human review after WP10-expert-DEVIATIONS D8 (WP10-expert-v1), the form closed early (D9): the four "
              "counts, the close and the sampling totals, imported by analysis/export_wp10_expert.py (A48, A49)")
EXIT_REFUSED: Final = 1
EXIT_D8_NOT_APPLICABLE: Final = 3


class Wp10ImportError(ValueError):
    """An input does not have its pin, or does not fit the registration."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path, what: str) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError as error:
        raise Wp10ImportError(f"{what}: cannot read {path} ({error.strerror})") from None


def _pinned(path: Path, what: str, pin: str) -> bytes:
    data = _read(path, what)
    if _sha(data) != pin:
        raise Wp10ImportError(f"{what}: {path} has sha256 {_sha(data)}, not the pinned {pin}")
    return data


def _json(data: bytes, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise Wp10ImportError(f"{what}: not JSON ({error})") from None


def wp10_deviations(raw: bytes, entries: Sequence[int]) -> dict:
    """WP10-expert-DEVIATIONS.md: the prefix through D8 checked, the entries the counts rest on present."""
    head = we.PINS.deviations_prefix_bytes
    if len(raw) < head or _sha(raw[:head]) != we.PINS.deviations_prefix_sha256:
        raise Wp10ImportError(f"WP10-expert-DEVIATIONS.md: does not start with the file through D8 ({head} bytes, "
                              f"sha256 {we.PINS.deviations_prefix_sha256})")
    present = we.deviation_entries(raw.decode("utf-8"))
    missing = [f"D{n}" for n in entries if n not in present]
    if missing:
        raise Wp10ImportError(f"WP10-expert-DEVIATIONS.md: counts.json rests on {missing}, which the file does not have "
                              "(the PM appends them after D8, as D10 was, before the import)")
    return {"file": we.DEVIATIONS_FILE, "through": "D8", "prefix_bytes": head,
            "prefix_sha256": we.PINS.deviations_prefix_sha256, "sha256_at_import": _sha(raw), "bytes_at_import": len(raw),
            "entries_used": [f"D{n}" for n in entries]}


def wp3_deviations(raw: bytes) -> tuple[dict, dict]:
    """(D15's count table, the pin record) from WP3-analysis-DEVIATIONS.md, read through D15's prefix."""
    parsed = we.parse_d15_table(raw, wp3_old.D15_BYTES, wp3_old.D15_SHA256)
    return parsed, {"file": wp3_old.DEVIATIONS_FILE, "entry": "D15", "prefix_bytes": wp3_old.D15_BYTES,
                    "prefix_sha256": wp3_old.D15_SHA256, "sha256_at_import": _sha(raw), "bytes_at_import": len(raw)}


def check_renders(raw: bytes, layers: Mapping[str, Mapping]) -> int:
    """The unrenderable disagreement runs (WP10-expert-v1 §3.5): 0 when every layer run's ``render_status`` is ``ok``;
    otherwise how many were skipped at their turn is in the key only, so refused."""
    doc = _json(raw, "renders file")
    if not isinstance(doc, Mapping) or not isinstance(doc.get("rows"), list):
        raise Wp10ImportError("renders file: no rows")
    status = {r.get("run_id"): r.get("render_status") for r in doc["rows"] if isinstance(r, Mapping)}
    missing = sorted(r for r in layers if r not in status)
    if missing:
        raise Wp10ImportError(f"renders file: no row for the layer runs {missing}")
    bad = sorted(r for r in layers if status[r] != "ok")
    if bad:
        raise Wp10ImportError(f"renders file: layer runs whose render_status is not ok: {bad}; whether they were "
                              "skipped at their turn is in key_sealed only (§3.5): refused, ask the PM")
    return 0


def build(args: argparse.Namespace, now: _dt.datetime | None = None) -> tuple[bytes, dict, bytes]:
    """(counts.json bytes, sampling.json document, verdicts file bytes); refuses with ``Wp10ImportError`` /
    ``Wp10ExpertError`` (``D8NotApplicable`` for the D8 item 5 gate).  ``now``: the moment of the import (tz-aware;
    the clock, UTC, when not given), for the future-time warning of ``check_counts``."""
    counts_raw = _read(args.counts, "counts.json")
    now = _dt.datetime.now(_dt.UTC) if now is None else now
    counts = we.check_counts(_json(counts_raw, "counts.json"), now=now)
    reg = args.registration_dir
    wp10_dev = wp10_deviations(_read(reg / we.DEVIATIONS_FILE, we.DEVIATIONS_FILE), counts["entries"])
    d15, wp3_dev = wp3_deviations(_read(reg / wp3_old.DEVIATIONS_FILE, wp3_old.DEVIATIONS_FILE))
    verdicts_raw = _pinned(args.verdicts, "verdicts file", we.PINS.verdicts)
    rows = we.verdict_rows(verdicts_raw)
    review = _json(_read(args.root / REVIEW_JSON, REVIEW_JSON), REVIEW_JSON)
    w = review["wp3_old_runs"]
    parents = wp3_old.parent_verdicts(review["wp1_batch1"])
    layers = wp3_old.layer_sources(w, rows, parents)
    we.cross_check_layers(d15["table"], wp3_old.layer_sizes(layers))
    wp3_old.check_eval_v4_is_wp10s(w, rows, parents)
    renders_raw = _pinned(args.renders, "renders file", we.PINS.renders)
    unrenderable = check_renders(renders_raw, layers)
    sampling = {
        "schema": we.SAMPLING_SCHEMA,
        "tool": "analysis/export_wp10_expert.py",
        "counts_check": we.counts_check_record(counts),
        "d15": d15,
        "renders": {"sha256": _sha(renders_raw), "unrenderable_layer_runs": unrenderable,
                    "rule": "every layer run's render_status is ok (WP10-expert-v1 3.5; WP10-expert-DEVIATIONS D4)"},
        "checks": {
            "layers": "D15's layer column = WP10's layers recomputed from the verdicts file, by stratum and source",
            "eval_v4": "Table 3's eval_v4 = the verdicts file's v1.0 overall, run by run on source (a) and the 8 "
                       "parents (infeasible_for_robot a failure; not_evaluable on both sides or neither)",
        },
        "inputs": {
            "counts": {"path": COUNTS_IN_REPO, "sha256": _sha(counts_raw), "bytes": len(counts_raw)},
            "wp10_deviations": wp10_dev,
            "wp3_deviations": wp3_dev,
            "verdicts": {"sha256": _sha(verdicts_raw), "bytes": len(verdicts_raw)},
            "review_v1": {"sha256": _sha((args.root / REVIEW_JSON).read_bytes()),
                          "used": "wp3_old_runs (the sources of table V) and wp1_batch1 (the parents)"},
        },
    }
    return counts_raw, sampling, verdicts_raw


def main(argv: Sequence[str] | None = None, now: _dt.datetime | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--counts", type=Path, required=True, help="the PM's counts.json (D8 item 3)")
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    parser.add_argument("--verdicts", type=Path, default=VERDICTS_DEFAULT, help="Lane A's unsealed wp10_verdicts.json")
    parser.add_argument("--renders", type=Path, default=RENDERS_DEFAULT, help="the sampler's renders file (v2)")
    args = parser.parse_args(argv)
    try:
        counts_raw, sampling, verdicts_raw = build(args, now=now)  # build reads the clock when now is None
        check = sampling["counts_check"]
        for warning in (*check["warnings"], *check[we.IMPORT_WARNINGS]):
            print(f"export_wp10_expert: warning: {warning}", file=sys.stderr)
    except we.D8NotApplicable as error:
        print(f"export_wp10_expert: {error}", file=sys.stderr)
        return EXIT_D8_NOT_APPLICABLE
    except (ValueError, KeyError, TypeError, OSError) as error:  # Wp10ImportError, Wp10ExpertError, Wp3OldError
        print(f"export_wp10_expert: refused: {error}", file=sys.stderr)
        return EXIT_REFUSED
    out = args.root / "data" / we.DATA_DIR
    out.mkdir(parents=True, exist_ok=True)
    (out / we.COUNTS_FILE).write_bytes(counts_raw)
    (out / we.VERDICTS_FILE).write_bytes(verdicts_raw)
    (out / we.SAMPLING_FILE).write_text(
        json.dumps(sampling, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8",
        newline="\n")
    origins = {we.COUNTS_FILE: f"{COUNTS_IN_REPO}: given by the PM, checked by analysis/export_wp10_expert.py",
               we.SAMPLING_FILE: "made by analysis/export_wp10_expert.py from the count table of "
                                 "WP3-analysis-DEVIATIONS D15 (prefix-pinned) and the verdicts file",
               we.VERDICTS_FILE: f"byte copy of {args.verdicts} (Lane A's unsealed export)"}
    for name in we.FILES:
        add_entry(args.root / "data/MANIFEST.json", out / name, repo=REPO_SLUG, ref=REF, original_path=origins[name],
                  extra={"note": "no response content (WP10-expert-DEVIATIONS D8 items 1, 2): four counts, the "
                                 "moment the form was closed early (D9) and the registered sampling counts only"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
