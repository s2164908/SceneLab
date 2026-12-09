"""Contact classes and the calibrated unintended-contact threshold (DEC-82)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import contact_classes
from scenelab.verify_v3.contact_classes import (
    calibrated_findings,
    classify,
    contact_facts,
    threshold_for,
)
from scenelab.verify_v3.contacts import ContactStream

SCENE = {
    "actors": [
        {"actor_id": "h", "actor_kind": "humanoid"},
        {"actor_id": "j", "actor_kind": "jackal"},
    ],
    "ground": [{"ground_id": "pad"}],
}
MANIFEST = {
    "bodies": [
        {"id": "table", "role": "furniture_top"},
        {"id": "box", "role": "dynamic_actor"},
    ]
}


def _row(
    a: tuple[str, str], b: tuple[str, str], peak: float, separation: float, t: float = 5.0
) -> dict:
    return {
        "type": "contact",
        "event": "end",
        "t": t,
        "actor_a": a[0],
        "part_a": a[1],
        "actor_b": b[0],
        "part_b": b[1],
        "point": [0, 0, 0],
        "normal": [0, 0, 1],
        "impulse": 0.0,
        "relative_speed": 0.0,
        "separation_m": separation,
        "impulse_peak_ns": peak,
        "impulse_total_ns": peak * 2,
        "life_steps": 100,
        "life_s": 0.5,
        "first_impulse_t": t - 0.5,
    }


def _stream(tmp_path: Path, rows: list[dict]) -> ContactStream:
    path = tmp_path / "contacts.jsonl"
    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}
    path.write_text("\n".join(json.dumps(r) for r in [header, *rows]) + "\n")
    return ContactStream.parse(path)


def test_the_foot_on_the_floor_and_the_foot_on_furniture_are_different_classes(tmp_path) -> None:
    families, kinds = contact_facts(SCENE, MANIFEST)
    stream = _stream(
        tmp_path,
        [
            _row(("h", "foot_l"), ("ground", "pad"), 2.0, 0.0),
            _row(("h", "foot_r"), ("table", "furniture_top"), 0.1, 0.003),
            _row(("h", "pelvis"), ("table", "furniture_top"), 3.0, 1e-6),
            _row(("box", "body"), ("h", "hand_l"), 0.1, 0.002),
        ],
    )
    labels = [classify(c, families, kinds) for c in stream.contacts if c.event == "end"]
    assert labels == [
        ("humanoid/foot->ground", "A"),
        ("humanoid/foot->static", "B"),
        ("humanoid/pelvis->static", "touch"),
        ("humanoid/hand->object", "B"),
    ]


def test_an_uncalibrated_class_takes_the_family_strictest_then_the_floor() -> None:
    table = {
        "humanoid/foot->ground": 4.8,
        "humanoid/pelvis->static": 0.05,
        "jackal/wheel->ground": 1.3,
    }
    assert threshold_for("humanoid/foot->ground", table) == (4.8, True)
    assert threshold_for("humanoid/head->static", table) == (0.05, False)
    assert threshold_for("car/chassis->static", table) == (
        THRESHOLDS["unintended_contact_floor_ns"],
        False,
    )
    assert threshold_for("humanoid/foot->static", {}) == (0.01962, False)


def test_the_lock_table_is_the_r3_calibration_and_the_flag_matches_the_lock() -> None:
    # RC1 draft (31 Oct): DEC-82 calibration r3, n = 20 per family (docs/stage31/rc1_thresholds_draft.md); the N_P = 0 classes take the floor itself
    assert THRESHOLDS["unintended_contact_class_theta_ns"] == {
        "humanoid/foot->ground": 4.3,
        "humanoid/head->static": 0.01962,
        "humanoid/pelvis->static": 0.01962,
        "jackal/chassis->static": 0.01962,
        "jackal/wheel->ground": 1.2,
    }
    assert (
        THRESHOLDS["strictness"]["REQUIRE_CALIBRATED_UNINTENDED_CONTACT"]
        == contact_classes.REQUIRE_CALIBRATED_UNINTENDED_CONTACT
    )


def test_violations_are_peaks_above_the_class_threshold_outside_the_allowed_kinds(tmp_path) -> None:
    stream = _stream(
        tmp_path,
        [
            _row(("h", "hand_l"), ("table", "furniture_top"), 0.9, 0.0, t=0.0),  # t = 0: at start
            _row(("h", "foot_l"), ("ground", "pad"), 2.0, 0.0),  # allowed kind
            _row(("h", "foot_r"), ("table", "furniture_top"), 0.5, 0.003),
            _row(("h", "pelvis"), ("table", "furniture_top"), 0.01, 0.003),
        ],
    )
    allowed = {frozenset({("h", "foot_l"), ("ground", "pad")})}
    table = {"humanoid/foot->static": 0.26}
    findings = calibrated_findings(
        stream, scene=SCENE, build_manifest=MANIFEST, allowed=allowed, table=table
    )
    assert findings.recorded
    assert len(findings.violations) == 1 and findings.violations[0].startswith(
        "humanoid/foot->static"
    )
    assert findings.uncalibrated == ["humanoid/pelvis->static"]
    assert findings.worst_ratio == pytest.approx(0.5 / 0.26)


def test_a_stream_without_life_rows_is_not_recorded(tmp_path) -> None:
    row = _row(("h", "foot_r"), ("table", "furniture_top"), 0.5, 0.003)
    row.pop("impulse_peak_ns")
    findings = calibrated_findings(
        _stream(tmp_path, [row]), scene=SCENE, build_manifest=MANIFEST, allowed=set()
    )
    assert not findings.recorded and findings.violations == []
    assert not calibrated_findings(
        None, scene=SCENE, build_manifest=MANIFEST, allowed=set()
    ).recorded


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_sustained_light_contact_trips_the_interim_gate(tmp_path) -> None:
    """LR-15: `begin` rows read 0, so a forearm resting on a table never exceeded 0.05 per row; the
    life peak of a contact outside the allowed kinds now does."""
    from dataclasses import replace

    from scenelab.verify_v3.predicates import verify_predicates
    from scenelab.verify_v3.synthetic import manipulation_inputs

    inputs = manipulation_inputs(tmp_path)
    assert verify_predicates(inputs).predicates["no_unintended_contact"] is True
    path = tmp_path / "contacts.jsonl"
    last_t = max(c.t for c in inputs.contacts.contacts)
    for peak, expected in ((0.01, True), (0.3, False)):
        row = _row(("jackal", "forearm_l"), ("counter", "furniture_top"), peak, 0.0, t=last_t + 1.0)
        extra = tmp_path / f"contacts_{peak}.jsonl"
        extra.write_text(path.read_text() + json.dumps(row) + "\n")
        result = verify_predicates(replace(inputs, contacts=ContactStream.parse(extra)))
        assert result.predicates["no_unintended_contact"] is expected
        assert result.metrics["unintended_sustained_over_interim"] == float(not expected)
