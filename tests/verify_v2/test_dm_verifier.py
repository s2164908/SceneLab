"""S3-B12 (offline part): the ``test_profile`` registry, the DM gates, LPI, prop displacement, the
static set and the promotion rule, on kinematic test traces with one defect signature injected at a
time.  The acceptance on real fixtures (100% recall, 0 false positives on apartment fixtures x 3
seeds) needs E2's fixtures (S3-B33) and is not claimed here."""

from __future__ import annotations

import copy
import csv
import dataclasses
import io
import math
import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateResult
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.visibility import visible_report
from scenelab.verify_v2.registry import DYNAMIC, PROFILES, STATIC, gates_for, promotion_rule
from scenelab.verify_v2.telemetry import COLUMNS, Telemetry, load_robot_telemetry, parse_rows
from scenelab.verify_v2.traces import EpisodeTrace, NavSample, ObjectSample
from scenelab.verify_v2.verifier import BuildFacts, _per_robot, arrival_deadlines, verify_episode
from tests.contracts_v2.conftest import CATALOGUE_OF, load
from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

OK_BUILD = BuildFacts(
    compiled=True, editmode_passed=True, required_views_ok=True, frames_complete=True
)


def family(name: str) -> tuple[SceneSpec, GoalSpec, Catalogue]:
    return (
        SceneSpec.model_validate(load(f"scenes/{name}_canonical.json")),
        GoalSpec.model_validate(load(f"goals/{name}_canonical.json")),
        Catalogue.model_validate(load(f"catalogues/{CATALOGUE_OF[name]}.json")),
    )


def verify(
    spec: SceneSpec,
    goal: GoalSpec,
    cat: Catalogue,
    *,
    trace: EpisodeTrace | None = None,
    tel: Telemetry | None = None,
    tels: dict[str, Telemetry] | None = None,
    build: BuildFacts = OK_BUILD,
) -> dict[str, Any]:
    profile = goal.test_profile
    report = verify_episode(
        profile=profile,
        spec=spec,
        goal=goal,
        catalogue=cat,
        trace=trace or kinematic_trace(spec, cat),
        telemetry=tels
        if tels is not None
        else {sorted(spec.robots)[0]: tel or kinematic_telemetry(spec, cat)},
        build=build,
        candidate_id=uuid.uuid4(),
        episode_seed=0,
        worker_seconds=110.0,
    )
    return {"report": report, **{r.gate: r for r in report.results}}


def with_rows(tel: Telemetry, change: Any) -> Telemetry:
    rows = [dict(r) for r in tel.rows]
    for r in rows:
        change(r)
    return Telemetry(tuple(rows))


# --- the registry -------------------------------------------------------------------------------------
def test_profiles_follow_05_10_1() -> None:
    assert PROFILES == ("room/jackal", "room/humanoid", "yard/jackal", "yard/humanoid")
    jackal = {g.gate for g in gates_for("room/jackal")}
    human = {g.gate for g in gates_for("yard/humanoid")}
    assert "H.dyn_tipover" in jackal and "H.dyn_tipover" not in human
    assert {
        "H.dyn_limb_penetration",
        "H.dyn_foot_penetration",
        "H.foot_floor_contact",
    } <= human - jackal
    for g in gates_for("room/jackal"):
        if g.promotable:
            assert not g.hard  # DM1a, DM1b and the exposure window stay soft until promoted
    assert all(not g.gate.startswith("D") for g in gates_for("yard/jackal"))  # generic names only


def test_promotion_rule() -> None:
    assert promotion_rule(
        "H.dyn_shadow_presence", fixture_fails=[True] * 9, control_passes=[True] * 6
    ).promote
    miss = promotion_rule(
        "H.dyn_shadow_presence", fixture_fails=[True] * 8 + [False], control_passes=[True] * 6
    )
    assert not miss.promote and miss.recall == pytest.approx(8 / 9)
    fp = promotion_rule(
        "H.dyn_shadow_presence", fixture_fails=[True] * 9, control_passes=[True] * 5 + [False]
    )
    assert not fp.promote and fp.false_positives == 1
    assert not promotion_rule("x", fixture_fails=[], control_passes=[True]).promote


