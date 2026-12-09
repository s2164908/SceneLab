from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.paths import repo_root

BUNDLE = Path(repo_root()) / "artifacts" / "stage31-at-start-c7-r1"


def _rows(episode: str) -> list[dict[str, object]]:
    path = BUNDLE / episode / "contacts.jsonl" if episode else BUNDLE / "contacts.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines[1:]]


@pytest.mark.parametrize("episode", ["", "control", "forced_entry"])
def test_contacts_already_touching_at_the_start_sit_at_t0_with_the_flag(episode: str) -> None:
    """Real Unity cap 7 run: the Jackal's wheels stand on the ground at spawn in all three episodes."""
    if not (BUNDLE / "build_manifest.json").is_file():
        pytest.skip("the retained at-start bundle is not in this checkout")
    rows = _rows(episode)
    flagged = [row for row in rows if row.get("at_start")]
    assert {row["part_a"] for row in flagged} >= {"wheel_lf", "wheel_lr", "wheel_rf", "wheel_rr"}
    for row in flagged:
        assert row["event"] == "begin"
        assert row["t"] == 0
        assert row["first_contact_t"] == 0
    assert all(row["t"] >= 0 for row in rows)


def test_the_payload_is_a_record_without_a_collider() -> None:
    if not (BUNDLE / "build_manifest.json").is_file():
        pytest.skip("the retained at-start bundle is not in this checkout")
    manifest = json.loads((BUNDLE / "build_manifest.json").read_text(encoding="utf-8"))
    body = next(b for b in manifest["bodies"] if b["id"] == "jackal")
    assert body["carried_payload"]["collider"] is None
    assert body["carried_payload"]["volume_m3"] == 0
    assert body["carried_payload"]["mass_kg"] == body["carried_payload_kg"]
