"""OC1 by D4's rule (settled 23 Oct): which failures count, their parties, and attribution per organisation."""

from __future__ import annotations

import copy
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.geometry import Obb2
from scenelab.eval_v2.oc1 import NOT_APPLICABLE, NoTraces, TraceResolver, conflicts, oc1_run
from scenelab.eval_v2.study2 import Instance, analyze_study2
from tests.eval_v2.test_analyze import BASE_G
from tests.runs_v2.test_record import edit

SPEC = json.loads(Path("fixtures/v2/scenes/apartment_canonical.json").read_text(encoding="utf-8"))
CATALOGUE = Catalogue.model_validate_json(
    Path("fixtures/v2/catalogues/apartment_dev.json").read_bytes()
)


def fail(gate: str, kind: str = "dynamic", hard: bool = True, **kw: Any) -> GateResult:
    return GateResult(gate=gate, kind=kind, hard=hard, passed=False, **kw)  # type: ignore[arg-type]


def report(*results: GateResult) -> GateReport:
    return GateReport(
        candidate_id=uuid.uuid4(),
        spec_sha256="0" * 64,
        episode_seed=0,
        built=True,
        results=list(results),
        worker_seconds=1.0,
    )


@dataclass
class Fixed:
    """A resolver that recovers fixed parties (the trace's answer)."""

    found: str | None = None

    def blocker(self, candidate_id: str, robot_id: str, t: float) -> str | None:
        return self.found

    def pusher(self, candidate_id: str, prop_id: str, t: float) -> str | None:
        return self.found

    def ghost_occluder(self, candidate_id: str) -> str | None:
        return None


class PushOnly(Fixed):
    """Recovers a pusher only (BASE_G's own stuck failures stay unattributed)."""

    def blocker(self, candidate_id: str, robot_id: str, t: float) -> str | None:
        return None

    def pusher(self, candidate_id: str, prop_id: str, t: float) -> str | None:
        return "cart_01"


def one(org: str, result: GateResult, spec: dict[str, Any] = SPEC, resolver: Any = None) -> Any:
    found, unpromoted = conflicts(org, "c1", report(result), spec, CATALOGUE, resolver=resolver)
    return found, unpromoted


def test_a_robot_prop_contact_is_cross_group_in_every_decomposition_but_not_in_sc() -> None:
    contact = fail("H.dyn_robot_penetration", subject_ids=["jackal_0", "chair_01"])
    (hy,), _ = one("Hy", contact)
    assert hy.cross_group and hy.owners == ("robot_owner", "zone_owner_2") and hy.kind == "dynamic"
    (fn,), _ = one("Fn", contact)
    assert fn.cross_group and fn.owners == ("motion", "placement")
    (sc,), _ = one("SC", contact)
    assert sc.owners == ("all",) and not sc.cross_group
    # the cart moves: under Fn its motion and the robot's are both Motion's, one group
    (fn_cart,), _ = one("Fn", fail("H.dyn_robot_penetration", subject_ids=["jackal_0", "cart_01"]))
    assert fn_cart.owners == ("motion",) and not fn_cart.cross_group


def test_static_penetration_recomputes_its_pair_and_attributes_through_zones_or_objects() -> None:
    spec = copy.deepcopy(SPEC)
    spec["objects"]["chair_01"]["transform"]["position"] |= {"x": 5.5, "z": 3.0}  # into the table
    pen = fail("H.static_penetration", kind="static", value=0.2, threshold=0.01)
    (hy,), _ = one("Hy", pen, spec)
    assert {p for p, _ in hy.parties} == {"chair_01", "table_01"} and hy.kind == "static"
    assert hy.owners == ("zone_owner_2",) and not hy.cross_group  # same zone
    (hi_obj,), _ = one("Hi-obj", pen, spec)
    assert hi_obj.cross_group and len(hi_obj.owners) == 2  # one owner per object
    (clean,), _ = one("Hy", pen)  # no box overlap: the pre-roll's measure failed it
    assert clean.unattributed and not clean.cross_group


def test_stuck_needs_its_blocker_from_the_trace_else_it_is_unattributed() -> None:
    stuck = fail("H.dyn_stuck", subject_ids=["jackal_0"], t_first_s=8.0)
    (none,), _ = one("Hy", stuck, resolver=NoTraces())
    assert none.unattributed and not none.cross_group
    (cart,), _ = one("Hy", stuck, resolver=Fixed("cart_01"))
    assert cart.cross_group and cart.owners == ("robot_owner", "zone_owner_1")