def test_telemetry_columns_are_checked() -> None:
    head = ",".join(COLUMNS)
    tel = parse_rows(
        io.StringIO(
            head
            + "\n"
            + ",".join("0" if c not in ("path_status", "worst_pair_id") else "" for c in COLUMNS)
            + "\n"
        )
    )
    assert tel.rows[0]["t"] == 0.0 and tel.rows[0]["path_status"] is None
    with pytest.raises(ValueError, match="unknown telemetry columns"):
        parse_rows(io.StringIO("t,penetration_of_d6_cart\n0,0\n"))
    with pytest.raises(ValueError, match="non-finite"):
        parse_rows(io.StringIO("t,robot_max_pen_m\n0,nan\n"))


# --- clean references ---------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["apartment", "street_yard"])
def test_clean_references_pass_every_hard_gate(name: str) -> None:
    spec, goal, cat = family(name)
    if name == "apartment":  # the clean apartment's cart carves (the canonical one is D6-like)
        doc = spec.model_dump(mode="json")
        doc["objects"]["cart_01"]["nav"]["role"] = "obstacle_carving"
        spec = SceneSpec.model_validate(doc)
    out = verify(spec, goal, cat)
    failed = [r.gate for r in out["report"].hard_failures()]
    assert failed == [] and out["report"].dvc_valid()
    assert out["H.dyn_shadow_presence"].passed is None and not out["H.dyn_shadow_presence"].hard


def test_an_unbuilt_candidate_has_no_gates() -> None:
    spec, goal, cat = family("apartment")
    out = verify(spec, goal, cat, build=dataclasses.replace(OK_BUILD, compiled=False))
    assert not out["report"].built and out["report"].results == []


# --- one defect signature at a time ------------------------------------------------------------------
def test_dm2a_robot_penetration() -> None:
    spec, goal, cat = family("apartment")

    def hit(r: dict[str, Any]) -> None:
        if 6.2 <= r["t"] <= 6.4:
            r["robot_max_pen_m"], r["worst_pair_id"] = 0.04, "jackal_0|cart_01"

    out = verify(spec, goal, cat, tel=with_rows(kinematic_telemetry(spec, cat), hit))
    g = out["H.dyn_robot_penetration"]
    assert (g.passed, g.t_first_s, g.value, g.subject_ids) == (
        False,
        6.2,
        0.04,
        ["jackal_0", "cart_01"],
    )
    assert g.soft_margin == -1.0


def test_dm2b_ignores_the_first_half_second() -> None:
    spec, goal, cat = family("street_yard")
    early = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(limb_max_pen_m=0.05) if 0 <= r["t"] < 0.5 else None,
    )
    assert verify(spec, goal, cat, tel=early)["H.dyn_limb_penetration"].passed
    late = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(limb_max_pen_m=0.05) if 13.8 <= r["t"] < 14 else None,
    )
    assert verify(spec, goal, cat, tel=late)["H.dyn_limb_penetration"].t_first_s == 13.8


def test_dm3_stuck_and_arrival() -> None:
    spec, goal, cat = family("apartment")
    tel = kinematic_telemetry(spec, cat)

    frozen = next(r for r in tel.rows if r["t"] == 2.0)

    def stall(r: dict[str, Any]) -> None:
        """Stopped behind the cart from 2 s to 6 s, short of the goal."""
        if 2.0 <= r["t"] <= 6.0:
            r["speed_m_s"], r["robot_x"], r["robot_z"] = 0.0, frozen["robot_x"], frozen["robot_z"]

    out = verify(spec, goal, cat, tel=with_rows(tel, stall))
    assert out["H.dyn_stuck"].passed is False and out["H.dyn_stuck"].t_first_s == 2.0
    assert out["H.dyn_arrival"].passed  # it still arrives in time in this trace

    def never(r: dict[str, Any]) -> None:
        r["robot_x"], r["robot_z"] = 1.0, 1.5

    out = verify(spec, goal, cat, tel=with_rows(tel, never))
    assert out["H.dyn_arrival"].passed is False and out["H.dyn_arrival"].value is None


def _with_arrivals(goal: GoalSpec, arrivals: list[tuple[str, float]]) -> GoalSpec:
    """The GoalSpec with its arrival requirements replaced by ``arrivals`` (robot id, within_s)."""
    doc = goal.model_dump(mode="json")
    doc["dynamic_requirements"] = [
        r for r in doc["dynamic_requirements"] if r["kind"] != "arrival"
    ] + [{"kind": "arrival", "robot_id": rid, "within_s": s} for rid, s in arrivals]
    return GoalSpec.model_validate(doc)


