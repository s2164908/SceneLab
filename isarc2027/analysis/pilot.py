"""Pilot (pilot-v1) tables: per-condition acceptance and cost by phase (Table A), ICER vs retry (Table B)."""

from __future__ import annotations

import csv
import inspect
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import NormalDist
from typing import Final, Literal

from analysis.stats import exact_mcnemar, fisher_exact, wilson_interval

PHASE_1_LAST_BLOCK: Final = 10
CONDITIONS: Final = ("A", "B", "C", "D", "E", "F")
# (treatment, baseline) pairs of Table B.
COMPARISONS: Final = (("D", "A"), ("E", "A"), ("F", "E"))
# Table B's retry baseline is always condition A.
RETRY_BASELINE: Final = "A"

# The re-run repeats these phase-1 prompts (same seeds and code) for these conditions.
RERUN_CASES: Final = ("heldout-01", "heldout-02", "heldout-03")
RERUN_CONDITIONS: Final = ("A", "D")

Icer = float | Literal["dominated", "cheaper_not_better"]


def phase_of(block: int) -> Literal[1, 2]:
    return 1 if block <= PHASE_1_LAST_BLOCK else 2


@dataclass(frozen=True)
class Slot:
    block: int
    case_id: str
    seed: int
    condition: str
    accepted: bool
    usd: float
    worker_s: float
    first_pass: bool | None = None  # an initial candidate passed H (None: not recorded)


@dataclass(frozen=True)
class CondStats:
    n: int
    k: int
    usd: float
    rate: float
    ci: tuple[float, float]
    apd: float
    cpa: float | None


def load_slots(path: Path) -> list[Slot]:
    with open(path, newline="") as f:
        return [
            Slot(
                block=int(row["block"]),
                case_id=row["case_id"],
                seed=int(row["seed"]),
                condition=row["condition"],
                accepted=row["accepted"] == "True",
                usd=float(row["inference_usd"]),
                worker_s=float(row["worker_seconds"]),
                first_pass={"True": True, "False": False}.get(row.get("first_pass", "")),
            )
            for row in csv.DictReader(f)
        ]


def _select(slots: Sequence[Slot], condition: str, phase: int | None) -> list[Slot]:
    return [
        s
        for s in slots
        if s.condition == condition and (phase is None or phase_of(s.block) == phase)
    ]


def summarise(slots: Sequence[Slot], condition: str, phase: int | None) -> CondStats:
    """Stats for one condition; ``phase=None`` pools both phases. U includes failed runs."""
    chosen = _select(slots, condition, phase)
    n = len(chosen)
    k = sum(s.accepted for s in chosen)
    usd = sum(s.usd for s in chosen)
    return CondStats(
        n=n,
        k=k,
        usd=usd,
        rate=k / n,
        ci=wilson_interval(k, n),
        apd=k / usd,
        cpa=usd / k if k else None,
    )


def icer(treat: CondStats, base: CondStats) -> Icer:
    """Incremental US$ per extra acceptance, or why it is undefined."""
    dk = treat.k - base.k
    du = treat.usd - base.usd
    if dk > 0:
        return du / dk
    return "dominated" if du >= 0 else "cheaper_not_better"


def matched_retry(slots: Sequence[Slot], condition: str, phase: int) -> tuple[float, float]:
    """(m, v): A retried m times per slot (m = cost ratio) accepts with expected rate v.

    Per block, p-hat is A's empirical acceptance rate on the same phase and case_id;
    v averages 1 - (1 - p-hat)^m over the phase's blocks where ``condition`` has a slot.
    """
    treat = _select(slots, condition, phase)
    base = _select(slots, RETRY_BASELINE, phase)
    m = (sum(s.usd for s in treat) / len(treat)) / (sum(s.usd for s in base) / len(base))
    by_case: dict[str, list[bool]] = defaultdict(list)
    for s in base:
        by_case[s.case_id].append(s.accepted)
    p_hat = {case: sum(v) / len(v) for case, v in by_case.items()}
    values = [1 - (1 - p_hat[s.case_id]) ** m for s in treat]
    return m, sum(values) / len(values)


class PilotDesignError(ValueError):
    """The pilot-design sources disagree or lack a required key, or the data break the design."""


