"""H.goal_relations (the spec-apply audit, 22 Oct): the GoalSpec's relations on the built scene at t = 0.

05 §10.2 and 06 §5 list "GoalSpec relations" among the static hard gates; before this gate only their
references were checked.  Each relation is tested on the canonical apartment's kinematic trace with one
body moved at a time, and the last test runs the gate over every committed reference, variant, clean
control and canonical scene of both families, which must all pass.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import Vec3
from scenelab.contracts.v2.errors import PatchRejectedError, V2ErrorCode
from scenelab.contracts.v2.geometry import Obb2
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import validate_root
from scenelab.verify_v2.relations import evaluate_relations, footprint_distance
from scenelab.verify_v2.traces import EpisodeTrace
from tests.verify_v2.test_dm_verifier import family, verify
from tests.verify_v2.trace_support import kinematic_trace

REPO = Path(__file__).resolve().parents[2]
SUPPORT_TOL_M = 0.01


def _relations(goal: GoalSpec, *relations: dict[str, Any]) -> GoalSpec:
    doc = goal.model_dump(mode="json")
    doc["relations"] = list(relations)
    return GoalSpec.model_validate(doc)


def _moved(trace: EpisodeTrace, oid: str, **change: float) -> EpisodeTrace:
    """The trace with ``oid``'s t = 0 box moved (``x``, ``y``, ``z``) or turned (``yaw_deg``)."""
    objects = []
    for s in trace.objects:
        if s.id == oid and abs(s.t) < 1e-9:
            c = s.center
            centre = Vec3(x=change.get("x", c.x), y=change.get("y", c.y), z=change.get("z", c.z))
            s = s.model_copy(update={"center": centre, "yaw_deg": change.get("yaw_deg", s.yaw_deg)})
        objects.append(s)
    return dataclasses.replace(trace, objects=tuple(objects), _by_object={})


def _at0(trace: EpisodeTrace, oid: str) -> Any:
    return next(s for s in trace.objects if s.id == oid and abs(s.t) < 1e-9)


def _one(goal: GoalSpec, spec: SceneSpec, trace: EpisodeTrace, cat: Catalogue) -> Any:
    (verdict,) = evaluate_relations(goal, spec, trace, cat, support_tol_m=SUPPORT_TOL_M)
    return verdict


@pytest.fixture(scope="module")
def apartment() -> tuple[SceneSpec, GoalSpec, Catalogue, EpisodeTrace]:
    spec, goal, cat = family("apartment")
    return spec, goal, cat, kinematic_trace(spec, cat)


# --- one seeded failure per relation kind, each with its passing twin ---------------------------------
def test_on_the_mug_rests_on_the_table_and_fails_lifted_or_moved_off_it(apartment: Any) -> None:
    spec, goal, cat, trace = apartment
    g = _relations(goal, {"kind": "on", "a": "mug_01", "b": "table_01"})
    v = _one(g, spec, trace, cat)
    assert v.passed and v.value == pytest.approx(0.0, abs=1e-9)
    mug = _at0(trace, "mug_01")
    v = _one(g, spec, _moved(trace, "mug_01", y=mug.center.y + 0.05), cat)
    assert (v.passed, round(v.value, 3), v.limit) == (False, 0.05, SUPPORT_TOL_M)
    v = _one(g, spec, _moved(trace, "mug_01", x=mug.center.x + 2.0), cat)
    assert not v.passed and "not over" in v.reason


def test_near_the_chair_is_near_the_table_and_fails_moved_2m_away(apartment: Any) -> None:
    spec, goal, cat, trace = apartment
    g = _relations(
        goal, {"kind": "near", "a": "chair_01", "b": "table_01", "params": {"max_distance_m": 1.0}}
    )
    chair, table = _at0(trace, "chair_01"), _at0(trace, "table_01")
    v = _one(g, spec, trace, cat)
    assert v.passed and v.value == pytest.approx(
        footprint_distance(chair.footprint(), table.footprint())
    )
    # 2 m further from the table along the line between their centres
    dx, dz = chair.center.x - table.center.x, chair.center.z - table.center.z
    n = (dx * dx + dz * dz) ** 0.5
    away = _moved(
        trace, "chair_01", x=chair.center.x + 2.0 * dx / n, z=chair.center.z + 2.0 * dz / n
    )
    v = _one(g, spec, away, cat)
    assert not v.passed and v.value > 1.0
    # footprint to footprint: unit boxes 3 m apart centre to centre are 2 m apart; overlapping, 0
    assert footprint_distance(Obb2(0, 0, 0.5, 0.5, 0), Obb2(3, 0, 0.5, 0.5, 0)) == pytest.approx(
        2.0
    )
    assert footprint_distance(Obb2(0, 0, 0.5, 0.5, 0), Obb2(0.5, 0, 0.5, 0.5, 45)) == 0.0


