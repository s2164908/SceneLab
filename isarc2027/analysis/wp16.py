"""WP16 (V4-A, Lane A): the pilot's "verdict dependence" table and the stratified human-check estimates.

Registration ``WP16-table-v1`` (frozen, sha256 ``REGISTRATION_SHA256``) fixes before writing what the paper may
report; this module only computes it, for ``make_all`` (``review_v1.json`` key ``wp16``):

* Part 1 (registration section 2): per pilot condition A-F, both phases, the counts of the pipeline's original
  acceptance ("H and V both pass"), of H alone, of runs with at least one completed final replay, the H and V
  classes, and a mechanism text derived from ``data/pilot_v1/mechanisms.json``. Counts only: no interval, no
  test, no ranking (section 5).
* Part 2 (section 4): the human check of V weighted by the V-verdict strata of the 501 final-replay units, for
  the 11 analysed raters and for all 13 received responses. The per-stratum Wilson intervals are at 95% and at
  ``1 - 0.05/3`` (Bonferroni over the 3 strata); the weighted estimates carry only the conservative interval,
  the weighted sum of the stratum endpoints of the latter (the agreement of fail and abstain flipped).

Lane D's ``analysis/human.py`` is called, never changed. Only the pilot's H and V classes (a gate's verdict per
run) and the human ratings are used. Everything raises ``Wp16Error`` rather than return a number outside the
registration; ``review_v1`` turns it into a ``ReviewError``. Reals are rounded to 6 places.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from statistics import NormalDist
from typing import Final

from analysis.human import (
    EXCLUSIONS_FILE,
    NO,
    RATINGS_FILES,
    STRATA,
    TIMESTAMP_COLUMN,
    YES,
    HumanDataError,
    Rating,
    apply_exclusions,
    load_exclusions,
    load_key,
    read_rows,
    unblind_versions,
    v_vs_human,
)
from analysis.pilot import CONDITIONS
from analysis.stats import wilson_interval

DECIMALS: Final = 6
REGISTRATION: Final = "WP16-table-v1"
# The frozen registration is not in this repository; this is the sha256 of the text it was frozen as.
REGISTRATION_SHA256: Final = "53abab952cfc96b75279cf0a69a74cb9fb6f868e6e23db4178830bc571336fb7"
RUNS_PER_CONDITION: Final = 30
# Registration section 4: N per V verdict, summed over the six conditions from key.json meta.verdict_counts.
POPULATION: Final = {"pass": 324, "fail": 24, "abstain": 153}
POPULATION_TOTAL: Final = 501
ALPHA: Final = 0.05
Z_BONFERRONI: Final = NormalDist().inv_cdf(1 - ALPHA / (2 * len(STRATA)))
VERSIONS: Final = {"raters_11": 11, "raters_13": 13}
SOURCES: Final = (
    "data/human/key.json",
    "data/human/ratings_v1.csv",
    "data/human/ratings_v2.csv",
    "data/human/ratings_v3.csv",
    "data/human/excluded_responses.csv",
    "data/pilot_v1/ledger.jsonl",
    "data/pilot_v1/mechanisms.json",
)
METHOD: Final = (
    "per-stratum Wilson at 1-0.05/3 (Bonferroni over 3 strata), endpoints combined with the stratum weights; "
    "the agreement of the fail and abstain strata is 1 minus the accepted share, so its stratum interval is "
    "flipped to [1-U, 1-L]; abstain counts as reject"
)
TABLE_RULE: Final = (
    "pilot_v1, both phases (rq1/pilot/<condition>/all); H and V by analysis.review_v1.hv_class (Lane E's hv.py); "
    "counts only, no interval, test or ranking (registration section 5)"
)


class Wp16Error(ValueError):
    """The inputs disagree with the WP16 registration, or a value is not defined."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _ends(interval: Sequence[float]) -> list[float]:
    return [_r(interval[0]), _r(interval[1])]


# ---------- part 1: the table ----------

_FLAGS: Final = (
    ("rich_feedback", "rich feedback"),
    ("tournament", "tournament"),
    ("targeted_search", "targeted search"),
    ("ensemble", "ensemble"),
)


