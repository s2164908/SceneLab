"""Study 3's contracts (03 §11 to §12, 05 §7, 06 §11; backlog item S3-B37).

**Study 3a, asset grounding.** An :class:`AssetNeed` is a typed request for an asset the catalogue lacks
(03 §11.3 step 1).  Three arms answer it with the same model and the same need text: ``none`` (tools off,
no citation instruction) replies a :class:`PlainProposal`; ``cite`` (tools off, told to cite) and
``grounded`` (the Asset Scout on programmatic sources, then the Asset Surveyor) reply an
:class:`AssetProposal` of at most three cited :class:`AssetDraft`s or ``INSUFFICIENT_EVIDENCE``.  A
grounded draft cites :class:`Retrieval` ids: every fetch a tool made, with the SHA-256 of the bytes it
read.  The Surveyor's :class:`SurveyDraft` re-checks each draft; the system completes it into a
:class:`SurveyReport` (licence-text hashes and re-fetched citations are computed by code, never by the
model).  Agents never open the Unity Asset Store and never admit an asset: a draft is a proposal for the
operator, and Store search strings are text for a human (03 §11.1).

**Study 3b, exemplar retrieval.** An :class:`ExemplarFragment` is the typed part of a template a planner
is shown: a SceneSpec v2 shell, its objects (admitted catalogue ids only) and its lights, with the room
types and floor area retrieval reads.  Only typed numeric and enum fields survive extraction (ids are
renumbered, source names dropped), so no name or README text reaches a role (03 §12).  Its
:class:`TemplateRecord` carries provenance, licence, extractor, mapped coverage and the leakage audit's
hash; :class:`TemplateQuery` and :class:`TemplateRetrieval` are the network-free retrieval's input and
output (EX-none, EX-rand, EX-ret; 06 §11).
"""

from __future__ import annotations

from typing import Annotated, Final, Literal

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    Sha256Hex,
    ShortId,
    StrictInt,
)
from scenelab.contracts.v2.common import CatalogueId, EntityId, Vec2
from scenelab.contracts.v2.scene import (
    LightSpec,
    MotifCall,
    ObjectSpec,
    RoomShellSpec,
    YardShellSpec,
    ZoneSpec,
)

Study3Family = Literal["apartment_v1", "street_yard_v1"]
Text = Annotated[str, StringConstraints(min_length=1, max_length=1000)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Url = Annotated[str, StringConstraints(pattern=r"^https?://[^\s]{1,500}$")]
# An SPDX licence expression as a draft states it (``CC0-1.0``, ``LicenseRef-...``); its truth is
# checked against the licence text the operator retrieves, not here.
Spdx = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9.+\-: ()]{0,63}$")]
RetrievalId = Annotated[str, StringConstraints(pattern=r"^r[0-9]{3,4}$")]
StoreQuery = Annotated[str, StringConstraints(min_length=1, max_length=120)]
ABSTAIN: Final = "INSUFFICIENT_EVIDENCE"

# --- Study 3a: needs ---------------------------------------------------------------------------- #
AssetCategory = Literal[
    "furniture", "prop", "vehicle", "robot", "material", "character", "structure", "vegetation"
]
ColliderKind = Literal["box", "convex", "compound", "any"]
RigKind = Literal["none", "humanoid", "urdf"]
MinTier = Literal["tier1", "tier2"]


class SizeRange(ContractModel):
    min_m: Annotated[FiniteFloat, Field(ge=0, le=100)]
    max_m: Annotated[FiniteFloat, Field(gt=0, le=100)]

    @model_validator(mode="after")
    def _ordered(self) -> SizeRange:
        if self.max_m < self.min_m:
            raise ValueError("max_m is below min_m")
        return self


class SizeRangeM(ContractModel):
    """Per-axis bounds on the asset's box (x width, y height, z depth); an axis left null is free."""

    x: SizeRange | None = None
    y: SizeRange | None = None
    z: SizeRange | None = None


class AssetNeed(ContractModel):
    """03 §11.3 step 1: ``AssetNeed{category, size_range_m, polycount_cap, collider_kind, rig,
    licence_min_tier}``, with the need's id, family and the text every arm is given."""

    need_id: ShortId
    family: Study3Family
    category: AssetCategory
    text: Text
    size_range_m: SizeRangeM
    polycount_cap: Annotated[StrictInt, Field(ge=1, le=1_000_000)]
    collider_kind: ColliderKind
    rig: RigKind
    licence_min_tier: MinTier


# --- Study 3a: what the arms reply -------------------------------------------------------------- #
Redistribution = Literal["allowed", "forbidden", "unknown"]
AiInput = Literal["restricted", "unrestricted", "unknown"]
AssetSource = Literal["polyhaven", "kenney", "github", "openupm", "other"]


class Dimensions(ContractModel):
    """Metres: x width, y height, z depth."""

    x: Annotated[FiniteFloat, Field(gt=0, le=1000)]
    y: Annotated[FiniteFloat, Field(gt=0, le=1000)]
    z: Annotated[FiniteFloat, Field(gt=0, le=1000)]


