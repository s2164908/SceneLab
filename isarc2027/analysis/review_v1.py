"""Review numbers (V3-A): ``data/derived/review_v1.json`` and ``data/derived/review_v1_tables.md``.

The numbers a reviewer asked for, computed by ``make_all`` from pinned data only:

* ``stage31`` / ``site`` (A): pass, pass@1 (the first executed candidate passed and its replay kept the
  verdict, ``analysis.execution.execution_outcome``), after evolution, Wilson intervals, the histogram of
  hazard executions per run, model cost (``cost.usd``) and wall time; per capability (site: per task) with
  the pass counts by seed and by task set and the population variance of the three per-seed pass rates;
  task set x seed; the cells shown in the video against the rest.
* ``evolution`` (B): every changed path of every parent -> child step (``evolution_steps.json``) classified
  by the explicit ordered rule table ``EVOLUTION_RULES``; an unmatched path raises.
* ``rq1`` (C): the pilot's hard gate H and visual gate V per run (Lane E's rule, ``hv_class``), acceptance
  with Wilson intervals per condition and phase, the prompt-order confound of condition A and why A's V
  abstained (exit area under ``MIN_ROI_PIXELS``).
* ``failure_codes`` (D): two layers, the run layer (search / generation, ``RUN_LAYER_RULES``) and the
  physical cause of the last execution (``PHYSICAL_RULES``); anything a table does not cover raises.
* ``safety`` (E): five-number summaries of the continuous safety margins per set, capability and arm;
  the control arm's body-to-body lateral clearance; how far the car left the drawn carriageway.
* ``scene`` / ``mass_sensitivity`` / ``constants``: the laydown platform height, Lane C's mass test and the
  constants the paper cites that are not data.
* ``blind_review`` (V3-D, Lane D/H): the blind review by LLM-agent raters (not people) of 30 items, read from
  the imported ``data/blind_v1`` files: how the raters' consensus agrees with verify_v3 on the 18 Stage 3.1 and
  site executions, the pipe replays against V, and the R1-R2 kappas. Only counts are made here; Lane D's
  statistics (``analysis/blind_review.py``) are taken as exported and cross-checked against the item rows.

* ``safety_grades`` (V4-A, Lane G): the safety grades (SAFE / SAFE_MARGINAL / UNSAFE against Lane G's written
  envelope, by an LLM agent's review, not a certified expert) of every existing capability 5-9 and site arm,
  counted per group from the imported ``data/safety_v1/grades.json`` and checked against its own summary; the
  note says which rows (counted from the data by capability) take their quantities from fields verify_v3 recorded
  in the old run records (a capability 5 or 6 row existing only for two outcome codes) and which from telemetry, so
  the grades are not independent of verify_v3 (PM R175).
* ``wp7_audit`` (V4-A): what evolution changed in the runs that passed only after evolution: the net change of
  every path between the first hazard execution's scene and the selected one, each with its class.
* ``wp4_before`` and ``wp7_rollback`` (V4-A, Lane E): the two counted rebuild experiments on the frozen runtime
  (no API), WP4 "before the fix" (each of the 70 archived PASS candidates rebuilt 10 times: how often the verdict
  agrees with the archive) and the WP7 rollback (four conditions with the evolved fields rolled back to generation 0),
  recomputed by ``analysis/rebuilds_v4.py`` from the imported ``data/v4`` launch tables and checked against Lane E's
  own summaries.
* ``wp16`` (V4-A, WP16-table-v1): the pilot's "verdict dependence" table (per condition, the original
  acceptance, H alone and the final replays completed, with the mechanism text) and the human check of V
  weighted by the V-verdict strata of the 501 final-replay units, for 11 and for 13 raters, with the
  conservative 95% interval (``analysis/wp16.py``).

* ``wp5`` (V4-A, WP5-safety-v3): the sensitivity analysis of the safety grades from the pinned sweep
  (``data/v4/wp5_sensitivity/sweep.json``): counts per parameter value and grid cell, critical values, whether
  each group's conclusion is unchanged, the rows behind each change, and the section 3 distributions with their
  threshold lines (``analysis/wp5.py``). Descriptive; the figures are written from it by ``make_all``.
* ``wp1_batch1`` (V4-A, Lane C's execution): WP1 mutation batch 1, the verify_v3 detection tables (miss rate and
  matching detection of the contract-blocked and executed defect mutants, false alarms of the equivalent mutants, by
  operator, placement and failure class, X reported apart), recomputed by ``analysis/wp1_v3.py`` from the imported
  ``data/v4/wp1_batch1`` files; and (V4-A23) the eval_v4 v1.2 and augmented columns beside it (the keys ``eval_v4``
  and ``augmented``, the McNemar line, the R131 marks and the PM lists under ``three_judges``), recomputed by
  ``analysis/wp1_eval_v4.py`` from the import ``data/v4/wp1_eval_v4`` (``analysis/export_wp1_eval_v4.py``); WP3
  deviation D10 (PM R259, R260) governs the reading of 4.6, the R131 note and the unmutated parents there.
* ``wp8_frozen`` (V4-A6, WP8-sweep-v1 with N1-N6): the frozen part of the WP8 speed sweep, 40 launches
  at 3-10 m/s with the runtime's built-in appearance time and 12 brake-calibration launches, measured offline by Lane
  C's tool and imported into ``data/v4/wp8_frozen`` (``analysis/wp8.py``): the calibrated ``a_max``, TTC_0 against
  TTC_phys and TTC_env, contacts per speed, ``v*_contact``, the failure gaps and the controller-failure lists by
  conflict window. The grade-based outputs (grade distribution, ``v*_safe`` and its gap, the UNSAFE lists, the S1
  cross-check for PM) come from eval_v4 v1.1 + converter d8e0234 under the base task_id i27-s8-w1, expected behaviour
  not applicable (A19, import ``data/v4/wp8_eval_v4/frozen``).
* ``wp4_after`` (V4-A13, Lane E, WP4-after.md): WP4 "after the fix", the same 70 candidates rebuilt 10 times with
  the scene file order fixed, and the before/after comparison of registration section 6 (rebuild-deterministic over
  all arms, stability and agreement with the archive apart, the paired comparison, the pre-written reading),
  recomputed by ``analysis/wp4_after.py`` from ``data/v4/wp4_after`` and A2's before copies and checked against Lane
  E's ``summary.json`` and ``compare.json``.
* ``wp17_s58`` (V4-A, WP17 / v4-2): descriptive pass counts of the 42 runs of the new site wordings W4-W10 of
  s5 and s8 (seeds 11, 22, 33; one run is one independent compilation), overall, per capability, wording and
  seed, with the declined compilations (MODEL_REFUSAL) counted on their own, from the field-filtered import
  ``data/v4/wp17_s58`` (``analysis/wp17.py``, ``analysis/export_wp17.py``). No comparison, test or ranking.
* ``wp7_locked`` (V4-A8, WP7-v1 section 4): the locked-physics rerun (v4-1), Stage 3.1 and site apart: pass counts
  with Wilson intervals, the cell pairing with v1 (exact McNemar, descriptive), the physics_lock deviations, and
  v1's first-pass / evolution / cost figures (``analysis/wp7_locked.py``); present only once the final export is in
  ``data/v4/wp7_locked``.
* ``wp10_t9_supplementary`` (V4-A15, PM R178; not registered; supplementary): WP10's T9 flip points of
  ``humanoid_edge.stop_min_m`` recomputed with eval_v4 v1.0's gap to the collider surface on the old runs (imported
  slice ``data/v4/eval_v4_dev_v1_0``), after reproducing the registered 2.94; 3.75, 3.78 m from ``grades.json``
  (``analysis/wp10_t9.py``); per run the two gaps and their difference.  Table Q (P is the WP4-after import, A13).
* ``wp8v2`` (V4-A17, WP8-sweep-v2 section 4 with DEVIATIONS D1-D6): the v4 sweep "speed x appearance time" with the
  ray-only controller, 182 runs from Lane C's export imported into ``data/v4/wp8v2/rays_only`` (sweep and gate) and
  ``data/v4/wp8v2/declared_path`` (the brake calibration; section 4.8 keeps the two controllers apart)
  (``analysis/export_wp8v2.py``), analysed by ``analysis/wp8v2.py`` through ``analysis/wp8v2_review.py``: everything
  ``analyse`` reports (``analysis``; the D6 stop-gap checks in ``analysis.stop_gap_d6``), Lane C's run summary item by
  item against it (``c_crosscheck``) and the import's pins.  The grade-based outputs come from eval_v4 v1.1 +
  converter d8e0234 under the base task_id i27-s8-w1, expected behaviour not applicable (A19, import
  ``data/v4/wp8_eval_v4/v2``, read by ``wp8v2_review.apply_grades``), with the lists for PM (D2 item 12 S1
  cross-check, grade_existing, not_evaluable); contact (S1) is the driver's.  Table R and the figures under
  ``data/derived/figures/wp8v2/``.
* ``wp8_control_arm`` (A19, PM R216; not registered; supplementary): the control arm of the 234 WP8 runs, counted
  per batch from ``data/v4/wp8_eval_v4`` (``analysis/wp8_control.py``): control-arm and run-level grades, the control
  arm's failed rules and what S2 / S4 rest on, after Lane D's note (WP8-control-arm-note-D.md).  No WP8 table reads it
  (SCORING-CONTRACT.md version 2: every WP8 quantity is the hazard arm's).  Table R′.
* ``wp8_pm_lists`` (A19 round 3; lists for PM and Lane G, not results): the hazard episodes off the carriageway
  (eval_v4 S7 and G's envelope_check.json, with telemetry quantities) and grade_existing.py against eval_v4's hazard
  arm (grade and S1-S7, by source), from ``data/v4/wp8_eval_v4`` (``analysis/wp8_pm_lists.py``).  Table R″.
* ``wp5_templates`` (V4-A20, PM R228; WP5-templates-v1 with DEVIATIONS D1-D7): the three template batches F-PX1,
  RESUME and GE-1 scored by eval_v4 v1.1, from the import ``data/v4/wp5_templates`` (``analysis/export_wp5_templates.py``):
  per template the behaviour confusion matrix (only ``matrix_include = true``; the arms left out listed beside it),
  the grades, rules and PASS as the registration defines it per run and arm, the minimal pairs pair by pair (D6 item
  4), the verify_v3 column as "not a reading", and the lists for PM (``analysis/wp5_templates.py``).  Table S.
* ``wp4_eval_v4`` (V4-A18, PM R207; not registered; supplementary): the WP4 rebuilds (before and after the fix)
  scored by eval_v4 v1.1 + converter 251f9dd, role ``selected`` only, from the import ``data/v4/wp4_eval_v4``
  (``analysis/export_wp4_eval_v4.py``): per candidate stability classes, the verify_v3 x eval_v4 matrices per launch
  and per candidate, the named candidates, and the cross-checks against the registered launch tables
  (``analysis/wp4_eval_v4.py``).  Tables H‴ (after H″) and P⁗′ (after P⁗).
* ``wp17_eval_v4`` (V4-A21, PM R248; not registered): the WP17 runs (s5, s8, wordings W4-W10) scored by eval_v4 v1.2
  from the field-whitelisted import ``data/v4/wp17_eval_v4`` (``analysis/export_wp17_eval_v4.py``): per run the
  ``overall`` of the selected row, k/n overall, per capability, wording and seed, the first candidate (gen0) beside
  table N's first-round passes, the verify_v3 x eval_v4 matrices, the failing layers and check ids, and the lists for
  PM (``analysis/wp17_eval_v4.py``).  Table T.
* ``wp6`` (V4-A30; WP6-rerun-v1 with DEVIATIONS D1-D10, PM R276): the WP6 rerun after the known errors were fixed, from
  the import ``data/v4/wp6`` (``analysis/export_wp6.py``): the c2 + s2 table (Stage 3.1 and site blocks apart) and the
  c6 table with the section 3 fields, k/3 per wording unit by result code (INFEASIBLE_FOR_ROBOT apart and out of every
  pass rate), the cell-by-cell v1 / WP7 locked / WP6 comparison per family, the c06 offline re-judgement and the
  reference launches, the notes and the PM lists (``analysis/wp6.py``); the eval_v4 column is Lane D's v1.2 scoring
  (``data/v4/wp6/eval_v4.json``, ``analysis/export_wp6_eval_v4.py``).  Table U.
* ``wp17_s2`` (V4-A35; WP17-wordings DEVIATIONS D4, not registered in advance): the 21 WP17 s2 runs (wordings W4-W10)
  on the real-table-height template with the reachability hook, from the import ``data/v4/wp17_s2``
  (``analysis/export_wp17_s2.py``): one row per cell, per wording unit k/3, WP6's s2 W1-W3 as a separate block, the
  notes (PM R315, R316) (``analysis/wp17_s2.py``); the eval_v4 column is Lane D's eval_v4 v1.3 scoring
  (``data/v4/wp17_s2/eval_v4.json``, A37; W″ shows WP6's own v1.2 results).  Table W.
* ``wp3_old_runs`` (V4-A32, PM R288, R291, R301; WP3-analysis-v1 with DEVIATIONS D1-D12): the WP3 matrix of the 108 old runs
  (paper Table 3) before human adjudication, from the whitelisted import of eval_v4 v1.0's dev verdicts
  (``data/v4/eval_v4_dev_v1_0/verdicts.json``, ``analysis/export_eval_v4_dev_verdicts.py``) and the repository's old-run
  records (``analysis/wp3_old.py``): the 22 known errors (8 cm platform, off the carriageway) per judge failed (matched or
  unmatched as D11 says) / passed / not evaluable, and the false alarms per C source (the old runs without a known error,
  apart from the 5 c6 deck runs, which are their own source), k/n with Wilson intervals, for verify_v3, the augmented
  verifier and eval_v4 v1.0 (the literal reading of 3.3 item 3, deck runs included, as a second line; source (a)'s failures by
  failed check id, with the task-family split of the template-level check and what of them the reviewers can see (WP3 3.4);
  eval_v4's D10 execution-layer sensitivity on the known errors; the 4.7 counts, with the runs that ended
  UNSUPPORTED_CAPABILITY named apart); runs with no recorded execution apart; the post-adjudication group is a named slot.
  Table V.
* ``paper_setup`` (V4-A22; not a result): the numbers of section 3, Table 1 and the slab-edge stop distance that the
  paper cites as macros: the setup parameters read from the old repository at the frozen v4 runtime (checked equal at
  stage31-rc3 and the WP7 stage31 ref; ``data/v4/setup_params``, ``analysis/export_setup_params.py``; the physics step
  is ManualStepClock's 0.005 s, TimeManager's 0.02 s is the frame), the measured dry-road braking deceleration (min and max of WP8's per-speed
  calibration), Table 1's thresholds from the ``safety_params.json`` that WP5-safety-v3 pins, and eval_v4's
  ``edge_gap_any_collider_m`` of the old capability 5 / s5 runs and, apart, of the WP17 s5 runs
  (``analysis/paper_setup.py``).  A short section, no table.
* ``paper_batch2`` (V4-A24; not a result): the numbers of Lane B's second batch of paper macros that need a count, a
  minimum or a maximum over the data, each checked against the sections it comes from: the registered and scored WP1
  operator counts, the WP7 audit and rollback counts, the offset of the old runs' ``min_collider_clearance_m`` against
  eval_v4's collider-surface gap (the old capability 5 runs, checked against table Q), the WP8 frozen part's highest
  speed and runs outside the conflict window, the WP8-v2 boundary levels per adhesion (min, max and the side they bound)
  and the controller-failure counts by window, and the numbers that no repo data records (``blocked``)
  (``analysis/paper_batch2.py``).  A short section, no table.

Everything raises ``ReviewError`` rather than return a number outside its rule; ``make_all`` reports it and
writes nothing. Proportions and other reals are rounded to 6 places in the JSON; the macros round again.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import statistics
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import (
    CAPABILITY_NAMES,
    TASK_SETS,
    cell_runs,
    execution_outcome,
    load_records,
    run_key,
)
from analysis.export_review_v1 import run_split
from analysis.human import STRATA, human_outputs
from analysis.pilot import CONDITIONS, RERUN_CASES, RERUN_CONDITIONS, load_slots, phase_of
from analysis.rebuilds_v4 import RebuildsError, rebuilds_summary, wp4_launches
from analysis.site import PHRASINGS, SEEDS, SITE_TASKS
from analysis.stats import fisher_exact, wilson_interval
from analysis.wp1_eval_v4 import Wp1EvalV4Error, merge_columns, wp1_eval_v4_md
from analysis.wp1_v3 import Wp1Error, wp1_batch1_summary
from analysis.wp5 import Wp5Error, grades_provenance, grades_provenance_text, wp5_summary, wp5_tables_md
from analysis.wp5_templates import Wp5TemplatesError, wp5_templates_md, wp5_templates_summary
from analysis.wp10_t9 import WpT9Error, t9_supplementary_summary, wp10_t9_tables_md
from analysis.wp16 import Wp16Error, wp16_summary
from analysis.wp8 import Wp8Error, wp8_frozen_md, wp8_frozen_summary
from analysis.wp8_control import Wp8ControlError, wp8_control_md, wp8_control_summary
from analysis.wp8_pm_lists import Wp8PmListsError, wp8_pm_lists_md, wp8_pm_lists_summary
from analysis.wp8v2_review import Wp8v2ReviewError, wp8v2_summary, wp8v2_tables_md
from analysis.wp17 import Wp17Error, wp17_summary, wp17_tables_md
from study.blind.build_package import N_FRAMES

DECIMALS: Final = 6
SETS: Final = ("stage31", "site")


class ReviewError(ValueError):
    """The review inputs are inconsistent, or a value is not covered by an explicit rule table."""


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _ci(k: int, n: int) -> list[float]:
    return [_r(x) for x in wilson_interval(k, n)]


# ---------- A. Stage 3.1 and site results ----------

# The cells the video shows (``video/clips.yaml`` physics_montage: cells c1-c9 of the formal run, task set
# C, seed 11; the site clips of ``video/narration/v2-onscreen.json``: one per site task, seed 11).
SHOWN_STAGE31_CELLS: Final = tuple(f"c{cap:02d}/C/11" for cap in range(1, 10))
SHOWN_SITE_RUNS: Final = ("i27-s2-w2/11", "i27-s5-w1/11", "i27-s8-w1/11")
LABELS: Final = {
    "key": "Stage 3.1 cells are c<capability>/<task set>/<seed>; site runs are <task id>/<seed>",
    "C": "task set C: the public canonical prompt of the capability (one per capability)",
    "O1": "task set O1: a sealed official variant of the prompt",
    "O2": "task set O2: a second sealed official variant of the prompt",
    "W1-W3": "site phrasings W1, W2, W3 of the same site task",
    "seed": "11, 22, 33: the cell seed (STAGE31_SEEDS)",
    "pass_at_1": "passed with the first executed candidate, and its replay kept the verdict",
    "after_evolution": "passed with a later, evolved candidate",
    "task_set_C_is_not_pilot_condition_C": "Stage 3.1 task set C is not the pilot's condition C",
}


def _passed(record: Mapping) -> bool:
    return execution_outcome(record) != "failed"


def _first_pass(record: Mapping) -> bool:
    return execution_outcome(record) == "first_pass"


def hazard_executions(record: Mapping) -> int:
    return sum(e["purpose"] == "hazard" for e in record["executions"])


def _usd(record: Mapping) -> float:
    return float(record["cost"]["usd"])


def group_stats(records: Sequence[Mapping]) -> dict:
    """n, pass, pass@1, after evolution, fail, Wilson intervals, mean hazard executions and model cost."""
    n = len(records)
    if not n:
        raise ReviewError("empty group")
    k = sum(_passed(r) for r in records)
    first = sum(_first_pass(r) for r in records)
    return {
        "n": n,
        "pass": k,
        "pass_at_1": first,
        "after_evolution": k - first,
        "fail": n - k,
        "rate": _r(k / n),
        "ci": _ci(k, n),
        "pass_at_1_ci": _ci(first, n),
        "mean_hazard_executions": _r(statistics.fmean(hazard_executions(r) for r in records)),
        "mean_usd_per_run": _r(statistics.fmean(_usd(r) for r in records)),
    }


def _counts(records: Sequence[Mapping]) -> dict:
    return {"pass": sum(_passed(r) for r in records), "n": len(records)}


def _by(records: Sequence[Mapping], field: str, values: Sequence) -> dict:
    return {str(v): _counts([r for r in records if r[field] == v]) for v in values}


def _seed_variance(by_seed: Mapping[str, Mapping]) -> float:
    """Population variance of the per-seed pass rates."""
    return _r(statistics.pvariance([c["pass"] / c["n"] for c in by_seed.values()]))


def set_summary(
    records: Sequence[Mapping], matrix: str, groups: Mapping[int, str], task_sets: Sequence[str], shown: Sequence[str]
) -> dict:
    """Section A for one set: ``records`` are the official runs, ``groups`` capability -> name (in order),
    ``task_sets`` the values of ``task_kind`` (C/O1/O2 or W1/W2/W3), ``shown`` the run keys in the video."""
    keys = [run_key(r, matrix) for r in records]
    if len(set(keys)) != len(keys):
        raise ReviewError(f"{matrix}: duplicate run key")
    by_key = dict(zip(keys, records))
    missing = sorted(set(shown) - set(by_key))
    if missing:
        raise ReviewError(f"{matrix}: shown runs not among the official runs: {missing}")
    unknown = sorted({(r["capability"], r["task_kind"], r["seed"]) for r in records} - {
        (c, t, s) for c in groups for t in task_sets for s in SEEDS
    })
    if unknown:
        raise ReviewError(f"{matrix}: runs outside the capability x task set x seed grid: {unknown}")
    total = group_stats(records)
    histogram = Counter(hazard_executions(r) for r in records)
    usd = [_usd(r) for r in records]
    by_capability = {}
    for cap, name in groups.items():
        mine = [r for r in records if r["capability"] == cap]
        by_seed = _by(mine, "seed", SEEDS)
        row = {"name": name, **group_stats(mine), "by_seed": by_seed, "by_task_set": _by(mine, "task_kind", task_sets)}
        row["seed_rate_variance"] = _seed_variance(by_seed)
        if matrix == "site":
            tasks = {r["task_id"].rsplit("-", 1)[0] for r in mine}
            if len(tasks) != 1:
                raise ReviewError(f"site capability {cap}: runs of several tasks {sorted(tasks)}")
            row["task"] = tasks.pop()
        by_capability[str(cap)] = row
    shown_records = [by_key[k] for k in shown]
    rest = [r for k, r in by_key.items() if k not in set(shown)]
    rest_counts = _counts(rest)
    return {
        **total,
        "hazard_executions_histogram": {str(k): histogram[k] for k in sorted(histogram)},
        "usd": {
            "total": _r(sum(usd)),
            "mean_per_run": _r(statistics.fmean(usd)),
            "median_per_run": _r(statistics.median(usd)),
            "per_pass": _r(sum(usd) / total["pass"]) if total["pass"] else None,
        },
        "mean_wall_s": _r(statistics.fmean(r["wall_s"] for r in records)),
        "by_capability": by_capability,
        "by_seed": _by(records, "seed", SEEDS),
        "by_task_set": _by(records, "task_kind", task_sets),
        "task_set_x_seed": {
            t: {str(s): _counts([r for r in records if (r["task_kind"], r["seed"]) == (t, s)]) for s in SEEDS}
            for t in task_sets
        },
        "shown": {"keys": list(shown), **_counts(shown_records)},
        "not_shown": {
            **rest_counts,
            "rate": _r(rest_counts["pass"] / rest_counts["n"]),
            "ci": _ci(rest_counts["pass"], rest_counts["n"]),
        },
    }


def _checked_official(readout: Mapping, records: Sequence[dict], matrix: str) -> list[dict]:
    """The readout's official records; each cell's verdict must agree with its record."""
    try:
        return [record for _, record in cell_runs(readout, records)]
    except ValueError as error:
        raise ReviewError(f"{matrix}: {error}") from None


# ---------- B. Evolution log ----------

# Changed path -> class, first match wins (regexes over the JSON pointer of the changed leaf). A path no
# rule matches raises: there is no "other" class. A step with no changed path is ``unchanged`` (a fresh
# draw of the same scene). The Jackal payload mass is a physics parameter here (it is the robot's payload,
# a physical setting of the scene), and ``/base_scene/`` paths are background layout only after it.
#
# Lane C's FACTS Q2 classification differs on purpose: it counts per change, not per step, splits the
# physics settings into stabiliser / detection / buoyancy / solver, and keeps the Jackal payload mass out of
# "mass" because it belongs to the robot. Ours counts a step once per class it contains, because the
# paper's unit is the parent -> child step (what one evolution round changed), and a step that changes ten
# stabiliser fields is still one physics change.
EVOLUTION_RULES: Final = (
    ("physics_param", r"^/stabiliser(/.*)?$"),
    ("physics_param", r"^/part_collisions/\d+/detection$"),
    ("physics_param", r"^/stepping/solver$"),
    ("physics_param", r"^/buoyancy/.*$"),
    ("physics_param", r"^/material_pairs/\d+/.*$"),
    ("physics_param", r"^/base_scene/robots/[^/]+/payload/mass_kg$"),
    ("placement", r"^/actors/\d+/pose/.*$"),
    ("placement", r"^/bodies/\d+/pose/.*$"),
    ("placement", r"^/initial_gaps_m/.*$"),
    ("geometry_size", r"^/bodies/\d+/colliders/\d+/size_m/\d+$"),
    ("controller_param", r"^/actors/\d+/capability/max_speed_m_s$"),
    ("controller_param", r"^/vehicle_sensors/\d+/range_m$"),
    ("background_layout", r"^/base_scene/.*$"),
)
UNCHANGED: Final = "unchanged"
EVOLUTION_CLASSES: Final = (
    "physics_param", "placement", "geometry_size", "controller_param", "background_layout", UNCHANGED,
)
_EVOLUTION_PATTERNS: Final = tuple((cls, re.compile(pattern)) for cls, pattern in EVOLUTION_RULES)
EVOLUTION_SCHEMA: Final = "evolution-steps/v1"
LISTED_CHANGES: Final = 6  # changed paths listed per step in the per-run listing
_TABLE_BODY: Final = "table"
_SIZE_PATH: Final = re.compile(r"^/bodies/(\d+)/colliders/0/size_m/1$")  # a collider's height (y)


def classify_path(path: str) -> str:
    """The class of one changed path by ``EVOLUTION_RULES``; raises if no rule matches."""
    for cls, pattern in _EVOLUTION_PATTERNS:
        if pattern.match(path):
            return cls
    raise ReviewError(f"evolution: no rule classifies the changed path {path!r}")


def step_classes(step: Mapping) -> list[str]:
    """The classes of a step's changed paths, in ``EVOLUTION_CLASSES`` order; ``unchanged`` if none."""
    found = {classify_path(change[0]) for change in step["changes"]}
    return [c for c in EVOLUTION_CLASSES if c in found] if found else [UNCHANGED]


