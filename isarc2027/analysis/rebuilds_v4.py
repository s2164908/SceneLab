"""WP4 "before the fix" and WP7 rollback (V4-A, Lane E's rebuild experiments): the numbers ``make_all`` cites.

Both experiments ran on the frozen runtime without a model or an API (Lane E; ``data/v4/wp4_before`` and
``data/v4/wp7_rollback``, imported by ``analysis/export_v4_rebuilds.py``):

* WP4 (``WP4-before.md``): each of the 70 archived PASS candidates rebuilt from its archived job and run 10 times;
  how often the verdict agrees with the archive (PASS). Section 6 of the registration defines the metrics.
* WP7 (``WP7-v1.md`` section 3): for four conditions R1-R4 the selected (evolved) candidate with the listed fields
  rolled back to generation 0, rebuilt 10 times; the control is the same candidate's counted WP4 launches.

Everything is recomputed from ``launches.csv`` and ``manifest.json`` and then checked against Lane E's own
``summary.json`` (floats rounded to 4 places by Lane E within 5e-5, integers exactly, Fisher's p within 5e-7 relative
or 1e-6 absolute); a difference raises ``RebuildsError`` (``analysis.review_v1`` re-raises it as ``ReviewError``).
The functions take parsed inputs; ``rebuilds_summary`` reads the files under ``data/``.

Post hoc (WP4-before-DEVIATIONS.md D1, PM R138): Lane E's per-arm trajectory hashes of the 700 counted WP4 launches
(``data/v4/wp4_before/arm_hashes.csv``) are parsed strictly, checked against the counted rows of ``launches.csv`` and
give ``trajectory_verdict.all_arms_posthoc``, the registered trajectory/verdict reading with the hazard, benign-control
and forced-entry trajectories taken together; the registered (hazard-arm) reading stays the main one.

A counted launch is the first complete, non-excluded attempt of a slot ((candidate, round) for WP4, (condition,
round) for WP7); Lane E's ``tools/summarize.py`` and ``tools/summarize_wp7.py`` define the semantics reproduced here.
Reals are rounded to 6 places in the output (the macros round again), except Fisher's p.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import lru_cache, wraps
from pathlib import Path
from typing import Final

from analysis.stats import fisher_exact, wilson_interval

DECIMALS: Final = 6
BOOT_N: Final = 10000
BOOT_SEED: Final = 20261106
TOLERANCE: Final = 5e-5  # Lane E rounds to 4 places
FISHER_REL: Final = 5e-7
FISHER_ABS: Final = 1e-6

WP4_CANDIDATES: Final = 70
WP4_ROUNDS: Final = 10
WP4_SCHEMA: Final = "isarc27-wp4-before-summary/v1"
WP7_SCHEMA: Final = "isarc27-wp7-rollback-summary/v1"
MAJORITY: Final = ("PASS", "FAIL", "TIE")
MIN_N: Final = 8
HIGH: Final = (4, 5)  # 0.8 as a fraction: WP7-v1.md 3.3 rules 2 and 3 (and a control "at the threshold")
LOW: Final = (1, 5)  # 0.2

WP4_DIR: Final = "data/v4/wp4_before"
WP7_DIR: Final = "data/v4/wp7_rollback"
SOURCE_FILES: Final = ("summary.json", "launches.csv", "manifest.json")
_EXTRA_SHAS: Final = ("summarizer_sha256", "run_info_sha256")

WP4_NOTE: Final = (
    "descriptive; selection bias: archived PASS candidates were selected for passing (WP4-before.md section 10)"
)
FISHER_NOTE: Final = (
    "descriptive (WP4-before.md 6.4): candidates with any disagreement, humanoid against non-humanoid; no "
    "correction for multiple comparisons and no conclusion drawn from it"
)
WP7_NOTE: Final = (
    "in these n launches only, about 10 per candidate, so no generalisation (WP7-v1.md 3.3); the control is the "
    "same candidate's counted WP4 launches; R1 rolls back one field of a mixed scene that evolution never "
    "generated (WP7-v1.md 3.1); R4 is optional"
)
TRAJECTORY_SCOPE: Final = (
    "the trajectory hash is that of telemetry/actors.csv (hazard arm) only, so a verdict that differs only in "
    "benign-control predicates is not captured by it"
)
TRAJECTORY_TESTABLE: Final = (
    "the check can fail only for a candidate with both verdicts (some PASS and some FAIL launch) in which some "
    "trajectory hash repeats across launches (testable); a candidate with one verdict throughout, or with a distinct "
    "trajectory in every launch, cannot show a trajectory with two verdicts"
)
TRAJECTORY_NOTE: Final = (
    "descriptive (WP4-before.md 6.5): within a candidate, whether the launches that share a trajectory hash "
    "(telemetry/actors.csv) all have the same verdict, as they would if the trajectory decided it (U41); the "
    "trajectory hash stands in for the joint order, which was not measured (section 4)"
)
ALL_ARMS_NOTE: Final = (
    "post hoc, descriptive only (WP4-before-DEVIATIONS.md D1, PM R138): the same reading as the registered one, but the "
    "trajectory of a launch is the tuple of the sha256 of telemetry/actors.csv of its hazard, benign-control and "
    "forced-entry arms (an absent arm is an empty hash); the registered reading, the hazard arm alone, stays the main "
    "result"
)
ALL_ARMS_DEFINITION: Final = (
    "per candidate over its counted launches: both verdicts = some PASS and some FAIL launch; testable = both verdicts "
    "and some tuple of the three trajectory hashes repeats across launches; consistent = every tuple has one verdict; "
    "counterexample = a tuple that occurs with both verdicts; untestable = both verdicts and a different tuple in every "
    "launch; a candidate has an arm when a launch has that arm's trajectory"
)
READINGS: Final = (
    "unclear (n < 8): rollback or control n < 8",
    "change not necessary: rollback k/n >= 0.8, the control is not looked at",
    "change necessary: rollback k/n <= 0.2 and control k/n >= 0.8, unless rule 5",
    "unclear: any other case",
)
RULE5: Final = (
    "a failing counted launch is non-physical if compile_fidelity is False, or a false predicate name contains "
    "'evidence', or error_present is True; rule 5 fires (reading: unclear (failures mainly non-physical)) when "
    "failing > 0 and 2 * non-physical failing > failing"
)


class RebuildsError(ValueError):
    """The rebuild files are inconsistent, or they differ from Lane E's own summary."""