def _candidates(n: int) -> str:
    return f"{n} candidate" if n == 1 else f"{n} initial candidates"


def _trajectories(n: int) -> str:
    return f"{n} vision trajectory" if n == 1 else f"{n} vision trajectories"


def mechanism_phrases(mechanisms: Mapping[str, Mapping]) -> dict[str, str]:
    """One text per condition from the mechanism fields: A as it is, each later condition as what it adds to the
    previous one (a new candidate count leads the text, the other additions follow ``+``). A condition that
    removes or changes nothing, or an A with anything switched on, raises."""
    if sorted(mechanisms) != sorted(CONDITIONS):
        raise Wp16Error(f"mechanisms are for {sorted(mechanisms)}, expected {list(CONDITIONS)}")
    out: dict[str, str] = {}
    previous: Mapping | None = None
    for condition in CONDITIONS:
        m = mechanisms[condition]
        if m.get("condition") != condition:
            raise Wp16Error(f"mechanisms.json entry {condition!r} says condition {m.get('condition')!r}")
        if previous is None:
            if any(m[f] for f, _ in _FLAGS) or m["vision_trajectories"]:
                raise Wp16Error(f"condition {condition} is the baseline but has a mechanism switched on")
            out[condition] = _candidates(m["initial_candidates"])
            previous = m
            continue
        added = []
        for field, label in _FLAGS:
            if previous[field] and not m[field]:
                raise Wp16Error(f"condition {condition} drops {field}, the table reads as cumulative")
            if m[field] and not previous[field]:
                added.append(label)
        if m["vision_trajectories"] < previous["vision_trajectories"] or m["initial_candidates"] < previous["initial_candidates"]:
            raise Wp16Error(f"condition {condition} has fewer candidates or vision trajectories than the one before")
        if m["vision_trajectories"] > previous["vision_trajectories"]:
            added.append(_trajectories(m["vision_trajectories"]))
        head = _candidates(m["initial_candidates"]) if m["initial_candidates"] != previous["initial_candidates"] else ""
        if not added and not head:
            raise Wp16Error(f"condition {condition} adds nothing to the one before")
        tail = " and ".join(added)
        out[condition] = f"{head} + {tail}" if head and tail else head or f"+ {tail}"
        previous = m
    return out


def table_section(rq1: Mapping, mechanisms_doc: Mapping) -> dict:
    """Registration section 2 from the ``rq1`` section (pilot, both phases) and ``mechanisms.json``."""
    mechanism = mechanism_phrases(mechanisms_doc["mechanisms"])
    conditions: dict[str, dict] = {}
    for c in CONDITIONS:
        cell = rq1["pilot"][c]["all"]
        n, h, v = cell["n"], cell["h"], cell["v"]
        if n != RUNS_PER_CONDITION:
            raise Wp16Error(f"condition {c} has {n} runs, the registration says {RUNS_PER_CONDITION}")
        if sum(h.values()) != n or sum(v.values()) != n or cell["h_pass"] != h["pass"]:
            raise Wp16Error(f"condition {c}: the H and V classes do not add up to the {n} runs")
        if not cell["accepted"] <= cell["h_pass"] <= cell["reached_final_replay"] <= n:
            raise Wp16Error(f"condition {c}: accepted, H pass and final replays reached are not nested")
        conditions[c] = {
            "mechanism": mechanism[c],
            "n": n,
            "accepted": cell["accepted"],
            "h_pass": cell["h_pass"],
            "reached_final_replay": cell["reached_final_replay"],
            "h": dict(h),
            "v": dict(v),
        }
    h_only = [c["h_pass"] for c in conditions.values()]
    accepted = [c["accepted"] for c in conditions.values()]
    return {
        "rule": TABLE_RULE,
        "conditions": conditions,
        "h_only_range": [min(h_only), max(h_only)],
        "accepted_range": [min(accepted), max(accepted)],
    }


# ---------- part 2: stratified human-check estimates ----------


