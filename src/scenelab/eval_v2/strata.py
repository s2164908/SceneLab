"""Strata by size, and continuous metrics on paired blocks (06 §6.1, §6.3; the review's N2 and N3; S3-B20).

**Strata** (06 §6.3: "family x track x robot and lintability class, with sign-consistency checks; methods by stratum
size as in §6.1; strata of ≤ 4 blocks are descriptive only").  06 §6.1's methods by stratum size:

* **8 blocks or more:** the paired difference with a whole-block bootstrap percentile 90% interval (10,000 replicates,
  ``stats.bootstrap_delta``), labelled exploratory, and the sign count;
* **5 to 7 blocks:** k/n per cell and the sign count only;
* **4 or fewer:** descriptive only: k/n per cell and each block's pair of outcomes.

The strata are C1's (MA vs MA-static) by family x robot on Track G, and C2's (MA vs S*-struct) by family x track x
robot and, on Track R, by lintability class.  A block's family is its runs' stored specs' (``analyze.block_families``);
its robot is the Jackal if a stored spec places a Jackal prefab, else the humanoid, as H-K's strata read it.  The
sign-consistency check compares each stratum's difference with the pooled one: same sign, opposite, or zero.

**Continuous metrics** (06 §6.1: "Continuous metrics (cost, margins, ``t_first``): Cliff's δ; Wilcoxon signed-rank on
block-paired differences, descriptive"): for every cell against MA, over the blocks both ran, per metric:

* **tokens:** input plus output tokens from the run's call log;
* **worker-minutes:** the run's worker-seconds / 60, as Table 1 reads them;
* **US$:** the run's priced spend;
* **margin:** the selected candidate's mean normalised soft margin over its three DVC replays, read from the full
  report (every cell's replays are verified alike, so the margin is comparable across cells; the in-loop ``Q_det``
  is not, since each cell sees its own gates);
* **t_first:** the selected candidate's earliest dynamic violation on its DVC replays, over the blocks where both runs
  have one.

Each gives the median paired difference MA - cell, Cliff's δ between the two cells' values (``stats.cliffs_delta``) and
the exact Wilcoxon signed-rank test on the paired differences (``stats.wilcoxon_signed_rank``: zeros dropped, ties at
midranks, exact over the sign flips), all descriptive.  Deterministic; no model.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from typing import Any, Final

from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.eval_v2.confirmatory import BlockOutcomes
from scenelab.eval_v2.secondary import first_violation
from scenelab.eval_v2.stats import bootstrap_delta, cliffs_delta, paired, wilcoxon_signed_rank
from scenelab.runs_v2.record import RunRecordV2
from scenelab.runs_v2.visibility import q_det, visible_report

BOOTSTRAP_MIN: Final = 8
SIGN_COUNT_MIN: Final = 5
DESCRIPTIVE: Final = "descriptive (06 §6.1: no test, no reading)"
FULL_VIEW_CELL: Final = "MA"  # a cell whose view of a report is "full": the margin reads every gate


def stratum(a: Mapping[str, int], b: Mapping[str, int]) -> dict[str, Any]:
    """One stratum of a paired contrast by 06 §6.1's size rule, over the blocks both cells hold."""
    blocks = sorted(a.keys() & b.keys())
    pair = paired({k: a[k] for k in blocks}, {k: b[k] for k in blocks})
    n = pair.n
    out: dict[str, Any] = {
        "n": n,
        "k_a": pair.both + pair.a_only,
        "k_b": pair.both + pair.b_only,
    }
    if n >= BOOTSTRAP_MIN:
        lo, hi = bootstrap_delta({k: a[k] for k in blocks}, {k: b[k] for k in blocks})
        return out | {
            "method": "whole-block bootstrap, 10,000 replicates, percentile 90% interval (exploratory)",
            "delta": pair.delta,
            "ci90_bootstrap": [lo, hi],
            "sign": f"{pair.a_only}:{pair.b_only}",
        }
    if n >= SIGN_COUNT_MIN:
        return out | {
            "method": "k/n per cell and the sign count",
            "sign": f"{pair.a_only}:{pair.b_only}",
        }
    return out | {"method": "descriptive", "blocks": {k: [a[k], b[k]] for k in blocks}}


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def _consistency(stratum_delta: float, pooled: float) -> str:
    s, p = _sign(stratum_delta), _sign(pooled)
    return "zero" if s == 0 else ("same" if s == p else "opposite")


def block_robot(records: Sequence[RunRecordV2]) -> dict[str, str]:
    """Each block's robot from its runs' stored specs: ``jackal`` if one places a Jackal prefab, else ``humanoid``;
    ``unknown`` for a block whose runs stored no spec."""
    seen: dict[str, set[str]] = {}
    for r in records:
        mine = seen.setdefault(r.task_id, set())
        for doc in r.specs.values():
            prefabs = [str(x.get("prefab_id", "")) for x in (doc.get("robots") or {}).values()]
            mine.add("jackal" if any(p.startswith("jackal") for p in prefabs) else "humanoid")
    out: dict[str, str] = {}
    for block, robots in seen.items():
        if len(robots) > 1:
            raise ValueError(f"block {block} has runs with different robots: {sorted(robots)}")
        out[block] = next(iter(robots), "unknown")
    return out


