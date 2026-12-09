"""WP4 "after the fix" (Lane E, registration ``WP4-after.md``): ``review_v1.json`` key ``wp4_after`` and section P.

The same 70 archived PASS candidates as WP4 "before the fix", each rebuilt from its archived job and run 10 times on
the two frozen runtimes with Lane C's scene-file-order fix switched on (job field ``scene_file_order`` =
``canonical-v1``), and the before/after comparison of registration section 6:

* 6.1 mechanism: a candidate is "rebuild-deterministic" when, over its counted launches, the trajectories of all its
  arms taken together (hazard, benign control, forced entry) are one (T = 1) and the saved scenes of all its arms are
  one (S = 1). The hazard arm alone does not count (the fc7cad case). Per candidate S, T and T per arm; the humanoid
  first steps per arm; whether the after trajectory is one of the before ones, arm by arm (descriptive);
  "trajectory decides the verdict" for both batches over all arms (and, as a cross-reference to table H' only, the
  hazard arm alone).
* 6.2 stability (self-consistency, flips, majority) and 6.3 agreement with the archive, reported apart.
* 6.4 the paired comparison (flip 2x2 and exact McNemar; delta a and delta c with a paired candidate bootstrap),
  descriptive only.
* 6.5 the side-by-side table, flips by group, the candidates that flipped before the fix, non-humanoid candidates
  with a failing launch after it; 6.6 the pre-written reading (not a test).

Everything is recomputed from the copies: the after batch from ``data/v4/wp4_after/launches.csv`` and
``manifest-after.json``, the before batch from A2's ``data/v4/wp4_before`` copies (``launches.csv``, ``manifest.json``
and the per-arm ``arm_hashes.csv``, the same per-arm hashes compare.py computed from the before evidence). The result
is checked against Lane E's ``summary.json`` (every field but ``written_at``) and ``compare.json`` (every field but
``written_at``, including each of its 700 ``before_launches`` rows against the before copies): integers and strings
exactly, reals within ``TOLERANCE`` (Lane E rounds to 4 places, McNemar's p to 6). Any difference raises
``Wp4AfterError`` (``analysis.review_v1`` re-raises it as ``ReviewError``).

Semantics follow Lane E's ``tools/summarize.py`` (after) and ``tools/compare.py``: a counted launch is the first
complete attempt of a (candidate, round) slot without an exclusion; the bootstrap seed is 20261113 for both batches
(so the before column's intervals can differ from table H, seed 20261106, in the fourth place); per-candidate rates
are not rounded before averaging. Reals are rounded to 6 places in the output (the macros round again).

On the after batch the registration's checks of section 3.2 that the launch table can show are made again: every
attempt carries the switch, every counted launch ran on the fixed checkout of its source with the switch check
``ok``, and its ``build.log`` lines (``fix_log_lines``) name exactly the scenes of its arms with the saved scene's
sha256.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Final

from analysis.rebuilds_v4 import (
    _HEX64,
    RebuildsError,
    _check_candidates,
    _check_row,
    _flag,
    _int,
    _names,
    _read_json,
    _read_rows,
    _round,
    _same,
    _wilson,
    _wp4_rows,
    parse_arm_hashes,
)
from analysis.stats import exact_mcnemar, fisher_exact

CANDIDATES: Final = 70
ROUNDS: Final = 10
BOOT_N: Final = 10000
BOOT_SEED: Final = 20261113  # WP4-after.md 6.2 and 6.4
SUMMARY_SCHEMA: Final = "isarc27-wp4-after-summary/v1"
COMPARE_SCHEMA: Final = "isarc27-wp4-compare/v1"
MANIFEST_SCHEMA: Final = "isarc27-wp4-after-manifest/v1"
VARIANT: Final = "all_rounds"  # section 8 (N = 5) was not used: compare.json must hold only this variant

AFTER_DIR: Final = "data/v4/wp4_after"
BEFORE_DIR: Final = "data/v4/wp4_before"
AFTER_FILES: Final = ("summary.json", "compare.json", "launches.csv", "manifest-after.json")
BEFORE_FILES: Final = ("launches.csv", "manifest.json", "arm_hashes.csv")
_EXTRA_SHAS: Final = (
    "registration_sha256", "before_registration_sha256", "run_info_sha256", "summarizer_sha256",
    "compare_tool_sha256", "done_report_sha256", "c0_report_sha256", "deviations_sha256", "deviations_through",
    "c0_note_sha256",
)

SWITCH: Final = {"scene_file_order": "canonical-v1"}  # WP4-after.md 3.2 item 5
SCENE_PATHS: Final = {  # WP4-after.md 3.2 item 7: build.log path -> the launch's scene column
    "Assets/SceneLabV3/Scenes/episode.unity": "scene_sha256",
    "Assets/SceneLabV3/Scenes/control.unity": "control_scene_sha256",
    "Assets/SceneLabV3/Scenes/forced_entry.unity": "forced_entry_scene_sha256",
}
WORKTREE_OF_SOURCE: Final = {"s31": "rc3", "site": "site"}  # WP4-after.md 3.1
EXCLUSIONS: Final = ("suite_timeout", "unity_crash", "harness_defect", "switch_check", "incomplete_other",
                     "suite_failure")  # summarize.py's categories; "refused" stops the batch (section 5)
MAJORITY: Final = ("PASS", "FAIL", "TIE")
TOLERANCE: Final = 5e-5

READINGS: Final = {  # WP4-after.md 6.6, the registration's words (translated) and its own label
    "effective": ("修复有效", "all 70 candidates rebuild-deterministic (6.1) and no candidate with a flip (6.2)"),
    "partly effective": (
        "修复部分有效",
        "fewer candidates with a flip than before the fix, but not 0; or some candidates still not "
        "rebuild-deterministic. Reported as it is; for each candidate that is not rebuild-deterministic the cause is "
        "written only where it was found",
    ),
    "ineffective": ("修复无效", "the number of candidates with a flip is not lower than before the fix"),
}
READING_CHECK: Final = (
    "Lane A's check, not registration text: the three readings are tested separately and exactly one must apply "
    "(effective: every candidate rebuild-deterministic and no flip; partly effective: fewer flips than before but not "
    "0, or some candidate not rebuild-deterministic; ineffective: flips not fewer than before). The registration "
    "gives no order for a case where two apply, so such a case stops the analysis for the PM instead of being decided "
    "here"
)
DETERMINISTIC_DEFINITION: Final = (
    "WP4-after.md 6.1: rebuild-deterministic = over the counted launches of the candidate, one tuple of the "
    "trajectory sha256 of all its arms together (hazard, benign control, forced entry; T = 1) and one tuple of the "
    "saved scene sha256 of all its arms (S = 1); the hazard arm alone (T_haz = 1) does not count"
)
SCOPE_NOTE: Final = (
    "rebuild-deterministic holds for this machine and this runtime only: 10 identical rebuilds here say nothing "
    "about another machine (WP4-after.md 6.6)"
)
CAUSE_NOTE: Final = (
    "cause not investigated (原因没查, R184). The only statement the data allow: S = 1, the saved scene files of all "
    "arms are byte-identical across the counted launches, so the different trajectories come from loading the scene "
    "or from the runtime, not from the order of objects in the scene file"
)
DECIDES_NOTE: Final = (
    "WP4-after.md 6.1: testable = the candidate has both verdicts and some trajectory (all arms together) repeats; "
    "a counterexample is a repeated trajectory seen with both verdicts. The before/after comparison uses all arms; "
    "the hazard-arm-only numbers are a cross-reference to table H' only. With 0 testable candidates the check cannot "
    "be made: it is not testable, and is never written as \"holds\""
)
PAIRED_NOTE: Final = (
    "WP4-after.md 6.4: paired by candidate (70 pairs), two-sided, descriptive only, no correction for multiple "
    "comparisons; exact McNemar = binomial test (p = 0.5) on the discordant cells; delta a = mean(a_i) - mean(a_i0), "
    "delta c = mean(c_i) - mean(c_i0), 95% percentile interval of a paired candidate bootstrap (10000 draws, seed "
    "20261113, before and after of a candidate drawn together)"
)
SEPARATE_NOTE: Final = (
    "WP4-after.md 6.6: stability (6.2, the verdict no longer flips between rebuilds) and agreement with the archive "
    "(6.3) are reported apart; the fix fixes one order, which need not be the archived one (section 10)"
)
C0_NOTE: Final = (
    "WP4-after.md 3.3 and section 10: the after-the-fix rates hold for the two frozen runtimes with the fix "
    "cherry-picked; applying them to v4 runs also needs C0's \"default equals v3\" report, which Lane E's "
    "EXECUTION-NOTE-E-C0.md cites as passed"
)

_AFTER_COLUMNS: Final = (
    "run_id", "round", "attempt", "source", "capability", "group", "humanoid", "task_id", "candidate_id",
    "started_at", "ended_at", "status", "counted", "exclusion", "passed", "verdict_match", "outcome_code",
    "outcome_matches_archive", "false_predicates", "predicates_differing", "safety_violation", "control_passed",
    "error_present", "suite_failure", "suite_rc", "incomplete_reason", "scene_sha256", "control_scene_sha256",
    "spec_sha256", "trajectory_sha256", "humanoid_step1_sha256", "joint_order", "telemetry_identical_to_archive",
    "suite_seconds", "worker_seconds", "unit", "dir", "forced_entry_scene_sha256", "control_trajectory_sha256",
    "forced_entry_trajectory_sha256", "control_humanoid_step1_sha256", "fix_commit", "fix_switch", "switch_check",
    "fix_log_lines",
)
_HASH_COLUMNS: Final = (
    "scene_sha256", "control_scene_sha256", "forced_entry_scene_sha256", "trajectory_sha256",
    "control_trajectory_sha256", "forced_entry_trajectory_sha256", "humanoid_step1_sha256",
    "control_humanoid_step1_sha256",
)
_ATTRIBUTES: Final = ("source", "capability", "group", "humanoid", "task_id", "candidate_id")
_GROUPINGS: Final = (("by_group", "group"), ("by_source", "source"), ("by_humanoid", "humanoid"),
                     ("by_capability", "capability"))
# summary.json candidate fields (summarize.py) and compare.json per-candidate fields (compare.py)
_SUMMARY_CANDIDATE: Final = (
    "run_id", "source", "task_id", "capability", "group", "humanoid", "seed", "n", "k_pass", "agreement", "majority",
    "k_strict", "k_outcome", "outcome_codes", "fail_predicates", "distinct_scene_sha256", "S", "T", "T_haz", "T_ctl",
    "T_fe", "distinct_control_humanoid_step1", "rebuild_deterministic", "self_consistency", "has_flip",
    "distinct_trajectory", "distinct_humanoid_step1", "telemetry_identical_to_archive", "excluded",
)
_COMPARE_CANDIDATE: Final = (
    "n", "k", "a", "c", "flip", "k_pass", "agreement", "self_consistency", "majority", "k_strict", "k_outcome",
    "excluded", "S", "T", "T_haz", "T_ctl", "T_fe", "step1_haz", "step1_ctl", "deterministic", "rebuild_deterministic",
)
_SUMMARY_KEYS: Final = frozenset({
    "schema", "written_at", "manifest_sha256", "slots_planned", "rounds_seen", "attempts", "attempts_by_status",
    "exclusions", "interrupted_attempts", "slots_counted", "overall", "by_group", "by_humanoid", "by_capability",
    "by_source", "humanoid_vs_non_any_disagreement", "trajectory_decides_verdict", "majority_fail", "candidates",
})
_COMPARE_KEYS: Final = frozenset({
    "schema", "written_at", "inputs", "after_rounds", "before", "paired", "per_candidate", "after",
    "after_trajectory_among_before", "paired_used", "before_flip_candidates", "non_humanoid_after_any_fail",
    "after_majority_fail", "before_launches",
})
_BEFORE_LAUNCH_KEYS: Final = frozenset({
    "run_id", "round", "attempt", "passed", "strict", "outcome_match", "scene", "haz", "ctl", "fe", "haz_step1",
    "ctl_step1", "fe_step1",
})


class Wp4AfterError(ValueError):
    """The WP4-after files are inconsistent, break a rule of the registration, or differ from Lane E's results."""


