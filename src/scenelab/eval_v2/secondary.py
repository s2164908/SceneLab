"""Study 1's secondary estimates (06 §4.3, §5.5; 01's hypothesis rows; the manager's design judgments of 23 Oct).

06 §5.5: "Secondary estimates never use significance language", so every number here is an estimate with a Wilson or
Newcombe 95% interval and no p-value.  Each reads Study 1's run records only (``analyze_stage3()`` passes them with
the prevalence arm already removed).

* **H-W** (01: "Forcing MA's workflow onto one context helps it | S*-struct vs S* | DVC"): the paired DVC difference
  S*-struct minus S* over the blocks both ran, pooled and by track.
* **Denied repeats** (06 §4.3; 04 FM9 "Denied-repeat attempts"): each run's rejections with code ``REPEAT``.
* **t_first** (06 §4.3, "time of first violation"): the earliest ``t_first_s`` of a failing hard dynamic gate or
  dynamic obligation, on the selected candidate's DVC replays and on the round-0 roots' seed-0 in-loop reports, so
  refinement's shift can be read.
* **IDR** (06 §4.3, "share of protected objects' motion, navigation, render and physics fields changed from the
  root"): ``verify_v2.idr`` on each run's selected candidate against its root, from the record's ``protected_ids``.
* **H-S** (01: "MA beats retries at matched executions | MA vs Bx3; Track R | Track R repair"; 06 §3: "Matched
  executions (≤ 8 ...); Bxk sub-sampling over k = 1-3 chains"; 06 §10 O6): the final paired difference MA minus Bx3
  on DVC (Track R repair once its control bands exist); anytime curves of best-so-far in-loop visible validity at k = 1
  to 8 executions with k-coverage; and Bxk, the best representative of chains 1..k, read in-loop (06 §10: a pick that
  was never replayed is read in-loop and labelled so), with B(k = 1)'s derived DVC beside k = 1.
* **Conformance mismatches** (06 §4.3: "declared vs computed events, predicted vs measured metric"; 04 FM11): per cell,
  the share of children whose patch's declared events differ from the DiffEngine's events recomputed from the parent's
  and the child's specs; for the MA family, the share whose evolution's ``predicted_gate`` does not pass on the child's
  seed-0 in-loop report.  Cells that state no prediction report it as not applicable.
* **H-R** (01: "Single-context regressions per step exceed MA's and rise with depth | S*, S*-struct vs MA; analysed
  conditional on whether the regressed constraint's evidence had been masked from context"): a step is an executed
  child; its regressions are the hard gates passing on its parent's seed-0 in-loop report and failing on its own; its
  depth is its generation from its root.  For the single-context cells a step is masked when a masking event hid its
  parent's evidence (an entry of the parent's candidate id) at a turn no later than the child's ``calls_before``.
* **H-N** (06 §4.3: "a visible failure reported >= 1 cycle before the end that no later patch targeted"), the
  gate-based reading, primary and cell-uniform (the manager's design judgment of 23 Oct): an eligible failure is a
  failing hard gate the cell sees (``visible_report``) with pointer hints, on a candidate executed before the run's
  last cycle (a round; for S*, which has no rounds, an execution), and not resolved (the gate passes on none of the
  candidate's later-executed descendants).  It is neglected when no later patch targeted it: no candidate after it in
  the record changed a pointer that is a hint, lies under one or contains one (the DiffEngine's changed pointers of
  that candidate's own patch, ``blame.attribution_correct``'s segment prefix in either direction).  The ledger-based
  ``run_metrics.neglect`` stays beside it as an MA-family detail.
* **H-C** (01: "On easy blocks MA costs at least 2x S*-struct (tokens or worker-minutes) with no DVC gain"): on the
  easy Track G blocks of the frozen task features (``eval_v2.task_features``, PROPOSED, operator decision at G3), the
  cost ratios MA / S*-struct (tokens in + out from the call log; in-loop worker-minutes) as the median of per-block
  ratios and the pooled sum / sum, and the paired MA minus S*-struct DVC difference; read as a coordination tax when a
  pooled ratio is at least 2 and the difference's 95% interval reaches 0 or below.
* **H-K** (06 §6.3: "S*-struct's first-candidate visible-valid rate per family x robot stratum; H-K compares MA -
  S*-struct in strata above vs below 45% ... exploratory"): the moderator by ``eval_v2.task_features``' PROPOSED rule,
  then the paired MA minus S*-struct DVC difference in the strata above and below.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from typing import Any, Final

from scenelab.contracts.v2.blame import attribution_correct
from scenelab.contracts.v2.diffengine import diff
from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.contracts.v2.errors import V2ErrorCode
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.eval_v2.confirmatory import BlockOutcomes, paired_interval
from scenelab.eval_v2.estimands import DYNAMIC_KINDS, rate, round0_roots
from scenelab.eval_v2.run_metrics import neglect, patches
from scenelab.eval_v2.stats import Z95, bayes_p_positive, paired
from scenelab.eval_v2.task_features import H_K_THRESHOLD, H_K_TRACK, RULE_STATUS
from scenelab.eval_v2.variants import derived_repair
from scenelab.runs_v2.chains import best_chain
from scenelab.runs_v2.derived import DerivedRecordV2
from scenelab.runs_v2.record import CandidateRecord, RunRecordV2
from scenelab.runs_v2.visibility import visible_report
from scenelab.verify_v2.idr import drift_of

NO_SIGNIFICANCE: Final = (
    "an estimate (06 §5.5: secondary estimates never use significance language)"
)
BAYES: Final = (
    "p_delta_positive: P(delta > 0) under a Dirichlet(1, 1, 1, 1) posterior over the four paired outcomes, from "
    "10,000 seeded draws (06 §6.1)"
)


def paired_estimate(a: Mapping[str, int], b: Mapping[str, int]) -> dict[str, Any]:
    """The paired difference a - b over the blocks both hold, with Newcombe's 95% interval, the paired Bayesian
    P(delta > 0) (06 §6.1) and no p-value."""
    blocks = sorted(set(a) & set(b))
    pair = paired({k: a[k] for k in blocks}, {k: b[k] for k in blocks})
    out: dict[str, Any] = {
        "n": pair.n,
        "delta": pair.delta if pair.n else None,
        "ci95": list(paired_interval(pair, Z95)) if pair.n else None,
        "p_delta_positive": bayes_p_positive(pair) if pair.n else None,
        "discordant": {"a_only": pair.a_only, "b_only": pair.b_only},
    }
    if not pair.n:
        out["note"] = f"no block where both ran ({len(a)} and {len(b)} blocks)"
    return out


def h_w(outcomes: BlockOutcomes) -> dict[str, Any]:
    """S*-struct minus S* on DVC wherever S* ran, pooled and by track."""
    s_struct, s_star = outcomes.dvc.get("S*-struct", {}), outcomes.dvc.get("S*", {})
    by_track = {
        t: paired_estimate(
            {b: v for b, v in s_struct.items() if outcomes.track.get(b) == t},
            {b: v for b, v in s_star.items() if outcomes.track.get(b) == t},
        )
        for t in ("G", "R")
    }
    return {
        "a": "S*-struct",
        "b": "S*",
        "pooled": paired_estimate(s_struct, s_star),
        "by_track": by_track,
    }


def denied_repeats(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell: the mean ``REPEAT`` rejections per run and the share of runs with at least one."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        counts = [
            sum(x.code == V2ErrorCode.REPEAT for x in r.rejections)
            for r in records
            if r.cell == cell
        ]
        out[cell] = {
            "runs": len(counts),
            "mean_per_run": statistics.fmean(counts) if counts else None,
            "runs_with_one": rate(sum(c > 0 for c in counts), len(counts)),
        }
    return out


def first_violation(report: GateReport) -> float | None:
    """The earliest ``t_first_s`` of a failing hard dynamic gate or dynamic obligation; None without one."""
    times = [
        g.t_first_s
        for g in report.results
        if g.hard and g.kind in DYNAMIC_KINDS and g.passed is False and g.t_first_s is not None
    ]
    return min(times) if times else None


def _summary(times: Sequence[float | None]) -> dict[str, Any]:
    failing = [t for t in times if t is not None]
    return {
        "with_a_dynamic_failure": rate(len(failing), len(times)),
        "t_first_median_s": statistics.median(failing) if failing else None,
    }


def t_first(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell: the selected candidates' first violation on their DVC replays (a run's earliest over its three) and
    the round-0 roots' on their seed-0 in-loop reports (Track R's shared root is not the cell's)."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        mine = [r for r in records if r.cell == cell]
        selected: list[float | None] = []
        for r in mine:
            reports = [r.replays.get(str(s)) for s in DVC_SEEDS]
            if r.selected_id is None or any(x is None for x in reports):
                continue
            times = [t for x in reports if x is not None and (t := first_violation(x)) is not None]
            selected.append(min(times) if times else None)
        roots = [
            first_violation(c.report) for r in mine for c in round0_roots(r) if c.report is not None
        ]
        out[cell] = {
            "selected_on_replay": _summary(selected),
            "round0_roots_in_loop": _summary(roots),
        }
    return out


def idr(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell and track: each run's IDR, its selected candidate against its root, from the record's protected ids;
    a record without them, or a run that selected nothing, is counted, not estimated."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        by_track: dict[str, Any] = {}
        for track in ("G", "R"):
            mine = [r for r in records if r.cell == cell and r.track == track]
            if not mine:
                continue
            rates: list[float] = []
            undefined = 0
            for r in mine:
                sel = next((c for c in r.candidates if c.candidate_id == r.selected_id), None)
                root = next(
                    (c for c in r.candidates if sel is not None and c.candidate_id == sel.root_id),
                    None,
                )
                if r.protected_ids is None or sel is None or root is None:
                    undefined += 1
                    continue
                drift = drift_of(
                    SceneSpec.model_validate(r.specs[root.spec_sha256]),
                    SceneSpec.model_validate(r.specs[sel.spec_sha256]),
                    r.protected_ids,
                )
                if drift.rate is None:
                    undefined += 1
                else:
                    rates.append(drift.rate)
            by_track[track] = {
                "runs": len(mine),
                "idr_median": statistics.median(rates) if rates else None,
                "idr_mean": statistics.fmean(rates) if rates else None,
                "undefined": undefined,
            }
        out[cell] = by_track
    return out


MAX_EXECUTIONS: Final = 8
TRACK_R_OUTCOME: Final = "DVC (Track R repair once its control bands exist; 06 §4.2)"
TRACK_R_REPAIR: Final = (
    "Track R repair (06 §4.2: DVC, the detecting metric in its control band, protected ids intact)"
)
H_G_ON_DVC: Final = (
    "DVC: no control bands given; H-G's outcome is Track R repair (01; 05 §9.3), which needs them"
)


def _best_so_far_valid(record: RunRecordV2, k: int) -> int:
    """1 if a candidate executed within the first ``k`` in-loop executions (or the shared root) is visible-valid."""
    return int(
        any(
            c.eligible
            for c in record.candidates
            if c.report is not None
            and (c.shared_root or (c.exec_index is not None and c.exec_index < k))
        )
    )


def h_s(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    derived: Sequence[DerivedRecordV2] = (),
    track_r: BlockOutcomes | None = None,
) -> dict[str, Any]:
    """``track_r``: the Track R repair outcomes (``variants.track_r_repair_outcomes``) for the final difference; DVC
    without them."""
    blocks = outcomes.blocks("R")
    final = track_r or outcomes
    ma = {b: v for b, v in final.dvc.get("MA", {}).items() if b in blocks}
    b3 = {b: v for b, v in final.dvc.get("B3", {}).items() if b in blocks}
    runs = {(r.cell, r.task_id): r for r in records if r.track == "R"}
    anytime = []
    for k in range(1, MAX_EXECUTIONS + 1):
        row: dict[str, Any] = {"executions": k}
        reached: dict[str, dict[str, int]] = {}
        for cell in ("MA", "B3"):
            mine = {
                b: _best_so_far_valid(r, k)
                for b in blocks
                if (r := runs.get((cell, b))) is not None and r.budget.executions >= k
            }
            reached[cell] = mine
            row[cell] = rate(sum(mine.values()), len(mine)) | {"coverage": len(mine)}
        row["ma_minus_b3"] = paired_estimate(reached["MA"], reached["B3"])
        anytime.append(row)
    b_k: list[dict[str, Any]] = []
    derived_dvc = {d.task_id: int(d.dvc.valid) for d in derived if d.arm == "B-k1"}
    for k in (1, 2, 3):
        valid: dict[str, int] = {}
        for b in blocks:
            r = runs.get(("B3", b))
            if r is None:
                continue
            by_id = {c.candidate_id: c for c in r.candidates}
            reps = []
            for chain in range(1, k + 1):
                rep = (
                    by_id.get(r.chain_selected[str(chain)])
                    if str(chain) in r.chain_selected
                    else None
                )
                if rep is not None and rep.report is not None:
                    reps.append((chain, rep.candidate_id, visible_report(rep.report, r.cell)))
            pick = best_chain(reps)
            valid[b] = int(pick is not None and by_id[pick].eligible)
        b_k.append(
            {
                "chains": k,
                "in_loop_visible_valid": rate(sum(valid.values()), len(valid)),
                "derived_dvc": rate(sum(derived_dvc.values()), len(derived_dvc))
                if k == 1
                else None,
            }
        )
    return {
        "outcome": TRACK_R_REPAIR if track_r is not None else TRACK_R_OUTCOME,
        "final_ma_minus_b3": paired_estimate(ma, b3),
        "anytime": anytime,
        "anytime_measure": "best-so-far in-loop visible validity within the first k executions (the shared root "
        "included); coverage = runs that reached k",
        "b_k": b_k,
        "b_k_measure": "the best representative of chains 1..k (chains.best_chain), its in-loop visible validity "
        "(06 §10: never replayed, read in-loop); k = 1 also gives B(k = 1)'s derived DVC",
    }


def h_g(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    derived: Sequence[DerivedRecordV2] = (),
    track_r: BlockOutcomes | None = None,
    bands: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """H-G (01: "Execution values beat gate names | B(k = 1) vs A; Track R | Track R repair | B(k = 1) > A"; 06 §5.5:
    matched executions, <= 3): B(k = 1)'s derived pick against A per Track R block, on Track R repair
    (``variants.derived_repair`` against A's repair) when the control bands are given.  06 asks for no DVC reading of
    H-G, so DVC appears only in place of repair before the bands exist, and is labelled so."""
    blocks = set(outcomes.blocks("R"))
    if track_r is not None and bands is not None:
        b_k1 = derived_repair(records, derived, bands, "B-k1")
        a = {b: v for b, v in track_r.dvc.get("A", {}).items() if b in blocks}
        label = TRACK_R_REPAIR
    else:
        b_k1 = {d.task_id: int(d.dvc.valid) for d in derived if d.arm == "B-k1" and d.track == "R"}
        a = {b: v for b, v in outcomes.dvc.get("A", {}).items() if b in blocks}
        label = H_G_ON_DVC
    return {
        "a": "B(k = 1)",
        "b": "A",
        "outcome": label,
        "b_k1": rate(sum(b_k1.values()), len(b_k1)),
        "baseline_a": rate(sum(a.values()), len(a)),
        "b_k1_minus_a": paired_estimate(b_k1, a),
        "budget": "matched executions (<= 3; 06 §3)",
    }


# The cells whose evolution states a predicted gate (the MA family's roles; 04 FM11).
PREDICTING_CELLS: Final = frozenset({"MA", "MA-static", "MA-verdict"})


def conformance(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell: declared against computed events over the children that state their events, and the predicted gate
    against the child's in-loop report over the executed children with a prediction (a ``vision`` prediction names
    no gate and is counted apart)."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        stated = mismatched = undeclared = overdeclared = children = 0
        predicted = missed = vision = 0
        for r in records:
            if r.cell != cell:
                continue
            by_id = {c.candidate_id: c for c in r.candidates}
            for c in r.candidates:
                parent = by_id.get(c.parent_id) if c.parent_id is not None else None
                children += parent is not None
                if parent is not None and c.declared_events is not None:
                    found = diff(
                        SceneSpec.model_validate(r.specs[parent.spec_sha256]),
                        SceneSpec.model_validate(r.specs[c.spec_sha256]),
                    ).events
                    computed, declared = {e.value for e in found}, set(c.declared_events)
                    stated += 1
                    mismatched += computed != declared
                    undeclared += bool(computed - declared)
                    overdeclared += bool(declared - computed)
                if c.predicted_gate is not None and c.report is not None:
                    if c.predicted_gate == "vision":
                        vision += 1
                        continue
                    predicted += 1
                    result = next((g for g in c.report.results if g.gate == c.predicted_gate), None)
                    missed += result is None or result.passed is not True
        events: dict[str, Any] = rate(mismatched, stated) | {
            "undeclared": undeclared,
            "overdeclared": overdeclared,
        }
        if not stated:
            events["note"] = (
                f"no child records its declared events ({children} children; a record written before 23 Oct "
                "carries none)"
            )
        if predicted or vision:
            prediction: dict[str, Any] = rate(missed, predicted) | {"vision_predictions": vision}
        elif cell in PREDICTING_CELLS:
            prediction = {
                "not_run": f"no child records a predicted gate ({children} children; a record written before 23 Oct "
                "carries none)"
            }
        else:
            prediction = {"n/a": f"{cell} states no predicted gate"}
        out[cell] = {"events": events, "predicted_gate": prediction}
    return out


SINGLE_CONTEXT: Final = frozenset({"S*", "S*-struct"})


def _depth(c: CandidateRecord, by_id: Mapping[Any, CandidateRecord]) -> int:
    depth, cur = 0, c
    while cur.parent_id is not None and cur.parent_id in by_id and depth < 64:
        cur, depth = by_id[cur.parent_id], depth + 1
    return depth


def _masked_before(record: RunRecordV2, candidate_id: Any, turn: int | None) -> bool | None:
    """Whether a masking event hid ``candidate_id``'s evidence at or before ``turn`` (None: unknown)."""
    if record.masking_events is None or turn is None:
        return None
    return any(
        e.candidate_id == str(candidate_id) and e.turn <= turn for e in record.masking_events
    )


def h_r(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell and depth: steps, regressions, regressions per step and the share of steps with one; for the
    single-context cells the same split by whether the parent's evidence had been masked before the step."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        rows: dict[str, dict[str, list[int]]] = {}
        for r in records:
            if r.cell != cell:
                continue
            by_id = {c.candidate_id: c for c in r.candidates}
            for c in r.candidates:
                parent = by_id.get(c.parent_id) if c.parent_id is not None else None
                if (
                    parent is None
                    or parent.report is None
                    or c.report is None
                    or c.exec_index is None
                ):
                    continue
                before = {g.gate: g.passed for g in parent.report.results if g.hard}
                count = sum(
                    1
                    for g in c.report.results
                    if g.hard and g.passed is False and before.get(g.gate) is True
                )
                masked = (
                    _masked_before(r, parent.candidate_id, c.calls_before)
                    if cell in SINGLE_CONTEXT
                    else False
                )
                label = {True: "masked", False: "unmasked", None: "unknown"}[masked]
                for key in (str(_depth(c, by_id)), "all", f"all/{label}"):
                    rows.setdefault(key, {"steps": [], "regressions": []})
                    rows[key]["steps"].append(1)
                    rows[key]["regressions"].append(count)
        out[cell] = {
            key: {
                "steps": len(v["steps"]),
                "regressions": sum(v["regressions"]),
                "per_step": sum(v["regressions"]) / len(v["steps"]),
                "steps_with_one": rate(sum(x > 0 for x in v["regressions"]), len(v["steps"])),
            }
            for key, v in sorted(rows.items())
        }
    return out


def _cycle(record: RunRecordV2, c: CandidateRecord) -> int:
    """A round; S* has none, so an execution (the shared root before any)."""
    if record.cell == "S*":
        return -1 if c.exec_index is None else c.exec_index
    return c.round


def gate_neglect(record: RunRecordV2) -> dict[str, Any]:
    """One run's gate-based neglect: its eligible failures and the neglected ones, each as (candidate, gate)."""
    by_id = {c.candidate_id: c for c in record.candidates}
    executed = [c for c in record.candidates if c.report is not None]
    if not executed:
        return {"eligible": [], "neglected": [], "masked": {}}
    last = max(_cycle(record, c) for c in executed)
    order = {c.candidate_id: i for i, c in enumerate(record.candidates)}
    touched = {p.candidate_id: p.touched for p in patches(record)}

    def descendants_pass(c: CandidateRecord, gate: str) -> bool:
        for d in executed:
            cur, seen = d, 0
            while cur.parent_id is not None and cur.parent_id in by_id and seen < 64:
                cur, seen = by_id[cur.parent_id], seen + 1
                if cur.candidate_id == c.candidate_id:
                    if d.report is not None and any(
                        g.gate == gate and g.passed is True for g in d.report.results
                    ):
                        return True
                    break
        return False

    eligible, neglected = [], []
    masked: dict[str, bool | None] = {}
    for c in executed:
        if _cycle(record, c) >= last or c.report is None:
            continue
        view = visible_report(c.report, record.cell)
        seen_failing = {g.gate for g in view.gates if g.hard and g.passed is False} | set(
            view.failed_gate_names
        )  # A sees only the names of its failed gates
        for g in c.report.results:
            if not (g.hard and g.passed is False and g.gate in seen_failing and g.pointer_hints):
                continue
            if descendants_pass(c, g.gate):
                continue  # resolved, not a failure left standing
            key = f"{c.candidate_id}/{g.gate}"
            eligible.append(key)
            later = [p for cid, p in touched.items() if order[cid] > order[c.candidate_id]]
            if not any(attribution_correct(g.pointer_hints, p) for p in later):
                neglected.append(key)
            if record.cell in SINGLE_CONTEXT:
                masked[key] = _masked_before(record, c.candidate_id, record.budget.model_calls)
    return {"eligible": eligible, "neglected": neglected, "masked": masked}


def h_n(records: Sequence[RunRecordV2]) -> dict[str, Any]:
    """Per cell: the gate-based neglect rate over eligible failures and the share of runs that end with a neglected
    one; for the single-context cells split by whether the failing candidate's evidence was masked; the ledger-based
    neglect beside it for the MA family."""
    out: dict[str, Any] = {}
    for cell in sorted({r.cell for r in records}):
        mine = [r for r in records if r.cell == cell]
        runs = [gate_neglect(r) for r in mine]
        eligible = sum(len(x["eligible"]) for x in runs)
        neglected = sum(len(x["neglected"]) for x in runs)
        row: dict[str, Any] = {
            "failures": rate(neglected, eligible),
            "runs_with_one": rate(sum(bool(x["neglected"]) for x in runs), len(runs)),
        }
        if cell in SINGLE_CONTEXT:
            split: dict[str, list[int]] = {"masked": [0, 0], "unmasked": [0, 0], "unknown": [0, 0]}
            for x in runs:
                for key, m in x["masked"].items():
                    label = {True: "masked", False: "unmasked", None: "unknown"}[m]
                    split[label][0] += key in x["neglected"]
                    split[label][1] += 1
            row["by_masking"] = {k: rate(*v) for k, v in split.items()}
        if cell.startswith("MA"):
            ledger = [neglect(r) for r in mine]
            row["ledger_based"] = rate(sum(len(n) for n, _ in ledger), sum(e for _, e in ledger))
        out[cell] = row
    return out


H_C_RATIO: Final = 2.0  # 01's H-C: "MA costs at least 2x S*-struct"
TASK_FEATURES_NOT_RUN: Final = (
    "needs the frozen task features: scripts/task_features.py (06 §6.3; the easy-block rule is PROPOSED, operator "
    "decision at G3, gap 6), passed as task_features"
)


def _tokens(record: RunRecordV2) -> int:
    return sum(
        int(c.get("input_tokens") or 0) + int(c.get("output_tokens") or 0) for c in record.calls
    )


def h_c(
    records: Sequence[RunRecordV2], outcomes: BlockOutcomes, features: Mapping[str, Any] | None
) -> dict[str, Any]:
    if features is None:
        return {"not_run": TASK_FEATURES_NOT_RUN}
    runs = {(r.cell, r.task_id): r for r in records}
    blocks = sorted(
        b
        for b, f in features["tasks"].items()
        if f["easy"]
        and outcomes.track.get(b) == "G"
        and ("MA", b) in runs
        and ("S*-struct", b) in runs
    )
    costs = {"tokens": _tokens, "worker_minutes": lambda r: r.budget.worker_seconds / 60}
    ratio: dict[str, Any] = {}
    for name, cost in costs.items():
        pairs = [(cost(runs[("MA", b)]), cost(runs[("S*-struct", b)])) for b in blocks]
        per_block = [a / s for a, s in pairs if s > 0]
        total_s = sum(s for _, s in pairs)
        ratio[name] = {
            "median": statistics.median(per_block) if per_block else None,
            "pooled": sum(a for a, _ in pairs) / total_s if total_s else None,
            "blocks": len(per_block),
        }
    ma, s_struct = outcomes.dvc.get("MA", {}), outcomes.dvc.get("S*-struct", {})
    delta = paired_estimate(
        {b: ma[b] for b in blocks if b in ma}, {b: s_struct[b] for b in blocks if b in s_struct}
    )
    costly = any(r["pooled"] is not None and r["pooled"] >= H_C_RATIO for r in ratio.values())
    no_gain = delta["ci95"] is not None and delta["ci95"][0] <= 0
    return {
        "rule_status": features["rule"]["status"],
        "rule_sha256": features["rule"]["sha256"],
        "easy_blocks": len(blocks),
        "ratio_ma_over_s_struct": ratio,
        "delta_dvc_ma_minus_s_struct": delta,
        "coordination_tax": costly and no_gain,
        "reading": f"a coordination tax when a pooled cost ratio is at least {H_C_RATIO} and MA - S*-struct's 95% "
        "interval reaches 0 or below (01's H-C); descriptive",
    }


def _stratum(record: RunRecordV2, features: Mapping[str, Any] | None) -> str:
    """family/robot from the frozen task features, else from the run's stored specs."""
    task = (features or {}).get("tasks", {}).get(record.task_id)
    if task is not None:
        return f"{task['family']}/{task['robot']}"
    for doc in record.specs.values():
        robots = [str(r.get("prefab_id", "")) for r in (doc.get("robots") or {}).values()]
        robot = "jackal" if any(p.startswith("jackal") for p in robots) else "humanoid"
        return f"{doc.get('family')}/{robot}"
    return "unknown"


def h_k(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    features: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    struct = [r for r in records if r.cell == "S*-struct" and r.track == H_K_TRACK]
    strata: dict[str, dict[str, Any]] = {}
    for r in struct:
        first = next((c for c in r.candidates if c.exec_index == 0), None)
        row = strata.setdefault(_stratum(r, features), {"valid": 0, "runs": 0, "blocks": []})
        row["runs"] += 1
        row["valid"] += first is not None and first.eligible
        row["blocks"].append(r.task_id)
    groups: dict[str, list[str]] = {"above": [], "below": []}
    table = {}
    for name, row in sorted(strata.items()):
        share = row["valid"] / row["runs"] if row["runs"] else 0.0
        group = "above" if share > H_K_THRESHOLD else "below"
        groups[group] += row["blocks"]
        table[name] = {"first_candidate_valid": rate(row["valid"], row["runs"]), "group": group}
    ma, s_struct = outcomes.dvc.get("MA", {}), outcomes.dvc.get("S*-struct", {})
    return {
        "rule_status": RULE_STATUS,
        "threshold": H_K_THRESHOLD,
        "strata": table,
        **{
            f"ma_minus_s_struct_{g}": paired_estimate(
                {b: ma[b] for b in bs if b in ma}, {b: s_struct[b] for b in bs if b in s_struct}
            )
            for g, bs in groups.items()
        },
        "reading": "exploratory: the moderator is measured on S*-struct's own runs, after treatment (06 §6.3)",
    } | ({} if table else {"not_run": "no S*-struct Track G run: no stratum to rate"})


def secondary(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    derived: Sequence[DerivedRecordV2] = (),
    task_features: Mapping[str, Any] | None = None,
    *,
    track_r: BlockOutcomes | None = None,
    control_bands: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "reading": NO_SIGNIFICANCE,
        "bayes": BAYES,
        "h_w": h_w(outcomes),
        "denied_repeats": denied_repeats(records),
        "t_first": t_first(records),
        "idr": idr(records),
        "h_s": h_s(records, outcomes, derived, track_r),
        "h_g": h_g(records, outcomes, derived, track_r, control_bands),
        "conformance": conformance(records),
        "h_r": h_r(records),
        "h_n": h_n(records),
        "h_n_reading": "gate-based (primary, cell-uniform); the ledger-based neglect beside it for the MA family",
        "h_c": h_c(records, outcomes, task_features),
        "h_k": h_k(records, outcomes, task_features),
    }
