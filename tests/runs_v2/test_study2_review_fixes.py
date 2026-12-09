"""The Study 2 findings of the pre-merge review fixed on the orchestration side (Prereg-2 readiness D7; lane C,
23 Oct): Composition's own repairs raise Hy's events, a role is never notified of an event only its own changes
raised, typed requests have a budget of their own in Hy and Hy-inv, a child tells the roles its kind, the catalogue
block carries physics materials and tiles, and the organisation's caps, verifier and root count are checked."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.contracts.v2.agents import ConstructionDraft
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.study2 import (
    CELL_OF_ORG,
    EVENT_CALLS,
    REQUEST_CALLS,
    ROOT_CALLS,
    Study2Roles,
    _Unit,
)
from tests.runs_v2.test_ma_roles import BASE, CAT, GOAL
from tests.runs_v2.test_single_agent import FakeEvidence
from tests.runs_v2.test_study2 import Q2Model, fake_prompts, roles_for, run


def _events(roles: Study2Roles, unit_prefix: str) -> list[Any]:
    return [s for s in roles.steps if s.stage == "events" and s.unit.startswith(unit_prefix)]


@pytest.mark.parametrize(("org", "outcome"), [("Hy", "sent"), ("Hy-inv", "logged")])
def test_compositions_repairs_raise_events_and_the_sender_is_never_notified(
    org: str, outcome: str
) -> None:
    """The scripted child: the router hands the stuck-cart finding to Composition, which owns navigation roles and
    makes the cart carve. Taken after its plan, the snapshot left that repair out of the events; from the child's
    start, NAV_ROLE_CHANGED names Composition and the robot owner, and Composition, the sender, is left out."""
    roles, _, _ = run(org)  # type: ignore[arg-type]
    repaired = [
        s
        for s in _events(roles, "child-")
        if "NAV_ROLE_CHANGED" in s.events and s.outcome == outcome
    ]
    assert repaired and all(s.roles == ("robot_owner",) for s in repaired)
    notified = [s for s in roles.steps if s.stage == "notify" and s.unit.startswith("child-")]
    assert bool(notified) == (org == "Hy")  # Hy-inv computes and logs the same, and sends nothing


def test_a_role_is_notified_of_another_roles_change_not_of_its_own() -> None:
    roles = roles_for("Hy", Q2Model())
    before = BASE
    for author, notified in (
        ("composition", ("robot_owner",)),
        ("zone_owner_1", ("composition", "robot_owner")),
    ):
        unit = _Unit("child-x-0", BASE, ROOT_CALLS, BASE.model_dump(mode="json"), kind="debug")
        carved = BASE.model_dump(mode="json")
        carved["objects"]["cart_01"]["nav"]["role"] = "obstacle_carving"
        roles._author(unit, author, carved)
        roles._notify(unit, before)
        (step,) = [s for s in roles.steps if s.stage == "events" and s.unit == unit.name][-1:]
        assert step.events == ("NAV_ROLE_CHANGED",) and step.roles == notified


@pytest.mark.parametrize("org", ["Hy", "Hy-inv"])
def test_hy_requests_have_a_budget_of_their_own(org: str) -> None:
    roles = roles_for(org, Q2Model())  # type: ignore[arg-type]
    unit = _Unit("root-0", BASE, ROOT_CALLS, BASE.model_dump(mode="json"))
    unit.event_calls = EVENT_CALLS  # the notifications have spent theirs
    draft = ConstructionDraft.model_validate(
        {
            "rationale": "r",
            "requests": [
                {"to_role": "robot_owner", "pointer": "/robots", "reason": "clear the hall"}
            ],
        }
    )
    roles._requests(unit, "lighting_service", draft)
    assert unit.request_calls == 1 and any(
        s.stage == "request" and s.role == "robot_owner" for s in roles.steps
    )
    unit.request_calls = REQUEST_CALLS
    roles._requests(unit, "lighting_service", draft)
    assert roles.steps[-1].outcome == "no_budget"


@pytest.mark.parametrize("org", ["SC", "Fn", "Hi", "Hy"])
def test_a_child_tells_the_roles_its_kind_and_the_catalogue_block_is_whole(org: str) -> None:
    _, _, model = run(org)  # type: ignore[arg-type]
    kinds = {c.get("child_kind") for c in model.contexts}
    assert None in kinds and kinds - {None} <= {"debug", "refine"} and kinds - {None}
    assert all(
        {"physics_materials", "tiles"} <= set(c["catalogue"]) for c in model.contexts
    )  # as Study 1's planners see it


def test_the_organisation_runs_under_its_own_caps_verifier_and_root_count() -> None:
    model = Q2Model()

    def roles(budget_cell: str, verifier_cell: str) -> Study2Roles:
        budget = Budget(caps_for(budget_cell))  # type: ignore[arg-type]
        verifier = MARoles(
            call=model,
            task_prompt="t",
            goal=GOAL,
            catalogue=CAT,
            cell=verifier_cell,  # type: ignore[arg-type]
            budget=budget,
            evidence=FakeEvidence(),
            vision=False,
        )
        return Study2Roles(
            org="Hy",
            call=model,
            task_prompt="t",
            goal=GOAL,
            catalogue=CAT,
            seed=BASE,
            budget=budget,
            verifier=verifier,
            prompts=fake_prompts,
        )

    with pytest.raises(ValueError, match="caps and verifier"):
        roles("Q2-Hi", CELL_OF_ORG["Hy"])
    with pytest.raises(ValueError, match="caps and verifier"):
        roles(CELL_OF_ORG["Hy"], "Q2-Hi")
    with pytest.raises(ValueError, match="at most 2 roots"):
        roles(CELL_OF_ORG["Hy"], CELL_OF_ORG["Hy"]).roots(3)  # the scheduler's default is MA's 3


@pytest.mark.parametrize(
    "op",
    [
        {
            "op": "replace",
            "path": "/zones/z_hall/owner_role",
            "value": "zone_owner_2",
        },  # a zone redrawn
        {
            "op": "replace",
            "path": "/objects/chair_01/zone_id",
            "value": "z_hall",
        },  # an object moved zone
        {
            "op": "add",
            "path": "/zones/z_extra",
            "value": {
                "aabb_xz": {"min_x": 3.0, "min_z": 4.0, "max_x": 7.0, "max_z": 6.0},
                "owner_role": "zone_owner_3",
            },
        },  # a zone added
    ],
)
@pytest.mark.parametrize(("org", "top"), [("Hi", "supervisor"), ("Hy", "composition")])
def test_no_role_re_zones_the_instances_frozen_partition(
    org: str, top: str, op: dict[str, Any]
) -> None:
    """03 §7.4: zone fields are the Supervisor's (Hi) and Composition's (Hy) to write, but in Study 2 membership comes
    from each prompt's frozen reference partition. Dev run hi-r3's Supervisor re-zoned; the write check now refuses."""
    model = Q2Model(extra={(top, "plan"): [op]})
    roles = roles_for(org, model)  # type: ignore[arg-type]
    specs, _ = roles.roots(1)
    refused = [
        s
        for s in roles.steps
        if s.stage == "plan" and s.role == top and s.outcome == "access_denied"
    ]
    assert refused and refused[0].codes == ("ACCESS_DENIED",)
    assert all(s.zones == BASE.zones for s in specs)
    assert all(s.objects[o].zone_id == BASE.objects[o].zone_id for s in specs for o in BASE.objects)


def test_hi_obj_runs_with_five_object_owners_only() -> None:
    """D6 (approved 23 Oct): five owners, one per object, so Hi-obj has six agents as every decomposition; the dev
    seed's six objects give six owners and are refused, as is any partition that does not give five."""
    from tests.runs_v2.test_study2 import FIVE

    model = Q2Model()

    def hi_obj(seed: Any, owners: dict[str, str] | None = None) -> Study2Roles:
        budget = Budget(caps_for("Q2-Hi-obj"))
        verifier = MARoles(
            call=model,
            task_prompt="t",
            goal=GOAL,
            catalogue=CAT,
            cell="Q2-Hi-obj",
            budget=budget,
            evidence=FakeEvidence(),
            vision=False,
        )
        return Study2Roles(
            org="Hi-obj",
            call=model,
            task_prompt="t",
            goal=GOAL,
            catalogue=CAT,
            seed=seed,
            budget=budget,
            verifier=verifier,
            prompts=fake_prompts,
            object_owners=owners,
        )

    assert len(set((hi_obj(FIVE).object_owners or {}).values())) == 5
    with pytest.raises(ValueError, match=r"5 object owners.*not 6"):
        hi_obj(BASE)
    paired = {oid: f"object_owner_{1 + k // 2}" for k, oid in enumerate(sorted(BASE.objects))}
    with pytest.raises(ValueError, match="not 3"):
        hi_obj(BASE, paired)
