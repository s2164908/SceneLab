"""The byte-identity check of the modules every cell shares (S3-B21; 03 KD3, 07 §3).

Study 1's comparisons and Study 2's are only fair if every cell runs the same validator, verifier,
DiffEngine and gates.  At G3 the Study 1 build is tagged and this script records the SHA-256 of every
shared file in ``config/study_shared_modules.lock.json``; from then on the check fails when any shared
file differs from the lock (Study 2 re-verifies the same lock at G3b).  Before the tag there is no lock,
and the check says so and passes: nothing is frozen yet.

    uv run --frozen python scripts/study_shared_modules.py --check
    uv run --frozen python scripts/study_shared_modules.py --write --tag study1-build   # at G3 only

A change to a shared file after the freeze is a deviation: it needs a new tag, a new lock and the
operator's decision, not an edit of the lock.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Final

REPO: Final = Path(__file__).resolve().parents[1]
LOCK: Final = REPO / "config" / "study_shared_modules.lock.json"
# 03 §6 "Shared by every cell": the validator and shared pre-check, the verifier, the DiffEngine with its
# event router, assumption ledger and blame map, and the gates (registry, obligations, report contract).
SHARED: Final = (
    "src/scenelab/contracts/v2/catalogue.py",
    "src/scenelab/contracts/v2/common.py",
    "src/scenelab/contracts/v2/errors.py",
    "src/scenelab/contracts/v2/geometry.py",
    "src/scenelab/contracts/v2/goal.py",
    "src/scenelab/contracts/v2/patch.py",
    "src/scenelab/contracts/v2/precheck.py",
    "src/scenelab/contracts/v2/scene.py",
    "src/scenelab/contracts/v2/validate.py",
    "src/scenelab/contracts/v2/writemap.py",
    "src/scenelab/contracts/v2/diffengine.py",
    "src/scenelab/contracts/v2/ledger.py",
    "src/scenelab/contracts/v2/blame.py",
    "src/scenelab/contracts/v2/gates.py",
    "src/scenelab/verify_v2/obligations.py",
    "src/scenelab/verify_v2/registry.py",
    "src/scenelab/verify_v2/telemetry.py",
    "src/scenelab/verify_v2/traces.py",
    "src/scenelab/verify_v2/verifier.py",
)


def digests(root: Path = REPO) -> dict[str, str]:
    """SHA-256 of each shared file's bytes, line endings normalised to LF (a Windows checkout of the
    same commit hashes alike)."""
    return {
        rel: hashlib.sha256((root / rel).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for rel in SHARED
    }


def check(lock: Path = LOCK, root: Path = REPO) -> dict[str, Any]:
    if not lock.exists():
        return {"ok": True, "frozen": False, "note": "no Study 1 lock yet (it is written at G3)"}
    recorded = json.loads(lock.read_text(encoding="utf-8"))
    now = digests(root)
    changed = sorted(rel for rel, sha in recorded["files"].items() if now.get(rel) != sha)
    added = sorted(set(now) - set(recorded["files"]))
    return {
        "ok": not changed and not added,
        "frozen": True,
        "tag": recorded["tag"],
        "changed": changed,
        "not_in_lock": added,
    }


def write(tag: str, lock: Path = LOCK, root: Path = REPO) -> dict[str, Any]:
    revision = subprocess.run(
        ["git", "rev-parse", f"{tag}^{{commit}}"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()
    if revision != head:
        raise SystemExit(
            f"the tag {tag} is {revision[:12]}, not HEAD {head[:12]}: check it out first"
        )
    body = {"schema_version": "1.0", "tag": tag, "revision": revision, "files": digests(root)}
    lock.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return body


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true", help="record the lock at the tagged HEAD")
    parser.add_argument("--tag", default=None)
    args = parser.parse_args(argv)
    if args.write:
        if not args.tag:
            parser.error("--write needs --tag")
        print(json.dumps({"written": str(LOCK.relative_to(REPO)), "tag": write(args.tag)["tag"]}))
        return 0
    report = check()
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
