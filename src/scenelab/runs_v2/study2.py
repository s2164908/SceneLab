"""Study 2 orchestrators: SC, Fn, Hi, Hi-obj, Hy and Hy-inv (03 §4.5; backlog item S3-B22).

The organisations differ only in construction: who writes which prefixes (the write maps of 03 §7.4),
in what order, how drafts are merged, where findings are routed and whether owners are notified of
invalidation events.  Everything around construction is shared code: the run scheduler, the
validator, the executor, the functional critic and the ranker (Study 1's MA roles with the vision
critic off), and the caps.  The roles are model contexts reached through an injected callable, so
the orchestrators never call a provider themselves and every test runs offline.

Construction is a sequence of typed patches from the instance's root seed (the same seed in every
organisation): each role's operations are checked against its write scope (steps 1 and 1b) and
applied to the working draft; parallel owners draft from one snapshot and their operations are
union-merged in a fixed role order, an owner whose operations no longer apply to the merge being
recorded as a conflict.  The merged root (a whole spec) or child (one patch) then goes through the
whole validator in the scheduler like any Study 1 proposal.

Per organisation (03 §4.5):

- **SC** writes everything in one context, runs the full check and revises within the call cap.
- **Fn** runs Layout, Placement, Motion, Physics, Lighting, Camera in that order on one draft; the
  pre-check runs after Placement and after Motion and a failure bounces to the owning role (at most
  two bounces); a typed request reaches an earlier role once.
- **Hi / Hi-obj**: the Supervisor plans; zone (or object) owners, the robot owner and the lights
  owner draft in parallel; union merge; at most one Supervisor review.  No peer messages.
- **Hy**: Composition plans; zone owners, the robot owner and the lighting service draft in
  parallel; union merge; the DiffEngine's events on the merge notify at most two roles, each
  replying ``ack`` or a patch to its own prefixes; Composition breaks a failing merge.
- **Hy-inv** is Hy with no notifications: events are still computed and logged.

Hy's events are a root's merge (every owner drafts after Composition's plan) and a child's whole change from its parent,
Composition's repairs included; a role is never notified of an event that only its own changes raised; the at most two
notified roles are taken in role order. Typed requests in Hy and Hy-inv have a budget of their own (``REQUEST_CALLS``),
so Hy-inv differs from Hy by the notifications alone (the pre-merge review's findings, Prereg-2 readiness D7).

Repair routes each live finding by its pointer hints to the roles owning those prefixes (the blame
map's routing); a child with nothing to route (a refine child, or hints no role owns) goes to the
top-level role; a child's roles are told its kind (debug or refine), and a refine child is routed its parent's live
advisory findings.  Both rules, two roots per run and the event message are design judgments fixed in Prereg-2.
Construction calls are capped at 8 per root and 4 per child and at ``CONSTRUCTION_INPUT_TOKENS`` and
``CONSTRUCTION_OUTPUT_TOKENS`` per run (2M and 640k: DEC-45 and D1), checked before each call.  No model decides validity.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal
from uuid import UUID

from pydantic import ValidationError

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.agents import ConstructionDraft, TypedRequest
from scenelab.contracts.v2.blame import route
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.diffengine import changed_pointers, diff, hy_notifications
from scenelab.contracts.v2.errors import FieldError, PatchRejectedError, V2ErrorCode
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.ledger import LedgerFinding, live_findings
from scenelab.contracts.v2.patch import MAX_OPS, EventKind, ScenePatch, apply_ops
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.validate import (
    catalogue_errors,
    containment_errors,
    entity_index,
    parse_spec,
    precheck_errors,
    reference_errors,
    validate_patch,
    validate_root,
)
from scenelab.contracts.v2.writemap import (
    WRITE_MAPS,
    RoleWriteMap,
    access_errors,
    objects_touched,
    scoped_zone_of,
)
from scenelab.models.gateway import extract_json_object
from scenelab.paths import prompts_dir
from scenelab.runs_v2.caps import Budget
from scenelab.runs_v2.ma_roles import (
    ROLE_LIMITS,
    SCENE_SCHEMA,
    MARoles,
    ModelCall,
    RoleCall,
    total_cost,
)
from scenelab.runs_v2.scheduler import Candidate, ChildKind, Cost
from scenelab.runs_v2.visibility import CellId, passed_gates, visible_report

Q2Org = Literal["SC", "Fn", "Hi", "Hi-obj", "Hy", "Hy-inv"]
ORGS: Final[tuple[Q2Org, ...]] = ("SC", "Fn", "Hi", "Hi-obj", "Hy", "Hy-inv")
CELL_OF_ORG: Final[dict[Q2Org, CellId]] = {
    "SC": "Q2-SC",
    "Fn": "Q2-Fn",
    "Hi": "Q2-Hi",
    "Hi-obj": "Q2-Hi-obj",
    "Hy": "Q2-Hy",
    "Hy-inv": "Q2-Hy-inv",
}
WRITE_MAP_OF: Final[dict[Q2Org, str]] = {
    "SC": "all",
    "Fn": "Fn",
    "Hi": "Hi",
    "Hi-obj": "Hi-obj",
    "Hy": "Hy",
    "Hy-inv": "Hy-inv",
}
TOP_ROLE: Final[dict[Q2Org, str]] = {
    "SC": "all",
    "Fn": "layout",
    "Hi": "supervisor",
    "Hi-obj": "supervisor",
    "Hy": "composition",
    "Hy-inv": "composition",
}
FN_ORDER: Final[tuple[str, ...]] = (
    "layout",
    "placement",
    "motion",
    "physics",
    "lighting",
    "camera",
)
FN_PRECHECK_AFTER: Final[frozenset[str]] = frozenset({"placement", "motion"})

ROOTS_PER_RUN: Final = 2  # proposed (03 §4.5): 2 roots and at most 6 children; fixed in Prereg-2
ROOT_CALLS: Final = 8
CHILD_CALLS: Final = 4
FN_BOUNCES: Final = 2
SUPERVISOR_REVIEWS: Final = 1
EVENT_CALLS: Final = 2  # Hy's notifications per unit
# Hy and Hy-inv deliver at most two typed requests per unit from a budget of their own, so Hy's notifications never
# compete with requests and Hy-inv differs from Hy by the notifications alone (the pre-merge review, D7)
REQUEST_CALLS: Final = 2
# The construction roles reply with patch operations: they are shown ScenePatch v2's schema (the shapes of the ops)
# beside SceneSpec v2's (the values the ops write); parent_id and declared_events are the orchestrator's
PATCH_SCHEMA: Final = json.dumps(ScenePatch.model_json_schema(), sort_keys=True)
# Per-run construction tokens, identical in every organisation.  The plan's 500k in / 80k out were set
# for DeepSeek; under Claude Haiku 5.5 the dry runs spent 80k to 110k output tokens on the two roots
# alone, so no repair round ran (artifacts/study2-dry-runs-r1/).  Four times both (DEC-45: budget raises
# within the US$100 monthly cap are approved).  Then, output doubled to 640k (D1, approved 23 Oct: the smallest multiple
# of 160k at or above 1.25 x the costliest organisation's conservative full run, 1.25 x 477k on the dry runs; Hi bound
# 320k in round 2): worst case about US$0.57 a run, about US$31 for Study 2's 55 runs; input stays at 2M.
CONSTRUCTION_INPUT_TOKENS: Final = 2_000_000
CONSTRUCTION_OUTPUT_TOKENS: Final = 640_000
# Hi-obj's object owners (D6, approved 23 Oct; 03 §4.1): five, one per object, so Hi-obj has six agents as every other
# decomposition; it runs at N = 5, and an instance whose partition gives another number of owners is refused
HI_OBJ_OWNERS: Final = 5
# Construction roles keep the planner's settings, identical in every organisation (03 §6): a root is a
# whole scene, and Claude Haiku 5.5's thinking counts toward the cap (DEC-43; the SC dry run's two
# root drafts at 16,384 tokens stopped on max_tokens with no text).
EFFORT: Final = ROLE_LIMITS["planner"][0]
MAX_OUTPUT_TOKENS: Final = ROLE_LIMITS["planner"][1]
_NIL: Final = "00000000-0000-4000-8000-000000000000"

PromptSource = Callable[[str], tuple[str, str]]


def prompt_name(org: Q2Org, role: str) -> str:
    """The role prompt's file stem: Hy and Hy-inv share prompts, and every zone (object) owner of
    an organisation shares one prompt."""
    family = {"SC": "sc", "Fn": "fn", "Hi": "hi", "Hi-obj": "hiobj", "Hy": "hy", "Hy-inv": "hy"}
    if org == "SC":
        return "sc_constructor"
    generic = role
    for prefix in ("zone_owner", "object_owner"):
        if role.startswith(prefix):
            generic = prefix
    return f"{family[org]}_{generic}"


def load_study2_prompt(name: str) -> tuple[str, str]:
    """``prompts/v2/_shared.md`` then ``prompts/v2/study2/<name>.md`` (E2 writes the role prompts,
    07 §3.1), and the sha256 of the text."""
    base = prompts_dir() / "v2"
    text = (
        (base / "_shared.md").read_text(encoding="utf-8")
        + "\n"
        + (base / "study2" / f"{name}.md").read_text(encoding="utf-8")
    )
    return text, sha256_hex(text.encode())


@dataclass(frozen=True)
class ConstructionStep:
    """One construction event, for the run ledger (OC2's notified split and the MAST proxies:
    an out-of-prefix patch is ``access_denied``, a merge that no longer applies is ``conflict``)."""

    unit: str  # "root-0", "child-<parent id prefix>-<k>"
    stage: str  # plan, draft, merge, bounce, review, notify, request, revise, tie_break, route
    role: str
    outcome: str  # patch, ack, access_denied, invalid, unparsed, no_budget, conflict, dropped
    ops: int = 0
    codes: tuple[str, ...] = ()
    events: tuple[str, ...] = ()
    roles: tuple[str, ...] = ()  # notified, routed or requested roles
    spec_sha256: str | None = (
        None  # a proposed root or child: the spec it gives (the candidate key)
    )

    def as_json(self) -> dict[str, Any]:
        return {
            "unit": self.unit,
            "stage": self.stage,
            "role": self.role,
            "outcome": self.outcome,
            "ops": self.ops,
            "codes": list(self.codes),
            "events": list(self.events),
            "roles": list(self.roles),
            "spec_sha256": self.spec_sha256,
        }


@dataclass
class _Unit:
    """The working state of one root or child."""

    name: str
    base: SceneSpec  # the seed (root) or the parent (child)
    cap: int
    doc: dict[str, Any]
    ops: list[Any] = field(default_factory=list)  # applied in this order to ``base``
    calls: int = 0
    costs: list[Cost] = field(default_factory=list)
    bounces: int = 0
    reviews: int = 0
    event_calls: int = 0
    request_calls: int = 0
    kind: str | None = None  # a child's kind (debug or refine); None at a root
    # each leaf pointer this unit changed and the roles that changed it (a role is never notified of an event that
    # only its own changes raised)
    authors: dict[str, set[str]] = field(default_factory=dict)


@dataclass
class Study2Roles:
    """One Study 2 organisation behind the run scheduler (the scheduler's ``Roles``)."""

    org: Q2Org
    call: ModelCall
    task_prompt: str
    goal: GoalSpec
    catalogue: Catalogue
    seed: SceneSpec
    budget: Budget
    verifier: MARoles  # the shared functional critic and ranker (vision off)
    prompts: PromptSource = load_study2_prompt
    object_owners: Mapping[str, str] | None = None  # Hi-obj: the instance's frozen partition
    steps: list[ConstructionStep] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    prompt_hashes: dict[str, str] = field(default_factory=dict)
    unit_calls: dict[str, int] = field(default_factory=dict)  # construction calls per root/child
    input_tokens: int = 0
    output_tokens: int = 0
    _children: dict[UUID, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.verifier.vision:
            raise ValueError("Study 2 verifies without the vision critic (03 §4.4)")
        cell = CELL_OF_ORG[self.org]
        if self.budget.caps.cell != cell or self.verifier.cell != cell:
            raise ValueError(
                f"{self.org} runs under {cell}'s caps and verifier, not "
                f"{self.budget.caps.cell}'s and {self.verifier.cell}'s"
            )
        if self.org == "Hi-obj" and self.object_owners is None:
            self.object_owners = {
                oid: f"object_owner_{k + 1}" for k, oid in enumerate(sorted(self.seed.objects))
            }
        if self.org == "Hi-obj":
            owners = len(set((self.object_owners or {}).values()))
            if owners != HI_OBJ_OWNERS:
                raise ValueError(
                    f"Hi-obj runs with {HI_OBJ_OWNERS} object owners, one per object (D6; an N = 5 instance), "
                    f"not {owners}"
                )

    # -- organisation facts --------------------------------------------------------------------
    @property
    def write_map(self) -> RoleWriteMap:
        return WRITE_MAPS[WRITE_MAP_OF[self.org]]

    def _owners(self, doc: Mapping[str, Any]) -> list[str]:
        """The parallel owners, in merge order."""
        if self.org == "Hi-obj":
            return sorted(set((self.object_owners or {}).values()))
        zones = sorted({str(z["owner_role"]) for z in (doc.get("zones") or {}).values()})
        if self.org == "Hi":
            return [*zones, "robot_owner", "lights_owner"]
        if self.org in ("Hy", "Hy-inv"):
            return [*zones, "robot_owner", "lighting_service"]
        return []

    def _role_order(self, doc: Mapping[str, Any]) -> list[str]:
        if self.org == "SC":
            return ["all"]
        if self.org == "Fn":
            return list(FN_ORDER)
        return [TOP_ROLE[self.org], *self._owners(doc)]

    def _scope(self, role: str, doc: Mapping[str, Any]) -> dict[str, Any]:
        wm = self.write_map
        scope: dict[str, Any] = {
            "organisation": self.org,
            "role": role,
            "writes": sorted(c.value for c in wm.roles.get(role, [])),
        }
        if role not in wm.roles and wm.scoped_classes:
            scope["writes"] = sorted(c.value for c in wm.scoped_classes)
            if wm.scope == "zone":
                scope["zones"] = sorted(scoped_zone_of(wm, role, doc))
            else:
                scope["objects"] = sorted(
                    o for o, r in (self.object_owners or {}).items() if r == role
                )
        return scope

    # -- one construction call -----------------------------------------------------------------
    def _can_call(self, unit: _Unit) -> bool:
        return (
            unit.calls < unit.cap
            and self.input_tokens < CONSTRUCTION_INPUT_TOKENS
            and self.output_tokens < CONSTRUCTION_OUTPUT_TOKENS
            and self.budget.call_blocked(1) is None
        )

    def _ask(
        self, unit: _Unit, stage: str, role: str, context: Mapping[str, Any]
    ) -> ConstructionDraft | None:
        if not self._can_call(unit):
            self.steps.append(ConstructionStep(unit.name, stage, role, "no_budget"))
            return None
        name = prompt_name(self.org, role)
        text, digest = self.prompts(name)
        self.prompt_hashes[name] = digest
        catalogue = {  # what Study 1's planners are shown (ma_roles.MARoles.roots)
            "assets": {
                k: {"size_m": a.size_m.model_dump(), "material_variants": a.material_variants}
                for k, a in self.catalogue.assets.items()
            },
            "physics_materials": sorted(self.catalogue.physics_materials),
            "tiles": self.catalogue.tiles,
            "catalogue_sha256": self.catalogue.sha256(),
        }
        stage_block: dict[str, Any] = {"stage": stage, "scope": self._scope(role, unit.doc)}
        if unit.kind is not None:
            stage_block["child_kind"] = (
                unit.kind
            )  # debug: repair what fails; refine: improve a valid parent
        blocks = [
            _text({"task": self.task_prompt}),
            _text({"goal_spec": self.goal.model_dump(mode="json")}),
            _text({"catalogue": catalogue}),
            _text(stage_block),
            # Information is equalised: every role reads the whole current draft (03 §4.4).
            _text({"draft_spec": unit.doc}),
            *(_text({k: v}) for k, v in context.items()),
        ]
        schema = ConstructionDraft.model_json_schema()
        # Construction roles write scene values, as Study 1's evolution does: they see the same
        # SceneSpec v2 schema (03 §7.4's constrained values).
        system = (
            text
            + "\nJSON schema of the reply:\n"
            + _dumps(schema)
            + "\nJSON schema of a scene (SceneSpec v2); every value a patch writes must fit it:\n"
            + SCENE_SCHEMA
            + "\nJSON schema of a patch (ScenePatch v2); each operation in `ops` is one of its ops (the "
            + "orchestrator sets parent_id and declared_events):\n"
            + PATCH_SCHEMA
        )
        raw, cost = self.call(RoleCall(role, digest, system, blocks, EFFORT, MAX_OUTPUT_TOKENS))
        unit.calls += 1
        unit.costs.append(cost)
        self.input_tokens += cost.input_tokens
        self.output_tokens += cost.output_tokens
        try:
            return ConstructionDraft.model_validate(extract_json_object(raw))
        except (ValueError, ValidationError) as exc:
            self.failures.append(f"{self.org}:{role}: {type(exc).__name__}")
            self.steps.append(ConstructionStep(unit.name, stage, role, "unparsed"))
            return None

    def _ops(
        self, unit: _Unit, stage: str, role: str, draft: ConstructionDraft
    ) -> list[Any] | None:
        """The draft's operations as typed ops, or None (an ``ack``, or unparseable ops)."""
        if not draft.ops:
            self.steps.append(ConstructionStep(unit.name, stage, role, "ack"))
            return None
        try:
            return list(ScenePatch.model_validate({"parent_id": _NIL, "ops": draft.ops}).ops)
        except ValidationError:
            self.steps.append(
                ConstructionStep(
                    unit.name, stage, role, "invalid", len(draft.ops), ("SPEC_INVALID",)
                )
            )
            return None

    def _scoped_apply(
        self, doc: dict[str, Any], role: str, ops: list[Any]
    ) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
        """Steps 1 and 1b for ``role`` against ``doc``, then application and the frozen zone partition; never the
        pre-check."""
        wm = self.write_map
        step1, step1b = access_errors(
            ops, write_map=wm, role=role, parent=doc, object_owners=self.object_owners
        )
        if step1 or step1b:
            return None, ("ACCESS_DENIED",)
        try:
            child = parse_spec(apply_ops(doc, ops, self.catalogue))
        except PatchRejectedError as exc:
            return None, (str(exc.code),)
        own_zones = scoped_zone_of(wm, role, doc) if role not in wm.roles else set()
        if own_zones and containment_errors(child, self.catalogue, own_zones, objects_touched(ops)):
            return None, ("ACCESS_DENIED",)
        if self._rezoned(doc, child):
            return None, ("ACCESS_DENIED",)  # the partition is immutable in Study 2
        if self._inventory_changed(child):
            return None, ("ACCESS_DENIED",)  # so is the inventory: N is the seed's
        return child.model_dump(mode="json"), ()

    def _inventory_changed(self, child: SceneSpec) -> list[str]:
        """What a write changes of the instance's fixed inventory (the manager's ruling (A) of 26 Oct, Prereg-2
        checklist §3.2, pending the operator): the root seed's N ``objects`` entries are the inventory (D6: N counts
        them), and in every organisation a write may not remove one, replace one (another asset under its id), or add
        an ``objects`` entry, which would count toward N.  Everything else the prompt asks construction to place is
        not an ``objects`` entry and stays writable: the mover's motion (the cart is an inventory object, still in the
        seed), the prompt's lights (``lighting``), the route (the robot's waypoints), arrangements and motifs.
        Lane E found every N = 30 GoalSpec at the 32-constraint cap, leaving 4 or 5 objects unconstrained: an
        organisation that deleted one would fail no gate, which would confound OC1 and OC5."""
        out: list[str] = []
        seed = self.seed.objects
        for oid, obj in seed.items():
            if oid not in child.objects:
                out.append(f"/objects/{oid}: removed")
            elif child.objects[oid].asset_id != obj.asset_id:
                out.append(f"/objects/{oid}/asset_id: replaced")
        out.extend(f"/objects/{oid}: added" for oid in sorted(set(child.objects) - set(seed)))
        return out

    def _rezoned(self, doc: Mapping[str, Any], child: SceneSpec) -> list[str]:
        """What a write changes of the instance's frozen zone partition (03 §7.4: in Study 2 membership comes from
        each prompt's frozen reference partition, the root seed's zones; no role re-zones, in any organisation): a
        zone added, removed or redrawn (its region or owner), or an object of the draft moved to another zone.  No
        object is added in Study 2 (``_inventory_changed``), so every object keeps the seed's zone.
        Dev run hi-r3's Supervisor re-zoned the seed's partition, and the check allowed it (lane A's design check)."""
        out: list[str] = []
        frozen = {k: z.model_dump(mode="json") for k, z in self.seed.zones.items()}
        if {k: z.model_dump(mode="json") for k, z in child.zones.items()} != frozen:
            out.append("/zones")
        before = doc.get("objects") or {}
        for oid, obj in child.objects.items():
            if oid in before and obj.zone_id != before[oid].get("zone_id"):
                out.append(f"/objects/{oid}/zone_id")
        return out

    def _write(
        self, unit: _Unit, stage: str, role: str, context: Mapping[str, Any]
    ) -> ConstructionDraft | None:
        """Ask ``role`` and apply its operations to the unit's draft (sequential stages)."""
        draft = self._ask(unit, stage, role, context)
        if draft is None:
            return None
        ops = self._ops(unit, stage, role, draft)
        if ops is not None:
            self._accept(unit, stage, role, ops)
        return draft

    def _accept(self, unit: _Unit, stage: str, role: str, ops: list[Any]) -> bool:
        doc, codes = self._scoped_apply(unit.doc, role, ops)
        if doc is None:
            outcome = "access_denied" if codes == ("ACCESS_DENIED",) else "invalid"
            self.steps.append(ConstructionStep(unit.name, stage, role, outcome, len(ops), codes))
            return False
        self._author(unit, role, doc)
        unit.ops.extend(ops)
        self.steps.append(ConstructionStep(unit.name, stage, role, "patch", len(ops)))
        return True

    def _author(self, unit: _Unit, role: str, doc: dict[str, Any]) -> None:
        """Apply ``doc`` as the unit's draft, noting ``role`` as the author of every leaf it changed."""
        for pointer in changed_pointers(unit.doc, doc):
            unit.authors.setdefault(pointer, set()).add(role)
        unit.doc = doc

    def _parallel(
        self, unit: _Unit, roles: Sequence[str], contexts: Mapping[str, Mapping[str, Any]]
    ) -> list[ConstructionDraft]:
        """Owners draft from one snapshot; their operations are union-merged in role order."""
        drafted: list[tuple[str, ConstructionDraft, list[Any] | None]] = []
        for role in roles:
            draft = self._ask(unit, "draft", role, contexts.get(role, {}))
            if draft is None:
                continue
            ops = self._ops(unit, "draft", role, draft)
            if ops is not None:
                # Each owner's operations must be in scope against the snapshot it saw.
                _, codes = self._scoped_apply(unit.doc, role, ops)
                if codes:
                    outcome = "access_denied" if codes == ("ACCESS_DENIED",) else "invalid"
                    self.steps.append(
                        ConstructionStep(unit.name, "draft", role, outcome, len(ops), codes)
                    )
                    ops = None
            drafted.append((role, draft, ops))
        for role, _, ops in drafted:
            if ops is not None:
                self._accept_merge(unit, role, ops)
        for role, draft, _ in drafted:
            self._requests(unit, role, draft)
        return [d for _, d, _ in drafted]

    def _accept_merge(self, unit: _Unit, role: str, ops: list[Any]) -> bool:
        doc, codes = self._scoped_apply(unit.doc, role, ops)
        if doc is None:
            self.steps.append(
                ConstructionStep(unit.name, "merge", role, "conflict", len(ops), codes)
            )
            return False
        self._author(unit, role, doc)
        unit.ops.extend(ops)
        self.steps.append(ConstructionStep(unit.name, "merge", role, "patch", len(ops)))
        return True

    # -- checks --------------------------------------------------------------------------------
    def _precheck(self, doc: Mapping[str, Any]) -> list[FieldError]:
        spec = parse_spec(doc)
        errs = catalogue_errors(spec, self.catalogue)
        if errs:
            return errs
        index, collisions = entity_index(spec)
        if collisions:
            return collisions
        errs = reference_errors(spec, index, self.goal)
        return errs or precheck_errors(spec, self.catalogue)

    def _full_check(self, unit: _Unit, root_id: UUID | None) -> PatchRejectedError | None:
        """The scheduler's own validation, run early so a role can still repair the draft."""
        try:
            if root_id is None:
                validate_root(unit.doc, catalogue=self.catalogue, goal=self.goal)
            else:
                patch = self._patch(unit)
                if patch is None:
                    return PatchRejectedError(
                        V2ErrorCode.SPEC_INVALID, "2", [], message="no applicable operations"
                    )
                validate_patch(
                    unit.base,
                    patch,
                    catalogue=self.catalogue,
                    write_map=WRITE_MAPS["all"],
                    role="all",
                    root_id=root_id,
                    goal=self.goal,
                )
        except PatchRejectedError as exc:
            return exc
        return None

    def _patch(self, unit: _Unit) -> ScenePatch | None:
        if not unit.ops or len(unit.ops) > MAX_OPS:
            return None
        events = sorted(diff(unit.base, parse_spec(unit.doc)).events)
        return ScenePatch.model_validate(
            {
                "parent_id": _NIL,
                "ops": [op.model_dump(mode="json") for op in unit.ops],
                "declared_events": [e.value for e in events],
            }
        )

    # -- requests and notifications ------------------------------------------------------------
    def _requests(self, unit: _Unit, sender: str, draft: ConstructionDraft | None) -> None:
        """Deliver a typed request once (Fn, Hy); Hi and Hi-obj have no peer messages."""
        if draft is None or not draft.requests:
            return
        req: TypedRequest = draft.requests[0]
        known = set(self._role_order(unit.doc))
        if self.org in ("SC", "Hi", "Hi-obj") or req.to_role not in known or req.to_role == sender:
            self.steps.append(
                ConstructionStep(unit.name, "request", sender, "dropped", roles=(req.to_role,))
            )
            return
        if self.org in ("Hy", "Hy-inv"):
            if unit.request_calls >= REQUEST_CALLS:
                self.steps.append(
                    ConstructionStep(
                        unit.name, "request", sender, "no_budget", roles=(req.to_role,)
                    )
                )
                return
            unit.request_calls += 1
        self._write(
            unit,
            "request",
            req.to_role,
            {"request": {"from": sender, **req.model_dump(mode="json")}},
        )

    def _notify(self, unit: _Unit, before: SceneSpec) -> None:
        """Hy: events of ``before -> draft`` notify at most two roles, in role order, never a role about an event only
        its own changes raised; Hy-inv logs the same and sends nothing."""
        after = parse_spec(unit.doc)
        d = diff(before, after)
        targets = hy_notifications(d, before, after, self.catalogue)
        order = self._role_order(unit.doc)
        per_role: dict[str, list[EventKind]] = {}
        for ev in sorted(targets):
            senders = self._senders(unit, d.pointers_by_event.get(ev, ()))
            for role in sorted(targets[ev], key=lambda r: order.index(r) if r in order else 99):
                if senders == {role}:
                    continue  # the role's own change: nothing it has not seen
                per_role.setdefault(role, []).append(ev)
        notified = tuple(sorted(per_role, key=lambda r: order.index(r) if r in order else 99))
        self.steps.append(
            ConstructionStep(
                unit.name,
                "events",
                "diffengine",
                "sent" if self.org == "Hy" else "logged",
                events=tuple(sorted(e.value for e in d.events)),
                roles=notified,
            )
        )
        if self.org != "Hy":
            return
        for role in notified:
            if unit.event_calls >= EVENT_CALLS:
                self.steps.append(ConstructionStep(unit.name, "notify", role, "no_budget"))
                continue
            unit.event_calls += 1
            message = [
                {
                    "event": ev.value,
                    "pointers": list(d.pointers_by_event.get(ev, ()))[:16],
                    "before_sha256": before.sha256(),
                    "after_sha256": after.sha256(),
                }
                for ev in per_role[role]
            ]
            draft = self._write(unit, "notify", role, {"events": message})
            self._requests(unit, role, draft)

    @staticmethod
    def _senders(unit: _Unit, pointers: Sequence[str]) -> set[str]:
        """The roles whose changes in this unit touched any of an event's pointers (a pointer and its prefixes)."""
        out: set[str] = set()
        for p in pointers:
            for q, roles in unit.authors.items():
                if q == p or q.startswith(p + "/") or p.startswith(q + "/"):
                    out |= roles
        return out

    # -- authoring sequences -------------------------------------------------------------------
    def _author_root(self, unit: _Unit) -> None:
        org = self.org
        if org == "SC":
            self._write(unit, "draft", "all", {})
            self._sc_revise(unit, None)
            return
        if org == "Fn":
            self._fn_chain(unit, list(FN_ORDER), {})
            return
        top = TOP_ROLE[org]
        draft = self._write(unit, "plan", top, {})
        self._requests(unit, top, draft)
        snapshot = parse_spec(unit.doc)
        self._parallel(unit, self._owners(unit.doc), {})
        self._settle(unit, snapshot, None)

    def _author_child(
        self, unit: _Unit, parent: Candidate, findings: Sequence[LedgerFinding]
    ) -> None:
        org = self.org
        routed = self._route(unit, findings)
        if org == "SC":
            self._write(unit, "draft", "all", {"live_findings": _findings(findings)})
            self._sc_revise(unit, parent.root_id)
            return
        if org == "Fn":
            roles = [r for r in FN_ORDER if r in routed]
            self._fn_chain(unit, roles, {r: {"live_findings": _findings(routed[r])} for r in roles})
            return
        top = TOP_ROLE[org]
        contexts = {r: {"live_findings": _findings(fs)} for r, fs in routed.items()}
        # Hy's events are the child's whole change, the top-level role's repairs included (taken after its plan,
        # Composition's own repairs notified nobody, which confounded Hy against Hy-inv: the pre-merge review, D7)
        snapshot = parse_spec(unit.doc)
        if top in routed:
            draft = self._write(unit, "plan", top, contexts[top])
            self._requests(unit, top, draft)
        owners = [r for r in self._owners(unit.doc) if r in routed]
        if owners:
            self._parallel(unit, owners, contexts)
        self._settle(unit, snapshot, parent.root_id)

    def _route(
        self, unit: _Unit, findings: Sequence[LedgerFinding]
    ) -> dict[str, list[LedgerFinding]]:
        """Each finding to the roles owning a prefix of its pointer hints; the rest, and a unit
        with no findings, to the top-level role."""
        out: dict[str, list[LedgerFinding]] = {}
        order = self._role_order(unit.doc)
        for f in findings:
            roles = route(
                f.pointer_hints,
                write_map=self.write_map,
                spec_doc=unit.doc,
                object_owners=self.object_owners,
            )
            roles = [r for r in roles if r in order] or [TOP_ROLE[self.org]]
            for r in roles:
                out.setdefault(r, []).append(f)
        if not out:
            out[TOP_ROLE[self.org]] = []
        self.steps.append(
            ConstructionStep(
                unit.name,
                "route",
                "router",
                "routed",
                roles=tuple(sorted(out, key=order.index)),
            )
        )
        return out

    def _sc_revise(self, unit: _Unit, root_id: UUID | None) -> None:
        while True:
            exc = self._full_check(unit, root_id)
            if exc is None or not self._can_call(unit):
                return
            rejection = exc.to_rejection().model_dump(mode="json")
            if self._write(unit, "revise", "all", {"rejection": rejection}) is None:
                return

    def _fn_chain(
        self, unit: _Unit, roles: Sequence[str], contexts: Mapping[str, Mapping[str, Any]]
    ) -> None:
        for role in roles:
            draft = self._write(unit, "draft", role, contexts.get(role, {}))
            if draft is not None and draft.requests:
                req = draft.requests[0]
                if req.to_role in FN_ORDER and FN_ORDER.index(req.to_role) < FN_ORDER.index(role):
                    self._requests(unit, role, draft)  # an earlier role, one hop
                else:
                    self.steps.append(
                        ConstructionStep(
                            unit.name, "request", role, "dropped", roles=(req.to_role,)
                        )
                    )
            if role in FN_PRECHECK_AFTER:
                self._fn_bounce(unit)

    def _fn_bounce(self, unit: _Unit) -> None:
        errs = self._precheck(unit.doc)
        if not errs:
            return
        if unit.bounces >= FN_BOUNCES:
            self.steps.append(ConstructionStep(unit.name, "bounce", "router", "no_budget"))
            return
        owners = route(
            [e.field for e in errs if e.field], write_map=self.write_map, spec_doc=unit.doc
        )
        target = next((r for r in FN_ORDER if r in owners), "placement")
        unit.bounces += 1
        self._write(
            unit,
            "bounce",
            target,
            {"precheck_errors": [e.model_dump(mode="json") for e in errs[:32]]},
        )

    def _settle(self, unit: _Unit, snapshot: SceneSpec, root_id: UUID | None) -> None:
        """After the merge: Hy events and notifications, then the top-level role's one review
        (Hi, Hi-obj: at roots always, at children only on a failing merge) or tie-break (Hy)."""
        if self.org in ("Hy", "Hy-inv"):
            self._notify(unit, snapshot)
        exc = self._full_check(unit, root_id)
        top = TOP_ROLE[self.org]
        if self.org in ("Hi", "Hi-obj"):
            if unit.reviews >= SUPERVISOR_REVIEWS or (root_id is not None and exc is None):
                return
            unit.reviews += 1
            context: dict[str, Any] = {"merge_review": True}
            if exc is not None:
                context["rejection"] = exc.to_rejection().model_dump(mode="json")
            self._write(unit, "review", top, context)
        elif exc is not None:
            rejection = exc.to_rejection().model_dump(mode="json")
            self._write(unit, "tie_break", top, {"rejection": rejection})

    # -- the scheduler's Roles -----------------------------------------------------------------
    def roots(self, n: int) -> tuple[list[SceneSpec], Cost]:
        if n > ROOTS_PER_RUN:  # the scheduler's default is MA's 3
            raise ValueError(
                f"a Study 2 run proposes at most {ROOTS_PER_RUN} roots (03 §4.5), not {n}"
            )
        specs: list[SceneSpec] = []
        costs: list[Cost] = []
        for k in range(n):
            unit = _Unit(f"root-{k}", self.seed, ROOT_CALLS, self.seed.model_dump(mode="json"))
            self._author_root(unit)
            self.unit_calls[unit.name] = unit.calls
            costs.extend(unit.costs)
            if unit.ops:
                spec = parse_spec(unit.doc)
                specs.append(spec)
                self.steps.append(
                    ConstructionStep(
                        unit.name,
                        "result",
                        "router",
                        "proposed",
                        len(unit.ops),
                        spec_sha256=spec.sha256(),
                    )
                )
            else:
                self.steps.append(ConstructionStep(unit.name, "result", "router", "dropped"))
        return specs, total_cost(costs)

    def child(self, parent: Candidate, kind: ChildKind) -> tuple[ScenePatch | None, Cost]:
        k = self._children.get(parent.candidate_id, 0)
        self._children[parent.candidate_id] = k + 1
        name = f"child-{str(parent.candidate_id)[:8]}-{k}"
        unit = _Unit(name, parent.spec, CHILD_CALLS, parent.spec.model_dump(mode="json"), kind=kind)
        self.verifier.parent_of.setdefault(parent.candidate_id, parent.parent_id)
        view = (
            visible_report(parent.report, CELL_OF_ORG[self.org])
            if parent.report is not None
            else None
        )
        # stale or resolved findings (a blocking one whose gate passes on the parent) never reach a child
        findings = live_findings(
            self.verifier.lineage(parent.candidate_id), parent.spec, passed_gates(view)
        )
        if kind == "refine":
            findings = [f for f in findings if f.severity == "advisory"]
        self._author_child(unit, parent, findings)
        self.unit_calls[unit.name] = unit.calls
        patch = self._patch(unit)
        if patch is None:
            reason = "too_large" if len(unit.ops) > MAX_OPS else "empty"
            self.steps.append(ConstructionStep(unit.name, "result", "router", reason))
            return None, total_cost(unit.costs)
        self.steps.append(
            ConstructionStep(
                unit.name,
                "result",
                "router",
                "proposed",
                len(unit.ops),
                spec_sha256=parse_spec(unit.doc).sha256(),
            )
        )
        return (
            ScenePatch.model_validate(
                {**patch.model_dump(mode="json"), "parent_id": str(parent.candidate_id)}
            ),
            total_cost(unit.costs),
        )

    def critique(self, candidates: Sequence[Candidate]) -> Cost:
        return self.verifier.critique(candidates)

    def rank(self, eligible: Sequence[Candidate]) -> tuple[list[UUID], Cost]:
        return self.verifier.rank(eligible)


def _findings(fs: Sequence[LedgerFinding]) -> list[dict[str, Any]]:
    return [f.model_dump(mode="json") for f in fs]


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True)


def _text(value: Any) -> dict[str, Any]:
    return {"type": "text", "text": _dumps(value)}