def _selected_generation(record: Mapping) -> int | None:
    """The hazard ordinal (0 = first executed candidate) of the selected execution, or None."""
    selection = record["selection"]
    if selection is None:
        return None
    executions = record["executions"]
    index = selection["execution_index"]
    if executions[index]["purpose"] != "hazard":
        raise ReviewError(f"run {record['run_id']}: selected execution {index} is not a hazard execution")
    return sum(e["purpose"] == "hazard" for e in executions[:index])


def _class_counts(runs: Sequence[Mapping]) -> tuple[dict, dict]:
    steps, per_run = Counter(), Counter()
    for run in runs:
        classes = [set(s["classes"]) for s in run["steps"]]
        steps.update(c for cs in classes for c in cs)
        per_run.update(set().union(*classes))
    return ({c: steps[c] for c in EVOLUTION_CLASSES}, {c: per_run[c] for c in EVOLUTION_CLASSES})


def evolution_set(doc: Mapping, records: Mapping[str, Mapping], matrix: str) -> dict:
    """Section B for one set: ``doc`` is ``evolution_steps.json``, ``records`` run_id -> record."""
    if doc.get("schema") != EVOLUTION_SCHEMA:
        raise ReviewError(f"{matrix} evolution: schema {doc.get('schema')!r}, expected {EVOLUTION_SCHEMA!r}")
    runs = []
    for run in doc["runs"]:
        record = records.get(run["run_id"])
        if record is None:
            raise ReviewError(f"{matrix} evolution: run {run['run_id']} is not an official run")
        if (run["key"], run["split"]) != (run_key(record, matrix), run_split(record)):
            raise ReviewError(f"{matrix} evolution: run {run['run_id']} key or split disagrees with its record")
        if len(run["steps"]) != hazard_executions(record) - 1:
            raise ReviewError(f"{matrix} evolution: run {run['key']} steps disagree with its hazard executions")
        steps = [
            {
                "from": step["from"],
                "to": step["to"],
                "classes": step_classes(step),
                "n_changes": len(step["changes"]),
                "changes": [list(c) for c in step["changes"][:LISTED_CHANGES]],
            }
            for step in run["steps"]
        ]
        runs.append({
            "key": run["key"],
            "run_id": run["run_id"],
            "split": run["split"],
            "selected_generation": _selected_generation(record),
            "steps": steps,
        })
    wanted = sorted(run_key(r, matrix) for r in records.values() if hazard_executions(r) >= 2)
    if sorted(r["key"] for r in runs) != wanted:
        raise ReviewError(f"{matrix} evolution: the runs are not exactly those with two or more hazard executions")
    steps_per_class, runs_per_class = _class_counts(runs)
    return {
        "runs_with_evolution": len(runs),
        "steps": sum(len(r["steps"]) for r in runs),
        "steps_per_class": steps_per_class,
        "runs_per_class": runs_per_class,
        "runs": sorted(runs, key=lambda r: r["key"]),
    }


def table_raise(docs: Mapping[str, Mapping]) -> dict:
    """The one ``geometry_size`` change of both sets: it must raise the height (``size_m/1``) of the body
    ``table`` (by Task 1b's ``body_ids``); refuses anything else."""
    found = [
        (matrix, run["key"], step, change)
        for matrix, doc in docs.items()
        for run in doc["runs"]
        for step in run["steps"]
        for change in step["changes"]
        if classify_path(change[0]) == "geometry_size"
    ]
    if len(found) != 1:
        raise ReviewError(f"evolution: {len(found)} geometry_size changes, expected exactly 1")
    matrix, key, step, (path, before, after) = found[0]
    match = _SIZE_PATH.match(path)
    if match is None:
        raise ReviewError(f"evolution: the geometry_size change {path!r} is not a collider height")
    body = step["body_ids"].get(match.group(1))
    if body != _TABLE_BODY:
        raise ReviewError(f"evolution: the geometry_size change {path!r} is on body {body!r}, not the table")
    if not after > before:
        raise ReviewError(f"evolution: the table height went from {before} to {after}, not up")
    cm = round(100 * (after - before), 6)
    if cm != int(cm):
        raise ReviewError(f"evolution: the table raise {cm} cm is not a whole number of cm")
    return {"set": matrix, "key": key, "path": path, "body_id": body, "before_m": before, "after_m": after,
            "raise_cm": int(cm)}


def evolution_summary(docs: Mapping[str, Mapping], records: Mapping[str, Mapping[str, Mapping]]) -> dict:
    by_set = {m: evolution_set(docs[m], records[m], m) for m in SETS}
    all_runs = [r for m in SETS for r in by_set[m]["runs"]]
    steps_per_class, runs_per_class = _class_counts(all_runs)
    return {
        **by_set,
        "combined": {
            "runs_with_evolution": len(all_runs),
            "steps": sum(len(r["steps"]) for r in all_runs),
            "steps_per_class": steps_per_class,
            "runs_per_class": runs_per_class,
        },
        "rules": [{"class": cls, "pattern": p} for cls, p in EVOLUTION_RULES],
        "unchanged_rule": "a step with no changed path is unchanged (a fresh draw of the same scene)",
        "table_raise": table_raise(docs),
        "counting": "a step counts once per class it contains; runs per class count runs with any such step",
    }


# ---------- C. RQ1: H and V per pilot run ----------

# The old repo's ``MIN_ROI_PIXELS`` (``src/scenelab/contracts/evidence.py``, used by
# ``src/scenelab/evidence/metrics.py``): a masked region with fewer pixels is not measured.
MIN_ROI_PIXELS: Final = 100
EARLY_PROMPTS: Final = RERUN_CASES  # heldout-01..03, the prompts the re-run repeated
LATE_PROMPTS: Final = tuple(f"heldout-{i:02d}" for i in range(4, 11))
_PROMPT_GROUPS: Final = {"early": EARLY_PROMPTS, "late": LATE_PROMPTS}
V_CLASSES: Final = ("pass", "abstain", "fail", "none")
H_CLASSES: Final = ("pass", "fail", "none")
_FALLBACK: Final = "fallback"
FINAL_REPLAYS: Final = 3  # a run whose H passes completed this many final replays


def hv_class(steps: Sequence[str], terminal_reason: str | None) -> dict:
    """Lane E's rule (``lane-e/tools/hv.py``, ``runs``) for one run's steps.

    The final-replay tail starts at the first step ``replay-scheduled*``. H passes if the tail exists, no
    tail step is ``execute-failed:final_replay*`` and ``terminal_reason`` never says ``hard gates failed``;
    it is ``none`` without a tail. V is ``none`` without a tail or a completed final replay
    (``execute:final_replay``), ``fail`` if any ``vision-gate:fail``, ``pass`` if exactly three V verdicts
    all pass, else ``abstain``. H passing with a number of completed final replays other than
    ``FINAL_REPLAYS`` raises (the macro meaning is "all three final replays completed and passed H")."""
    i = next((k for k, s in enumerate(steps) if s.startswith("replay-scheduled")), None)
    tail = list(steps[i:]) if i is not None else []
    vision = [s.split(":")[1] for s in tail if s.startswith("vision-gate:")]
    replay_failed = sum(s.startswith("execute-failed:final_replay") for s in tail)
    hard_failed = len(re.findall(r"hard gates failed", terminal_reason or ""))
    replays = sum(s == "execute:final_replay" for s in tail)
    if i is None:
        h = "none"
    elif hard_failed or replay_failed:
        h = "fail"
    else:
        h = "pass"
        if replays != FINAL_REPLAYS:
            raise ReviewError(f"H passes with {replays} completed final replays, not {FINAL_REPLAYS} (steps {list(steps)})")
    if i is None or replays == 0:
        v = "none"
    elif "fail" in vision:
        v = "fail"
    elif len(vision) == 3 and all(x == "pass" for x in vision):
        v = "pass"
    else:
        v = "abstain"
    return {"h": h, "v": v, "reached_final_replay": replays > 0, "vision": vision}