def _wrap(function: Callable) -> Callable:
    """Re-raise the shared parsers' ``RebuildsError`` (and a missing key or a malformed value) as ``Wp4AfterError``."""

    def inner(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except RebuildsError as error:
            raise Wp4AfterError(str(error)) from None
        except KeyError as error:
            raise Wp4AfterError(f"wp4_after: no key {error.args[0]!r}") from None
        except (TypeError, IndexError, AttributeError) as error:
            raise Wp4AfterError(f"wp4_after: malformed input ({error!r})") from None

    inner.__name__, inner.__doc__ = function.__name__, function.__doc__
    return inner


# ---------- parsing ----------


def _fix_lines(value: str, where: str) -> dict[str, str]:
    """``fix_log_lines``: a JSON list of {path, sha_before, sha_after}, each path once; path -> sha_after."""
    try:
        lines = json.loads(value)
    except ValueError:
        raise Wp4AfterError(f"{where}: fix_log_lines is not JSON") from None
    if not isinstance(lines, list):
        raise Wp4AfterError(f"{where}: fix_log_lines is not a list")
    out: dict[str, str] = {}
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"path", "sha_before", "sha_after"}:
            raise Wp4AfterError(f"{where}: a fix_log_lines entry is not {{path, sha_before, sha_after}}")
        if line["path"] in out:
            raise Wp4AfterError(f"{where}: fix_log_lines names {line['path']} twice")
        out[line["path"]] = line["sha_after"]
    return out


