"""S3-B20 (run level): a run's record recomputes from its own bytes, and any edit to what code
decided (a gate verdict, the selection, an execution count, a spec, a replay outcome) is caught."""

from __future__ import annotations

import json
import uuid
from itertools import count
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.episode import make_episode_inputs_v2
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.caps import Budget, caps_for
from scenelab.runs_v2.ma_roles import MARoles
from scenelab.runs_v2.record import (
    RunRecordV2,
    as_built,
    load_record,
    recompute,
    recompute_selection,
    record_of,
    with_replays,
    write_record,
)
from scenelab.runs_v2.scheduler import RunScheduler
from tests.runs_v2.support import fake_report, unity_receipt
from tests.runs_v2.test_ma_roles import CAT, GOAL, ScriptedModel
from tests.runs_v2.test_single_agent import FakeEvidence
from tests.runs_v2.test_study2 import Q2Model
from tests.runs_v2.test_study2 import run as run_study2


def ma_record(track: str = "G") -> RunRecordV2:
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
    s = RunScheduler(
        cell="MA",
        roles=roles,
        execute=lambda spec, cid: fake_report(spec, cid),
        budget=budget,
        catalogue=CAT,
        goal=GOAL,
    )
    result = s.run()
    findings = [f for fs in roles.findings.values() for f in fs]
    return record_of(
        result, run_id=uuid.uuid4(), track=track, task_id="apt-dev-01", findings=findings
    )  # type: ignore[arg-type]


def replay(record: RunRecordV2, seed: int, *, stuck: bool = False) -> GateReport:
    assert record.selected_id is not None
    sel = next(c for c in record.candidates if c.candidate_id == record.selected_id)
    spec = SceneSpec.model_validate(record.specs[sel.spec_sha256])
    rep = fake_report(spec, record.selected_id)
    if stuck:
        results = [
            r if r.gate != "H.dyn_stuck" else r.model_copy(update={"passed": False})
            for r in rep.results
        ]
        rep = rep.model_copy(update={"results": results})
    return rep.model_copy(update={"episode_seed": seed})


def replayed(
    record: RunRecordV2, seeds: tuple[int, ...], *, stuck: tuple[int, ...] = ()
) -> RunRecordV2:
    """The record with replays on ``seeds``, each given its seed's EpisodeInputsV2 and a receipt
    saying the template applied them (as ``unity_exec.replay_selected`` records them)."""
    assert record.selected_id is not None
    sel = next(c for c in record.candidates if c.candidate_id == record.selected_id)
    spec = SceneSpec.model_validate(record.specs[sel.spec_sha256])
    inputs = {s: make_episode_inputs_v2(spec, s) for s in seeds}
    return with_replays(
        record,
        {s: replay(record, s, stuck=s in stuck) for s in seeds},
        inputs=inputs,
        receipts={s: unity_receipt(i) for s, i in inputs.items()},
    )


def edit(record: RunRecordV2, **update: Any) -> RunRecordV2:
    return RunRecordV2.model_validate({**record.model_dump(mode="json"), **update})


def test_an_ma_run_recomputes_from_its_record() -> None:
    rec = ma_record()
    assert recompute(rec) == []
    assert rec.selected_id == recompute_selection(rec) is not None
    assert rec.budget.executions == sum(1 for c in rec.candidates if c.exec_index is not None)
    assert (
        rec.findings
        and rec.rankings
        and len(rec.specs) == len({c.spec_sha256 for c in rec.candidates})
    )


def test_a_study2_run_records_its_construction_steps() -> None:
    roles, result, _ = run_study2("Hy", Q2Model())
    rec = record_of(
        result,
        run_id=uuid.uuid4(),
        track="G",
        task_id="q2-n5-a",
        construction=[s.as_json() for s in roles.steps],
    )
    assert recompute(rec) == [] and rec.cell == "Q2-Hy"
    assert {s["stage"] for s in rec.construction} >= {"plan", "draft", "merge", "events", "route"}


