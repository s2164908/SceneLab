"""S3-B20: the Prereg-1 package manifest tracks the checklist (docs/stage3/prereg1_checklist.md)."""

from __future__ import annotations

import json
import re

from scripts import prereg1_package as pkg


def test_every_checklist_row_is_in_the_package() -> None:
    text = (pkg.REPO / "docs" / "stage3" / "prereg1_checklist.md").read_text(encoding="utf-8")
    rows = set(re.findall(r"^\| (L?\d+) \|", text, flags=re.MULTILINE))
    assert rows == {k for k, *_ in pkg.ITEMS} | {k for k, *_ in pkg.CHECKS}


def test_the_manifest_hashes_what_exists_and_names_what_is_pending() -> None:
    manifest = pkg.build()
    entries = manifest["items"] + manifest["leakage_checks"]
    assert manifest["total"] == 20 and 0 < manifest["ready"] < manifest["total"]
    for e in entries:
        assert all(len(sha) == 64 for sha in e["files"].values()), e["item"]
        assert e["ready"] or e.get("pending") or e.get("missing") or e.get("verdict"), e["item"]
    by = {e["item"]: e for e in entries}
    assert by["9"]["ready"] and "config/models.stage3.lock.json" in by["9"]["files"]
    assert not by["2"]["ready"] and "Burn-in" in by["2"]["pending"]


def test_the_lint_suite_is_frozen_with_its_lock() -> None:
    """Item 11 (S3-B36): the suite files and the lock that records their hash."""
    from scenelab.eval_v2 import lint

    by = {e["item"]: e for e in pkg.build()["items"]}
    lock = json.loads((pkg.REPO / lint.LOCK_PATH).read_text(encoding="utf-8"))
    assert by["11"]["ready"]
    assert set(by["11"]["files"]) == {lint.LOCK_PATH.as_posix(), *lock["files"]}
    for rel, sha in lock["files"].items():
        assert by["11"]["files"][rel] == sha, rel
