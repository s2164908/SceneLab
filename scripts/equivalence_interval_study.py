"""Which interval should C2's equivalence reading use (gap 7; HANDOFF §7's pre-merge review finding)?

06 §5.3's null reading "no organisational effect of 15 points or more" fires when a 90% interval of the paired DVC
difference lies inside +-0.15 (TOST at 0.05); 06 §6.2 computed its precision with Newcombe's method 10.  The review
found that Newcombe 10 nearly collapses under near-perfect concordance, so the reading can fire on almost all-concordant
data even at a true 15-point difference.  This script compares five intervals by exact enumeration of the paired-binary
model (no simulation, no model, no Unity):

* Newcombe's method 10 (``eval_v2.stats.newcombe``, the plan's);
* Tango's (1998) score interval for a paired difference (``eval_v2.stats.tango``, added beside Newcombe, unused);
* the exact conditional interval: Clopper-Pearson on the discordant pairs, scaled by the observed discordance m / n;
* Agresti and Min's (2005) Wald interval with 1/2 added to each cell;
* Newcombe's method 10 as published, with his correction to phi (``newcombe_published``).  ``stats.newcombe`` omits that
  correction; the Tango cross-check found it (``scripts/tango_crosscheck.py``).

For each n in {24, 32, 40, 48, 56}, total discordance D in {0.10, 0.20, 0.30} (split p10 = (D + Delta) / 2,
p01 = (D - Delta) / 2) and true Delta in {0, 0.10, 0.15}, plus the review's one-way case (p01 = 0, D = Delta), it gives the
probability that the 90% interval lies inside +-0.15: at Delta = 0.15 the false-equivalence rate (a valid TOST keeps it
at or below 0.05), at Delta = 0 the chance of attaining equivalence.  It also reports each interval's 90% coverage, and
the effect of requiring at least k discordant pairs.  Concordant pairs split half both-pass, half both-fail, as the
design history's ``equiv_newcombe`` did (``--both-share``).

    uv run --frozen python scripts/equivalence_interval_study.py --out artifacts/equivalence-interval-r1/results.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from functools import cache
from math import comb, sqrt
from pathlib import Path

from scenelab.eval_v2.stats import Paired, newcombe, tango, wilson

Z90 = 1.6448536269514722
MARGIN = 0.15
NS = (24, 32, 40, 48, 56)
DISCORDANCE = (0.10, 0.20, 0.30)
DELTAS = (0.0, 0.10, 0.15)
Interval = tuple[float, float]


def _binom_tail_ge(x: int, m: int, p: float) -> float:
    return sum(comb(m, k) * p**k * (1 - p) ** (m - k) for k in range(x, m + 1))


def clopper_pearson(x: int, m: int, alpha: float = 0.10) -> Interval:
    """The exact interval for a binomial proportion, x of m, by bisection on the tails."""
    if m == 0:
        return 0.0, 1.0

    def solve(f: Callable[[float], float]) -> float:
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = (lo + hi) / 2
            if f(mid) < 0:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    lower = 0.0 if x == 0 else solve(lambda p: _binom_tail_ge(x, m, p) - alpha / 2)
    upper = 1.0 if x == m else solve(lambda p: alpha / 2 - (1 - _binom_tail_ge(x + 1, m, p)))
    return lower, upper


def conditional_exact(b: int, c: int, n: int) -> Interval:
    """Clopper-Pearson on pi = p10 / (p10 + p01) given m = b + c, mapped to Delta = (m / n)(2 pi - 1)."""
    m = b + c
    lo, hi = clopper_pearson(b, m)
    return (m / n) * (2 * lo - 1), (m / n) * (2 * hi - 1)


def agresti_min(b: int, c: int, n: int, z: float = Z90) -> Interval:
    """Agresti and Min (2005): the Wald interval after adding 1/2 to every cell."""
    bs, cs, ns = b + 0.5, c + 0.5, n + 2
    est = (bs - cs) / ns
    se = sqrt(max(0.0, (bs + cs) - (bs - cs) ** 2 / ns)) / ns
    return est - z * se, est + z * se


def newcombe_published(p: Paired, z: float = Z90) -> Interval:
    """Newcombe's (1998) method 10 as published: ``stats.newcombe`` with his correction to phi, whose numerator
    AD - BC becomes max(AD - BC - N/2, 0) when AD > BC.  It reproduces the published values (ratesci's "MOVER-NW" and
    contingencytables' ``Newcombe_square_and_add_CI_paired_2x2``); ``stats.newcombe`` reproduces "MOVER-W", which
    omits the correction."""
    a, b, c, d = p.both, p.a_only, p.b_only, p.neither
    n = p.n
    if n == 0:
        return -1.0, 1.0
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson(a + b, n, z)
    l2, u2 = wilson(a + c, n, z)
    den = (a + b) * (c + d) * (a + c) * (b + d)
    num = a * d - b * c
    if num > 0:
        num = max(num - n / 2, 0.0)
    phi = 0.0 if den == 0 else num / sqrt(den)
    delta = p1 - p2
    lo = delta - sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    hi = delta + sqrt(max(0.0, (p2 - l2) ** 2 - 2 * phi * (p2 - l2) * (u1 - p1) + (u1 - p1) ** 2))
    return lo, hi


@cache
def _by_discordant(name: str, b: int, c: int, n: int) -> Interval:
    if name == "tango":  # eval_v2.stats.tango, the function the analysis would use
        return tango(Paired(0, b, c, n - b - c), Z90)
    return {"conditional_exact": conditional_exact, "agresti_min": agresti_min}[name](b, c, n)


def interval(name: str, a: int, b: int, c: int, d: int) -> Interval:
    if name == "newcombe10":
        return newcombe(Paired(a, b, c, d), Z90)
    if name == "newcombe10_published":
        return newcombe_published(Paired(a, b, c, d), Z90)
    return _by_discordant(name, b, c, a + b + c + d)


NAMES = ("newcombe10", "tango", "conditional_exact", "agresti_min", "newcombe10_published")


def scenario(
    n: int, p10: float, p01: float, both_share: float, min_discordant: tuple[int, ...]
) -> dict:
    """Exact probabilities over the multinomial (both, a only, b only, neither)."""
    pc = 1 - p10 - p01
    pa, pd = pc * both_share, pc * (1 - both_share)
    delta = p10 - p01
    inside = {k: 0.0 for k in NAMES}
    covered = {k: 0.0 for k in NAMES}
    gated = {(name, k): 0.0 for name in NAMES for k in min_discordant}
    for b in range(n + 1):
        for c in range(n - b + 1):
            pbc = comb(n, b) * comb(n - b, c) * p10**b * p01**c
            if pbc < 1e-15:
                continue
            rest = n - b - c
            for a in range(rest + 1):
                pr = pbc * comb(rest, a) * pa**a * pd ** (rest - a)
                if pr < 1e-15:
                    continue
                for name in NAMES:
                    lo, hi = interval(name, a, b, c, rest - a)
                    equivalent = lo > -MARGIN and hi < MARGIN
                    if equivalent:
                        inside[name] += pr
                        for k in min_discordant:
                            if b + c >= k:
                                gated[(name, k)] += pr
                    if lo <= delta <= hi:
                        covered[name] += pr
    return {
        "n": n,
        "p10": p10,
        "p01": p01,
        "delta": round(delta, 4),
        "discordance": round(p10 + p01, 4),
        "equivalence": {k: round(v, 4) for k, v in inside.items()},
        "coverage90": {k: round(v, 4) for k, v in covered.items()},
        "equivalence_with_min_discordant": {
            f"{name} k>={k}": round(v, 4) for (name, k), v in gated.items()
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--both-share", type=float, default=0.5, help="concordant pairs that both pass"
    )
    parser.add_argument("--min-discordant", type=int, nargs="*", default=[2, 4, 6])
    args = parser.parse_args(argv)
    rows = []
    for n in NS:
        for delta in DELTAS:
            for disc in DISCORDANCE:
                if delta > disc:
                    continue  # p01 would be negative: not a distribution
                rows.append(
                    scenario(
                        n,
                        (disc + delta) / 2,
                        (disc - delta) / 2,
                        args.both_share,
                        tuple(args.min_discordant),
                    )
                )
            if (
                delta > 0 and delta not in DISCORDANCE
            ):  # the review's case: no discordance the other way
                rows.append(scenario(n, delta, 0.0, args.both_share, tuple(args.min_discordant)))
    out = {
        "margin": MARGIN,
        "level": "90% two-sided (TOST at 0.05)",
        "both_share": args.both_share,
        "intervals": list(NAMES),
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
