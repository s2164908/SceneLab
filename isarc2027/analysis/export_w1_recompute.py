"""One-off exporter: Lane C's read-only compile-fidelity recompute of the W1 site cells (R22) into
``data/site/w1-fidelity-recompute.json``.

Reads ``/mnt/cold/scenelab-isarc27/site/w1-fidelity-recompute.json`` (read only) and copies it byte for
byte after ``analysis.site.recompute_summary`` has checked it against the exported run
(``data/site/readout.json`` and ``records/``): the run's ledger, each execution of the capability-2 W1
cells once, and the same candidate, purpose, verifier error, recorded compile fidelity and goal as
the record. It is registered in ``data/MANIFEST.json`` with the recompute's ``git_head`` as ``ref``.
Not part of ``make_all`` (which repeats the check).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Final

from analysis.execution import load_records
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry
from analysis.site import SiteTableError, recompute_summary

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/site/w1-fidelity-recompute.json")
OUTPUT: Final = "data/site/w1-fidelity-recompute.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    site = args.root / "data/site"
    try:
        data = args.source.read_bytes()
        doc = json.loads(data)
        readout = json.loads((site / "readout.json").read_text(encoding="utf-8"))
        recompute_summary(doc, readout, load_records(site / "records"))
        ref = doc["provenance"]["git_head"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        kind = "" if isinstance(error, SiteTableError) else f"{type(error).__name__}: "
        print(f"export_w1_recompute: {kind}{error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    out.write_bytes(data)
    add_entry(args.root / "data/MANIFEST.json", out, repo=REPO_SLUG, ref=ref, original_path=str(args.source))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
