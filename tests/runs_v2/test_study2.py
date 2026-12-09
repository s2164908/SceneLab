"""S3-B22: the Study 2 orchestrators behind the run scheduler, offline (scripted roles, fake
executor): every organisation completes a run and repairs the stuck robot through the role that owns
the blamed prefix; write scopes, merge conflicts, Fn bounces and requests, Hi's review, Hy's
notifications (and their absence in Hy-inv), SC's self-revision and the call and token caps."""

from __future__ import annotations

import json
from decimal import Decimal
from itertools import count
from typing import Any

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles, RoleCall
from scenelab.runs_v2.scheduler import Cost, RunScheduler
from scenelab.runs_v2.study2 import (
    CELL_OF_ORG,
    CHILD_CALLS,
    EVENT_CALLS,
    FN_BOUNCES,
    ORGS,
    ROOT_CALLS,
    ROOTS_PER_RUN,
    Q2Org,
    Study2Roles,
    prompt_name,
)
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_ma_roles import BASE, CAT, GOAL, ScriptedModel
from tests.runs_v2.test_single_agent import FakeEvidence

CARVE = {"op": "replace", "path": "/objects/cart_01/nav/role", "value": "obstacle_carving"}


def move(oid: str, x: float, y: float, z: float, yaw: float = 0.0) -> dict[str, Any]:
    return {
        "op": "move_object",
        "id": oid,
        "transform": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": yaw, "uniform_scale": 1.0},
    }


ONTO_TABLE = move("chair_01", 5.5, 0.0, 3.2, 180.0)
BACK = move("chair_01", 5.5, 0.0, 2.55, 180.0)


def _ctx(call: RoleCall) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for b in call.blocks:
        if b["type"] == "text" and b["text"].startswith("{"):
            out.update(json.loads(b["text"]))
    return out


class Q2Model:
    """Plays every construction role (and, through ``ScriptedModel``, the functional critic and the
    ranker).  At a root, whoever writes lighting sets a new exposure; in a child, whoever is
    handed the stuck-cart finding and writes object navigation makes the cart carve.  ``extra``
    adds scripted ops per (role, stage)."""

    def __init__(self, extra: dict[tuple[str, str], list[dict[str, Any]]] | None = None) -> None:
        self.verify = ScriptedModel()
        self.extra = extra or {}
        self.calls: list[tuple[str, str]] = []
        self.systems: list[str] = []
        self.contexts: list[dict[str, Any]] = []
        self.evs = iter([1.5, 1.0, 2.0, 0.5, 1.25, 1.75])
        self.tokens = (1000, 200)
        self.requests: dict[tuple[str, str], dict[str, Any]] = {}

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        if call.role in ("functional_critic", "vision_critic", "ranker"):
            return self.verify(call)
        ctx = _ctx(call)
        self.systems.append(call.system)
        stage, writes = ctx["stage"], set(ctx["scope"]["writes"])
        findings = ctx.get("live_findings", [])
        self.calls.append((call.role, stage))
        self.contexts.append(ctx)
        ops = list(self.extra.get((call.role, stage), []))
        hinted = any(
            h.startswith("/objects/cart_01/nav") for f in findings for h in f["pointer_hints"]
        )
        if hinted and "object_nav" in writes:
            ops.append(CARVE)
        elif stage in ("plan", "draft") and "lighting" in writes and "live_findings" not in ctx:
            ops.append(
                {"op": "replace", "path": "/lighting/exposure/fixed_ev", "value": next(self.evs)}
            )
        reply: dict[str, Any] = {"rationale": "r", "ops": ops}
        if (call.role, stage) in self.requests:
            reply["requests"] = [self.requests[call.role, stage]]
        cost = Cost(
            calls=1, usd=Decimal("0.001"), input_tokens=self.tokens[0], output_tokens=self.tokens[1]
        )
        return json.dumps(reply), cost


def fake_prompts(name: str) -> tuple[str, str]:
    return f"prompt {name}", sha256_hex(name.encode())


