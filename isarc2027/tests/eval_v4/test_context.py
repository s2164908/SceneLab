import dataclasses
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from eval_v4.context import SLOTS, ContextSlotMissing, EvalContext, Evaluate, build_context
from eval_v4.devset import DevsetEntry, ExecutionInfo, entries_of, load_records
from eval_v4.evidence import EvidenceError, MalformedEvidence, MissingEvidence, read_evidence
from eval_v4.output import add_check

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "evidence_min"


def execution(index, directory, candidate="c0"):
    return ExecutionInfo(index, candidate, str(directory), "hazard", 1, {})


def entry(role, directory, *, index=0, gen0_dir=None, gen0_index=0):
    gen0 = execution(gen0_index, gen0_dir or directory)
    return DevsetEntry(
        experiment="stage31", run_id="r-1", task_id="fx-c1", capability=1, task_kind="C", seed=11, role=role,
        index=index, execution=execution(index, directory), gen0=gen0, same_execution=index == gen0_index,
        record_path=Path("r-1.json"))


@pytest.fixture
def other_gen0(tmp_path):
    """A second evidence directory with its own job, standing for a different gen0 execution."""
    dest = tmp_path / "gen0"
    shutil.copytree(FIXTURE, dest)
    job = json.loads((dest / "job.json").read_text())
    job["candidate_id"] = "cand-gen0"
    job["seed"] = 99
    (dest / "job.json").write_text(json.dumps(job))
    return dest


def test_gen0_context():
    ctx = build_context(entry("gen0", FIXTURE))
    assert (ctx.run_id, ctx.task_id, ctx.capability, ctx.task_kind, ctx.seed, ctx.experiment) == (
        "r-1", "fx-c1", 1, "C", 11, "stage31")
    assert (ctx.role, ctx.execution_index, ctx.gen0_execution_index) == ("gen0", 0, 0)
    assert ctx.gen0_is_this_execution and ctx.gen0_job is ctx.evidence.job
    assert ctx.gen0_evidence is ctx.evidence
    assert ctx.gen0_job_sha256 == ctx.evidence.sha256["job.json"]
    assert [getattr(ctx, s) for s in SLOTS] == [None] * 9


def test_selected_equal_to_gen0_shares_the_evidence():
    ctx = build_context(entry("selected", FIXTURE))
    assert ctx.role == "selected" and ctx.gen0_is_this_execution and ctx.gen0_evidence is ctx.evidence


def test_selected_different_from_gen0_carries_the_gen0_job(other_gen0):
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0, gen0_index=0))
    assert not ctx.gen0_is_this_execution and ctx.execution_index == 1 and ctx.gen0_execution_index == 0
    assert ctx.gen0_job.candidate_id == "cand-gen0" and ctx.gen0_job.seed == 99
    assert ctx.evidence.job.seed == 1547519201 and ctx.gen0_evidence_dir == other_gen0
    assert "gen0_evidence" not in ctx.__dict__  # not parsed yet
    full = ctx.gen0_evidence  # parsed on first use, then kept
    assert full.job.seed == 99 and ctx.gen0_evidence is full and full is not ctx.evidence


def test_gen0_evidence_can_be_passed_in(other_gen0):
    gen0 = read_evidence(other_gen0)
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0), gen0_evidence=gen0)
    assert ctx.gen0_evidence is gen0 and ctx.gen0_job is gen0.job and ctx.gen0_job_sha256 == gen0.sha256["job.json"]


def test_gen0_job_is_readable_when_gen0_evidence_is_not(other_gen0):
    (other_gen0 / "build_manifest.json").write_text("{}")
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0))
    assert ctx.gen0_job.seed == 99
    with pytest.raises(MalformedEvidence):
        ctx.gen0_evidence


def test_evidence_can_be_passed_in():
    parsed = read_evidence(FIXTURE)
    assert build_context(entry("gen0", FIXTURE), evidence=parsed).evidence is parsed


def test_unreadable_evidence_raises_the_evidence_error(tmp_path):
    with pytest.raises(MissingEvidence):
        build_context(entry("gen0", tmp_path / "nowhere"))
    with pytest.raises(EvidenceError):
        build_context(entry("selected", FIXTURE, index=1, gen0_dir=tmp_path / "nowhere"))


def test_slots_are_stored_and_required():
    ctx = build_context(entry("gen0", FIXTURE), thresholds={"a": 1}, safety_params={"b": 2}, constraint_sheet={"c": 3},
                        robot_card={"d": 4}, defaults={"e": 5}, execution_defaults={"f": 6}, safety_defaults={"g": 7},
                        pair_notes={"h": 8}, template_defaults={"i": 9})
    assert [ctx.require(s) for s in SLOTS] == [{"a": 1}, {"b": 2}, {"c": 3}, {"d": 4}, {"e": 5}, {"f": 6}, {"g": 7},
                                               {"h": 8}, {"i": 9}]
    bare = build_context(entry("gen0", FIXTURE))
    with pytest.raises(ContextSlotMissing, match="thresholds"):
        bare.require("thresholds")
    with pytest.raises(ValueError):
        bare.require("evidence")