def parse_after(manifest: Mapping, rows: Sequence[Mapping]) -> dict:
    """The after batch's ``launches.csv`` rows, parsed strictly: the counted launches by (run_id, round), the
    exclusions per candidate and per kind, the attempts per status and the rounds seen. The candidates are the
    manifest's; each counted launch has the switch on (3.2 items 5 and 7) and ran on its source's fixed checkout."""
    if manifest["schema"] != MANIFEST_SCHEMA:
        raise Wp4AfterError(f"manifest-after.json: schema {manifest['schema']!r}, not {MANIFEST_SCHEMA}")
    candidates = _check_candidates(manifest)
    commits = {source: manifest["worktrees"][tree]["commit"] for source, tree in WORKTREE_OF_SOURCE.items()}
    by_id = {c["run_id"]: c for c in candidates}
    counted: dict[tuple[str, int], dict] = {}
    excluded: Counter = Counter()
    kinds: Counter = Counter()
    statuses: Counter = Counter()
    rounds: set[int] = set()
    for i, row in enumerate(rows):
        where = f"wp4-after launches.csv row {i + 2}"
        _check_row(row, _AFTER_COLUMNS, where)
        candidate = by_id.get(row["run_id"])
        if candidate is None:
            raise Wp4AfterError(f"{where}: run {row['run_id']!r} is not a candidate of the manifest")
        for column in _ATTRIBUTES:
            if row[column] != str(candidate[column]):
                raise Wp4AfterError(f"{where}: {column} {row[column]!r} differs from the manifest's {candidate[column]!r}")
        slot = (row["run_id"], _int(row["round"], f"{where} round"))
        attempt = _int(row["attempt"], f"{where} attempt")
        rounds.add(slot[1])
        statuses[row["status"]] += 1
        if row["status"] == "refused":
            raise Wp4AfterError(f"{where}: a refused launch stops the batch (WP4-after.md section 5)")
        try:
            switch = json.loads(row["fix_switch"])
        except ValueError:
            switch = None
        if switch != SWITCH:
            raise Wp4AfterError(f"{where}: fix_switch {row['fix_switch']!r} is not {SWITCH} (WP4-after.md 3.2 item 5)")
        if row["exclusion"]:
            if row["exclusion"] not in EXCLUSIONS:
                raise Wp4AfterError(f"{where}: exclusion {row['exclusion']!r} is not one of {EXCLUSIONS}")
            kinds[row["exclusion"]] += 1
            excluded[row["run_id"]] += 1
        if not _flag(row["counted"], f"{where} counted"):
            if not row["exclusion"]:
                raise Wp4AfterError(f"{where}: neither counted nor excluded")
            continue
        if row["exclusion"] or row["status"] != "complete":
            raise Wp4AfterError(
                f"{where}: a counted launch has status {row['status']!r} and exclusion {row['exclusion']!r}"
            )
        if not 1 <= slot[1] <= ROUNDS:
            raise Wp4AfterError(f"{where}: round {slot[1]} is outside 1 to {ROUNDS}")
        if slot in counted:
            raise Wp4AfterError(f"{where}: a second counted launch of run {slot[0]} round {slot[1]}")
        if row["switch_check"] != "ok":
            raise Wp4AfterError(f"{where}: a counted launch has switch_check {row['switch_check']!r}, not 'ok'")
        if row["fix_commit"] != commits[row["source"]]:
            raise Wp4AfterError(
                f"{where}: fix_commit {row['fix_commit']!r} is not the {WORKTREE_OF_SOURCE[row['source']]} checkout "
                f"{commits[row['source']]} of the manifest"
            )
        for column in _HASH_COLUMNS:
            if row[column] and not _HEX64.fullmatch(row[column]):
                raise Wp4AfterError(f"{where}: {column} {row[column]!r} is neither empty nor 64 lower-case hex digits")
        for column in ("scene_sha256", "trajectory_sha256"):
            if not row[column]:
                raise Wp4AfterError(f"{where}: a counted launch has no {column}")
        for scene, trajectory in (("control_scene_sha256", "control_trajectory_sha256"),
                                  ("forced_entry_scene_sha256", "forced_entry_trajectory_sha256")):
            if bool(row[scene]) != bool(row[trajectory]):
                raise Wp4AfterError(f"{where}: {trajectory} and {scene} are not both present or both empty")
        lines = _fix_lines(row["fix_log_lines"], where)
        arms = {path: row[column] for path, column in SCENE_PATHS.items() if row[column]}
        if lines != arms:
            raise Wp4AfterError(
                f"{where}: the build.log switch lines {sorted(lines.items())} are not the saved scenes of the "
                f"launch's arms {sorted(arms.items())} (WP4-after.md 3.2 item 7)"
            )
        counted[slot] = {
            "attempt": attempt,
            "passed": _flag(row["passed"], f"{where} passed"),
            "strict": _flag(row["verdict_match"], f"{where} verdict_match"),
            "outcome_match": _flag(row["outcome_matches_archive"], f"{where} outcome_matches_archive"),
            "telemetry_identical_to_archive": _flag(
                row["telemetry_identical_to_archive"], f"{where} telemetry_identical_to_archive"
            ),
            "outcome_code": row["outcome_code"] or "None",
            "false_predicates": _names(row["false_predicates"]),
            "scene": (row["scene_sha256"], row["control_scene_sha256"], row["forced_entry_scene_sha256"]),
            "haz": row["trajectory_sha256"], "ctl": row["control_trajectory_sha256"],
            "fe": row["forced_entry_trajectory_sha256"],
            "haz_step1": row["humanoid_step1_sha256"], "ctl_step1": row["control_humanoid_step1_sha256"],
        }
    for run_id in by_id:
        got = sorted(r for (i, r) in counted if i == run_id)
        if got != list(range(1, ROUNDS + 1)):
            raise Wp4AfterError(f"wp4-after launches.csv: run {run_id} has counted rounds {got}, not 1 to {ROUNDS}")
    return {"candidates": candidates, "counted": counted, "excluded": excluded, "kinds": kinds,
            "statuses": statuses, "rounds": sorted(rounds), "attempts": len(rows)}


def parse_before(manifest: Mapping, rows: Sequence[Mapping], arm_rows: Sequence[Mapping]) -> dict:
    """The before batch (A2's copies): the counted launches of ``launches.csv`` with every arm's hashes from
    ``arm_hashes.csv`` (checked against the counted launches by ``rebuilds_v4.parse_arm_hashes``), and the
    exclusions per candidate."""
    candidates = _check_candidates(manifest)
    counted, excluded, kinds, statuses = _wp4_rows(candidates, rows)
    parse_arm_hashes(candidates, counted, arm_rows)  # strict, and the same launches as launches.csv
    arms = {(row["run_id"], int(row["round"])): row for row in arm_rows}
    launches = {}
    for slot, launch in counted.items():
        arm = arms[slot]
        launches[slot] = {
            "attempt": launch["attempt"], "passed": launch["passed"], "strict": launch["verdict_match"],
            "outcome_match": launch["outcome_matches_archive"],
            "scene": (arm["scene_sha256"], arm["control_scene_sha256"], arm["forced_entry_scene_sha256"]),
            "haz": arm["haz_trajectory_sha256"], "ctl": arm["ctl_trajectory_sha256"],
            "fe": arm["fe_trajectory_sha256"], "haz_step1": arm["haz_humanoid_step1_sha256"],
            "ctl_step1": arm["ctl_humanoid_step1_sha256"], "fe_step1": arm["fe_humanoid_step1_sha256"],
        }
    return {"candidates": candidates, "counted": launches, "excluded": excluded, "kinds": kinds,
            "statuses": statuses, "attempts": len(rows)}


# ---------- per candidate ----------


def _trajectory(launch: Mapping) -> tuple[str, str, str]:
    return launch["haz"], launch["ctl"], launch["fe"]


def candidate_record(candidate: Mapping, launches: Sequence[Mapping], excluded: int) -> dict:
    """Every per-candidate item of sections 6.1-6.3 over the counted ``launches`` of one candidate (the union of
    summarize.py's and compare.py's fields)."""
    n = len(launches)
    k = sum(x["passed"] for x in launches)
    trajectories = {_trajectory(x) for x in launches}
    scenes = {x["scene"] for x in launches}
    deterministic = n > 0 and len(trajectories) == 1 and len(scenes) == 1
    step1_haz = len({x["haz_step1"] for x in launches if x["haz_step1"]})
    step1_ctl = len({x["ctl_step1"] for x in launches if x["ctl_step1"]})
    return {
        "run_id": candidate["run_id"], "source": candidate["source"], "task_id": candidate["task_id"],
        "capability": candidate["capability"], "group": candidate["group"], "humanoid": candidate["humanoid"],
        "seed": candidate["seed"], "n": n, "k": k, "k_pass": k,
        "a": k / n, "agreement": k / n, "c": max(k, n - k) / n, "self_consistency": max(k, n - k) / n,
        "flip": 0 < k < n, "has_flip": 0 < k < n,
        "majority": "PASS" if 2 * k > n else ("FAIL" if 2 * k < n else "TIE"),
        "k_strict": sum(x["strict"] for x in launches), "k_outcome": sum(x["outcome_match"] for x in launches),
        "outcome_codes": dict(Counter(x.get("outcome_code", "None") for x in launches)),
        "fail_predicates": dict(Counter(p for x in launches if not x["passed"] for p in x.get("false_predicates", []))),
        "distinct_scene_sha256": len({x["scene"][0] for x in launches}),
        "S": len(scenes), "T": len(trajectories),
        "T_haz": len({x["haz"] for x in launches}),
        "T_ctl": len({x["ctl"] for x in launches if x["ctl"]}),
        "T_fe": len({x["fe"] for x in launches if x["fe"]}),
        "distinct_trajectory": len({x["haz"] for x in launches}),
        "step1_haz": step1_haz, "distinct_humanoid_step1": step1_haz,
        "step1_ctl": step1_ctl, "distinct_control_humanoid_step1": step1_ctl,
        "deterministic": deterministic, "rebuild_deterministic": deterministic,
        "telemetry_identical_to_archive": sum(x.get("telemetry_identical_to_archive", False) for x in launches),
        "excluded": excluded,
        "trajectories": sorted(trajectories),
    }


def candidate_records(parsed: Mapping) -> list[dict]:
    """``candidate_record`` of every candidate of a parsed batch, in the manifest's order."""
    return [
        candidate_record(c, [parsed["counted"][(c["run_id"], r)] for r in range(1, ROUNDS + 1)],
                         parsed["excluded"][c["run_id"]])
        for c in parsed["candidates"]
    ]


# ---------- group metrics ----------


@lru_cache(maxsize=None)
def _bootstrap(values: tuple[float, ...]) -> tuple[float, float]:
    """Percentile bootstrap 95% of the mean of ``values`` as Lane E: seed ``BOOT_SEED``, ``BOOT_N`` replicates, each
    the mean of ``len(values)`` draws with replacement; the 2.5th and 97.5th of the sorted replicates."""
    rng = random.Random(BOOT_SEED)
    boots = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(BOOT_N))
    return boots[int(0.025 * BOOT_N)], boots[int(0.975 * BOOT_N) - 1]


