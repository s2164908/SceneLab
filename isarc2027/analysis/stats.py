"""Statistics used by the analysis: Wilson CI, exact McNemar, Cohen's kappa, Krippendorff's alpha.

``wilson_interval``, ``cohen_kappa``, ``Level`` and ``krippendorff_alpha`` are ported verbatim from
``s2164908/SceneLab_Prototype`` ``src/scenelab/eval/rater_stats.py`` at commit
``bf0fa6abe8cbb672ee126a91a0fc848fefe436ab`` (origin/main; the file was last changed in
``35290a235747a13a6ae6e885e873f3ca1aa30ecd``).  ``exact_mcnemar`` is new.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Hashable, Sequence
from typing import Literal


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


def exact_mcnemar(b: int, c: int) -> float:
    """Two-sided exact McNemar test: exact binomial test (p = 0.5) on the b + c discordant pairs."""
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2**n)


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact test on the 2x2 table [[a, b], [c, d]]: with the margins fixed, the
    hypergeometric probability of every table no more probable than the observed one, summed.
    Compared as exact integers (each probability is comb(row 1, x) * comb(row 2, col 1 - x) over
    comb(n, col 1)), so ties need no tolerance."""
    if min(a, b, c, d) < 0:
        raise ValueError("cell counts must be non-negative")
    row_1, row_2, col_1 = a + b, c + d, a + c
    weights = [math.comb(row_1, x) * math.comb(row_2, col_1 - x) for x in range(min(row_1, col_1) + 1)]
    observed = weights[a]
    return min(1.0, sum(w for w in weights if w <= observed) / math.comb(row_1 + row_2, col_1))


def pabak(observed_agreement: float) -> float:
    """Prevalence- and bias-adjusted kappa for two categories: 2 * observed agreement - 1."""
    if not 0 <= observed_agreement <= 1:
        raise ValueError("observed agreement must lie in [0, 1]")
    return 2 * observed_agreement - 1