def test_edited_gate_verdicts_and_selection_are_caught() -> None:
    rec = ma_record()
    doc = rec.model_dump(mode="json")
    # Flip a recorded eligibility.
    doc["candidates"][0]["eligible"] = not doc["candidates"][0]["eligible"]
    assert any("eligibility recomputes" in p for p in recompute(RunRecordV2.model_validate(doc)))
    # Select another candidate than the rule gives.
    other = next(c.candidate_id for c in rec.candidates if c.candidate_id != rec.selected_id)
    assert any("selection recomputes" in p for p in recompute(edit(rec, selected_id=str(other))))
    # Rewrite a gate report so the stuck robot passes: eligibility and Q_det no longer match.
    doc = rec.model_dump(mode="json")
    root = doc["candidates"][0]
    for g in root["report"]["results"]:
        if g["gate"] == "H.dyn_stuck":
            g["passed"] = True
    problems = recompute(RunRecordV2.model_validate(doc))
    assert any("eligibility" in p for p in problems) and any("Q_det" in p for p in problems)


def test_edited_specs_counts_and_lineage_are_caught() -> None:
    rec = ma_record()
    doc = rec.model_dump(mode="json")
    first = next(iter(doc["specs"]))
    doc["specs"][first]["lighting"]["exposure"]["fixed_ev"] = 3.0
    assert any("hashes to" in p for p in recompute(RunRecordV2.model_validate(doc)))
    budget = {**rec.budget.model_dump(mode="json"), "executions": rec.budget.executions + 1}
    assert any("in-loop executions" in p for p in recompute(edit(rec, budget=budget)))
    doc = rec.model_dump(mode="json")
    child = next(c for c in doc["candidates"] if c["parent_id"])
    child["parent_id"] = str(uuid.uuid4())
    assert any("not an earlier candidate" in p for p in recompute(RunRecordV2.model_validate(doc)))


def test_replays_give_dvc_and_dvc_heldout() -> None:
    rec = ma_record("G")
    full = replayed(rec, (11, 22, 33, 44, 55, 66))
    assert (
        full.dvc is not None
        and full.dvc.valid
        and full.dvc_heldout is not None
        and full.dvc_heldout.valid
    )
    assert recompute(full) == []
    one_fails = replayed(rec, (11, 22, 33, 44, 55, 66), stuck=(66,))
    assert one_fails.dvc is not None and one_fails.dvc.valid
    assert one_fails.dvc_heldout is not None and not one_fails.dvc_heldout.valid
    # Claiming DVC-heldout anyway is caught; so is a missing seed.
    forged = edit(
        one_fails, dvc_heldout={"valid": True, "per_seed": {"44": True, "55": True, "66": True}}
    )
    assert any("DVC-heldout recomputes" in p for p in recompute(forged))
    short = replayed(rec, (11, 22))
    assert short.dvc is not None and not short.dvc.valid
    assert any("replays cover seeds" in p for p in recompute(short))


def test_track_r_replays_only_the_dvc_seeds() -> None:
    rec = ma_record("R")
    full = replayed(rec, (11, 22, 33))
    assert full.dvc_heldout is None and recompute(full) == []


def test_each_replay_must_carry_its_seeds_episode_inputs_and_their_receipt() -> None:
    """05 §13: a replay runs with make_episode_inputs_v2's perturbations for its seed, and the episode
    applied them (its receipt).  An unperturbed replay, another seed's inputs, a receipt that
    disagrees or a spawn outside the PlayMode test's bound are all caught."""
    rec = ma_record("G")
    seeds = (11, 22, 33, 44, 55, 66)
    good = replayed(rec, seeds)
    assert recompute(good) == []
    bare = with_replays(rec, {s: replay(rec, s) for s in seeds})  # the gap before 22 Oct
    assert sum("an unperturbed replay" in p for p in recompute(bare)) == 6
    doc = good.model_dump(mode="json")
    doc["replay_inputs"]["22"] = doc["replay_inputs"]["11"]  # seed 11's inputs replayed as 22
    assert any(
        p.startswith("replay 22: the episode inputs are not")
        for p in recompute(RunRecordV2.model_validate(doc))
    )
    # seed 66 asks for the held-out camera only when DM1a is promoted: the record says which
    assert any("replay 66" in p for p in recompute(edit(good, dm1a_promoted=True)))
    doc = good.model_dump(mode="json")
    doc["replay_receipts"]["33"]["light_gain"] = 1.0
    doc["replay_receipts"]["44"]["form"] = "seed"
    doc["replay_receipts"]["55"]["applied"]["robots"]["jackal_0"]["spawn_error_m"] = 0.01
    doc["replay_receipts"]["66"]["applied"]["controllers"]["jackal_0"] = (
        "jackal_skid_steer_v1/reference"
    )
    problems = recompute(RunRecordV2.model_validate(doc))
    assert any(p.startswith("replay 33: the receipt's light gain") for p in problems)
    assert any(p.startswith("replay 44: the episode applied the form 'seed'") for p in problems)
    assert any(p.startswith("replay 55: jackal_0: the built spawn's error") for p in problems)
    assert any(p.startswith("replay 66: jackal_0: the applied controller") for p in problems)
    doc = good.model_dump(mode="json")
    del doc["replay_receipts"]["11"]
    assert "replay 11: no receipt of the applied episode inputs" in recompute(
        RunRecordV2.model_validate(doc)
    )
    # a replay that did not build has no receipt, and that is its outcome, not a problem
    unbuilt = doc["replays"]["11"] | {"built": False, "results": [], "compile_errors": ["x"]}
    doc["replays"]["11"] = unbuilt
    doc["dvc"] = {"valid": False, "per_seed": {"11": False, "22": True, "33": True}}
    assert recompute(RunRecordV2.model_validate(doc)) == []