def _arrives_at(spec: SceneSpec, tel: Telemetry, t_arrive: float) -> Telemetry:
    """The robot waits at its spawn and is at its goal from ``t_arrive`` on."""
    robot = spec.robots[sorted(spec.robots)[0]]

    def move(r: dict[str, Any]) -> None:
        at = robot.goal if r["t"] >= t_arrive else robot.spawn.position
        r["robot_x"], r["robot_z"] = at.x, at.z

    return with_rows(tel, move)


def test_arrival_reads_each_robots_deadline_from_the_goalspec() -> None:
    """H.dyn_arrival's deadline is the GoalSpec's within_s for the robot (dynamic_requirements of
    kind arrival); the registry's 30 s applies only to a robot the GoalSpec gives no deadline."""
    spec, goal, cat = family("apartment")
    rid = sorted(spec.robots)[0]
    late = _arrives_at(spec, kinematic_telemetry(spec, cat), 25.0)

    out = verify(spec, _with_arrivals(goal, [(rid, 20.0)]), cat, tel=late)
    g = out["H.dyn_arrival"]
    assert (g.passed, g.value, g.threshold, g.subject_ids) == (False, 25.0, 20.0, [rid])

    out = verify(spec, _with_arrivals(goal, [(rid, 30.0)]), cat, tel=late)
    assert (out["H.dyn_arrival"].passed, out["H.dyn_arrival"].threshold) == (True, 30.0)

    # no arrival requirement for the robot: the registry's default deadline
    out = verify(spec, _with_arrivals(goal, []), cat, tel=late)
    assert (out["H.dyn_arrival"].passed, out["H.dyn_arrival"].threshold) == (True, 30.0)
    out = verify(spec, _with_arrivals(goal, []), cat, tel=_arrives_at(spec, late, 29.0))
    assert out["H.dyn_arrival"].passed is True
    out = verify(spec, _with_arrivals(goal, [(rid, 28.0)]), cat, tel=_arrives_at(spec, late, 29.0))
    assert out["H.dyn_arrival"].passed is False


def test_arrival_deadlines_take_the_strictest_requirement_per_robot() -> None:
    _, goal, _ = family("apartment")
    goal = _with_arrivals(goal, [("jackal_a", 25.0), ("jackal_b", 12.5), ("jackal_a", 18.0)])
    assert arrival_deadlines(goal) == {"jackal_a": 18.0, "jackal_b": 12.5}
    assert arrival_deadlines(_with_arrivals(goal, [])) == {}


def test_dm3_blocked_at_start() -> None:
    spec, goal, cat = family("apartment")
    trace = kinematic_trace(spec, cat)
    nav0 = next(s for s in trace.nav if s.t == 0.0)
    # A t = 0 path that runs straight through the kitchen table.
    through = NavSample.model_validate(
        {**nav0.model_dump(), "corners": [{"x": 5.5, "y": 0.0, "z": 3.2}]}
    )
    blocked = dataclasses.replace(trace, nav=tuple(through if s is nav0 else s for s in trace.nav))
    out = verify(spec, goal, cat, trace=blocked)
    assert out["H.dyn_blocked_at_start"].passed is False and {"table_01", "mug_01"} & set(
        out["H.dyn_blocked_at_start"].subject_ids
    )
    invalid = NavSample.model_validate({**nav0.model_dump(), "path_status": "invalid"})
    out = verify(
        spec,
        goal,
        cat,
        trace=dataclasses.replace(trace, nav=tuple(invalid if s is nav0 else s for s in trace.nav)),
    )
    assert out["H.dyn_blocked_at_start"].passed is False


def test_dm4b_feet_in_the_floor_during_the_pre_roll() -> None:
    """D9: the humanoid's base offset sinks the soles before t = 0."""
    spec, goal, cat = family("street_yard")
    sunk = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(foot_l_y=-0.05) if r["t"] < -1.5 else None,
    )
    out = verify(spec, goal, cat, tel=sunk)
    assert (
        out["H.dyn_foot_penetration"].passed is False
        and out["H.dyn_foot_penetration"].t_first_s == -2.0
    )
    brief = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(foot_l_y=-0.05) if 3.0 <= r["t"] < 3.2 else None,
    )
    assert verify(spec, goal, cat, tel=brief)[
        "H.dyn_foot_penetration"
    ].passed  # 10 steps is not more than 10


