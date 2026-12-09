"""Bradley-Terry-Luce ranking for the MA ranker (03 §5.2 step 8; spine v2 S2.3: "ranking is BTL,
not Elo").

The ranker model judges pairs of visible-valid candidates, each pair in both presentation orders
(so a position bias cancels); this module plans which pairs to ask for and fits BTL strengths to the
verdicts.  A tie counts half a win to each side.  A weak prior (one virtual tie of every candidate
against a reference of strength 1) keeps strengths finite when a candidate wins or loses every
comparison.  The fit is Hunter's (2004) MM iteration with a fixed iteration cap, so it is
deterministic; equal strengths keep the caller's order.  No model is involved here.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Final, Literal

Verdict = Literal["first", "second", "tie"]
PRIOR_TIES: Final = 1.0
MAX_ITER: Final = 500
TOL: Final = 1e-10


@dataclass(frozen=True)
class Judgement[K: Hashable]:
    first: K  # shown first
    second: K
    verdict: Verdict


def plan_pairs[K: Hashable](
    candidates: Sequence[K], judged: set[frozenset[K]], max_pairs: int
) -> list[tuple[K, K]]:
    """Unjudged pairs, newest candidates first; each is asked in both orders, so a pair costs two
    calls.  At most ``max_pairs`` pairs."""
    pos = {c: i for i, c in enumerate(candidates)}
    pairs = [p for p in combinations(candidates, 2) if frozenset(p) not in judged]
    pairs.sort(key=lambda p: (-max(pos[p[0]], pos[p[1]]), -min(pos[p[0]], pos[p[1]])))
    return pairs[:max_pairs]


def both_orders[K: Hashable](pairs: Sequence[tuple[K, K]]) -> list[tuple[K, K]]:
    out: list[tuple[K, K]] = []
    for a, b in pairs:
        out += [(a, b), (b, a)]
    return out


def fit[K: Hashable](candidates: Sequence[K], judgements: Sequence[Judgement[K]]) -> dict[K, float]:
    """BTL strengths, normalised to a geometric mean of 1."""
    ids = list(candidates)
    if not ids:
        return {}
    pos = {c: i for i, c in enumerate(ids)}
    wins = dict.fromkeys(ids, PRIOR_TIES / 2)  # half of the virtual tie
    games: dict[tuple[K, K], float] = {}
    for j in judgements:
        a, b = j.first, j.second
        if a not in pos or b not in pos or a == b:
            continue
        key = (a, b) if pos[a] < pos[b] else (b, a)
        games[key] = games.get(key, 0.0) + 1.0
        if j.verdict == "first":
            wins[a] += 1.0
        elif j.verdict == "second":
            wins[b] += 1.0
        else:
            wins[a] += 0.5
            wins[b] += 0.5
    strength = dict.fromkeys(ids, 1.0)
    for _ in range(MAX_ITER):
        new: dict[K, float] = {}
        for i in ids:
            denom = PRIOR_TIES / (strength[i] + 1.0)  # the virtual opponent of strength 1
            for (a, b), n in games.items():
                if i in (a, b):
                    denom += n / (strength[a] + strength[b])
            new[i] = wins[i] / denom
        delta = max(abs(new[i] - strength[i]) for i in ids)
        strength = new
        if delta < TOL:
            break
    g = math.exp(sum(math.log(s) for s in strength.values()) / len(ids))
    return {i: s / g for i, s in strength.items()}


def order[K: Hashable](candidates: Sequence[K], judgements: Sequence[Judgement[K]]) -> list[K]:
    """Candidates by BTL strength, strongest first; equal strengths keep the given order."""
    s = fit(candidates, judgements)
    pos = {c: i for i, c in enumerate(candidates)}
    return sorted(candidates, key=lambda c: (-round(s[c], 12), pos[c]))