def mcnemar_by_block(
    slots: Sequence[Slot], treat: str, base: str, phase: int | None
) -> dict[str, int | float]:
    """Exact McNemar of ``treat`` vs ``base``, paired by block; ``phase=None`` pools both phases.

    b: blocks where only ``treat`` was accepted; c: blocks where only ``base`` was; n_blocks: the
    phase's blocks. Every block of the phase must hold exactly one slot of each condition.
    """
    chosen = [s for s in slots if phase is None or phase_of(s.block) == phase]
    accepted: dict[tuple[int, str], list[bool]] = defaultdict(list)
    for s in chosen:
        accepted[(s.block, s.condition)].append(s.accepted)
    blocks = sorted({s.block for s in chosen})
    b = c = 0
    for block in blocks:
        for condition in (treat, base):
            found = len(accepted[(block, condition)])
            if found != 1:
                raise PilotDesignError(
                    f"block {block}: {found} slots of condition {condition}, expected 1 for McNemar"
                )
        t, u = accepted[(block, treat)][0], accepted[(block, base)][0]
        b += t and not u
        c += u and not t
    return {"b": b, "c": c, "n_blocks": len(blocks), "p": exact_mcnemar(b, c)}


def _phases_by_case(slots: Sequence[Slot]) -> dict[str, set[int]]:
    phases: dict[str, set[int]] = defaultdict(set)
    for s in slots:
        phases[s.case_id].add(phase_of(s.block))
    return phases


def phase_1_only_prompts(slots: Sequence[Slot]) -> list[str]:
    """Sorted case_ids all of whose blocks lie in phase 1 (the re-run prompt set)."""
    return sorted(case for case, seen in _phases_by_case(slots).items() if seen == {1})


def ci_level() -> float:
    """Confidence level of ``wilson_interval``'s default z: 2 Phi(z) - 1, rounded to 6 decimals."""
    z = inspect.signature(wilson_interval).parameters["z"].default
    return round(2 * NormalDist().cdf(z) - 1, 6)


def pilot_summary(slots: Sequence[Slot]) -> dict:
    """All pilot numbers as plain data for pilot.json (floats rounded to 6 decimals, McNemar p exact)."""

    def r(x: float | None) -> float | None:
        return None if x is None else round(x, 6)

    conditions: dict = {}
    for c in CONDITIONS:
        conditions[c] = {}
        for label, phase in (("1", 1), ("2", 2), ("all", None)):
            st = summarise(slots, c, phase)
            conditions[c][label] = {
                "n": st.n,
                "k": st.k,
                "usd": r(st.usd),
                "rate": r(st.rate),
                "ci": [r(st.ci[0]), r(st.ci[1])],
                "apd": r(st.apd),
                "cpa": r(st.cpa),
            }
    per_condition = {conditions[c]["all"]["n"] for c in CONDITIONS}
    if len(per_condition) != 1:
        raise PilotDesignError(f"conditions have different run counts {sorted(per_condition)}")
    comparisons: dict = {}
    for treat, base in COMPARISONS:
        entry = {}
        for label, phase in (("1", 1), ("2", 2), ("all", None)):
            t, b = summarise(slots, treat, phase), summarise(slots, base, phase)
            value = icer(t, b)
            item = {
                "delta_k": t.k - b.k,
                "delta_usd": r(t.usd - b.usd),
                "icer": value if isinstance(value, str) else r(value),
            }
            if phase is not None:
                m, v = matched_retry(slots, treat, phase)
                item["matched_retry"] = {"m": r(m), "v": r(v)}
            # p stays unrounded so that the paper's pvalue formatter rounds it only once.
            item["mcnemar"] = mcnemar_by_block(slots, treat, base, phase)
            entry[label] = item
        comparisons[f"{treat}_vs_{base}"] = entry
    phase_1_only = phase_1_only_prompts(slots)
    if tuple(phase_1_only) != RERUN_CASES:
        raise PilotDesignError(
            f"prompts wholly in phase 1 are {phase_1_only}, but the re-run design repeats "
            f"RERUN_CASES {list(RERUN_CASES)}"
        )
    phase_1 = [s for s in slots if phase_of(s.block) == 1]
    return {
        "phase_1_last_block": PHASE_1_LAST_BLOCK,
        "conditions": conditions,
        "comparisons": comparisons,
        "retry_baseline": RETRY_BASELINE,
        "n_prompts": len({s.case_id for s in slots}),
        "n_seeds": len({s.seed for s in slots}),
        "blocks_per_phase": {
            str(phase): len({s.block for s in slots if phase_of(s.block) == phase}) for phase in (1, 2)
        },
        "n_runs": sum(conditions[c]["all"]["n"] for c in CONDITIONS),
        "runs_per_condition": per_condition.pop(),
        "n_prompts_straddling": sum(seen == {1, 2} for seen in _phases_by_case(slots).values()),
        "phase_1_only_prompts": phase_1_only,
        "n_phase_1_only_prompts": len(phase_1_only),
        "phase_1_only": {
            c: dict(zip(("k", "n"), count_accepted(phase_1, c, phase_1_only), strict=True))
            for c in RERUN_CONDITIONS
        },
        "ci_level": ci_level(),
    }