def _exit_pixels(detail: Mapping | None) -> int | float | None:
    try:
        value = detail["prompt_run"]["winner_metrics"]["luminance"]["exit_pixels"]  # type: ignore[index]
    except (KeyError, TypeError):
        return None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _scene_origin(detail: Mapping | None, condition: str) -> str | None:
    """The winner scene's ``origin`` for a condition-A run (one candidate, so one scene); else None."""
    if condition != "A":
        return None
    try:
        scenes = detail["prompt_run"]["scenes"]  # type: ignore[index]
    except (KeyError, TypeError):
        return None
    if not isinstance(scenes, list) or len(scenes) != 1:
        raise ReviewError(f"pilot: a condition-A run has {len(scenes) if isinstance(scenes, list) else scenes!r} scenes")
    return scenes[0].get("origin")


def ledger_runs(lines: Sequence[str], source: str) -> list[dict]:
    """Per slot line of a pilot ledger: the slot, acceptance, H, V and the A winner's exit pixels."""
    runs = []
    for line in lines:
        if not line.strip():
            continue
        entry = json.loads(line)
        if entry.get("type") != "slot":
            continue
        slot, result = entry["slot"], entry["result"]
        hv = hv_class(result["steps"], result.get("terminal_reason"))
        runs.append({
            "source": source,
            "block": slot["block"],
            "case_id": slot["case_id"],
            "seed": slot["seed"],
            "condition": slot["condition"],
            "phase": str(phase_of(slot["block"])) if source == "pilot" else "rerun",
            "accepted": result["accepted"],
            **hv,
            "exit_pixels": _exit_pixels(entry.get("detail")),
            "scene_origin": _scene_origin(entry.get("detail"), slot["condition"]),
        })
    return runs


def _check_against_slots(runs: Sequence[Mapping], slots_path: Path, what: str) -> None:
    """The ledger's slots must be the slots of ``slots_path`` (block, prompt, seed, condition, acceptance)."""
    mine = sorted((r["block"], r["case_id"], r["seed"], r["condition"], r["accepted"]) for r in runs)
    theirs = sorted((s.block, s.case_id, s.seed, s.condition, s.accepted) for s in load_slots(slots_path))
    if mine != theirs:
        raise ReviewError(f"{what}: ledger slots disagree with {slots_path.name}")


def _rq1_cell(runs: Sequence[Mapping]) -> dict:
    n = len(runs)
    k = sum(r["accepted"] for r in runs)
    h = Counter(r["h"] for r in runs)
    v = Counter(r["v"] for r in runs)
    return {
        "n": n,
        "accepted": k,
        "ci": _ci(k, n) if n else [None, None],
        "h_pass": h["pass"],
        "h": {c: h[c] for c in H_CLASSES},
        "reached_final_replay": sum(r["reached_final_replay"] for r in runs),
        "v": {c: v[c] for c in V_CLASSES},
    }


def _group_of(case_id: str) -> str:
    for group, cases in _PROMPT_GROUPS.items():
        if case_id in cases:
            return group
    raise ReviewError(f"pilot: prompt {case_id!r} is in neither prompt group")


def _accept_by_group(runs: Sequence[Mapping]) -> dict:
    out = {g: {"k": sum(r["accepted"] for r in runs if _group_of(r["case_id"]) == g),
               "n": sum(_group_of(r["case_id"]) == g for r in runs)} for g in _PROMPT_GROUPS}
    e, late = out["early"], out["late"]
    out["fisher_p"] = fisher_exact(e["k"], e["n"] - e["k"], late["k"], late["n"] - late["k"])
    return out


def _exit_hidden(runs: Sequence[Mapping]) -> dict:
    """Per prompt group, A runs whose winner's exit area has fewer than ``MIN_ROI_PIXELS`` pixels."""
    out = {}
    for g in _PROMPT_GROUPS:
        mine = [r for r in runs if _group_of(r["case_id"]) == g]
        out[g] = {
            "k": sum(r["exit_pixels"] is not None and r["exit_pixels"] < MIN_ROI_PIXELS for r in mine),
            "n": len(mine),
            "missing": sum(r["exit_pixels"] is None for r in mine),
        }
    e, late = out["early"], out["late"]
    out["fisher_p"] = fisher_exact(e["k"], e["n"] - e["k"], late["k"], late["n"] - late["k"])
    return out


def rq1_summary(pilot: Sequence[Mapping], rerun: Sequence[Mapping]) -> dict:
    """Section C: H and V per condition and phase, condition A's prompt-order confound and exit pixels."""
    conditions = {
        c: {p: _rq1_cell([r for r in pilot if r["condition"] == c and (p == "all" or r["phase"] == p)])
            for p in ("1", "2", "all")}
        for c in CONDITIONS
    }
    outside = sorted({r["condition"] for r in rerun} - set(RERUN_CONDITIONS))
    if outside:
        raise ReviewError(f"re-run has runs of conditions {outside}")
    pilot_a = [r for r in pilot if r["condition"] == "A"]
    rerun_a = [r for r in rerun if r["condition"] == "A"]
    failed = [r for r in pilot_a if not r["accepted"]]
    abstain = [r for r in failed if r["v"] == "abstain"]
    abstain_all = [r for r in pilot_a + rerun_a if r["v"] == "abstain"]
    return {
        "pilot": conditions,
        "rerun": {c: _rq1_cell([r for r in rerun if r["condition"] == c]) for c in RERUN_CONDITIONS},
        "prompt_groups": {g: list(cases) for g, cases in _PROMPT_GROUPS.items()},
        "a_prompt_order": {
            "pilot": _accept_by_group(pilot_a),
            "pilot_rerun": _accept_by_group(pilot_a + rerun_a),
            "phase_x_group": {
                p: {g: {"k": sum(r["accepted"] for r in rs if _group_of(r["case_id"]) == g),
                        "n": sum(_group_of(r["case_id"]) == g for r in rs)} for g in _PROMPT_GROUPS}
                for p, rs in (("1", [r for r in pilot_a if r["phase"] == "1"]),
                              ("2", [r for r in pilot_a if r["phase"] == "2"]),
                              ("rerun", rerun_a))
            },
        },
        "a_failures": {
            "failed": len(failed),
            "v_abstain": len(abstain),
            "exit_unmeasurable": sum(r["exit_pixels"] is not None and r["exit_pixels"] < MIN_ROI_PIXELS for r in abstain),
            "exit_missing": sum(r["exit_pixels"] is None for r in abstain),
            "exceptions": [
                {k: r[k] for k in ("block", "case_id", "seed", "exit_pixels", "scene_origin")}
                for r in abstain
                if r["exit_pixels"] is None or r["exit_pixels"] >= MIN_ROI_PIXELS
            ],
            "abstain_pilot_rerun": len(abstain_all),
            "exit_unmeasurable_pilot_rerun": sum(
                r["exit_pixels"] is not None and r["exit_pixels"] < MIN_ROI_PIXELS for r in abstain_all
            ),
        },
        "a_exit_hidden": _exit_hidden(pilot_a + rerun_a),
        "a_fallback_accepted": sum(r["accepted"] and r["scene_origin"] == _FALLBACK for r in pilot_a),
        "min_roi_pixels": MIN_ROI_PIXELS,
        "rule": "Lane E's hv.py: H and V at the final replay (tail from the first replay-scheduled step)",
    }


# ---------- D. Failure codes in two layers ----------

# Run layer (search / generation) of a non-passing run, first match wins: (outcome code regex, reason
# regex, code); a code of None means the outcome code itself. Outcome None is matched as "".
PASS_FIRST: Final = "PASS_FIRST"
PASS_EVOLVED: Final = "PASS_EVOLVED"
RUN_LAYER_RULES: Final = (
    (r"BUDGET_EXHAUSTED", r"no candidate passed within K=4 executions", "SEARCH_EXHAUSTED_EXECUTIONS"),
    (r"MODEL_REFUSAL", r"(planner|evolution) reply was invalid twice.*", "GEN_INVALID_OUTPUT"),
    (r"MODEL_REFUSAL", r"only 2/3 compile samples were valid.*", "GEN_COMPILE_SAMPLE_REJECTED"),
    (r"MODEL_REFUSAL", r"/interactions: no strict majority.*", "GEN_NO_MAJORITY"),
    (r"UNSUPPORTED_CAPABILITY", r".*", "CAPABILITY_UNREACHABLE"),
    (r"SAFETY_VIOLATION_\w+", r".*", None),
    (r"", r"REPLAY_FIDELITY:.*", "REPLAY_LOST"),
)
_RUN_LAYER: Final = tuple(
    (re.compile(o), re.compile(r, re.DOTALL), code) for o, r, code in RUN_LAYER_RULES
)
NO_EXECUTION: Final = "NO_EXECUTION"
_RELEASE_PREDICATES: Final = ("final_pose", "stable_after_release", "placement_holds")
_CONTACT_PREDICATE: Final = "no_unintended_contact"
_PLACEMENT_PREDICATES: Final = (*_RELEASE_PREDICATES, _CONTACT_PREDICATE)


def run_layer(record: Mapping) -> str:
    """The run-layer code of one run; raises if no rule covers it."""
    if record["status"] == "passed":
        if record["selection"] is None:
            raise ReviewError(f"run {record['run_id']}: passed without a selection")
        return PASS_FIRST if execution_outcome(record) == "first_pass" else PASS_EVOLVED
    outcome, reason = record["outcome_code"] or "", record["reason"] or ""
    for outcome_re, reason_re, code in _RUN_LAYER:
        if outcome_re.fullmatch(outcome) and reason_re.fullmatch(reason):
            return code or outcome
    raise ReviewError(f"run {record['run_id']}: no run-layer rule for outcome {outcome!r}, reason {reason[:60]!r}")


def _failed_predicates(verification: Mapping) -> set[str]:
    return {k for k, v in (verification.get("predicates") or {}).items() if v is False}


def _grasp_times(verification: Mapping) -> tuple[float, float] | None:
    """(``grasp_joint_created_t``, ``grasp_joint_removed_t``) of an execution that measured the grasp joint
    (capabilities 2 and 4), else None; raises if only the created time is recorded. A time below 0 means the event never happened. The verifier's predicate
    ``joint_created_on_two_pads`` is False both when no joint was created and when one was created and never
    released, so the cause is read from these two metrics instead."""
    metrics = verification.get("metrics") or {}
    if "grasp_joint_created_t" not in metrics:
        return None
    if "grasp_joint_removed_t" not in metrics:
        raise ReviewError("grasp_joint_created_t is recorded but grasp_joint_removed_t is missing")
    return float(metrics["grasp_joint_created_t"]), float(metrics["grasp_joint_removed_t"])


def _no_grasp(v: Mapping, f: set[str]) -> bool:
    times = _grasp_times(v)
    return times is not None and times[0] < 0


def _not_released(v: Mapping, f: set[str]) -> bool:
    times = _grasp_times(v)
    return times is not None and times[0] >= 0 and times[1] < 0


def _placement_failed(v: Mapping, f: set[str]) -> bool:
    # An execution with a grasp that was released: the placement predicates other than contact. One without grasp
    # metrics keeps the plain predicate rule (contact included).
    if _grasp_times(v) is None:
        return bool(f & set(_PLACEMENT_PREDICATES))
    return bool(f & set(_RELEASE_PREDICATES))


def _unintended_contact(v: Mapping, f: set[str]) -> bool:
    if _grasp_times(v) is None:
        return False
    if _CONTACT_PREDICATE not in f:
        raise ReviewError(f"grasped and released, but none of {list(_PLACEMENT_PREDICATES)} failed")
    return True


# Physical cause of a non-passing run's last execution (any purpose), first match wins:
# (code, test of the verification).
PHYSICAL_RULES: Final[tuple[tuple[str, Callable[[Mapping, set[str]], bool]], ...]] = (
    ("BUILD_FAILED", lambda v, f: v.get("error") == "build failed"),
    ("OBLIGATION_UNMEASURED", lambda v, f: "numeric_obligations_as_built" in f),
    ("FORCED_ENTRY_BUOYANCY_MISMATCH", lambda v, f: "forced_entry_buoyancy_predicted" in f),
    ("FELL_AFTER_HURDLE_CONTACT", lambda v, f: v.get("outcome_code") == "FELL" and "no_hurdle_contact" in f),
    ("FELL", lambda v, f: v.get("outcome_code") == "FELL"),
    ("NO_GRASP", _no_grasp),
    ("NOT_RELEASED", _not_released),
    ("PLACEMENT_FAILED", _placement_failed),
    ("UNINTENDED_CONTACT", _unintended_contact),
    ("WATER_ENTRY", lambda v, f: "no_water_entry" in f),
)


def physical_cause(record: Mapping) -> str:
    """The physical cause of a non-passing run: ``NO_EXECUTION`` or the first ``PHYSICAL_RULES`` match on
    its last execution's verification; raises if none matches."""
    if not record["executions"]:
        return NO_EXECUTION
    verification = record["executions"][-1]["verification"]
    failed = _failed_predicates(verification)
    for code, test in PHYSICAL_RULES:
        try:
            if test(verification, failed):
                return code
        except ReviewError as error:
            raise ReviewError(f"run {record['run_id']}: {error}") from None
    raise ReviewError(
        f"run {record['run_id']}: no physical-cause rule for outcome {verification.get('outcome_code')!r}, "
        f"error {verification.get('error')!r}, failed predicates {sorted(failed)}"
    )


def _sorted_counts(counter: Counter) -> dict[str, int]:
    return dict(sorted(counter.items()))


def failure_codes(official: Mapping[str, Sequence[Mapping]]) -> dict:
    """Section D: per set the run-layer and physical-cause counts, their cross-tab, the outcome codes of
    the non-passing runs' hazard executions; and ``runs``, one row per run sorted by set then key."""
    out: dict = {}
    rows = []
    for matrix in SETS:
        layer, cause, cross, outcomes = Counter(), Counter(), {}, Counter()
        for record in official[matrix]:
            code = run_layer(record)
            layer[code] += 1
            passed = code in (PASS_FIRST, PASS_EVOLVED)
            physical = None if passed else physical_cause(record)
            if physical is not None:
                cause[physical] += 1
                cross.setdefault(code, Counter())[physical] += 1
                outcomes.update(
                    e["verification"]["outcome_code"] or "NONE" for e in record["executions"] if e["purpose"] == "hazard"
                )
            last = record["executions"][-1]["verification"]["outcome_code"] if record["executions"] else None
            rows.append({
                "set": matrix,
                "key": run_key(record, matrix),
                "run_id": record["run_id"],
                "run_layer": code,
                "physical_cause": physical,
                "last_execution_outcome": last,
            })
        out[matrix] = {
            "run_layer": _sorted_counts(layer),
            "physical_cause": _sorted_counts(cause),
            "cross_tab": {k: _sorted_counts(v) for k, v in sorted(cross.items())},
            "hazard_execution_outcomes": _sorted_counts(outcomes),
            "non_passing": sum(cause.values()),
        }
    out["runs"] = sorted(rows, key=lambda r: (r["set"], r["key"]))
    out["rules"] = {
        "run_layer": [{"outcome": o, "reason": r, "code": c or "<the outcome code>"} for o, r, c in RUN_LAYER_RULES],
        "physical_cause": [code for code, _ in PHYSICAL_RULES],
        "physical_placement_predicates": list(_PLACEMENT_PREDICATES),
        "physical_scope": "the last execution of a non-passing run, any purpose; NO_EXECUTION if none",
    }
    return out


# ---------- E. Continuous safety margins ----------

SAFETY_SCHEMA: Final = "safety-margins/v1"
STOPPED_M_S: Final = 0.05  # an arm whose speed at the end is below this ended stopped
_VEHICLE_HAZARD: Final = (
    "record_metrics.stop_gap_m", "record_metrics.derived_stop_gap_m", "record_metrics.min_protected_clearance_m",
    "route_gap_min_m",
    "ttc_route_min_s", "centre_dist_min_m", "car_speed_at_min_dist_m_s", "ttc_pair_min_s", "peak_speed_m_s",
)
_VEHICLE_CONTROL: Final = (
    "passing_speed_m_s", "passing_lateral_m", "centre_dist_min_m", "ttc_pair_min_s", "pedestrian_path_m",
    "peak_speed_m_s",
)
# (capability, arm) -> metrics summarised (those present in every arm of the group). Capability 9 (the
# vehicle's constrained stop) uses capability 8's lists. Beside the runtime's stop_gap_m the hazard arms also
# get the verifier's derived_stop_gap_m (R21), which the existing SiteStopGapCap... macros use.
SAFETY_METRICS: Final = {
    (5, "hazard"): (
        "record_metrics.stop_gap_m", "record_metrics.derived_stop_gap_m", "route_gap_min_m", "ttc_route_min_s",
        "pelvis_peak_speed_m_s",
    ),
    (5, "control"): ("route_gap_final_m", "pelvis_peak_speed_m_s"),
    (8, "hazard"): _VEHICLE_HAZARD,
    (8, "control"): _VEHICLE_CONTROL,
    (9, "hazard"): _VEHICLE_HAZARD,
    (9, "control"): _VEHICLE_CONTROL,
}
SAFETY_ARMS: Final = ("hazard", "control")
# Next to every control arm's ``stopped`` count.
CONTROL_STOPPED_NOTE: Final = (
    "control arms stop at the end of their route, so their stopped count says nothing about safety"
)
SAFETY_NOTES: Final = {
    "gap_m_sentinel": "gap_m = 1000 in safety_events.jsonl means no protected actor ahead, not a distance; "
    "route gaps and route TTC use only gap_m < 999",
    "control_stop_gap": "the control arm's stop_gap_m (35 in Stage 3.1, 40 on the site) is a sensor-range "
    "placeholder, not a measured gap, and is not used",
    "capability_9_stop_gap": "capability 9 hazard arms that swerved clear (AVOIDED_SWEPT_CLEAR) did not stop; "
    "their stop_gap_m of 40 is the same sensor-range placeholder, so capability 9's stop_gap_m range is not a "
    "stopping distance",
    "quartiles": "statistics.quantiles(n=4, method='inclusive')",
    "stopped": f"arms whose speed at the end of the run is below {STOPPED_M_S} m/s",
    "control_stopped": CONTROL_STOPPED_NOTE,
}
# The road of the street shell is drawn at fixed world x (old repo
# UnityProjectV3/Assets/SceneLabV3/Editor/Build/StreetDressingV3.cs lines 17-19 at 002a0e58:
# LaneWidthM = 3.6, RoadMinX = -1.8, RoadMaxX = 5.4); the scene does not place it.
LANE_X_MIN_M: Final = -1.8
LANE_X_MAX_M: Final = 5.4
WIDTH_AXIS: Final = 0  # collider size_m is (x, y, z); the car drives along z, so x is its width
OFF_CARRIAGEWAY_CAPABILITIES: Final = (8, 9)