def test_the_inputs_are_checked_against_the_spec_as_built_with_its_pinned_template() -> None:
    """The suite pins ``template_ref.template_sha256`` to the template's hash before it builds, so a
    replay's inputs carry the pinned spec's hash (the first real run with replays, 22 Oct, recorded
    them so: its six inputs differed from the unpinned candidate's only in ``spec_sha256``).  The
    record keeps the template hash and recompute rebuilds the inputs from the spec as built."""
    rec = ma_record("G")
    sel = next(c for c in rec.candidates if c.candidate_id == rec.selected_id)
    template = "d" * 64
    built = as_built(SceneSpec.model_validate(rec.specs[sel.spec_sha256]), template)
    assert built.sha256() != sel.spec_sha256
    seeds = (11, 22, 33, 44, 55, 66)
    inputs = {s: make_episode_inputs_v2(built, s) for s in seeds}
    pinned = _with_log(
        with_replays(
            rec,
            {s: replay(rec, s) for s in seeds},
            inputs=inputs,
            receipts={s: unity_receipt(i) for s, i in inputs.items()},
            template_sha256=template,
        )
    )
    assert pinned.replay_template_sha256 == template
    assert recompute(pinned, final=True) == []
    problems = recompute(edit(pinned, replay_template_sha256=None))
    assert len(problems) == 6 and all("(no template hash recorded)" in p for p in problems)


def test_a_track_g_cell_without_dvc_heldout_replays_the_dvc_seeds_only() -> None:
    """06 §2.3: DVC-heldout belongs to the Track G cells that carry it; the replay set is a parameter."""
    rec = ma_record("G")
    sel = next(c for c in rec.candidates if c.candidate_id == rec.selected_id)
    spec = SceneSpec.model_validate(rec.specs[sel.spec_sha256])
    inputs = {s: make_episode_inputs_v2(spec, s) for s in (11, 22, 33)}
    dvc_only = _with_log(
        with_replays(
            rec,
            {s: replay(rec, s) for s in inputs},
            inputs=inputs,
            receipts={s: unity_receipt(i) for s, i in inputs.items()},
            seeds=(11, 22, 33),
        )
    )
    assert dvc_only.dvc is not None and dvc_only.dvc.valid and dvc_only.dvc_heldout is None
    assert recompute(dvc_only, final=True, heldout=False) == []
    assert "a final Track G record has no DVC-heldout" in recompute(dvc_only, final=True)


ARTIFACTS = Path(__file__).resolve().parents[2] / "artifacts"
FIRST_REPLAYS = ARTIFACTS / "stage3-replays-r1"


def test_every_committed_run_record_still_parses_and_recomputes() -> None:
    """The dev and dry-run records stored before the replay inputs (stage3-dev-runs-r1,
    study2-dry-runs-r1): in-loop records, no replays, none of the new fields; they must still load
    and recompute with no problem.  A record stored with its replays (since 23 Oct: the Track R
    baselines' dev runs) is checked as final."""
    paths = [p for p in committed_v2_record_paths(ARTIFACTS) if FIRST_REPLAYS not in p.parents]
    assert len(paths) >= 29
    for path in paths:
        rec = load_record(path)
        if rec.replays:
            assert recompute(rec, final=True, heldout=rec.track == "G") == [], path
            continue
        assert recompute(rec) == [], path
        assert not rec.replay_inputs and rec.dm1a_promoted is False, path