def test_shadows_count_only_once_promoted_and_attribute_by_flags_and_light() -> None:
    soft = fail("H.dyn_shadow_presence", hard=False, subject_ids=["cart_01"])
    found, unpromoted = one("Hi", soft)
    assert found == [] and unpromoted == 1
    promoted = fail("H.dyn_shadow_presence", subject_ids=["cart_01"])
    (hi,), _ = one("Hi", promoted)
    assert hi.cross_group and hi.owners == ("lights_owner", "zone_owner_1") and hi.shadow
    (hy,), _ = one("Hy", promoted)
    assert hy.owners == ("lighting_service",) and not hy.cross_group
    (ghost,), _ = one("Hi", fail("H.dyn_shadow_ghost"))
    assert ghost.unattributed  # no stored capture: the occluder is unknown


def test_prop_displacement_is_exploratory_and_never_in_oc1() -> None:
    push = fail("H.dyn_prop_displacement", subject_ids=["chair_01"], t_first_s=9.0)
    (x,), _ = one("Hy", push, resolver=Fixed("cart_01"))
    assert x.exploratory and x.cross_group
    rec = _record_with(push)
    out = oc1_run(rec, "Hy", CATALOGUE, resolver=PushOnly())
    assert out["dynamic"]["k"] == 0 and out["exploratory_prop_displacement"]["k"] == 1


def _record_with(*failures: GateResult) -> Any:
    doc = BASE_G.model_dump(mode="json")
    first = doc["candidates"][0]
    first["report"]["results"] = [
        r for r in first["report"]["results"] if r["gate"] not in {f.gate for f in failures}
    ] + [f.model_dump(mode="json") for f in failures]
    return edit(BASE_G, candidates=doc["candidates"], cell="Q2-Hy")


def test_a_run_reports_static_dynamic_the_no_shadow_line_and_sc_as_not_applicable() -> None:
    rec = _record_with(
        fail("H.dyn_robot_penetration", subject_ids=["jackal_0", "chair_01"]),
        fail("H.dyn_shadow_presence", subject_ids=["cart_01"]),
    )
    hi = oc1_run(rec, "Hi", CATALOGUE)
    executed = hi["executed"]
    assert hi["dynamic"]["k"] == 1 and hi["dynamic"]["n"] == executed
    assert hi["dynamic"]["conflicts"] == 2 and hi["dynamic_no_shadow"]["k"] == 1
    baseline = oc1_run(_record_with(), "Hi", CATALOGUE)[
        "unattributed"
    ]  # BASE_G's stuck failures: no trace
    assert hi["static"]["k"] == 0 and hi["unattributed"] == baseline >= 1
    shadow_only = oc1_run(
        _record_with(fail("H.dyn_shadow_presence", subject_ids=["cart_01"])), "Hi", CATALOGUE
    )
    assert shadow_only["dynamic"]["k"] == 1 and shadow_only["dynamic_no_shadow"]["k"] == 0
    sc = oc1_run(rec, "SC", CATALOGUE)
    assert sc["dynamic"] == {"not_applicable": NOT_APPLICABLE}
    # every eligible failure counts in any grouping, attributed or not (candidate 0 already fails stuck)
    sc_base = oc1_run(_record_with(), "SC", CATALOGUE)["eligible_any_grouping"]["dynamic"]["k"]
    assert sc["eligible_any_grouping"]["dynamic"]["k"] == sc_base >= 1


def test_q2_h1_reads_hi_minus_hy_and_a_tie_blocks_the_sentence() -> None:
    contact = fail("H.dyn_robot_penetration", subject_ids=["jackal_0", "chair_01"])
    runs, instances = [], {}
    for p, hi_conflict in (("p1", True), ("p2", True), ("p3", False)):
        for org in ("Hi", "Hy"):
            base = _record_with(contact) if (org == "Hi" and hi_conflict) else _record_with()
            task = f"q2-{p}-n30-s0"
            runs.append(edit(base, run_id=str(uuid.uuid4()), cell=f"Q2-{org}", task_id=task,
                             dvc={"valid": True, "per_seed": {"11": True, "22": True, "33": True}}, dvc_heldout=None))  # fmt: skip
            instances[task] = Instance(p, 30)
    out = analyze_study2(runs, instances, catalogue=CATALOGUE)["q2_h1"]
    primary = out["primary"]
    assert out["pairs"] == 3 and primary["signs"] == {"negative": 0, "zero": 1, "positive": 2}
    assert primary["directional"] is None  # p3 ties
    assert "secondary_no_shadow" in out