# Hi-obj runs at N = 5 with five object owners (D6): the canonical apartment without its shelf (nothing names it)
FIVE = BASE.model_copy(
    update={"objects": {k: v for k, v in BASE.objects.items() if k != "shelf_01"}}
)


def roles_for(org: Q2Org, model: Q2Model) -> Study2Roles:
    cell = CELL_OF_ORG[org]
    ticks = count()
    budget = Budget(caps_for(cell), clock=lambda: float(next(ticks)))
    verifier = MARoles(
        call=model,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell=cell,
        budget=budget,
        evidence=FakeEvidence(),
        vision=False,
    )
    return Study2Roles(
        org=org,
        call=model,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        seed=FIVE if org == "Hi-obj" else BASE,
        budget=budget,
        verifier=verifier,
        prompts=fake_prompts,
    )


def run(org: Q2Org, model: Q2Model | None = None) -> tuple[Study2Roles, Any, Q2Model]:
    model = model or Q2Model()
    roles = roles_for(org, model)
    s = RunScheduler(
        cell=CELL_OF_ORG[org],
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=roles.budget,
        catalogue=CAT,
        goal=GOAL,
        roots=ROOTS_PER_RUN,
    )
    return roles, s.run(), model


def steps(roles: Study2Roles, **match: str) -> list[Any]:
    return [s for s in roles.steps if all(getattr(s, k) == v for k, v in match.items())]


# --- every organisation, end to end --------------------------------------------------------------
REPAIRER = {
    "SC": "all",
    "Fn": "motion",
    "Hi": "supervisor",
    "Hi-obj": "supervisor",
    "Hy": "composition",
    "Hy-inv": "composition",
}


@pytest.mark.parametrize("org", ORGS)
def test_each_organisation_completes_a_run_and_routes_the_repair(org: Q2Org) -> None:
    roles, result, model = run(org)
    roots = [c for c in result.candidates if c.kind == "root"]
    assert len(roots) == ROOTS_PER_RUN and all(c.executed for c in roots)
    assert (
        result.selected is not None
        and result.selected.spec.objects["cart_01"].nav.role == "obstacle_carving"
    )
    # The router handed the stuck-cart finding to the role owning /objects/cart_01/nav/role.
    assert any(REPAIRER[org] in s.roles for s in steps(roles, stage="route"))
    # Caps: 8 construction calls per root, 4 per child; no vision critic was asked.
    assert all(
        n <= (ROOT_CALLS if u.startswith("root") else CHILD_CALLS)
        for u, n in roles.unit_calls.items()
    )
    assert not any(c.role == "vision_critic" for c in model.verify.calls)
    assert roles.prompt_hashes and set(roles.prompt_hashes) == {
        prompt_name(org, r) for r, _ in model.calls
    }


def test_every_executed_candidate_maps_to_its_construction_unit() -> None:
    roles, result, _ = run("Hy")
    proposed = {s.spec_sha256: s.unit for s in steps(roles, stage="result", outcome="proposed")}
    for c in result.candidates:
        assert c.spec_sha256 in proposed
        assert proposed[c.spec_sha256].startswith("root-" if c.kind == "root" else "child-")


def test_the_repair_goes_to_the_owner_of_the_blamed_prefix() -> None:
    for org in ORGS:
        roles, _, _ = run(org)
        debug_writers = {
            s.role for s in roles.steps if s.unit.startswith("child-") and s.outcome == "patch"
        }
        assert debug_writers == {REPAIRER[org]}, org


def test_root_authoring_sequences() -> None:
    expected = {
        "SC": [("all", "draft")],
        "Fn": [
            (r, "draft") for r in ("layout", "placement", "motion", "physics", "lighting", "camera")
        ],
        "Hi": [
            ("supervisor", "plan"),
            ("zone_owner_1", "draft"),
            ("zone_owner_2", "draft"),
            ("zone_owner_3", "draft"),
            ("robot_owner", "draft"),
            ("lights_owner", "draft"),
            ("supervisor", "review"),
        ],
        "Hy-inv": [
            ("composition", "plan"),
            ("zone_owner_1", "draft"),
            ("zone_owner_2", "draft"),
            ("zone_owner_3", "draft"),
            ("robot_owner", "draft"),
            ("lighting_service", "draft"),
        ],
    }
    for org, seq in expected.items():
        roles = roles_for(org, model := Q2Model())  # type: ignore[arg-type]
        specs, cost = roles.roots(1)
        assert model.calls == seq, org
        assert len(specs) == 1 and cost.calls == len(seq)
        assert specs[0].lighting.exposure.fixed_ev == 1.5


