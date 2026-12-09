"""A typed protocol deviation and the study version it creates (06 §8.4: "any later change is a typed `Deviation`
that creates a new study version, reported separately"; the manager's rulings of 23 Oct, Prereg-1 checklist §6).

A deviation is filed into the campaign's ledger (``scenelab campaign-v2 deviation``), never edited or removed.  Its
``kind`` fixes whether it bumps the study version: a kind that changes a frozen input of the campaign (its models, the
build, the runtime lock, the task set or order, the catalogue, the caps, the protocol) bumps it and must name every
change of the ledger header it makes (``header_changes``: from the effective value, to the value the current inputs
produce); a logged event (an unblinding, a failed independent replay, an infrastructure event, a leakage finding) bumps
nothing and changes nothing.  A deviation that reopens completed blocks (``reopen``) says, before any re-run result
exists, whether those blocks' earlier-version outcomes stay in the version 1 analysis (``v1_disposition``).  Every bump
splits the analysis; the primary analysis is version 1.  A catalogue admission never enters Study 1 (05 §6), so
``catalogue_change`` is refused for it.
"""

from __future__ import annotations

from typing import Annotated, Any, Final, Literal, get_args

from pydantic import ConfigDict, Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, ShortId, canonical_json_bytes, sha256_hex

DeviationKind = Literal[
    "model_drift",
    "harness_change",
    "runtime_change",
    "task_change",
    "catalogue_change",
    "cap_change",
    "protocol_change",
    "unblinding",
    "replay_failure",
    "infrastructure_event",
    "leakage",
]
# The kinds that change a frozen input, hence bump the study version; the others are logged events.
BUMPING_KINDS: Final[frozenset[str]] = frozenset(
    {
        "model_drift",
        "harness_change",
        "runtime_change",
        "task_change",
        "catalogue_change",
        "cap_change",
        "protocol_change",
    }
)
DEVIATION_RULE: Final = (
    "Any change after the freeze is a typed deviation filed into the campaign ledger. A kind that changes a frozen "
    "input bumps the study version and names every header change it makes; a logged event bumps nothing. Every bump "
    "splits the analysis: the primary analysis is version 1, and each later version is reported separately, pooled "
    "only where Prereg-1 names a sensitivity. A deviation that reopens completed blocks sets, at filing, whether "
    "their earlier outcomes stay in the version 1 analysis (keep) or leave it (exclude); the re-run is reported under "
    "the new version. A catalogue admission never enters Study 1. Burn-in files no deviation."
)

Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class HeaderChange(ContractModel):
    """One ledger-header value the deviation changes: a top-level key or ``frozen.<key>``."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, validate_default=True, populate_by_name=True
    )
    before: Any = Field(alias="from")
    after: Any = Field(alias="to")


class EvidenceFile(ContractModel):
    path: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    file_sha256: Sha256


class Deviation(ContractModel):
    schema_version: Literal["1.0"] = "1.0"
    deviation_id: Annotated[str, StringConstraints(pattern=r"^DEV-[0-9]{3}$")]
    filed_at: Annotated[str, StringConstraints(min_length=10, max_length=40)]  # ISO time
    decided_by: Annotated[str, StringConstraints(pattern=r"^(?:DEC|OD)-[0-9]{1,3}[a-z]?$")]
    study: Literal["S1", "S2", "S3b", "all"]
    kind: DeviationKind
    description: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    header_changes: dict[
        Annotated[str, StringConstraints(pattern=r"^(?:frozen\.)?[a-z][a-z0-9_]{0,63}$")],
        HeaderChange,
    ] = Field(default_factory=dict)
    reopen: (
        Literal["none", "all"] | Annotated[list[ShortId], Field(min_length=1, max_length=200)]
    ) = "none"
    v1_disposition: Literal["keep", "exclude"] | None = None
    evidence: Annotated[list[EvidenceFile], Field(max_length=20)] = Field(default_factory=list)

    @property
    def bumps(self) -> bool:
        return self.kind in BUMPING_KINDS

    def applies_to(self, study: str) -> bool:
        return self.study in (study, "all")

    @model_validator(mode="after")
    def _rules(self) -> Deviation:
        if self.kind == "catalogue_change" and self.study in ("S1", "all"):
            raise ValueError("a catalogue admission never enters Study 1 (05 §6): refused for S1")
        if self.bumps and not self.header_changes:
            raise ValueError(
                f"a {self.kind} deviation changes a frozen input: name each header change"
            )
        if not self.bumps and self.header_changes:
            raise ValueError(
                f"a {self.kind} deviation is a logged event and changes no header value"
            )
        if self.reopen != "none" and self.v1_disposition is None:
            raise ValueError(
                "a deviation that reopens blocks sets v1_disposition (keep or exclude) at filing"
            )
        if self.reopen == "none" and self.v1_disposition is not None:
            raise ValueError("v1_disposition belongs to a deviation that reopens blocks")
        if self.reopen != "none" and not self.bumps:
            raise ValueError("only a deviation that bumps the study version reopens blocks")
        return self


def deviation_policy() -> dict[str, object]:
    return {
        "kinds": sorted(get_args(DeviationKind)),
        "bumping": sorted(BUMPING_KINDS),
        "rule": DEVIATION_RULE,
    }


def deviation_policy_sha256() -> str:
    """The hash the Prereg-1 package cites for the deviation policy."""
    return sha256_hex(canonical_json_bytes(deviation_policy()))
