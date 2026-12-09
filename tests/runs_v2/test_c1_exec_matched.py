"""C1's execution-matched sensitivity (06 §3; ``runs_v2.derived``, arm ``C1-exec-matched``): MA's ledger truncated
at the block's MA-static execution count, MA's selection re-applied (BTL refit on the ranker's recorded verdicts
among the kept candidates; the latest ranking restricted for a record without verdicts), replays only where the
selection changes; and the run record's verdicts, from which recompute refits every ranking (manager's design
judgments of 23 Oct)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.episode import DVC_SEEDS, make_episode_inputs_v2
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.derived import (
    C1_EXEC_MATCHED,
    DerivedRecordV2,
    derived_record,
    execution_matched_of,
    recompute_derived,
)
from scenelab.runs_v2.record import (
    RunRecordV2,
    judgements_among,
    recompute,
    recompute_selection,
)
from tests.runs_v2.support import fake_report, unity_receipt
from tests.runs_v2.test_record import edit, ma_record, replayed

# ma_record("G"): three roots that fail a visible gate (executions 0 to 2), then visible-valid children at 3 and
# 4 (round 1) and 5 and 6 (round 2); rankings over [3, 4], then [3, 4, 5, 6] twice; MA selects 3.


def ma(record: RunRecordV2 | None = None) -> RunRecordV2:
    return replayed(record or ma_record("G"), (*DVC_SEEDS, 44, 55, 66))


def static_of(parent: RunRecordV2, executions: int) -> RunRecordV2:
    """The block's MA-static run, as this arm reads it: its cell, track, task and in-loop execution count."""
    budget = {**parent.budget.model_dump(mode="json"), "executions": executions}
    return edit(parent, run_id=str(uuid.uuid4()), cell="MA-static", budget=budget)


def at(record: RunRecordV2, *positions: int) -> list[uuid.UUID]:
    return [record.candidates[p].candidate_id for p in positions]


def with_verdicts(record: RunRecordV2, verdicts: list[tuple[int, int, str, int]]) -> RunRecordV2:
    """``record`` with these verdicts (candidate positions shown first and second, the winner, the ranking call)
    and its rankings and selection refit from them, so it still recomputes."""
    asked_at = {j.ranking: j.executions for j in record.judgements or []}
    doc: dict[str, Any] = record.model_dump(mode="json")
    doc["judgements"] = [
        {
            "first": str(record.candidates[a].candidate_id),
            "second": str(record.candidates[b].candidate_id),
            "winner": w,
            "executions": asked_at[k],
            "ranking": k,
        }
        for a, b, w, k in verdicts
    ]
    out = RunRecordV2.model_validate(doc)
    from scenelab.runs_v2.btl import order

    rankings = []
    for k, ranking in enumerate(out.rankings):
        members = set(ranking)
        ids = [c.candidate_id for c in out.candidates if c.candidate_id in members]
        rankings.append(order(ids, judgements_among(out, members, ranking=k)))
    out = out.model_copy(update={"rankings": rankings})
    return out.model_copy(update={"selected_id": recompute_selection(out)})


# 3 and 4 split their pair; 4 beats 5 and 5 beats 3, so over all four 4 ranks above 3 and MA selects 4, while
# the verdicts between the two kept at a cut of 5 (3 and 4) are a tie, and BTL keeps the given order: 3.
CYCLE = [
    (3, 4, "first", 0),
    (4, 3, "first", 0),
    (4, 5, "first", 1),
    (5, 4, "second", 1),
    (3, 5, "second", 1),
    (5, 3, "first", 1),
]


def c1(
    parent: RunRecordV2, executions: int, *, stuck: tuple[int, ...] = ()
) -> tuple[DerivedRecordV2, RunRecordV2]:
    """The arm's record as ``unity_exec.replay_derived`` writes it, with its MA-static run: fake replays on the
    DVC seeds when the selection changes (``H.dyn_stuck`` failing on ``stuck``), none when it is MA's own."""
    matched = static_of(parent, executions)
    cid, _ = execution_matched_of(parent, executions)
    if cid is None or cid == parent.selected_id:
        return derived_record(parent, C1_EXEC_MATCHED, {}, matched=matched), matched
    sel = next(c for c in parent.candidates if c.candidate_id == cid)
    spec = SceneSpec.model_validate(parent.specs[sel.spec_sha256])
    reports: dict[int, GateReport] = {}
    for s in DVC_SEEDS:
        rep = fake_report(spec, cid)
        results = [
            r.model_copy(update={"passed": s not in stuck}) if r.gate == "H.dyn_stuck" else r
            for r in rep.results
        ]
        reports[s] = rep.model_copy(update={"results": results, "episode_seed": s})
    inputs = {s: make_episode_inputs_v2(spec, s) for s in DVC_SEEDS}
    return derived_record(
        parent,
        C1_EXEC_MATCHED,
        reports,
        matched=matched,
        inputs=inputs,
        receipts={s: unity_receipt(i) for s, i in inputs.items()},
        worker_seconds=150.0,
    ), matched


