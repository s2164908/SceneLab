"""The author-check sample of ``data/v4/census/RULES.md`` section 5, with amendment A2, from ``census.json``.

* **Frame.** Every census run with a spec that is not superseded (RULES section 0): rule 1 not hit (as the rows are
  classified, that is under amendment A2, so ``refusal_after_spec`` runs are in the frame) and spec source not
  ``none``.
* **Strata.** ``lane`` (rule 4 hit), ``size`` (rule 5 hit, table or deck, under amendment A3 as the rows are
  classified), ``neither``; a run hitting both goes to ``lane``.
* **Draw.** One ``random.Random(20261124)``; for the strata in the order lane, size, neither: sort by
  ``(batch, run_id)`` and ``rng.sample(stratum, min(10, len(stratum)))``; a short stratum is taken whole and the
  shortfall is not made up.  The concatenation, in the order drawn, is shuffled with ``rng.shuffle`` on the same
  instance; pages are numbered 1, 2, ... in that order.

The page -> run mapping is not stored anywhere in the pack: it is recomputed from ``census.json`` and the seed
(``draw``), by the pack builder and by the scoring script alike.
"""

from __future__ import annotations

import dataclasses
import json
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

REPO_ROOT: Final = Path(__file__).resolve().parent.parent.parent
CENSUS: Final = "data/v4/census/census.json"
SEED: Final = 20261124
PER_STRATUM: Final = 10
STRATA: Final = ("lane", "size", "neither")


class SampleError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Page:
    page: int  # 1-based, in the shuffled order
    stratum: str
    row: Mapping  # the census row

    @property
    def key(self) -> tuple[str, str]:
        return self.row["batch"], self.row["run_id"]


def in_frame(row: Mapping) -> bool:
    """RULES 5 'Frame' (after amendment A2), superseded attempts left out (RULES 0)."""
    return (not row["superseded"]) and (not row["rule1"]["hit"]) and row["spec_source"] != "none"


def stratum_of(row: Mapping) -> str:
    if row["rule4"].get("hit") is True:
        return "lane"
    if row["rule5"].get("hit") is True:
        return "size"
    return "neither"


def strata(rows: Sequence[Mapping]) -> dict[str, list[Mapping]]:
    out: dict[str, list[Mapping]] = {s: [] for s in STRATA}
    for row in rows:
        if in_frame(row):
            out[stratum_of(row)].append(row)
    for s in STRATA:
        out[s].sort(key=lambda r: (r["batch"], r["run_id"]))
    return out


def draw(rows: Sequence[Mapping], seed: int = SEED, per_stratum: int = PER_STRATUM) -> list[Page]:
    keys = [(r["batch"], r["run_id"]) for r in rows]
    if len(set(keys)) != len(keys):
        raise SampleError("census rows are not unique by (batch, run_id)")
    rng = random.Random(seed)
    groups = strata(rows)
    drawn: list[tuple[str, Mapping]] = []
    for s in STRATA:
        stratum = groups[s]
        drawn += [(s, r) for r in rng.sample(stratum, min(per_stratum, len(stratum)))]
    rng.shuffle(drawn)
    return [Page(i + 1, s, r) for i, (s, r) in enumerate(drawn)]


def load_rows(root: Path = REPO_ROOT, census: str = CENSUS) -> list[dict]:
    return json.loads((root / census).read_text(encoding="utf-8"))["rows"]


def summary(rows: Sequence[Mapping], pages: Sequence[Page]) -> dict:
    groups = strata(rows)
    return {s: {"frame": len(groups[s]), "drawn": sum(p.stratum == s for p in pages),
                "shortfall": max(0, PER_STRATUM - len(groups[s]))} for s in STRATA}
