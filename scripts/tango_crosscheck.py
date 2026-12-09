"""An independent implementation of Tango's (1998) score interval, to cross-check ``eval_v2.stats.tango`` (gap 7).

It shares no code with ``stats.tango``.  The restricted maximum-likelihood estimate of p01 under p10 - p01 = theta is
found numerically, by bisection on the derivative of the multinomial log-likelihood
``x10 log(p01 + theta) + x01 log(p01) + (n - x10 - x01) log(1 - 2 p01 - theta)``, not from the closed-form root of the
quadratic ``stats.tango`` uses.  The variance of x10 - x01 under that estimate is written from its definition,
``n (p10 + p01 - theta^2)``.  The interval is every theta whose score lies within z, found by its own bracketing and
bisection.

    uv run --frozen python scripts/tango_crosscheck.py --max-n 56
"""

from __future__ import annotations

import argparse
import json
import math
import sys

Z90 = 1.6448536269514722


def restricted_p01(x10: int, x01: int, n: int, theta: float) -> float:
    """argmax over p01 of the log-likelihood with p10 = p01 + theta, on its feasible range."""
    lo, hi = max(0.0, -theta), (1.0 - theta) / 2.0
    rest = n - x10 - x01

    def slope(p: float) -> float:
        s = 0.0
        if x10:
            s += x10 / (p + theta)
        if x01:
            s += x01 / p
        if rest:
            s -= 2.0 * rest / (1.0 - 2.0 * p - theta)
        return s

    tiny = 1e-15
    if slope(hi - tiny) >= 0:  # increasing to the upper end
        return hi
    if slope(lo + tiny) <= 0:  # decreasing from the lower end
        return lo
    a, b = lo + tiny, hi - tiny
    for _ in range(200):
        m = 0.5 * (a + b)
        if slope(m) > 0:
            a = m
        else:
            b = m
    return 0.5 * (a + b)


def score(x10: int, x01: int, n: int, theta: float) -> float:
    p01 = restricted_p01(x10, x01, n, theta)
    p10 = p01 + theta
    variance = n * (p10 + p01 - theta * theta)
    diff = x10 - x01 - n * theta
    if variance <= 0:
        return 0.0 if diff == 0 else math.copysign(math.inf, diff)
    return diff / math.sqrt(variance)


def interval(x10: int, x01: int, n: int, z: float = Z90) -> tuple[float, float]:
    centre = (x10 - x01) / n

    def edge(inside: float, outside: float) -> float:
        # the boundary between |score| <= z (at ``inside``) and > z (at ``outside``)
        for _ in range(200):
            m = 0.5 * (inside + outside)
            if abs(score(x10, x01, n, m)) <= z:
                inside = m
            else:
                outside = m
        return 0.5 * (inside + outside)

    end = 1.0 - 1e-12
    lower = -1.0 if abs(score(x10, x01, n, -end)) <= z else edge(centre, -end)
    upper = 1.0 if abs(score(x10, x01, n, end)) <= z else edge(centre, end)
    return lower, upper


def main(argv: list[str] | None = None) -> int:
    from scenelab.eval_v2.stats import Paired, tango

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-n", type=int, default=56)
    parser.add_argument("--z", type=float, default=Z90)
    args = parser.parse_args(argv)
    worst, tables = 0.0, 0
    for n in range(1, args.max_n + 1):
        for x10 in range(n + 1):
            for x01 in range(n - x10 + 1):
                ours = interval(x10, x01, n, args.z)
                theirs = tango(Paired(0, x10, x01, n - x10 - x01), args.z)
                worst = max(worst, abs(ours[0] - theirs[0]), abs(ours[1] - theirs[1]))
                tables += 1
    print(json.dumps({"tables": tables, "max_abs_difference": worst}))
    return 0 if worst < 1e-6 else 1


if __name__ == "__main__":
    sys.exit(main())