_CONFIG_KEYS: Final = ("conditions", "replicates", "evaluation_seed", "budget_usd_per_run")
_PROFILE_KEYS: Final = (
    "candidate_cap",
    "exploration_rounds",
    "wall_time_s",
    "unity_worker_s",
    "final_replay_seeds",
    "inference_usd",
)


V_VERDICTS: Final = ("pass", "fail", "abstain")
# Conditions whose every candidate passed the hard gate H (no child candidates), so a failed run
# can only have failed at V; checked against the report.
GATE_FAILURE_CONDITIONS: Final = ("A", "B")
_RUN_ENDS: Final = ("ACCEPTED", "FAILED")


def gate_summary(report: Mapping, slots: Sequence[Slot]) -> dict:
    """Per condition, V's verdict counts and, for A and B, failed runs by gate, from report.json.

    ``v_verdicts`` is ``interaction.visual_gate_verdicts`` (a missing verdict counts 0; these are
    V judgements on candidates, not runs). For ``GATE_FAILURE_CONDITIONS`` also
    ``failures_by_gate`` = {H, V}: failed RUNS whose failure was at the hard gate H, and at V. It is
    only computed after checking that every run ended ACCEPTED or FAILED (``statuses``) and that
    ``interaction.candidates == initial_candidates == initial_hard_pass`` (every candidate passed
    H, none was a child); then H = 0 and V = the FAILED runs. The report must describe the same
    pilot as the slots: its accepted / started runs per condition equal the slots' pooled k / n.
    """
    by_condition = {c["condition"]: c for c in report["conditions"]}
    if sorted(by_condition) != sorted(CONDITIONS) or len(by_condition) != len(report["conditions"]):
        raise PilotDesignError(f"report.json conditions {sorted(by_condition)} != {list(CONDITIONS)}")
    gates: dict = {}
    for c in CONDITIONS:
        entry = by_condition[c]
        where = f"report.json condition {c}"
        pooled = summarise(slots, c, None)
        if (entry["accepted"], entry["started"]) != (pooled.k, pooled.n):
            raise PilotDesignError(
                f"{where}: accepted/started {entry['accepted']}/{entry['started']} "
                f"!= slots k/n {pooled.k}/{pooled.n}"
            )
        interaction = entry["interaction"]
        verdicts = interaction["visual_gate_verdicts"]
        unknown = sorted(set(verdicts) - set(V_VERDICTS))
        if unknown:
            raise PilotDesignError(f"{where}: unknown V verdicts {unknown}")
        gates[c] = {"v_verdicts": {key: verdicts.get(key, 0) for key in V_VERDICTS}}
        if c not in GATE_FAILURE_CONDITIONS:
            continue
        statuses = entry["statuses"]
        other = sorted(k for k, v in statuses.items() if v and k not in _RUN_ENDS)
        if other:
            raise PilotDesignError(f"{where}: runs ended {other}, not only {list(_RUN_ENDS)}")
        if statuses.get("ACCEPTED", 0) != entry["accepted"] or sum(statuses.values()) != entry["started"]:
            raise PilotDesignError(
                f"{where}: statuses ACCEPTED/total {statuses.get('ACCEPTED', 0)}/{sum(statuses.values())} "
                f"!= accepted/started {entry['accepted']}/{entry['started']}"
            )
        counts = (interaction["candidates"], interaction["initial_candidates"], entry["initial_hard_pass"])
        if len(set(counts)) != 1:
            raise PilotDesignError(
                f"{where}: candidates / initial_candidates / initial_hard_pass {counts} differ, so not "
                "every candidate passed H without children"
            )
        gates[c]["failures_by_gate"] = {"H": 0, "V": statuses.get("FAILED", 0)}
    return gates


