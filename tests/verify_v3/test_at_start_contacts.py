from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3.at_start import at_start_contact_failures
from scenelab.verify_v3.contacts import ContactError, ContactStream

MANIFEST = {
    "bodies": [
        {"id": "ground", "role": "support"},
        {"id": "jackal", "role": "dynamic_actor"},
        {"id": "pedestrian", "role": "dynamic_actor"},
        {"id": "car", "role": "dynamic_actor"},
        {"id": "shelf", "role": "static"},
        {"id": "pick_box", "role": "dynamic"},
    ]
}


def _row(a: str, b: str, *, at_start: bool = True, event: str = "begin", t: float = 0.0) -> dict:
    row = {
        "type": "contact",
        "event": event,
        "t": t,
        "actor_a": a,
        "part_a": "x",
        "actor_b": b,
        "part_b": "y",
        "point": [0, 0, 0],
        "normal": [0, 1, 0],
        "impulse": 0.0,
        "relative_speed": 0.0,
    }
    if at_start:
        row["at_start"] = True
    return row


def _stream(tmp_path: Path, rows: list[dict]) -> ContactStream:
    path = tmp_path / "contacts.jsonl"
    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}
    path.write_text("\n".join(json.dumps(r) for r in [header, *rows]) + "\n", encoding="utf-8")
    return ContactStream.parse(path)


def test_wheels_on_the_ground_at_start_are_declared_and_not_new_contacts(tmp_path: Path) -> None:
    stream = _stream(
        tmp_path, [_row("jackal", "ground"), _row("jackal", "ground", at_start=False, t=1.0)]
    )
    assert len(stream.at_start) == 1
    assert len(stream.contacts) == 1  # first-contact logic sees only the contact that began later
    assert at_start_contact_failures(stream, protected_ids=set(), build_manifest=MANIFEST) == []


def test_a_car_spawned_touching_the_protected_actor_fails(tmp_path: Path) -> None:
    stream = _stream(tmp_path, [_row("car", "pedestrian")])
    failures = at_start_contact_failures(
        stream, protected_ids={"pedestrian"}, build_manifest=MANIFEST
    )
    assert failures == ["at_start_protected:car/pedestrian"]


def test_two_dynamic_bodies_touching_at_start_without_a_support_fail(tmp_path: Path) -> None:
    stream = _stream(tmp_path, [_row("car", "jackal")])
    failures = at_start_contact_failures(stream, protected_ids=set(), build_manifest=MANIFEST)
    assert failures == ["at_start_undeclared:car/jackal"]


def test_an_at_start_row_must_be_a_begin_at_time_zero_and_come_first(tmp_path: Path) -> None:
    with pytest.raises(ContactError, match="begin at t = 0"):
        _stream(tmp_path, [_row("jackal", "ground", t=-2.06)])
    with pytest.raises(ContactError, match="come first"):
        _stream(tmp_path, [_row("jackal", "ground", at_start=False), _row("jackal", "ground")])


def test_a_protected_actor_standing_on_the_ground_is_a_declared_support_contact(
    tmp_path: Path,
) -> None:
    stream = _stream(tmp_path, [_row("pedestrian", "ground"), _row("ground", "pedestrian")])
    assert (
        at_start_contact_failures(stream, protected_ids={"pedestrian"}, build_manifest=MANIFEST)
        == []
    )


def test_an_object_resting_on_static_furniture_at_start_is_a_declared_contact(
    tmp_path: Path,
) -> None:
    stream = _stream(tmp_path, [_row("pick_box", "shelf")])
    assert at_start_contact_failures(stream, protected_ids=set(), build_manifest=MANIFEST) == []


def test_an_at_start_row_with_null_restitution_parses_and_is_never_a_bounce(tmp_path: Path) -> None:
    row = _row("jackal", "ground")
    row["restitution"] = None
    row["restitution_undefined"] = "no_approach_speed"
    stream = _stream(tmp_path, [row, _row("pvc_ball_v1", "ground", at_start=False, t=1.0)])
    assert stream.at_start[0].restitution is None
    # at-start rows are not episode contacts, so restitution logic reads only the later ones
    assert all(contact.t > 0 for contact in stream.contacts)
