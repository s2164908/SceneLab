"""One-off exporter: the Stage 3.1 adversarial record into ``data/stage31/adversarial.json``.

Reads ``ADVERSARIAL_SOURCE`` (read only) and copies it byte for byte once three things hold: its sha256
is ``RECORD_SHA256``, the ``commit.txt`` next to it names ``STAGE31_REF``, and
``analysis.execution.adversarial_summary`` (the check ``make_all`` repeats) accepts it against the
committed gate record and ``data/stage31/adversarial_closure.json``. It is registered in
``data/MANIFEST.json`` with ``STAGE31_REF`` as ``ref``. Nothing is written when a check fails.
Not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Final

from analysis.execution import ADVERSARIAL_SOURCE, adversarial_summary
from analysis.export_pilot_design import REPO_SLUG, STAGE31_REF
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path(ADVERSARIAL_SOURCE)
RECORD_SHA256: Final = "4cb6584148d65c30ce642054124894f18ac015675c4b38c79ec7174cb8035a4c"
OUTPUT: Final = "data/stage31/adversarial.json"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    stage31 = args.root / "data/stage31"
    try:
        data = args.source.read_bytes()
        if _sha256(data) != RECORD_SHA256:
            raise ValueError(f"{args.source}: sha256 {_sha256(data)}, expected {RECORD_SHA256}")
        commit = (args.source.parent / "commit.txt").read_text(encoding="utf-8").strip()
        if commit != STAGE31_REF:
            raise ValueError(f"commit.txt names {commit}, expected {STAGE31_REF}")
        gate = json.loads((stage31 / "gate_record.json").read_text(encoding="utf-8"))
        closure = json.loads((stage31 / "adversarial_closure.json").read_text(encoding="utf-8"))
        adversarial_summary(gate, json.loads(data), closure)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"export_adversarial: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT
    out.write_bytes(data)
    manifest = args.root / "data/MANIFEST.json"
    add_entry(manifest, out, repo=REPO_SLUG, ref=STAGE31_REF, original_path=str(args.source))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