def test_facing_the_chair_faces_the_table_and_fails_flipped_180_degrees(apartment: Any) -> None:
    spec, goal, cat, trace = apartment
    table = _at0(trace, "table_01")
    g = _relations(
        goal,
        {"kind": "facing", "a": "chair_01", "b": "table_01", "params": {"max_angle_deg": 10.0}},
    )
    # 2 m south of the table at yaw 0 (+z, north): straight at it
    south = _moved(trace, "chair_01", x=table.center.x, z=table.center.z - 2.0, yaw_deg=0.0)
    v = _one(g, spec, south, cat)
    assert v.passed and v.value == pytest.approx(0.0, abs=1e-9)
    v = _one(g, spec, _moved(south, "chair_01", yaw_deg=180.0), cat)
    assert not v.passed and v.value == pytest.approx(180.0)
    v = _one(g, spec, _moved(south, "chair_01", yaw_deg=90.0), cat)
    assert not v.passed and v.value == pytest.approx(90.0)


def test_between_the_chair_on_the_segment_passes_and_beside_it_or_beyond_it_fails(
    apartment: Any,
) -> None:
    spec, goal, cat, trace = apartment
    table, cart = _at0(trace, "table_01"), _at0(trace, "cart_01")
    g = _relations(goal, {"kind": "between", "a": "chair_01", "b": "table_01", "c": "cart_01"})
    mx, mz = (table.center.x + cart.center.x) / 2, (table.center.z + cart.center.z) / 2
    on_it = _moved(trace, "chair_01", x=mx, z=mz)
    assert _one(g, spec, on_it, cat).passed
    # 1 m beside the segment's middle (perpendicular to it), and beyond the cart's end
    dx, dz = cart.center.x - table.center.x, cart.center.z - table.center.z
    n = (dx * dx + dz * dz) ** 0.5
    v = _one(g, spec, _moved(trace, "chair_01", x=mx - dz / n, z=mz + dx / n), cat)
    assert not v.passed and v.value > 0.0
    beyond = _moved(trace, "chair_01", x=cart.center.x + dx, z=cart.center.z + dz)
    assert not _one(g, spec, beyond, cat).passed


def test_clear_path_takes_the_doorway_round_a_wall_and_fails_when_the_doorway_is_walled_off(
    apartment: Any,
) -> None:
    """The kitchen's table and the hall's cart: the straight line crosses the hall-kitchen wall, the
    route goes round it through the 1.0 m doorway (an L-shaped layout passes); with the chair parked in
    the doorway, 0.2 m of clearance leaves no way through."""
    spec, goal, cat, trace = apartment
    g = _relations(
        goal,
        {"kind": "clear_path", "a": "table_01", "b": "cart_01", "params": {"min_clearance_m": 0.2}},
    )
    v = _one(g, spec, trace, cat)
    assert v.passed, v.reason
    door = spec.shell.openings["door_kitchen"]  # type: ignore[union-attr]
    room = spec.shell.rooms[door.wall_ref.room_id]  # type: ignore[union-attr]
    va, vb = (
        room.polygon[door.wall_ref.edge],
        room.polygon[(door.wall_ref.edge + 1) % len(room.polygon)],
    )
    t = door.wall_ref.offset_m / (((vb.x - va.x) ** 2 + (vb.z - va.z) ** 2) ** 0.5)
    walled = _moved(trace, "chair_01", x=va.x + t * (vb.x - va.x), z=va.z + t * (vb.z - va.z))
    v = _one(g, spec, walled, cat)
    assert not v.passed and "no route" in v.reason
    # the same doorway with no clearance asked: the chair leaves gaps beside it
    loose = _relations(
        goal,
        {"kind": "clear_path", "a": "table_01", "b": "cart_01", "params": {"min_clearance_m": 0.0}},
    )
    assert _one(loose, spec, walled, cat).passed