def _metric(arm: Mapping, path: str) -> float | None:
    node: object = arm
    for part in path.split("."):
        if not isinstance(node, Mapping):
            return None
        node = node.get(part)
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        return None
    return node


def five_numbers(values: Sequence[float]) -> dict:
    """min, quartiles (``statistics.quantiles``, inclusive) and max; one value gives all five equal."""
    if not values:
        raise ReviewError("five_numbers: no values")
    xs = sorted(values)
    q = [xs[0]] * 3 if len(xs) == 1 else statistics.quantiles(xs, n=4, method="inclusive")
    return {"min": _r(xs[0]), "q1": _r(q[0]), "median": _r(q[1]), "q3": _r(q[2]), "max": _r(xs[-1])}


def safety_group(arms: Sequence[Mapping], metrics: Sequence[str]) -> dict:
    """n, five-number summaries of the ``metrics`` present in every arm, ``dropped_metrics`` (the requested
    metrics missing in some arm, which get no summary), arms that ended stopped, and (if any arm has it)
    how many arms drew level with the pedestrian."""
    out: dict = {"n": len(arms), "metrics": {}, "dropped_metrics": []}
    for metric in metrics:
        values = [_metric(a, metric) for a in arms]
        if values and all(v is not None for v in values):
            out["metrics"][metric] = five_numbers(values)
        else:
            out["dropped_metrics"].append(metric)
    out["stopped"] = sum((a.get("speed_at_end_m_s") is not None and a["speed_at_end_m_s"] < STOPPED_M_S) for a in arms)
    if any("car_draws_level" in a for a in arms):
        out["car_draws_level"] = sum(a.get("car_draws_level") is True for a in arms)
    return out


def _width(run: Mapping, body: str) -> float:
    try:
        return run["sizes"][body][WIDTH_AXIS]
    except (KeyError, IndexError, TypeError):
        raise ReviewError(f"safety run {run['key']}: no collider size for {body!r}") from None


def off_carriageway_m(run: Mapping) -> float:
    """How far the car's body left the drawn road over the hazard arm (t >= 0): the larger overhang of
    its x extent (chassis x range +- half the car width) beyond [LANE_X_MIN_M, LANE_X_MAX_M], else 0."""
    hazard = run["hazard"]
    lo, hi = hazard.get("car_x_min_m"), hazard.get("car_x_max_m")
    if lo is None or hi is None:
        raise ReviewError(f"safety run {run['key']}: no car x extent")
    half = _width(run, "car") / 2
    return _r(max(0.0, LANE_X_MIN_M - (lo - half), (hi + half) - LANE_X_MAX_M))


def safety_summary(docs: Mapping[str, Mapping], official: Mapping[str, Sequence[Mapping]]) -> dict:
    """Section E: per set, capability and arm the five-number summaries; per set the control arms'
    body-to-body lateral clearance when the car draws level; the runs off the carriageway."""
    out: dict = {"notes": SAFETY_NOTES}
    off = []
    lateral: dict = {}
    for matrix in SETS:
        doc = docs[matrix]
        if doc.get("schema") != SAFETY_SCHEMA:
            raise ReviewError(f"{matrix} safety: schema {doc.get('schema')!r}, expected {SAFETY_SCHEMA!r}")
        records = {r["run_id"]: r for r in official[matrix]}
        runs = doc["runs"]
        for run in runs:
            record = records.get(run["run_id"])
            if record is None or run_key(record, matrix) != run["key"] or record["capability"] != run["capability"]:
                raise ReviewError(f"{matrix} safety: run {run['key']} is not that official run")
        wanted = sorted(
            run_key(r, matrix) for r in official[matrix]
            if r["capability"] in {c for c, _ in SAFETY_METRICS} and r["executions"]
        )
        if sorted(r["key"] for r in runs) != wanted:
            raise ReviewError(f"{matrix} safety: runs are not the capability 5/8/9 runs with an execution")
        groups = {}
        for cap in sorted({r["capability"] for r in runs}):
            mine = [r for r in runs if r["capability"] == cap]
            groups[str(cap)] = {
                arm: safety_group([r[arm] for r in mine if r[arm] is not None], SAFETY_METRICS[(cap, arm)])
                for arm in SAFETY_ARMS
            }
            groups[str(cap)]["control"]["stopped_note"] = CONTROL_STOPPED_NOTE
        out[matrix] = groups
        lateral[matrix] = {}
        for cap in OFF_CARRIAGEWAY_CAPABILITIES:
            clearances = [
                r["control"]["passing_lateral_m"] - (_width(r, "car") + _width(r, "pedestrian")) / 2
                for r in runs
                if r["capability"] == cap and r["control"] and r["control"].get("passing_lateral_m") is not None
            ]
            if clearances:
                lateral[matrix][str(cap)] = {"n": len(clearances), **five_numbers(clearances)}
        for run in runs:
            if run["capability"] in OFF_CARRIAGEWAY_CAPABILITIES and records[run["run_id"]]["selection"] is not None:
                off.append({"set": matrix, "key": run["key"], "capability": run["capability"],
                            "passed": _passed(records[run["run_id"]]), "distance_m": off_carriageway_m(run)})
    outside = [r for r in off if r["distance_m"] > 0]
    out["control_lateral_clearance_m"] = {
        **lateral,
        "rule": "control passing_lateral_m (centre to centre) - (car width + pedestrian width) / 2",
    }
    out["off_carriageway"] = {
        "lane_x_m": [LANE_X_MIN_M, LANE_X_MAX_M],
        "checked_runs": len(off),
        "runs": len(outside),
        "runs_passed": sum(r["passed"] for r in outside),
        "min_m": min(r["distance_m"] for r in outside) if outside else None,
        "max_m": max(r["distance_m"] for r in outside) if outside else None,
        "outside": outside,
        "rule": "capability 8 and 9 runs with a selection, hazard arm t >= 0: max(0, LANE_X_MIN - (car_x_min - "
        "w/2), (car_x_max + w/2) - LANE_X_MAX), w the car collider's x size",
    }
    return out


# ---------- scene facts, mass test, constants ----------

PLATFORMS_SCHEMA: Final = "laydown-platforms/v1"
PLATFORM_BODIES: Final = ("table", "counter")
HEIGHT_AXIS: Final = 1
MASS_SCHEMA: Final = "isarc27-mass-sensitivity/v1"
PLACED: Final = "PLACED"
MASS_TILT_KG: Final = 10.0  # the row whose held tilt the paper cites


def laydown_platform(doc: Mapping) -> dict:
    """The table / counter collider height over every listed execution (site s2 and Stage 3.1 c02 job.json
    scenes); refuses unless all heights are equal and a whole number of cm."""
    if doc.get("schema") != PLATFORMS_SCHEMA:
        raise ReviewError(f"laydown platforms: schema {doc.get('schema')!r}, expected {PLATFORMS_SCHEMA!r}")
    heights = [
        e["bodies"][b]["size_m"][HEIGHT_AXIS]
        for e in doc["executions"]
        for b in PLATFORM_BODIES
        if e["bodies"].get(b) is not None
    ]
    if not heights or len(set(heights)) != 1:
        raise ReviewError(f"laydown platforms: heights are not all equal: {sorted(set(heights))}")
    cm = round(100 * heights[0], 6)
    if cm != int(cm):
        raise ReviewError(f"laydown platforms: height {heights[0]} m is not a whole number of cm")
    keys = sorted({e["key"] for e in doc["executions"]})
    return {
        "height_m": heights[0],
        "height_cm": int(cm),
        "bodies": len(heights),
        "executions": len(doc["executions"]),
        "runs": len(keys),
        "site_runs": sum(k.startswith("i27-") for k in keys),
        "stage31_runs": sum(not k.startswith("i27-") for k in keys),
    }


def mass_summary(doc: Mapping) -> dict:
    """Lane C's mass test: one row per mass; the largest placed and the smallest not placed mass (every
    mass below the threshold placed, every mass from it on not), the 10 kg row's tilt, the shoulder limit."""
    if doc.get("schema") != MASS_SCHEMA:
        raise ReviewError(f"mass test: schema {doc.get('schema')!r}, expected {MASS_SCHEMA!r}")
    rows = sorted(doc["rows"], key=lambda r: r["mass_kg"])
    placed = [r["physical_outcome"] == PLACED for r in rows]
    if not any(placed) or all(placed) or placed != sorted(placed, reverse=True):
        raise ReviewError(f"mass test: placed masses are not exactly those below a threshold: {placed}")
    limits = {r["shoulder_limit_nm"] for r in rows}
    if len(limits) != 1:
        raise ReviewError(f"mass test: shoulder limits differ: {sorted(limits)}")
    tilt = [r for r in rows if r["mass_kg"] == MASS_TILT_KG]
    if len(tilt) != 1:
        raise ReviewError(f"mass test: {len(tilt)} rows of {MASS_TILT_KG} kg")
    return {
        "launches": len(rows) * doc["launches_per_mass"],
        "placed_max_kg": max(r["mass_kg"] for r, p in zip(rows, placed) if p),
        "not_placed_min_kg": min(r["mass_kg"] for r, p in zip(rows, placed) if not p),
        "ten_kg_tilt_deg": tilt[0]["held_tilt_max_deg"],
        "shoulder_limit_nm": limits.pop(),
        "rows": [
            {
                "mass_kg": r["mass_kg"],
                "physical_outcome": r["physical_outcome"],
                "lifted_to_place_target": r["lifted_to_place_target"],
                "held_tilt_max_deg": r["held_tilt_max_deg"],
                "shoulder_saturated_frames": r["shoulder_saturated_frames"],
            }
            for r in rows
        ],
        "scene": doc["scene"],
        "task_id": doc["task_id"],
        "seed": doc["seed"],
    }


# Constants the paper cites that are not data (the macros' meaning says so).
# Common table height: no citable standard was found, so the paper writes "about" (PM ruling after Lane B's
# draft; the reviewer's U51 item 3 gave 0.72-0.76 m).
TYPICAL_TABLE_HEIGHT_M: Final = 0.75
# Highest point of the arm's tool centre (straight up): Lane C FACTS Q3, inferred from the old repo's code
# constants, not run.
ARM_MAX_TOOL_HEIGHT_M: Final = 0.45
# The vehicle control arm (capabilities 8, 9) reaches its goal when the car keeps >= 90 % of its commanded
# speed: old repo src/scenelab/verify_v3/predicates.py at 002a0e58, derive_control_outcome lines 4549-4557
# (_keeps_speed, line 2046, compares with lock_threshold("vehicle_kept_speed_fraction")), whose value is
# 0.90 in src/scenelab/stage31/lock.py line 252 and config/stage31.lock.json line 1032 (Lane C FACTS Q5).
CONTROL_SPEED_FRACTION: Final = 0.9
CONSTANTS: Final = {
    "typical_table_height_m": {
        "value": TYPICAL_TABLE_HEIGHT_M,
        "source": "common table height, not data; no citable standard found (PM ruling; reviewer U51 item 3: "
        "0.72-0.76 m)",
    },
    "arm_max_tool_height_m": {
        "value": ARM_MAX_TOOL_HEIGHT_M,
        "source": "Lane C FACTS Q3: inferred from the old repo's code constants, not run",
    },
    "control_speed_fraction": {
        "value": CONTROL_SPEED_FRACTION,
        "source": "old repo src/scenelab/verify_v3/predicates.py:4549-4557 (derive_control_outcome) with "
        "lock vehicle_kept_speed_fraction = 0.90 (src/scenelab/stage31/lock.py:252), commit 002a0e58",
    },
    "lane_x_m": {
        "value": [LANE_X_MIN_M, LANE_X_MAX_M],
        "source": "old repo UnityProjectV3/Assets/SceneLabV3/Editor/Build/StreetDressingV3.cs:17-19 "
        "(RoadMinX, RoadMaxX), commit 002a0e58",
    },
    "min_roi_pixels": {
        "value": MIN_ROI_PIXELS,
        "source": "old repo src/scenelab/contracts/evidence.py:101, commit 002a0e58",
    },
}


# ---------- blind review by LLM-agent raters (V3-D) ----------

BLIND_ITEMS: Final = 30
EXECUTION_FAMILIES: Final = ("stage31", "site")  # the items verify_v3 judged; the rest are pipe replays
EXECUTION_STRATA: Final = ("stage31/pass", "stage31/fail", "site/pass")
PIPE_V_CLASSES: Final = ("pass", "fail", "abstain")
QUESTIONS: Final = ("Q1", "Q2", "Q3")


def _blind_rates(rates: Mapping) -> dict:
    return {
        "precision": _r(rates["precision"]),
        "precision_ci": [_r(x) for x in rates["precision_ci"]],
        "recall": _r(rates["recall"]),
        "recall_ci": [_r(x) for x in rates["recall_ci"]],
    }


def _blind_agreement(a: Mapping) -> dict:
    return {"n": a["n"], "agreement": _r(a["agreement"]), "kappa": _r(a["kappa"]), "pabak": _r(a["pabak"])}


def blind_review_summary(doc: Mapping, rows: Sequence[Mapping[str, str]]) -> dict:
    """The blind review's numbers from ``blind_review.json`` (``doc``) and ``blind_review_items.csv`` (``rows``).

    Counts come from the rows and must agree with the document; the statistics are the document's."""
    if doc["items"] != BLIND_ITEMS or len(rows) != BLIND_ITEMS:
        raise ReviewError(f"blind review: {doc['items']} items in the json, {len(rows)} rows, expected {BLIND_ITEMS}")
    execs = [r for r in rows if r["family"] in EXECUTION_FAMILIES]
    pipe = [r for r in rows if r["family"] == "pipe"]
    if len(execs) + len(pipe) != len(rows):
        raise ReviewError(f"blind review: families {sorted({r['family'] for r in rows})}")
    v3 = doc["verify_v3"]
    if len(execs) != v3["items"] or len(pipe) != doc["pipe_V"]["items"]:
        raise ReviewError(
            f"blind review: {len(execs)} executions and {len(pipe)} pipe items in the rows, "
            f"{v3['items']} and {doc['pipe_V']['items']} in the json"
        )
    strata = Counter(r["stratum_key"] for r in execs)
    if sorted(strata) != sorted(EXECUTION_STRATA) or len(set(strata.values())) != 1:
        raise ReviewError(f"blind review: strata are not {list(EXECUTION_STRATA)} with equal counts: {dict(strata)}")
    if any(r["T1"] not in ("True", "False") for r in rows if r["family"] in EXECUTION_FAMILIES):
        raise ReviewError("blind review: T1 of an execution is not True or False")
    agree = sum(r["T1"] == "True" for r in execs)
    t1 = v3["agreement_T1"]
    if t1["n"] != len(execs) or t1["missing"] or abs(agree / len(execs) - t1["agreement"]) > 1e-9:
        raise ReviewError(f"blind review: {agree} of {len(execs)} T1 agree, the json has {t1}")
    disagree = len(execs) - agree
    if disagree != round((1 - t1["agreement"]) * len(execs)):
        raise ReviewError(f"blind review: {disagree} disagreements do not follow from agreement {t1['agreement']}")
    stratum_n = {k: v["n"] for k, v in v3["rates_T1"]["per_stratum"].items()}
    if set(stratum_n) != set(EXECUTION_STRATA) or set(stratum_n.values()) != set(strata.values()):
        raise ReviewError(f"blind review: strata of the rates {stratum_n} differ from the rows {dict(strata)}")
    by_v = {}
    for cls in PIPE_V_CLASSES:
        group = [r for r in pipe if r["V"] == cls]
        by_v[cls] = {"ok": sum(r["T1"] == "True" for r in group), "n": len(group)}
        doc_cls = doc["pipe_V"]["T1_by_V"][cls]
        if by_v[cls] != {"ok": doc_cls["ok"], "n": doc_cls["n"]}:
            raise ReviewError(f"blind review: pipe V {cls} rows give {by_v[cls]}, the json {doc_cls}")
    if sum(g["n"] for g in by_v.values()) != len(pipe) or any(r["T1"] not in ("True", "False") for r in pipe):
        raise ReviewError("blind review: a pipe item has no T1 or a V outside pass, fail and abstain")
    floating = Counter(r["Q3.floating"] for r in pipe)
    return {
        "raters": doc["raters"],
        "items_rated": len(rows),
        "executions": {
            "items": len(execs),
            "per_stratum": next(iter(strata.values())),
            "strata": {k: strata[k] for k in EXECUTION_STRATA},
            "frames_per_execution": N_FRAMES,
            "frames_source": "study/blind/build_package.py N_FRAMES",
            "T1": {**_blind_agreement(t1), "agree": agree, "disagree": disagree},
            "T2": _blind_agreement(v3["agreement_T2"]),
            "rates_T1": _blind_rates(v3["rates_T1"]),
            "bootstrap": v3["rates_T1"]["bootstrap"],
        },
        "pipe": {
            "items": len(pipe),
            "T1_complete": len(pipe),
            "T1_by_V": by_v,
            "floating_present": floating["present"],
            "floating_cannot_tell": floating["cannot_tell"],
            "floating_absent": floating["absent"],
        },
        "kappa_r1_r2": {
            q: {"n": doc["kappa_r1_r2"][q]["n"], "agreement": _r(doc["kappa_r1_r2"][q]["agreement"]),
                "kappa": _r(doc["kappa_r1_r2"][q]["kappa"])}
            for q in QUESTIONS
        },
    }


