"""The Prereg-2 package manifest (scripts/prereg2_package.py) and the Study 2 lock (scripts/study2_lock.py): every
frozen item of lane A's checklist, hashed where it exists, its missing inputs named and never faked; --check catches a
stale L-gate report or lock and drift against an earlier manifest."""

from __future__ import annotations

import copy

import pytest
from scripts import prereg2_package as pkg


def test_every_frozen_item_signature_and_check_is_in_the_package() -> None:
    assert [k for k, *_ in pkg.ITEMS] == [str(n) for n in range(1, 15)]  # the checklist's §1 rows
    manifest = pkg.build()
    assert manifest["total"] == 14 + 4 + 3 and 0 < manifest["ready"] < manifest["total"]


def test_what_exists_is_hashed_and_what_does_not_is_missing_not_faked() -> None:
    manifest = pkg.build()
    entries = manifest["items"] + manifest["signatures"] + manifest["checks"]
    by = {e["item"]: e for e in entries}
    for e in entries:
        assert all(len(sha) == 64 for sha in e["files"].values()), e["item"]
        assert not (e["ready"] and (e.get("missing") or e.get("pending"))), e["item"]
    assert (
        by["6"]["ready"] and "config/study2.lock.json" in by["6"]["files"]
    )  # D1's 640k is in the code
    assert any("task set" in m for m in by["5"]["missing"]) and not by["5"]["ready"]
    assert all(not by[s]["ready"] and by[s]["missing"] for s in ("S1", "S2", "S3", "S4"))
    assert by["L1"]["verdict"] == "pass" and by["L3"]["verdict"] == "pass"
    lane_a = [m for e in entries for m in e.get("missing", []) if "eval_v2/" in m]
    assert all(
        "ws-g/study23-analysis" in m for m in lane_a
    )  # code on another branch, named as such


def test_check_finds_nothing_on_this_tree_and_finds_drift() -> None:
    manifest = pkg.build()
    assert pkg.check(manifest, copy.deepcopy(manifest)) == []
    earlier = copy.deepcopy(manifest)
    earlier["items"][0]["files"]["src/scenelab/runs_v2/study2.py"] = "0" * 64
    earlier["items"][5]["files"]["src/scenelab/runs_v2/gone.py"] = "1" * 64
    assert pkg.check(manifest, earlier) == [
        "item 1: src/scenelab/runs_v2/study2.py changed",
        "item 6: src/scenelab/runs_v2/gone.py is gone",
    ]


def test_the_study_2_lock_is_current_and_catches_a_changed_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lock = pkg._study2_lock()
    assert lock.check() == []
    doc = lock.lock_doc()
    assert doc["prompts"]["count"] == 17 and doc["lgate_v2"]["verdict"] == "pass"
    assert doc["lgate_v2"]["failing_hits"] == 0 and len(doc["lgate_v2"]["surfaces"]) == 17 + 3
    assert doc["constants"]["construction_output_tokens"] == 640_000
    from scenelab.runs_v2 import study2

    real = study2.load_study2_prompt

    def edited(name: str) -> tuple[str, str]:
        text, digest = real(name)
        return text, ("f" * 64 if name == "hy_composition" else digest)

    monkeypatch.setattr(study2, "load_study2_prompt", edited)
    assert lock.check() == ["prompts differs from the files"]
