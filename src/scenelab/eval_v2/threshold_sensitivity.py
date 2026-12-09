"""06 §6.3's threshold sensitivity: "thresholds varied ±50% by default, plus the preregistered ranges penetration
0.005-0.02 m and shadow presence 0.5-0.7 (to verify with OP which band is intended for these two)".

A gate's verdict cannot be recomputed from its stored scalar (LPI also reads ``max_deg``, DM3 stuck a duration over a
speed, directions differ), so every Study 1 run's selected candidate is re-verified from its stored replay evidence
(``UnityV2Executor.reverify_replays``: no Unity) with the registry's thresholds overridden, and its DVC recomputed.
Before any variant, the re-verification without an override must reproduce every stored DVC replay report exactly;
otherwise nothing is reported (:class:`SelfCheckFailed`).  The derived arms' stored replays (MA-1shot, B(k = 1), C1's
arm when its selection changed; ``runs_v2.derived``) pass the same self-check from their own job directories
(``replays_<arm>``): their verdicts feed Table 1's derived rows (DVC per seed, the static-dynamic gap), and
``recompute_derived`` re-derives DVC from them but cannot re-verify them (the manager, 25 Oct).  They get no variants.

The variants (the manager's design judgments of 23 Oct): every registry threshold together at x0.5 and at x1.5; the
three 0.01 m penetration gates (``H.static_penetration``, DM2a, DM2b) at 0.005 and at 0.02 m, one range end at a time;
DM1a's presence minimum at 0.5 and at 0.7.  Only the registry's ``threshold`` column changes: gate ``params`` (LPI's
``max_deg``, DM3's speed and goal radius, ...), the obligations' tolerances and the GoalSpec's arrival deadlines stay.
DM1a is soft until promoted, so while it is unpromoted its variants cannot change DVC; which band OP intends is open.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any, Final

from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.contracts.v2.gates import GateReport
from scenelab.runs_v2.derived import DerivedRecordV2
from scenelab.runs_v2.record import RunRecordV2
from scenelab.runs_v2.replay import dvc
from scenelab.verify_v2.registry import DYNAMIC, STATIC

PENETRATION_GATES: Final = (
    "H.static_penetration",
    "H.dyn_robot_penetration",
    "H.dyn_limb_penetration",
)
SHADOW_GATE: Final = "H.dyn_shadow_presence"
NOTES: Final = (
    "only the registry's threshold column varies; gate params, obligation tolerances and GoalSpec arrival deadlines "
    "are unchanged",
    "DM1a is soft until promoted: while unpromoted its variants cannot change DVC; the shadow band (0.5 or 0.7) is "
    "for OP to confirm (06 §6.3)",
    "DM4b's 0.02 m foot limit is not one of the penetration range's gates",
)
# (the record, the overrides or None) -> the record's selected candidate's DVC replay reports, re-verified
Reverify = Callable[[RunRecordV2, Mapping[str, float] | None], Mapping[int, GateReport]]
# a derived record -> its stored replays re-verified from their job directory, no override
ReverifyDerived = Callable[[DerivedRecordV2], Mapping[int, GateReport]]


class SelfCheckFailed(ValueError):
    """The re-verification without an override did not reproduce a stored replay report."""


def variants() -> dict[str, dict[str, float]]:
    numeric = {g.gate: g.threshold for g in (*STATIC, *DYNAMIC) if g.threshold is not None}
    return {
        "all x0.5": {gate: value * 0.5 for gate, value in numeric.items()},
        "all x1.5": {gate: value * 1.5 for gate, value in numeric.items()},
        "penetration 0.005 m": dict.fromkeys(PENETRATION_GATES, 0.005),
        "penetration 0.02 m": dict.fromkeys(PENETRATION_GATES, 0.02),
        "shadow presence 0.5": {SHADOW_GATE: 0.5},
        "shadow presence 0.7": {SHADOW_GATE: 0.7},
    }


def _reproduces(
    where: str, stored: Mapping[int, GateReport], again: Mapping[int, GateReport]
) -> int:
    for seed, report in stored.items():
        if again.get(seed) is None or again[seed].model_dump(mode="json") != report.model_dump(
            mode="json"
        ):
            raise SelfCheckFailed(
                f"{where} seed {seed}: the re-verification does not reproduce the stored report"
            )
    return len(stored)


def self_check_derived(
    derived: Sequence[DerivedRecordV2], reverify: ReverifyDerived
) -> dict[str, Any]:
    """Every derived record's stored replays re-verified without an override and compared with what it stores; a
    record with no replays (nothing selected, or C1's arm keeping MA's selection and so its replays) is counted
    apart."""
    checked = without = 0
    for d in derived:
        stored = {int(s): r for s, r in d.replays.items()}
        if not stored:
            without += 1
            continue
        checked += _reproduces(f"derived {d.arm} of run {d.parent_run_id}", stored, reverify(d))
    return {
        "reports": checked,
        "records": len(derived) - without,
        "records_without_replays": without,
    }


def run_variants(
    records: Sequence[RunRecordV2],
    reverify: Reverify,
    derived: Sequence[DerivedRecordV2] = (),
    reverify_derived: ReverifyDerived | None = None,
) -> dict[str, Any]:
    """Each Study 1 run's DVC under every variant, after the self-check of the runs' and the derived arms' stored
    replays."""
    if derived and reverify_derived is None:
        raise ValueError("derived records need their re-verification (reverify_derived)")
    derived_check = (
        self_check_derived(derived, reverify_derived) if reverify_derived is not None else None
    )
    table = variants()
    runs: list[dict[str, Any]] = []
    checked = 0
    for r in records:
        if r.arm is not None:
            continue
        if r.dvc is None:
            raise ValueError(
                f"run {r.run_id} ({r.cell}, {r.task_id}) has no DVC: not a final record"
            )
        entry: dict[str, Any] = {
            "run_id": str(r.run_id),
            "cell": r.cell,
            "task_id": r.task_id,
            "stored_dvc": r.dvc.valid,
        }
        if r.selected_id is None:  # nothing built: DVC 0 under every threshold
            runs.append(entry | {"dvc": dict.fromkeys(table, False)})
            continue
        stored = {s: r.replays[str(s)] for s in DVC_SEEDS if str(s) in r.replays}
        if set(stored) != set(DVC_SEEDS):
            raise ValueError(f"run {r.run_id} lacks a DVC replay: {sorted(stored)}")
        checked += _reproduces(f"run {r.run_id}", stored, reverify(r, None))
        entry["dvc"] = {
            name: dvc(reverify(r, overrides)).valid for name, overrides in table.items()
        }
        runs.append(entry)
    return {
        "variants": table,
        "runs": runs,
        "self_check": f"{checked} stored DVC replay reports reproduced exactly without an override"
        + (
            f"; the derived arms' {derived_check['reports']} stored replay reports too"
            if derived_check
            else "; the derived arms' replays were not given"
        ),
        "derived_self_check": derived_check,
        "notes": list(NOTES),
    }