def test_the_first_real_run_with_replays_recomputes_with_its_builds_template_hash() -> None:
    """artifacts/stage3-replays-r1: written by the first version of the input check, before the
    record kept the template hash, it lists one problem per replay as stored; with the hash its
    replay build pinned (the suite's summary) it recomputes as final with none."""
    rec = load_record(FIRST_REPLAYS / "run_record.json")
    assert (
        sorted(rec.replays) == ["11", "22", "33", "44", "55", "66"]
        and rec.replay_template_sha256 is None
    )
    stored = recompute(rec, final=True)
    assert len(stored) == 6 and all("(no template hash recorded)" in p for p in stored)
    summary = FIRST_REPLAYS / "candidates" / str(rec.selected_id) / "replays" / "summary.json"
    template = json.loads(summary.read_text(encoding="utf-8"))["template_sha256"]
    pinned = rec.model_copy(update={"replay_template_sha256": template})
    assert recompute(pinned, final=True) == []


def test_a_record_written_before_the_replay_inputs_still_parses_and_recomputes() -> None:
    """Records stored before 22 Oct have no replays and none of the new fields."""
    rec = ma_record()
    doc = rec.model_dump(mode="json")
    for key in ("dm1a_promoted", "replay_inputs", "replay_receipts"):
        del doc[key]
    old = RunRecordV2.model_validate(doc)
    assert old == rec and recompute(old) == []


def test_a_record_is_written_once_and_reads_back_identically(tmp_path: Path) -> None:
    rec = ma_record()
    path = tmp_path / "runs" / f"{rec.run_id}.json"
    write_record(path, rec)
    back = load_record(path)
    assert back == rec and back.canonical_json() == path.read_bytes()
    with pytest.raises(FileExistsError):
        write_record(path, rec)
    assert not list(path.parent.glob("*.tmp"))


def test_an_unexecuted_candidate_cannot_carry_a_score() -> None:
    rec = ma_record()
    doc = rec.model_dump(mode="json")
    doc["candidates"][0]["report"] = None
    assert any(
        "not executed but recorded as scored" in p
        for p in recompute(RunRecordV2.model_validate(doc))
    )


def test_a_report_for_another_spec_is_caught() -> None:
    rec = ma_record()
    doc = rec.model_dump(mode="json")
    bad = GateReport(
        candidate_id=rec.candidates[0].candidate_id,
        spec_sha256="0" * 64,
        episode_seed=0,
        built=True,
        worker_seconds=1.0,
        results=[GateResult(gate="OB-ROBOT", kind="obligation_t0", hard=True, passed=True)],
    )
    doc["candidates"][0]["report"] = bad.model_dump(mode="json")
    assert any("another candidate or spec" in p for p in recompute(RunRecordV2.model_validate(doc)))


# --- review hardening: the call log, final records, S* selection and the write-once race --------------
def _with_log(rec: RunRecordV2) -> RunRecordV2:
    """The record with a call log that matches its budget (all spend on the first row)."""
    n = rec.budget.model_calls
    assert n >= 1
    rows = [{"usd": rec.budget.usd}] + [{"usd": "0"} for _ in range(n - 1)]
    return edit(rec, calls=rows)


def test_the_call_log_is_checked_against_the_budget_both_ways() -> None:
    rec = _with_log(ma_record())
    assert recompute(rec) == []
    dropped = edit(rec, calls=rec.calls[:-1])
    assert any("rows, the budget counts" in p for p in recompute(dropped))
    underpriced = edit(rec, calls=[{"usd": "0"}] * len(rec.calls))
    assert any("the call log prices" in p for p in recompute(underpriced))
    overpriced = edit(rec, calls=[{"usd": "99"}, *rec.calls[1:]])
    assert any("the call log prices" in p for p in recompute(overpriced))


