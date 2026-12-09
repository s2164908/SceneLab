"""Agreement statistics for stage 3's rater sessions (06 sections 9 and 12; agent-rated under DEC-31).

Rater session 1 keeps a hard dynamic gate in DVC only if rater recall of its violations is at least
0.8 and metric-rater Cohen's kappa at least 0.6, with recall on the RA + RB consensus and RC breaking
ties (06 section 9.2).  The vision-critic calibration uses Krippendorff's alpha per rubric axis (0.80
reliable, 0.667 to 0.80 tentative).  Session 2 fits Bradley-Terry strengths with order-inconsistent
judgements entered as ties and tests a cell's strength difference by permuting cell labels within
pairs.  FM/MAST double-coding reports Cohen's kappa.  Every function is pure, so every reported value
can be recomputed from the filed forms.

Design judgment where the plan is silent: ``unsure`` counts as not marked, so it never raises recall;
a gate with fewer than five violating clips is "acceptance not tested", never demoted (05 section 10.4).
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

RECALL_MIN = 0.8
KAPPA_MIN = 0.6
MIN_VIOLATING = 5
ALPHA_RELIABLE = 0.80
ALPHA_TENTATIVE = 0.667

Answer = Literal["yes", "no", "unsure"]


def wilson_interval(successes: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """The Wilson score interval for a proportion (95% by default)."""
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError("need 0 <= successes <= n and n > 0")
    p = successes / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def cohen_kappa(first: Sequence[Hashable], second: Sequence[Hashable]) -> float | None:
    """Cohen's kappa for two nominal codings of the same items; None when chance agreement is 1."""
    if len(first) != len(second) or not first:
        raise ValueError("two non-empty codings of the same items are needed")
    n = len(first)
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / n
    left, right = Counter(first), Counter(second)
    expected = sum(left[label] * right[label] for label in left) / (n * n)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def consensus(ra: Answer, rb: Answer, rc: Answer | None = None) -> bool:
    """Whether the raters marked the event: RA and RB when they agree, otherwise RC decides.

    ``unsure`` counts as not marked.  Without RC, a split counts as not marked.
    """
    a, b = ra == "yes", rb == "yes"
    if a == b:
        return a
    return rc == "yes"


@dataclass(frozen=True)
class GateAcceptance:
    """The per-gate acceptance test of rater session 1."""

    gate: str
    violating: int
    detected: int
    recall: float | None
    recall_ci: tuple[float, float] | None
    kappa: float | None
    status: Literal["kept", "demoted", "acceptance not tested"]


def gate_acceptance(
    gate: str, metric: Mapping[str, bool], raters: Mapping[str, bool]
) -> GateAcceptance:
    """Recall of the metric's violations by the rater consensus, and metric-rater kappa over all clips.

    ``metric`` and ``raters`` map the same clip ids to "violates this gate" by the code and by the
    consensus.  A gate stays hard only with recall >= 0.8 and kappa >= 0.6; with fewer than five
    violating clips it is kept and flagged, never demoted.
    """
    if set(metric) != set(raters) or not metric:
        raise ValueError("metric and rater flags must cover the same, non-empty clip set")
    clips = sorted(metric)
    violating = [clip for clip in clips if metric[clip]]
    detected = sum(raters[clip] for clip in violating)
    kappa = cohen_kappa([metric[c] for c in clips], [raters[c] for c in clips])
    recall = detected / len(violating) if violating else None
    ci = wilson_interval(detected, len(violating)) if violating else None
    status: Literal["kept", "demoted", "acceptance not tested"]
    if len(violating) < MIN_VIOLATING:
        status = "acceptance not tested"
    elif recall is not None and recall >= RECALL_MIN and kappa is not None and kappa >= KAPPA_MIN:
        status = "kept"
    else:
        status = "demoted"
    return GateAcceptance(gate, len(violating), detected, recall, ci, kappa, status)


Level = Literal["nominal", "ordinal", "interval"]


def krippendorff_alpha(
    data: Sequence[Sequence[float | None]], level: Level = "ordinal"
) -> float | None:
    """Krippendorff's alpha for a raters x units matrix with missing values as None.

    Units with fewer than two values are not pairable and are dropped.  None when no disagreement is
    possible (a single value across every pairable unit).
    """
    if not data:
        raise ValueError("no ratings")
    units = len(data[0])
    if any(len(row) != units for row in data):
        raise ValueError("every rater row must cover the same units")
    columns = [[row[u] for row in data if row[u] is not None] for u in range(units)]
    pairable = [[float(v) for v in col if v is not None] for col in columns if len(col) >= 2]
    values = sorted({v for col in pairable for v in col})
    if len(values) < 2:
        return None
    index = {v: i for i, v in enumerate(values)}
    size = len(values)
    coincidence = [[0.0] * size for _ in range(size)]
    for col in pairable:
        m = len(col)
        for i, a in enumerate(col):
            for j, b in enumerate(col):
                if i != j:
                    coincidence[index[a]][index[b]] += 1 / (m - 1)
    marginal = [sum(row) for row in coincidence]
    total = sum(marginal)

    def delta(c: int, k: int) -> float:
        if level == "nominal":
            return 0.0 if c == k else 1.0
        if level == "interval":
            return (values[c] - values[k]) ** 2
        low, high = min(c, k), max(c, k)
        between = sum(marginal[g] for g in range(low, high + 1))
        return (between - (marginal[c] + marginal[k]) / 2) ** 2

    observed = (
        sum(coincidence[c][k] * delta(c, k) for c in range(size) for k in range(size)) / total
    )
    expected = sum(
        marginal[c] * marginal[k] * delta(c, k) for c in range(size) for k in range(size)
    ) / (total * (total - 1))
    if expected == 0:
        return None
    return 1 - observed / expected