class AssetDraft(ContractModel):
    """One candidate asset and the claims made about it."""

    # The ``AssetRecord`` draft of 03 §6.1: the claims a checker verifies.  Docstrings of the reply
    # models are shown to the roles in their schema, so they say nothing about arms or studies.

    name: Name
    url: Url
    source: AssetSource
    spdx: Spdx | None
    redistribution: Redistribution
    ai_input_restriction: AiInput
    dimensions_m: Dimensions | None
    polycount: Annotated[StrictInt, Field(ge=1, le=10_000_000)] | None
    rationale: Text
    citations: Annotated[list[RetrievalId], Field(max_length=8)] = Field(default_factory=list)


class AssetProposal(ContractModel):
    """Candidate drafts, or an abstention, never both."""

    # The ``cite`` and ``grounded`` arms' reply.

    need_id: ShortId
    drafts: Annotated[list[AssetDraft], Field(max_length=3)] = Field(default_factory=list)
    abstain: Literal["INSUFFICIENT_EVIDENCE"] | None = None
    store_queries: Annotated[list[StoreQuery], Field(max_length=3)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _drafts_or_abstain(self) -> AssetProposal:
        if bool(self.drafts) == (self.abstain is not None):
            raise ValueError("give one to three drafts, or abstain with no drafts")
        return self


class PlainSuggestion(ContractModel):
    """One suggested asset."""

    name: Name
    description: Text


class PlainProposal(ContractModel):
    """Suggestions, or an abstention, never both."""

    # The ``none`` arm's reply: free text; its claims are only what it volunteers.

    need_id: ShortId
    suggestions: Annotated[list[PlainSuggestion], Field(max_length=3)] = Field(default_factory=list)
    abstain: Literal["INSUFFICIENT_EVIDENCE"] | None = None

    @model_validator(mode="after")
    def _suggestions_or_abstain(self) -> PlainProposal:
        if bool(self.suggestions) == (self.abstain is not None):
            raise ValueError("give one to three suggestions, or abstain with none")
        return self


# --- Study 3a: retrievals and the survey -------------------------------------------------------- #
class Retrieval(ContractModel):
    """One fetch by a source tool: what was asked, what came back and the SHA-256 of the bytes."""

    retrieval_id: RetrievalId
    tool: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]
    url: Url
    status: Annotated[StrictInt, Field(ge=0, le=999)]
    fetched_at: Annotated[str, StringConstraints(max_length=40)]
    body_sha256: Sha256Hex | None
    bytes: Annotated[StrictInt, Field(ge=0)]
    error: Annotated[str, StringConstraints(max_length=300)] | None = None


DimensionCheck = Literal["match", "mismatch", "unknown"]


class SurveyItem(ContractModel):
    """The check of one draft."""

    # The Surveyor's item (03 §11.3 step 3).

    draft_index: Annotated[StrictInt, Field(ge=0, le=2)]
    verdict: Literal["confirmed", "corrected", "rejected"]
    spdx: Spdx | None
    licence_retrieval_id: RetrievalId | None  # the retrieval holding the licence text
    redistribution: Redistribution
    ai_input_restriction: AiInput
    dimensions_m: Dimensions | None
    dimensions_check: DimensionCheck
    units_axis: Annotated[str, StringConstraints(max_length=200)] | None
    polycount: Annotated[StrictInt, Field(ge=1, le=10_000_000)] | None
    textures: Annotated[str, StringConstraints(max_length=200)] | None
    rig_facts: Annotated[str, StringConstraints(max_length=300)] | None
    limitations: Text
    citations: Annotated[list[RetrievalId], Field(max_length=8)] = Field(default_factory=list)


class SurveyDraft(ContractModel):
    """One check per draft."""

    need_id: ShortId
    items: Annotated[list[SurveyItem], Field(max_length=3)]


class Recheck(ContractModel):
    """A cited retrieval fetched again by code: the citation holds when the bytes are the same."""

    retrieval_id: RetrievalId
    url: Url
    first_sha256: Sha256Hex | None
    recheck_sha256: Sha256Hex | None
    status: Annotated[StrictInt, Field(ge=0, le=999)]
    same: bool


class SurveyReport(ContractModel):
    """The ``SurveyReport`` of 03 §11.3: the Surveyor's items, the licence-text hash of each item
    (the SHA-256 of the retrieval it names, computed by code) and every cited retrieval re-fetched."""

    need_id: ShortId
    items: Annotated[list[SurveyItem], Field(max_length=3)]
    licence_text_sha256: Annotated[list[Sha256Hex | None], Field(max_length=3)]
    rechecks: Annotated[list[Recheck], Field(max_length=64)] = Field(default_factory=list)


# --- Study 3b: exemplar fragments and their records --------------------------------------------- #
RoomType = Literal["living", "kitchen", "bedroom", "bathroom", "hall", "store"]
TemplateKind = Literal["layout", "motif", "light_rig", "camera_rig", "controller_wiring"]
LicenceTier = Literal["tier1", "ucl", "owned"]