def test_hi_obj_owns_one_object_per_owner() -> None:
    roles = roles_for("Hi-obj", Q2Model())
    assert roles.object_owners == {
        oid: f"object_owner_{k + 1}" for k, oid in enumerate(sorted(FIVE.objects))
    }
    model = Q2Model()
    roles = roles_for("Hi-obj", model)
    roles.roots(1)
    assert [r for r, _ in model.calls] == [
        "supervisor",
        *[f"object_owner_{k}" for k in range(1, 6)],
        "supervisor",
    ]
    assert len(model.calls) <= ROOT_CALLS


# --- write scopes and merges ---------------------------------------------------------------------
def test_an_out_of_scope_patch_is_refused_and_logged() -> None:
    move_table = move("table_01", 5.4, 0.0, 3.2)
    model = Q2Model({("zone_owner_1", "draft"): [move_table]})  # the hall owner touches the kitchen
    roles = roles_for("Hi", model)
    specs, _ = roles.roots(1)
    assert specs[0].objects["table_01"].transform.position.x == 5.5
    denied = steps(roles, role="zone_owner_1", outcome="access_denied")
    assert denied and denied[0].codes == ("ACCESS_DENIED",)


def test_parallel_owners_cannot_add_objects_and_a_merge_that_no_longer_applies_is_recorded() -> (
    None
):
    # Two parallel owners each add an object called ``stool_01``: Study 2's inventory is fixed (the manager's ruling
    # (A) of 26 Oct), so both are refused against the snapshot and nothing merges.
    def add(zone: str, x: float) -> dict[str, Any]:
        return {
            "op": "add_object",
            "id": "stool_01",
            "asset_id": "chair",
            "zone_id": zone,
            "transform": {
                "position": {"x": x, "y": 0.0, "z": 3.5},
                "yaw_deg": 0.0,
                "uniform_scale": 1.0,
            },
            "support": {"kind": "floor", "ref_id": None},
        }

    model = Q2Model(
        {
            ("zone_owner_1", "draft"): [add("z_hall", 0.6)],
            ("zone_owner_2", "draft"): [add("z_kitchen", 3.6)],
        }
    )
    roles = roles_for("Hy-inv", model)
    specs, _ = roles.roots(1)
    assert "stool_01" not in specs[0].objects
    denied = steps(roles, stage="draft", outcome="access_denied")
    assert sorted(s.role for s in denied) == ["zone_owner_1", "zone_owner_2"]
    assert all(s.codes == ("ACCESS_DENIED",) for s in denied)
    # a merge whose operations no longer apply to the merged draft (here: a move of an object the draft lacks) is
    # recorded as a conflict and not applied
    from scenelab.contracts.v2.patch import ScenePatch
    from scenelab.runs_v2.study2 import _Unit

    doc = specs[0].model_dump(mode="json")
    doc["objects"].pop("chair_01")
    unit = _Unit("merge-test", specs[0], ROOT_CALLS, doc)
    stale = ScenePatch.model_validate(
        {"parent_id": "0" * 32, "ops": [move("chair_01", 5.5, 0.0, 2.4, 180.0)]}
    ).ops
    assert roles._accept_merge(unit, "zone_owner_2", list(stale)) is False
    assert roles.steps[-1].outcome == "conflict" and roles.steps[-1].role == "zone_owner_2"
    assert unit.doc is doc and unit.ops == []


