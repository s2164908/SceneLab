"""The v2 gate report: every gate verdict the verifier recomputes for one execution (03 §15).

The verifier (S3-B10 obligations, S3-B12 DM gates and the static set) writes one ``GateReport`` per
execution, always for the full DVC set; what a cell may *see* of it is cut by
:mod:`scenelab.runs_v2.visibility` (S3-B16).  Gate names are generic
(``H.dyn_robot_penetration``), never a defect's name.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, FiniteFloat, Sha256Hex, StrictBool
from scenelab.contracts.v2.common import SchemaVersionV2

GateName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_.\-]{0,63}$")]
Pointer = Annotated[str, StringConstraints(max_length=256, pattern=r"^(/[^/]+)*$")]
EvidenceRef = Annotated[str, StringConstraints(pattern=r"^[a-z]+:[A-Za-z0-9_.:@/\-]{1,150}$")]

# static: t = 0 and pre-roll gates; dynamic: motion-time gates; obligation_t0 / obligation_dynamic:
# the t = 0 part of an obligation (robot type and regions, light poses at t = 0, a requested mover
# still having a motion) and its episode part (the executed path).
GateKind = Literal["static", "dynamic", "obligation_t0", "obligation_dynamic"]


class GateResult(ContractModel):
    gate: GateName
    kind: GateKind
    hard: StrictBool  # inside DVC (a demoted or unpromoted gate is soft)
    passed: StrictBool | None  # None: not evaluated (a soft gate waiting for promotion)
    value: FiniteFloat | None = None
    threshold: FiniteFloat | None = None
    unit: Annotated[str, StringConstraints(max_length=16)] | None = None
    t_first_s: Annotated[FiniteFloat, Field(ge=-2, le=32)] | None = None
    subject_ids: Annotated[list[str], Field(max_length=8)] = Field(default_factory=list)
    pointer_hints: Annotated[list[Pointer], Field(max_length=8)] = Field(default_factory=list)
    evidence_ids: Annotated[list[EvidenceRef], Field(max_length=16)] = Field(default_factory=list)
    soft_margin: Annotated[FiniteFloat, Field(ge=-1, le=1)] | None = None  # normalised, for Q_det


class GateReport(ContractModel):
    schema_version: SchemaVersionV2 = "2.0"
    candidate_id: UUID
    spec_sha256: Sha256Hex
    episode_seed: Annotated[int, Field(strict=True, ge=0)]
    built: StrictBool  # the build and named EditMode tests ran (an unbuilt candidate has no gates)
    compile_errors: Annotated[
        list[Annotated[str, StringConstraints(max_length=500)]], Field(max_length=32)
    ] = Field(default_factory=list)
    results: Annotated[list[GateResult], Field(max_length=128)] = Field(default_factory=list)
    worker_seconds: Annotated[FiniteFloat, Field(ge=0)]

    @model_validator(mode="after")
    def _unique_gates(self) -> GateReport:
        names = [r.gate for r in self.results]
        if len(set(names)) != len(names):
            raise ValueError("a gate appears twice in one report")
        if not self.built and self.results:
            raise ValueError("an unbuilt candidate has no gate results")
        return self

    def hard_failures(self) -> list[GateResult]:
        return [r for r in self.results if r.hard and r.passed is False]

    def dvc_valid(self) -> bool:
        """Every hard gate passed on this execution (DVC needs this on all three replays)."""
        return self.built and all(r.passed is True for r in self.results if r.hard)