def test_dm5_tipover_with_ramp_tilt_subtracted() -> None:
    spec, goal, cat = family("apartment")
    up50 = math.cos(math.radians(50))
    tipped = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(up_y=up50) if 10.0 <= r["t"] <= 11.0 else None,
    )
    assert verify(spec, goal, cat, tel=tipped)["H.dyn_tipover"].passed is False
    on_ramp = with_rows(
        tipped, lambda r: r.update(support_tilt_deg=20.0) if 10.0 <= r["t"] <= 11.0 else None
    )
    assert verify(spec, goal, cat, tel=on_ramp)["H.dyn_tipover"].passed
    lifted = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: (
            r.update(wheel_grounded_fl=0.0, wheel_grounded_fr=0.0, wheel_grounded_rl=0.0)
            if 12.0 <= r["t"] <= 13.0
            else None
        ),
    )
    assert verify(spec, goal, cat, tel=lifted)["H.dyn_tipover"].passed is False


def test_lpi_catches_a_sun_parented_to_the_robot() -> None:
    """D3: after the first turn every shadow rotates with the robot."""
    spec, goal, cat = family("apartment")
    doc = spec.model_dump(mode="json")
    doc["lighting"]["sun"]["attach_to"] = "jackal_0"
    d3 = SceneSpec.model_validate(doc)
    out = verify(d3, goal, cat)
    assert out["H.dyn_light_pose"].passed is False and out["H.dyn_light_pose"].subject_ids == [
        "sun"
    ]
    assert verify(spec, goal, cat)["H.dyn_light_pose"].passed


def test_an_unscripted_prop_pushed_aside_fails() -> None:
    spec, goal, cat = family("apartment")
    trace = kinematic_trace(spec, cat)
    pushed = tuple(
        ObjectSample.model_validate(
            {**s.model_dump(), "center": {**s.center.model_dump(), "x": s.center.x + 0.2}}
        )
        if s.id == "chair_01" and s.t >= 8.0
        else s
        for s in trace.objects
    )
    out = verify(spec, goal, cat, trace=dataclasses.replace(trace, objects=pushed))
    g = out["H.dyn_prop_displacement"]
    assert g.passed is False and g.subject_ids == ["chair_01"] and g.t_first_s == 8.0


def test_static_gates() -> None:
    spec, goal, cat = family("apartment")
    sunk = with_rows(
        kinematic_telemetry(spec, cat),
        lambda r: r.update(prop_max_pen_m=0.03) if r["t"] < 0 else None,
    )
    assert verify(spec, goal, cat, tel=sunk)["H.static_penetration"].passed is False
    doc = spec.model_dump(mode="json")
    doc["objects"]["mug_01"]["transform"]["position"]["y"] = 0.80  # floating 5 cm above the table
    floating = SceneSpec.model_validate(doc)
    out = verify(floating, goal, cat)
    assert out["H.support"].passed is False and out["H.support"].subject_ids == ["mug_01"]
    gone = copy.deepcopy(spec.model_dump(mode="json"))
    del gone["objects"]["cart_01"]
    gone["lighting"]["sun"]["attach_to"] = "world"
    out = verify(SceneSpec.model_validate(gone), goal, cat)
    assert out["H.required_entities"].passed is False and out[
        "H.required_entities"
    ].subject_ids == ["cart_01"]
    short = Telemetry(kinematic_telemetry(spec, cat).rows[:-1])
    assert verify(spec, goal, cat, tel=short)["H.evidence_complete"].passed is False


def test_obligations_are_reported_with_their_kinds() -> None:
    spec, goal, cat = family("apartment")
    out = verify(spec, goal, cat)
    assert out["OB-ROBOT"].kind == "obligation_t0" and out["OB-LIGHT"].kind == "obligation_t0"
    assert (
        out["OB-MOVE"].kind == "obligation_dynamic" and out["OB-PROX"].kind == "obligation_dynamic"
    )
    assert out["OB-SHADOW"].passed is None and not out["OB-SHADOW"].hard
    # MA-static sees the t = 0 obligations but nothing of the dynamic ones.
    view = visible_report(out["report"], "MA-static")
    assert {"OB-ROBOT", "OB-LIGHT"} <= {g.gate for g in view.gates}
    assert "OB-MOVE" not in {g.gate for g in view.gates}


