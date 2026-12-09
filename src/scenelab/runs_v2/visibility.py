"""What each Study 1 cell may see of a verification (03 §9.2, §10.1; backlog item S3-B16).

The verifier always scores the full DVC set; each cell's roles then see only their level of it:

* ``full`` (MA, S*, S*-struct, Bx3): every gate with values, ``t_first``, subjects, pointer hints
  and evidence, and every frame, except that Bx3 sees no frame at all (its chains are Stage 2's
  condition B, "no vision": 01's cell table, 04's evidence table);
* ``verdict`` (MA-verdict): static gates and the t = 0 part of obligations in full, and only the
  name and pass or fail of dynamic gates and dynamic obligations; frames at t = 0 only;
* ``static`` (MA-static): static gates and the t = 0 part of obligations; nothing about dynamic gates
  or obligations; frames and probe at t = 0 only;
* ``names`` (A): compile and import errors and the names of failed gates; no values, no frames.

Scoping is enforced here, in code, not by prompt wording (03 §10.2); ``test_a_sees_nothing_extra``
guards the A filter, because Stage 2 once ignored its ``rich_feedback`` flag.
"""

from __future__ import annotations

from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import Field

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictBool
from scenelab.contracts.v2.gates import EvidenceRef, GateKind, GateName, GateReport, Pointer

CellId = Literal[
    "MA",
    "MA-static",
    "MA-verdict",
    "S*",
    "S*-struct",
    "B3",
    "A",
    # Study 2 organisations (03 §4.5): gates, functional critic and ranker at full visibility.
    "Q2-SC",
    "Q2-Fn",
    "Q2-Hi",
    "Q2-Hi-obj",
    "Q2-Hy",
    "Q2-Hy-inv",
]
Visibility = Literal["full", "verdict", "static", "names"]

VISIBILITY_OF_CELL: Final[dict[str, Visibility]] = {
    "MA": "full",
    "S*": "full",
    "S*-struct": "full",
    "B3": "full",
    "MA-verdict": "verdict",
    "MA-static": "static",
    "A": "names",
    **dict.fromkeys(("Q2-SC", "Q2-Fn", "Q2-Hi", "Q2-Hi-obj", "Q2-Hy", "Q2-Hy-inv"), "full"),
}
T0_KINDS: Final[frozenset[str]] = frozenset({"static", "obligation_t0"})
# Cells that see every gate's values but no frame (Bx3: execution feedback with values, no vision;
# 01's cell table, 04's evidence table "Static values only, no frames").
FRAMELESS_CELLS: Final[frozenset[str]] = frozenset({"B3"})


class VisibleGate(ContractModel):
    """A gate as a cell sees it; fields its level hides are null or empty."""

    gate: GateName
    kind: GateKind
    hard: StrictBool
    passed: StrictBool | None
    value: FiniteFloat | None = None
    threshold: FiniteFloat | None = None
    unit: str | None = None
    t_first_s: FiniteFloat | None = None
    subject_ids: list[str] = Field(default_factory=list)
    pointer_hints: list[Pointer] = Field(default_factory=list)
    evidence_ids: list[EvidenceRef] = Field(default_factory=list)
    soft_margin: FiniteFloat | None = None


class VisibleReport(ContractModel):
    candidate_id: UUID
    cell: CellId
    visibility: Visibility
    built: StrictBool
    compile_errors: Annotated[list[str], Field(max_length=32)] = Field(default_factory=list)
    gates: list[VisibleGate] = Field(default_factory=list)
    failed_gate_names: list[GateName] = Field(default_factory=list)  # the only gate field A sees


def visible_report(report: GateReport, cell: CellId) -> VisibleReport:
    level = VISIBILITY_OF_CELL[cell]
    base = {
        "candidate_id": report.candidate_id,
        "cell": cell,
        "visibility": level,
        "built": report.built,
        "compile_errors": list(report.compile_errors),
    }
    if level == "names":
        failed = sorted(r.gate for r in report.results if r.hard and r.passed is False)
        return VisibleReport(**base, failed_gate_names=failed)
    gates: list[VisibleGate] = []
    for r in report.results:
        if level == "full" or r.kind in T0_KINDS:
            gates.append(VisibleGate(**r.model_dump()))
        elif level == "verdict":
            gates.append(VisibleGate(gate=r.gate, kind=r.kind, hard=r.hard, passed=r.passed))
        # static: dynamic gates and dynamic obligations are not shown at all
    return VisibleReport(**base, gates=gates)


def visible_valid(view: VisibleReport) -> bool:
    """Eligible (visible-valid): built and every hard gate the cell can see passed."""
    if not view.built or view.compile_errors:
        return False
    if view.visibility == "names":
        return not view.failed_gate_names
    return all(g.passed is True for g in view.gates if g.hard)


def passed_gates(view: VisibleReport | None) -> frozenset[str]:
    """The gates the cell sees pass on a candidate (``passed is True``): what resolves a blocking finding
    (``ledger.resolved``).  A gate the cell does not see, or one not evaluated, is not in it."""
    if view is None:
        return frozenset()
    return frozenset(g.gate for g in view.gates if g.passed is True)


def visible_failure(view: VisibleReport) -> bool:
    """A visible gate failed: a child of this candidate is a debug child (03 §9.1)."""
    return not visible_valid(view)


def q_det(view: VisibleReport) -> tuple[int, float]:
    """The deterministic score (03 §9.2; design judgment): lexicographic, first the number of
    visible hard gates and obligations passed, then the mean normalised soft margin the cell can
    see (0 when it sees none)."""
    if view.visibility == "names":
        return (0 if view.failed_gate_names or not view.built else 1, 0.0)
    passed = sum(1 for g in view.gates if g.hard and g.passed is True)
    margins = [g.soft_margin for g in view.gates if g.soft_margin is not None]
    return passed, (sum(margins) / len(margins) if margins else 0.0)


FrameStream = Literal["canonical", "probe_a", "probe_b"]


def frame_visible(cell: CellId, *, t_s: float, stream: FrameStream) -> bool:
    """Which evidence frames a cell's roles may be shown (03 §10.1)."""
    level = VISIBILITY_OF_CELL[cell]
    if cell in FRAMELESS_CELLS:
        return False
    if level == "full":
        return True
    if level == "names":
        return False
    at_t0 = abs(t_s) < 1e-9
    if level == "verdict":
        return at_t0 and stream == "canonical"
    return at_t0  # static: t = 0 frames and the t = 0 probe
