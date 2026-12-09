"""Burn-in's s, g, r and p01, C1's status and projected power (06 §5.2, §6.2; 07 §5.3); r is also H-E's "MA's repair
rate of dynamic failures" (06 §4.3), so ``analyze_stage3()`` computes it with the same code.

06 §5.2's definitions (design judgments; OP confirms them at OD-14):

* **s**: "Share of MA-static round-0 roots that pass every static hard gate and obligation on the seed-0 in-loop
  episode".  Over the executed round-0 roots (a refused root has no seed-0 episode; an unbuilt one is not static-valid).
* **g**: "Share of those static-valid roots that fail >= 1 dynamic hard gate or obligation on the same episode".
* **r**: "Share of MA runs with >= 1 dynamically failing round-0 root whose selected candidate is DVC-valid on
  replay".  As written (any dynamically failing root) is primary; the gap-conditioned variant (a root static-valid and
  dynamically failing, which fits Delta1 = s g r's product) is reported beside it.
* **p01**: "Per contrast, share of dev Track G blocks where MA has DVC = 0 and the comparator DVC = 1".

Static means a hard ``static`` or ``obligation_t0`` gate, dynamic a hard ``dynamic`` or ``obligation_dynamic`` gate, as
the static-dynamic gap reads them.  The manipulation check passes at g >= 0.20; C1 stays confirmatory at Delta1 = s g r
>= 0.20.  Power: C1 and C2 by exact Holm at the projected Delta1 and the band from s's, g's and r's Wilson bounds, C2 on
the grid {0.10, 0.15, 0.20, 0.25}, each at the measured p01 and at {0.05, 0.10, 0.15}; C2 alone when C1 is demoted.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

from scenelab.contracts.v2.gates import GateReport
from scenelab.eval_v2.stats import power_holm, power_single, wilson
from scenelab.runs_v2.record import CandidateRecord, RunRecordV2

STATIC_KINDS: Final = ("static", "obligation_t0")
DYNAMIC_KINDS: Final = ("dynamic", "obligation_dynamic")
MANIPULATION_G: Final = 0.20  # 06 §5.2 rule 1
STATUS_DELTA1: Final = 0.20  # 06 §5.2 rule 2
P01_GRID: Final = (0.05, 0.10, 0.15)
DELTA2_GRID: Final = (0.10, 0.15, 0.20, 0.25)
DESIGN_NS: Final = (
    (40, 56),
    (32, 48),
    (24, 40),
)  # (C1 n, C2 n): S-plus; S-full, S-mid, S-lean; S-min (06 §2.3)


def static_valid(report: GateReport) -> bool:
    return report.built and all(
        g.passed is True for g in report.results if g.hard and g.kind in STATIC_KINDS
    )


def dynamic_fails(report: GateReport) -> bool:
    return any(g.passed is False for g in report.results if g.hard and g.kind in DYNAMIC_KINDS)


def round0_roots(record: RunRecordV2) -> list[CandidateRecord]:
    """The cell's executed round-0 roots (the shared Track R root is not the cell's)."""
    return [
        c
        for c in record.candidates
        if c.kind == "root" and c.round == 0 and not c.shared_root and c.report is not None
    ]


def rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "rate": k / n if n else None, "wilson95": list(wilson(k, n))}


def _track_g(records: Sequence[RunRecordV2], cell: str) -> list[RunRecordV2]:
    return [r for r in records if r.cell == cell and r.track == "G" and r.arm is None]


def s_and_g(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """s and g over MA-static's executed round-0 roots on Track G."""
    roots = [c for r in _track_g(records, "MA-static") for c in round0_roots(r)]
    valid = [c for c in roots if c.report is not None and static_valid(c.report)]
    failing = [c for c in valid if c.report is not None and dynamic_fails(c.report)]
    return {"s": rate(len(valid), len(roots)), "g": rate(len(failing), len(valid))}


def repair_rate(records: Sequence[RunRecordV2], *, gap_conditioned: bool = False) -> dict[str, Any]:
    """r: MA's Track G runs with a dynamically failing round-0 root (static-valid too, if ``gap_conditioned``), and
    how many of them selected a DVC-valid candidate."""
    qualifying = []
    for r in _track_g(records, "MA"):
        if any(
            c.report is not None
            and dynamic_fails(c.report)
            and (not gap_conditioned or static_valid(c.report))
            for c in round0_roots(r)
        ):
            if r.dvc is None:
                raise ValueError(f"run {r.run_id} ({r.task_id}) has no DVC: not a final record")
            qualifying.append(r)
    return rate(sum(r.dvc.valid for r in qualifying if r.dvc is not None), len(qualifying))