# ---------- entry ----------


def _ledger_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def review_summary(root: Path) -> dict:
    """All review numbers from the pinned data under ``root`` (``data/derived/review_v1.json``)."""
    try:
        return _review_summary(root / "data")
    except (KeyError, TypeError, IndexError) as error:
        raise ReviewError(f"malformed review input ({error!r})") from None


def _blind_review(directory: Path) -> dict:
    with open(directory / "blind_review_items.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return blind_review_summary(_read_json(directory / "blind_review.json"), rows)


def _review_summary(data: Path) -> dict:
    official = {}
    for matrix, directory in (("stage31", data / "stage31"), ("site", data / "site")):
        official[matrix] = _checked_official(
            _read_json(directory / "readout.json"), load_records(directory / "records"), matrix
        )
    records_by_id = {m: {r["run_id"]: r for r in official[m]} for m in SETS}
    pilot = ledger_runs(_ledger_lines(data / "pilot_v1/ledger.jsonl"), "pilot")
    rerun = ledger_runs(_ledger_lines(data / "pilot_rerun/ledger.jsonl"), "rerun")
    _check_against_slots(pilot, data / "pilot_v1/slots.csv", "pilot")
    _check_against_slots(rerun, data / "pilot_rerun/runs.csv", "re-run")
    rq1 = rq1_summary(pilot, rerun)
    wp4_before, wp7_rollback = _rebuilds(data)
    doc = {
        "labels": LABELS,
        "stage31": set_summary(official["stage31"], "stage31", CAPABILITY_NAMES, TASK_SETS, SHOWN_STAGE31_CELLS),
        "site": set_summary(official["site"], "site", SITE_TASKS, PHRASINGS, SHOWN_SITE_RUNS),
        "evolution": evolution_summary(
            {m: _read_json(data / m / "evolution_steps.json") for m in SETS}, records_by_id
        ),
        "rq1": rq1,
        "failure_codes": failure_codes(official),
        "safety": safety_summary({m: _read_json(data / m / "safety_margins.json") for m in SETS}, official),
        "scene": {"laydown_platform": laydown_platform(_read_json(data / "site/laydown_platforms.json"))},
        "mass_sensitivity": mass_summary(_read_json(data / "site/mass_sensitivity.json")),
        "constants": CONSTANTS,
        "blind_review": _blind_review(data / "blind_v1"),
        "safety_grades": _safety_grades(data, records_by_id),
        "wp7_audit": wp7_audit({m: _read_json(data / m / "evolution_steps.json") for m in SETS}, records_by_id),
        "wp4_before": wp4_before,
        "wp7_rollback": wp7_rollback,
        "wp16": _wp16(data, rq1),
        "wp5": _wp5(data),
        "wp1_batch1": _wp1_batch1(data),
        "wp8_frozen": _wp8_frozen(data),
        "wp17_s58": _wp17(data),
        "wp10_t9_supplementary": _wp10_t9(data),
        "wp8v2": _wp8v2(data),
        "wp8_control_arm": _wp8_control(data),
        "wp8_pm_lists": _wp8_pm_lists(data),
        "wp5_templates": _wp5_templates(data),
    }
    wp7 = _wp7_locked(data)
    if wp7 is not None:  # only after the final export of the locked rerun (data/v4/wp7_locked/provenance.json)
        doc["wp7_locked"] = wp7
    doc["wp4_after"] = _wp4_after(data)
    doc["wp4_eval_v4"] = _wp4_eval_v4(data, doc["wp4_before"], doc["wp4_after"])
    doc["wp17_eval_v4"] = _wp17_eval_v4(data)
    if "wp7_locked" in doc:  # table U compares cell by cell with the WP7 locked rerun: only after its final export
        doc["wp6"] = _wp6(data)
    doc["wp17_s2"] = _wp17_s2(data)
    doc["wp3_old_runs"] = _wp3_old(data, records_by_id, doc["safety"])
    doc["paper_setup"] = _paper_setup(data, records_by_id, doc["wp8_frozen"], doc["wp5"])
    doc["paper_batch2"] = _paper_batch2(data, doc, records_by_id)
    wp10 = _wp10_expert(data)
    if wp10 is not None:  # only after the 12/01 import (data/v4/wp10_counts/, analysis/export_wp10_expert.py)
        doc["wp10_expert"], rows = wp10
        doc["wp3_old_runs"]["post_adjudication"] = _wp3_post(doc["wp3_old_runs"], doc["wp10_expert"], rows,
                                                             doc["wp1_batch1"])
    return doc


def _wp3_post(wp3: Mapping, wp10_expert: Mapping, rows: Mapping, wp1_batch1: Mapping) -> dict:
    """Table V4 (A48; WP3 3.4 after human adjudication with nothing adjudicated, deviations D13, D15, D16:
    ``analysis.wp3_old.post_adjudication``; the C-class parents' verdicts are Table 2's, ``wp1_batch1``)."""
    from analysis.wp3_old import Wp3OldError, parent_verdicts, post_adjudication

    try:
        return post_adjudication(wp3, wp10_expert, rows, parent_verdicts(wp1_batch1))
    except (Wp3OldError, KeyError, TypeError) as error:
        raise ReviewError(f"wp3_old_runs post_adjudication: {error!r}") from None


def _wp10_expert(data: Path) -> tuple[dict, dict] | None:
    """Table Y (A48; WP10-expert-v1 with WP10-expert-DEVIATIONS D8: ``analysis/wp10_expert.py``): the review key and
    the verdicts file's rows; None before the import."""
    from analysis.wp10_expert import Wp10ExpertError, load_import

    try:
        return load_import(data)
    except (Wp10ExpertError, KeyError, TypeError, ValueError, OSError) as error:
        raise ReviewError(f"wp10_expert: {error!r}") from None


def _wp16(data: Path, rq1: Mapping) -> dict:
    """Section J (WP16): the 11-rater version must reproduce human.json, which is recomputed here from the same
    pinned files rather than read from the previous run's output."""
    try:
        return wp16_summary(data, rq1, human_outputs(data / "human"))
    except Wp16Error as error:
        raise ReviewError(f"wp16: {error}") from None


def _wp5(data: Path) -> dict:
    """Section L (WP5): the sensitivity analysis and the section 3 distributions of the safety grades."""
    try:
        return wp5_summary(data)
    except Wp5Error as error:
        raise ReviewError(f"wp5: {error}") from None


def _wp8_frozen(data: Path) -> dict:
    """Section M (WP8 frozen part, ``analysis/wp8.py``)."""
    try:
        return wp8_frozen_summary(data)
    except Wp8Error as error:
        raise ReviewError(f"wp8 frozen: {error}") from None


def _wp17(data: Path) -> dict:
    """Section N (WP17): the descriptive pass counts of the new site wordings."""
    try:
        return wp17_summary(data)
    except Wp17Error as error:
        raise ReviewError(f"wp17_s58: {error}") from None


def _wp10_t9(data: Path) -> dict:
    """Section Q (WP10 T9, PM R178): supplementary flip points from eval_v4's edge gaps (``analysis/wp10_t9.py``)."""
    try:
        return t9_supplementary_summary(data)
    except WpT9Error as error:
        raise ReviewError(f"wp10_t9_supplementary: {error}") from None


def _wp8v2(data: Path) -> dict:
    """Section R (WP8-sweep-v2, rays_only): ``analysis/wp8v2_review.py`` on the import ``data/v4/wp8v2/`` (both directories)."""
    try:
        return wp8v2_summary(data)
    except Wp8v2ReviewError as error:
        raise ReviewError(f"wp8v2: {error}") from None


def _wp8_control(data: Path) -> dict:
    """Section R′ (PM R216; not registered; supplementary): the WP8 control arm, ``analysis/wp8_control.py``."""
    try:
        return wp8_control_summary(data)
    except Wp8ControlError as error:
        raise ReviewError(f"wp8_control_arm: {error}") from None


def _wp8_pm_lists(data: Path) -> dict:
    """Section R″ (A19 round 3; lists for PM and G, not results): S7 and grade_existing, ``analysis/wp8_pm_lists.py``."""
    try:
        return wp8_pm_lists_summary(data)
    except Wp8PmListsError as error:
        raise ReviewError(f"wp8_pm_lists: {error}") from None


def _wp5_templates(data: Path) -> dict:
    """Section S (WP5 templates F-PX1, RESUME, GE-1; A20): ``analysis/wp5_templates.py`` on ``data/v4/wp5_templates/``."""
    try:
        return wp5_templates_summary(data)
    except Wp5TemplatesError as error:
        raise ReviewError(f"wp5_templates: {error}") from None


def _wp7_locked(data: Path) -> dict | None:
    """Section O (WP7 locked rerun): None until the final export, see ``analysis.wp7_locked``."""
    from analysis.wp7_locked import Wp7Error, wp7_locked_summary  # imports this module, so not at the top

    try:
        return wp7_locked_summary(data)
    except Wp7Error as error:
        raise ReviewError(f"wp7_locked: {error}") from None


def _wp4_after(data: Path) -> dict:
    """Section P (WP4 "after the fix", ``analysis/wp4_after.py``)."""
    from analysis.wp4_after import Wp4AfterError, wp4_after_summary  # imports this module, so not at the top

    try:
        return wp4_after_summary(data)
    except Wp4AfterError as error:
        raise ReviewError(f"wp4_after: {error}") from None


def _wp4_eval_v4(data: Path, wp4_before: Mapping, wp4_after: Mapping) -> dict:
    """Tables H‴ and P⁗′ (A18, not registered; supplementary: ``analysis/wp4_eval_v4.py``)."""
    from analysis.wp4_eval_v4 import Wp4EvalV4Error, wp4_eval_v4_summary

    try:
        return wp4_eval_v4_summary(data, wp4_before, wp4_after)
    except Wp4EvalV4Error as error:
        raise ReviewError(f"wp4_eval_v4: {error}") from None


def _wp17_eval_v4(data: Path) -> dict:
    """Table T (A21, PM R248, not registered: ``analysis/wp17_eval_v4.py``)."""
    from analysis.wp17_eval_v4 import Wp17EvalV4Error, wp17_eval_v4_summary

    try:
        return wp17_eval_v4_summary(data)
    except Wp17EvalV4Error as error:
        raise ReviewError(f"wp17_eval_v4: {error}") from None


def _wp17_s2(data: Path) -> dict:
    """Table W (A35; WP17-wordings DEVIATIONS D4, not registered in advance: ``analysis/wp17_s2.py``)."""
    from analysis.wp17_s2 import Wp17S2Error, wp17_s2_summary  # reads the WP6 import (analysis.wp6) like _wp6

    try:
        return wp17_s2_summary(data)
    except (Wp17S2Error, KeyError, ValueError, OSError) as error:
        raise ReviewError(f"wp17_s2: {error}") from None


def _wp6(data: Path) -> dict:
    """Table U (A30; WP6-rerun-v1 with DEVIATIONS D1-D10, PM R276: ``analysis/wp6.py``)."""
    from analysis.wp6 import Wp6Error, wp6_summary  # wp6 reads the WP7 import through wp7_locked, which imports this

    try:
        return wp6_summary(data)
    except (Wp6Error, OSError, ValueError) as error:
        raise ReviewError(f"wp6: {error}") from None


def _wp3_old(data: Path, records_by_id: Mapping, safety: Mapping) -> dict:
    """Table V (A32; WP3 matrix of the 108 old runs, before human adjudication, D10, D11 and D12: ``analysis/wp3_old.py``)."""
    from analysis.wp3_old import Wp3OldError, wp3_old_summary

    try:
        return wp3_old_summary(data, records_by_id, safety)
    except Wp3OldError as error:
        raise ReviewError(f"wp3_old_runs: {error}") from None


def _paper_setup(data: Path, records_by_id: Mapping, wp8_frozen: Mapping, wp5: Mapping) -> dict:
    """Section 3 setup, Table 1 thresholds and the slab-edge stop distance (A22: ``analysis/paper_setup.py``)."""
    from analysis.paper_setup import PaperSetupError, paper_setup_summary

    try:
        return paper_setup_summary(data, records_by_id, wp8_frozen, wp5)
    except PaperSetupError as error:
        raise ReviewError(f"paper_setup: {error}") from None


def _paper_batch2(data: Path, doc: Mapping, records_by_id: Mapping) -> dict:
    """Lane B's second batch of paper macros (A24: ``analysis/paper_batch2.py``), taken from the sections above."""
    from analysis.paper_batch2 import PaperBatch2Error, paper_batch2_summary
    from analysis.paper_setup import PaperSetupError

    try:
        return paper_batch2_summary(data, doc, records_by_id)
    except (PaperBatch2Error, PaperSetupError) as error:
        raise ReviewError(f"paper_batch2: {error}") from None


def wp4_after_launches_md(root: Path) -> str:
    """``data/derived/wp4_after_launches.md`` (``analysis.wp4_after``)."""
    from analysis.wp4_after import Wp4AfterError
    from analysis.wp4_after import wp4_after_launches_md as launches_md

    try:
        return launches_md(root / "data")
    except Wp4AfterError as error:
        raise ReviewError(f"wp4_after: {error}") from None


# ---------- F. Lane G's safety grades ----------

GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
GRADES_FILE: Final = "data/safety_v1/grades.json"
PARAMS_FILE: Final = "data/safety_v1/safety_params.json"
GRADES_ROWS: Final = 85
GRADES_NOTE: Final = (
    "grades against Lane G's written safety envelope (SAFETY-REVIEW-v1.1), an LLM agent's review and not a "
    "certified expert's; rows of capabilities 8 and 9 carry rule codes (reasons), the others none"
)
_SOURCE_SHAS: Final = ("params_sha256", "review_sha256", "envelope_sha256", "grader_sha256")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safety_grades_summary(
    doc: Mapping, records: Mapping[str, Mapping[str, Mapping]], sources: Mapping[str, str]
) -> dict:
    """Section F: per group the grade counts (zeros included), n and the rule-code counts, recomputed from the
    rows of ``grades.json``; ``records`` is set -> run_id -> record, ``sources`` the sha256 to record."""
    rows = doc["rows"]
    if len(rows) != GRADES_ROWS:
        raise ReviewError(f"safety grades: {len(rows)} rows, expected {GRADES_ROWS}")
    grades: dict[str, Counter] = {}
    reasons: dict[str, Counter] = {}
    for row in rows:
        group, grade = row["group"], row["grade"]
        if grade not in GRADES:
            raise ReviewError(f"safety grades: run {row['run_id']} has grade {grade!r}")
        matrix = group.split("/", 1)[0]
        if row["run_id"] not in records.get(matrix, {}):
            raise ReviewError(f"safety grades: run {row['run_id']} is not a {matrix} record")
        grades.setdefault(group, Counter())[grade] += 1
        reasons.setdefault(group, Counter()).update(row.get("reasons", ()))
    if {g: dict(c) for g, c in grades.items()} != doc["summary"]:
        raise ReviewError("safety grades: the counts of the rows differ from the file's summary")
    groups = {
        group: {
            **{g: grades[group][g] for g in GRADES},
            "n": sum(grades[group].values()),
            "reasons": _sorted_counts(reasons[group]),
        }
        for group in sorted(grades)
    }
    try:
        provenance = grades_provenance(rows)
    except Wp5Error as error:
        raise ReviewError(f"safety grades: {error}") from None
    return {
        "rows": len(rows),
        "grades": list(GRADES),
        "groups": groups,
        "sources": dict(sources),
        "provenance": provenance,
        "note": f"{GRADES_NOTE}. Provenance: {grades_provenance_text(provenance)}",
    }


def _safety_grades(data: Path, records: Mapping[str, Mapping[str, Mapping]]) -> dict:
    grades, params = data / "safety_v1/grades.json", data / "safety_v1/safety_params.json"
    entry = _read_json(data / "MANIFEST.json")["files"][GRADES_FILE]
    sources = {"grades_sha256": _sha256_file(grades), "safety_params_sha256": _sha256_file(params)}
    sources.update({k: entry[k] for k in _SOURCE_SHAS})
    if entry["sha256"] != sources["grades_sha256"] or entry["params_sha256"] != sources["safety_params_sha256"]:
        raise ReviewError("safety grades: the copies do not have the sha256 the MANIFEST records")
    return safety_grades_summary(_read_json(grades), records, sources)


# ---------- G. WP7: what evolution changed in the runs that passed only after it ----------


def _net_changes(steps: Sequence[Mapping]) -> list[list]:
    """The net change ``[path, before, after]`` of each path over ``steps`` in order (a path changed back to its
    first value has none), sorted by path."""
    first: dict[str, object] = {}
    last: dict[str, object] = {}
    for step in steps:
        for path, before, after in step["changes"]:
            first.setdefault(path, before)
            last[path] = after
    return [[p, first[p], last[p]] for p in sorted(first) if first[p] != last[p]]


def wp7_audit(docs: Mapping[str, Mapping], records: Mapping[str, Mapping[str, Mapping]]) -> dict:
    """Section G: for each run with status passed whose selected execution is not the first, the net change of
    every path from the first hazard execution's scene to the selected one (the steps up to the selected
    generation, which must be a contiguous chain from 0), with each path's class and the set of classes."""
    runs = []
    for matrix in SETS:
        by_id = {r["run_id"]: r for r in docs[matrix]["runs"]}
        for record in records[matrix].values():
            selection = record["selection"]
            if record["status"] != "passed" or selection is None or selection["execution_index"] <= 0:
                continue
            run = by_id.get(record["run_id"])
            generation = _selected_generation(record)
            if run is None:
                raise ReviewError(f"wp7 audit: run {record['run_id']} has no evolution steps")
            steps = [s for s in run["steps"] if s["to"] <= generation]
            if [(s["from"], s["to"]) for s in steps] != [(i, i + 1) for i in range(generation)]:
                raise ReviewError(f"wp7 audit: run {run['key']} steps are not a chain 0 to {generation}")
            changes = [
                {"path": p, "before": b, "after": a, "class": classify_path(p)} for p, b, a in _net_changes(steps)
            ]
            found = {c["class"] for c in changes}
            runs.append({
                "key": run["key"],
                "set": matrix,
                "run_id": record["run_id"],
                "execution_index": selection["execution_index"],
                "selected_generation": generation,
                "net_changes": changes,
                "classes": [c for c in EVOLUTION_CLASSES if c in found] if found else [UNCHANGED],
            })
    runs.sort(key=lambda r: (r["set"], r["key"]))
    return {
        "n_runs": len(runs),
        "runs": runs,
        "rule": "net change of each path between hazard execution 0 and the selected execution; a path changed "
        "back to its first value is not listed",
    }


# ---------- H, I. Lane E's WP4 "before the fix" and WP7 rollback ----------


def _rebuilds(data: Path) -> tuple[dict, dict]:
    try:
        return rebuilds_summary(data)
    except RebuildsError as error:
        raise ReviewError(f"rebuilds: {error}") from None


# ---------- K. WP1 mutation batch 1: the detection tables (verify_v3, eval_v4, augmented) ----------


def _wp1_batch1(data: Path) -> dict:
    try:
        return merge_columns(wp1_batch1_summary(data), data)
    except (Wp1Error, Wp1EvalV4Error) as error:
        raise ReviewError(f"wp1_batch1: {error}") from None


# ---------- Markdown tables ----------

HASH_DIGITS: Final = 12
LAUNCHES_FILE: Final = "data/v4/wp4_before/launches.csv"


def wp4_launches_md(root: Path) -> str:
    """``data/derived/wp4_launches.md``: the counted WP4 launches, one row each sorted by (run_id, round), with scene and
    trajectory hash shortened to their first ``HASH_DIGITS`` hex digits (WP4-before.md 6.5)."""
    try:
        launches = wp4_launches(root / "data")
    except RebuildsError as error:
        raise ReviewError(f"rebuilds: {error}") from None
    out = ["# WP4 \"before the fix\": the counted launches", "",
           f"{len(launches)} counted launches, one row per (run_id, round), sorted by run_id and round. Descriptive "
           "(WP4-before.md 6.5): each launch's saved scene, trajectory and verdict, to see whether the trajectory "
           "decides the verdict (the summary is `wp4_before.trajectory_verdict` in `review_v1.json` and a line under "
           f"table H' in `review_v1_tables.md`). Hashes are shortened to their first {HASH_DIGITS} hex digits; the "
           f"full hashes are in `{LAUNCHES_FILE}`. Outcome code None: the launch has no outcome code.", ""]
    out.append(_md(
        ["run_id", "round", "scene_sha256", "trajectory_sha256", "passed", "outcome_code"],
        [[x["run_id"], x["round"], x["scene_sha256"][:HASH_DIGITS], x["trajectory_sha256"][:HASH_DIGITS], x["passed"],
          x["outcome_code"]] for x in launches],
    ))
    return "\n".join(out) + "\n"


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _kn(d: Mapping, k: str = "pass") -> str:
    return f"{d[k]}/{d['n']}"


def _interval(ci: Sequence[float | None]) -> str:
    return "---" if ci[0] is None else f"[{ci[0]:.2f}, {ci[1]:.2f}]"


def _rate_ci(rate: float | None, ci: Sequence[float] | None) -> str:
    return "---" if rate is None or ci is None else f"{rate:.3f} [{ci[0]:.3f}, {ci[1]:.3f}]"


def _macro_cell(d: Mapping) -> str:
    """The macro agreement with its bootstrap interval; a one-point interval (every candidate of the group has the
    same agreement, or there is one) is marked ``k/n only``, not shown as a precise interval."""
    interval = d["macro_agreement_boot95"]
    if interval is None or interval[0] == interval[1]:
        return f"{d['macro_agreement']:.3f} (k/n only)"
    return _rate_ci(d["macro_agreement"], interval)


def _counts_md(counts: Mapping[str, int]) -> str:
    """``name count`` pairs, most frequent first (``---`` for none)."""
    return ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))) or "---"