def population_from_meta(meta: Mapping) -> dict[str, int]:
    """N per V verdict: ``verdict_counts`` of key.json summed over the conditions; refused unless it is the
    registered 324 / 24 / 153 (501 in all)."""
    counts = meta["verdict_counts"]
    population = dict.fromkeys(STRATA, 0)
    for condition, by_verdict in counts.items():
        if sorted(by_verdict) != sorted(STRATA):
            raise Wp16Error(f"verdict_counts of {condition} has the verdicts {sorted(by_verdict)}")
        for verdict in STRATA:
            population[verdict] += by_verdict[verdict]
    if population != POPULATION or sum(population.values()) != POPULATION_TOTAL:
        raise Wp16Error(f"the population is {population} ({sum(population.values())}), registered {POPULATION} ({POPULATION_TOTAL})")
    return population


def stratified_estimates(strata: Mapping[str, Mapping], population: Mapping[str, int]) -> dict:
    """The weighted human-check estimates from ``v_vs_human``'s ``strata`` and the population per stratum.

    ``W_s = N_s / sum N``; ``p_s`` = accepted / decided (ties out); the agreement ``a_s`` is ``p_s`` for pass and
    ``1 - p_s`` for fail and abstain. The conservative 95% interval of a weighted sum is the weighted sum of the
    stratum endpoints of the Wilson interval at ``z = inv_cdf(1 - 0.05/6)`` (flipped for a fail or abstain
    agreement), which covers at least 95% over the three strata by the Bonferroni bound."""
    if set(strata) != set(STRATA) or set(population) != set(STRATA):
        raise Wp16Error(f"strata {sorted(strata)} and population {sorted(population)} must both be {list(STRATA)}")
    total = sum(population.values())
    if total <= 0 or any(population[s] <= 0 for s in STRATA):
        raise Wp16Error(f"the population {dict(population)} must be positive in every stratum")
    rows: dict[str, dict] = {}
    totals = {"acceptance": [0.0, 0.0, 0.0], "agreement": [0.0, 0.0, 0.0]}  # estimate, low, high
    for s in STRATA:
        st = strata[s]
        decided = st["n"] - st["ties"]
        if decided <= 0 or not 0 <= st["accepted"] <= decided:
            raise Wp16Error(f"stratum {s}: {st['accepted']} accepted of {decided} decided")
        weight = population[s] / total
        k = st["accepted"]
        p = k / decided
        wilson = wilson_interval(k, decided)  # 95%, the default z: the same as human.json's strata ci
        bonferroni = wilson_interval(k, decided, Z_BONFERRONI)
        flip = s != "pass"  # a_s = 1 - p_s: estimate and interval ends flip, low and high swap
        agreement = 1 - p if flip else p
        agree_wilson = (1 - wilson[1], 1 - wilson[0]) if flip else wilson
        agree_bonferroni = (1 - bonferroni[1], 1 - bonferroni[0]) if flip else bonferroni
        for name, estimate, interval in (
            ("acceptance", p, bonferroni),
            ("agreement", agreement, agree_bonferroni),
        ):
            totals[name][0] += weight * estimate
            totals[name][1] += weight * interval[0]
            totals[name][2] += weight * interval[1]
        rows[s] = {
            "N": population[s],
            "weight": _r(weight),
            "n": st["n"],
            "ties": st["ties"],
            "decided": decided,
            "accepted": k,
            "proportion": _r(p),
            "agreement": _r(agreement),
            "overturned": decided - k if s == "pass" else k,
            "wilson95": _ends(wilson),
            "wilson_bonferroni": _ends(bonferroni),
            "agreement_wilson95": _ends(agree_wilson),
            "agreement_wilson_bonferroni": _ends(agree_bonferroni),
        }
    return {
        "strata": rows,
        "weighted_acceptance": {"estimate": _r(totals["acceptance"][0]), "conservative95": _ends(totals["acceptance"][1:])},
        "weighted_agreement": {"estimate": _r(totals["agreement"][0]), "conservative95": _ends(totals["agreement"][1:])},
    }


