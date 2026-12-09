"""What each Study 1 model role returns (03 §6; S3-B14).  The model emits these drafts as JSON; the
system validates them and builds everything else (ledger findings with fragment hashes, patches with
lineage, BTL strengths).  A draft never decides validity: gates are recomputed by code, a critic
cannot mark a failed gate as passed, and a finding that cites no evidence is advisory only.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from scenelab.contracts.common import ContractModel, FiniteFloat, ShortId
from scenelab.contracts.v2.common import RoleName
from scenelab.contracts.v2.gates import EvidenceRef, Pointer
from scenelab.contracts.v2.patch import EventKind
from scenelab.contracts.v2.scene import SceneSpec

Text = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
GateOrVision = Annotated[
    str, StringConstraints(pattern=r"^([A-Za-z][A-Za-z0-9_.\-]{0,63}|vision)$")
]
Strategy = Literal["motif", "constraint", "coverage"]


class PlannerDraft(ContractModel):
    """A round-0 root: a whole SceneSpec v2, validated by the shared validator (03 §7.6)."""

    strategy: Strategy
    rationale: Text
    scene: dict[str, Any]


class PlannerReply(ContractModel):
    """``PlannerDraft`` as the planner is told to write it: ``scene`` typed as SceneSpec v2, whose
    schema carries the field rules and the motif schemas the planner is given (03 §6 role table).
    Only its JSON schema is used; replies are parsed as ``PlannerDraft``, so a scene the shared
    validator refuses is recorded as such rather than as an unreadable reply."""

    strategy: Strategy
    rationale: Text
    scene: SceneSpec


class FindingDraft(ContractModel):
    finding_id: ShortId
    gate: GateOrVision
    claim: Text
    severity: Literal["blocking", "advisory"]
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)
    pointer_hints: Annotated[list[Pointer], Field(max_length=8)] = Field(default_factory=list)
    t_first_s: Annotated[FiniteFloat, Field(ge=-2, le=32)] | None = None
    depends_on: Annotated[list[Pointer], Field(min_length=1, max_length=16)]


class CritiqueDraftV2(ContractModel):
    candidate_id: UUID
    findings: Annotated[list[FindingDraft], Field(max_length=32)] = Field(default_factory=list)
    evidence_sufficiency: Literal["sufficient", "insufficient"]


class EvolutionDraft(ContractModel):
    """One child: a patch to its parent, the hypothesis behind it and the findings it addresses."""

    parent_id: UUID
    kind: Literal["debug", "refine"]
    hypothesis: Text
    addressed_finding_ids: Annotated[list[ShortId], Field(max_length=16)] = Field(
        default_factory=list
    )
    predicted_gate: GateOrVision | None = None
    ops: Annotated[list[dict[str, Any]], Field(min_length=1, max_length=64)]
    declared_events: Annotated[list[EventKind], Field(max_length=10)] = Field(default_factory=list)


class PairwiseDraftV2(ContractModel):
    """The ranker's verdict on one ordered pair of visible-valid candidates."""

    winner: Literal["first", "second", "tie"]
    reason: Text
    cited_frame_ids: Annotated[
        list[Annotated[str, StringConstraints(max_length=80)]], Field(max_length=18)
    ] = Field(default_factory=list)


# --- Study 2 construction roles (03 §4.5; S3-B22) ------------------------------------------------
class TypedRequest(ContractModel):
    """A request to another role about a prefix the sender may not write (Fn: to an earlier role;
    Hy: a notified service to an owner).  The router delivers it once (one hop); Hi drops it."""

    to_role: RoleName
    pointer: Pointer
    reason: Text


class ConstructionDraft(ContractModel):
    """One construction call's reply: operations on the role's own prefixes (none = ``ack``), and at
    most one typed request.  The orchestrator checks the write scope, the DiffEngine computes the
    events, and the validator does the rest."""

    rationale: Text
    ops: Annotated[list[dict[str, Any]], Field(max_length=64)] = Field(default_factory=list)
    requests: Annotated[list[TypedRequest], Field(max_length=1)] = Field(default_factory=list)
