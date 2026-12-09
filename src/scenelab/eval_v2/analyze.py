"""``analyze_stage3()``: the outcome code over a campaign's run records (06 §5, §13; S3-B20).

Reads final run records (one write-once JSON row per run, ``runs_v2.record``) and refuses to analyse
if any of them fails run-level recompute-equality (``recompute(final=True)``, 06 §13).  A block is one
task (``task_id``) with its track; a cell's outcome on a block is its selected candidate's DVC with
obligations, from the stored replays.  Every started run is in its denominator: a block a cell has no
record for is missing data, and the contrasts refuse it (``confirmatory.contrast``).  Track R blocks
carry their lintability class (H-T excludes VIS-0).

It emits the confirmatory tests and family 2 with their preregistered readings
(``confirmatory.evaluate``), Table 1's columns that the records determine, pooled and in column groups
per family and track (06 §13): DVC and DVC-heldout k/n with Wilson intervals, the paired difference from
MA with Newcombe's interval, the Holm-adjusted p-values that were tested, first-pass k/n, the
static-dynamic gap, worker-minutes median and p90, tokens, dollars and the cap-bound rate; C2 by track,
the binding cap per cell, and each run's AC, neglect, coupling and OC2 row (``run_metrics``) with its
``St3_INVALIDATES_St2`` flag and its round-0 roots.  The design size (OD-14) is an argument with no
default: it says which Track G cells carry DVC-heldout (``eval_v2.design``), and so which final records
must have it.

Three readings are design judgments of the manager (23 Oct), recorded for Prereg-1 (checklist §4):

* **First-pass** (06 §4.3: "the validity of a run's round-0 roots, before any refinement, on the seed-0
  in-loop episode"): k/n = runs with at least one valid round-0 root over started runs (stage 2's
  ``first_pass_run_rate``), with the root-level rate beside it; valid = every hard gate of the root's
  in-loop report passed (the full report, not the cell's view).  Track R reports n/a: its round-0 root is
  the shared seeded defect.
* **Static-dynamic gap** (06 §4.3: "share of selected candidates passing every static gate but failing a
  dynamic gate or obligation on replay"): judged on the DVC replays 11, 22 and 33, static = every hard
  ``static`` and ``obligation_t0`` gate passes on all three, dynamic = some hard ``dynamic`` or
  ``obligation_dynamic`` gate fails on at least one.  The alternative reading judges the static gates on
  the seed-0 in-loop report (the t = 0 evidence the cell saw) instead.
* **Study 2 organisations** carry no DVC-heldout (06 defines it for Study 1's Track G cells).

The derived rows come from the derived arms' own records (``runs_v2.derived``: MA-1shot, checked against
its MA parent; B(k = 1), chain 1 of a Bx3 run read alone, checked against its Bx3 parent).  Not from any record, and said so
in Table 1: the prevalence-arm rate beside the gap, and DVC-all (the rater sessions' demotions).

The **prevalence arm** (06 §2.1: "16 prompts written by RB without the hazard template | One MA-static root, one
execution, 3 replays | Reported beside H-E"; 06 §4.3's "prevalence-arm gap rate"): its records carry ``arm:
"prevalence"`` and are kept out of every Study 1 computation (blocks, contrasts, Table 1's cell rows, the sensitivities,
the run metrics).  Its rate is the static-dynamic gap's flag on each run's one root, on the DVC replays, over the roots
with all three (Wilson 95%, no claim rule), pooled and per family, with the started, refused and static-valid counts
beside it; Table 1's gap column carries it in MA-static's row and its family/G groups.  The run count is checked
against 06's 16 (8 per family); a prompt run twice is refused (the manager's design judgments of 23 Oct).

The sensitivities (06 §6.3; Supp. 5) start with **C1 execution-matched** (06 §3): MA's ledger truncated at the
block's MA-static execution count with MA's selection re-applied (``runs_v2.derived``, arm ``C1-exec-matched``,
each record checked against its MA parent and its MA-static run), contrasted with MA-static by C1's estimator; its
p-value is descriptive, with no Holm adjustment and no reading.  Every Track G block with MA and MA-static needs
its record, as C1 needs both runs (the manager's design judgment of 23 Oct).

Blinding (06 §7): per-cell outcomes stay hidden until the W13 ledger freeze, so the command that
calls this refuses to print without ``--after-freeze``.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal, get_args
from uuid import UUID

from scenelab.contracts.v2.deviation import Deviation
from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.contracts.v2.gates import GateReport
from scenelab.eval_v2.confirmatory import (
    PAIRED_INTERVAL,
    BlockOutcomes,
    Confirmatory,
    Contrast,
    Status,
    contrast,
    evaluate,
    paired_interval,
    positive_control,
    status_thresholds,
)
from scenelab.eval_v2.design import carries_heldout, heldout_cells
from scenelab.eval_v2.estimands import DYNAMIC_KINDS, STATIC_KINDS, repair_rate
from scenelab.eval_v2.ladder import SIZE_BY_NAME
from scenelab.eval_v2.run_metrics import run_metrics
from scenelab.eval_v2.secondary import secondary
from scenelab.eval_v2.stats import Z95, bayes_p_positive, paired, wilson
from scenelab.eval_v2.strata import continuous, strata
from scenelab.eval_v2.variants import (
    contrast_row,
    dvc_all,
    heldout_contrasts,
    track_r_repair_outcomes,
)
from scenelab.eval_v2.versions import (
    Slot,
    block_tasks,
    partition,
    primary_records,
    split_blocks,
    v1_exclusions,
    versions_section,
)
from scenelab.runs_v2.caps import CapName
from scenelab.runs_v2.derived import (
    ARMS,
    C1_EXEC_MATCHED,
    DerivedRecordV2,
    recompute_derived,
)
from scenelab.runs_v2.record import RunRecordV2, load_record, recompute

Check = Callable[[RunRecordV2], list[str]]
PREVALENCE_PROMPTS = 16  # 06 §2.1
PREVALENCE_PER_FAMILY = 8  # 05 §8: 8 per family
PREVALENCE_ELSEWHERE = (
    "see MA-static's row (06 §4.3: the prevalence-arm rate beside the gap among MA-static winners)"
)
FIRST_PASS_TRACK_R = "n/a on Track R: its round-0 root is the shared seeded defect, so first-pass is 0 by construction"
ROOTS_REFUSED = "roots refused before execution carry no round in the record; the root rate counts executed ones"
GAP_CLAIM_LOWER = (
    0.10  # 06 §4.3: the gap is claimed only if its Wilson lower bound is at least this
)


def final_check(design_size: str) -> Check:
    """``recompute(final=True)``, each run due DVC-heldout as the design size says (06 §2.3)."""
    heldout_cells(design_size)  # an unknown size is an error here, not later
    return lambda r: recompute(
        r,
        final=True,
        heldout=r.arm is None and carries_heldout(design_size, r.cell, r.track),
    )


def first_pass(record: RunRecordV2) -> tuple[int, int]:
    """(valid, executed) round-0 roots of a run on their seed-0 in-loop episode (06 §4.3): valid = every
    hard gate of the root's in-loop report passed.  The shared Track R seeded root is not the cell's."""
    roots = [
        c
        for c in record.candidates
        if c.kind == "root" and c.round == 0 and not c.shared_root and c.report is not None
    ]
    return sum(c.report.dvc_valid() for c in roots if c.report is not None), len(roots)


def st3_invalidates_st2(record: RunRecordV2) -> bool | None:
    """06 §4.3's per-candidate flag: the selected candidate passes every hard static and t = 0 obligation
    gate on all three DVC replays but fails a hard dynamic gate or dynamic obligation on at least one.  None
    when the run selected nothing or lacks a DVC replay (it is not in the gap's denominator)."""
    return gap_flag(record.selected_id, record.replays)


def gap_flag(candidate: UUID | None, replays: Mapping[str, GateReport]) -> bool | None:
    """:func:`st3_invalidates_st2` for any replayed candidate (a run's selected one, or a derived arm's)."""
    parts = _static_dynamic(candidate, replays)
    return None if parts is None else parts[0] and parts[1]


def _static_dynamic(
    candidate: UUID | None, replays: Mapping[str, GateReport]
) -> tuple[bool, bool] | None:
    """(every hard static and t = 0 obligation gate passes on all three DVC replays, some hard dynamic gate or
    dynamic obligation fails on one); None without a candidate or one of the three replays."""
    if candidate is None:
        return None
    reports = [replays.get(str(s)) for s in DVC_SEEDS]
    if any(r is None for r in reports):
        return None
    static_ok = all(
        r is not None
        and r.built
        and all(g.passed is True for g in r.results if g.hard and g.kind in STATIC_KINDS)
        for r in reports
    )
    dynamic_fails = any(
        g.passed is False
        for r in reports
        if r is not None
        for g in r.results
        if g.hard and g.kind in DYNAMIC_KINDS
    )
    return static_ok, dynamic_fails


def family_of(record: RunRecordV2) -> str | None:
    """The family of a run's scenes (every stored spec of one run has its task's family); None for a run
    that stored no spec (every root refused before execution)."""
    families = {str(doc.get("family")) for doc in record.specs.values()}
    if len(families) > 1:
        raise ValueError(
            f"run {record.run_id} stores specs of several families: {sorted(families)}"
        )
    return next(iter(families), None)


def block_families(
    records: Sequence[RunRecordV2], given: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Each block's family, from the specs its runs stored (they must agree), else from ``given`` (the
    task set's), else ``unknown``: a block on which no run stored a spec cannot place itself."""
    seen: dict[str, set[str]] = {}
    for r in records:
        fam = family_of(r)
        seen.setdefault(r.task_id, set())
        if fam is not None:
            seen[r.task_id].add(fam)
    out: dict[str, str] = {}
    for block, fams in seen.items():
        if given is not None and block in given:
            fams = fams | {given[block]}
        if len(fams) > 1:
            raise ValueError(f"block {block} has runs of several families: {sorted(fams)}")
        out[block] = next(iter(fams), "unknown")
    return out


RECORD_NAME = "run_record.json"


def load_records(directory: Path) -> list[RunRecordV2]:
    """Every run record (``run_record.json``) under ``directory`` (recursively), in path order, so a campaign's
    ``runs/`` reads as it is, sidecars and job files beside the records; the derived arms' ``derived_*.json`` are
    :func:`runs_v2.derived.load_derived`'s."""
    return [load_record(p) for p in sorted(directory.rglob(RECORD_NAME))]


# The comparison each derived row carries: Table 1's column, the paired difference from MA on DVC (06 §13).  H-G
# (B(k = 1) vs A) is a secondary estimate on Track R repair (01; 05 §9.3), in ``secondary.h_g``, not a Table 1 column.
DERIVED_COMPARATORS: dict[str, tuple[str, ...]] = {"MA-1shot": ("MA",), "B-k1": ("MA",)}


def _paired_delta(
    comparator: Mapping[str, int], arm: Mapping[str, int], key: str
) -> dict[str, Any] | None:
    pair = paired({b: v for b, v in comparator.items() if b in arm}, arm)
    if not pair.n:
        return None
    return {
        key: pair.delta,
        "ci95": list(paired_interval(pair, Z95)),
        "p_delta_positive": bayes_p_positive(pair),  # 06 §6.1's paired Bayesian estimate
        "n": pair.n,
    }


def derived_rows(
    records: Sequence[RunRecordV2],
    derived: Sequence[DerivedRecordV2],
    outcomes: BlockOutcomes,
    block_family: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Table 1's derived rows (06 §13: "Derived: MA-1shot, B(k = 1)"): DVC k/n, the paired difference
    from MA per block with Newcombe's interval (no p-value; H-G is ``secondary.h_g``), the
    static-dynamic gap on the arm's own replays; the other columns as 06's row gives them (first-pass is
    the parent's roots or n/a on Track R, DVC-heldout is not run, the cost columns are the parent's).
    Blocks of the parent cell on the arm's track without a derived record are listed as missing."""
    family = block_families(records, block_family)
    rows: list[dict[str, Any]] = []
    for name in sorted(n for n, a in ARMS.items() if a.table1):
        arm = ARMS[name]
        mine = [d for d in derived if d.arm == name]
        dvc = {d.task_id: int(d.dvc.valid) for d in mine}
        expected = sorted(
            b
            for b, t in outcomes.track.items()
            if t == arm.track and b in outcomes.dvc.get(arm.parent_cell, {})
        )
        flags = [f for d in mine if (f := gap_flag(d.candidate_id, d.replays)) is not None]
        gap = _rate(sum(flags), len(flags))
        comparisons = {
            f"delta_vs_{c.lower()}": _paired_delta(
                outcomes.dvc.get(c, {}), dvc, f"{c.lower()}_minus_cell"
            )
            for c in DERIVED_COMPARATORS[name]
        }
        groups: dict[str, Any] = {}
        for key in sorted({f"{family.get(d.task_id, 'unknown')}/{d.track}" for d in mine}):
            in_group = {
                d.task_id: int(d.dvc.valid)
                for d in mine
                if f"{family.get(d.task_id, 'unknown')}/{d.track}" == key
            }
            groups[key] = {"dvc": _rate(sum(in_group.values()), len(in_group))} | {
                f"delta_vs_{c.lower()}": _paired_delta(
                    outcomes.dvc.get(c, {}), in_group, f"{c.lower()}_minus_cell"
                )
                for c in DERIVED_COMPARATORS[name]
            }
        rows.append(
            {
                "cell": arm.display,
                "arm": name,
                "derived": True,
                "dvc": _rate(sum(dvc.values()), len(dvc)),
                **comparisons,
                "holm_p": None,
                "missing_blocks": [b for b in expected if b not in dvc],
                **(
                    {
                        "note": f"no {arm.parent_cell} run on Track {arm.track}: nothing to derive from"
                    }
                    if not expected and not mine
                    else {}
                ),
                "same_as_parent_selection": sum(d.same_as_parent_selection for d in mine),
                "dvc_heldout": {
                    "not_run": f"{arm.display} replays the DVC seeds only (06 §5.5: 3 replay jobs)"
                },
                "first_pass": (
                    {"n/a": FIRST_PASS_TRACK_R}
                    if arm.track == "R"
                    else {"n/a": f"the round-0 roots are {arm.parent_cell}'s: see its row"}
                ),
                "static_dynamic_gap": gap
                | {
                    "claimed": bool(flags) and gap["wilson95"][0] >= GAP_CLAIM_LOWER,
                    "prevalence_arm_rate": PREVALENCE_ELSEWHERE,
                },
                "worker_minutes": None,
                "tokens": None,
                "usd": None,
                "cap_bound_rate": None,
                "groups": groups,
            }
        )
    return rows


def block_outcomes(records: Sequence[RunRecordV2], lint_class: Mapping[str, str]) -> BlockOutcomes:
    dvc: dict[str, dict[str, int]] = {}
    track: dict[str, Literal["G", "R"]] = {}
    for r in records:
        if r.dvc is None:
            raise ValueError(
                f"run {r.run_id} ({r.cell}, {r.task_id}) has no DVC: not a final record"
            )
        cell = dvc.setdefault(r.cell, {})
        if r.task_id in cell:
            raise ValueError(f"{r.cell} has two runs on block {r.task_id}")
        cell[r.task_id] = int(r.dvc.valid)
        if track.setdefault(r.task_id, r.track) != r.track:
            raise ValueError(f"block {r.task_id} is on both tracks")
    lints = {b: lint_class[b] for b, t in track.items() if t == "R" and b in lint_class}
    return BlockOutcomes(dvc=dvc, track=track, lint_class=lints)


_contrast = contrast_row


def tested_p(result: Confirmatory) -> dict[str, float]:
    """The confirmatory p-values as tested: Holm-adjusted with both confirmatory, the survivor's own p-value when the
    other was demoted (alone at 0.05), none when both were."""
    status = {"C1": result.c1_status, "C2": result.c2_status}
    p = {c.name: c.p_value for c in (result.c1, result.c2) if status[c.name] == "confirmatory"}
    return _holm_adjusted(p) if len(p) == 2 else p


def c1_execution_matched(
    outcomes: BlockOutcomes, derived: Sequence[DerivedRecordV2]
) -> dict[str, Any]:
    """C1's execution-matched sensitivity (06 §3, §6.3): MA's truncated-ledger DVC per Track G block against
    MA-static's, by C1's estimator (paired difference, Newcombe interval, exact sign test reported as descriptive),
    with how many blocks were truncated, kept MA's selection, or were replayed.  A Track G block without its
    derived record is refused, as ``contrast`` refuses a block without a run."""
    mine = {d.task_id: d for d in derived if d.arm == C1_EXEC_MATCHED}
    blocks = outcomes.blocks("G")
    if not blocks:
        return {"not_run": "no Track G block: C1 is a Track G contrast"}
    label = ARMS[C1_EXEC_MATCHED].display
    matched = BlockOutcomes(
        dvc={
            label: {b: int(d.dvc.valid) for b, d in mine.items()},
            "MA-static": outcomes.dvc.get("MA-static", {}),
        },
        track=outcomes.track,
    )
    missing = sorted(set(blocks) - set(mine))
    if missing:
        raise ValueError(f"C1 execution-matched: no {C1_EXEC_MATCHED} record for blocks {missing}")
    c = contrast("C1 execution-matched", matched, label, "MA-static", blocks)
    used = [mine[b] for b in blocks]
    truncated = [d for d in used if (d.parent_executions or 0) > (d.matched_executions or 0)]
    return {
        "contrast": _contrast(c, {})
        | {"p_value_reading": "descriptive (a sensitivity: no Holm, no reading)"},
        "blocks": len(used),
        "truncated": len(truncated),
        "not_truncated": len(used) - len(truncated),
        "selection_kept": sum(d.same_as_parent_selection for d in used),
        "replayed": sum(bool(d.replays) for d in used),
        "refit_on_verdicts": sum(d.selection_rule.startswith("BTL refit") for d in used),
        "executions_mean": {
            "MA": statistics.fmean(d.parent_executions or 0 for d in used) if used else None,
            "MA-static": statistics.fmean(d.matched_executions or 0 for d in used)
            if used
            else None,
        },
    }


# 06 §6.3's cap-bound exclusion (the manager's design judgment of 23 Oct): a run is cap-bound when a resource cap bound
# it; the 8 in-loop executions are the designed search horizon (03 §9.2 lists them apart from "any cap").
RESOURCE_CAPS: Final = frozenset(get_args(CapName)) - {"executions"}


def cap_bound_exclusion(records: Sequence[RunRecordV2], outcomes: BlockOutcomes) -> dict[str, Any]:
    """C1 and C2 again without the blocks where either compared run is cap-bound (06 §6.3; 04 row 6), by C1's and
    C2's estimator with descriptive p-values: primary, a resource cap bound the run (``RESOURCE_CAPS``); beside it, any
    cap including the execution count.  Each gives the blocks dropped."""
    runs: dict[tuple[str, str], RunRecordV2] = {(r.cell, r.task_id): r for r in records}

    def reading(caps: frozenset[str] | None) -> dict[str, Any]:
        def bound(cell: str, block: str) -> bool:
            run = runs.get((cell, block))
            cap = run.binding_cap if run is not None else None
            return cap is not None and (caps is None or cap in caps)

        out: dict[str, Any] = {}
        for name, comparator, track in (("c1", "MA-static", "G"), ("c2", "S*-struct", None)):
            blocks = outcomes.blocks(track)  # type: ignore[arg-type]
            dropped = sorted(b for b in blocks if bound("MA", b) or bound(comparator, b))
            kept = [b for b in blocks if b not in dropped]
            c = contrast(f"{name.upper()} cap-bound excluded", outcomes, "MA", comparator, kept)
            out[name] = _contrast(c, {}) | {"dropped": len(dropped), "dropped_blocks": dropped}
        return out

    return {
        "resource_cap": reading(RESOURCE_CAPS),
        "any_cap": reading(None),
        "resource_caps": sorted(RESOURCE_CAPS),
        "reading": "p-values descriptive (a sensitivity: no Holm, no reading); primary: a resource cap bound MA or "
        "the comparator; beside it, any binding cap including the 8 executions",
    }


TOKEN_AXIS: Final = (
    "output tokens, thinking included (the provider reports no separate reasoning count); calls of unknown usage "
    "count 0 and are counted"
)
TOKEN_MEASURE: Final = (
    "in-loop visible validity of the best-so-far candidate (visible-valid first, then Q_det, ties to the earlier "
    "execution), for both cells (06 §10: a pick never replayed is read in-loop and labelled so)"
)


def _cumulative_tokens(record: RunRecordV2) -> tuple[list[int], int]:
    """Output tokens after each logged call, in call order, and how many calls had unknown usage."""
    total, out, unknown = 0, [], 0
    for call in sorted(record.calls, key=lambda c: int(c.get("seq", 0))):
        if call.get("usage_known") is False:
            unknown += 1
        else:
            total += int(call.get("output_tokens") or 0)
        out.append(total)
    return out, unknown


def _token_ready(record: RunRecordV2) -> bool:
    """The run can be placed on the token axis: its call log is complete and every in-loop execution is stamped."""
    return len(record.calls) == record.budget.model_calls and all(
        c.calls_before is not None for c in record.candidates if c.exec_index is not None
    )


def _best_within(record: RunRecordV2, limit: float, cumulative: Sequence[int]) -> Any:
    """The best-so-far candidate executed within ``limit`` output tokens (the shared Track R root at 0)."""

    def tokens(c: Any) -> int:
        n = c.calls_before or 0
        return cumulative[n - 1] if n > 0 else 0

    pool = [
        c
        for c in record.candidates
        if c.report is not None
        and (c.shared_root or (c.exec_index is not None and tokens(c) <= limit))
    ]
    best = None
    for c in sorted(pool, key=lambda c: -1 if c.exec_index is None else c.exec_index):
        if best is None or (c.eligible, c.q_det or (-1, 0.0)) > (
            best.eligible,
            best.q_det or (-1, 0.0),
        ):
            best = c
    return best


def token_matched_c2(records: Sequence[RunRecordV2], outcomes: BlockOutcomes) -> dict[str, Any]:
    """C2's thinking-token-matched sensitivity (06 §3, §6.3; 01): on each block, both cells' anytime curves read at
    T_b, the smaller of the two runs' output tokens; the measure is the best-so-far candidate's in-loop visible
    validity, the same measure at each run's full budget beside it, by C2's estimator with a descriptive p.  A block
    whose runs cannot be placed on the token axis (no complete call log, or executions not stamped) is listed."""
    runs = {(r.cell, r.task_id): r for r in records}
    matched: dict[str, dict[str, int]] = {"MA": {}, "S*-struct": {}}
    full: dict[str, dict[str, int]] = {"MA": {}, "S*-struct": {}}
    replayed = {"MA": 0, "S*-struct": 0}
    not_computable, unknown, budgets = [], 0, []
    for block in outcomes.blocks():
        pair = [runs.get((cell, block)) for cell in ("MA", "S*-struct")]
        if any(r is None or not _token_ready(r) for r in pair):
            not_computable.append(block)
            continue
        tokens = {}
        for r in pair:
            assert r is not None
            tokens[r.cell] = _cumulative_tokens(r)
            unknown += tokens[r.cell][1]
        limit = min(cum[-1] if cum else 0 for cum, _ in tokens.values())
        budgets.append(limit)
        for r in pair:
            assert r is not None
            pick = _best_within(r, limit, tokens[r.cell][0])
            matched[r.cell][block] = int(pick is not None and pick.eligible)
            full[r.cell][block] = int(any(c.eligible for c in r.candidates if c.report is not None))
            replayed[r.cell] += pick is not None and pick.candidate_id == r.selected_id
    reading = {
        "axis": TOKEN_AXIS,
        "measure": TOKEN_MEASURE,
        "not_computable_blocks": not_computable,
        "unknown_usage_calls": unknown,
    }
    kept = sorted(matched["MA"])
    if not kept:
        return {"not_run": "no block with both runs on the token axis"} | reading
    track = {b: outcomes.track[b] for b in kept}
    at_t = contrast(
        "C2 token-matched", BlockOutcomes(dvc=matched, track=track), "MA", "S*-struct", kept
    )
    at_full = contrast(
        "C2 full budget, in-loop", BlockOutcomes(dvc=full, track=track), "MA", "S*-struct", kept
    )
    return {
        "matched": _contrast(at_t, {}),
        "full_budget": _contrast(at_full, {}),
        "matched_pick_is_replayed_selection": replayed,
        "token_budget_median": statistics.median(budgets),
        "p_value_reading": "descriptive (a sensitivity: no Holm, no reading)",
    } | reading


def h_e_estimands(
    records: Sequence[RunRecordV2],
    prevalence: Mapping[str, Any],
    block_family: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """H-E's estimands, reported before C1 (06 §4.3): the static-dynamic gap among MA-static's Track G winners with its
    claim rule; **MA's repair rate of dynamic failures**, 06 §5.2's r ("Share of MA runs with >= 1 dynamically failing
    round-0 root whose selected candidate is DVC-valid on replay") over Study 1's Track G MA runs, pooled and per
    family, with the gap-conditioned variant beside it; and the prevalence-arm rate (the ``prevalence_arm`` section).
    Track G only: on Track R MA's round-0 root is the shared seeded root, not its own."""
    family = block_families(records, block_family)
    winners = [r for r in records if r.cell == "MA-static" and r.track == "G"]
    flags = [f for r in winners if (f := st3_invalidates_st2(r)) is not None]
    gap = _rate(sum(flags), len(flags))
    by_family: dict[str, Any] = {}
    for name in sorted({family[r.task_id] for r in records if r.cell == "MA" and r.track == "G"}):
        mine = [r for r in records if family[r.task_id] == name]
        by_family[name] = {
            "repair_rate": repair_rate(mine),
            "repair_rate_gap_conditioned": repair_rate(mine, gap_conditioned=True),
        }
    return {
        "static_dynamic_gap_ma_static_track_g": gap
        | {"claimed": bool(flags) and gap["wilson95"][0] >= GAP_CLAIM_LOWER},
        "ma_repair_rate": repair_rate(records),
        "ma_repair_rate_gap_conditioned": repair_rate(records, gap_conditioned=True),
        "by_family": by_family,
        "prevalence_arm_rate": prevalence["pooled"]["rate"],
        "reading": "r as written is primary (any dynamically failing round-0 root); the gap-conditioned r counts only "
        "runs with a root static-valid and dynamically failing; OP confirms the definitions at OD-14 (06 §5.2)",
    }


THRESHOLDS_NOT_RUN: Final = (
    "needs the stored replay evidence: scripts/stage3_threshold_sensitivity.py (06 §6.3), passed as "
    "threshold_sensitivity"
)


def threshold_contrasts(
    records: Sequence[RunRecordV2], outcomes: BlockOutcomes, data: Mapping[str, Any] | None
) -> dict[str, Any]:
    """06 §6.3's thresholds varied: C1 and C2 with each run's DVC from ``data``
    (``eval_v2.threshold_sensitivity.run_variants``), which must cover every Study 1 run and agree with its stored
    DVC; the runs whose DVC a variant flips are listed.  p-values descriptive."""
    if data is None:
        return {"not_run": THRESHOLDS_NOT_RUN}
    by_run = {str(e["run_id"]): e for e in data["runs"]}
    missing = sorted(str(r.run_id) for r in records if str(r.run_id) not in by_run)
    if missing:
        raise ValueError(f"the threshold sensitivity misses runs {missing}")
    for r in records:
        if r.dvc is None or by_run[str(r.run_id)]["stored_dvc"] != r.dvc.valid:
            raise ValueError(f"the threshold sensitivity's run {r.run_id} is not this record")
    out: dict[str, Any] = {}
    for name, overrides in data["variants"].items():
        dvc: dict[str, dict[str, int]] = {}
        flipped = []
        for r in records:
            valid = bool(by_run[str(r.run_id)]["dvc"][name])
            dvc.setdefault(r.cell, {})[r.task_id] = int(valid)
            if r.dvc is not None and valid != r.dvc.valid:
                flipped.append({"run_id": str(r.run_id), "cell": r.cell, "task_id": r.task_id})
        varied = BlockOutcomes(dvc=dvc, track=outcomes.track, lint_class=outcomes.lint_class)
        c1 = contrast(f"C1 {name}", varied, "MA", "MA-static", varied.blocks("G"))
        c2 = contrast(f"C2 {name}", varied, "MA", "S*-struct", varied.blocks())
        out[name] = {
            "overrides": dict(overrides),
            "c1": _contrast(c1, {}),
            "c2": _contrast(c2, {}),
            "dvc_flipped": len(flipped),
            "flipped_runs": flipped,
        }
    return {
        "variants": out,
        "self_check": data["self_check"],
        "notes": list(data["notes"]),
        "p_value_reading": "descriptive (a sensitivity: no Holm, no reading)",
    }


# 06 §5.3: "Any null at S-lean, S-min or S-min/FB5 | Printed beside its Prereg-1 projected power".
NULL_POWER_SIZES: Final = ("S-lean", "S-min", "S-min/FB5")


def null_power(
    result: Confirmatory, design_size: str, power_table: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Each confirmatory null at a small design size with its Prereg-1 projected power: the burn-in memo's entry
    for the design's C1 n / C2 n (``estimands.c1_status``'s ``power``)."""
    if design_size not in NULL_POWER_SIZES:
        return {}
    status = {"C1": result.c1_status, "C2": result.c2_status}
    nulls = [k for k in ("C1", "C2") if status[k] == "confirmatory" and not result.rejected[k]]
    if not nulls:
        return {}
    size = SIZE_BY_NAME[design_size]
    key = f"C1 n {size.c1_n} / C2 n {size.c2_n}"
    if power_table is None:
        entry: Any = {
            "not_given": "pass the burn-in memo's power table: analyze_stage3(power_table=...)"
        }
    elif key not in power_table:
        raise ValueError(f"the power table has no entry {key!r} for design size {design_size}")
    else:
        entry = power_table[key]
    return {k: {"design": key, "projected_power": entry} for k in nulls}


def _holm_adjusted(p: Mapping[str, float]) -> dict[str, float]:
    """Holm's step-down adjusted p-values (the reported column of Table 1)."""
    order = sorted(p, key=lambda k: p[k])
    m = len(order)
    out: dict[str, float] = {}
    running = 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * p[k]))
        out[k] = running
    return out


def _quantile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[round(q * 100) - 1]


def _tokens(records: Iterable[RunRecordV2]) -> dict[str, int]:
    total: Counter[str] = Counter()
    for r in records:
        for call in r.calls:
            for key in ("input_tokens", "output_tokens"):
                value = call.get(key)
                if isinstance(value, int):
                    total[key] += value
    return {"input": total["input_tokens"], "output": total["output_tokens"]}


def _rate(k: int, n: int) -> dict[str, Any]:
    return {"k": k, "n": n, "wilson95": list(wilson(k, n))}


def _columns(
    runs: Sequence[RunRecordV2],
    dvc: Mapping[str, int],
    design_size: str,
    prevalence: Any = PREVALENCE_ELSEWHERE,
) -> dict[str, Any]:
    """The columns of Table 1 the records determine for one cell's runs (all of them, or one group); the gap
    column carries ``prevalence``, the prevalence-arm rate in MA-static's row and family/G groups."""
    cell = runs[0].cell if runs else None
    carrying = [r for r in runs if cell and carries_heldout(design_size, cell, r.track)]
    held = [r.dvc_heldout.valid for r in carrying if r.dvc_heldout is not None]
    track_g = [r for r in runs if r.track == "G"]
    roots = [first_pass(r) for r in track_g]
    flags = [f for r in runs if (f := st3_invalidates_st2(r)) is not None]
    gap = _rate(sum(flags), len(flags))
    minutes = sorted(r.budget.worker_seconds / 60.0 for r in runs)
    return {
        "dvc": _rate(sum(dvc.values()), len(dvc)),
        "dvc_heldout": (
            {"k": sum(held), "n": len(held)}
            if carrying
            else {"not_carried": f"{cell} does not carry DVC-heldout at {design_size} (06 §2.3)"}
        ),
        "first_pass": (
            _rate(sum(v >= 1 for v, _ in roots), len(track_g))
            | {
                "roots": {"valid": sum(v for v, _ in roots), "executed": sum(e for _, e in roots)},
                "note": ROOTS_REFUSED,
            }
            if track_g
            else {"n/a": FIRST_PASS_TRACK_R}
        ),
        "static_dynamic_gap": gap
        | {
            "claimed": bool(flags) and gap["wilson95"][0] >= GAP_CLAIM_LOWER,
            "prevalence_arm_rate": prevalence,
        },
        "worker_minutes": {
            "median": statistics.median(minutes) if minutes else None,
            "p90": _quantile(minutes, 0.9),
        },
        "tokens": _tokens(runs),
        "usd": str(sum((Decimal(r.budget.usd) for r in runs), Decimal("0"))),
        "cap_bound_rate": (
            sum(r.binding_cap is not None for r in runs) / len(runs) if runs else None
        ),
    }


def table1(
    records: Sequence[RunRecordV2],
    outcomes: BlockOutcomes,
    result: Confirmatory,
    design_size: str,
    block_family: Mapping[str, str] | None = None,
    prevalence: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """One row per cell, pooled, with its column groups per family and track (``groups``, keyed
    ``<family>/<track>``; a block's family from :func:`block_families`).  ``prevalence`` (:func:`prevalence_arm`)
    gives MA-static's gap column its prevalence-arm rate, pooled and per family."""
    tested: dict[str, Contrast] = {"MA-static": result.c1, "S*-struct": result.c2}
    family2 = {"MA-verdict": result.family2["H-T"], "S*": result.family2["H-SA"]}
    adjusted = tested_p(result)
    f2 = (
        _holm_adjusted({k: v.p_value for k, v in result.family2.items()})
        if result.family2_opened
        else {}
    )
    family = block_families(records, block_family)
    group_of = {r.run_id: f"{family[r.task_id]}/{r.track}" for r in records}
    rows = []
    for cell in sorted(outcomes.dvc, key=lambda c: (c != "MA", c)):
        mine = [r for r in records if r.cell == cell]
        contrast = tested.get(cell) or family2.get(cell)
        p_adjusted = None
        if cell in tested:
            p_adjusted = adjusted.get(tested[cell].name)
        elif cell in family2:
            p_adjusted = f2.get(family2[cell].name)
        groups: dict[str, Any] = {}
        for key in sorted({group_of[r.run_id] for r in mine}):
            runs = [r for r in mine if group_of[r.run_id] == key]
            blocks = {r.task_id for r in runs}
            dvc = {b: v for b, v in outcomes.dvc[cell].items() if b in blocks}
            family_name, track_name = key.split("/")
            column = _columns(
                runs,
                dvc,
                design_size,
                _prevalence_rate(prevalence, cell, family_name if track_name == "G" else None),
            )
            if cell != "MA":
                # Within the group, paired over the blocks both cells ran (no p-value: nothing is tested here).
                ma = {b: v for b, v in outcomes.dvc.get("MA", {}).items() if b in blocks}
                pair = paired(ma, dvc)
                column["delta_vs_ma"] = (
                    {
                        "ma_minus_cell": pair.delta,
                        "ci95": list(paired_interval(pair, Z95)),
                        "n": pair.n,
                    }
                    if pair.n
                    else None
                )
            groups[key] = column
        rows.append(
            {
                "cell": cell,
                # Paired over the contrast's blocks; positive when MA is ahead (06 §5).
                "delta_vs_ma": (
                    {"ma_minus_cell": contrast.delta, "ci95": list(contrast.ci95)}
                    if contrast
                    else None
                ),
                "holm_p": p_adjusted,
                **_columns(
                    mine, outcomes.dvc[cell], design_size, _prevalence_rate(prevalence, cell, "")
                ),
                "groups": groups,
            }
        )
    return rows


def _prevalence_rate(prevalence: Mapping[str, Any] | None, cell: str, family: str | None) -> Any:
    """What the gap column shows for the prevalence arm: in MA-static's row the pooled rate (``family`` ""), in its
    family/G groups that family's; elsewhere a pointer."""
    if cell != "MA-static" or prevalence is None or family is None:
        return PREVALENCE_ELSEWHERE
    if family == "":
        return prevalence["pooled"]["rate"]
    group = prevalence["families"].get(family)
    return group["rate"] if group is not None else {"n/a": f"no prevalence prompt of {family}"}


def prevalence_arm(
    records: Sequence[RunRecordV2], block_family: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """The prevalence arm (06 §2.1, §4.3): per prompt, the static-dynamic gap's flag on its one root (the DVC
    replays; :func:`st3_invalidates_st2`), and the rate k/n with its Wilson 95% interval over the roots with all
    three replays, pooled and per family; beside it the prompts started, those with no root executed, the roots
    static-valid on replay, and the prompts by their root proposals (``root_proposals``: a root the validator or the
    pre-check rejected is proposed again, up to 3 in all; plan-time feedback only, so the rate's n is kept).  An estimate: no claim rule.  The count is checked against 06's 16 prompts (8 per
    family) and listed, not refused; a prompt run twice is refused."""
    doubled = sorted(t for t, n in Counter(r.task_id for r in records).items() if n > 1)
    if doubled:
        raise ValueError(f"the prevalence arm has two runs of {doubled}")
    family = block_families(records, block_family)
    prompts: list[dict[str, Any]] = []
    for r in sorted(records, key=lambda r: r.task_id):
        parts = _static_dynamic(r.selected_id, r.replays)
        prompts.append(
            {
                "task_id": r.task_id,
                "family": family[r.task_id],
                "root_executed": r.selected_id is not None,
                "root_proposals": r.root_proposals,
                "static_valid": None if parts is None else parts[0],
                "gap": None if parts is None else parts[0] and parts[1],
            }
        )

    def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        flags = [row["gap"] for row in rows if row["gap"] is not None]
        return {
            "started": len(rows),
            "no_root_executed": sum(not row["root_executed"] for row in rows),
            "without_three_dvc_replays": sum(row["gap"] is None for row in rows),
            "static_valid": sum(row["static_valid"] is True for row in rows),
            # the root re-proposals after a plan-time rejection (the manager's ruling of 23 Oct): prompts by how many
            # proposals they took; a record written before the field says nothing
            "root_proposals": {
                str(k): sum(row["root_proposals"] == k for row in rows) for k in (1, 2, 3)
            }
            | {"not_recorded": sum(row["root_proposals"] is None for row in rows)},
            "rate": _rate(sum(flags), len(flags)),
        }

    families = {
        name: summary([p for p in prompts if p["family"] == name])
        for name in sorted({p["family"] for p in prompts})
    }
    return {
        "pooled": summary(prompts),
        "families": families,
        "prompts": prompts,
        "expected": {"prompts": PREVALENCE_PROMPTS, "per_family": PREVALENCE_PER_FAMILY},
        "count_matches": len(prompts) == PREVALENCE_PROMPTS
        and all(f["started"] == PREVALENCE_PER_FAMILY for f in families.values()),
        "reading": "the gap's flag on each prompt's one root (06 §4.3): every hard static and t = 0 obligation gate "
        "passes on the DVC replays 11, 22 and 33, some hard dynamic gate or dynamic obligation fails on one; n is the "
        "roots with all three replays; an estimate, no claim rule",
    } | (
        {}
        if prompts
        else {"not_run": "no prevalence-arm record: the arm's 16 MA-static roots did not run"}
    )


def analyze_stage3(
    records: Sequence[RunRecordV2],
    *,
    design_size: str,
    lint_class: Mapping[str, str],
    c1_status: Status,
    c2_status: Status,
    manipulation_check_passed: bool,
    open_family2_on_c2_alone: bool,
    open_family2_on_c1_alone: bool,
    check: Check | None = None,
    block_family: Mapping[str, str] | None = None,
    derived: Sequence[DerivedRecordV2] = (),
    threshold_sensitivity: Mapping[str, Any] | None = None,
    task_features: Mapping[str, Any] | None = None,
    demoted_gates: Collection[str] | None = None,
    control_bands: Mapping[str, Mapping[str, Any]] | None = None,
    power_table: Mapping[str, Any] | None = None,
    study_versions: Mapping[str, Slot] | None = None,
    deviations: Sequence[Deviation] = (),
    pooled_versions: Collection[tuple[int, int]] = (),
) -> dict[str, Any]:
    """``design_size`` is the signed one (OD-14); it has no default.  ``check`` defaults to
    :func:`final_check` at that size.  ``block_family`` (the task set's families) places a block on which
    no run stored a spec in its column group.  Prevalence records (``arm: "prevalence"``) are checked like every
    record and then kept out of every Study 1 computation; :func:`prevalence_arm` reads them.

    ``c1_status`` and ``c2_status`` are OP's (OD-14; 07 §9.2's shortfall rules); the family-2 flags have no default
    (06 §5.4 leaves the C1-demoted case to Prereg-1, and nothing states the C2-demoted case), and the output records
    them.  PC-R is computed here (``confirmatory.positive_control``), on Track R repair when ``control_bands`` are given
    (``variants.track_r_repair_outcomes``), else on DVC.  ``demoted_gates`` (rater session 1) gives DVC-all.

    Study versions (06 §8.4; checklist §6 (s); ``eval_v2.versions``): ``study_versions`` maps each run id to its
    (study, version), from the ``slot.json`` beside its record (``versions.load_study_versions``); ``deviations`` are
    the ledger's.  Every section above reads version 1, without the blocks a reopening excluded; each later version
    gets its own tables, never pooled except in a sensitivity ``pooled_versions`` names (Prereg-1's pairs, empty by
    default).  Without ``study_versions`` every record is version 1."""
    final = final_check(design_size)
    problems = {str(r.run_id): p for r in records if (p := (check or final)(r))}
    parents = {r.run_id: r for r in records}
    for d in derived:
        parent = parents.get(d.parent_run_id)
        if parent is None:
            raise ValueError(f"derived {d.arm} record of run {d.parent_run_id}: no such run record")
        matched = parents.get(d.matched_run_id) if d.matched_run_id is not None else None
        if found := recompute_derived(d, parent, matched):
            problems[f"{d.arm}:{d.parent_run_id}"] = found
    if problems:
        raise ValueError(f"{len(problems)} records fail recompute-equality: {problems}")
    by_version = partition(records, study_versions)
    block_task = block_tasks(records, study_versions)
    versions = versions_section(by_version, deviations, lint_class, pooled_versions, block_task)
    records = primary_records(
        by_version, v1_exclusions(deviations, block_task), split_blocks(by_version)
    )
    kept = {r.run_id for r in records}
    derived = [d for d in derived if d.parent_run_id in kept]
    prevalence = prevalence_arm([r for r in records if r.arm == "prevalence"], block_family)
    records = [r for r in records if r.arm is None]
    outcomes = block_outcomes(records, lint_class)
    repaired, repair_report = track_r_repair_outcomes(records, outcomes, control_bands)
    track_r_label = "Track R repair" if repaired is not None else "DVC (no control bands given)"
    pcr = positive_control(repaired or outcomes, outcome=track_r_label)
    result = evaluate(
        outcomes,
        c1_status=c1_status,
        c2_status=c2_status,
        manipulation_check_passed=manipulation_check_passed,
        pcr_positive=pcr["positive"],
        open_family2_on_c2_alone=open_family2_on_c2_alone,
        open_family2_on_c1_alone=open_family2_on_c1_alone,
        h_t_outcomes=repaired,
    )
    adjusted = tested_p(result)
    beside = null_power(result, design_size, power_table)
    readings = result.readings + [
        f"{k} null at {design_size}: printed beside its Prereg-1 projected power (null_power; 06 §5.3)"
        for k in beside
    ]
    caps: dict[str, dict[str, int]] = {}
    for r in records:
        caps.setdefault(r.cell, {})
        key = r.binding_cap or "none"
        caps[r.cell][key] = caps[r.cell].get(key, 0) + 1
    out: dict[str, Any] = {
        "records": len(records),
        "prevalence_records": prevalence["pooled"]["started"],
        "blocks": dict(Counter(outcomes.track.values())),
        "h_e_estimands": h_e_estimands(records, prevalence, block_family),
        "confirmatory": {
            "c1_status": result.c1_status,
            "c2_status": result.c2_status,
            "status_thresholds": status_thresholds(outcomes),
            "c1": _contrast(result.c1, adjusted),
            "c2": _contrast(result.c2, adjusted),
            "c2_by_track": {t: _contrast(c, {}) for t, c in result.c2_by_track.items()},
            "rejected": result.rejected,
            "family2_opened": result.family2_opened,
            "family2": {k: _contrast(c, {}) for k, c in result.family2.items()},
            "family2_rejected": result.family2_rejected,
            "family2_gate": result.family2_gate,
            "pc_r": pcr,
            "null_power": beside,
            "interval": PAIRED_INTERVAL,
            "readings": readings,
        },
        "track_r_repair": repair_report,
        "design_size": design_size,
        "table1": table1(records, outcomes, result, design_size, block_family, prevalence)
        + derived_rows(records, derived, outcomes, block_family),
        "table1_notes": {
            "first_pass": FIRST_PASS_TRACK_R,
            "derived_rows": "MA-1shot and B(k = 1) from their derived records (runs_v2.derived), "
            "each checked against its parent run",
            "dvc_all": "see sensitivities.dvc_all (from rater session 1's demotions, 06 §9.2)",
        },
        "prevalence_arm": prevalence,
        "sensitivities": {
            "c1_execution_matched": c1_execution_matched(outcomes, derived),
            "cap_bound_exclusion": cap_bound_exclusion(records, outcomes),
            "c2_token_matched": token_matched_c2(records, outcomes),
            "thresholds": threshold_contrasts(records, outcomes, threshold_sensitivity),
            "dvc_heldout": heldout_contrasts(records, outcomes),
            "dvc_all": dvc_all(records, outcomes, demoted_gates),
        },
        "secondary": secondary(
            records, outcomes, derived, task_features, track_r=repaired, control_bands=control_bands
        ),
        "strata": strata(records, outcomes, block_families(records, block_family), h_t=repaired),
        "continuous_metrics": continuous(records),
        "binding_caps": caps,
        "run_metrics": [
            run_metrics(r)
            | {
                "St3_INVALIDATES_St2": st3_invalidates_st2(r),
                "first_pass_roots": dict(zip(("valid", "executed"), first_pass(r), strict=True)),
            }
            for r in records
        ],
    }
    return out | versions


def write_analysis(path: Path, analysis: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(analysis, indent=2, sort_keys=True, default=str) + "\n")