class ExemplarFragment(ContractModel):
    """The typed part of a template a Study 3b planner is shown (SceneSpec v2 types; 03 §12).

    ``room_types`` and ``floor_area_m2`` are what EX-ret reads; the shell, objects and lights are
    SceneSpec v2 values (objects on admitted catalogue ids with the catalogue's defaults, one zone per
    room).  Ids are renamed with letters only (``room_a``, ``obj_ab``, ``door_a``, ``win_a``,
    ``lamp_a``, ``zone_a``): they carry no source name and no digit the leakage scan would read."""

    exemplar_id: ShortId
    family: Study3Family
    kind: Literal["layout"]
    room_types: Annotated[list[RoomType], Field(max_length=8)]
    floor_area_m2: Annotated[FiniteFloat, Field(gt=0, le=10_000)]
    shell: RoomShellSpec | YardShellSpec
    zones: Annotated[dict[EntityId, ZoneSpec], Field(max_length=8)] = Field(default_factory=dict)
    objects: Annotated[dict[EntityId, ObjectSpec], Field(max_length=64)] = Field(
        default_factory=dict
    )
    lights: Annotated[dict[EntityId, LightSpec], Field(max_length=8)] = Field(default_factory=dict)
    motifs: Annotated[dict[EntityId, MotifCall], Field(max_length=16)] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _shell_of_family(self) -> ExemplarFragment:
        want = "room" if self.family == "apartment_v1" else "yard"
        if self.shell.kind != want:
            raise ValueError(f"a {self.family} fragment has a {want!r} shell")
        return self


class TemplateSource(ContractModel):
    url: Url
    commit: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,40}$")] | None
    archive_sha256: Sha256Hex | None
    retrieved_at: Annotated[str, StringConstraints(max_length=40)]
    item: Annotated[str, StringConstraints(max_length=80)] | None = None  # e.g. "val.jsonl.gz:412"


class TemplateLicence(ContractModel):
    spdx: Spdx
    tier: LicenceTier
    text_sha256: Sha256Hex | None  # None only for owned layouts (the repository's own code)


class ExtractorRef(ContractModel):
    name: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_.]{1,64}$")]
    version: Annotated[str, StringConstraints(pattern=r"^[0-9]+\.[0-9]+$")]


class TemplateRecord(ContractModel):
    """03 §12: ``TemplateRecord{exemplar_id, kind, source, licence, extractor, fragment_sha256,
    mapped_coverage, leakage_audit_sha256}``, plus the catalogue the fragment was mapped onto and
    what the extractor dropped."""

    exemplar_id: ShortId
    kind: TemplateKind
    family: Study3Family
    source: TemplateSource
    licence: TemplateLicence
    extractor: ExtractorRef
    fragment_sha256: Sha256Hex
    mapped_coverage: Annotated[FiniteFloat, Field(ge=0, le=1)]
    leakage_audit_sha256: Sha256Hex
    catalogue_sha256: Sha256Hex
    dropped: dict[str, Annotated[StrictInt, Field(ge=0)]] = Field(default_factory=dict)
    # Where the validator's carrier scene parks the reference robot (``templates_v2.extractor``); a
    # light rig has no carrier.
    carrier_spot: Vec2 | None = None


class Footprint(ContractModel):
    x_m: Annotated[FiniteFloat, Field(gt=0, le=200)]
    z_m: Annotated[FiniteFloat, Field(gt=0, le=200)]


class TemplateQuery(ContractModel):
    """03 §12's ``TemplateQuery``, derived by code from the frozen GoalSpec (``study3b.query_of``)."""

    goal_spec_hash: Sha256Hex
    family: Study3Family
    room_types: Annotated[list[RoomType], Field(max_length=8)]
    footprint_m: Footprint
    robot_kind: Literal["jackal_ab_v1", "humanoid_kin_v1"]
    required_object_types: Annotated[list[CatalogueId], Field(max_length=32)] = Field(
        default_factory=list
    )
    lighting_intent: Literal["sun_only", "sun_and_lights"]
    motion_requirements: Annotated[
        list[Annotated[str, StringConstraints(max_length=40)]], Field(max_length=16)
    ] = Field(default_factory=list)
    k: Annotated[StrictInt, Field(ge=0, le=16)]


class Retrieved(ContractModel):
    exemplar_id: ShortId
    score: FiniteFloat
    rationale: Annotated[str, StringConstraints(max_length=200)]


class TemplateRetrieval(ContractModel):
    """03 §12's ``TemplateRetrieval``: the arm, the fragments in the order shown (EX-ret: most similar
    last) and an abstention when the pool has fewer than ``k`` fragments."""

    arm: Literal["EX-none", "EX-rand", "EX-ret"]
    exemplars: Annotated[list[Retrieved], Field(max_length=16)]
    abstain: bool = False
