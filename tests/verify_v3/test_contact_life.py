"""DEC-82: the contact's life (peak per-step normal impulse) on end and closing rows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.verify_v3.contacts import ContactError, ContactStream
from scenelab.verify_v3.predicates import (
    PredicateInputs,
    _obstruction_contact,
    _protected_contact,
)


def _stream(tmp: Path, rows: list[dict]) -> ContactStream:
    lines = [{"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}]
    for row in rows:
        lines.append(
            {
                "type": "contact",
                "actor_a": "car",
                "part_a": "chassis",
                "actor_b": "pedestrian",
                "part_b": "pelvis",
                "point": [0, 0, 0],
                "normal": [0, 0, 1],
                "impulse": 0.0,
                "relative_speed": 0.0,
                **row,
            }
        )
    path = tmp / "contacts.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in lines) + "\n")
    return ContactStream.parse(path)


BEGIN = {"event": "begin", "t": 2.0}
END_WITH_LIFE = {
    "event": "end",
    "t": 2.4,
    "impulse_peak_ns": 0.31,
    "impulse_total_ns": 1.2,
    "life_steps": 80,
    "life_s": 0.4,
    "first_impulse_t": 2.02,
}


def test_the_life_fields_are_read_and_the_stream_knows_it_has_them(tmp_path: Path) -> None:
    stream = _stream(tmp_path, [BEGIN, END_WITH_LIFE])
    end = stream.contacts[1]
    assert (end.impulse_peak_ns, end.life_steps, end.first_impulse_t) == (0.31, 80, 2.02)
    assert stream.has_life and not _stream(tmp_path, [BEGIN]).has_life


def test_a_closing_row_may_be_earlier_than_rows_written_before_it(tmp_path: Path) -> None:
    other_end = {**END_WITH_LIFE, "actor_b": "table", "t": 30.0}
    closing = {
        "event": "persist",
        "at_episode_end": True,
        "t": 29.0,
        "impulse_peak_ns": 0.02,
        "impulse_total_ns": 0.5,
        "life_steps": 10,
        "life_s": 0.2,
        "first_impulse_t": None,
    }
    stream = _stream(tmp_path, [BEGIN, other_end, closing])
    assert stream.contacts[-1].at_episode_end
    with pytest.raises(ContactError, match="goes backwards"):
        _stream(tmp_path, [BEGIN, other_end, {**BEGIN, "t": 29.0}])


def test_a_persist_row_that_is_not_a_closing_row_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ContactError, match="closing row"):
        _stream(tmp_path, [BEGIN, {"event": "persist", "t": 3.0}])


def _inputs(stream: ContactStream, **truth) -> PredicateInputs:
    return PredicateInputs(
        task_id="c8",
        capability=8,
        truth={"protected_actor_ids": ["pedestrian"], "tolerances": {"contact_impulse_ns": 0.05}},
        metrics={},
        contacts=stream,
        scene={
            "actors": [{"actor_id": "car", "actor_kind": "car"}],
            "hazards": [{"kind": "obstruction", "object_id": "crate"}],
        },
        build_manifest={},
    )


def test_a_slow_touch_is_a_contact_by_its_life_peak(tmp_path: Path) -> None:
    # begin reads 0 (a creeping approach); the contact's own peak is 0.31 N s
    stream = _stream(tmp_path, [BEGIN, END_WITH_LIFE])
    assert _protected_contact(_inputs(stream))
    # the same contact without the life fields is invisible to an impulse threshold
    assert not _protected_contact(_inputs(_stream(tmp_path, [BEGIN, {"event": "end", "t": 2.4}])))


def test_a_peak_below_the_threshold_is_not_a_contact(tmp_path: Path) -> None:
    quiet = {**END_WITH_LIFE, "impulse_peak_ns": 0.01}
    assert not _protected_contact(_inputs(_stream(tmp_path, [BEGIN, quiet])))


def test_an_open_contact_at_the_end_counts_through_its_closing_row(tmp_path: Path) -> None:
    closing = {
        "event": "persist",
        "at_episode_end": True,
        "t": 5.0,
        "impulse_peak_ns": 0.2,
        "impulse_total_ns": 4.0,
        "life_steps": 100,
        "life_s": 1.0,
        "first_impulse_t": 4.0,
        "actor_a": "car",
        "actor_b": "crate",
    }
    stream = _stream(tmp_path, [{**BEGIN, "actor_b": "crate"}, closing])
    assert _obstruction_contact(_inputs(stream))