def test_every_registry_gate_has_a_coupling_family() -> None:
    """CM2 and OC2 judge a flip by the gate's domains; a registry gate without a family would count
    every flip as outside the patch's domains."""
    from scenelab.contracts.v2.blame import GATE_DOMAINS, NO_DOMAIN_GATES, coupling, gate_family
    from scenelab.contracts.v2.patch import EventKind

    for g in (*STATIC, *DYNAMIC):
        assert g.gate in NO_DOMAIN_GATES or gate_family(g.gate) in GATE_DOMAINS, g.gate
    # The stuck robot repaired by a nav-role change is inside the patch's domain, not coupling.
    c = coupling([EventKind.NAV_ROLE_CHANGED], {"H.dyn_stuck": False}, {"H.dyn_stuck": True})
    assert not c.cm2 and c.cm1
    # A build flip is infrastructure, never coupling.
    assert not coupling([EventKind.LIGHT_CHANGED], {"H.compiles": True}, {"H.compiles": False}).cm2


# --- telemetry files per robot (E2's ask, 2026-10-15) -------------------------------------------------
def _csv(tel: Telemetry) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(COLUMNS))
    writer.writeheader()
    for r in tel.rows:
        writer.writerow({k: "" if r.get(k) is None else r.get(k) for k in COLUMNS})
    return out.getvalue()


def test_one_telemetry_file_per_robot(tmp_path: Path) -> None:
    spec, goal, cat = family("apartment")
    folder = tmp_path / "telemetry"
    folder.mkdir()
    (folder / "jackal_0.csv").write_text(_csv(kinematic_telemetry(spec, cat)), encoding="utf-8")
    tels = load_robot_telemetry(folder, spec.robots)
    assert set(tels) == {"jackal_0"} and len(tels["jackal_0"].rows) == 1601
    out = verify(spec, goal, cat, tels=tels)
    assert out["H.evidence_complete"].passed is True and out["H.dyn_stuck"].passed is True
    (folder / "jackal_9.csv").write_text("t\n0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="not in the spec"):
        load_robot_telemetry(folder, spec.robots)
    with pytest.raises(ValueError, match="missing"):
        load_robot_telemetry(tmp_path, spec.robots)


def test_a_missing_robot_file_is_incomplete_evidence() -> None:
    spec, goal, cat = family("apartment")
    out = verify(spec, goal, cat, tels={})
    assert out["H.evidence_complete"].passed is False
    assert out["H.dyn_robot_penetration"].passed is False and out["H.dyn_stuck"].passed is False


def test_limb_margin_is_finite_and_capped() -> None:
    ok = parse_rows(io.StringIO("t,limb_min_margin_m\n0,0.25\n0.02,0.04\n"))
    assert ok.column("limb_min_margin_m") == [0.25, 0.04]
    with pytest.raises(ValueError, match="outside"):
        parse_rows(io.StringIO("t,limb_min_margin_m\n0,0.3\n"))
    assert COLUMNS.index("limb_min_margin_m") == COLUMNS.index("limb_max_pen_m") + 1


def test_per_robot_gates_report_the_earliest_failure() -> None:
    d = next(g for g in DYNAMIC if g.gate == "H.dyn_robot_penetration")

    def gate(_d: object, _s: object, rid: str, _t: Telemetry) -> GateResult:
        failing = {"a": None, "b": 6.0, "c": 4.0}[rid]
        if failing is None:
            return GateResult(gate=d.gate, kind=d.kind, hard=True, passed=True, value=0.002)
        return GateResult(
            gate=d.gate,
            kind=d.kind,
            hard=True,
            passed=False,
            value=0.03,
            t_first_s=failing,
            subject_ids=["cart_01"],
        )

    empty = Telemetry(())
    spec = family("apartment")[0]
    r = _per_robot(d, spec, {"a": empty, "b": empty, "c": empty}, gate)
    assert r.passed is False and r.t_first_s == 4.0 and r.subject_ids == ["cart_01", "c"]
    ok = _per_robot(d, spec, {"a": empty}, gate)
    assert ok.passed is True and ok.value == 0.002
    assert _per_robot(d, spec, {}, gate).passed is False
