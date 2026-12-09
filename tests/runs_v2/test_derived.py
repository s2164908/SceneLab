"""Derived replay-only arms (``runs_v2.derived``): MA-1shot chosen from MA's record, replayed on the DVC
seeds with their episode inputs, recorded in its own write-once file and recomputed against its parent."""

from __future__ import annotations

import uuid
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.episode import DVC_SEEDS, make_episode_inputs_v2
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.derived import (
    DerivedRecordV2,
    derived_path,
    derived_record,
    load_derived,
    ma_1shot_of,
    recompute_derived,
    write_derived,
)
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.record import RunRecordV2, load_record, record_of, write_record
from scenelab.runs_v2.replay import ma_1shot
from scenelab.runs_v2.scheduler import RunScheduler
from tests.runs_v2.support import fake_report, unity_receipt
from tests.runs_v2.test_ma_roles import CAT, GOAL, ScriptedModel
from tests.runs_v2.test_record import committed_v2_record_paths
from tests.runs_v2.test_single_agent import FakeEvidence

ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"


def ma_run(track: str = "G") -> tuple[Any, RunRecordV2]:
    model = ScriptedModel()
    ticks = count()
    budget = Budget(caps_for("MA"), clock=lambda: float(next(ticks)))
    roles = MARoles(
        call=model,
        task_prompt="t",
        goal=GOAL,
        catalogue=CAT,
        cell="MA",
        budget=budget,
        evidence=FakeEvidence(),
    )
    result = RunScheduler(
        cell="MA",
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    ).run()
    record = record_of(result, run_id=uuid.uuid4(), track=track, task_id="apt-dev-01")  # type: ignore[arg-type]
    return result, record


def one_shot(parent: RunRecordV2, *, stuck: tuple[int, ...] = ()) -> DerivedRecordV2:
    """MA-1shot of ``parent`` as ``unity_exec.replay_derived`` records it, with fake replays that pass
    every gate except ``H.dyn_stuck`` on the ``stuck`` seeds."""
    cid, _ = ma_1shot_of(parent)
    assert cid is not None
    sel = next(c for c in parent.candidates if c.candidate_id == cid)
    spec = SceneSpec.model_validate(parent.specs[sel.spec_sha256])
    reports: dict[int, GateReport] = {}
    for s in DVC_SEEDS:
        rep = fake_report(spec, cid)
        # the outcome is set here, not by the fake's cart: stuck on the seeds named, clear elsewhere
        results = [
            r.model_copy(update={"passed": s not in stuck}) if r.gate == "H.dyn_stuck" else r
            for r in rep.results
        ]
        reports[s] = rep.model_copy(update={"results": results, "episode_seed": s})
    inputs = {s: make_episode_inputs_v2(spec, s) for s in DVC_SEEDS}
    return derived_record(
        parent,
        "MA-1shot",
        reports,
        inputs=inputs,
        receipts={s: unity_receipt(i) for s, i in inputs.items()},
        worker_seconds=180.0,
    )


def test_ma_1shot_from_the_record_is_the_round_0_leader_the_run_chose() -> None:
    """The record carries what ``replay.ma_1shot`` reads from the run: the same leader."""
    result, record = ma_run()
    leader = ma_1shot(result)
    assert leader is not None and ma_1shot_of(record)[0] == leader.candidate_id
    roots = [c for c in record.candidates if c.kind == "root" and c.round == 0]
    assert ma_1shot_of(record)[0] in {c.candidate_id for c in roots}


def test_a_derived_record_recomputes_against_its_parent_and_catches_forgeries() -> None:
    _, parent = ma_run()
    derived = one_shot(parent)
    assert recompute_derived(derived, parent) == []
    assert derived.same_as_parent_selection == (derived.candidate_id == parent.selected_id)
    assert sorted(derived.replays) == ["11", "22", "33"] and derived.dvc.valid
    other = next(c for c in parent.candidates if c.candidate_id != derived.candidate_id)
    doc = derived.model_dump(mode="json")
    doc["candidate_id"] = str(other.candidate_id)
    assert any(
        "the selection recomputes" in p
        for p in recompute_derived(DerivedRecordV2.model_validate(doc), parent)
    )
    doc = derived.model_dump(mode="json")
    doc["replay_inputs"]["22"] = doc["replay_inputs"]["11"]
    assert any(
        p.startswith("replay 22: the episode inputs")
        for p in recompute_derived(DerivedRecordV2.model_validate(doc), parent)
    )
    doc = derived.model_dump(mode="json")
    del doc["replays"]["33"], doc["replay_inputs"]["33"], doc["replay_receipts"]["33"]
    assert any(
        "replays cover seeds" in p
        for p in recompute_derived(DerivedRecordV2.model_validate(doc), parent)
    )
    failed = one_shot(parent, stuck=(22,))
    assert not failed.dvc.valid and recompute_derived(failed, parent) == []
    forged = failed.model_copy(update={"dvc": derived.dvc})
    assert any("DVC recomputes" in p for p in recompute_derived(forged, parent))
    _, stranger = ma_run()
    assert any("does not match the parent" in p for p in recompute_derived(derived, stranger))
    assert recompute_derived(derived.model_copy(update={"arm": "B(k=1)"}), parent) == [
        "unknown or not yet derivable arm 'B(k=1)'"
    ]