# --- the ranker's verdicts in the run record ---------------------------------------------------------------------
def test_the_record_keeps_the_rankers_verdicts_and_recompute_refits_every_ranking() -> None:
    rec = ma_record("G")
    assert rec.judgements and recompute(rec) == []
    assert {j.ranking for j in rec.judgements} == {0, 1, 2}
    assert all(
        j.executions in (5, 7) for j in rec.judgements
    )  # asked after rounds 1 and 2 executed
    cycle = with_verdicts(rec, CYCLE)
    assert recompute(cycle) == [] and cycle.selected_id == at(rec, 4)[0]
    flipped = with_verdicts(rec, [*CYCLE[:2], (4, 5, "second", 1), *CYCLE[3:]])
    forged = flipped.model_copy(
        update={"rankings": cycle.rankings, "selected_id": cycle.selected_id}
    )
    assert any("not the BTL refit" in p for p in recompute(forged))
    early = rec.model_copy(
        update={"judgements": [rec.judgements[0].model_copy(update={"executions": 4})]}
    )
    assert any("asked before a candidate of the pair executed" in p for p in recompute(early))
    assert recompute(rec.model_copy(update={"judgements": None})) == []  # a record written before


def test_roles_that_keep_no_verdicts_leave_the_field_empty() -> None:
    from tests.runs_v2.test_scheduler import scheduler

    result = scheduler("MA").run()  # fake roles: they rank, but keep no pairwise verdicts
    assert result.rankings and result.judgements is None


# --- the selection ------------------------------------------------------------------------------------------------
def test_a_cut_refits_btl_on_the_verdicts_among_the_kept_candidates() -> None:
    parent = ma(with_verdicts(ma_record("G"), CYCLE))
    cid, rule = execution_matched_of(parent, 5)
    assert cid == at(parent, 3)[0] and rule.startswith("BTL refit")
    # a record written before the verdicts were kept: the latest ranking, restricted, which puts 4 first
    old = parent.model_copy(update={"judgements": None})
    cid, rule = execution_matched_of(old, 5)
    assert cid == at(parent, 4)[0] == parent.selected_id and rule.startswith(
        "latest recorded ranking"
    )


def test_the_fallbacks_and_the_untruncated_block() -> None:
    parent = ma()
    assert execution_matched_of(parent, 7) == (
        parent.selected_id,
        execution_matched_of(parent, 9)[1],
    )
    assert execution_matched_of(parent, 7)[1].startswith("not truncated")
    # no verdict between the two kept visible-valid candidates: their highest Q_det (3: (4, 0.75) over (4, 0.625))
    bare = parent.model_copy(update={"judgements": []})
    assert recompute(bare) == []
    cid, rule = execution_matched_of(bare, 5)
    assert cid == at(parent, 3)[0] and rule.startswith("highest Q_det among the kept visible-valid")
    # nothing visible-valid kept: the highest Q_det root (1: (3, 0.75)); nothing kept: none
    cid, rule = execution_matched_of(parent, 3)
    assert cid == at(parent, 1)[0] and "none visible-valid" in rule
    assert execution_matched_of(parent, 0) == (None, "nothing executed within the matched count")


# --- the derived record -------------------------------------------------------------------------------------------
def test_an_unchanged_selection_reuses_mas_dvc_replays_and_runs_none() -> None:
    parent = ma()
    assert parent.dvc is not None
    for k in (
        5,
        7,
        8,
    ):  # a cut that keeps MA's choice, the same count, and MA-static executing more
        d, matched = c1(parent, k)
        assert d.same_as_parent_selection and d.replays == {} and d.worker_seconds == 0
        assert d.dvc == parent.dvc and (d.matched_executions, d.parent_executions) == (k, 7)
        assert recompute_derived(d, parent, matched) == []
    with pytest.raises(ValueError, match="reuses the parent's replays"):
        derived_record(
            parent, C1_EXEC_MATCHED, {11: parent.replays["11"]}, matched=static_of(parent, 7)
        )