def test_a_final_record_must_be_complete() -> None:
    rec = ma_record()
    assert recompute(rec) == []  # an in-loop record has no replays yet
    problems = recompute(rec, final=True)
    assert any("no DVC" in p for p in problems) and any("DVC-heldout" in p for p in problems)
    assert any("no call log" in p for p in problems)
    done = _with_log(replayed(rec, (11, 22, 33, 44, 55, 66)))
    assert recompute(done, final=True) == []


def test_single_context_selections_recompute_from_their_records() -> None:
    """06 §3: S* and S*-struct pick by an accepted submit_final (or S*'s declared best), which the
    record stores; the selection recomputes and a forged pick is caught."""
    from scenelab.runs_v2.scheduler import RunResult
    from scenelab.runs_v2.single_agent import run_single_agent
    from tests.runs_v2.test_single_agent import Script, _ctx, workspace
    from tests.runs_v2.test_struct_roles import Context, _cell, _seeded

    ws = workspace()
    next(
        iter(ws.candidates.values())
    ).shared_root = True  # Track R's seeded root, as dev runs mark it
    single = run_single_agent(ws, _ctx(), Script(ws))
    as_run = RunResult(
        cell="S*",
        candidates=list(ws.candidates.values()),
        rejections=list(ws.rejected),
        selected=single.selected,
        selection_rule=single.selection_rule,
        binding_cap=ws.budget.binding,
        stop_reason=single.stop_reason,
        budget=ws.budget,
        rounds=0,
    )
    assert ws.final is not None
    star = record_of(
        as_run, run_id=uuid.uuid4(), track="R", task_id="t", final_id=ws.final.candidate_id
    )
    assert recompute(star) == []
    root = next(c.candidate_id for c in star.candidates if c.kind == "root")
    forged = recompute(edit(star, final_id=root, selected_id=root))
    assert any("not visible-valid" in p for p in forged)
    s, roles, _ = _cell("R", Context())
    result = s.run(seeded_root=_seeded())
    final = roles.accepted_final()
    assert final is not None
    struct = record_of(
        result, run_id=uuid.uuid4(), track="R", task_id="t", final_id=final.candidate_id
    )
    assert recompute(struct) == []
    seeded = next(c.candidate_id for c in struct.candidates if c.kind == "root")
    bad = recompute(edit(struct, final_id=seeded))
    assert any("not visible-valid" in p for p in bad)
    assert any("selection recomputes" in p for p in bad)


def test_a_second_write_never_replaces_the_first_and_leaves_nothing_behind(tmp_path: Path) -> None:
    rec = ma_record()
    path = tmp_path / "runs" / "r.json"
    write_record(path, rec)
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_record(path, edit(rec, task_id="other-task"))
    # A writer that passed the exists() check before the first one published still cannot replace it.
    import os

    stray = tmp_path / "runs" / "r.json.stray.tmp"
    stray.write_bytes(b"x")
    with pytest.raises(FileExistsError):
        os.link(stray, path)
    stray.unlink()
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["r.json"]


def test_the_stop_reason_binding_cap_and_first_ranking_recompute() -> None:
    rec = ma_record()
    assert recompute(rec) == []
    wrong_stop = edit(rec, stop_reason="cap: executions", binding_cap="usd")
    assert any("names another cap" in p for p in recompute(wrong_stop))
    early = edit(rec, stop_reason="cap: executions", binding_cap="executions")
    assert any("bound by executions after" in p for p in recompute(early))
    if rec.rankings:
        reordered = edit(rec, first_rank=[str(u) for u in reversed(rec.rankings[0])])
        if reordered.first_rank != rec.rankings[0]:
            assert any("first ranking" in p for p in recompute(reordered))
    assert any(
        "does not cap" in p for p in recompute(edit(rec, cell="S*", binding_cap="model_calls"))
    )


def committed_v2_record_paths(root: Path) -> list[Path]:
    """Every committed RunRecordV2 file under ``root``: the ``run_record.json`` files that declare schema 2.0.

    Stage 3.1 evidence reuses the file name for other records (the S-JACKAL envelope's run record,
    ``stage31-jackal-env-r1``), which are not RunRecordV2 and are checked by their own tests.
    """
    return [
        path
        for path in sorted(root.rglob("run_record.json"))
        if json.loads(path.read_bytes()).get("schema_version") == "2.0"
    ]