# --- Fn: bounces and requests --------------------------------------------------------------------
def test_fn_bounces_a_failed_precheck_to_the_owning_role() -> None:
    model = Q2Model({("placement", "draft"): [ONTO_TABLE], ("placement", "bounce"): [BACK]})
    roles = roles_for("Fn", model)
    specs, _ = roles.roots(1)
    assert ("placement", "bounce") in model.calls
    assert (
        model.calls.index(("placement", "bounce")) == model.calls.index(("placement", "draft")) + 1
    )
    assert specs[0].objects["chair_01"].transform.position.z == 2.55
    assert len([c for c in model.calls if c[1] == "bounce"]) <= FN_BOUNCES


def test_fn_bounces_stop_at_two() -> None:
    model = Q2Model({("placement", "draft"): [ONTO_TABLE]})  # never repaired
    roles = roles_for("Fn", model)
    roles.roots(1)
    # One bounce per checkpoint (after Placement, after Motion), so at most two.
    assert len([c for c in model.calls if c[1] == "bounce"]) == FN_BOUNCES
    assert roles.unit_calls["root-0"] == 6 + FN_BOUNCES


def test_fn_requests_reach_an_earlier_role_once_and_hi_drops_them() -> None:
    model = Q2Model()
    model.requests[("lighting", "draft")] = {
        "to_role": "layout",
        "pointer": "/shell",
        "reason": "widen the window",
    }
    roles = roles_for("Fn", model)
    roles.roots(1)
    assert ("layout", "request") in model.calls and model.calls.count(("layout", "request")) == 1
    model = Q2Model()
    model.requests[("lights_owner", "draft")] = {
        "to_role": "zone_owner_1",
        "pointer": "/objects/shelf_01",
        "reason": "r",
    }
    roles = roles_for("Hi", model)
    roles.roots(1)
    assert not any(stage == "request" for _, stage in model.calls)
    assert steps(roles, stage="request", outcome="dropped")


# --- Hy: notifications ---------------------------------------------------------------------------
NUDGE_MUG = move("mug_01", 5.45, 0.75, 3.2)


def test_hy_notifies_at_most_two_roles_and_hy_inv_none() -> None:
    hy = Q2Model({("zone_owner_2", "draft"): [NUDGE_MUG]})
    roles_hy = roles_for("Hy", hy)
    roles_hy.roots(1)
    notified = [c for c in hy.calls if c[1] == "notify"]
    assert 1 <= len(notified) <= EVENT_CALLS
    assert {r for r, _ in notified} <= {"composition", "lighting_service", "robot_owner"}
    ev = steps(roles_hy, stage="events")[0]
    assert ev.outcome == "sent" and "PLACEMENT_CHANGED" in ev.events
    message = next(ctx for ctx in hy.contexts if ctx["stage"] == "notify")["events"]
    assert {"event", "pointers", "before_sha256", "after_sha256"} <= set(message[0])

    inv = Q2Model({("zone_owner_2", "draft"): [NUDGE_MUG]})
    roles_inv = roles_for("Hy-inv", inv)
    roles_inv.roots(1)
    assert not any(stage == "notify" for _, stage in inv.calls)
    ev_inv = steps(roles_inv, stage="events")[0]
    assert ev_inv.outcome == "logged" and ev_inv.events == ev.events and ev_inv.roles == ev.roles


def test_hy_breaks_a_failing_merge_with_composition() -> None:
    model = Q2Model({("zone_owner_2", "draft"): [ONTO_TABLE]})
    roles = roles_for("Hy-inv", model)
    roles.roots(1)
    assert model.calls[-1] == ("composition", "tie_break")
    assert "rejection" in model.contexts[-1]


# --- SC: self-revision ---------------------------------------------------------------------------
def test_sc_revises_until_the_full_check_passes() -> None:
    model = Q2Model({("all", "draft"): [ONTO_TABLE], ("all", "revise"): [BACK]})
    roles = roles_for("SC", model)
    specs, _ = roles.roots(1)
    assert model.calls == [("all", "draft"), ("all", "revise")]
    assert model.contexts[-1]["rejection"]["code"] == "PRECHECK_FAIL"
    assert specs[0].objects["chair_01"].transform.position.z == 2.55


