"""Statistics for small n (06 §5 and §6; backlog item S3-B20, the core of ``analyze_stage3()``).

The unit is the task block: each run gives one binary DVC per cell, and comparisons use paired block
outcomes, never runs or seeds as samples.  Confirmatory tests are the exact two-sided sign test on
discordant blocks (= exact McNemar) under Holm's step-down procedure; effects are paired risk
differences with Newcombe's square-and-add interval as the plan computes it (``newcombe``, an alias of
``newcombe_uncorrected_phi``: the phi coefficient without Newcombe's correction); single proportions get
Wilson intervals.  ``newcombe10`` is Newcombe's method 10 as published and ``tango`` Tango's score
interval; which one the analysis uses is operator bundle item 13 (E1 to E3), so nothing uses them yet.

The functions reproduce the plan's own arithmetic (spine v2 S10.4, ``power_v2.py``) so the numbers
published in 06 §6 regenerate from this module: the detectable splits, the Holm power table and the
expected Newcombe half-widths.  Pure Python, deterministic (seeded where it samples), no model.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import comb, sqrt
from typing import Final

Z95: Final = 1.959963984540054
Z90: Final = 1.6448536269514722


# --- paired counts -------------------------------------------------------------------------------
@dataclass(frozen=True)
class Paired:
    """Block outcomes of a cell (``a``, the treatment) and its comparator (``b``)."""

    both: int  # a = 1, b = 1
    a_only: int  # a = 1, b = 0 (favours a)
    b_only: int  # a = 0, b = 1
    neither: int

    @property
    def n(self) -> int:
        return self.both + self.a_only + self.b_only + self.neither

    @property
    def delta(self) -> float:
        """The paired risk difference, P(a) - P(b)."""
        return (self.a_only - self.b_only) / self.n if self.n else 0.0


def paired(a: Mapping[str, int], b: Mapping[str, int]) -> Paired:
    """Pair two cells' DVC (0/1) by block id; only blocks present in both count."""
    blocks = sorted(a.keys() & b.keys())
    counts = {(1, 1): 0, (1, 0): 0, (0, 1): 0, (0, 0): 0}
    for k in blocks:
        x, y = a[k], b[k]
        if x not in (0, 1) or y not in (0, 1):  # checked before any int(): 0.9 must not become 0
            raise ValueError(f"block {k}: DVC must be 0 or 1")
        counts[(int(x), int(y))] += 1
    return Paired(counts[(1, 1)], counts[(1, 0)], counts[(0, 1)], counts[(0, 0)])


# --- tests ----------------------------------------------------------------------------------------
def sign_p(favoured: int, unfavoured: int) -> float:
    """Exact two-sided sign test on discordant blocks (= exact McNemar)."""
    n = favoured + unfavoured
    if n == 0:
        return 1.0
    k = min(favoured, unfavoured)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def holm(pvalues: Mapping[str, float], alpha: float = 0.05) -> dict[str, bool]:
    """Holm's step-down procedure: the smallest p against alpha / m, the next against
    alpha / (m - 1), ...; stop at the first that fails."""
    order = sorted(pvalues, key=lambda k: (pvalues[k], k))
    m = len(order)
    out = dict.fromkeys(order, False)
    for i, name in enumerate(order):
        if pvalues[name] < alpha / (m - i):
            out[name] = True
        else:
            break
    return out


def detectable_split(unfavoured: int, alpha: float) -> int:
    """The fewest favoured discordant blocks that reject against ``unfavoured`` ones."""
    return next(a for a in range(unfavoured + 1, 10_000) if sign_p(a, unfavoured) < alpha)


# --- intervals -----------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def _square_and_add(p: Paired, z: float, *, corrected: bool) -> tuple[float, float]:
    a, b, c, d = p.both, p.a_only, p.b_only, p.neither
    n = p.n
    if n == 0:
        return -1.0, 1.0
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n, z)
    l2, u2 = wilson(a + c, n, z)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    num: float = a * d - b * c
    if corrected and num > 0:
        num = max(num - n / 2, 0.0)
    phi = 0.0 if den == 0 else num / sqrt(den)
    delta = p1 - p2
    lo = delta - sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    hi = delta + sqrt(max(0.0, (p2 - l2) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1) + (u1 - p1) ** 2))
    return lo, hi