def test_a_run_without_an_executed_round_0_root_derives_nothing_built() -> None:
    _, parent = ma_run()
    doc = parent.model_dump(mode="json")
    for c in doc["candidates"]:
        if c["kind"] == "root":
            c.update(report=None, eligible=False, q_det=None, exec_index=None)
    bare = RunRecordV2.model_construct(**RunRecordV2.model_validate(doc).__dict__)
    derived = derived_record(bare, "MA-1shot", {})
    assert derived.candidate_id is None and not derived.dvc.valid
    assert derived.selection_rule == "no executed round-0 root"
    assert recompute_derived(derived, bare) == []


def test_derived_records_are_write_once_files_beside_the_run_record(tmp_path: Path) -> None:
    from scenelab.eval_v2.analyze import load_records

    _, parent = ma_run()
    run_dir = tmp_path / "runs" / "apt-dev-01"
    write_record(run_dir / "run_record.json", parent)
    path = derived_path(run_dir, "MA-1shot")
    assert path.name == "derived_MA-1shot.json"
    write_derived(path, one_shot(parent))
    with pytest.raises(FileExistsError):
        write_derived(path, one_shot(parent))
    with pytest.raises(ValueError, match="starts with"):
        write_derived(run_dir / "MA-1shot.json", one_shot(parent))
    assert [r.run_id for r in load_records(tmp_path)] == [
        parent.run_id
    ]  # the derived file is skipped
    (back,) = load_derived(tmp_path)
    assert (
        back.parent_run_id == parent.run_id
        and recompute_derived(back, load_record(run_dir / "run_record.json")) == []
    )


def test_the_committed_ma_track_g_records_name_a_round_0_leader() -> None:
    """stage3-replays-r1: its ranker produced no round-0 ranking and its one executed root failed, so the
    leader is that root by Q_det (it is not the run's selected candidate)."""
    real = load_record(ARTIFACTS / "stage3-replays-r1" / "run_record.json")
    cid, rule = ma_1shot_of(real)
    assert str(cid).startswith("799fba06") and rule == "the highest Q_det round-0 root"
    assert cid != real.selected_id
    for path in committed_v2_record_paths(ARTIFACTS):
        rec = load_record(path)
        if rec.cell == "MA" and rec.track == "G":
            cid, rule = ma_1shot_of(rec)
            assert cid is None or any(
                c.candidate_id == cid and c.round == 0 for c in rec.candidates
            ), path


def test_replay_derived_runs_the_leader_in_its_own_job_directory(tmp_path: Path) -> None:
    """The leader may be MA's selected candidate, whose replays are ``replays/``: the arm's are
    ``replays_MA-1shot/``, three seeds, one suite call, with the receipts recorded."""
    from scenelab.runs_v2.unity_exec import UnityV2Executor, replay_derived
    from tests.runs_v2.test_unity_exec import CAT as YARD_CAT
    from tests.runs_v2.test_unity_exec import CAT_PATH, SPEC, no_lock, recorded_replay_suite
    from tests.runs_v2.test_unity_exec import GOAL as YARD_GOAL

    _, parent = ma_run()
    leader, _ = ma_1shot_of(parent)
    sel = next(c for c in parent.candidates if c.candidate_id == leader)
    # the recorded yard episode stands in for the leader's spec
    specs = {**parent.specs, sel.spec_sha256: SPEC.model_dump(mode="json")}
    yard = parent.model_copy(update={"specs": specs})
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
    derived = replay_derived(yard, execute, "MA-1shot")
    assert calls == ["replays_MA-1shot"] and sorted(derived.replays) == ["11", "22", "33"]
    assert sorted(derived.replay_receipts) == ["11", "22", "33"] and derived.replay_template_sha256
    base = tmp_path / "candidates" / str(leader)
    assert (base / "replays_MA-1shot_22_gate_report.json").is_file()
    assert derived.worker_seconds == sum(40.0 + s for s in DVC_SEEDS)


def test_the_committed_ma_1shot_record_recomputes_against_its_parent() -> None:
    """artifacts/stage3-replays-r1: the first derived replay on the worker (23 Oct), MA-1shot of the MA run."""
    parent = load_record(ARTIFACTS / "stage3-replays-r1" / "run_record.json")
    (derived,) = load_derived(ARTIFACTS / "stage3-replays-r1")
    assert recompute_derived(derived, parent) == []
    assert not derived.same_as_parent_selection and sorted(derived.replays) == ["11", "22", "33"]