def _guarded(what: str):
    """Decorator: a missing key (or a value of the wrong shape) in the parsed inputs of the function raises
    ``RebuildsError`` naming ``what``, not a bare ``KeyError`` / ``TypeError``."""

    def decorate(function):
        @wraps(function)
        def inner(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except KeyError as error:
                raise RebuildsError(f"{what}: no key {error.args[0]!r}") from None
            except (TypeError, IndexError) as error:
                raise RebuildsError(f"{what}: malformed input ({error!r})") from None

        return inner

    return decorate


# ---------- parsing ----------


def _flag(value: object, where: str) -> bool:
    if value == "True":
        return True
    if value == "False":
        return False
    raise RebuildsError(f"{where}: {value!r} is not 'True' or 'False'")


def _int(value: object, where: str) -> int:
    try:
        return int(str(value))
    except ValueError:
        raise RebuildsError(f"{where}: {value!r} is not an integer") from None


def _names(value: str) -> list[str]:
    return value.split(";") if value else []


def _check_row(row: Mapping, columns: Sequence[str], where: str) -> None:
    if None in row or any(v is None for v in row.values()):
        raise RebuildsError(f"{where}: the row does not have as many fields as the header")
    missing = [c for c in columns if c not in row]
    if missing:
        raise RebuildsError(f"{where}: no column {missing}")


def _round(value):
    """Reals rounded to ``DECIMALS`` places, recursively."""
    if isinstance(value, float):
        return round(value, DECIMALS)
    if isinstance(value, Mapping):
        return {k: _round(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_round(v) for v in value]
    return value


def _same(ours: object, theirs: object, where: str) -> None:
    """``ours`` (recomputed) equals ``theirs`` (Lane E's summary): reals within ``TOLERANCE``, the rest exactly."""
    if isinstance(ours, bool) or isinstance(theirs, bool):
        ok = ours is theirs
    elif isinstance(ours, (int, float)) and isinstance(theirs, (int, float)):
        if isinstance(ours, float) or isinstance(theirs, float):
            ok = abs(ours - theirs) <= TOLERANCE + 1e-12
        else:
            ok = ours == theirs
    elif isinstance(ours, Mapping) and isinstance(theirs, Mapping):
        if set(ours) != set(theirs):
            raise RebuildsError(
                f"{where}: keys {sorted(map(str, ours))} differ from the summary's {sorted(map(str, theirs))}"
            )
        for key in ours:
            _same(ours[key], theirs[key], f"{where}.{key}")
        return
    elif isinstance(ours, (list, tuple)) and isinstance(theirs, (list, tuple)):
        if len(ours) != len(theirs):
            raise RebuildsError(f"{where}: {len(ours)} items, the summary has {len(theirs)}")
        for i, (a, b) in enumerate(zip(ours, theirs, strict=True)):
            _same(a, b, f"{where}[{i}]")
        return
    else:
        ok = ours == theirs
    if not ok:
        raise RebuildsError(f"{where}: recomputed {ours!r}, the summary says {theirs!r}")


def _wilson(k: int, n: int) -> list[float] | None:
    return list(wilson_interval(k, n)) if n else None


# ---------- WP4 ----------

_WP4_COLUMNS: Final = (
    "run_id", "round", "attempt", "source", "capability", "group", "humanoid", "task_id", "candidate_id", "status",
    "counted", "exclusion", "passed", "verdict_match", "outcome_code", "outcome_matches_archive", "false_predicates",
    "scene_sha256", "control_scene_sha256", "trajectory_sha256", "humanoid_step1_sha256",
    "telemetry_identical_to_archive",
)
_CANDIDATE_ATTRIBUTES: Final = (
    ("source", "source"), ("capability", "capability"), ("group", "group"), ("humanoid", "humanoid"),
    ("task_id", "task_id"), ("candidate_id", "candidate_id"),
)
# The per-candidate fields of the output (Lane E's name); the others are only cross-checked. These are the items of
# WP4-before.md 6.1: agreement, majority, strict and outcome-code agreement counts, the distinct scenes, trajectories and
# humanoid first steps, the exclusions and the false predicates of the failing launches (and the outcome codes, which
# the WP7 controls need).
_CANDIDATE_OUT: Final = (
    "run_id", "source", "task_id", "capability", "group", "humanoid", "seed", "n", "k_pass", "agreement", "majority",
    "k_strict", "k_outcome", "excluded", "fail_predicates", "distinct_scene_sha256", "distinct_trajectory",
    "distinct_humanoid_step1", "outcome_codes",
)
_GROUPS: Final = ("overall", "by_group", "by_humanoid", "by_capability", "by_source")
_LAUNCH_FIELDS: Final = ("scene_sha256", "trajectory_sha256", "passed", "outcome_code")


def _check_candidates(manifest: Mapping) -> list[Mapping]:
    candidates = manifest["candidates"]
    ids = [c["run_id"] for c in candidates]
    if len(candidates) != WP4_CANDIDATES or len(set(ids)) != WP4_CANDIDATES:
        raise RebuildsError(
            f"wp4 manifest: {len(candidates)} candidates ({len(set(ids))} distinct), not {WP4_CANDIDATES}"
        )
    if manifest["rounds"] != WP4_ROUNDS or len(manifest["plan"]) != WP4_CANDIDATES * WP4_ROUNDS:
        raise RebuildsError(f"wp4 manifest: {manifest['rounds']} rounds and {len(manifest['plan'])} planned slots")
    return candidates


def _wp4_rows(candidates: Sequence[Mapping], rows: Sequence[Mapping]) -> tuple[dict, Counter, Counter, Counter]:
    """The counted rows by (run_id, round), the exclusions per run_id and per kind, the attempts per status."""
    by_id = {c["run_id"]: c for c in candidates}
    counted: dict[tuple[str, int], dict] = {}
    excluded: Counter = Counter()
    kinds: Counter = Counter()
    statuses: Counter = Counter()
    for i, row in enumerate(rows):
        where = f"wp4 launches.csv row {i + 2}"
        _check_row(row, _WP4_COLUMNS, where)
        candidate = by_id.get(row["run_id"])
        if candidate is None:
            raise RebuildsError(f"{where}: run {row['run_id']!r} is not a candidate of the manifest")
        for column, key in _CANDIDATE_ATTRIBUTES:
            if row[column] != str(candidate[key]):
                raise RebuildsError(f"{where}: {column} {row[column]!r} differs from the manifest's {candidate[key]!r}")
        slot = (row["run_id"], _int(row["round"], f"{where} round"))
        _int(row["attempt"], f"{where} attempt")
        statuses[row["status"]] += 1
        if row["exclusion"]:
            kinds[row["exclusion"]] += 1
            excluded[row["run_id"]] += 1
        if not _flag(row["counted"], f"{where} counted"):
            if not row["exclusion"]:
                raise RebuildsError(f"{where}: neither counted nor excluded")
            continue
        if row["exclusion"] or row["status"] != "complete":
            raise RebuildsError(
                f"{where}: a counted launch has status {row['status']!r} and exclusion {row['exclusion']!r}"
            )
        if not 1 <= slot[1] <= WP4_ROUNDS:
            raise RebuildsError(f"{where}: round {slot[1]} is outside 1 to {WP4_ROUNDS}")
        if slot in counted:
            raise RebuildsError(f"{where}: a second counted launch of run {slot[0]} round {slot[1]}")
        for column in ("scene_sha256", "trajectory_sha256"):
            if not row[column]:
                raise RebuildsError(f"{where}: a counted launch has no {column}")
        counted[slot] = {
            "attempt": _int(row["attempt"], f"{where} attempt"),
            "passed": _flag(row["passed"], f"{where} passed"),
            "verdict_match": _flag(row["verdict_match"], f"{where} verdict_match"),
            "outcome_matches_archive": _flag(row["outcome_matches_archive"], f"{where} outcome_matches_archive"),
            "telemetry_identical_to_archive": _flag(
                row["telemetry_identical_to_archive"], f"{where} telemetry_identical_to_archive"
            ),
            "outcome_code": row["outcome_code"] or "None",
            "false_predicates": _names(row["false_predicates"]),
            "scene_sha256": row["scene_sha256"],
            "control_scene_sha256": row["control_scene_sha256"],
            "trajectory_sha256": row["trajectory_sha256"],
            "humanoid_step1_sha256": row["humanoid_step1_sha256"],
        }
    for run_id in by_id:
        rounds = sorted(r for (i, r) in counted if i == run_id)
        if rounds != list(range(1, WP4_ROUNDS + 1)):
            raise RebuildsError(f"wp4 launches.csv: run {run_id} has counted rounds {rounds}, not 1 to {WP4_ROUNDS}")
    return counted, excluded, kinds, statuses


def _wp4_candidate(candidate: Mapping, launches: Sequence[Mapping], excluded: int) -> dict:
    n = len(launches)
    k = sum(r["passed"] for r in launches)
    return {
        "run_id": candidate["run_id"], "source": candidate["source"], "task_id": candidate["task_id"],
        "capability": candidate["capability"], "group": candidate["group"], "humanoid": candidate["humanoid"],
        "seed": candidate["seed"], "n": n, "k_pass": k, "agreement": k / n,
        "majority": "PASS" if 2 * k > n else ("FAIL" if 2 * k < n else "TIE"),
        "k_strict": sum(r["verdict_match"] for r in launches),
        "k_outcome": sum(r["outcome_matches_archive"] for r in launches),
        "outcome_codes": dict(Counter(r["outcome_code"] for r in launches)),
        "fail_predicates": dict(Counter(p for r in launches if not r["passed"] for p in r["false_predicates"])),
        "distinct_scene_sha256": len({r["scene_sha256"] for r in launches}),
        "distinct_trajectory": len({r["trajectory_sha256"] for r in launches}),
        "distinct_humanoid_step1": len({r["humanoid_step1_sha256"] for r in launches if r["humanoid_step1_sha256"]}),
        "telemetry_identical_to_archive": sum(r["telemetry_identical_to_archive"] for r in launches),
        "excluded": excluded,
    }


@lru_cache(maxsize=None)
def _bootstrap(rates: tuple[float, ...]) -> tuple[float, float]:
    """Percentile bootstrap 95% of the mean of ``rates``, as Lane E: seed ``BOOT_SEED``, ``BOOT_N`` replicates, each
    the mean of ``len(rates)`` draws with replacement; the 2.5th and 97.5th of the sorted replicates."""
    rng = random.Random(BOOT_SEED)
    boots = sorted(sum(rng.choice(rates) for _ in rates) / len(rates) for _ in range(BOOT_N))
    return boots[int(0.025 * BOOT_N)], boots[int(0.975 * BOOT_N) - 1]


def group_stats(cands: Sequence[Mapping]) -> dict:
    """The WP4 metrics of a group of candidates (registration section 6.2; Lane E's ``group_stats``)."""
    n = sum(c["n"] for c in cands)
    k = sum(c["k_pass"] for c in cands)
    excluded = sum(c["excluded"] for c in cands)
    # Lane E takes the per-candidate agreement rounded to 4 places for the macro average and the bootstrap
    rates = tuple(round(c["agreement"], 4) for c in cands)
    any_disagreement = sum(c["k_pass"] < c["n"] for c in cands)
    majority = Counter(c["majority"] for c in cands)
    strict = sum(c["k_strict"] for c in cands)
    return {
        "candidates": len(cands),
        "candidates_with_launches": len(cands),
        "launches_counted": n,
        "launches_pass": k,
        "pooled_agreement": k / n,
        "pooled_agreement_wilson95": _wilson(k, n),
        "macro_agreement": sum(rates) / len(rates),
        "macro_agreement_boot95": list(_bootstrap(rates)) if len(rates) >= 2 else None,
        "candidates_all_agree": len(cands) - any_disagreement,
        "candidates_any_disagreement": any_disagreement,
        "share_any_disagreement": any_disagreement / len(cands),
        "share_any_disagreement_wilson95": _wilson(any_disagreement, len(cands)),
        "majority": {m: majority[m] for m in MAJORITY},
        "strict_verdict_match": strict,
        "strict_verdict_match_rate": strict / n,
        "outcome_code_agree": sum(c["k_outcome"] for c in cands),
        "excluded_launches": excluded,
        "sensitivity_agreement_excluded_as_disagree": k / (n + excluded),
    }


def _with_rate(group: Mapping) -> dict:
    """The output of a group: Lane E's stats and the outcome-code agreement rate (it reports only the count)."""
    return {**group, "outcome_code_agree_rate": group["outcome_code_agree"] / group["launches_counted"]}


def _by(cands: Sequence[Mapping], key: str) -> dict[str, dict]:
    return {str(v): group_stats([c for c in cands if c[key] == v]) for v in sorted({c[key] for c in cands}, key=str)}


def _summary_groups(theirs: Mapping) -> Mapping:
    """Lane E's group stats with the zero counts of ``majority`` that it leaves out."""
    majority = theirs.get("majority")
    if not isinstance(majority, Mapping):
        return theirs
    zeros = {m: majority.get(m, 0) for m in MAJORITY}
    return {**theirs, "majority": {**zeros, **{k: v for k, v in majority.items() if k not in MAJORITY}}}


_ARM_COLUMNS: Final = (
    "run_id", "round", "attempt", "source", "group", "humanoid", "passed", "scene_sha256", "control_scene_sha256",
    "forced_entry_scene_sha256", "haz_trajectory_sha256", "ctl_trajectory_sha256", "fe_trajectory_sha256",
    "haz_humanoid_step1_sha256", "ctl_humanoid_step1_sha256", "fe_humanoid_step1_sha256",
)
_ARM_HASH_COLUMNS: Final = tuple(c for c in _ARM_COLUMNS if c.endswith("sha256"))
_HEX64: Final = re.compile(r"[0-9a-f]{64}")


def parse_arm_hashes(candidates: Sequence[Mapping], counted: Mapping, arm_rows: Sequence[Mapping]) -> dict:
    """Lane E's ``arm_hashes.csv`` rows by (run_id, round), parsed strictly and checked against the counted launches
    of ``launches.csv`` (``counted``, from ``_wp4_rows``): exactly the same (run_id, round, attempt) set, the same
    verdict, scene, benign-control scene, hazard trajectory and hazard first humanoid step, the manifest's source, group
    and humanoid flag; every hash is 64 lower-case hex digits or empty (the arm is absent), and a benign-control or
    forced-entry trajectory is present exactly when that arm's scene is."""
    by_id = {c["run_id"]: c for c in candidates}
    arms: dict[tuple[str, int], dict] = {}
    for i, row in enumerate(arm_rows):
        where = f"wp4 arm_hashes.csv row {i + 2}"
        _check_row(row, _ARM_COLUMNS, where)
        candidate = by_id.get(row["run_id"])
        if candidate is None:
            raise RebuildsError(f"{where}: run {row['run_id']!r} is not a candidate of the manifest")
        for column in ("source", "group", "humanoid"):
            if row[column] != str(candidate[column]):
                raise RebuildsError(f"{where}: {column} {row[column]!r} differs from the manifest's {candidate[column]!r}")
        slot = (row["run_id"], _int(row["round"], f"{where} round"))
        attempt = _int(row["attempt"], f"{where} attempt")
        passed = _flag(row["passed"], f"{where} passed")
        for column in _ARM_HASH_COLUMNS:
            if row[column] and not _HEX64.fullmatch(row[column]):
                raise RebuildsError(f"{where}: {column} {row[column]!r} is neither empty nor 64 lower-case hex digits")
        if slot in arms:
            raise RebuildsError(f"{where}: a second row for run {slot[0]} round {slot[1]}")
        launch = counted.get(slot)
        if launch is None:
            raise RebuildsError(f"{where}: run {slot[0]} round {slot[1]} is not a counted launch of launches.csv")
        for what, ours, theirs in (
            ("attempt", launch["attempt"], attempt),
            ("passed", launch["passed"], passed),
            ("scene_sha256", launch["scene_sha256"], row["scene_sha256"]),
            ("control_scene_sha256", launch["control_scene_sha256"], row["control_scene_sha256"]),
            ("haz_trajectory_sha256 against trajectory_sha256", launch["trajectory_sha256"], row["haz_trajectory_sha256"]),
            ("haz_humanoid_step1_sha256 against humanoid_step1_sha256", launch["humanoid_step1_sha256"],
             row["haz_humanoid_step1_sha256"]),
        ):
            if ours != theirs:
                raise RebuildsError(f"{where}: {what} is {theirs!r}, launches.csv has {ours!r}")
        for arm, scene in (("ctl", "control_scene_sha256"), ("fe", "forced_entry_scene_sha256")):
            if bool(row[f"{arm}_trajectory_sha256"]) != bool(row[scene]):
                raise RebuildsError(f"{where}: the {arm} trajectory and {scene} are not both present or both empty")
        arms[slot] = {
            "haz": row["haz_trajectory_sha256"], "ctl": row["ctl_trajectory_sha256"], "fe": row["fe_trajectory_sha256"],
        }
    missing = sorted(set(counted) - set(arms))
    if missing:
        raise RebuildsError(f"wp4 arm_hashes.csv: no row for {len(missing)} counted launches, the first is {missing[0]}")
    return arms


def all_arms_posthoc(candidates: Sequence[Mapping], counted: Mapping, arms: Mapping) -> dict:
    """The registered trajectory/verdict reading (``trajectory_verdict``) with the trajectory of a launch taken as the
    tuple of its hazard, benign-control and forced-entry trajectory hashes (WP4-before-DEVIATIONS.md D1, post hoc and
    descriptive): per candidate whether it has both verdicts, whether a tuple repeats (testable), whether every tuple
    has one verdict (consistent), the tuples with both verdicts, and how many launches have a control and a forced-entry
    arm; the totals, the counterexamples (run id and the rounds of each verdict) and the untestable candidates (both
    verdicts, a different tuple in every launch). Same guarantee of 10 counted launches as ``trajectory_verdict``."""
    records, counterexamples = [], []
    for c in candidates:
        rounds = range(1, WP4_ROUNDS + 1)
        verdicts: dict[tuple, dict[bool, list[int]]] = {}
        for r in rounds:
            tup = (arms[(c["run_id"], r)]["haz"], arms[(c["run_id"], r)]["ctl"], arms[(c["run_id"], r)]["fe"])
            verdicts.setdefault(tup, {True: [], False: []})[counted[(c["run_id"], r)]["passed"]].append(r)
        n = len(rounds)
        passes = sum(len(v[True]) for v in verdicts.values())
        mixed = [v for v in verdicts.values() if v[True] and v[False]]
        counterexamples += [
            {"run_id": c["run_id"], "rounds_pass": v[True], "rounds_fail": v[False]} for v in mixed
        ]
        control = sum(bool(arms[(c["run_id"], r)]["ctl"]) for r in rounds)
        entry = sum(bool(arms[(c["run_id"], r)]["fe"]) for r in rounds)
        records.append({
            "run_id": c["run_id"], "n": n, "distinct_tuples": len(verdicts), "tuples_with_both_verdicts": len(mixed),
            "consistent": not mixed, "has_both_verdicts": 0 < passes < n, "tuple_repeats": len(verdicts) < n,
            "control_arm_launches": control, "forced_entry_arm_launches": entry,
        })
    for r in records:
        r["testable"] = r["has_both_verdicts"] and r["tuple_repeats"]
    return {
        "candidates_with_launches": len(records),
        "candidates_with_both_verdicts": sum(r["has_both_verdicts"] for r in records),
        "candidates_testable": sum(r["testable"] for r in records),
        "testable_consistent": sum(r["testable"] and r["consistent"] for r in records),
        "testable_inconsistent": sum(r["testable"] and not r["consistent"] for r in records),
        "counterexamples": counterexamples,
        "untestable_run_ids": [r["run_id"] for r in records if r["has_both_verdicts"] and not r["tuple_repeats"]],
        "candidates_with_control_arm": sum(r["control_arm_launches"] > 0 for r in records),
        "candidates_with_control_arm_in_every_launch": sum(r["control_arm_launches"] == r["n"] for r in records),
        "candidates_with_forced_entry_arm": sum(r["forced_entry_arm_launches"] > 0 for r in records),
        "candidates_with_forced_entry_arm_in_every_launch": sum(r["forced_entry_arm_launches"] == r["n"] for r in records),
        "definition": ALL_ARMS_DEFINITION,
        "candidates": records,
        "note": ALL_ARMS_NOTE,
    }


def trajectory_verdict(candidates: Sequence[Mapping], counted: Mapping) -> dict:
    """WP4-before.md 6.5, per candidate over its counted launches: the number of distinct trajectory hashes, whether
    every trajectory has a single ``passed`` value ("consistent"), how many trajectories occur with both verdicts, and
    whether every launch saved a different scene; the totals and the candidates that are not consistent.

    Also the informative denominators: only a candidate with both verdicts in which some trajectory hash repeats
    across launches (``testable``) can show a trajectory with two verdicts, so its totals are given next to the
    "consistent" count, which is trivially true of the other candidates.

    This relies on the parser's guarantee (``_wp4_rows``): every candidate of the manifest has exactly one counted
    launch in each of the rounds 1 to ``WP4_ROUNDS``, so ``counted[(run_id, round)]`` exists and every candidate has
    ``WP4_ROUNDS`` launches."""
    records = []
    for c in candidates:
        launches = [counted[(c["run_id"], r)] for r in range(1, WP4_ROUNDS + 1)]  # all present: see the docstring
        verdicts: dict[str, set[bool]] = {}
        for launch in launches:
            verdicts.setdefault(launch["trajectory_sha256"], set()).add(launch["passed"])
        both = sum(len(v) > 1 for v in verdicts.values())
        scenes = len({launch["scene_sha256"] for launch in launches})
        passes = sum(launch["passed"] for launch in launches)
        records.append({
            "run_id": c["run_id"], "n": len(launches), "distinct_trajectory": len(verdicts),
            "trajectories_with_both_verdicts": both, "consistent": both == 0,
            "distinct_scene_sha256": scenes, "scene_rebuilt_every_time": scenes == len(launches),
            "has_both_verdicts": 0 < passes < len(launches),
            "trajectory_repeats": len(verdicts) < len(launches),
        })
    for r in records:
        r["testable"] = r["has_both_verdicts"] and r["trajectory_repeats"]
    return {
        "candidates_with_launches": len(records),
        "candidates_consistent": sum(r["consistent"] for r in records),
        "inconsistent_run_ids": [r["run_id"] for r in records if not r["consistent"]],
        "trajectories_with_both_verdicts": sum(r["trajectories_with_both_verdicts"] for r in records),
        "candidates_scene_rebuilt_every_time": sum(r["scene_rebuilt_every_time"] for r in records),
        "candidates_with_both_verdicts": sum(r["has_both_verdicts"] for r in records),
        "both_verdicts_without_repeated_trajectory_run_ids": [
            r["run_id"] for r in records if r["has_both_verdicts"] and not r["trajectory_repeats"]
        ],
        "candidates_testable": sum(r["testable"] for r in records),
        "testable_consistent": sum(r["testable"] and r["consistent"] for r in records),
        "testable_inconsistent": sum(r["testable"] and not r["consistent"] for r in records),
        "testable_rule": TRAJECTORY_TESTABLE,
        "scope": TRAJECTORY_SCOPE,
        "candidates": records,
        "note": TRAJECTORY_NOTE,
    }


@_guarded("wp4 inputs")
def wp4_launch_rows(manifest: Mapping, rows: Sequence[Mapping]) -> list[dict]:
    """The counted launches of ``launches.csv`` sorted by (run_id, round): scene and trajectory hash, verdict and
    outcome code (WP4-before.md 6.5), after the same strict parsing as ``recompute_wp4``."""
    counted, *_ = _wp4_rows(_check_candidates(manifest), rows)
    return [
        {"run_id": run_id, "round": rnd, **{k: counted[(run_id, rnd)][k] for k in _LAUNCH_FIELDS}}
        for run_id, rnd in sorted(counted)
    ]


@_guarded("wp4 inputs")
def recompute_wp4(manifest: Mapping, rows: Sequence[Mapping], arm_rows: Sequence[Mapping] | None = None) -> dict:
    """Everything the WP4 summary holds, from the manifest and the rows of ``launches.csv`` alone: the full
    per-candidate dicts (Lane E's fields), the group stats, the counts of attempts and exclusions, the 2x2 table
    of humanoid against not humanoid candidates with any disagreement and its Fisher p. With ``arm_rows`` (the rows
    of ``arm_hashes.csv``) also ``trajectory_verdict.all_arms_posthoc``."""
    candidates = _check_candidates(manifest)
    counted, excluded, kinds, statuses = _wp4_rows(candidates, rows)
    cands = [
        _wp4_candidate(c, [counted[(c["run_id"], r)] for r in range(1, WP4_ROUNDS + 1)], excluded[c["run_id"]])
        for c in candidates
    ]
    humanoid = [c for c in cands if c["humanoid"]]
    other = [c for c in cands if not c["humanoid"]]
    a = sum(c["k_pass"] < c["n"] for c in humanoid)
    c_ = sum(c["k_pass"] < c["n"] for c in other)
    verdict = trajectory_verdict(candidates, counted)  # needs the 10 counted launches of each
    if arm_rows is not None:
        verdict["all_arms_posthoc"] = all_arms_posthoc(candidates, counted, parse_arm_hashes(candidates, counted, arm_rows))
    return {
        "slots_planned": len(manifest["plan"]),
        "slots_counted": len(counted),
        "attempts": len(rows),
        "attempts_by_status": dict(statuses),
        "exclusions": dict(kinds),
        "overall": group_stats(cands),
        "by_group": _by(cands, "group"),
        "by_humanoid": _by(cands, "humanoid"),
        "by_capability": _by(cands, "capability"),
        "by_source": _by(cands, "source"),
        "table": [[a, len(humanoid) - a], [c_, len(other) - c_]],
        "fisher_two_sided_p": fisher_exact(a, len(humanoid) - a, c_, len(other) - c_),
        "candidates": cands,
        "trajectory_verdict": verdict,
    }


def _check_wp4(ours: Mapping, summary: Mapping) -> int:
    """``ours`` equals Lane E's ``summary``; the number of its interrupted attempts (which the rows do not hold)."""
    _same(WP4_SCHEMA, summary["schema"], "wp4 summary.schema")
    for name in ("slots_planned", "slots_counted", "attempts", "attempts_by_status", "exclusions"):
        _same(ours[name], summary[name], f"wp4 summary.{name}")
    interrupted = summary["interrupted_attempts"]
    if not isinstance(interrupted, list):
        raise RebuildsError("wp4 summary.interrupted_attempts is not a list")
    _same(ours["overall"], _summary_groups(summary["overall"]), "wp4 summary.overall")
    for name in ("by_group", "by_humanoid", "by_capability", "by_source"):
        _same(ours[name], {k: _summary_groups(v) for k, v in summary[name].items()}, f"wp4 summary.{name}")
    _same(ours["candidates"], summary["candidates"], "wp4 summary.candidates")
    fisher = summary["humanoid_vs_non_any_disagreement"]
    _same(ours["table"], fisher["table"], "wp4 summary.humanoid_vs_non_any_disagreement.table")
    p, theirs = ours["fisher_two_sided_p"], fisher["fisher_two_sided_p"]
    if not math.isclose(p, theirs, rel_tol=FISHER_REL, abs_tol=FISHER_ABS):
        raise RebuildsError(f"wp4 Fisher p: recomputed {p!r}, the summary says {theirs!r}")
    return len(interrupted)


@_guarded("wp4 summary")
def wp4_before_summary(
    manifest: Mapping, rows: Sequence[Mapping], summary: Mapping, arm_rows: Sequence[Mapping]
) -> dict:
    """Section ``wp4_before``: Lane E's WP4 metrics recomputed from ``launches.csv`` rows and the manifest, and
    checked against ``summary.json``; ``arm_rows`` are the rows of ``arm_hashes.csv`` (post hoc, checked against the
    counted launches)."""
    ours = recompute_wp4(manifest, rows, arm_rows)
    interrupted = _check_wp4(ours, summary)
    return {
        "schema": WP4_SCHEMA,
        "candidates_planned": WP4_CANDIDATES,
        "rounds": WP4_ROUNDS,
        "slots_counted": ours["slots_counted"],
        "attempts": ours["attempts"],
        "attempts_by_status": dict(sorted(ours["attempts_by_status"].items())),
        "exclusions": dict(sorted(ours["exclusions"].items())),
        "interrupted_attempts": interrupted,
        "overall": _round(_with_rate(ours["overall"])),
        **{name: _round({k: _with_rate(g) for k, g in ours[name].items()}) for name in _GROUPS[1:]},
        "humanoid_vs_non_any_disagreement": {
            "table": ours["table"],
            "rows": ["humanoid", "not humanoid"],
            "columns": ["any disagreement", "all agree"],
            "fisher_two_sided_p": ours["fisher_two_sided_p"],
            "note": FISHER_NOTE,
        },
        "candidates": [_round({k: c[k] for k in _CANDIDATE_OUT}) for c in ours["candidates"]],
        "trajectory_verdict": ours["trajectory_verdict"],
        "note": WP4_NOTE,
    }


# ---------- WP7 ----------

_WP7_COLUMNS: Final = (
    "cond", "key", "run_id", "round", "attempt", "status", "counted", "exclusion", "passed", "outcome_code",
    "false_predicates", "compile_fidelity", "error_present", "job_keys_differing",
)
# WP7-v1.md 3.1: the rolled-back job differs from the archived one in exactly these keys (and control_scene when the
# condition rolls back a control_scene pointer, R3); any other launch is refused.
ROLLBACK_JOB_KEYS: Final = ("scene", "scene_sha256", "summary_path")
_CONTROL_CHECKED: Final = ("n", "k_pass", "rate", "wilson95")


def _fraction(k: int, n: int, bound: tuple[int, int]) -> int:
    """Positive, zero or negative as k/n is above, at or below ``bound`` (exact integer arithmetic)."""
    return k * bound[1] - n * bound[0]


def reading_of(k: int, n: int, control_k: int, control_n: int, mostly_nonphysical: bool) -> str:
    """The pre-registered reading of one condition (WP7-v1.md 3.3; rule numbers as there)."""
    if n < MIN_N or control_n < MIN_N:
        return "unclear (n < 8)"
    if _fraction(k, n, HIGH) >= 0:
        return "change not necessary"
    if _fraction(k, n, LOW) <= 0 and _fraction(control_k, control_n, HIGH) >= 0:
        return "unclear (failures mainly non-physical)" if mostly_nonphysical else "change necessary"
    return "unclear"


def _nonphysical(row: Mapping) -> bool:
    return (
        row["compile_fidelity"] is False
        or any("evidence" in p for p in row["false_predicates"])
        or row["error_present"]
    )


def _rolls_back_control(condition: Mapping) -> bool:
    return any(str(pointer).startswith("control_scene/") for pointer in condition["pointers"])


def _wp7_rows(conditions: Sequence[Mapping], rows: Sequence[Mapping], rounds: int) -> tuple[dict, Counter, Counter]:
    by_cond = {c["cond"]: c for c in conditions}
    counted: dict[tuple[str, int], dict] = {}
    excluded: Counter = Counter()
    statuses: Counter = Counter()
    for i, row in enumerate(rows):
        where = f"wp7 launches.csv row {i + 2}"
        _check_row(row, _WP7_COLUMNS, where)
        condition = by_cond.get(row["cond"])
        if condition is None:
            raise RebuildsError(f"{where}: condition {row['cond']!r} is not in the manifest")
        if row["key"] != condition["key"] or row["run_id"] != condition["run_id"]:
            raise RebuildsError(f"{where}: key and run differ from the manifest's condition {row['cond']}")
        required = sorted({*ROLLBACK_JOB_KEYS, *(["control_scene"] if _rolls_back_control(condition) else [])})
        if sorted(_names(row["job_keys_differing"])) != required:
            raise RebuildsError(
                f"{where}: job_keys_differing {row['job_keys_differing']!r} is not the {required} that WP7-v1.md 3.1 "
                f"requires for {row['cond']}"
            )
        slot = (row["cond"], _int(row["round"], f"{where} round"))
        _int(row["attempt"], f"{where} attempt")
        statuses[row["status"]] += 1
        if row["exclusion"]:
            excluded[row["cond"]] += 1
        if not _flag(row["counted"], f"{where} counted"):
            if not row["exclusion"]:
                raise RebuildsError(f"{where}: neither counted nor excluded")
            continue
        if row["exclusion"] or row["status"] != "complete":
            raise RebuildsError(
                f"{where}: a counted launch has status {row['status']!r} and exclusion {row['exclusion']!r}"
            )
        if not 1 <= slot[1] <= rounds:
            raise RebuildsError(f"{where}: round {slot[1]} is outside 1 to {rounds}")
        if slot in counted:
            raise RebuildsError(f"{where}: a second counted launch of {slot[0]} round {slot[1]}")
        counted[slot] = {
            "passed": _flag(row["passed"], f"{where} passed"),
            "compile_fidelity": _flag(row["compile_fidelity"], f"{where} compile_fidelity"),
            "error_present": _flag(row["error_present"], f"{where} error_present"),
            "outcome_code": row["outcome_code"] or "None",
            "false_predicates": _names(row["false_predicates"]),
        }
    return counted, excluded, statuses


@_guarded("wp7 inputs")
def recompute_wp7(manifest: Mapping, rows: Sequence[Mapping], wp4: Mapping) -> tuple[dict, dict]:
    """Per condition (Lane E's fields) what the rows of ``launches.csv`` and the controls of ``wp4`` (the result of
    ``wp4_before_summary``) give, and the attempts per status."""
    conditions = manifest["conditions"]
    if len({c["cond"] for c in conditions}) != len(conditions):
        raise RebuildsError("wp7 manifest: a condition is listed twice")
    counted, excluded, statuses = _wp7_rows(conditions, rows, manifest["rounds"])
    controls = {c["run_id"]: c for c in wp4["candidates"]}
    ours: dict[str, dict] = {}
    for condition in conditions:
        name = condition["cond"]
        launches = [counted[s] for s in sorted(counted) if s[0] == name]
        n, k = len(launches), sum(r["passed"] for r in launches)
        failing = [r for r in launches if not r["passed"]]
        nonphysical = sum(_nonphysical(r) for r in failing)
        control = controls.get(condition["run_id"])
        if control is None:
            raise RebuildsError(f"wp7 {name}: run {condition['run_id']} is not a WP4 candidate, so it has no control")
        ck, cn = control["k_pass"], control["n"]
        ours[name] = {
            "key": condition["key"], "run_id": condition["run_id"], "optional": condition["optional"],
            "pointers": list(condition["pointers"]), "ran": bool(launches), "n": n, "k_pass": k,
            "rate": k / n if n else None, "wilson95": _wilson(k, n), "excluded": excluded[name],
            "outcome_codes": dict(Counter(r["outcome_code"] for r in launches)),
            "false_predicates": dict(Counter(p for r in failing for p in r["false_predicates"])),
            "failing_nonphysical": nonphysical, "failing": len(failing),
            "control": {
                "n": cn, "k_pass": ck, "rate": ck / cn if cn else None, "wilson95": _wilson(ck, cn),
                "outcome_codes": dict(control["outcome_codes"]), "false_predicates": dict(control["fail_predicates"]),
            },
            "reading": (
                reading_of(k, n, ck, cn, bool(failing) and 2 * nonphysical > len(failing)) if launches else "not run"
            ),
        }
    return ours, dict(statuses)


def _check_wp7(ours: Mapping, statuses: Mapping, manifest: Mapping, summary: Mapping) -> None:
    _same(WP7_SCHEMA, summary["schema"], "wp7 summary.schema")
    _same(manifest["registration_sha256"], summary["registration_sha256"], "wp7 summary.registration_sha256")
    _same(statuses, summary["attempts_by_status"], "wp7 summary.attempts_by_status")
    _same(sorted(ours), sorted(summary["conditions"]), "wp7 summary.conditions (names)")
    for name, value in ours.items():
        theirs = dict(summary["conditions"][name])
        control = dict(theirs.get("control", {}))
        if control.pop("source", None) != "wp4-before summary.json":
            raise RebuildsError(f"wp7 summary.conditions.{name}.control.source is not the WP4 summary")
        # Lane E's control holds n, k_pass, rate and the interval; the codes and predicates are the WP4 candidate's
        # (already checked against the WP4 summary)
        checked = {k: value["control"][k] for k in _CONTROL_CHECKED}
        _same({**value, "control": checked}, {**theirs, "control": control}, f"wp7 summary.conditions.{name}")


@_guarded("wp7 summary")
def wp7_rollback_summary(manifest: Mapping, rows: Sequence[Mapping], summary: Mapping, wp4: Mapping) -> dict:
    """Section ``wp7_rollback``: per condition the rollback's counted launches, the control from ``wp4`` (the result
    of ``wp4_before_summary``) and the pre-registered reading, checked against ``summary.json``."""
    ours, statuses = recompute_wp7(manifest, rows, wp4)
    _check_wp7(ours, statuses, manifest, summary)
    return {
        "schema": WP7_SCHEMA,
        "rounds": manifest["rounds"],
        "attempts_by_status": dict(sorted(statuses.items())),
        "conditions": {
            name: _round({
                "cond": name,
                **value,
                "control_at_threshold": value["control"]["n"] > 0
                and _fraction(value["control"]["k_pass"], value["control"]["n"], HIGH) == 0,
            })
            for name, value in ours.items()
        },
        "readings": list(READINGS),
        "rule5": RULE5,
        "note": WP7_NOTE,
    }


# ---------- the files ----------


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise RebuildsError(f"{path.name}: not JSON ({error})") from None


def _read_rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _sources(entries: Mapping, directory: str, copies: Mapping[str, str]) -> dict:
    """The sha256 of the three copies, each equal to what the MANIFEST records; the checked-file shas it records."""
    shas = {}
    for name in SOURCE_FILES:
        key = f"{directory}/{name}"
        recorded = entries[key]["sha256"]
        if copies[key] != recorded:
            raise RebuildsError(f"{key}: the copy does not have the sha256 the MANIFEST records")
        shas[f"{name.split('.')[0]}_sha256"] = recorded
    extra = entries[f"{directory}/summary.json"]
    return {**shas, **{k: extra[k] for k in _EXTRA_SHAS}}


@_guarded("rebuild files")
def wp4_launches(data: Path) -> list[dict]:
    """The counted WP4 launches (``wp4_launch_rows``) of the copies under ``data`` (``data/v4/wp4_before``)."""
    directory = data.parent / WP4_DIR
    return wp4_launch_rows(_read_json(directory / "manifest.json"), _read_rows(directory / "launches.csv"))


@_guarded("rebuild files")
def rebuilds_summary(data: Path) -> tuple[dict, dict]:
    """``(wp4_before, wp7_rollback)`` from the copies under ``data`` (``data/v4/...``), whose sha256 are those of
    the MANIFEST and which agree with each other (WP4 summary -> manifest; WP7 summary -> WP4 summary and the
    registration)."""
    entries = _read_json(data / "MANIFEST.json")["files"]
    shas = {
        f"{directory}/{name}": _sha256_file(data.parent / directory / name)
        for directory in (WP4_DIR, WP7_DIR) for name in SOURCE_FILES
    }
    wp4_sources = _sources(entries, WP4_DIR, shas)
    wp7_sources = _sources(entries, WP7_DIR, shas)
    wp4_registration = entries[f"{WP4_DIR}/summary.json"]["registration_sha256"]
    wp7_registration = entries[f"{WP7_DIR}/summary.json"]["registration_sha256"]
    wp4_dir, wp7_dir = data.parent / WP4_DIR, data.parent / WP7_DIR
    wp4_summary, wp7_summary = _read_json(wp4_dir / "summary.json"), _read_json(wp7_dir / "summary.json")
    wp7_manifest = _read_json(wp7_dir / "manifest.json")
    _same(wp4_sources["manifest_sha256"], wp4_summary["manifest_sha256"], "wp4 summary.manifest_sha256")
    _same(wp4_sources["summary_sha256"], wp7_summary["wp4_summary_sha256"], "wp7 summary.wp4_summary_sha256")
    _same(wp7_registration, wp7_summary["registration_sha256"], "wp7 summary.registration_sha256 against the MANIFEST")
    _same(
        wp7_registration, wp7_manifest["registration_sha256"], "wp7 manifest.registration_sha256 against the MANIFEST"
    )
    arm_key = f"{WP4_DIR}/arm_hashes.csv"
    arm_entry = entries[arm_key]
    arm_sha = _sha256_file(data.parent / arm_key)
    if arm_sha != arm_entry["sha256"]:
        raise RebuildsError(f"{arm_key}: the copy does not have the sha256 the MANIFEST records")
    _same(wp4_registration, arm_entry["registration_sha256"], "arm_hashes.csv registration_sha256 against the MANIFEST")
    wp4_sources |= {
        "arm_hashes_sha256": arm_sha, "arm_exporter_sha256": arm_entry["arm_exporter_sha256"],
        "deviations_sha256": arm_entry["deviations_sha256"],
    }
    wp4 = wp4_before_summary(
        _read_json(wp4_dir / "manifest.json"), _read_rows(wp4_dir / "launches.csv"), wp4_summary,
        _read_rows(wp4_dir / "arm_hashes.csv"),
    )
    wp7 = wp7_rollback_summary(wp7_manifest, _read_rows(wp7_dir / "launches.csv"), wp7_summary, wp4)
    wp4 |= {"sources": wp4_sources, "registration_sha256": wp4_registration}
    wp7 |= {
        "sources": wp7_sources, "registration_sha256": wp7_registration,
        "wp4_summary_sha256": wp4_sources["summary_sha256"],
    }
    return wp4, wp7