def newcombe_uncorrected_phi(p: Paired, z: float = Z95) -> tuple[float, float]:
    """Newcombe's square-and-add interval for a paired risk difference from the two marginal Wilson
    intervals and the phi coefficient, uncorrected, as the plan's arithmetic computes it: it reproduces
    06 §6.2's tables (and the ratesci vignette's "MOVER-W" row), not Newcombe's method 10 as published
    (``newcombe10``; the Tango cross-check, gap 7's E3)."""
    return _square_and_add(p, z, corrected=False)


# The interval every output uses until operator bundle item 13 is decided (E1 to E3): the plan's.
newcombe = newcombe_uncorrected_phi


def newcombe10(p: Paired, z: float = Z95) -> tuple[float, float]:
    """Newcombe's (1998) method 10 as published: phi's numerator AD - BC becomes max(AD - BC - N/2, 0)
    when AD > BC.  It reproduces Fagerland, Lydersen and Laake's (2014) values (ratesci's "MOVER-NW";
    contingencytables' square-and-add).  Unused until item 13 is decided."""
    return _square_and_add(p, z, corrected=True)


def tango(p: Paired, z: float = Z95) -> tuple[float, float]:
    """Tango's (1998) score interval for a paired risk difference: every theta whose score statistic, with
    the restricted MLE of p(b only), stays within z.  It depends on the discordant counts and n only, and it
    does not collapse when every block is concordant.  Proposed for 06 §5.3's equivalence reading (gap 7,
    ``docs/stage3/equivalence_interval_proposal.md``); unused until the operator decides at Prereg-1."""
    n, b, c = p.n, p.a_only, p.b_only
    if n == 0:
        return -1.0, 1.0

    def score(theta: float) -> float:
        qa, qb, qc = 2 * n, -b - c + (2 * n - b + c) * theta, -c * theta * (1 - theta)
        q21 = (sqrt(max(0.0, qb * qb - 4 * qa * qc)) - qb) / (2 * qa)
        var = n * (2 * q21 + theta * (1 - theta))
        if var <= 0:
            return 0.0 if b - c == n * theta else math.copysign(math.inf, b - c - n * theta)
        return (b - c - n * theta) / sqrt(var)

    def root(lo: float, hi: float, target: float) -> float:
        for _ in range(80):  # the score decreases in theta
            mid = (lo + hi) / 2
            if score(mid) > target:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    est, eps = (b - c) / n, 1e-12
    lower = -1.0 if score(-1 + eps) <= z else root(-1 + eps, est, z)
    upper = 1.0 if score(1 - eps) >= -z else root(est, 1 - eps, -z)
    return lower, upper


def bayes_p_positive(p: Paired, draws: int = 10_000, seed: int = 20261004) -> float:
    """P(delta > 0) under a Dirichlet(1, 1, 1, 1) posterior over the four paired outcomes (06 §6.1),
    from seeded draws."""
    rng = random.Random(seed)
    alpha = (p.both + 1, p.a_only + 1, p.b_only + 1, p.neither + 1)
    wins = 0
    for _ in range(draws):
        g = [rng.gammavariate(x, 1.0) for x in alpha]
        if g[1] > g[2]:
            wins += 1
    return wins / draws


def bootstrap_delta(
    a: Mapping[str, int],
    b: Mapping[str, int],
    *,
    replicates: int = 10_000,
    level: float = 0.90,
    seed: int = 20261004,
) -> tuple[float, float]:
    """Percentile interval of the paired delta, resampling whole blocks (strata of 8 or more)."""
    blocks = sorted(a.keys() & b.keys())
    if not blocks:
        raise ValueError("no block is present in both cells: there is no delta to resample")
    rng = random.Random(seed)
    diffs = [int(a[k]) - int(b[k]) for k in blocks]
    stats = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(replicates))
    # round() first: (1 - 0.95) / 2 * 10_000 is 250.00000000000023, and an index must not depend on
    # floating-point noise.
    lo_i = math.floor(round((1 - level) / 2 * replicates, 9))
    hi_i = min(replicates - 1, math.ceil(round((1 + level) / 2 * replicates, 9)) - 1)
    return stats[lo_i], stats[hi_i]