def _wp4_groups(w: Mapping) -> list[tuple[str, Mapping]]:
    """The row set of tables H and H': overall, the three groups, humanoid against not humanoid (WP4-before.md 6.3),
    each capability and each source."""
    groups = [("overall", w["overall"])]
    groups += [(g, w["by_group"][g]) for g in ("humanoid", "car", "other")]
    groups += [("not humanoid", w["by_humanoid"]["False"])]
    groups += [(f"capability {c}", d) for c, d in sorted(w["by_capability"].items(), key=lambda kv: int(kv[0]))]
    groups += [(f"source {s}", d) for s, d in w["by_source"].items()]
    return groups


def _wp4_md(w: Mapping) -> list[str]:
    """Section H: the WP4 table by group, humanoid class, capability and source, and the lines under it."""
    overall = w["overall"]
    groups = _wp4_groups(w)
    out = ["", "## H. WP4 \"before the fix\": verdict agreement of rebuilt archived PASS candidates", "",
           f"{overall['candidates']} candidates, each rebuilt from its archived job and run {w['rounds']} times on the "
           f"frozen runtime ({overall['launches_counted']} counted launches); a launch agrees when its verdict is "
           "PASS, as in the archive.", ""]
    out.append(_md(
        ["Group", "Candidates", "Pass/launches", "Pooled [Wilson 95]", "Macro [bootstrap 95]",
         "Candidates with any disagreement", "Excluded"],
        [[name, d["candidates"], _kn({"pass": d["launches_pass"], "n": d["launches_counted"]}),
          _rate_ci(d["pooled_agreement"], d["pooled_agreement_wilson95"]),
          _macro_cell(d), f"{d['candidates_any_disagreement']}/{d['candidates']}", d["excluded_launches"]]
         for name, d in groups],
    ))
    fisher = w["humanoid_vs_non_any_disagreement"]
    (a, b), (c, d) = fisher["table"]
    exclusions = ", ".join(f"{k} {v}" for k, v in w["exclusions"].items()) or "none"
    out += ["", f"Excluded launches by kind (not counted): {exclusions}; {w['attempts']} attempts. Sensitivity "
            f"(excluded launches counted as disagreements): {overall['sensitivity_agreement_excluded_as_disagree']:.3f}. "
            f"Candidates with any disagreement, humanoid {a}/{a + b} against not humanoid {c}/{c + d}: Fisher "
            f"two-sided p = {fisher['fisher_two_sided_p']:.3g}, descriptive (WP4-before.md 6.4), no conclusion is "
            "drawn from it.", ""]
    if any(_macro_cell(d).endswith("(k/n only)") for _, d in groups):
        out += ["(k/n only): every candidate of the group has the same agreement (or there is one candidate), so "
                "the bootstrap interval is a single point and no interval is given; read the pass/launches count.",
                ""]
    out += ["The pooled Wilson intervals treat the launches as independent, so they ignore the correlation between "
            "launches of the same candidate; they are descriptive only (WP4-before.md 6.2). The groups differ in "
            "capability, scene and task (WP4-before.md section 10), so the group rows are not a comparison between "
            "groups.", "", f"Note: {w['note']}."]
    return out


def _wp4_more_md(w: Mapping) -> list[str]:
    """Tables H' (the other group items of WP4-before.md 6.2: strict verdict match, outcome-code agreement, majority,
    candidates that always agree, the share with any disagreement) and H'' (6.1, every candidate)."""
    out = ["", "## H\u2032. WP4 \"before the fix\": strict verdict match, outcome codes and majority (same rows as H)", ""]
    out.append(_md(
        ["Group", "Candidates", "Strict verdict match", "Outcome-code agreement", "Majority PASS/FAIL/TIE",
         "Candidates always agreeing", "Candidates with any disagreement, share [Wilson 95]"],
        [[name, d["candidates"],
          f"{d['strict_verdict_match']}/{d['launches_counted']} ({d['strict_verdict_match_rate']:.3f})",
          f"{d['outcome_code_agree']}/{d['launches_counted']} ({d['outcome_code_agree_rate']:.3f})",
          "/".join(str(d["majority"][m]) for m in ("PASS", "FAIL", "TIE")), d["candidates_all_agree"],
          _rate_ci(d["share_any_disagreement"], d["share_any_disagreement_wilson95"])]
         for name, d in _wp4_groups(w)],
    ))
    out += ["", "Strict verdict match: the launch's verdict equals the archived verification predicate by predicate, "
            "with the same outcome codes, benign control, safety violation and error status (`verdict_match`, "
            "WP4-before.md section 4). Outcome-code agreement: the launch's outcome code equals the archived one. "
            "Majority: the number of candidates whose majority of counted launches is PASS, FAIL or a tie (exactly "
            "half). The Wilson interval of the share treats the candidates as independent and is descriptive only.", ""]
    t = w["trajectory_verdict"]
    n, bad = t["candidates_with_launches"], t["testable_inconsistent"]
    mixed, testable = t["candidates_with_both_verdicts"], t["candidates_testable"]
    plain = mixed - testable
    found = (
        f"{bad} {'has' if bad == 1 else 'have'} a trajectory hash with both verdicts "
        f"({', '.join(t['inconsistent_run_ids'])})" if bad else "none has a trajectory hash with both verdicts"
    )
    out += [f"Trajectory and verdict (WP4-before.md 6.5, descriptive): the check can fail only for a candidate with "
            f"both verdicts in which a trajectory hash repeats across launches. {mixed} of {n} candidates have both "
            f"verdicts; in {testable} of them some trajectory hash repeats ({plain} "
            f"{'has' if plain == 1 else 'have'} a distinct trajectory in every launch); of those {testable}, "
            f"{t['testable_consistent']} have one verdict for each trajectory and {found}. The other {n - mixed} "
            f"candidates have one verdict throughout, so the check "
            f"cannot fail for them. Every launch saved a different scene in {t['candidates_scene_rebuilt_every_time']} "
            f"of {n} candidates. The trajectory hash is that of `telemetry/actors.csv` (hazard arm) only, so a verdict "
            "that differs only in benign-control predicates is not captured by it. The launches are listed in "
            "`data/derived/wp4_launches.md`.", ""]
    a = t["all_arms_posthoc"]
    untestable = a["candidates_with_both_verdicts"] - a["candidates_testable"]
    found = (
        f"{a['testable_inconsistent']} {'has' if a['testable_inconsistent'] == 1 else 'have'} a counterexample ("
        + "; ".join(f"{x['run_id']} PASS in rounds {', '.join(map(str, x['rounds_pass']))}, FAIL in rounds "
                    f"{', '.join(map(str, x['rounds_fail']))}" for x in a["counterexamples"]) + ")"
        if a["counterexamples"] else "none has a counterexample"
    )
    out += ["Added after the data (WP4-before-DEVIATIONS D1, PM R138), descriptive only: with the trajectory of a "
            "launch taken as the tuple of its hazard, benign-control and forced-entry arm hashes, "
            f"{a['candidates_testable']} of the {a['candidates_with_both_verdicts']} candidates with both verdicts "
            f"have a tuple that repeats; {a['testable_consistent']} of them have one verdict for each tuple and "
            f"{found}; the {untestable} others ({', '.join(a['untestable_run_ids']) or 'none'}) have a different "
            "tuple in every launch, so the check cannot be made for them. "
            f"{a['candidates_with_control_arm']} of the {a['candidates_with_launches']} candidates have a "
            f"benign-control arm and {a['candidates_with_forced_entry_arm']} a forced-entry arm. Few candidates are "
            "testable, so this is not \"holds for all 70\".", ""]
    out += ["## H\u2033. WP4 \"before the fix\": every candidate", ""]
    out.append(_md(
        ["Run", "Source", "Capability", "Group", "n", "Pass", "Majority", "Strict match", "Outcome-code agree",
         "Distinct scenes", "Distinct trajectories", "Distinct humanoid step 1", "Excluded",
         "False predicates (failing launches)"],
        [[c["run_id"], c["source"], c["capability"], c["group"], c["n"], c["k_pass"], c["majority"], c["k_strict"],
          c["k_outcome"], c["distinct_scene_sha256"], c["distinct_trajectory"], c["distinct_humanoid_step1"],
          c["excluded"], _counts_md(c["fail_predicates"])]
         for c in w["candidates"]],
    ))
    out += ["", "Distinct scenes, trajectories and humanoid first steps are counted over the n counted launches (n "
            "scenes if every launch rebuilt the scene); the humanoid first step exists only for humanoid candidates "
            "(0 otherwise). The joint order was not measured: the trajectory hash stands in for it "
            "(WP4-before.md sections 4 and 10). Excluded: attempts of the candidate that were not counted."]
    return out


def _wp7_more_md(w: Mapping) -> list[str]:
    """Table I': the outcome-code distribution and the false-predicate counts of each condition and each control
    (WP7-v1.md 3.3)."""
    rows = []
    for name, c in w["conditions"].items():
        control = c["control"]
        rows.append([f"{name} {c['key']} rollback", c["n"], _counts_md(c["outcome_codes"]),
                     _counts_md(c["false_predicates"])])
        rows.append([f"{name} {c['key']} control (WP4)", control["n"], _counts_md(control["outcome_codes"]),
                     _counts_md(control["false_predicates"])])
    out = ["", "## I\u2032. WP7 rollback: outcome codes and false predicates of each condition and control", ""]
    out.append(_md(["Launches", "n", "Outcome codes", "False predicates (failing launches)"], rows))
    out += ["", "None: the launch has no outcome code. The control of a condition is the same candidate's counted WP4 "
            "launches (R1 and R4 share one). False predicates are counted over the failing counted launches."]
    return out