def child_candidates(report: Mapping) -> dict[str, int]:
    """Per condition, child candidates over all runs (``interaction.children`` in report.json), checked
    to equal ``interaction.candidates - interaction.initial_candidates``."""
    by_condition = {c["condition"]: c["interaction"] for c in report["conditions"]}
    if sorted(by_condition) != sorted(CONDITIONS):
        raise PilotDesignError(f"report.json conditions {sorted(by_condition)} != {list(CONDITIONS)}")
    out = {}
    for c in CONDITIONS:
        interaction = by_condition[c]
        children = interaction["children"]
        if children != interaction["candidates"] - interaction["initial_candidates"]:
            raise PilotDesignError(
                f"report.json condition {c}: children {children} != candidates "
                f"{interaction['candidates']} - initial_candidates {interaction['initial_candidates']}"
            )
        out[c] = children
    return out


def ab_failed_runs(gates: Mapping) -> int:
    """Failed runs of A and B together (both phases); all of them must have failed at V."""
    for c in GATE_FAILURE_CONDITIONS:
        if gates[c]["failures_by_gate"]["H"] != 0:
            raise PilotDesignError(f"condition {c}: {gates[c]['failures_by_gate']['H']} runs failed at H")
    return sum(gates[c]["failures_by_gate"]["V"] for c in GATE_FAILURE_CONDITIONS)


_MECHANISM_KEYS: Final = ("condition", "initial_candidates", "vision_trajectories")


def design_summary(
    pilot_config: Mapping, design: Mapping, mechanisms: Mapping, v_calibration: Mapping
) -> dict:
    """Experimental-design constants (raw values) from the four pilot-v1 design files.

    ``pilot_config.json``, ``design.json``, ``mechanisms.json`` (per-condition mechanism flags) and
    ``v_calibration.json`` (the AI-agent rating files V was calibrated against).
    """
    profile = design.get("equal_profile", {})
    flags = mechanisms.get("mechanisms", {})
    missing = [k for k in _CONFIG_KEYS if k not in pilot_config] + [
        k for k in _PROFILE_KEYS if k not in profile
    ]
    missing += [
        f"mechanisms.{c}.{k}" for c, entry in flags.items() for k in _MECHANISM_KEYS if k not in entry
    ]
    missing += [k for k in ("v_calibration_raters", "rating_files") if k not in v_calibration]
    if missing:
        raise PilotDesignError(f"design sources lack keys: {', '.join(missing)}")
    if pilot_config["budget_usd_per_run"] != profile["inference_usd"]:
        raise PilotDesignError(
            f"budget_usd_per_run {pilot_config['budget_usd_per_run']!r} (pilot_config.json) != "
            f"inference_usd {profile['inference_usd']!r} (design.json)"
        )
    conditions = list(pilot_config["conditions"])
    if sorted(flags) != sorted(conditions):
        raise PilotDesignError(
            f"mechanisms.json covers conditions {sorted(flags)}, pilot_config.json {conditions}"
        )
    mislabelled = sorted(c for c, entry in flags.items() if entry["condition"] != c)
    if mislabelled:
        raise PilotDesignError(f"mechanisms.json entries name another condition: {', '.join(mislabelled)}")
    raters = v_calibration["v_calibration_raters"]
    if raters != len(v_calibration["rating_files"]) or raters < 1:
        raise PilotDesignError(
            f"v_calibration_raters {raters!r} != {len(v_calibration['rating_files'])} rating_files"
        )
    return (
        {k: pilot_config[k] for k in _CONFIG_KEYS}
        | {k: profile[k] for k in _PROFILE_KEYS}
        | {
            "initial_candidates": {c: flags[c]["initial_candidates"] for c in conditions},
            "vision_trajectories": {c: flags[c]["vision_trajectories"] for c in conditions},
            "v_calibration_raters": raters,
        }
    )


def _cell_a(st: CondStats) -> str:
    lo, hi = st.ci
    cpa = "---" if st.cpa is None else f"{st.cpa:.2f}"
    return f"{st.k}/{st.n} [{lo * 100:.0f},{hi * 100:.0f}] & {st.apd:.2f} & {cpa}"