def cliffs_delta(x: Sequence[float], y: Sequence[float]) -> float:
    if not x or not y:
        raise ValueError("Cliff's delta needs two non-empty samples")
    gt = sum(1 for a in x for b in y if a > b)
    lt = sum(1 for a in x for b in y if a < b)
    return (gt - lt) / (len(x) * len(y))


def wilcoxon_signed_rank(diffs: Sequence[float]) -> dict[str, float | int]:
    """Exact two-sided Wilcoxon signed-rank test on paired differences (06 §6.1, descriptive): zeros dropped
    (Wilcoxon's rule), tied absolute values at their midranks, and the null distribution of W+ enumerated exactly over
    every sign flip of those ranks (doubled to integers), so ties keep an exact p-value.  ``p_value`` is
    P(|W+ - E W+| >= |observed - E W+|)."""
    nonzero = [d for d in diffs if d != 0]
    n = len(nonzero)
    if n == 0:
        return {"n": 0, "zeros": len(diffs), "w_plus": 0.0, "p_value": 1.0}
    order = sorted(range(n), key=lambda i: abs(nonzero[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(nonzero[order[j + 1]]) == abs(nonzero[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    doubled = [round(2 * r) for r in ranks]
    total = sum(doubled)
    counts = [0] * (total + 1)  # sign-flip assignments by their doubled W+
    counts[0] = 1
    for d in doubled:
        for t in range(total, d - 1, -1):
            counts[t] += counts[t - d]
    observed = sum(d for d, x in zip(doubled, nonzero, strict=True) if x > 0)
    centre = total / 2
    extreme = sum(c for t, c in enumerate(counts) if abs(t - centre) >= abs(observed - centre))
    return {
        "n": n,
        "zeros": len(diffs) - n,
        "w_plus": observed / 2,
        "p_value": min(1.0, extreme / 2**n),
    }


def cohens_kappa(r1: Sequence[object], r2: Sequence[object]) -> float:
    if len(r1) != len(r2) or not r1:
        raise ValueError("two equal, non-empty rating lists")
    n = len(r1)
    cats = sorted(set(r1) | set(r2), key=repr)
    po = sum(1 for a, b in zip(r1, r2, strict=True) if a == b) / n
    pe = sum((sum(1 for a in r1 if a == c) / n) * (sum(1 for b in r2 if b == c) / n) for c in cats)
    # Undefined, not perfect, when both raters used one and the same single category (pe == 1).
    return math.nan if pe == 1 else (po - pe) / (1 - pe)


# --- power (Prereg-1 projections) ------------------------------------------------------------------
def _pdist(n: int, delta: float, p01: float) -> dict[float, float]:
    p10 = delta + p01
    p00 = 1 - p10 - p01
    out: dict[float, float] = {}
    for a in range(n + 1):
        for b in range(n - a + 1):
            pr = comb(n, a) * comb(n - a, b) * p10**a * p01**b * p00 ** (n - a - b)
            pv = sign_p(a, b) if a > b else 1.0
            out[pv] = out.get(pv, 0.0) + pr
    return out


def power_single(n: int, delta: float, p01: float, alpha: float) -> float:
    return sum(pr for pv, pr in _pdist(n, delta, p01).items() if pv < alpha)


def power_holm(
    n1: int, d1: float, n2: int, d2: float, p01: float, *, p01_c2: float | None = None
) -> tuple[float, float]:
    """Exact Holm power of C1 and C2 at alpha 0.05, treating them as independent (they share MA's
    Track G runs, so this approximates; spine v2 S10.4).  ``p01_c2`` gives C2 its own p01 (burn-in
    measures one per contrast); by default both tests share ``p01``."""
    t1, t2 = _pdist(n1, d1, p01), _pdist(n2, d2, p01 if p01_c2 is None else p01_c2)

    def r1(a: float) -> float:
        return sum(pr for pv, pr in t1.items() if pv < a)

    def r2(a: float) -> float:
        return sum(pr for pv, pr in t2.items() if pv < a)

    a1, a2 = r1(0.025), r2(0.025)
    m1, m2 = r1(0.05) - a1, r2(0.05) - a2
    return a1 + m1 * a2, a2 + m2 * a1