def group_stats(cands: Sequence[Mapping]) -> dict:
    """The group metrics of sections 6.1-6.3 (summarize.py's ``group_stats``, the one definition for both batches)."""
    n = sum(c["n"] for c in cands)
    k = sum(c["k_pass"] for c in cands)
    excluded = sum(c["excluded"] for c in cands)
    rates = tuple(c["agreement"] for c in cands)
    consistency = tuple(c["self_consistency"] for c in cands)
    any_disagreement = sum(c["k_pass"] < c["n"] for c in cands)
    flips = sum(c["has_flip"] for c in cands)
    deterministic = sum(c["rebuild_deterministic"] for c in cands)
    majority = Counter(c["majority"] for c in cands)
    strict = sum(c["k_strict"] for c in cands)
    outcome = sum(c["k_outcome"] for c in cands)
    return {
        "candidates": len(cands), "candidates_with_launches": len(cands),
        "rebuild_deterministic": deterministic, "rebuild_deterministic_wilson95": _wilson(deterministic, len(cands)),
        "candidates_with_flip": flips, "share_with_flip_wilson95": _wilson(flips, len(cands)),
        "macro_self_consistency": sum(consistency) / len(consistency),
        "macro_self_consistency_boot95": list(_bootstrap(consistency)) if len(cands) >= 2 else None,
        "launches_counted": n, "launches_pass": k,
        "pooled_agreement": k / n, "pooled_agreement_wilson95": _wilson(k, n),
        "macro_agreement": sum(rates) / len(rates),
        "macro_agreement_boot95": list(_bootstrap(rates)) if len(cands) >= 2 else None,
        "candidates_all_agree": len(cands) - any_disagreement, "candidates_any_disagreement": any_disagreement,
        "share_any_disagreement": any_disagreement / len(cands),
        "share_any_disagreement_wilson95": _wilson(any_disagreement, len(cands)),
        "majority": {m: majority[m] for m in MAJORITY},
        "strict_verdict_match": strict, "strict_verdict_match_rate": strict / n,
        "outcome_code_agree": outcome,
        "excluded_launches": excluded, "sensitivity_agreement_excluded_as_disagree": k / (n + excluded),
    }


def _groups(cands: Sequence[Mapping]) -> dict:
    out = {"overall": group_stats(cands)}
    for name, key in _GROUPINGS:
        values = sorted({c[key] for c in cands}, key=str)
        out[name] = {str(v): group_stats([c for c in cands if c[key] == v]) for v in values}
    return out


def decides(cands: Sequence[Mapping], launches: Mapping, key: Callable[[Mapping], object]) -> dict:
    """"Trajectory decides the verdict" (WP4-after.md 6.1): testable = both verdicts and some ``key`` repeats;
    counterexample = a repeated ``key`` seen with both verdicts."""
    testable, counter = [], []
    for c in cands:
        rs = [launches[(c["run_id"], r)] for r in range(1, ROUNDS + 1)]
        if len({x["passed"] for x in rs}) < 2:
            continue
        seen: dict[object, set[bool]] = defaultdict(set)
        count: Counter = Counter()
        for x in rs:
            seen[key(x)].add(x["passed"])
            count[key(x)] += 1
        repeated = [t for t, m in count.items() if m > 1]
        if repeated:
            testable.append(c["run_id"])
            if any(len(seen[t]) > 1 for t in repeated):
                counter.append(c["run_id"])
    return {"testable": len(testable), "counterexamples": len(counter), "testable_ids": sorted(testable),
            "counterexample_ids": sorted(counter)}


def _decides_both(cands: Sequence[Mapping], launches: Mapping) -> dict:
    return {"decides_all_arms": decides(cands, launches, _trajectory),
            "decides_hazard_only": decides(cands, launches, lambda x: x["haz"])}


def paired(before: Sequence[Mapping], after: Sequence[Mapping]) -> dict:
    """Section 6.4 over the candidates paired by run id: the flip 2x2 table, the exact McNemar p and delta a, delta c
    with the paired bootstrap interval."""
    by_id = {c["run_id"]: c for c in before}
    pairs = [(by_id[c["run_id"]], c) for c in after]
    table = Counter((b["flip"], a["flip"]) for b, a in pairs)
    b_cell, c_cell = table[(True, False)], table[(False, True)]
    da = tuple(a["a"] - b["a"] for b, a in pairs)
    dc = tuple(a["c"] - b["c"] for b, a in pairs)
    return {
        "candidates_paired": len(pairs),
        "flip_table": {"before_flip_after_flip": table[(True, True)], "before_flip_after_none": b_cell,
                       "before_none_after_flip": c_cell, "before_none_after_none": table[(False, False)]},
        "mcnemar_exact_p": exact_mcnemar(b_cell, c_cell),
        "delta_a": sum(da) / len(da), "delta_a_boot95": list(_bootstrap(da)),
        "delta_c": sum(dc) / len(dc), "delta_c_boot95": list(_bootstrap(dc)),
    }


def readings_that_apply(flips_before: int, flips_after: int, deterministic: int, candidates: int) -> list[str]:
    """Each reading of WP4-after.md 6.6 whose condition holds, tested on its own (no order between them)."""
    conditions = {
        "effective": deterministic == candidates and flips_after == 0,
        "partly effective": 0 < flips_after < flips_before or deterministic < candidates,
        "ineffective": flips_after >= flips_before,
    }
    return [name for name in READINGS if conditions[name]]


def reading_of(flips_before: int, flips_after: int, deterministic: int, candidates: int) -> str:
    """The pre-written reading of WP4-after.md 6.6 (not a test). Exactly one reading must apply
    (``READING_CHECK``); if two do, the registration does not say which wins, so this raises for the PM."""
    applying = readings_that_apply(flips_before, flips_after, deterministic, candidates)
    if len(applying) != 1:
        raise Wp4AfterError(
            f"WP4-after.md 6.6: {applying or 'no reading'} apply at once (flips {flips_before} -> {flips_after}, "
            f"{deterministic}/{candidates} rebuild-deterministic); the registration gives no order, so this goes to "
            "the PM rather than being decided here"
        )
    return applying[0]


# ---------- the comparison with Lane E ----------


def _with_zero_majority(theirs: Mapping) -> Mapping:
    majority = theirs.get("majority")
    if not isinstance(majority, Mapping):
        return theirs
    return {**theirs, "majority": {**{m: 0 for m in MAJORITY}, **majority}}


def _check(ours: object, theirs: object, where: str) -> None:
    try:
        _same(ours, theirs, where)
    except RebuildsError as error:
        raise Wp4AfterError(str(error).replace("the summary", "Lane E")) from None


def _check_groups(ours: Mapping, theirs: Mapping, where: str) -> None:
    _check(ours["overall"], _with_zero_majority(theirs["overall"]), f"{where}.overall")
    for name, _ in _GROUPINGS:
        _check(ours[name], {k: _with_zero_majority(v) for k, v in theirs[name].items()}, f"{where}.{name}")


def _keys(doc: Mapping, expected: frozenset, where: str) -> None:
    if set(doc) != expected:
        raise Wp4AfterError(f"{where}: keys {sorted(doc)} are not the expected {sorted(expected)}")


def check_summary(ours: Mapping, summary: Mapping, manifest_sha: str) -> None:
    """Every field of Lane E's ``summary.json`` but ``written_at`` against the recomputation."""
    _keys(summary, _SUMMARY_KEYS, "wp4-after summary.json")
    after, cands = ours["parsed"], ours["after_records"]
    _check(SUMMARY_SCHEMA, summary["schema"], "summary.schema")
    _check(manifest_sha, summary["manifest_sha256"], "summary.manifest_sha256")
    _check(len(after["candidates"]) * ROUNDS, summary["slots_planned"], "summary.slots_planned")
    _check(after["rounds"], summary["rounds_seen"], "summary.rounds_seen")
    _check(after["attempts"], summary["attempts"], "summary.attempts")
    _check(dict(after["statuses"]), summary["attempts_by_status"], "summary.attempts_by_status")
    _check(dict(after["kinds"]), summary["exclusions"], "summary.exclusions")
    _check(len(after["counted"]), summary["slots_counted"], "summary.slots_counted")
    if not isinstance(summary["interrupted_attempts"], list):
        raise Wp4AfterError("summary.interrupted_attempts is not a list")
    _check_groups(ours["after_groups_summary"], summary, "summary")
    fisher = summary["humanoid_vs_non_any_disagreement"]
    _check(ours["fisher"]["table"], fisher["table"], "summary.humanoid_vs_non_any_disagreement.table")
    _check(ours["fisher"]["p"], fisher["fisher_two_sided_p"], "summary.humanoid_vs_non_any_disagreement.p")
    decided = ours["after_decides"]
    _check({"all_arms": decided["decides_all_arms"], "hazard_arm_only": decided["decides_hazard_only"]},
           summary["trajectory_decides_verdict"], "summary.trajectory_decides_verdict")
    majority_fail = [{k: c[k] for k in ("run_id", "task_id", "capability", "group", "k_pass", "n", "fail_predicates")}
                     for c in cands if c["majority"] == "FAIL"]
    _check(majority_fail, summary["majority_fail"], "summary.majority_fail")
    _check([{k: c[k] for k in _SUMMARY_CANDIDATE} for c in cands], summary["candidates"], "summary.candidates")