def test_context_is_immutable():
    ctx = build_context(entry("gen0", FIXTURE))
    with pytest.raises(dataclasses.FrozenInstanceError):
        ctx.role = "selected"
    changed = dataclasses.replace(ctx, thresholds={"x": 1})
    assert changed.thresholds == {"x": 1} and ctx.thresholds is None


@pytest.mark.parametrize("field, value", [("experiment", "pilot"), ("role", "other"), ("execution_index", -1),
                                          ("execution_index", True), ("gen0_execution_index", "0")])
def test_invalid_meta_is_refused(field, value):
    ctx = build_context(entry("gen0", FIXTURE))
    with pytest.raises(ValueError):
        dataclasses.replace(ctx, **{field: value})


def test_new_result_carries_the_execution_and_hashes():
    ctx = build_context(entry("selected", FIXTURE))
    result = ctx.new_result({"thresholds": "ab" * 32})
    assert result["schema"] == "eval_v4/run/v1" and result["run_id"] == "r-1" and result["experiment"] == "stage31"
    assert result["execution"] == {"index": 0, "role": "selected", "evidence_dir": str(FIXTURE),
                                   "evidence_sha256": dict(ctx.evidence.sha256)}  # gen0 is this execution: no gen0/ keys
    assert result["inputs_sha256"] == {"thresholds": "ab" * 32}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


EPISODE_FILES = ("telemetry/actors.csv", "telemetry/rotations.csv", "contacts.jsonl", "preroll_contacts.jsonl",
                 "safety_events.jsonl")


def test_hashes_of_files_read_after_the_build_reach_the_written_result(other_gen0, tmp_path):
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0))
    result = ctx.new_result({"thresholds": "ab" * 32})
    before = ctx.evidence_sha256()
    assert set(before) == set(ctx.evidence.sha256) | {"gen0/job.json"}
    assert before["gen0/job.json"] == ctx.gen0_job_sha256 == _digest(other_gen0 / "job.json")
    assert result["execution"]["evidence_sha256"] == before

    # everything below is read after the context and the result were built
    ctx.evidence.sub_episode("control")
    gen0 = ctx.gen0_evidence
    gen0.sub_episode("control")
    after = ctx.evidence_sha256()
    for name in EPISODE_FILES:
        assert after[f"control/{name}"] == _digest(FIXTURE / "control" / name)
        assert after[f"gen0/{name}"] == _digest(other_gen0 / name)
        assert after[f"gen0/control/{name}"] == _digest(other_gen0 / "control" / name)
    assert after["gen0/build_manifest.json"] == _digest(other_gen0 / "build_manifest.json")
    assert after["job.json"] == _digest(FIXTURE / "job.json") and after["gen0/job.json"] == _digest(other_gen0 / "job.json")
    assert set(before) < set(after)
    assert result["execution"]["evidence_sha256"] == before  # the document built earlier is stale until finalised

    path = ctx.write_result(result, tmp_path / "out")
    written = json.loads(path.read_text())
    assert written["execution"]["evidence_sha256"] == after
    assert path.name == "r-1__selected__1.json"
    with pytest.raises(FileExistsError):
        ctx.write_result(ctx.new_result(), tmp_path / "out")


def test_hashes_of_the_scored_execution_only_when_gen0_is_the_same(tmp_path):
    ctx = build_context(entry("gen0", FIXTURE))
    ctx.evidence.sub_episode("control")
    hashes = ctx.evidence_sha256()
    assert not [k for k in hashes if k.startswith("gen0/")]
    assert hashes == ctx.evidence.sha256_read() and f"control/{EPISODE_FILES[0]}" in hashes
    assert ctx.finalize_result(ctx.new_result())["execution"]["evidence_sha256"] == hashes


def test_files_read_before_a_failure_are_still_recorded(other_gen0):
    (other_gen0 / "contacts.jsonl").write_text("{not json}\n")
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0))
    with pytest.raises(MalformedEvidence):
        ctx.gen0_evidence
    hashes = ctx.evidence_sha256()
    for name in ("job.json", "build_manifest.json", "telemetry/actors.csv", "contacts.jsonl"):
        assert hashes[f"gen0/{name}"] == _digest(other_gen0 / name)
    assert "gen0/safety_events.jsonl" not in hashes  # the read stopped at contacts.jsonl


def test_a_result_of_another_execution_is_not_finalised():
    ctx = build_context(entry("gen0", FIXTURE))
    other = build_context(entry("selected", FIXTURE)).new_result()
    with pytest.raises(ValueError, match="does not belong"):
        ctx.finalize_result(other)