def table_a_tex(slots: Sequence[Slot]) -> str:
    rows = []
    for c in CONDITIONS:
        cells = " & ".join(_cell_a(summarise(slots, c, p)) for p in (1, 2))
        rows.append(f"{c} & {cells} \\\\")
    body = "\n".join(rows)
    last = PHASE_1_LAST_BLOCK
    return rf"""\begin{{table}}[t]
\centering
\footnotesize
\setlength{{\tabcolsep}}{{3pt}}
\caption{{Pilot acceptance and cost per condition, by phase. Phase 1 covers blocks 0--{last} and phase 2 blocks {last + 1}--29. Each phase corresponds to the versions of both the generation model and V's critic, and to the prompt set; the three cannot be separated. $k/n$: accepted runs over runs, with the 95\% Wilson interval in percent. ApD: acceptances per US\$ of total model-call spend (failed runs included). CPA: US\$ per acceptance (--- when none was accepted).}}
\label{{tab:pilot-a}}
\begin{{tabular}}{{lrrrrrr}}
\toprule
 & \multicolumn{{3}}{{c}}{{Phase 1}} & \multicolumn{{3}}{{c}}{{Phase 2}} \\
\cmidrule(lr){{2-4}} \cmidrule(lr){{5-7}}
 & $k/n$ [CI] & ApD & CPA & $k/n$ [CI] & ApD & CPA \\
\midrule
{body}
\bottomrule
\end{{tabular}}
\end{{table}}
"""


def _icer_cell(value: Icer) -> str:
    if value == "dominated":
        return "dominated"
    if value == "cheaper_not_better":
        return "cheaper, not better"
    return rf"\${value:.2f}"


def table_b_tex(slots: Sequence[Slot]) -> str:
    rows = []
    for treat, base in COMPARISONS:
        cells = []
        for p in (1, 2):
            value = icer(summarise(slots, treat, p), summarise(slots, base, p))
            m, v = matched_retry(slots, treat, p)
            cells += [_icer_cell(value), rf"{v:.2f} ({m:.1f}$\times$)"]
        rows.append(f"{treat} vs.\\ {base} & " + " & ".join(cells) + " \\\\")
    body = "\n".join(rows)
    zero_phases = [p for p in (1, 2) if summarise(slots, RETRY_BASELINE, p).k == 0]
    zero_note = "".join(
        f" The retry baseline is 0 in phase {p} because A had no acceptances there."
        for p in zero_phases
    )
    return rf"""\begin{{table}}[t]
\centering
\small
\setlength{{\tabcolsep}}{{4pt}}
\caption{{Pilot incremental cost-effectiveness by phase. Phases as in Table~\ref{{tab:pilot-a}}. ICER: extra US\$ per extra acceptance of the first condition over the second; ``dominated'' means no more acceptances at no lower cost. Retry baseline: expected acceptance rate $v$ of condition A re-run $m$ times per slot, shown as $v$ ($m\times$), where $m$ is the first condition's mean cost per run divided by A's; the baseline is always A, also in the F vs.\ E row.{zero_note}}}
\label{{tab:pilot-b}}
\begin{{tabular}}{{lrrrr}}
\toprule
 & \multicolumn{{2}}{{c}}{{Phase 1}} & \multicolumn{{2}}{{c}}{{Phase 2}} \\
\cmidrule(lr){{2-3}} \cmidrule(lr){{4-5}}
 & ICER & $v$ ($m\times$) & ICER & $v$ ($m\times$) \\
\midrule
{body}
\bottomrule
\end{{tabular}}
\end{{table}}
"""


def count_accepted(
    slots: Sequence[Slot], condition: str, cases: Sequence[str]
) -> tuple[int, int]:
    """(k, n): accepted runs and runs of ``condition`` on the prompts ``cases``."""
    chosen = [s for s in slots if s.condition == condition and s.case_id in cases]
    return sum(s.accepted for s in chosen), len(chosen)


def _cell_rerun(k: int, n: int) -> str:
    if n == 0:
        return "---"
    lo, hi = wilson_interval(k, n)
    return f"{k}/{n} ({lo:.2f}--{hi:.2f})"