def _among_before(before: Mapping, after: Mapping) -> bool | None:
    if after["T"] != 1:
        return None
    return after["trajectories"][0] in set(before["trajectories"])


def check_compare(ours: Mapping, compare: Mapping, inputs: Mapping[str, str]) -> None:
    """Every field of Lane E's ``compare.json`` but ``written_at`` against the recomputation; ``inputs`` are the
    sha256 of the four copies it must name."""
    _keys(compare, _COMPARE_KEYS, "wp4-after compare.json")
    _check(COMPARE_SCHEMA, compare["schema"], "compare.schema")
    _check(dict(inputs), compare["inputs"], "compare.inputs")
    _check(ROUNDS, compare["after_rounds"], "compare.after_rounds")
    _check(VARIANT, compare["paired_used"], "compare.paired_used")
    for name in ("before", "paired", "per_candidate", "after_trajectory_among_before"):
        if set(compare[name]) != {VARIANT}:
            raise Wp4AfterError(f"compare.{name}: variants {sorted(compare[name])}, not only {VARIANT!r} "
                                "(a section 8 reduction is not handled here)")
    for batch, key in (("after", "after"), ("before", "before")):
        theirs = compare[key] if batch == "after" else compare[key][VARIANT]
        _check_groups(ours[f"{batch}_groups"], theirs, f"compare.{batch}")
        for name in ("decides_all_arms", "decides_hazard_only"):
            _check(ours[f"{batch}_decides"][name], theirs[name], f"compare.{batch}.{name}")
        extra = set(theirs) - {"overall", *(n for n, _ in _GROUPINGS), "decides_all_arms", "decides_hazard_only"}
        if extra:
            raise Wp4AfterError(f"compare.{batch}: unexpected keys {sorted(extra)}")
    _check(ours["paired"], compare["paired"][VARIANT], "compare.paired")
    rows = ours["per_candidate"]
    _check(rows, compare["per_candidate"][VARIANT], "compare.per_candidate")
    among = Counter(str(r["after_trajectory_among_before"]) for r in rows.values())
    _check(dict(among), compare["after_trajectory_among_before"][VARIANT], "compare.after_trajectory_among_before")
    _check({i: r for i, r in rows.items() if r["before"]["flip"]}, compare["before_flip_candidates"],
           "compare.before_flip_candidates")
    _check({i: r for i, r in rows.items() if not r["humanoid"] and r["after"]["k"] < r["after"]["n"]},
           compare["non_humanoid_after_any_fail"], "compare.non_humanoid_after_any_fail")
    _check([{"run_id": i, "task_id": r["task_id"], "capability": r["capability"],
             "before_k_n": [r["before"]["k"], r["before"]["n"]], "after_k_n": [r["after"]["k"], r["after"]["n"]]}
            for i, r in rows.items() if r["after"]["majority"] == "FAIL"],
           compare["after_majority_fail"], "compare.after_majority_fail")
    launches = ours["before_parsed"]["counted"]
    theirs = compare["before_launches"]
    if not isinstance(theirs, list) or len(theirs) != len(launches):
        raise Wp4AfterError(f"compare.before_launches: not a list of the {len(launches)} counted before launches")
    for i, row in enumerate(theirs):
        where = f"compare.before_launches[{i}]"
        if not isinstance(row, Mapping):
            raise Wp4AfterError(f"{where}: not an object")
        _keys(row, _BEFORE_LAUNCH_KEYS, where)
        launch = launches.get((row["run_id"], row["round"]))
        if launch is None:
            raise Wp4AfterError(f"{where}: run {row['run_id']} round {row['round']} is not a counted before launch")
        mine = {"run_id": row["run_id"], "round": row["round"], **launch, "scene": list(launch["scene"])}
        _check(mine, row, where)
    order = [(r["run_id"], r["round"]) for r in theirs]
    if order != sorted(launches):
        raise Wp4AfterError("compare.before_launches: not each counted before launch once, sorted by run and round")


# ---------- the section ----------


def _compare_row(candidate: Mapping, before: Mapping, after: Mapping) -> dict:
    return {
        "group": candidate["group"], "source": candidate["source"], "humanoid": candidate["humanoid"],
        "capability": candidate["capability"], "task_id": candidate["task_id"],
        "before": {k: before[k] for k in _COMPARE_CANDIDATE}, "after": {k: after[k] for k in _COMPARE_CANDIDATE},
        "after_trajectory_among_before": _among_before(before, after),
    }


def recompute(before_manifest: Mapping, before_rows: Sequence[Mapping], arm_rows: Sequence[Mapping],
              after_manifest: Mapping, after_rows: Sequence[Mapping]) -> dict:
    """Both batches from the parsed copies: per candidate, the group metrics, "trajectory decides the verdict", the
    paired comparison and compare.py's per-candidate rows."""
    if after_manifest["candidates"] != before_manifest["candidates"]:
        raise Wp4AfterError("manifest-after.json: its candidates are not those of the before manifest (section 2)")
    before = parse_before(before_manifest, before_rows, arm_rows)
    after = parse_after(after_manifest, after_rows)
    before_cands, after_cands = candidate_records(before), candidate_records(after)
    # compare.py takes the candidates sorted by run id (the bootstrap draws depend on the order), summarize.py in
    # the manifest's order
    before_sorted = sorted(before_cands, key=lambda c: c["run_id"])
    after_sorted = sorted(after_cands, key=lambda c: c["run_id"])
    humanoid = [c for c in after_cands if c["humanoid"]]
    other = [c for c in after_cands if not c["humanoid"]]
    a = sum(c["k_pass"] < c["n"] for c in humanoid)
    c_ = sum(c["k_pass"] < c["n"] for c in other)
    return {
        "parsed": after, "before_parsed": before,
        "before_records": before_cands, "after_records": after_cands,
        "after_groups_summary": _groups(after_cands),
        "before_groups": _groups(before_sorted), "after_groups": _groups(after_sorted),
        "before_decides": _decides_both(before["candidates"], before["counted"]),
        "after_decides": _decides_both(after["candidates"], after["counted"]),
        "paired": paired(before_sorted, after_sorted),
        "per_candidate": {
            m["run_id"]: _compare_row(m, b, x) for m, b, x in zip(after["candidates"], before_cands, after_cands,
                                                                  strict=True)
        },
        "fisher": {"table": [[a, len(humanoid) - a], [c_, len(other) - c_]],
                   "p": fisher_exact(a, len(humanoid) - a, c_, len(other) - c_)},
    }


_TABLE_RECORD: Final = (
    "run_id", "source", "task_id", "capability", "group", "humanoid", "n", "k_pass", "majority", "k_strict",
    "k_outcome", "outcome_codes", "fail_predicates", "S", "T", "T_haz", "T_ctl", "T_fe", "step1_haz", "step1_ctl",
    "rebuild_deterministic", "self_consistency", "has_flip", "telemetry_identical_to_archive", "excluded",
)
_SHORT: Final = ("n", "k_pass", "S", "T", "T_haz", "T_ctl", "T_fe", "has_flip", "rebuild_deterministic")


def _output_groups(groups: Mapping) -> dict:
    def rate(g: Mapping) -> dict:
        return {**g, "outcome_code_agree_rate": g["outcome_code_agree"] / g["launches_counted"]}

    return {"overall": rate(groups["overall"]),
            **{name: {k: rate(g) for k, g in groups[name].items()} for name, _ in _GROUPINGS}}


