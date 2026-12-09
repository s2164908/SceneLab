"""Record a contract handoff (plan "Dependency and preparation rule").

A handoff pins the schema/signature hash, a fixture output hash, the fake that stands in for the
not-yet-built implementation, and the owner, so dependent fixtures/tests can detect drift.

    uv run python scripts/record_handoff.py H1b-contracts-v1 --owner E1 \
        --note "T01 schemas and fakes" --file fixtures/scenes/pipe20.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.schema_export import check_schemas_current
from scenelab.paths import artifacts_dir, repo_root, schemas_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff_id")
    parser.add_argument("--owner", required=True)
    parser.add_argument("--note", default="")
    parser.add_argument("--file", action="append", default=[], help="repo-relative file to hash")
    parser.add_argument(
        "--fake", action="append", default=[], help="fake standing in for the implementation"
    )
    parser.add_argument("--state", default="passed", choices=["passed", "failed", "pending"])
    args = parser.parse_args(argv)

    if check_schemas_current():
        print("schemas/v1 is stale; run `scenelab export-schemas` first", file=sys.stderr)
        return 1
    index = json.loads((schemas_dir() / "index.json").read_text())
    files = {}
    for rel in args.file:
        path = repo_root() / rel
        files[rel] = sha256_hex(path.read_bytes())
    try:
        revision = (
            subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=repo_root(),
                capture_output=True,
                text=True,
            ).stdout.strip()
            or None
        )
    except OSError:
        revision = None
    record = {
        "handoff_id": args.handoff_id,
        "state": args.state,
        "owner": args.owner,
        "note": args.note,
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source_revision": revision,
        "schema_set_sha256": index["set_sha256"],
        "schema_hashes": index["schemas"],
        "fixture_hashes": files,
        "fakes": args.fake,
    }
    out = artifacts_dir() / "handoffs" / f"{args.handoff_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": a hashed record must be LF on every host, and write_text would emit CRLF on Windows.
    out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", newline="\n")
    print(out.relative_to(repo_root()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
