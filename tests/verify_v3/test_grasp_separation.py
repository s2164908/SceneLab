"""The grasp joint needs a real two-pad contact: separation at creation <= 2 mm (manager, 29 Oct)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import grasp_contact
from scenelab.verify_v3.grasp_contact import PadRow, grasp_separation, nearest_row
from scenelab.verify_v3.predicates import verify_predicates
from scenelab.verify_v3.synthetic import manipulation_inputs


@pytest.fixture
def required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(grasp_contact, "REQUIRE_GRASP_SEPARATION", True)


def test_a_speculative_gate_fails_once_the_flag_is_on(tmp_path: Path, required: None) -> None:
    result = verify_predicates(manipulation_inputs(tmp_path, pad_separation_m=0.008))
    assert result.predicates["joint_created_on_two_pads"] is False
    assert not result.passed
    assert result.metrics["grasp_pad_separation_max_m"] == pytest.approx(0.008)
    assert result.metrics["grasp_contact_within_limit"] == 0.0


@pytest.mark.usefixtures("retained_pre_rc0")
def test_a_real_contact_passes_with_the_flag_on(tmp_path: Path, required: None) -> None:
    result = verify_predicates(manipulation_inputs(tmp_path, pad_separation_m=0.0015))
    assert result.predicates["joint_created_on_two_pads"] is True
    assert result.passed, result.predicates
    assert result.metrics["grasp_contact_within_limit"] == 1.0


def test_two_millimetres_is_the_edge(tmp_path: Path, required: None) -> None:
    on = verify_predicates(manipulation_inputs(tmp_path / "on", pad_separation_m=0.002))
    over = verify_predicates(manipulation_inputs(tmp_path / "over", pad_separation_m=0.0021))
    assert on.predicates["joint_created_on_two_pads"] is True
    assert over.predicates["joint_created_on_two_pads"] is False


def test_unlogged_separation_fails_closed_with_the_flag_on(tmp_path: Path, required: None) -> None:
    result = verify_predicates(manipulation_inputs(tmp_path, pad_separation_m=None))
    assert result.predicates["joint_created_on_two_pads"] is False
    assert result.metrics["grasp_separation_logged"] == 0.0


def test_the_flag_off_reports_without_failing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (
        THRESHOLDS["strictness"]["REQUIRE_GRASP_SEPARATION"]
        == grasp_contact.REQUIRE_GRASP_SEPARATION
    )
    monkeypatch.setattr(
        grasp_contact, "REQUIRE_GRASP_SEPARATION", False
    )  # the lenient path, whatever the lock pins
    result = verify_predicates(manipulation_inputs(tmp_path, pad_separation_m=0.019))
    assert result.predicates["joint_created_on_two_pads"] is True
    assert result.metrics["grasp_pad_separation_max_m"] == pytest.approx(0.019)
    assert result.metrics["grasp_contact_within_limit"] == 0.0


def test_the_row_nearest_the_creation_decides() -> None:
    rows = [
        PadRow(1.0, "begin", "left_pad", 0.019),
        PadRow(1.6, "persist", "left_pad", 0.001),
        PadRow(2.5, "end", "left_pad", 0.03),
    ]
    assert nearest_row(rows, created_t=2.0, slack_s=0.01) == rows[1]
    right = [PadRow(1.0, "begin", "right_pad", 0.0)]
    assert grasp_separation(rows, right, 2.0, 0.01).within_limit
    assert not grasp_separation(rows[:1], right, 2.0, 0.01).within_limit


def test_the_grasp_gates_persist_row_parses_and_is_the_row_nearest_the_creation(
    tmp_path: Path,
) -> None:
    """ContactGatedGraspV3 writes a mid-episode `persist` row per pad-object pair (grasp_gate: true)."""
    import json

    from scenelab.verify_v3.contacts import ContactError, ContactStream

    def row(event: str, t: float, separation: float, **extra: object) -> dict:
        return {
            "type": "contact",
            "event": event,
            "t": t,
            "actor_a": "jackal_arm_v1",
            "part_a": "left_pad",
            "actor_b": "pick_box",
            "part_b": "body",
            "point": [0, 0, 0],
            "normal": [0, 1, 0],
            "impulse": 0.0,
            "relative_speed": 0.0,
            "separation_m": separation,
            **extra,
        }

    header = {"type": "header", "schema_version": "stage31-contacts/v1", "seed": 11}
    path = tmp_path / "contacts.jsonl"
    path.write_text(
        "\n".join(
            json.dumps(r)
            for r in (
                header,
                row("begin", 1.0, 0.019),
                row("persist", 2.0, 0.0008, at_episode_end=False, grasp_gate=True),
            )
        )
        + "\n"
    )
    stream = ContactStream.parse(path)
    assert [c.event for c in stream.contacts] == ["begin", "persist"]
    assert stream.contacts[1].grasp_gate and stream.contacts[1].separation_m == pytest.approx(
        0.0008
    )
    pads = [PadRow(c.t, c.event, c.part_a, c.separation_m) for c in stream.contacts]
    assert nearest_row(pads, created_t=2.0, slack_s=0.021) == pads[1]
    # A mid-episode persist row that is not the gate's is still malformed.
    path.write_text("\n".join(json.dumps(r) for r in (header, row("persist", 2.0, 0.001))) + "\n")
    with pytest.raises(ContactError):
        ContactStream.parse(path)