def _by_key(
    outcomes: BlockOutcomes, comparator: str, blocks: Sequence[str], key: Callable[[str], str]
) -> dict[str, Any]:
    ma, other = outcomes.dvc.get("MA", {}), outcomes.dvc.get(comparator, {})
    # The analysis reaches here only after C1 and C2 refused a block without both runs; a dry run on a partial campaign
    # may not, so a block without both is left out of the strata (and counted) rather than read.
    blocks = [b for b in blocks if b in ma and b in other]
    pooled = paired({b: ma[b] for b in blocks}, {b: other[b] for b in blocks}).delta
    groups: dict[str, list[str]] = {}
    for b in blocks:
        groups.setdefault(key(b), []).append(b)
    out: dict[str, Any] = {}
    for name, mine in sorted(groups.items()):
        row = stratum({b: ma[b] for b in mine}, {b: other[b] for b in mine})
        delta = paired({b: ma[b] for b in mine}, {b: other[b] for b in mine}).delta
        out[name] = row | {"delta": delta, "sign_vs_pooled": _consistency(delta, pooled)}
    return out


def strata(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    family: Mapping[str, str],
    *,
    h_t: BlockOutcomes | None = None,
) -> dict[str, Any]:
    """C1's strata (family x robot, Track G), C2's (family x track x robot; lintability class on Track R), and H-T's by
    lintability class (06 §5.3: "H-T read by lintability class"), on ``h_t`` (Track R repair) when given."""
    robot = block_robot(records)
    g, every, r = outcomes.blocks("G"), outcomes.blocks(), outcomes.blocks("R")
    h_t_outcomes = h_t or outcomes
    h_t_blocks = [b for b in r if b in h_t_outcomes.dvc.get("MA-verdict", {})]

    def cell_key(b: str) -> str:
        return f"{family.get(b, 'unknown')}/{outcomes.track[b]}/{robot.get(b, 'unknown')}"

    return {
        "c1_family_robot": _by_key(outcomes, "MA-static", g, cell_key),
        "c2_family_track_robot": _by_key(outcomes, "S*-struct", every, cell_key),
        "c2_track_r_lintability": _by_key(
            outcomes, "S*-struct", r, lambda b: outcomes.lint_class.get(b, "unlabelled")
        ),
        "h_t_lintability": _by_key(
            h_t_outcomes,
            "MA-verdict",
            h_t_blocks,
            lambda b: outcomes.lint_class.get(b, "unlabelled"),
        ),
        "rule": "06 §6.1: 8 or more blocks, whole-block bootstrap 90% (exploratory); 5 to 7, k/n per cell and the sign "
        "count; 4 or fewer, descriptive.  sign_vs_pooled compares each stratum's difference with the pooled one",
        "confound": "indoor EMERGENT mixes robots; outdoor EMERGENT is 3 of 4 Jackal (06 §6.3)",
    }


# --- continuous metrics on paired blocks --------------------------------------------------------------------------
def _tokens(r: RunRecordV2) -> float:
    return float(
        sum(
            v
            for call in r.calls
            for key in ("input_tokens", "output_tokens")
            if isinstance(v := call.get(key), int)
        )
    )


def _margin(r: RunRecordV2) -> float | None:
    reports = [r.replays.get(str(s)) for s in DVC_SEEDS]
    if r.selected_id is None or any(x is None for x in reports):
        return None
    return statistics.fmean(
        q_det(visible_report(x, FULL_VIEW_CELL))[1] for x in reports if x is not None
    )


def _t_first(r: RunRecordV2) -> float | None:
    reports = [r.replays.get(str(s)) for s in DVC_SEEDS]
    if r.selected_id is None or any(x is None for x in reports):
        return None
    times = [t for x in reports if x is not None and (t := first_violation(x)) is not None]
    return min(times) if times else None


METRICS: Final[dict[str, Callable[[RunRecordV2], float | None]]] = {
    "tokens": _tokens,
    "worker_minutes": lambda r: r.budget.worker_seconds / 60.0,
    "usd": lambda r: float(Decimal(r.budget.usd)),
    "margin": _margin,
    "t_first_s": _t_first,
}


def continuous(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Every cell against MA on each continuous metric, over the blocks where both runs have a value."""
    runs = {(r.cell, r.task_id): r for r in records}
    ma_blocks = sorted(b for c, b in runs if c == "MA")
    if not ma_blocks:
        return {"not_run": "no MA run to pair another cell with"}
    out: dict[str, Any] = {}
    for cell in sorted({c for c, _ in runs} - {"MA"}):
        per_metric: dict[str, Any] = {}
        for name, metric in METRICS.items():
            pairs = [
                (x, y)
                for b in ma_blocks
                if (cell, b) in runs
                and (x := metric(runs[("MA", b)])) is not None
                and (y := metric(runs[(cell, b)])) is not None
            ]
            if not pairs:
                per_metric[name] = {"n": 0}
                continue
            diffs = [x - y for x, y in pairs]
            test = wilcoxon_signed_rank(diffs)
            per_metric[name] = {
                "n": len(pairs),
                "median_ma_minus_cell": statistics.median(diffs),
                "cliffs_delta": cliffs_delta([x for x, _ in pairs], [y for _, y in pairs]),
                "wilcoxon": test,
            }
        out[cell] = per_metric
    if not out:
        return {"not_run": "no other cell ran a block MA ran"}
    return {
        "ma_vs_cell": out,
        "reading": DESCRIPTIVE,
        "metrics": "tokens in + out; in-loop worker-minutes; US$; the selected candidate's mean normalised soft "
        "margin on its DVC replays (full report); its earliest dynamic violation on them (blocks where both have one)",
    }
