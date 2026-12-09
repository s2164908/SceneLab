"""The Track R baselines' chain rules (cells A and Bx3; 01's cell table, 03 §9.3, 06 §3): deterministic, no model.

Both cells start from the shared seeded root and grow sequential chains, one candidate per execution.  The rules
here are the ones the runner (``runs_v2.baselines``) applies and the record's recompute re-applies from the
stored bytes, so the two cannot drift apart:

* a chain's **representative** is its best executed candidate by visible gates (visible-valid first), then
  ``Q_det``, ties to the earlier execution; the seeded root if the chain executed nothing (the manager's design
  judgment of 23 Oct, 06 §3's Bx3 rule read inside each chain);
* **Bx3** selects the best representative by the same order, ties to the lower chain ("its best chain by visible
  gates, then Q_det", 06 §3); **B(k = 1)** is chain 1's representative read alone;
* **A** selects "its last visible-valid candidate, else its last candidate" (03 §9.3, 06 §3), the seeded root if
  it executed nothing.

The chains' own caps are 3, 3 and 2 executions (Bx3) and 3 (A), and the model-call shares 6, 6 and 4 with 2
spare, first come (Bx3; A has its 8 calls to itself).  Stage 2's two-debug-descendants-per-root rule (03 §9.1)
bounds the scheduler's tree of roots and children, not these chains: on Track R every chain hangs from the one
seeded root, so it would cut each chain at two executions, below the plan's caps.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal
from uuid import UUID

from scenelab.runs_v2.caps import B3_CHAIN_EXECUTIONS, EXECUTION_CAPS, MODEL_CALL_CAPS
from scenelab.runs_v2.visibility import VisibleReport, q_det, visible_valid

ChainCell = Literal["A", "B3"]
CHAIN_CELLS: Final[frozenset[str]] = frozenset({"A", "B3"})
CHAIN_EXECUTIONS: Final[dict[str, tuple[int, ...]]] = {
    "B3": B3_CHAIN_EXECUTIONS,
    "A": (EXECUTION_CAPS["A"],),
}
B3_CALL_SHARES: Final[tuple[int, int, int]] = (6, 6, 4)  # two calls per execution
B3_SPARE_CALLS: Final = 2  # 18 - 16: re-asks after a refused proposal, first come
CHAIN_CALL_SHARES: Final[dict[str, tuple[int, ...]]] = {
    "B3": B3_CALL_SHARES,
    "A": (int(MODEL_CALL_CAPS["A"] or 0),),
}
SPARE_CALLS: Final[dict[str, int]] = {"B3": B3_SPARE_CALLS, "A": 0}


@dataclass(frozen=True)
class Step:
    """One executed candidate of a chain, as the rules read it."""

    candidate_id: UUID
    exec_index: int
    view: VisibleReport


def _key(step: Step) -> tuple[bool, tuple[int, float]]:
    return visible_valid(step.view), q_det(step.view)


def representative(steps: Sequence[Step], seeded_root: UUID) -> UUID:
    """The chain's best executed candidate by visible gates, then Q_det, ties to the earlier execution; the
    seeded root when the chain executed nothing."""
    best: Step | None = None
    for step in sorted(steps, key=lambda s: s.exec_index):
        if best is None or _key(step) > _key(best):
            best = step
    return best.candidate_id if best is not None else seeded_root


def best_chain(representatives: Sequence[tuple[int, UUID, VisibleReport]]) -> UUID | None:
    """Bx3: the best chain's representative by visible gates, then Q_det, ties to the lower chain."""
    best: tuple[int, UUID, VisibleReport] | None = None
    for item in sorted(representatives, key=lambda r: r[0]):
        if best is None or (visible_valid(item[2]), q_det(item[2])) > (
            visible_valid(best[2]),
            q_det(best[2]),
        ):
            best = item
    return best[1] if best is not None else None


def last_visible_valid(steps: Sequence[Step], seeded_root: UUID) -> tuple[UUID, str]:
    """A: its last visible-valid candidate, else its last candidate, else the seeded root."""
    ordered = sorted(steps, key=lambda s: s.exec_index)
    valid = [s for s in ordered if visible_valid(s.view)]
    if valid:
        return valid[-1].candidate_id, "last visible-valid"
    if ordered:
        return ordered[-1].candidate_id, "last candidate (none visible-valid)"
    return seeded_root, "the seeded root (nothing executed)"
