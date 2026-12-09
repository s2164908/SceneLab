"""S3-B37: exemplar pools (write, load, hash, check), the GoalSpec query, the three retrieval arms, the
exemplar blocks, the contamination canary and the layout distance; Study 3b's planner wrapper and its
build loop offline; the committed pools and the Study 3 lock."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.study3 import TemplateLicence, TemplateSource
from scenelab.paths import repo_root
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles, RoleCall
from scenelab.runs_v2.scheduler import Cost
from scenelab.runs_v2.study3b import ExemplarPlanner, run_instance, static_valid
from scenelab.templates_v2.build import admit, check_pool
from scenelab.templates_v2.extractor import YARD_EXTRACTOR, owned_yard_fragment
from scenelab.templates_v2.pool import (
    Pool,
    contamination,
    exemplar_blocks,
    layout_distance,
    nearest,
    pool_doc,
    query_of,
    retrieve,
    room_type_of,
    write_pool,
)

REPO = repo_root()
YARD = REPO / "catalogue" / "street_yard_v1"
CAT = Catalogue.model_validate_json((YARD / "catalogue.json").read_bytes())
REF = SceneSpec.model_validate_json((YARD / "reference" / "scene.json").read_bytes())
GOAL = GoalSpec.model_validate_json((YARD / "reference" / "goal.json").read_bytes())
APT = REPO / "catalogue" / "apartment_v1"
APT_GOAL = GoalSpec.model_validate_json((APT / "reference" / "goal.json").read_bytes())


def _pool(tmp_path: Path, n: int = 8) -> tuple[Path, Pool]:
    frags, recs = [], []
    for i in range(n):
        ex = owned_yard_fragment(100 + i, exemplar_id=f"ex-y-{i:02d}", catalogue=CAT, reference=REF)
        got = admit(
            ex,
            source=TemplateSource(
                url="https://github.com/s2164908/SceneLab_Prototype",
                commit=None,
                archive_sha256=None,
                retrieved_at="generated",
                item=f"seed:{100 + i}",
            ),
            licence=TemplateLicence(
                spdx="LicenseRef-SceneLab-owned", tier="owned", text_sha256=None
            ),
            extractor=YARD_EXTRACTOR,
            catalogue=CAT,
            reference=REF,
            constants=[],
        )
        assert not isinstance(got, str)
        frags.append(got[0])
        recs.append(got[1])
    doc = pool_doc(
        family="street_yard_v1",
        pool_id="t",
        catalogue_sha256=CAT.sha256(),
        sources=[],
        counts={},
        records=recs,
        fragments=frags,
    )
    path = tmp_path / "street_yard_v1.json"
    digest = write_pool(path, doc)
    pool = Pool.load(path)
    assert pool.sha256 == digest and len(pool.fragments) == n
    return path, pool


def test_a_pool_round_trips_and_its_hash_ignores_layout(tmp_path: Path) -> None:
    path, pool = _pool(tmp_path)
    doc = json.loads(path.read_text())
    pretty = tmp_path / "pretty.json"
    pretty.write_text(json.dumps(doc, indent=3))
    assert Pool.load(pretty).sha256 == pool.sha256
    assert check_pool(path, catalogue=CAT, reference=REF, constants=[]) == []
    assert check_pool(path, catalogue=CAT, reference=REF, constants=[], strict=True) == []


def test_a_tampered_fragment_fails_its_record(tmp_path: Path) -> None:
    path, _ = _pool(tmp_path)
    doc = json.loads(path.read_text())
    eid = sorted(doc["fragments"])[0]
    doc["fragments"][eid]["floor_area_m2"] += 1
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="does not match"):
        Pool.load(path)
    assert check_pool(path, catalogue=CAT, reference=REF, constants=[])


def test_query_of_reads_the_goalspec_only() -> None:
    q = query_of(APT_GOAL)
    assert q.family == "apartment_v1" and q.k == 4 and q.robot_kind == "jackal_ab_v1"
    assert q.room_types == ["hall", "living", "store"]
    assert q.required_object_types == ["cleaning_cart"]
    assert (q.footprint_m.x_m, q.footprint_m.z_m) == (7.0, 3.0)
    assert q.motion_requirements == ["OB-LIGHT", "OB-MOVE", "OB-PROX", "OB-ROBOT", "OB-SHADOW"]
    assert room_type_of("kitchen_2") == "kitchen" and room_type_of("z9") is None


def test_the_three_arms(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    q = query_of(GOAL)
    assert retrieve(pool, q, "EX-none", seed="t").exemplars == []
    r1 = retrieve(pool, q, "EX-rand", seed="t")
    r2 = retrieve(pool, q, "EX-rand", seed="t")
    r3 = retrieve(pool, q, "EX-rand", seed="u")
    assert [e.exemplar_id for e in r1.exemplars] == [e.exemplar_id for e in r2.exemplars]
    assert len(r1.exemplars) == 4 and len({e.exemplar_id for e in r1.exemplars}) == 4
    assert [e.exemplar_id for e in r1.exemplars] != [e.exemplar_id for e in r3.exemplars]
    ret = retrieve(pool, q, "EX-ret", seed="t")
    area = q.footprint_m.x_m * q.footprint_m.z_m
    import math

    dists = [
        abs(math.log(pool.fragments[e.exemplar_id].floor_area_m2 / area)) for e in ret.exemplars
    ]
    assert dists == sorted(dists, reverse=True)  # most similar last
    others = sorted(set(pool.fragments) - {e.exemplar_id for e in ret.exemplars})
    assert all(abs(math.log(pool.fragments[o].floor_area_m2 / area)) >= dists[-1] for o in others)
    small = q.model_copy(update={"k": 99})
    assert retrieve(pool, small, "EX-ret", seed="t").abstain


def test_exemplar_blocks_show_views_labelled_by_letter(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    ret = retrieve(pool, query_of(GOAL), "EX-ret", seed="t")
    blocks = exemplar_blocks(pool, ret)
    assert len(blocks) == 5 and blocks[0]["text"].startswith("Exemplar layouts follow")
    shown = [json.loads(b["text"]) for b in blocks[1:]]
    assert [next(iter(s)) for s in shown] == [
        "exemplar A",
        "exemplar B",
        "exemplar C",
        "exemplar D",
    ]
    blob = json.dumps(shown)
    assert "ex-y-" not in blob and "exemplar_id" not in blob and "seed:" not in blob
    assert exemplar_blocks(pool, retrieve(pool, query_of(GOAL), "EX-none", seed="t")) == []


def test_layout_distance_and_the_canary(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    eid = sorted(pool.fragments)[0]
    frag = pool.fragments[eid]
    spec = SceneSpec.model_validate(
        {
            **REF.model_dump(mode="json"),
            "shell": frag.shell.model_dump(mode="json"),
            "objects": {k: v.model_dump(mode="json") for k, v in frag.objects.items()},
            "zones": {k: v.model_dump(mode="json") for k, v in frag.zones.items()},
            "motifs": {},
        }
    )
    assert layout_distance(spec, frag) == 0.0
    assert nearest(spec, pool) == (eid, 0.0)
    assert layout_distance(REF, frag) > 0.0
    assert contamination('{"rationale": "like FloorPlan1 in AI2-THOR"}') == [
        "AI2-THOR",
        "FloorPlan1",
    ]
    assert contamination(json.dumps(REF.model_dump(mode="json"))) == []


# --- Study 3b ------------------------------------------------------------------------------------- #
class Planner:
    """Returns the reference yard as every root; records the blocks it was given."""

    def __init__(self) -> None:
        self.calls: list[RoleCall] = []

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        self.calls.append(call)
        draft = {"strategy": "motif", "rationale": "A yard.", "scene": REF.model_dump(mode="json")}
        return json.dumps(draft), Cost(
            calls=1, usd=Decimal("0.01"), input_tokens=1000, output_tokens=500
        )


def _report(spec: SceneSpec, cid: uuid.UUID) -> GateReport:
    return GateReport(
        candidate_id=cid,
        spec_sha256=spec.sha256(),
        episode_seed=0,
        built=True,
        worker_seconds=100.0,
        results=[
            GateResult(gate="H.static_penetration", kind="static", hard=True, passed=True),
            GateResult(gate="OB-ROBOT", kind="obligation_t0", hard=True, passed=True),
            GateResult(gate="H.dyn_stuck", kind="dynamic", hard=True, passed=False),
        ],
    )


def test_exemplar_planner_adds_blocks_and_refuses_every_other_role(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    budget = Budget(caps_for("MA-static"))
    model = Planner()
    blocks = exemplar_blocks(pool, retrieve(pool, query_of(GOAL), "EX-rand", seed="t"))
    plain = MARoles(
        call=model,
        task_prompt="p",
        goal=GOAL,
        catalogue=CAT,
        cell="MA-static",
        budget=budget,
        vision=False,
    )
    ex = ExemplarPlanner(
        call=model,
        task_prompt="p",
        goal=GOAL,
        catalogue=CAT,
        cell="MA-static",
        budget=budget,
        vision=False,
        exemplars=blocks,
    )
    plain.roots(1)
    ex.roots(1)
    a, b = model.calls
    assert a.system == b.system and a.prompt_sha256 == b.prompt_sha256
    assert (
        b.blocks[:2] == a.blocks[:2]
        and b.blocks[2 : 2 + len(blocks)] == blocks
        and b.blocks[-1] == a.blocks[-1]
    )
    none = ExemplarPlanner(
        call=model,
        task_prompt="p",
        goal=GOAL,
        catalogue=CAT,
        cell="MA-static",
        budget=budget,
        vision=False,
    )
    none.roots(1)
    assert model.calls[-1].blocks == a.blocks  # EX-none is Study 1's planner request byte for byte
    for method, args in (("critique", ([],)), ("child", (None, "debug")), ("rank", ([],))):
        with pytest.raises(RuntimeError):
            getattr(ex, method)(*args)


def test_run_instance_builds_each_root_once_and_records_provenance(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    executed: list[SceneSpec] = []

    def execute(spec: SceneSpec, cid: uuid.UUID) -> GateReport:
        executed.append(spec)
        return _report(spec, cid)

    out = run_instance(
        task_id="dev-y",
        task_prompt="p",
        goal=GOAL,
        catalogue=CAT,
        pool=pool,
        call=Planner(),
        execute=execute,
        budget=Budget(caps_for("MA-static")),
    )
    assert [r.arm for r in out] == ["EX-none", "EX-rand", "EX-ret"]
    builds = [b for r in out for b in r.builds]
    assert len(builds) == 6
    # The planner returns one scene: each arm's first root builds and its second is a REPEAT (a
    # repeat is refused within an arm, never across arms).
    first = builds[0]
    assert first.validator == "pass" and first.static_valid and not first.dynamic_valid
    assert first.hard_failures == ["H.dyn_stuck"] and first.exemplar_ids == []
    assert [b.validator for b in builds] == ["pass", "REPEAT"] * 3
    assert len(executed) == 3
    rand = out[1].builds[0]
    assert len(rand.exemplar_ids) == 4 and out[1].retrieval["arm"] == "EX-rand"
    assert static_valid(_report(REF, uuid.uuid4()))


def test_provenance_is_set_by_the_system(tmp_path: Path) -> None:
    _, pool = _pool(tmp_path)
    seen: list[SceneSpec] = []

    class Varied(Planner):
        def __init__(self) -> None:
            super().__init__()
            self.n = 0

        def __call__(self, call: RoleCall) -> tuple[str, Cost]:
            self.calls.append(call)
            self.n += 1
            scene: dict[str, Any] = REF.model_dump(mode="json")
            scene["lighting"]["exposure"]["fixed_ev"] = round(0.1 * self.n, 2)
            return json.dumps({"strategy": "motif", "rationale": "r", "scene": scene}), Cost(
                calls=1
            )

    def execute(spec: SceneSpec, cid: uuid.UUID) -> GateReport:
        seen.append(spec)
        return _report(spec, cid)

    out = run_instance(
        task_id="dev-y",
        task_prompt="p",
        goal=GOAL,
        catalogue=CAT,
        pool=pool,
        call=Varied(),
        execute=execute,
        budget=Budget(caps_for("MA-static")),
    )
    assert len(seen) == 6
    assert (
        seen[0].provenance.exemplar_ids == []
        and seen[2].provenance.exemplar_ids == out[1].builds[0].exemplar_ids
    )
    assert seen[4].provenance.exemplar_ids == out[2].builds[0].exemplar_ids


# --- the committed pools and lock ---------------------------------------------------------------- #
def test_the_committed_pools_hold_and_the_lock_is_current() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "study3_pools", REPO / "scripts" / "study3_pools.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.check(strict=False) == []
    lock = json.loads((REPO / "config" / "study3.lock.json").read_text())
    assert lock["study3b"]["k"] == 4 and lock["study3b"]["arms"] == ["EX-none", "EX-rand", "EX-ret"]
    assert lock["study3b"]["pools"]["street_yard_v1"]["fragments"] >= 40