def _load_raters(data_dir: Path) -> tuple[dict, Mapping, list[Rating], list[Rating], dict]:
    """Key, its meta, the ratings of the 11 analysed raters (exactly ``human_outputs``' path) and of all 13
    received responses (only the author's test response dropped, by file and ``Timestamp`` as
    ``apply_exclusions`` matches), and the exclusion record."""
    try:
        key, versions, meta = load_key(data_dir / "key.json")
        rows = {name: read_rows(data_dir / name) for name in RATINGS_FILES}
        kept, record = apply_exclusions(rows, load_exclusions(data_dir / EXCLUSIONS_FILE), len(key))
        tests = {(t["file"], t["timestamp"]) for t in record["test_responses"]}
        received = [
            [row for row in rows[name] if (name, row[TIMESTAMP_COLUMN].strip()) not in tests] for name in RATINGS_FILES
        ]
        return (
            key,
            meta,
            unblind_versions(kept, versions, key, RATINGS_FILES),
            unblind_versions(received, versions, key, RATINGS_FILES),
            record,
        )
    except HumanDataError:
        raise
    except (ValueError, KeyError) as error:
        raise HumanDataError(str(error)) from error


def _version(v: Mapping, population: Mapping[str, int], raters: int, found: int) -> dict:
    """One rater version from its ``v_vs_human`` result."""
    if found != raters:
        raise Wp16Error(f"{found} raters, expected {raters}")
    return {
        "raters": found,
        **stratified_estimates(v["strata"], population),
        "unweighted": {
            "n_agree": v["n_agree"],
            "n_compared": v["n_compared"],
            "agreement": None if v["agreement_rate"] is None else _r(v["agreement_rate"]),
            "kappa": None if v["kappa"] is None else _r(v["kappa"]),
            "ties": v["n_ties"],
        },
    }


def _check_against_human_json(v: Mapping, raters: int, human: Mapping) -> None:
    """The 11-rater analysis must be the one in human.json: raters, strata (accepted, n, ties), agreement, kappa."""
    if human["raters"]["total"] != raters:
        raise Wp16Error(f"human.json has {human['raters']['total']} raters, the 11-rater version {raters}")
    theirs = human["v_vs_human"]
    for s in STRATA:
        got = {f: v["strata"][s][f] for f in ("accepted", "n", "ties")}
        want = {f: theirs["strata"][s][f] for f in ("accepted", "n", "ties")}
        if got != want:
            raise Wp16Error(f"stratum {s}: {got} here, human.json says {want}")
    for f in ("n_agree", "n_compared", "agreement_rate", "kappa"):
        if v[f] != theirs[f]:
            raise Wp16Error(f"{f}: {v[f]} here, human.json says {theirs[f]}")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def human_section(data: Path, human: Mapping) -> dict:
    """Registration section 4 for the 11 analysed raters and the 13 received responses; ``human`` is the content
    of ``human.json`` of this run, which the 11-rater version must reproduce."""
    key, meta, analysed, received, record = _load_raters(data / "human")
    population = population_from_meta(meta)
    if record["received"] != VERSIONS["raters_13"]:
        raise Wp16Error(f"{record['received']} responses received, expected {VERSIONS['raters_13']}")
    results = {
        name: (v_vs_human(ratings, key, abstain_as="reject"), len({r.rater for r in ratings}))
        for name, ratings in (("raters_11", analysed), ("raters_13", received))
    }
    _check_against_human_json(results["raters_11"][0], results["raters_11"][1], human)
    versions = {name: _version(v, population, VERSIONS[name], found) for name, (v, found) in results.items()}
    return {
        "population": {**population, "total": sum(population.values())},
        "method": METHOD,
        "z_bonferroni": _r(Z_BONFERRONI),
        "bonferroni_level": _r(1 - ALPHA / len(STRATA)),
        **versions,
        "alpha_q4": human["agreement"]["accept"],
        "background": {k: human["background"][k] for k in (YES, NO)},
        "excluded_from_13": "none but the author's test response; the two same-answer responses are kept",
    }


def wp16_summary(data: Path, rq1: Mapping, human: Mapping) -> dict:
    """The ``wp16`` section of ``review_v1.json``."""
    return {
        "registration": {"id": REGISTRATION, "sha256": REGISTRATION_SHA256},
        "table": table_section(rq1, _read_json(data / "pilot_v1/mechanisms.json")),
        "human": human_section(data, human),
        "sources": {rel: _sha256_file(data.parent / rel) for rel in SOURCES},
    }


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
