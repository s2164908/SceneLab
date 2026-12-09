"""Write the registered WP10 form columns (``analysis.wp10.expected_columns``) as JSON, for D to diff the form
builder's question snapshot against (PM R165 item 7).

    uv run python -m analysis.export_wp10_columns [--out PATH] [--n-pages M]

Default output ``/mnt/cold/scenelab-isarc27/lane-a/wp10/expected_columns.json``, M = 10.  The file is UTF-8,
deterministic (same bytes for the same code and M): a ``header`` object (schema, registration id and sha256,
M), then ``columns``, the CSV columns in form order, each with its id, the exact header text the reader expects
(typographic quotes are folded to ASCII when reading, nothing else) and, for single-choice items, the exact option
texts.  Not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Final

from analysis import wp10

DEFAULT_OUT: Final = Path("/mnt/cold/scenelab-isarc27/lane-a/wp10/expected_columns.json")
SCHEMA: Final = "wp10-expected-columns/v1"


def _options(cid: str) -> list[str] | None:
    item = cid.split("@")[0]
    if item in wp10.BACKGROUND:
        return list(wp10.BACKGROUND[item][1])
    if item in wp10.SCENE_ITEMS or item == "F1":
        return list(wp10.TRI)
    if item in wp10.THRESHOLD_ITEMS:
        return list(wp10.threshold_options(item))
    return None  # Timestamp, C{k}, F2


def document(n_pages: int = 10) -> dict:
    return {
        "header": {
            "schema": SCHEMA,
            "registration": "WP10-expert-v1",
            "registration_sha256": wp10.REGISTRATION_SHA256,
            "n_scene_pages": n_pages,
            "n_columns": len(wp10.expected_columns(n_pages)),
            "generator": "analysis/export_wp10_columns.py (analysis.wp10.expected_columns)",
        },
        "columns": [
            {"position": i, "id": cid, "header": header, "options": _options(cid)}
            for i, (cid, header) in enumerate(wp10.expected_columns(n_pages), start=1)
        ],
    }


def dumps(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def write(out: Path = DEFAULT_OUT, n_pages: int = 10) -> str:
    """Write the file (creating its directory) and return its sha256."""
    data = dumps(document(n_pages)).encode("utf-8")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n-pages", type=int, default=10)
    args = parser.parse_args(argv)
    print(f"{write(args.out, args.n_pages)}  {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