def test_sc_revision_stops_at_the_root_cap() -> None:
    model = Q2Model({("all", "draft"): [ONTO_TABLE]})
    roles = roles_for("SC", model)
    roles.roots(1)
    assert len(model.calls) == ROOT_CALLS and roles.unit_calls["root-0"] == ROOT_CALLS


# --- caps and contracts ---------------------------------------------------------------------------
def test_construction_tokens_are_capped() -> None:
    from scenelab.runs_v2.study2 import CONSTRUCTION_INPUT_TOKENS

    model = Q2Model()
    per_call = CONSTRUCTION_INPUT_TOKENS * 3 // 5  # the second call takes the run past the cap
    model.tokens = (per_call, 1_000)
    roles = roles_for("Hi", model)
    roles.roots(1)
    assert len(model.calls) == 2 and steps(roles, outcome="no_budget")
    assert roles.input_tokens == 2 * per_call


def test_a_malformed_reply_is_a_failure_not_a_crash() -> None:
    roles = roles_for("Fn", Q2Model())
    roles.call = lambda call: ("not json", Cost(calls=1))
    specs, cost = roles.roots(1)
    assert specs == [] and cost.calls == 6 and len(roles.failures) == 6


def test_a_fenced_construction_reply_is_parsed() -> None:
    roles = roles_for("SC", Q2Model())
    ev = {"op": "replace", "path": "/lighting/exposure/fixed_ev", "value": 1.5}
    roles.call = lambda call: (
        "```json\n" + json.dumps({"rationale": "r", "ops": [ev]}) + "\n```",
        Cost(calls=1),
    )
    specs, _ = roles.roots(1)
    assert not roles.failures and specs[0].lighting.exposure.fixed_ev == 1.5


def test_study2_never_uses_the_vision_critic() -> None:
    model = Q2Model()
    roles = roles_for("Hy", model)
    roles.verifier.vision = True
    with pytest.raises(ValueError, match="vision"):
        Study2Roles(
            org="Hy",
            call=model,
            task_prompt="t",
            goal=GOAL,
            catalogue=CAT,
            seed=BASE,
            budget=roles.budget,
            verifier=roles.verifier,
        )


def test_prompt_names() -> None:
    assert prompt_name("SC", "all") == "sc_constructor"
    assert (
        prompt_name("Hy-inv", "zone_owner_3")
        == prompt_name("Hy", "zone_owner_1")
        == "hy_zone_owner"
    )
    assert prompt_name("Hi-obj", "object_owner_5") == "hiobj_object_owner"
    assert prompt_name("Fn", "camera") == "fn_camera"


@pytest.mark.parametrize("org", ORGS)
def test_construction_roles_see_scene_spec_v2s_schema(org: Q2Org) -> None:
    """Parity with Study 1's evolution: a role that writes scene values sees the schema they must fit, and, since
    the pre-merge review (D7), ScenePatch v2's schema for the shapes of its operations."""
    from scenelab.runs_v2.ma_roles import SCENE_SCHEMA
    from scenelab.runs_v2.study2 import PATCH_SCHEMA

    _, _, model = run(org)
    assert model.systems and all(
        SCENE_SCHEMA in s and s.endswith(PATCH_SCHEMA) for s in model.systems
    )


def test_construction_roles_keep_the_planners_settings() -> None:
    """03 §6: identical in every organisation, and a root is a whole scene (the SC dry run stopped on
    max_tokens at 16,384 with no text)."""
    from scenelab.runs_v2.ma_roles import ROLE_LIMITS
    from scenelab.runs_v2.study2 import EFFORT, MAX_OUTPUT_TOKENS

    assert ROLE_LIMITS["planner"] == (EFFORT, MAX_OUTPUT_TOKENS)


def test_the_construction_token_budget_fits_a_repair_round() -> None:
    """DEC-45: under Claude Haiku 5.5 the dry runs spent 80k to 110k output tokens on two roots, so
    the budget holds two roots and six children with room, identical in every organisation."""
    from scenelab.runs_v2.study2 import CONSTRUCTION_INPUT_TOKENS, CONSTRUCTION_OUTPUT_TOKENS

    assert (CONSTRUCTION_INPUT_TOKENS, CONSTRUCTION_OUTPUT_TOKENS) == (2_000_000, 640_000)  # D1


