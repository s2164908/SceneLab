"""Replay plumbing (03 §9.3; 06 §3, §4.1 and §4.2; backlog item S3-B18).

The selected candidate of every run is replayed on seeds 11, 22, 33 (DVC) and, for Track G cells,
on 44, 55, 66 (DVC-heldout).  Every gate is recomputed from each replay's bytes; DVC is 1 only if
every hard gate passes on all three seeds, and 0 when nothing was built.  The replay-only arms make
no model calls: MA-1shot replays MA's round-0 leader (its ranker's leader among visible-valid
roots, else the highest-``Q_det`` root); the execution-matched C1 sensitivity selects from the run's
record (``runs_v2.derived.execution_matched_of``).  Track R repair needs DVC, the detecting metric
back in its control band on every replay and the protected ids intact (06 §4.2).  Deterministic; no
model.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from scenelab.contracts.v2.episode import DVC_SEEDS, HELDOUT_SEEDS
from scenelab.contracts.v2.gates import GateReport
from scenelab.runs_v2.scheduler import Candidate, RunResult
from scenelab.runs_v2.visibility import q_det

Track = Literal["G", "R"]


def replay_seeds(track: Track) -> tuple[int, ...]:
    """DVC seeds for every cell; Track G cells add the held-out seeds."""
    return DVC_SEEDS + (HELDOUT_SEEDS if track == "G" else ())


@dataclass(frozen=True)
class SeedSetOutcome:
    valid: bool
    per_seed: dict[int, bool]
    reason: str


def _outcome(
    reports: Mapping[int, GateReport], seeds: Sequence[int], *, built: bool
) -> SeedSetOutcome:
    if not built:
        return SeedSetOutcome(False, {s: False for s in seeds}, "nothing built")
    missing = [s for s in seeds if s not in reports]
    per = {s: (s in reports and reports[s].dvc_valid()) for s in seeds}
    if missing:
        return SeedSetOutcome(False, per, f"replays missing for seeds {missing}")
    ok = all(per.values())
    return SeedSetOutcome(
        ok, per, "every hard gate passed on every seed" if ok else "a hard gate failed"
    )


def dvc(reports: Mapping[int, GateReport], *, built: bool = True) -> SeedSetOutcome:
    return _outcome(reports, DVC_SEEDS, built=built)


@dataclass(frozen=True)
class HeldoutOutcome:
    overall: SeedSetOutcome
    jitter_only: SeedSetOutcome  # seeds 44 and 55
    # seed 66: the controller swap and, when DM1a is promoted, the held-out camera (05 §13), so a seed-66 failure of DM1a
    # or DM1b cannot be attributed to either change alone; no other gate reads the camera
    controller_swap: SeedSetOutcome


def dvc_heldout(reports: Mapping[int, GateReport], *, built: bool = True) -> HeldoutOutcome:
    """Reported overall and by component (06 §4.2)."""
    return HeldoutOutcome(
        overall=_outcome(reports, HELDOUT_SEEDS, built=built),
        jitter_only=_outcome(reports, HELDOUT_SEEDS[:2], built=built),
        controller_swap=_outcome(reports, HELDOUT_SEEDS[2:], built=built),
    )


@dataclass(frozen=True)
class RepairOutcome:
    repaired: bool
    dvc: bool
    metric_in_band: bool
    protected_intact: bool
    per_seed: dict[int, bool] = field(default_factory=dict)


def track_r_repair(
    reports: Mapping[int, GateReport],
    *,
    detecting_gate: str,
    band: tuple[float, float] | None,
    protected_intact: bool,
    built: bool = True,
) -> RepairOutcome:
    """06 §4.2: DVC, and the detecting metric back inside its control band on all replays (for a
    binary gate the band is "passes on all replays"), and the protected ids intact."""
    d = dvc(reports, built=built)
    per: dict[int, bool] = {}
    for seed in DVC_SEEDS:
        rep = reports.get(seed)
        result = next((r for r in rep.results if r.gate == detecting_gate), None) if rep else None
        if result is None:
            per[seed] = False
        elif band is None:
            per[seed] = result.passed is True
        else:
            per[seed] = result.value is not None and band[0] <= result.value <= band[1]
    in_band_all = all(per.values())
    return RepairOutcome(
        repaired=d.valid and in_band_all and protected_intact,
        dvc=d.valid,
        metric_in_band=in_band_all,
        protected_intact=protected_intact,
        per_seed=per,
    )


# --- replay-only arms ------------------------------------------------------------------------------
def _best(pool: Sequence[Candidate]) -> Candidate | None:
    best: Candidate | None = None
    for c in pool:
        if best is None or (
            c.view is not None and best.view is not None and q_det(c.view) > q_det(best.view)
        ):
            best = c
    return best


def ma_1shot(result: RunResult) -> Candidate | None:
    """MA's round-0 leader: the ranker's leader among visible-valid roots, else the highest-Q_det
    root.  No model call: it uses the round-0 ranking the run already made."""
    roots = [c for c in result.candidates if c.kind == "root" and c.executed]
    by_id = {c.candidate_id: c for c in roots if c.eligible()}
    for cid in result.first_rank or []:
        if cid in by_id:
            return by_id[cid]
    return _best(roots)