def rerun_summary(rerun: Sequence[Slot], pilot: Sequence[Slot]) -> dict:
    """The re-run numbers (pilot.json ``rerun``) per re-run condition: the re-run and the pilot's
    phase 1 on ``RERUN_CASES`` (k, n and Wilson interval, as in ``rerun_table_tex``), the pilot's
    phase 2 on all its prompts (k, n), and the two-sided Fisher exact p of phase 1 against the
    re-run (p unrounded, like McNemar's). The re-run also counts its failed runs (``failed``) and,
    of those, the runs in which an initial candidate passed H (``failed_first_pass``, ``first_pass``
    of runs.csv, i.e. ``initial_hard_pass >= 1``; for A, with one initial candidate, that candidate,
    so such a run failed at V). No other test is made. A re-run run outside the re-run
    conditions or prompts raises ``PilotDesignError`` (it would otherwise be dropped silently)."""
    outside = sorted(
        {(s.condition, s.case_id) for s in rerun}
        - {(c, case) for c in RERUN_CONDITIONS for case in RERUN_CASES}
    )
    if outside:
        raise PilotDesignError(f"re-run has runs outside the re-run conditions and prompts: {outside}")

    def counts(slots: Sequence[Slot], c: str, cases: Sequence[str], interval: bool) -> dict:
        k, n = count_accepted(slots, c, cases)
        if not interval:
            return {"k": k, "n": n}
        ci = [round(x, 6) for x in wilson_interval(k, n)] if n else [None, None]
        return {"k": k, "n": n, "ci": ci}

    phase_1 = [s for s in pilot if phase_of(s.block) == 1]
    phase_2 = [s for s in pilot if phase_of(s.block) == 2]
    all_cases = sorted({s.case_id for s in pilot})
    out: dict = {"cases": list(RERUN_CASES), "conditions": {}}
    for c in RERUN_CONDITIONS:
        before, after = counts(phase_1, c, RERUN_CASES, True), counts(rerun, c, RERUN_CASES, True)
        failed = [s for s in rerun if s.condition == c and s.case_id in RERUN_CASES and not s.accepted]
        after["failed"] = len(failed)
        after["failed_first_pass"] = sum(s.first_pass is True for s in failed)
        out["conditions"][c] = {
            "phase_1": before,
            "rerun": after,
            "phase_2": counts(phase_2, c, all_cases, False),
            "fisher_p": fisher_exact(
                before["k"], before["n"] - before["k"], after["k"], after["n"] - after["k"]
            ),
        }
    return out


def rerun_table_tex(rerun: Sequence[Slot], pilot: Sequence[Slot]) -> str:
    """Table comparing the pilot's phase 1 with the re-run on the same prompts (A and D).

    ``rerun`` is a sequence of ``Slot`` read by ``load_slots`` from
    ``data/pilot_rerun/runs.csv``, which has the same columns as ``data/pilot_v1/slots.csv``
    (block, position, case_id, seed, condition, status, run_id, accepted, first_pass,
    target_adherent, winner_pipe_length_m, winner_score, inference_usd, worker_seconds,
    wall_seconds, error).  Only ``condition``, ``case_id`` and ``accepted`` are used; the
    re-run's ``block`` is its own schedule and is not filtered on.  ``pilot`` is the
    pilot-v1 slots (``data/pilot_v1/slots.csv``); only phase 1 is used.  Both sides are
    restricted to ``RERUN_CASES``.  A side with no runs for a condition renders as ---.
    """
    phase_1 = [s for s in pilot if phase_of(s.block) == 1]
    rows = []
    for c in RERUN_CONDITIONS:
        left = _cell_rerun(*count_accepted(phase_1, c, RERUN_CASES))
        right = _cell_rerun(*count_accepted(rerun, c, RERUN_CASES))
        rows.append(f"{c} & {left} & {right} \\\\")
    body = "\n".join(rows)
    last = PHASE_1_LAST_BLOCK
    return rf"""\begin{{table}}[t]
\centering
\small
\caption{{Pilot phase 1 versus a re-run on the same prompts. Pilot: phase 1 (blocks 0--{last}) restricted to prompts heldout-01 to heldout-03, three seeds each. Re-run: the same prompts, conditions and seeds with the same code, repeated under the current model version. $k/n$: accepted runs over runs, with the 95\% Wilson interval (--- when there were no runs). Samples are small and the comparison is descriptive.}}
\label{{tab:pilot-rerun}}
\begin{{tabular}}{{lrr}}
\toprule
Cond. & Pilot phase 1 & Re-run \\
\midrule
{body}
\bottomrule
\end{{tabular}}
\end{{table}}
"""