def test_passed_in_gen0_evidence_is_hashed_too(other_gen0):
    gen0 = read_evidence(other_gen0)
    ctx = build_context(entry("selected", FIXTURE, index=1, gen0_dir=other_gen0), gen0_evidence=gen0)
    gen0.sub_episode("control")
    hashes = ctx.evidence_sha256()
    assert hashes["gen0/contacts.jsonl"] == _digest(other_gen0 / "contacts.jsonl")
    assert hashes["gen0/control/contacts.jsonl"] == _digest(other_gen0 / "control" / "contacts.jsonl")


def test_a_layer_following_the_convention():
    def evaluate(ctx: EvalContext, result: dict) -> None:
        limit = ctx.require("thresholds")["max_seed_digits"]
        digits = len(str(ctx.evidence.job.seed))
        add_check(result, "scene", check_id="W2-TEST", subject="job.seed", value=digits, threshold=limit, unit=None,
                  passed=digits <= limit, source="test")

    layer: Evaluate = evaluate
    ctx = build_context(entry("gen0", FIXTURE), thresholds={"max_seed_digits": 5})
    result = ctx.new_result()
    layer(ctx, result)
    assert result["scene"]["checks"][0]["passed"] is False
    assert result["failed_checks"] == [{"check_id": "W2-TEST", "layer": "scene", "value": 10, "threshold": 5}]
    with pytest.raises(ContextSlotMissing):
        layer(build_context(entry("gen0", FIXTURE)), ctx.new_result())


def test_real_context_for_a_record_whose_selected_candidate_is_not_gen0():
    chosen = None
    for record in load_records():
        if record.selected_index not in (None, record.gen0_index):
            wanted = [e for e in entries_of(record) if e.role == "selected"]
            if wanted and all(Path(e.execution.evidence_dir).is_dir() for e in entries_of(record)):
                chosen = wanted[0]
                break
    if chosen is None:
        pytest.skip("evidence not mounted")
    ctx = build_context(chosen)
    assert ctx.role == "selected" and not ctx.gen0_is_this_execution
    assert ctx.gen0_job.candidate_id != ctx.evidence.job.candidate_id
    assert ctx.gen0_job.task_id == ctx.evidence.job.task_id
    assert ctx.gen0_evidence.job.candidate_id == ctx.gen0_job.candidate_id
    assert ctx.new_result()["execution"]["evidence_dir"] == chosen.execution.evidence_dir


def _thresholds_files(tmp_path):
    from threshold_fixtures import write_synthetic

    from eval_v4.sensitivity import derive_thresholds
    base = write_synthetic(tmp_path / "reg")
    derived, _ = derive_thresholds(base, "checks.W2-PEN.threshold.depth_max_m", 0.01, tmp_path / "derived")
    return base, derived


def _run(ctx, data, out_dir):
    return ctx.write_result(ctx.new_result({"thresholds": data["_sha256"]}), out_dir)


def test_primary_and_registered_sensitivity_runs_write_identical_bytes(tmp_path):
    """WP2-sensitivity-v1 4.4: the registered file through the sensitivity path gives the primary bytes."""
    from eval_v4.thresholds import load_thresholds
    base, _ = _thresholds_files(tmp_path)
    primary = load_thresholds(base)
    through = load_thresholds(base, sensitivity=True, base_path=base, expected_base_sha256=None)
    a = _run(build_context(entry("selected", FIXTURE), thresholds=primary), primary, tmp_path / "a")
    b = _run(build_context(entry("selected", FIXTURE), thresholds=through), through, tmp_path / "b")
    assert a.name == b.name and a.read_bytes() == b.read_bytes()
    assert "inputs_sensitivity" not in json.loads(a.read_text())


def test_a_derived_file_run_carries_inputs_sensitivity(tmp_path):
    from eval_v4.thresholds import load_thresholds
    base, derived = _thresholds_files(tmp_path)
    data = load_thresholds(derived, sensitivity=True, base_path=base, expected_base_sha256=None)
    written = json.loads(_run(build_context(entry("selected", FIXTURE), thresholds=data), data, tmp_path / "d").read_text())
    assert written["inputs_sensitivity"] == data["sensitivity_of"] == {
        "base_sha256": load_thresholds(base)["_sha256"], "check": "W2-PEN",
        "key": "checks.W2-PEN.threshold.depth_max_m", "value": 0.01}
    assert written["inputs_sha256"] == {"thresholds": data["_sha256"]}
    primary = json.loads(_run(build_context(entry("selected", FIXTURE), thresholds=load_thresholds(base)),
                              load_thresholds(base), tmp_path / "p").read_text())
    written.pop("inputs_sensitivity")
    written["inputs_sha256"] = primary["inputs_sha256"]
    assert written == primary  # nothing else differs