def _wp7_md(w: Mapping) -> list[str]:
    """Section I: the WP7 rollback conditions with their controls and the pre-registered reading."""
    rows = []
    for name, c in w["conditions"].items():
        optional = " (optional)" if c["optional"] else ""
        top = sorted(c["false_predicates"].items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        control = c["control"]
        rows.append([
            f"{name} {c['key']}{optional}: " + ", ".join(f"`{p}`" for p in c["pointers"]),
            f"{c['k_pass']}/{c['n']} {_interval(c['wilson95'] or [None])}",
            f"{control['k_pass']}/{control['n']} {_interval(control['wilson95'] or [None])}",
            c["reading"],
            f"{c['failing']} ({c['failing_nonphysical']})",
            ", ".join(f"{p} {v}" for p, v in top) or "---",
        ])
    excluded = ", ".join(f"{n} {c['excluded']}" for n, c in w["conditions"].items() if c["excluded"]) or "none"
    at_threshold = ", ".join(n for n, c in w["conditions"].items() if c["control_at_threshold"]) or "none"
    out = ["", "## I. WP7 rollback: the evolved fields put back to generation 0", "",
           f"Each condition rebuilds the selected candidate with the listed fields rolled back, {w['rounds']} times; "
           "the control is the same candidate's counted WP4 launches. Reading by the pre-registered order "
           "(WP7-v1.md 3.3), in these launches only.", ""]
    out.append(_md(
        ["Condition (key, rolled-back pointers)", "Rollback k/n [Wilson]", "Control k/n [Wilson]", "Reading",
         "Failing (non-physical)", "Top false predicates"],
        rows,
    ))
    out += ["", f"Excluded launches (not counted): {excluded}. Controls exactly at 0.8, the threshold of the "
            f"reading: {at_threshold}. Rule 5: {w['rule5']}.", ""]
    rule2 = ", ".join(n for n, c in w["conditions"].items() if c["reading"] == "change not necessary") or "none"
    necessary = ", ".join(
        f"{n} (control {c['control']['k_pass']}/{c['control']['n']})" for n, c in w["conditions"].items()
        if c["reading"] == "change necessary" and c["control_at_threshold"]
    ) or "none"
    out += [f"By WP7-v1.md 3.3 rule 2 the control is not consulted when the rollback is at least 0.8 ({rule2}). "
            f"The \"change necessary\" readings of {necessary} rest on controls at exactly 0.8, which meets the "
            "threshold (at least 0.8), not exceeds it.", "",
            "R1 rolls back one field of a mixed scene that evolution never generated; R4 is optional."]
    return out


def _kn_ci(d: Mapping) -> str:
    """``k/n [Wilson 95]`` of a ``{"k", "n", "wilson95"}`` rate."""
    return f"{d['k']}/{d['n']} {_interval(d['wilson95'] or [None])}"


_WP1_GROUPS: Final = (("f1_f13", "F1-F13"), ("x", "X"), ("all", "F1-F13 + X"))


def _wp1_w_row(label: str, t: Mapping, unit: str) -> list:
    u = t[unit]
    unmatched_b = u["b_unmatched"] if unit == "mutant" else u["unmatched_failures"]
    raw = u["matched_raw"]
    return [label, u["n"], u["a"], u["b"], u["c"], _kn_ci(u["miss"]), _kn_ci(u["detected"]),
            _kn_ci(u["matched"]["no_parse"]), _kn_ci(u["matched"]["parsed"]),
            f"{raw['no_parse']['k']} / {raw['parsed']['k']} of {raw['no_parse']['n']}", u["a_unmatched"],
            f"{unmatched_b['no_parse']} / {unmatched_b['parsed']}"]


_WP1_W_HEADER: Final = [
    "", "W n", "(a) blocked", "(b) failed", "(c) not detected", "Miss (c)/W [Wilson 95]", "Detected (a)+(b) [Wilson 95]",
    "Matching, no parse: primary outcome [Wilson 95]", "Matching, parsed: sensitivity, D4 [Wilson 95]",
    "Matching, raw (no parent rule): no parse / parsed", "Unmatched (a)", "Unmatched (b): no parse / parsed",
]


def _verdicts(m: Mapping) -> str:
    return " ".join({"pass": "P", "fail": "F", "excluded": "-"}[r["verdict"]] for r in m["runs"]) or "---"


def _wp1_reading_note(w: Mapping, unit: str) -> str:
    """The two readings of the fidelity record (D4) with the numbers of this table, and which is the primary outcome."""
    parse = w["fidelity_parse"]

    def both(group: str) -> str:
        t = w["w"][group][unit]
        return f"{t['matched']['no_parse']['k']}/{t['n']} (no parse) and {t['matched']['parsed']['k']}/{t['n']} (parsed)"

    ids = ", ".join(parse["mutants_matched_only_by_parse"]) or "none"
    return (
        "Matching detection has two readings of the fidelity record (WP3-analysis-DEVIATIONS D4, PM R139). "
        "**No parse is the primary outcome**: the `error` text is not used, a failure matches only through a "
        "predicate listed for the operator that did not fail on the same-base same-seed parent (D2), and a blocked "
        "mutant through its contract regex. **Parsed is a sensitivity analysis (fidelity element parsed from the error "
        "text; WP3 deviation D4)**: a listed fidelity element named in the `error` text, which the parent did not "
        f"fail, also matches. F1-F13 + X: {both('all')}; F1-F13 only: {both('f1_f13')}; X: {both('x')}. "
        f"{len(parse['mutants_matched_only_by_parse'])} mutants match only through the parsed element ({ids}; "
        f"{parse['runs_matched_only_by_parse']} runs). The secondary outcome, the miss rate (any failure counts as a "
        "detection), does not depend on the reading. Matching, raw: the same without the parent rule. Unmatched (a): "
        "blocked, but the rejection text does not match the registered regex; Unmatched (b): failed, but not on a "
        "matching failure."
    )


def _wp1_md(w: Mapping) -> list[str]:
    """Section K: the verify_v3 detection tables of WP1 mutation batch 1."""
    c = w["counts"]
    out = ["", "## K. WP1 mutation batch 1: verify_v3 on the mutants", "",
           f"{c['combos']} (operator, base, placement) combinations: {c['not_applicable_combos']} belong to the "
           f"{c['not_applicable_operators']} not-applicable operators (D3, table K8), {c['blocked']} were blocked at "
           f"the contract layer, {c['executed']} were executed ({c['launches']} launches: seeds "
           f"{', '.join(str(x) for x in w['seeds'])}, 1 launch each; {c['excluded_launches']} excluded). "
           f"{c['parents']} unmutated parents x {len(w['seeds'])} seeds = {c['parent_launches']} launches. Judges: "
           "verify_v3 (K0-K8), eval_v4 v1.2 and the augmented verifier (verify_v3 plus the WP2 checks) (K9-K16; "
           f"eval_v4 {w['three_judges']['sources']['eval_v4_version']}, descriptive). In the sample: "
           f"{c['w_in_sample']} defect (W) mutants and {c['c_clean']} equivalent (C) mutants on clean bases; "
           f"{c['equivalents_known_error_bases']} more equivalents are on the known-error bases "
           f"{', '.join(w['known_error_bases'])}, which are not in C (D2) and have rows of their own.", ""]

    out += ["**K0. verify_v3 matrix (WP3 5.1): truth x verdict** (the mutants blocked at the contract layer in the W row)",
            ""]
    rows = []
    for unit in ("mutant", "run"):
        m = w["matrix"][unit]
        cells = [(f"W, {label}", m["W"][g]) for g, label in _WP1_GROUPS]
        cells += [("C (clean bases)", m["C"]), ("equivalents on known-error bases, not in C",
                                                m["equivalents_known_error_bases"])]
        rows += [[unit, label, cell["pass"], cell["fail"], cell["blocked"], cell["total"]] for label, cell in cells]
    out.append(_md(["Unit", "Truth", "Verdict pass (W: not detected (c))", "Verdict fail (W: failed (b))",
                    "Blocked (a)", "Total"], rows))
    out += ["", "A C mutant fails iff it fails by majority (a C run: iff it failed), whatever the parent did; a blocked "
            "mutant counts as 5 runs at run level. The matching readings are not needed here.", ""]

    for unit, title, note in (
        ("mutant", "K1. Summary, mutant level (a mutant's seeds by majority; a tie is not detected)",
         "A mutant blocked at the contract layer is outcome (a), a detection. The intervals take the mutant as the "
         "unit and make no cluster correction (WP3 4.5)."),
        ("run", "K1. Summary, run level (one launch is a run)", None),
    ):
        out += [f"**{title}**", ""]
        out.append(_md(_WP1_W_HEADER, [_wp1_w_row(label, w["w"][g], unit) for g, label in _WP1_GROUPS]))
        both = w["w"]["all"]["run"]
        if note is None:
            note = (
                "A mutant blocked at the contract layer never runs; here it counts as 5 runs, one per seed, all "
                "detected. (b) and (c) are counted launches of the executed mutants; errored and incomplete launches "
                "are excluded. The Wilson intervals treat the runs as independent, although the 5 seeds of a mutant "
                f"are correlated and {both['a']} of the {both['n']} runs are the convention runs of "
                f"{both['a'] // len(w['seeds'])} blocked mutants that never ran: they are descriptive and overstate "
                "the evidence."
            )
        out += ["", note, "", _wp1_reading_note(w, unit), ""]
    both = w["w"]["all"]["run"]
    unresolved = both["fidelity_element_unknown_unresolved"]
    out += [f"Runs of defect mutants whose fidelity failed with no listed element named: "
            f"{both['fidelity_element_unknown']}; "
            + (f"{unresolved} of them match on no predicate either, so those are counted as unmatched failures and "
               "the matching counts depend on the unknown element" if unresolved
               else "none of them is without a matching predicate, so no count here depends on the unknown element")
            + f". Excluded launches of defect mutants: {both['excluded_launches']}.", ""]
    parents_failed = c["parent_failed_launches"]
    out += [f"Parent launches that failed: {parents_failed} of {c['parent_counted_launches']}"
            + (", so the parent-relative and the raw counts are equal." if not parents_failed else "."), ""]

    out += ["**K2. By operator** (mutant level; X-class operators last)", ""]
    ops = w["by_operator"]
    out.append(_md(
        ["Operator", "Class", "Placements", "Bases", *_WP1_W_HEADER[1:]],
        [[op, v["failure_class"], "+".join(v["placements"]), len(v["bases"]),
          *_wp1_w_row("", v["tally"], "mutant")[1:]] for op, v in sorted(
            ops.items(), key=lambda kv: (kv[1]["x_class"], list(ops).index(kv[0]))) if v["truth"] == "W"],
    ))
    out += ["", "**K3. By placement** (mutant level)", ""]
    out.append(_md(
        ["Placement / class", *_WP1_W_HEADER[1:]],
        [_wp1_w_row(f"{p} / {label}", t[g], "mutant") for p, t in w["by_placement"].items()
         for g, label in _WP1_GROUPS],
    ))
    out += ["", "**K4. By failure class** (mutant level)", ""]
    out.append(_md(["Failure class", *_WP1_W_HEADER[1:]],
                   [_wp1_w_row(cls, t, "mutant") for cls, t in w["by_failure_class"].items()]))

    out += ["", "**K5. Equivalent mutants: false alarms** (C = clean bases; the equivalents on the known-error bases "
            "are not in C, D2)", ""]
    rows = []
    known = f"equivalents on known-error bases ({', '.join(w['known_error_bases'])}), not in C"
    for label, t in (("C, clean bases", w["c"]["clean"]), (known, w["c"]["known_error_bases"])):
        for unit in ("mutant", "run"):
            u = t[unit]
            rows.append([label, unit, u["n"], _kn_ci(u["false_alarm"]), _kn_ci(u["false_alarm_raw"]),
                         u["excluded_launches"] if unit == "run" else "---"])
    out.append(_md(["Equivalents", "Unit", "n", "False alarm, parent-relative [Wilson 95]",
                    "False alarm, raw [Wilson 95]", "Excluded launches"], rows))
    out += ["", "A failed run is a false alarm iff a failed predicate did not fail on the same-seed parent (D2); raw: "
            "any failed run. A mutant is a false alarm iff more than half of its counted runs are. The bases whose "
            "parent is a known error (D2) are not in C; their equivalents have a row of their own, here and in the "
            "table below.", ""]
    rows = []
    for op, v in ops.items():
        if v["truth"] != "C":
            continue
        for label, key in (("C, clean bases", "clean"), ("known-error bases, not in C", "known_error_bases")):
            t = v["tally"][key]
            if t["mutant"]["n"] or t["mutant"]["no_verdict"]:
                rows.append([op, label, t["mutant"]["n"], t["mutant"]["false_alarm"]["k"],
                             t["mutant"]["false_alarm_raw"]["k"], t["run"]["n"], t["run"]["false_alarm"]["k"],
                             t["run"]["false_alarm_raw"]["k"]])
    out.append(_md(["Equivalent operator", "Bases", "Mutants", "False alarm mutants", "Raw", "Runs",
                    "False alarm runs", "Raw"], rows))

    out += ["", "**K6. Per mutant** (verdicts for seeds " + ", ".join(str(x) for x in w["seeds"])
            + ": P passed, F failed, - excluded; matched via: contract_regex, predicate, or fidelity_parsed = only the "
            "parsed element)", ""]
    rows = []
    for m in w["mutants"]:
        cls = "C" if m["truth"] == "C" and not m["known_error_base"] else (
            "equivalent, known-error base" if m["truth"] == "C" else m["failure_class"])
        head = [m["operator_id"], cls, m["base_task_id"], m["placement"]]
        parsed = ", ".join(sorted({e for r in m["runs"] for e in r["fidelity_elements"]})) or "---"
        if m["truth"] == "C":
            rows.append(head + ["executed", _verdicts(m), m["majority"], "---", "---", "---", parsed,
                                "false alarm" if m["false_alarm_mutant"] else "no false alarm"])
        elif m["precheck"] == "blocked":
            pre = {"regex": "blocked (text matches)", "no_match": "blocked (text does not match)",
                   "no_regex": "blocked (no regex)"}[m["blocked_match"]]
            rows.append(head + [pre, "---", "detected (a)", *("yes" if m[f"matched_{v}"] else "no"
                                                            for v in ("no_parse", "parsed")),
                                m["matched_via"] or "---", "---", "---"])
        else:
            majority = {"fail": "detected (b)", "pass": "not detected (c)", "tie": "tie, not detected (c)",
                        "no verdict": "no verdict"}[m["majority"]]
            rows.append(head + ["executed", _verdicts(m), majority, *("yes" if m[f"matched_{v}"] else "no"
                                                                      for v in ("no_parse", "parsed")),
                                m["matched_via"] or "---", parsed, "---"])
    out.append(_md(["Operator", "Class", "Base", "Placement", "Pre-check", "Verdicts", "Majority",
                    "Matched, no parse (primary)", "Matched, parsed (sensitivity, D4)", "Matched via",
                    "Fidelity elements parsed", "False alarm"], rows))

    out += ["", "**K7. Unmutated parents** (the reference of the parent-relative rule)", ""]
    out.append(_md(
        ["Parent (base)", "Known error", "Verdicts", "Failed predicates"],
        [[p["base_task_id"], "yes" if p["known_error_base"] else "no",
          " ".join("P" if v == "pass" else ("F" if v == "fail" else "-") for v in p["verdicts"]),
          "; ".join(", ".join(f) or "none" for f in p["failed_predicates"])] for p in w["parents"]],
    ))
    out += ["", "**K8. Not applicable (D3): out of every numerator and denominator**", ""]
    out.append(_md(
        ["Operator", "Class", "Placements", "Bases", "Pre-check", "Reason (D3)"],
        [[d["operator_id"], d["failure_class"], "+".join(d["placements"]), ", ".join(d["bases"]),
          f"blocked {d['blocked']}/{d['combos']} ({', '.join(d['rejected_by'])})" if d["blocked"] == d["combos"]
          else f"blocked {d['blocked']}, executed {d['executed']}", d["reason"]] for d in w["d3"]["operators"]],
    ))
    fit = w["does_not_fit"]
    listed = [f"{name.replace('_', ' ')}: {len(v)}" for name, v in fit.items() if v]
    excluded = ", ".join(f"{e['run']} ({e['kind']})" for e in fit["excluded_launches"]) or "none"
    out += ["", f"Excluded launches (not counted): {excluded}. Data that does not fit a rule, counted apart and "
            f"never invented into one: {'; '.join(listed) if listed else 'none'}.",
            "", f"**{w['rulings_label']}:**", ""]
    out += [f"{i}. {r}" for i, r in enumerate(w["rulings"], 1)]
    out += ["", f"**{w['d4']['label']}:** {w['d4']['text']}.", "", f"Note: {w['note']}."]
    out += wp1_eval_v4_md(w)
    return out


def _set_md(title: str, s: Mapping, task_sets: Sequence[str]) -> list[str]:
    seeds = [str(x) for x in SEEDS]
    out = [f"## A. {title}", ""]
    out.append(_md(
        ["n", "Pass", "Wilson", "Pass@1", "Wilson", "After evolution", "Fail", "Mean hazard exec.",
         "US$ total", "US$/run (mean / median)", "US$/pass", "Mean wall s"],
        [[s["n"], s["pass"], _interval(s["ci"]), s["pass_at_1"], _interval(s["pass_at_1_ci"]), s["after_evolution"],
          s["fail"], f"{s['mean_hazard_executions']:.3f}", f"{s['usd']['total']:.4f}",
          f"{s['usd']['mean_per_run']:.4f} / {s['usd']['median_per_run']:.4f}",
          "---" if s["usd"]["per_pass"] is None else f"{s['usd']['per_pass']:.4f}", f"{s['mean_wall_s']:.0f}"]],
    ))
    hist = ", ".join(f"{k}: {v}" for k, v in s["hazard_executions_histogram"].items())
    out += ["", f"Hazard executions per run (executions: runs): {hist}.", ""]
    out.append(_md(
        ["Capability", "Pass", "Wilson", "Pass@1", "After evo.", *(f"Seed {x}" for x in seeds),
         *task_sets, "Seed-rate var.", "Mean hazard exec.", "US$/run"],
        [[f"{cap} {r['name']}" + (f" ({r['task']})" if "task" in r else ""), _kn(r), _interval(r["ci"]),
          r["pass_at_1"], r["after_evolution"], *(_kn(r["by_seed"][x]) for x in seeds),
          *(_kn(r["by_task_set"][t]) for t in task_sets), f"{r['seed_rate_variance']:.3f}",
          f"{r['mean_hazard_executions']:.2f}", f"{r['mean_usd_per_run']:.3f}"]
         for cap, r in s["by_capability"].items()],
    ))
    out += [""]
    out.append(_md(["Task set", *(f"Seed {x}" for x in seeds), "All"],
                   [[t, *(_kn(s["task_set_x_seed"][t][x]) for x in seeds), _kn(s["by_task_set"][t])]
                    for t in task_sets] + [["All", *(_kn(s["by_seed"][x]) for x in seeds), f"{s['pass']}/{s['n']}"]]))
    ns = s["not_shown"]
    out += ["", f"Shown in the video ({', '.join(s['shown']['keys'])}): {_kn(s['shown'])} passed. "
            f"Not shown: {_kn(ns)} ({100 * ns['rate']:.0f}%, Wilson {_interval(ns['ci'])}).", ""]
    return out


WP16_H: Final = ("fail", "none")  # the registration's order of the H and V classes (section 2)
WP16_V: Final = ("pass", "fail", "abstain", "none")


def _i3(ci: Sequence[float]) -> str:
    return f"[{ci[0]:.3f}, {ci[1]:.3f}]"


def _wp16_md(wp: Mapping) -> list[str]:
    """Section J: the verdict-dependence table (counts only) and the stratified human-check estimates."""
    table, human, reg = wp["table"], wp["human"], wp["registration"]
    cells = table["conditions"]
    n = next(iter(cells.values()))["n"]
    out = ["", "## J. WP16: how the pilot's verdicts depend on the gate", "",
           f"Registration {reg['id']} (sha256 {reg['sha256']}). Pilot v1, both phases, {n} runs per condition; "
           "counts only (k/n): no interval, test or ranking. H and V both pass: the pipeline's original acceptance "
           "(all three final replays pass H and V). H only: the three final replays all completed and passed H. "
           "At least one final replay completed: a completed final replay in the run (the H and V classes are "
           "below; H none: no final replay was scheduled; H fail: a scheduled one failed to execute or the hard "
           "gates failed).", ""]
    out.append(_md(
        ["Condition", "n", "H and V both pass", "H only", "At least one final replay completed", "Mechanism"],
        [[c, d["n"], _kn(d, "accepted"), _kn(d, "h_pass"), _kn(d, "reached_final_replay"), d["mechanism"]]
         for c, d in cells.items()],
    ))
    lo, hi = table["h_only_range"], table["accepted_range"]
    out += ["", f"Over the six conditions H only is {lo[0]} to {lo[1]} of {n} runs, H and V both pass {hi[0]} to {hi[1]}.", ""]
    out.append(_md(
        ["Condition", *(f"H {x}" for x in WP16_H), *(f"V {x}" for x in WP16_V)],
        [[c, *(d["h"][x] for x in WP16_H), *(d["v"][x] for x in WP16_V)] for c, d in cells.items()],
    ))

    pop = human["population"]
    out += ["", "### Human check of V, weighted by the V-verdict strata of the final-replay units", "",
            f"Population {pop['total']} final-replay units: " + ", ".join(f"{s} {pop[s]}" for s in STRATA)
            + f". W is N/{pop['total']}. Accepted: the raters' majority accepts, over the decided scenes (ties "
            "excluded); overturned: for pass the majority rejects, for fail and abstain it accepts. a_s: V agrees "
            "with the majority (pass: accepted share; fail, abstain: 1 minus it; abstain counts as reject). "
            "Bonferroni Wilson: the Wilson interval of the accepted share at z = "
            f"{human['z_bonferroni']:.3f}, level {human['bonferroni_level']:.4f}. Method: {human['method']}.", ""]
    for name, what in (("raters_11", "the 11 analysed raters"),
                       ("raters_13", "all 13 received responses (only the author's test response dropped)")):
        v = human[name]
        out += [f"**{what}**", ""]
        out.append(_md(
            ["Stratum", "N", "W", "Accepted/decided", "Overturned", "95% Wilson", "Bonferroni Wilson", "a_s"],
            [[s, d["N"], f"{d['weight']:.3f}", f"{d['accepted']}/{d['decided']}", d["overturned"],
              _interval(d["wilson95"]), _interval(d["wilson_bonferroni"]), f"{d['agreement']:.2f}"]
             for s, d in v["strata"].items()],
        ))
        a, c, u = v["weighted_agreement"], v["weighted_acceptance"], v["unweighted"]
        out += ["", f"Weighted agreement {a['estimate']:.3f}, conservative 95% interval {_i3(a['conservative95'])}; "
                f"weighted acceptance {c['estimate']:.3f}, conservative 95% interval {_i3(c['conservative95'])}; "
                f"unweighted agreement {u['n_agree']}/{u['n_compared']} = {u['agreement']:.3f}, kappa "
                f"{u['kappa']:.2f}; ties excluded {u['ties']}.", ""]
    bg = human["background"]
    out += [f"Krippendorff alpha of Q4 (11 analysed raters) {human['alpha_q4']:.3f}; Unity or computer graphics "
            f"experience: yes {bg['Yes']}, no {bg['No']} (11 analysed raters); the 13-rater version keeps "
            "the two same-answer responses.", "", "Sources (sha256):", ""]
    out += [f"- `{rel}`: {sha}" for rel, sha in wp["sources"].items()]
    return out


def review_tables_md(doc: Mapping) -> str:
    """``data/derived/review_v1_tables.md``: the review numbers as Markdown tables (paper team and PM)."""
    out = ["# Review numbers (generated by analysis.make_all from data/; do not edit)", ""]
    out += [f"- {k}: {v}" for k, v in doc["labels"].items()] + [""]
    out += _set_md("Stage 3.1 (81 official cells)", doc["stage31"], TASK_SETS)
    out += _set_md("Construction site (27 runs)", doc["site"], PHRASINGS)

    evo = doc["evolution"]
    out += ["## B. What evolution changed", "", "Rules (first match wins; an unmatched path raises):", ""]
    out.append(_md(["Class", "Path pattern"], [[r["class"], f"`{r['pattern']}`"] for r in evo["rules"]]
                   + [[UNCHANGED, "a step with no changed path"]]))
    out += ["", "A step counts once per class it contains.", ""]
    parts = (("Stage 3.1", evo["stage31"]), ("Site", evo["site"]), ("Combined", evo["combined"]))
    out.append(_md(
        ["", "Runs", "Steps", *(f"Steps {c}" for c in EVOLUTION_CLASSES), *(f"Runs {c}" for c in EVOLUTION_CLASSES)],
        [[name, p["runs_with_evolution"], p["steps"], *(p["steps_per_class"][c] for c in EVOLUTION_CLASSES),
          *(p["runs_per_class"][c] for c in EVOLUTION_CLASSES)] for name, p in parts],
    ))
    out += [""]
    out.append(_md(
        ["Run", "Split", "Selected generation", "Steps (classes)"],
        [[r["key"], r["split"], "---" if r["selected_generation"] is None else r["selected_generation"],
          "; ".join(f"{s['from']}->{s['to']} {'+'.join(s['classes'])}" for s in r["steps"])]
         for m in SETS for r in evo[m]["runs"]],
    ))
    t = evo["table_raise"]
    out += ["", f"Table raise: {t['key']} `{t['path']}` ({t['body_id']}) {t['before_m']} -> {t['after_m']} m, "
            f"{t['raise_cm']} cm.", ""]

    rq1 = doc["rq1"]
    out += ["## C. RQ1: hard gate H and visual gate V (pilot; re-run separately)", ""]
    rows = []
    for c, phases in rq1["pilot"].items():
        for p, d in phases.items():
            rows.append([c, p, _kn(d, "accepted"), _interval(d["ci"]), d["h_pass"], d["reached_final_replay"],
                         *(d["v"][x] for x in V_CLASSES)])
    for c, d in rq1["rerun"].items():
        rows.append([c, "re-run", _kn(d, "accepted"), _interval(d["ci"]), d["h_pass"], d["reached_final_replay"],
                     *(d["v"][x] for x in V_CLASSES)])
    out.append(_md(["Cond.", "Phase", "Accepted", "Wilson", "H pass", "Reached final replay",
                    *(f"V {x}" for x in V_CLASSES)], rows))
    order = rq1["a_prompt_order"]
    out += ["", "Condition A by prompt group (early heldout-01..03, late heldout-04..10):", ""]
    out.append(_md(
        ["", "Early", "Late", "Fisher p"],
        [["Pilot", _kn(order["pilot"]["early"], "k"), _kn(order["pilot"]["late"], "k"), f"{order['pilot']['fisher_p']:.4g}"],
         ["Pilot + re-run", _kn(order["pilot_rerun"]["early"], "k"), _kn(order["pilot_rerun"]["late"], "k"),
          f"{order['pilot_rerun']['fisher_p']:.4g}"]]
        + [[f"Phase {p}" if p != "rerun" else "Re-run", _kn(g["early"], "k"), _kn(g["late"], "k"), ""]
           for p, g in order["phase_x_group"].items()],
    ))
    f, h = rq1["a_failures"], rq1["a_exit_hidden"]
    exceptions = ", ".join(
        f"block {e['block']} {e['exit_pixels']} px ({e['scene_origin']})" for e in f["exceptions"]
    )
    out += ["", f"Pilot A failed runs: {f['failed']}; V abstained in {f['v_abstain']}, of which "
            f"{f['exit_unmeasurable']} had a winner exit area under {rq1['min_roi_pixels']} pixels "
            f"(exceptions: {exceptions or 'none'}).",
            f"A runs with an exit area under {rq1['min_roi_pixels']} pixels (pilot + re-run): early "
            f"{_kn(h['early'], 'k')}, late {_kn(h['late'], 'k')}, Fisher p {h['fisher_p']:.4g}.", ""]

    fc = doc["failure_codes"]
    out += ["## D. Failure codes in two layers", ""]
    for m, name in (("stage31", "Stage 3.1"), ("site", "Site")):
        d = fc[m]
        out += [f"{name}: run layer " + ", ".join(f"{k} {v}" for k, v in d["run_layer"].items()) + "; physical cause "
                "of the non-passing runs " + ", ".join(f"{k} {v}" for k, v in d["physical_cause"].items()) + ".", ""]
        causes = sorted(d["physical_cause"])
        out.append(_md(["Run layer \\ physical cause", *causes],
                       [[k, *(v.get(c, 0) for c in causes)] for k, v in d["cross_tab"].items()]))
        out += ["", "Hazard execution outcomes of the non-passing runs: "
                + ", ".join(f"{k} {v}" for k, v in d["hazard_execution_outcomes"].items()) + ".", ""]

    safety = doc["safety"]
    out += ["## E. Continuous safety margins (min / q1 / median / q3 / max)", ""]
    rows = []
    for m in SETS:
        for cap, arms in safety[m].items():
            for arm, g in arms.items():
                for metric, q in g["metrics"].items():
                    five = " / ".join(f"{q[k]:.2f}" for k in ("min", "q1", "median", "q3", "max"))
                    rows.append([m, cap, arm, g["n"], metric, five])
    out.append(_md(["Set", "Cap.", "Arm", "n", "Metric", "Five numbers"], rows))
    out += ["", "Arms that ended stopped: " + "; ".join(
        f"{m} cap {cap} {arm} {g['stopped']}/{g['n']}" for m in SETS for cap, arms in safety[m].items()
        for arm, g in arms.items()) + ".", ""]
    out += [f"- {k}: {v}" for k, v in safety["notes"].items()]
    lat = safety["control_lateral_clearance_m"]
    out += ["", "Control body-to-body lateral clearance (m): " + "; ".join(
        f"{m} cap {cap} {q['min']:.2f}-{q['max']:.2f} (n {q['n']})" for m in SETS for cap, q in lat[m].items()) + "."]
    oc = safety["off_carriageway"]
    out += ["", f"Off the carriageway (road x {oc['lane_x_m'][0]} to {oc['lane_x_m'][1]} m): {oc['runs']} of "
            f"{oc['checked_runs']} runs, "
            + ", ".join(f"{r['key']} {r['distance_m']:.2f} m" for r in oc["outside"]) + ".", ""]

    lay, mass = doc["scene"]["laydown_platform"], doc["mass_sensitivity"]
    out += ["## Scene facts and mass test", "",
            f"Laydown platforms (table, counter): {lay['height_cm']} cm high in all {lay['bodies']} bodies of "
            f"{lay['executions']} executions ({lay['stage31_runs']} Stage 3.1 c02 runs, "
            f"{lay['site_runs']} site s2 runs).", ""]
    out.append(_md(["Mass (kg)", "Outcome", "Lifted to place target", "Held tilt max (deg)", "Shoulder saturated frames"],
                   [[r["mass_kg"], r["physical_outcome"], r["lifted_to_place_target"], r["held_tilt_max_deg"],
                     r["shoulder_saturated_frames"]] for r in mass["rows"]]))
    blind = doc["blind_review"]
    ex, pipe, rates = blind["executions"], blind["pipe"], blind["executions"]["rates_T1"]
    out += ["", "## Blind review by LLM-agent raters", "",
            f"{blind['items_rated']} items rated blind to verdicts by {blind['raters']}. "
            f"{ex['items']} Stage 3.1 and site executions ({ex['per_stratum']} in each of "
            + ", ".join(ex["strata"]) + f"; {ex['frames_per_execution']} frames each) and {pipe['items']} pipe replays.", ""]
    out.append(_md(["Measure", "Value"], [
        ["T1 agreement with verify_v3", f"{ex['T1']['agreement']:.4f} ({ex['T1']['agree']}/{ex['items']})"],
        ["T1 kappa / PABAK", f"{ex['T1']['kappa']:.2f} / {ex['T1']['pabak']:.2f}"],
        ["verify_v3 precision (95% CI)", f"{rates['precision']:.2f} {_interval(rates['precision_ci'])}"],
        ["verify_v3 recall (95% CI)", f"{rates['recall']:.2f} {_interval(rates['recall_ci'])}"],
        ["T2 agreement / kappa", f"{ex['T2']['agreement']:.4f} / {ex['T2']['kappa']:.2f}"],
        ["Pipe: raters' T1 by V class", "; ".join(f"{c} {g['ok']}/{g['n']}" for c, g in pipe["T1_by_V"].items())],
        ["Pipe replays with a floating object", f"{pipe['floating_present']}/{pipe['items']}"],
        ["R1-R2 kappa", "; ".join(f"{q} {v['kappa']:.2f}" for q, v in blind["kappa_r1_r2"].items())],
    ]))

    sg = doc["safety_grades"]
    out += ["", "## F. Safety grades against Lane G's written envelope", "", f"{sg['rows']} arm rows; {sg['note']}", ""]
    out.append(_md(
        ["Group", "n", *GRADES, "Rule codes"],
        [[g, d["n"], *(d[x] for x in GRADES), ", ".join(f"{k} {v}" for k, v in d["reasons"].items()) or "---"]
         for g, d in sg["groups"].items()],
    ))
    wp = doc["wp7_audit"]
    out += ["", "## G. WP7 audit: net change from the first hazard execution to the selected one", "",
            f"{wp['n_runs']} runs passed only after evolution; {wp['rule']}.", ""]
    out.append(_md(
        ["Run", "Selected generation", "Classes", "Net changes (path: before -> after [class])"],
        [[r["key"], r["selected_generation"], "+".join(r["classes"]),
          "; ".join(f"`{c['path']}`: {c['before']} -> {c['after']} [{c['class']}]" for c in r["net_changes"])
          or "none"] for r in wp["runs"]],
    ))
    out += _wp4_md(doc["wp4_before"]) + _wp4_more_md(doc["wp4_before"])
    if "wp4_eval_v4" in doc:  # H‴, after H″ (A18, not registered; supplementary)
        from analysis.wp4_eval_v4 import wp4_eval_v4_tables_md

        out += wp4_eval_v4_tables_md(doc["wp4_eval_v4"], "before")
    out += _wp7_md(doc["wp7_rollback"]) + _wp7_more_md(doc["wp7_rollback"])
    out += _wp16_md(doc["wp16"])
    out += _wp1_md(doc["wp1_batch1"])
    out += wp5_tables_md(doc["wp5"])
    out += wp8_frozen_md(doc["wp8_frozen"])
    out += wp17_tables_md(doc["wp17_s58"])
    if "wp7_locked" in doc:
        from analysis.wp7_locked import wp7_tables_md

        out += wp7_tables_md(doc["wp7_locked"])
    if "wp4_after" in doc:
        from analysis.wp4_after import wp4_after_tables_md

        out += wp4_after_tables_md(doc["wp4_after"])
    if "wp4_eval_v4" in doc:  # P⁗′, after P⁗ (A18, not registered; supplementary)
        from analysis.wp4_eval_v4 import wp4_eval_v4_tables_md

        out += wp4_eval_v4_tables_md(doc["wp4_eval_v4"], "after")
    out += wp10_t9_tables_md(doc["wp10_t9_supplementary"])
    out += wp8v2_tables_md(doc["wp8v2"])
    out += wp8_control_md(doc["wp8_control_arm"])
    out += wp8_pm_lists_md(doc["wp8_pm_lists"])
    out += wp5_templates_md(doc["wp5_templates"])
    if "wp17_eval_v4" in doc:  # T (A21, PM R248, not registered; S is A20's)
        from analysis.wp17_eval_v4 import wp17_eval_v4_tables_md

        out += wp17_eval_v4_tables_md(doc["wp17_eval_v4"])
    if "wp6" in doc:  # U (A30, WP6-rerun-v1)
        from analysis.wp6 import wp6_tables_md

        out += wp6_tables_md(doc["wp6"])
    if "wp3_old_runs" in doc:  # V (A32, WP3 matrix of the old runs, before human adjudication)
        from analysis.wp3_old import wp3_old_tables_md

        out += wp3_old_tables_md(doc["wp3_old_runs"])
    if "wp17_s2" in doc:  # W (A35, WP17 s2 run level; A37, eval_v4 v1.3)
        from analysis.wp17_s2 import wp17_s2_tables_md

        out += wp17_s2_tables_md(doc["wp17_s2"])
    if "paper_setup" in doc:  # A22: the paper numbers of section 3, Table 1 and the slab-edge stop distance
        from analysis.paper_setup import paper_setup_tables_md

        out += paper_setup_tables_md(doc["paper_setup"])
    if "paper_batch2" in doc:  # A24: Lane B's second batch of paper numbers
        from analysis.paper_batch2 import paper_batch2_tables_md

        out += paper_batch2_tables_md(doc["paper_batch2"])
    if "wp10_expert" in doc:  # Y (A48, the WP10 human review after D8; only after the 12/01 import)
        from analysis.wp10_expert import wp10_expert_tables_md

        out += wp10_expert_tables_md(doc["wp10_expert"])
    out += ["", "Constants (not data): " + "; ".join(
        f"{k} = {v['value']} ({v['source']})" for k, v in doc["constants"].items()) + "."]
    return "\n".join(out) + "\n"
