"""S3-B16 acceptance: ``test_a_sees_nothing_extra`` and the per-cell visibility tests (03 §10.1)."""

from __future__ import annotations

import json
import uuid

import pytest

from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.visibility import (
    VISIBILITY_OF_CELL,
    frame_visible,
    q_det,
    visible_report,
    visible_valid,
)
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report

SPEC = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
REPORT = fake_report(SPEC, uuid.uuid4())  # the cart blocks the robot: a dynamic gate fails


def test_a_sees_nothing_extra() -> None:
    """A sees compile and import errors and the names of failed gates: no value, no t_first, no
    subject, no pointer hint, no evidence and no gate it did not fail."""
    view = visible_report(REPORT, "A")
    assert view.gates == []
    assert view.failed_gate_names == ["H.dyn_stuck"]
    text = json.dumps(view.model_dump(mode="json"))
    for leaked in (
        "7.4",
        "6.2",
        "cart_01",
        "/objects/",
        "frame:",
        "H.static_penetration",
        "OB-MOVE",
    ):
        assert leaked not in text, leaked
    assert not any(frame_visible("A", t_s=t, stream="canonical") for t in (0.0, 10.0, 20.0))


def test_full_cells_see_everything() -> None:
    for cell in ("MA", "S*", "S*-struct", "B3"):
        view = visible_report(REPORT, cell)
        dyn = next(g for g in view.gates if g.gate == "H.dyn_stuck")
        assert (dyn.value, dyn.t_first_s, dyn.pointer_hints[0]) == (
            7.4,
            6.2,
            "/objects/cart_01/nav/role",
        )
        assert len(view.gates) == len(REPORT.results)
        assert frame_visible(cell, t_s=10.0, stream="probe_b") is (cell != "B3")


def test_b3_sees_values_and_verdicts_but_no_frame() -> None:
    """Bx3's chains are Stage 2's condition B, execution feedback with values and no vision (01's
    cell table; 04's evidence table: "Static values only, no frames"): every gate in full, no frame of
    any stream at any time, so neither its critic bundle nor anything else can carry one."""
    view = visible_report(REPORT, "B3")
    assert view.visibility == "full" and len(view.gates) == len(REPORT.results)
    for stream in ("canonical", "probe_a", "probe_b"):
        for t in (0.0, 6.2, 10.0, 20.0):
            assert not frame_visible("B3", t_s=t, stream=stream), (stream, t)


def test_ma_verdict_sees_names_and_pass_fail_of_dynamic_gates_only() -> None:
    view = visible_report(REPORT, "MA-verdict")
    dyn = next(g for g in view.gates if g.gate == "H.dyn_stuck")
    assert dyn.passed is False
    assert (dyn.value, dyn.threshold, dyn.t_first_s) == (None, None, None)
    assert dyn.subject_ids == [] and dyn.pointer_hints == [] and dyn.evidence_ids == []
    static = next(g for g in view.gates if g.gate == "H.static_penetration")
    assert static.value == 0.0  # static values are visible
    assert frame_visible("MA-verdict", t_s=0.0, stream="canonical")
    assert not frame_visible("MA-verdict", t_s=10.0, stream="canonical")
    assert not frame_visible("MA-verdict", t_s=0.0, stream="probe_a")


def test_ma_static_sees_nothing_about_dynamic_gates() -> None:
    view = visible_report(REPORT, "MA-static")
    assert {g.kind for g in view.gates} == {"static", "obligation_t0"}
    assert "H.dyn_stuck" not in json.dumps(view.model_dump(mode="json"))
    # So MA-static cannot see the failure: the candidate looks visible-valid to it.
    assert visible_valid(view)
    assert not visible_valid(visible_report(REPORT, "MA"))
    assert frame_visible("MA-static", t_s=0.0, stream="probe_a")
    assert not frame_visible("MA-static", t_s=0.5, stream="probe_a")


@pytest.mark.parametrize("cell", sorted(VISIBILITY_OF_CELL))
def test_every_view_is_a_subset_of_the_report(cell: str) -> None:
    view = visible_report(REPORT, cell)  # type: ignore[arg-type]
    full = {r.gate: r.model_dump() for r in REPORT.results}
    for g in view.gates:
        for key, value in g.model_dump().items():
            if value not in (None, []):
                assert full[g.gate][key] == value, (cell, g.gate, key)


def test_q_det_is_lexicographic() -> None:
    ma = visible_report(REPORT, "MA")
    assert q_det(ma) == (3, pytest.approx(1 - 0.0 / 4))  # 3 hard gates passed, EV 0 -> margin 1
