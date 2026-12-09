"""The assumption ledger (03 §8.4; spine v2 S3.6): findings that a child has made stale.

Each finding stores ``depends_on = [(pointer_prefix, fragment_sha256)]``, the hashes of the spec
fragments it was judged on.  When a later candidate changes the hash of a listed fragment, the
finding is stale for that candidate, and stale findings never feed the ranker, evolution or any
meta-review.  Shared by every cell; S\\* and S\\*-struct see the stale marks through
``list_candidates`` and the pushed bundle.  Deterministic; no model.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from typing import Annotated, Any, Final, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from scenelab.contracts.common import (
    ContractModel,
    FiniteFloat,
    Sha256Hex,
    ShortId,
    canonical_json_bytes,
    sha256_hex,
)
from scenelab.contracts.v2.common import SchemaVersionV2
from scenelab.contracts.v2.scene import SceneSpec

Pointer = Annotated[str, StringConstraints(max_length=256, pattern=r"^(/[^/]+)*$")]
# The hash of a fragment that is absent (an object removed, a light deleted).
ABSENT_SHA256: Final = sha256_hex(b"<absent>")


class Dependency(ContractModel):
    pointer_prefix: Pointer
    fragment_sha256: Sha256Hex


class LedgerFinding(ContractModel):
    """A finding as the ledger keeps it.  ``gate`` is the verifier's gate name (DM2a, OB-MOVE,
    ...), ``t_first_s`` the first violating episode time, ``pointer_hints`` the blame map's."""

    schema_version: SchemaVersionV2 = "2.0"
    finding_id: ShortId
    candidate_id: UUID
    gate: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.\-]{1,32}$")]
    subject_ids: Annotated[list[str], Field(max_length=8)] = Field(default_factory=list)
    t_first_s: Annotated[FiniteFloat, Field(ge=-2, le=32)] | None = None
    pointer_hints: Annotated[list[Pointer], Field(max_length=8)] = Field(default_factory=list)
    depends_on: Annotated[list[Dependency], Field(min_length=1, max_length=32)]
    # A finding that cites no evidence is advisory: it never blocks and never drives selection.
    severity: Literal["blocking", "advisory"] = "blocking"


def _resolve(doc: Any, pointer: str) -> Any:
    node = doc
    for raw in pointer.split("/")[1:]:
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            return _ABSENT
    return node


class _Absent:
    pass


_ABSENT: Final = _Absent()


def fragment_sha256(spec: SceneSpec | Mapping[str, Any], pointer: str) -> str:
    doc = spec.model_dump(mode="json") if isinstance(spec, SceneSpec) else spec
    node = _resolve(doc, pointer)
    if node is _ABSENT:
        return ABSENT_SHA256
    return sha256_hex(canonical_json_bytes(node))


def dependencies(spec: SceneSpec, prefixes: Iterable[str]) -> list[Dependency]:
    doc = spec.model_dump(mode="json")
    return [
        Dependency(pointer_prefix=p, fragment_sha256=fragment_sha256(doc, p))
        for p in sorted(set(prefixes))
    ]


def stale_prefixes(finding: LedgerFinding, spec: SceneSpec) -> list[str]:
    doc = spec.model_dump(mode="json")
    return [
        d.pointer_prefix
        for d in finding.depends_on
        if fragment_sha256(doc, d.pointer_prefix) != d.fragment_sha256
    ]


def is_stale(finding: LedgerFinding, spec: SceneSpec) -> bool:
    return bool(stale_prefixes(finding, spec))


def resolved(finding: LedgerFinding, passed_gates: Collection[str]) -> bool:
    """A blocking finding about a gate that passes on the candidate it is read for is resolved for that
    candidate (the manager's design judgment of 23 Oct): the gate, not the critic, decides pass or fail
    (03 §6, 05 §10.2), and a candidate with no visible failure takes a refine child (03 §9.1).  Advisory
    findings, findings naming no gate, and gates the cell does not see pass or that were not evaluated
    (absent from ``passed_gates``) are never resolved.  Per candidate: the ledger keeps every finding."""
    return finding.severity == "blocking" and finding.gate in passed_gates


def live_findings(
    findings: Iterable[LedgerFinding], spec: SceneSpec, passed_gates: Collection[str] = ()
) -> list[LedgerFinding]:
    """The findings that may still feed the ranker, evolution or a meta-review for ``spec``: neither stale
    (03 §8.4) nor resolved for the candidate whose visible passing gates are ``passed_gates``."""
    return [f for f in findings if not is_stale(f, spec) and not resolved(f, passed_gates)]