# --- the fixed inventory (the manager's ruling (A) of 26 Oct; Prereg-2 checklist §3.2, pending the operator) -------
ADD_STOOL = {
    "op": "add_object",
    "id": "stool_01",
    "asset_id": "chair",
    "zone_id": "z_kitchen",
    "transform": {"position": {"x": 3.6, "y": 0.0, "z": 3.5}, "yaw_deg": 0.0, "uniform_scale": 1.0},
    "support": {"kind": "floor", "ref_id": None},
}
INVENTORY_WRITES = {
    "remove": [{"op": "remove_object", "id": "chair_01"}],
    "replace": [{"op": "replace", "path": "/objects/chair_01/asset_id", "value": "mug"}],
    "add": [ADD_STOOL],
}


def _placer(roles: Study2Roles, doc: dict[str, Any]) -> str:
    """The role of this organisation that may move ``chair_01`` (its zone's, its object's or the fixed role's)."""
    from scenelab.contracts.v2.patch import ScenePatch

    candidates = [
        *roles.write_map.roles,
        "zone_owner_2",
        *sorted(set((roles.object_owners or {}).values())),
    ]
    ops = list(ScenePatch.model_validate({"parent_id": "0" * 32, "ops": [move("chair_01", 5.5, 0.0, 2.4, 180.0)]}).ops)  # fmt: skip
    able = [r for r in candidates if roles._scoped_apply(doc, r, ops)[1] == ()]
    assert able, roles.org
    return able[0]


@pytest.mark.parametrize("org", ORGS)
@pytest.mark.parametrize("write", sorted(INVENTORY_WRITES))
def test_every_organisation_keeps_the_seeds_inventory(
    org: Q2Org, write: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scenelab.contracts.v2.patch import ScenePatch

    roles = roles_for(org, Q2Model())
    doc = roles.seed.model_dump(mode="json")
    role = _placer(roles, doc)
    ops = list(
        ScenePatch.model_validate({"parent_id": "0" * 32, "ops": INVENTORY_WRITES[write]}).ops
    )
    child, codes = roles._scoped_apply(doc, role, ops)
    assert child is None and codes == ("ACCESS_DENIED",), (org, role, write)
    # the same write by the same role passes every other check: the inventory rule alone refuses it (in Hi-obj an
    # object owner may write only its own objects, so an added object was already outside its scope)
    monkeypatch.setattr(Study2Roles, "_inventory_changed", lambda self, child: [])
    allowed, codes = roles._scoped_apply(doc, role, ops)
    if (org, write) == ("Hi-obj", "add"):
        assert allowed is None and codes == ("ACCESS_DENIED",)
    else:
        assert allowed is not None and codes == (), (org, role, write, codes)


def test_the_inventory_rule_names_what_changed_and_leaves_motion_and_lights_writable() -> None:
    from scenelab.contracts.v2.scene import SceneSpec

    roles = roles_for("Hy", Q2Model())
    doc = roles.seed.model_dump(mode="json")
    assert roles._inventory_changed(roles.seed) == []
    changed = json.loads(json.dumps(doc))
    del changed["objects"]["chair_01"]
    changed["objects"]["mug_01"]["asset_id"] = "chair"
    changed["objects"]["stool_01"] = {**doc["objects"]["table_01"], "zone_id": "z_kitchen"}
    assert roles._inventory_changed(SceneSpec.model_validate(changed)) == [
        "/objects/chair_01: removed",
        "/objects/mug_01/asset_id: replaced",
        "/objects/stool_01: added",
    ]
    # the prompt's other work stays writable: the mover's motion, lights, the route, arrangements
    moved = json.loads(json.dumps(doc))
    moved["objects"]["cart_01"]["motion"] = {"kind": "none", "keyframes": []}
    moved["objects"]["chair_01"]["transform"]["position"]["z"] = 2.4
    moved["lighting"]["exposure"]["fixed_ev"] = 1.5
    assert roles._inventory_changed(SceneSpec.model_validate(moved)) == []