def test_a_relation_on_a_room_fails_at_validation_and_as_an_unsupported_subject_at_the_gate(
    apartment: Any,
) -> None:
    spec, goal, cat, trace = apartment
    room = sorted(spec.shell.rooms)[0]  # type: ignore[union-attr]
    g = _relations(
        goal, {"kind": "near", "a": "chair_01", "b": room, "params": {"max_distance_m": 5.0}}
    )
    with pytest.raises(PatchRejectedError) as info:
        validate_root(spec.model_dump(mode="json"), catalogue=cat, goal=g)
    fe = info.value.field_errors[0]
    assert (info.value.v2_code, fe.pointer, fe.code) == (
        V2ErrorCode.DANGLING_REFERENCE,
        "/goal/relations/0/b",
        "relation_subject_unsupported",
    )
    # a robot cannot rest "on" anything (its a is an object): refused too
    robot = sorted(spec.robots)[0]
    with pytest.raises(PatchRejectedError) as info:
        validate_root(
            spec.model_dump(mode="json"),
            catalogue=cat,
            goal=_relations(goal, {"kind": "on", "a": robot, "b": "table_01"}),
        )
    assert info.value.field_errors[0].code == "relation_subject_unsupported"
    # if one reaches the gate anyway, the relation fails
    v = _one(g, spec, trace, cat)
    assert not v.passed and "unsupported subject" in v.reason


def test_the_gate_reports_every_failing_relation_with_its_subjects_and_hints(
    apartment: Any,
) -> None:
    spec, goal, cat, trace = apartment
    out = verify(spec, goal, cat, trace=trace)
    assert out["H.goal_relations"].passed and out["H.goal_relations"].hard
    mug = _at0(trace, "mug_01")
    out = verify(spec, goal, cat, trace=_moved(trace, "mug_01", y=mug.center.y + 0.05))
    g = out["H.goal_relations"]
    assert (g.passed, g.value, g.kind) == (False, 1.0, "static")
    assert g.subject_ids[:2] == ["mug_01", "table_01"] and g.pointer_hints == [
        "/objects/mug_01/transform"
    ]
    assert "H.goal_relations" in [r.gate for r in out["report"].hard_failures()]


# --- every committed clean scene ------------------------------------------------------------------
def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _clean_scenes() -> list[tuple[str, Path, Path, Path]]:
    """(label, scene, goal, catalogue) for the canonical scenes, both references, every variant and
    every defect fixture's clean control."""
    out: list[tuple[str, Path, Path, Path]] = []
    v2 = REPO / "fixtures" / "v2"
    dev = {"apartment": "apartment_dev", "street_yard": "street_yard_dev"}
    for scene in sorted((v2 / "scenes").glob("*.json")):
        fam = "street_yard" if scene.name.startswith("street_yard") else "apartment"
        out.append(
            (
                scene.stem,
                scene,
                v2 / "goals" / f"{fam}_canonical.json",
                v2 / "catalogues" / f"{dev[fam]}.json",
            )
        )
    for fid, entry in sorted(_load(v2 / "defects" / "manifest.json")["fixtures"].items()):
        fam = "street_yard" if fid.endswith("yard") else "apartment"
        out.append(
            (
                fid,
                v2 / "defects" / fid / "control.json",
                v2 / "goals" / f"{fam}_canonical.json",
                v2 / "catalogues" / f"{dev[fam]}.json",
            )
        )
        del entry
    for fam in ("apartment_v1", "street_yard_v1"):
        cat = REPO / "catalogue" / fam / "catalogue.json"
        ref = REPO / "catalogue" / fam / "reference"
        goals = {"reference": ref / "goal.json"}
        out.append((f"{fam}/reference", ref / "scene.json", ref / "goal.json", cat))
        for variant in sorted((v2 / fam / "variants").iterdir()):
            goals[variant.name] = variant / "goal.json"
            out.append(
                (f"{fam}/{variant.name}", variant / "scene.json", variant / "goal.json", cat)
            )
        for fid, entry in sorted(_load(v2 / fam / "defects" / "manifest.json")["fixtures"].items()):
            out.append(
                (
                    f"{fam}/{fid}",
                    v2 / fam / "defects" / fid / "control.json",
                    goals[entry["reference"]],
                    cat,
                )
            )
    return out


def test_every_committed_reference_variant_and_clean_control_passes_its_relations() -> None:
    checked = relations = 0
    failures = []
    for label, scene, goal_path, cat_path in _clean_scenes():
        spec = SceneSpec.model_validate(_load(scene))
        goal = GoalSpec.model_validate(_load(goal_path))
        cat = Catalogue.model_validate(_load(cat_path))
        for v in evaluate_relations(
            goal, spec, kinematic_trace(spec, cat), cat, support_tol_m=SUPPORT_TOL_M
        ):
            relations += 1
            if not v.passed:
                failures.append(f"{label}: {v.kind}{v.subjects}: {v.reason}")
        checked += 1
    assert failures == []
    assert checked >= 40 and relations >= 40, (checked, relations)