def test_a_changed_selection_is_replayed_and_recompute_checks_the_match() -> None:
    parent = ma()
    d, matched = c1(parent, 3, stuck=(22,))
    assert not d.same_as_parent_selection and sorted(d.replays) == ["11", "22", "33"]
    assert d.candidate_id == at(parent, 1)[0] and not d.dvc.valid
    assert recompute_derived(d, parent, matched) == []
    assert any("not the record given" in p for p in recompute_derived(d, parent, None))
    four = edit(static_of(parent, 4), run_id=str(matched.run_id))
    assert any("matched count recomputes" in p for p in recompute_derived(d, parent, four))
    forged = d.model_copy(update={"dvc": d.dvc.model_copy(update={"valid": True})})
    assert any("DVC recomputes" in p for p in recompute_derived(forged, parent, matched))
    elsewhere = edit(matched, task_id="another-task")
    with pytest.raises(ValueError, match="matched to MA-static"):
        derived_record(parent, C1_EXEC_MATCHED, {}, matched=elsewhere)
    with pytest.raises(ValueError, match="needs its MA-static run"):
        derived_record(parent, C1_EXEC_MATCHED, {})


def test_nothing_kept_is_dvc_0_with_no_replays() -> None:
    parent = ma()
    d, matched = c1(parent, 0)
    assert d.candidate_id is None and d.replays == {} and not d.dvc.valid
    assert recompute_derived(d, parent, matched) == []


def test_a_synthetic_count_is_recorded_and_never_passes_recompute() -> None:
    parent = ma()
    d = derived_record(parent, C1_EXEC_MATCHED, {}, synthetic_executions=7)
    assert d.matched_run_id is None and d.matched_executions == 7
    assert recompute_derived(d, parent) == [
        "no matched run: a synthetic count (dev checks only), never analysed"
    ]


def test_replay_derived_runs_a_job_only_when_the_selection_changes(tmp_path: Path) -> None:
    from scenelab.runs_v2.unity_exec import UnityV2Executor, replay_derived
    from tests.runs_v2.test_unity_exec import CAT as YARD_CAT
    from tests.runs_v2.test_unity_exec import CAT_PATH, SPEC, no_lock, recorded_replay_suite
    from tests.runs_v2.test_unity_exec import GOAL as YARD_GOAL

    parent = ma()
    root = next(c for c in parent.candidates if c.candidate_id == at(parent, 1)[0])
    # the recorded yard episode stands in for the root's spec
    yard = parent.model_copy(
        update={"specs": {**parent.specs, root.spec_sha256: SPEC.model_dump(mode="json")}}
    )
    calls: list[str] = []

    def suite(spec: Path, cat: Path, goal: Path, out: Path, seeds: Any, promoted: bool) -> int:
        calls.append(out.name)
        return recorded_replay_suite(spec, cat, goal, out, seeds, promoted)

    execute = UnityV2Executor(
        YARD_GOAL,
        YARD_CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_replay_suite=suite,
        lock=no_lock([]),
    )
    kept = replay_derived(yard, execute, C1_EXEC_MATCHED, matched=static_of(yard, 7))
    assert calls == [] and kept.same_as_parent_selection and kept.replays == {}
    changed = replay_derived(yard, execute, C1_EXEC_MATCHED, matched=static_of(yard, 3))
    assert calls == [f"replays_{C1_EXEC_MATCHED}"] and sorted(changed.replays) == ["11", "22", "33"]
    assert changed.candidate_id == root.candidate_id and changed.replay_template_sha256


def test_the_committed_synthetic_dev_check_recomputes_except_its_missing_match() -> None:
    """artifacts/c1-exec-matched-dev-r1 (23 Oct): a forced cut of 1 on the replay dev run's MA record (no MA-static dev run
    exists); its first execution, a root failing a visible gate, was replayed on the worker."""
    from scenelab.runs_v2.derived import load_derived
    from scenelab.runs_v2.record import load_record

    artifacts = Path(__file__).resolve().parents[2] / "artifacts"
    parent = load_record(artifacts / "stage3-replays-r1" / "run_record.json")
    (d,) = load_derived(artifacts / "c1-exec-matched-dev-r1")
    assert recompute_derived(d, parent) == [
        "no matched run: a synthetic count (dev checks only), never analysed"
    ]
    assert (d.matched_executions, d.parent_executions) == (1, 6) and not d.same_as_parent_selection
    assert sorted(d.replays) == ["11", "22", "33"] and not d.dvc.valid