# --- B(k = 1): chain 1 of a Bx3 run read alone (01 §70, §351) ---------------------------------------------
B3_DEV = ARTIFACTS / "track-r-baselines-dev-r1" / "b3-d15-r1" / "run_record.json"


def b_k1(parent: RunRecordV2) -> DerivedRecordV2:
    """B(k = 1) of ``parent`` with fake replays that pass every gate."""
    from scenelab.runs_v2.derived import b_k1_of

    cid, _ = b_k1_of(parent)
    assert cid is not None
    sel = next(c for c in parent.candidates if c.candidate_id == cid)
    spec = SceneSpec.model_validate(parent.specs[sel.spec_sha256])
    reports = {
        s: fake_report(spec, cid).model_copy(
            update={
                "episode_seed": s,
                "results": [
                    r.model_copy(update={"passed": True}) for r in fake_report(spec, cid).results
                ],
            }
        )
        for s in DVC_SEEDS
    }
    inputs = {s: make_episode_inputs_v2(spec, s) for s in DVC_SEEDS}
    return derived_record(
        parent,
        "B-k1",
        reports,
        inputs=inputs,
        receipts={s: unity_receipt(i) for s, i in inputs.items()},
    )


def test_b_k1_is_chain_1s_representative_and_the_dev_run_is_the_overlap_case() -> None:
    """The audit lane's Bx3 dev run: chain 1 executed one candidate, which is its representative and also
    Bx3's selection (chain_selected['1'] == selected_id)."""
    from scenelab.runs_v2.derived import b_k1_of

    parent = load_record(B3_DEV)
    cid, rule = b_k1_of(parent)
    assert cid == parent.chain_selected["1"] == parent.selected_id
    assert rule == "chain 1's representative (best by visible gates, then Q_det)"
    derived = b_k1(parent)
    assert derived.same_as_parent_selection and derived.track == "R"
    assert recompute_derived(derived, parent) == []
    _, ma = ma_run()
    assert any("B-k1 derives from B3 on Track R" in p for p in recompute_derived(derived, ma))


def test_b_k1_falls_back_to_the_seeded_root_when_chain_1_executed_nothing() -> None:
    from scenelab.runs_v2.derived import b_k1_of

    parent = load_record(B3_DEV)
    doc = parent.model_dump(mode="json")
    doc["candidates"] = [c for c in doc["candidates"] if c["chain"] != 1]
    bare = RunRecordV2.model_construct(**RunRecordV2.model_validate(doc).__dict__)
    cid, rule = b_k1_of(bare)
    root = next(c for c in bare.candidates if c.shared_root)
    assert cid == root.candidate_id and rule == "the seeded root (chain 1 executed nothing)"


def test_table1_has_a_b_k1_row_with_its_difference_from_ma() -> None:
    """Table 1's column is the difference from MA; H-G (B(k = 1) vs A, 06 §5.5) is secondary.h_g."""
    from scenelab.eval_v2.analyze import derived_rows
    from scenelab.eval_v2.confirmatory import BlockOutcomes

    parent = load_record(B3_DEV)
    derived = b_k1(parent)
    block = parent.task_id
    outcomes = BlockOutcomes(
        dvc={"MA": {block: 1}, "A": {block: 0}, "B3": {block: 1}},
        track={block: "R"},
        lint_class={block: "VIS-0"},
    )
    rows = {r["cell"]: r for r in derived_rows([parent], [derived], outcomes)}
    row = rows["B(k = 1)"]
    assert (row["dvc"]["k"], row["dvc"]["n"]) == (1, 1) and row["missing_blocks"] == []
    assert (
        row["delta_vs_ma"]["ma_minus_cell"] == 0.0 and "delta_vs_a" not in row
    )  # H-G: secondary.h_g
    assert row["same_as_parent_selection"] == 1 and "n/a" in row["first_pass"]
    assert rows["MA-1shot"]["dvc"]["n"] == 0  # no MA Track G run here


def test_the_committed_b_k1_record_recomputes_against_its_bx3_parent() -> None:
    """artifacts/track-r-baselines-dev-r1/b3-d15-r1: the first B(k = 1) derived replay on the worker (23 Oct),
    chain 1's representative, which is also Bx3's selection (the overlap case)."""
    parent = load_record(B3_DEV)
    (derived,) = load_derived(B3_DEV.parent)
    assert derived.arm == "B-k1" and derived.same_as_parent_selection
    assert recompute_derived(derived, parent) == [] and sorted(derived.replays) == [
        "11",
        "22",
        "33",
    ]