def alpha_band(alpha: float | None) -> str:
    """The plan's reading of an alpha: reliable, tentative or unreliable."""
    if alpha is None:
        return "undefined"
    if alpha >= ALPHA_RELIABLE:
        return "reliable"
    if alpha >= ALPHA_TENTATIVE:
        return "tentative"
    return "unreliable"


@dataclass(frozen=True)
class Judgement:
    """One paired judgement: ``winner`` beat ``loser``, or they tied (order-inconsistent)."""

    first: str
    second: str
    winner: str | None  # None is a tie


def bradley_terry(
    judgements: Sequence[Judgement], *, iterations: int = 2000, tolerance: float = 1e-10
) -> dict[str, float]:
    """Bradley-Terry log-strengths (mean zero) by Hunter's MM algorithm; a tie is half a win each."""
    items = sorted({j.first for j in judgements} | {j.second for j in judgements})
    if len(items) < 2:
        raise ValueError("need at least two compared items")
    wins: defaultdict[str, float] = defaultdict(float)
    games: Counter[tuple[str, str]] = Counter()
    for j in judgements:
        if j.winner is None:
            wins[j.first] += 0.5
            wins[j.second] += 0.5
        elif j.winner in (j.first, j.second):
            wins[j.winner] += 1
        else:
            raise ValueError(f"winner {j.winner!r} is not one of the pair")
        key = (j.first, j.second) if j.first < j.second else (j.second, j.first)
        games[key] += 1
    strength = dict.fromkeys(items, 1.0)
    for _ in range(iterations):
        updated: dict[str, float] = {}
        for item in items:
            denominator = 0.0
            for (a, b), count in games.items():
                if item in (a, b):
                    other = b if item == a else a
                    denominator += count / (strength[item] + strength[other])
            updated[item] = max(wins[item], 1e-9) / denominator if denominator else strength[item]
        scale = math.exp(sum(math.log(v) for v in updated.values()) / len(updated))
        updated = {k: v / scale for k, v in updated.items()}
        change = max(abs(math.log(updated[k]) - math.log(strength[k])) for k in items)
        strength = updated
        if change < tolerance:
            break
    return {k: math.log(v) for k, v in strength.items()}


@dataclass(frozen=True)
class CellPair:
    """One rated pair of scenes from two cells: which scene, in which cell, won (None for a tie)."""

    scene_a: str
    cell_a: str
    scene_b: str
    cell_b: str
    winner: str | None


def _cell_strength_difference(pairs: Sequence[CellPair], treated: str, control: str) -> float:
    judgements = [
        Judgement(
            first=p.cell_a,
            second=p.cell_b,
            winner=None if p.winner is None else (p.cell_a if p.winner == p.scene_a else p.cell_b),
        )
        for p in pairs
    ]
    strengths = bradley_terry(judgements)
    return strengths[treated] - strengths[control]


def cell_permutation_test(
    pairs: Sequence[CellPair],
    treated: str,
    control: str,
    *,
    permutations: int = 10_000,
    seed: int = 20261004,
) -> tuple[float, float]:
    """The observed BTL strength difference of ``treated`` over ``control`` and its two-sided p.

    Cell labels are swapped within each pair at random, the model is refitted and the share of
    permuted differences at least as large in magnitude as the observed one is the p value
    (descriptive, 06 section 9.4), with the usual +1 correction.
    """
    for p in pairs:
        if {p.cell_a, p.cell_b} != {treated, control}:
            raise ValueError("every pair must compare the treated and the control cell")
    observed = _cell_strength_difference(pairs, treated, control)
    rng = random.Random(seed)
    extreme = 0
    for _ in range(permutations):
        shuffled = [
            CellPair(p.scene_a, p.cell_b, p.scene_b, p.cell_a, p.winner)
            if rng.random() < 0.5
            else p
            for p in pairs
        ]
        if abs(_cell_strength_difference(shuffled, treated, control)) >= abs(observed) - 1e-12:
            extreme += 1
    return observed, (extreme + 1) / (permutations + 1)