def section(ours: Mapping) -> dict:
    """The ``wp4_after`` section from a checked recomputation (before rounding)."""
    after, rows = ours["parsed"], ours["per_candidate"]
    before_by = {c["run_id"]: c for c in ours["before_records"]}
    after_groups, before_groups = ours["after_groups"], ours["before_groups"]
    flips_before = before_groups["overall"]["candidates_with_flip"]
    flips_after = after_groups["overall"]["candidates_with_flip"]
    deterministic = after_groups["overall"]["rebuild_deterministic"]
    reading = reading_of(flips_before, flips_after, deterministic, len(after["candidates"]))
    candidates = []
    for c in ours["after_records"]:
        b = before_by[c["run_id"]]
        candidates.append({
            **{k: c[k] for k in _TABLE_RECORD},
            "before": {k: b[k] for k in _SHORT},
            "after_trajectory_among_before": rows[c["run_id"]]["after_trajectory_among_before"],
        })
    not_deterministic = [c for c in candidates if not c["rebuild_deterministic"]]
    among = Counter(r["after_trajectory_among_before"] for r in rows.values())
    worktrees = {source: tree for source, tree in WORKTREE_OF_SOURCE.items()}
    return {
        "schema": SUMMARY_SCHEMA,
        "compare_schema": COMPARE_SCHEMA,
        "candidates_planned": len(after["candidates"]),
        "rounds": ROUNDS,
        "slots_counted": len(after["counted"]),
        "attempts": after["attempts"],
        "attempts_by_status": dict(sorted(after["statuses"].items())),
        "exclusions": dict(sorted(after["kinds"].items())),
        "before_attempts": ours["before_parsed"]["attempts"],
        "before_exclusions": dict(sorted(ours["before_parsed"]["kinds"].items())),
        "fix": {"switch": dict(SWITCH), "checkout_of_source": worktrees},
        "before": {**_output_groups(before_groups), **ours["before_decides"]},
        "after": {**_output_groups(after_groups), **ours["after_decides"]},
        "paired": {**ours["paired"], "note": PAIRED_NOTE},
        "flips_by_group": {
            g: {"before": before_groups["by_group"][g]["candidates_with_flip"],
                "after": after_groups["by_group"][g]["candidates_with_flip"]}
            for g in after_groups["by_group"]
        },
        "deterministic": {
            "before": before_groups["overall"]["rebuild_deterministic"], "after": deterministic,
            "candidates": len(after["candidates"]), "not_deterministic": len(not_deterministic),
            "not_deterministic_run_ids": [c["run_id"] for c in not_deterministic],
            "not_deterministic_all_scene_identical": all(c["S"] == 1 for c in not_deterministic),
            "definition": DETERMINISTIC_DEFINITION, "scope": SCOPE_NOTE, "cause": CAUSE_NOTE,
        },
        "after_trajectory_among_before": {
            "same": among[True], "different": among[False], "not_applicable_T_above_1": among[None],
        },
        "before_flip_run_ids": [i for i, r in rows.items() if r["before"]["flip"]],
        "majority_fail_after": [c["run_id"] for c in candidates if c["majority"] == "FAIL"],
        "non_humanoid_after_any_fail": [c["run_id"] for c in candidates if not c["humanoid"] and c["k_pass"] < c["n"]],
        "humanoid_vs_non_any_disagreement": {
            "table": ours["fisher"]["table"], "rows": ["humanoid", "not humanoid"],
            "columns": ["any disagreement", "all agree"], "fisher_two_sided_p": ours["fisher"]["p"],
            "note": "descriptive, kept for parity with WP4-before.md 6.4 (summary.json)",
        },
        "reading": {
            "reading": reading, "label": READINGS[reading][0], "rule": READINGS[reading][1], "check": READING_CHECK,
            "flips_before": flips_before, "flips_after": flips_after, "deterministic": deterministic,
            "candidates": len(after["candidates"]),
        },
        "decides_note": DECIDES_NOTE,
        "separate_note": SEPARATE_NOTE,
        "c0_note": C0_NOTE,
        "candidates": candidates,
    }


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@_wrap
def wp4_after_section(
    before_manifest: Mapping, before_rows: Sequence[Mapping], arm_rows: Sequence[Mapping], after_manifest: Mapping,
    after_rows: Sequence[Mapping], summary: Mapping, compare: Mapping, inputs: Mapping[str, str],
) -> dict:
    """The ``wp4_after`` section (rounded, without ``sources``) from the parsed files: recomputed, then checked against
    Lane E's ``summary`` and ``compare``; ``inputs`` are the sha256 compare.json must name (its ``inputs``)."""
    ours = recompute(before_manifest, before_rows, arm_rows, after_manifest, after_rows)
    check_summary(ours, summary, inputs["after_manifest"])
    check_compare(ours, compare, inputs)
    return _round(section(ours))


@_wrap
def wp4_after_summary(data: Path) -> dict:
    """Section ``wp4_after`` from the copies under ``data`` (``data/v4/wp4_after`` and ``data/v4/wp4_before``), whose
    sha256 must be those the MANIFEST records, recomputed and checked against Lane E's summary and comparison."""
    entries = _read_json(data / "MANIFEST.json")["files"]
    root = data.parent
    shas = {}
    for directory, names in ((AFTER_DIR, AFTER_FILES), (BEFORE_DIR, BEFORE_FILES)):
        for name in names:
            key = f"{directory}/{name}"
            sha = _sha256_file(root / key)
            if sha != entries[key]["sha256"]:
                raise Wp4AfterError(f"{key}: the copy does not have the sha256 the MANIFEST records")
            shas[key] = sha
    after_entry = entries[f"{AFTER_DIR}/summary.json"]
    for name in AFTER_FILES[1:]:  # one export: every copy carries the same provenance
        other = entries[f"{AFTER_DIR}/{name}"]
        if any(other.get(k) != after_entry.get(k) for k in _EXTRA_SHAS):
            raise Wp4AfterError(f"{AFTER_DIR}/{name}: its MANIFEST provenance differs from summary.json's")
    before_registration = entries[f"{BEFORE_DIR}/launches.csv"]["registration_sha256"]
    if after_entry["before_registration_sha256"] != before_registration:
        raise Wp4AfterError("wp4_after: the before registration is not the one of the before copies")
    after_dir, before_dir = root / AFTER_DIR, root / BEFORE_DIR
    after_manifest = _read_json(after_dir / "manifest-after.json")
    if after_manifest["registration"]["sha256"] != after_entry["registration_sha256"]:
        raise Wp4AfterError("manifest-after.json: names another registration than the MANIFEST records")
    out = wp4_after_section(
        _read_json(before_dir / "manifest.json"), _read_rows(before_dir / "launches.csv"),
        _read_rows(before_dir / "arm_hashes.csv"), after_manifest, _read_rows(after_dir / "launches.csv"),
        _read_json(after_dir / "summary.json"), _read_json(after_dir / "compare.json"),
        {
            "after_launches_csv": shas[f"{AFTER_DIR}/launches.csv"],
            "after_manifest": shas[f"{AFTER_DIR}/manifest-after.json"],
            "before_launches_csv": shas[f"{BEFORE_DIR}/launches.csv"],
            "before_manifest": shas[f"{BEFORE_DIR}/manifest.json"],
        },
    )
    out["sources"] = {
        **{f"{name.split('.')[0].replace('-', '_')}_sha256": shas[f"{AFTER_DIR}/{name}"] for name in AFTER_FILES},
        **{f"before_{name.split('.')[0]}_sha256": shas[f"{BEFORE_DIR}/{name}"] for name in BEFORE_FILES},
        **{k: after_entry[k] for k in _EXTRA_SHAS},
        "checkouts": {tree: after_manifest["worktrees"][tree]["commit"] for tree in WORKTREE_OF_SOURCE.values()},
    }
    out["registration_sha256"] = after_entry["registration_sha256"]
    return out


@_wrap
def wp4_after_launch_rows(data: Path) -> list[dict]:
    """The counted after launches, sorted by (run_id, round), with every arm's scene and trajectory hash."""
    directory = data.parent / AFTER_DIR
    parsed = parse_after(_read_json(directory / "manifest-after.json"), _read_rows(directory / "launches.csv"))
    return [{"run_id": run_id, "round": rnd, **parsed["counted"][(run_id, rnd)]}
            for run_id, rnd in sorted(parsed["counted"])]