def _dvc_by_block(records: Sequence[RunRecordV2], cell: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in _track_g(records, cell):
        if r.dvc is None:
            raise ValueError(f"run {r.run_id} ({r.task_id}) has no DVC: not a final record")
        if r.task_id in out:
            raise ValueError(f"{cell} has two runs on block {r.task_id}")
        out[r.task_id] = int(r.dvc.valid)
    return out


def p01(records: Sequence[RunRecordV2], comparator: str) -> dict[str, Any]:
    """The share of Track G blocks run by MA and ``comparator`` where MA fails DVC and the comparator passes; with
    the observed difference MA minus comparator beside it (descriptive)."""
    ma, other = _dvc_by_block(records, "MA"), _dvc_by_block(records, comparator)
    blocks = sorted(set(ma) & set(other))
    k = sum(ma[b] == 0 and other[b] == 1 for b in blocks)
    out = rate(k, len(blocks))
    out["observed_delta"] = sum(ma[b] - other[b] for b in blocks) / len(blocks) if blocks else None
    return out


def _holm(n1: int, d1: float, n2: int, d2: float, p1: float, p2: float) -> list[float] | None:
    if not (d1 >= 0 and d2 >= 0 and d1 + 2 * p1 <= 1 and d2 + 2 * p2 <= 1):
        return None  # not a distribution over the four cells
    return [round(x, 4) for x in power_holm(n1, d1, n2, d2, p1, p01_c2=p2)]


def c1_status(
    s: dict[str, Any],
    g: dict[str, Any],
    r: dict[str, Any],
    p01_c1: dict[str, Any],
    p01_c2: dict[str, Any],
) -> dict[str, Any]:
    """06 §5.2's two rules from the point estimates, the Delta1 band from the Wilson bounds, and the projected power."""
    point = [x["rate"] for x in (s, g, r)]
    delta1 = point[0] * point[1] * point[2] if None not in point else None
    lo = s["wilson95"][0] * g["wilson95"][0] * r["wilson95"][0]
    hi = s["wilson95"][1] * g["wilson95"][1] * r["wilson95"][1]
    manipulation = g["rate"] is not None and g["rate"] >= MANIPULATION_G
    confirmatory = delta1 is not None and delta1 >= STATUS_DELTA1
    p01s: dict[str, tuple[float, float]] = {f"{p:.2f}": (p, p) for p in P01_GRID}
    if p01_c1["rate"] is not None and p01_c2["rate"] is not None:
        p01s = {"measured": (p01_c1["rate"], p01_c2["rate"]), **p01s}
    deltas = {"point": delta1, "wilson_low": lo, "wilson_high": hi}
    power: dict[str, Any] = {}
    for n1, n2 in DESIGN_NS:
        design: dict[str, Any] = {}
        for label, (p1, p2) in p01s.items():
            design[label] = {
                "holm": {
                    d1_label: {f"{d2:.2f}": _holm(n1, d1, n2, d2, p1, p2) for d2 in DELTA2_GRID}
                    for d1_label, d1 in deltas.items()
                    if d1 is not None
                },
                "c2_alone": {
                    f"{d2:.2f}": round(power_single(n2, d2, p2, 0.05), 4)
                    if d2 + 2 * p2 <= 1
                    else None
                    for d2 in DELTA2_GRID
                },
            }
        power[f"C1 n {n1} / C2 n {n2}"] = design
    return {
        "delta1": delta1,
        "delta1_band": [lo, hi],
        "manipulation_check": {"passed": manipulation, "rule": f"g >= {MANIPULATION_G}"},
        "c1_confirmatory": confirmatory,
        "rule": f"C1 stays confirmatory only if Delta1 = s g r >= {STATUS_DELTA1}; otherwise C2 alone at 0.05 "
        "(06 §5.2; the hardening pass decides first)",
        "power": power,
        "power_reading": "Holm [C1, C2] at alpha 0.05 (independent tests, an approximation; spine S10.4); c2_alone "
        "is C2 at 0.05 when C1 is demoted. p01 'measured' uses each contrast's own burn-in p01",
    }