@dataclass
class _Sample:
    id: str
    t: float
    box: Obb2

    def footprint(self) -> Obb2:
        return self.box


@dataclass
class _Nav:
    x: float
    z: float

    @property
    def position(self) -> Any:
        return type("P", (), {"x": self.x, "z": self.z})()

    yaw_deg: float = 0.0


class _Trace:
    def __init__(self, objects: list[_Sample], robot: tuple[float, float]):
        self.objects = objects
        self.robot = robot

    def robot_at(self, robot_id: str, t: float) -> _Nav:
        return _Nav(*self.robot)


def test_the_trace_resolver_finds_a_blocker_within_10_cm_and_a_pusher_over_the_last_second() -> (
    None
):
    from scenelab.contracts.v2.scene import SceneSpec

    spec = SceneSpec.model_validate(SPEC)
    res = TraceResolver(Path("/nonexistent"), {"c1": spec}, CATALOGUE)
    info = CATALOGUE.robot_prefabs[spec.robots["jackal_0"].prefab_id]
    edge = (
        1.0 + info.length_m / 2
    )  # the robot at x = 1.0 faces +x? its box spans half-width and length
    near = _Sample("cart_01", 7.5, Obb2(1.0, 1.0 + info.length_m / 2 + 0.3 + 0.05, 0.3, 0.3, 0.0))
    far = _Sample("shelf_01", 7.5, Obb2(5.0, 3.0, 0.3, 0.3, 0.0))
    res._cache["c1"] = _Trace([near, far], (1.0, 1.0))
    assert res.blocker("c1", "jackal_0", 8.0) == "cart_01"
    res._cache["c1"] = _Trace([_Sample("cart_01", 7.5, Obb2(4.0, 3.0, 0.3, 0.3, 0.0))], (1.0, 1.0))
    assert res.blocker("c1", "jackal_0", 8.0) is None
    prop = _Sample("chair_01", 8.5, Obb2(3.0, 3.0, 0.2, 0.2, 0.0))
    mover = _Sample("cart_01", 8.5, Obb2(3.0, 3.0 + 0.2 + 0.3 + 0.05, 0.3, 0.3, 0.0))
    res._cache["c1"] = _Trace([prop, mover], (9.0, 9.0))
    assert res.pusher("c1", "chair_01", 9.0) == "cart_01"
    assert res.pusher("c1", "chair_01", 12.0) is None  # outside the last second
    del edge


def test_the_trace_resolver_reads_the_episode_where_the_executor_stores_it_and_finds_dm1b_occluder(
    tmp_path: Path,
) -> None:
    """The stored episode is ``<candidates>/<id>/job/first_in_session/{trace,capture}/`` (``UnityV2Executor``).  From
    it the resolver finds a stuck robot's blocker and DM1b's occluder (the cart, its shadow rendered with its
    cast_shadows off); the ghost's parties are the cart's shadow flag and the sun."""
    from scenelab.contracts.v2.scene import SceneSpec
    from scenelab.verify_v2.shadows import Box
    from scenelab.verify_v2.traces import write_trace
    from tests.verify_v2.test_shadows import CART, _capture, _trace

    spec_doc = copy.deepcopy(SPEC)
    spec_doc["objects"]["cart_01"]["render"]["cast_shadows"] = "off"
    spec = SceneSpec.model_validate(spec_doc)
    episode = tmp_path / "c1" / "job" / "first_in_session"
    chair = Box("chair_01", 1.0, 0.4, 1.83, 0.1, 0.4, 0.1, 0.0)  # 0.02 m beyond the robot's front
    write_trace(_trace(1.0, 1.5, CART, chair), episode / "trace")
    _capture(episode, (1.0, 1.8, -1.0), others=(CART,))
    res = TraceResolver(tmp_path, {"c1": spec}, CATALOGUE)
    assert res.blocker("c1", "jackal_0", 0.0) == "chair_01"
    assert res.ghost_occluder("c1") == "cart_01"
    assert TraceResolver(tmp_path / "none", {"c1": spec}, CATALOGUE).ghost_occluder("c1") is None
    ghost = fail("H.dyn_shadow_ghost", value=0.03, threshold=0.02)
    (hi,), _ = one("Hi", ghost, spec_doc, resolver=res)
    assert hi.parties == (("cart_01", "shadow"), ("sun", "body"))
    assert hi.cross_group and hi.owners == ("lights_owner", "zone_owner_1")
    (hy,), _ = one("Hy", ghost, spec_doc, resolver=res)
    assert hy.owners == ("lighting_service",) and not hy.cross_group