# ---------- Markdown ----------

HASH_DIGITS: Final = 12
LAUNCHES_FILE: Final = f"{AFTER_DIR}/launches.csv"
_PRIME: Final = ("", "′", "″", "‴", "⁗")


def wp4_after_launches_md(data: Path) -> str:
    """``data/derived/wp4_after_launches.md``: the counted after launches, one row each, hashes shortened."""
    launches = wp4_after_launch_rows(data)

    def short(value: str) -> str:
        return value[:HASH_DIGITS] if value else "---"

    out = ["# WP4 \"after the fix\": the counted launches", "",
           f"{len(launches)} counted launches, one row per (run_id, round), sorted by run_id and round. Descriptive "
           "(WP4-after.md 6.1): each launch's saved scenes and trajectories of every arm (hazard, benign control, "
           "forced entry; --- when the candidate has no such arm), its verdict and outcome code. The summary is "
           "`wp4_after` in `review_v1.json` and section P of `review_v1_tables.md`. Hashes are shortened to their "
           f"first {HASH_DIGITS} hex digits; the full hashes are in `{LAUNCHES_FILE}`.", ""]
    out.append(_md_table(
        ["run_id", "round", "attempt", "scene", "control scene", "forced-entry scene", "hazard trajectory",
         "control trajectory", "forced-entry trajectory", "passed", "outcome_code"],
        [[x["run_id"], x["round"], x["attempt"], *(short(s) for s in x["scene"]), short(x["haz"]), short(x["ctl"]),
          short(x["fe"]), x["passed"], x["outcome_code"]] for x in launches],
    ))
    return "\n".join(out) + "\n"


def _md_table(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    from analysis.review_v1 import _md  # review_v1 imports this module

    return _md(header, rows)


def _kn(k: int, n: int) -> str:
    return f"{k}/{n}"


def _ci3(rate: float, ci: Sequence[float] | None) -> str:
    if ci is None:
        return f"{rate:.3f}"
    if ci[0] == ci[1]:
        return f"{rate:.3f} (k/n only)"
    return f"{rate:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _count_ci(k: int, n: int, ci: Sequence[float] | None) -> str:
    return f"{k}/{n}" + ("" if ci is None else f" [{ci[0]:.3f}, {ci[1]:.3f}]")


def _decided(d: Mapping) -> str:
    text = f"{d['testable']} / {d['counterexamples']}"
    if d["counterexample_ids"]:
        text += f" ({', '.join(d['counterexample_ids'])})"
    return text


def _short_id(run_id: str) -> str:
    return run_id.split("-", 1)[1][:8]


def wp4_after_tables_md(doc: Mapping) -> list[str]:
    """Section P of ``review_v1_tables.md``: P (before and after side by side, 6.1-6.4, 6.6), P' (by group), P'' (the
    candidates that flipped before the fix, 6.5), P''' (the candidates that are not rebuild-deterministic, R184) and
    P'''' (every candidate)."""
    b, a = doc["before"], doc["after"]
    bo, ao = b["overall"], a["overall"]
    src = doc["sources"]
    paired_ = doc["paired"]
    reading = doc["reading"]
    det = doc["deterministic"]
    title = 'WP4 "after the fix"'
    checkouts = ", ".join(f"{tree} {commit[:8]}" for tree, commit in src["checkouts"].items())
    out = ["", f"## P. {title}: the same 70 candidates rebuilt with the scene file order fixed", "",
           f"Registration WP4-after.md (sha256 {src['registration_sha256']}; deviations C1-{src['deviations_through']}"
           f" at export time, {src['deviations_sha256'][:16]}...). The {doc['candidates_planned']} archived PASS "
           f"candidates of table H, each rebuilt {doc['rounds']} times on the two frozen runtimes with Lane C's fix "
           f"cherry-picked ({checkouts}) and the job field `scene_file_order` = `canonical-v1` in every launch "
           f"({ao['launches_counted']} counted launches, {doc['attempts']} attempts). Both columns are recomputed "
           "from the launch tables (before: A2's copies with the per-arm hashes) and checked against Lane E's "
           "summary.json and compare.json. Descriptive.", ""]
    rows = [
        ["Counted launches (excluded, not counted)", f"{bo['launches_counted']} ({bo['excluded_launches']})",
         f"{ao['launches_counted']} ({ao['excluded_launches']})"],
        ["6.1 Rebuild-deterministic candidates (all arms: T = 1 and S = 1) [Wilson 95]",
         _count_ci(bo["rebuild_deterministic"], bo["candidates"], bo["rebuild_deterministic_wilson95"]),
         _count_ci(ao["rebuild_deterministic"], ao["candidates"], ao["rebuild_deterministic_wilson95"])],
        ["6.2 Candidates with a flip (0 < k < n) [Wilson 95]",
         _count_ci(bo["candidates_with_flip"], bo["candidates"], bo["share_with_flip_wilson95"]),
         _count_ci(ao["candidates_with_flip"], ao["candidates"], ao["share_with_flip_wilson95"])],
        ["6.2 Macro self-consistency mean(c_i) [bootstrap 95]",
         _ci3(bo["macro_self_consistency"], bo["macro_self_consistency_boot95"]),
         _ci3(ao["macro_self_consistency"], ao["macro_self_consistency_boot95"])],
        ["6.2 Majority PASS/FAIL/TIE", "/".join(str(bo["majority"][m]) for m in MAJORITY),
         "/".join(str(ao["majority"][m]) for m in MAJORITY)],
        ["6.3 Pass/launches, pooled agreement with the archive [Wilson 95]",
         f"{bo['launches_pass']}/{bo['launches_counted']} {_ci3(bo['pooled_agreement'], bo['pooled_agreement_wilson95'])}",
         f"{ao['launches_pass']}/{ao['launches_counted']} {_ci3(ao['pooled_agreement'], ao['pooled_agreement_wilson95'])}"],
        ["6.3 Macro agreement mean(a_i) [bootstrap 95]", _ci3(bo["macro_agreement"], bo["macro_agreement_boot95"]),
         _ci3(ao["macro_agreement"], ao["macro_agreement_boot95"])],
        ["6.3 Candidates with any disagreement", _kn(bo["candidates_any_disagreement"], bo["candidates"]),
         _kn(ao["candidates_any_disagreement"], ao["candidates"])],
        ["6.3 Strict verdict match", _kn(bo["strict_verdict_match"], bo["launches_counted"]),
         _kn(ao["strict_verdict_match"], ao["launches_counted"])],
        ["6.3 Outcome-code agreement", _kn(bo["outcome_code_agree"], bo["launches_counted"]),
         _kn(ao["outcome_code_agree"], ao["launches_counted"])],
        ["6.3 Sensitivity (excluded launches counted as disagreements)",
         f"{bo['sensitivity_agreement_excluded_as_disagree']:.3f}",
         f"{ao['sensitivity_agreement_excluded_as_disagree']:.3f}"],
        ["6.1 Trajectory decides the verdict, all arms: testable / counterexamples", _decided(b["decides_all_arms"]),
         _decided(a["decides_all_arms"]) + (" (not testable)" if a["decides_all_arms"]["testable"] == 0 else "")],
    ]
    out.append(_md_table(["Measure (WP4-after.md section)", "Before the fix", "After the fix"], rows))

    def kinds(counts: Mapping[str, int]) -> str:
        return ", ".join(f"{k} {v}" for k, v in counts.items()) or "none"

    out += ["", f"Excluded launches by kind (not counted; WP4-after.md section 5): before {kinds(doc['before_exclusions'])} "
            f"({doc['before_attempts']} attempts); after {kinds(doc['exclusions'])} ({doc['attempts']} attempts). By "
            f"candidate: column Excluded of table P{_PRIME[4]}; by group: table P{_PRIME[1]}."]
    if any(cell.endswith("(k/n only)") for row in rows for cell in row[1:]):
        out += ["", "(k/n only): every candidate of the group has the same rate, so the bootstrap interval is a single "
                "point and no interval is given; read the counts."]
    table = paired_["flip_table"]
    among = doc["after_trajectory_among_before"]
    hb = b["decides_hazard_only"]
    out += ["",
            f"Reading (6.6, written before the data, not a test): **{reading['label']}** (the fix is "
            f"{reading['reading']}): {reading['rule']}. Here: candidates with a flip {reading['flips_before']} -> "
            f"{reading['flips_after']}; {reading['candidates'] - reading['deterministic']} of {reading['candidates']} "
            f"candidates are not rebuild-deterministic (table P{_PRIME[3]}). {reading['check']}.", "",
            f"Stability and agreement with the archive, apart ({doc['separate_note']}): after the fix "
            f"{ao['candidates'] - ao['candidates_with_flip']} of {ao['candidates']} candidates have one verdict in "
            f"every launch (stable) and {ao['candidates_all_agree']} of {ao['candidates']} agree with the archive in "
            f"every launch; majority FAIL after the fix: {', '.join(doc['majority_fail_after']) or 'none'}.", "",
            f"Scope: {det['scope']}.", "",
            f"Paired comparison (6.4), descriptive only: of {paired_['candidates_paired']} candidates, "
            f"{table['before_flip_after_none']} flipped before and not after, {table['before_none_after_flip']} the "
            f"other way, {table['before_flip_after_flip']} both, {table['before_none_after_none']} neither; exact "
            f"McNemar p = {paired_['mcnemar_exact_p']:.6f}. Delta a = {paired_['delta_a']:+.4f} "
            f"[{paired_['delta_a_boot95'][0]:.4f}, {paired_['delta_a_boot95'][1]:.4f}], delta c = "
            f"{paired_['delta_c']:+.4f} [{paired_['delta_c_boot95'][0]:.4f}, {paired_['delta_c_boot95'][1]:.4f}]. "
            f"{paired_['note']}.", "",
            f"Trajectory decides the verdict: {doc['decides_note']}."
            + (" After the fix no candidate has both verdicts, so it is not testable." if a["decides_all_arms"]["testable"]
               == 0 and ao["candidates_with_flip"] == 0 else "")
            + f" Hazard arm only, as a cross-reference to table "
            f"H{_PRIME[1]}: before {_decided(hb)}, after {_decided(a['decides_hazard_only'])}.", "",
            f"After the fix, the one trajectory tuple of a candidate is, arm by arm and byte by byte, one of its 10 "
            f"before tuples for {among['same']} candidates, none of them for {among['different']}, and the question "
            f"does not apply to {among['not_applicable_T_above_1']} (T > 1); descriptive only (6.1).", "",
            f"Non-humanoid candidates with a failing launch after the fix (6.5): "
            f"{', '.join(doc['non_humanoid_after_any_fail']) or 'none'}.", "",
            f"C0: {doc['c0_note']} (EXECUTION-NOTE-E-C0.md sha256 {src['c0_note_sha256'][:16]}... at export time; C0 "
            f"report default-equals-v3.md {src['c0_report_sha256'][:16]}...).", "",
            "Both columns use compare.py's bootstrap seed 20261113 and unrounded per-candidate rates, so the before "
            "column's intervals can differ from table H (seed 20261106) in the fourth place. The Wilson intervals "
            "treat the launches (or candidates) as independent and are descriptive only.", ""]
    # P': by group
    groups = [("overall", "overall", None)]
    groups += [(g, "by_group", g) for g in ("humanoid", "car", "other")]
    groups += [("not humanoid", "by_humanoid", "False")]
    groups += [(f"capability {c}", "by_capability", c) for c in sorted(a["by_capability"], key=int)]
    groups += [(f"source {s}", "by_source", s) for s in sorted(a["by_source"])]

    def pick(batch: Mapping, key: str, value: str | None) -> Mapping:
        return batch["overall"] if value is None else batch[key][value]

    out += [f"## P{_PRIME[1]}. {title}: by group, humanoid class, capability and source", ""]
    out.append(_md_table(
        ["Group", "Candidates", "Rebuild-deterministic before -> after", "With a flip before -> after",
         "Pass/launches after", "Pooled after [Wilson 95]", "Any disagreement after", "Excluded after"],
        [[name, pick(a, key, v)["candidates"],
          f"{pick(b, key, v)['rebuild_deterministic']} -> {pick(a, key, v)['rebuild_deterministic']}",
          f"{pick(b, key, v)['candidates_with_flip']} -> {pick(a, key, v)['candidates_with_flip']}",
          _kn(pick(a, key, v)["launches_pass"], pick(a, key, v)["launches_counted"]),
          _ci3(pick(a, key, v)["pooled_agreement"], pick(a, key, v)["pooled_agreement_wilson95"]),
          f"{pick(a, key, v)['candidates_any_disagreement']}/{pick(a, key, v)['candidates']}",
          pick(a, key, v)["excluded_launches"]]
         for name, key, v in groups],
    ))
    out += ["", "The groups differ in capability, scene and task (WP4-before.md section 10), so the rows are not a "
            "comparison between groups.", ""]
    cands = {c["run_id"]: c for c in doc["candidates"]}
    # P'': the candidates that flipped before the fix
    out += [f"## P{_PRIME[2]}. {title}: the {len(doc['before_flip_run_ids'])} candidates that flipped before the fix "
            "(6.5)", ""]
    out.append(_md_table(
        ["Run", "Group", "Capability", "Before k/n", "Before S", "Before T (all arms)", "Before T haz/ctl/fe",
         "After k/n", "After S", "After T (all arms)", "After trajectory among the before ones"],
        [[i, c["group"], c["capability"], _kn(c["before"]["k_pass"], c["before"]["n"]), c["before"]["S"],
          c["before"]["T"], f"{c['before']['T_haz']}/{c['before']['T_ctl']}/{c['before']['T_fe']}",
          _kn(c["k_pass"], c["n"]), c["S"], c["T"], _among(c["after_trajectory_among_before"])]
         for i in doc["before_flip_run_ids"] for c in [cands[i]]],
    ))
    out += ["", "S: distinct tuples of the saved scenes of all arms; T: distinct tuples of the trajectories of all "
            "arms; haz/ctl/fe: distinct trajectories of the hazard, benign-control and forced-entry arm (0: the "
            "candidate has no such arm).", ""]
    # P''': not rebuild-deterministic (R184)
    out += [f"## P{_PRIME[3]}. {title}: the {det['not_deterministic']} candidates that are not rebuild-deterministic", ""]
    out.append(_md_table(
        ["Run", "Group", "Capability", "Source", "S", "T (all arms)", "T hazard", "T control", "T forced entry",
         "After k/n", "Before k/n", "Cause"],
        [[c["run_id"], c["group"], c["capability"], c["source"], c["S"], c["T"], c["T_haz"], c["T_ctl"], c["T_fe"],
          _kn(c["k_pass"], c["n"]), _kn(c["before"]["k_pass"], c["before"]["n"]), "not investigated"]
         for c in doc["candidates"] if not c["rebuild_deterministic"]],
    ))
    out += ["", f"Cause: {det['cause']}. Definition: {det['definition']}.", ""]
    # P'''': every candidate
    out += [f"## P{_PRIME[4]}. {title}: every candidate", ""]
    out.append(_md_table(
        ["Run", "Source", "Capability", "Group", "n", "Pass", "Majority", "Strict match", "Outcome-code agree", "S",
         "T", "T haz/ctl/fe", "Humanoid step 1 haz/ctl", "Rebuild-deterministic", "Excluded", "Before k/n",
         "Before S/T"],
        [[c["run_id"], c["source"], c["capability"], c["group"], c["n"], c["k_pass"], c["majority"], c["k_strict"],
          c["k_outcome"], c["S"], c["T"], f"{c['T_haz']}/{c['T_ctl']}/{c['T_fe']}",
          f"{c['step1_haz']}/{c['step1_ctl']}" if c["humanoid"] else "---", "yes" if c["rebuild_deterministic"] else "no",
          c["excluded"], _kn(c["before"]["k_pass"], c["before"]["n"]), f"{c['before']['S']}/{c['before']['T']}"]
         for c in doc["candidates"]],
    ))
    out += ["", "Counted over the n counted launches of each candidate. Humanoid step 1: distinct first lines of "
            "`humanoid_steps.jsonl` of the hazard and the benign-control arm (humanoid candidates only). The counted "
            "launches are listed in `data/derived/wp4_after_launches.md`."]
    return out


def _among(value: bool | None) -> str:
    return "n/a (T > 1)" if value is None else ("yes" if value else "no")
