"""replay_v3 --mev: one execution of the Stage 3.1 memory evaluation (video/replay_mev.py).

The lookup, the stored verdict and the CLI's refusals are pure Python (a synthetic comparison
document) and run in the video venv. The tests that build the job from the real evidence use
rc3's helpers (``scenelab``) and the MEV run's files under /data, so they skip without them and run
under ``uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python -m pytest``.
"""

import copy
import json
import subprocess
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from video import preflight, replay_mev, replay_v3
from video.replay_common import Refused
from video.replay_v3 import EXIT_REFUSED, diff_keys, load_stored_job, main

CLONE = Path(__file__).resolve().parents[2]

# The four executions the controller looked at (task, arm, round, job seed).
EXECUTIONS = [
    ("s31-m2-1", "memory_off", 2, 685805681),
    ("s31-m2-1", "memory_on", 3, 2028604391),
    ("s31-m7-2", "memory_off", 1, None),
    ("s31-m7-2", "memory_on", 3, None),
]


def predicates(**changes):
    return {"alpha": True, "beta": True, **changes}


def synthetic():
    """A two-arm comparison of one task: off passes in round 2, on fails in round 1."""

    def execution(arm, n, cand, preds, outcome, seed):
        return {
            "candidate_id": cand,
            "evidence_dir": f"/data/x/runs/mev/tasks/s31-t-1/seed-11/evidence/{arm}/round-{n}",
            "outcome_code": outcome,
            "predicates": preds,
            "safety_violation": None,
            "seed": seed,
        }

    return {
        "schema_version": "stage31-memory-comparison/v1",
        "comparison": {"pairs": [{"task_id": "s31-t-1", "discordant": "off_only"}]},
        "tasks": [
            {
                "task_id": "s31-t-1",
                "seed": 11,
                "baseline": {"candidate_id": "cand-base", "evidence_dir": "/data/x/baseline"},
                "arms": {
                    "memory_off": {
                        "candidate_ids": ["cand-a1", "cand-a2"],
                        "executions": [
                            execution("memory_off", 1, "cand-a1", predicates(beta=False), None, 1),
                            execution("memory_off", 2, "cand-a2", predicates(), "PLACED", 2),
                        ],
                    },
                    "memory_on": {
                        "candidate_ids": ["cand-b1"],
                        "executions": [
                            execution("memory_on", 1, "cand-b1", predicates(alpha=False), None, 3)
                        ],
                    },
                },
            }
        ],
    }


# --- lookup ----------------------------------------------------------------------------------


def test_find_execution_by_task_arm_and_round():
    found = replay_mev.find_execution(synthetic(), "s31-t-1", "memory_off", 2)
    assert found.execution["candidate_id"] == "cand-a2"
    assert found.parent_id == "cand-a1"  # evolved from the round before
    assert found.task_seed == 11 and found.discordant == "off_only"
    assert found.run_id == "mev-s31-t-1-memory_off-round-2"
    first = replay_mev.find_execution(synthetic(), "s31-t-1", "memory_off", 1)
    assert first.parent_id == "cand-base"  # round 1 evolves the baseline
    on = replay_mev.find_execution(synthetic(), "s31-t-1", "memory_on", 1)
    assert on.execution["candidate_id"] == "cand-b1"


@pytest.mark.parametrize(
    "task, arm, round_",
    [
        ("s31-nope", "memory_off", 1),  # unknown task
        ("s31-t-1", "memory_on", 2),  # the arm stopped after round 1
        ("s31-t-1", "memory_off", 3),
        ("s31-t-1", "memory_off", 0),
        ("s31-t-1", "memory_other", 1),  # unknown arm
    ],
)
def test_find_execution_refuses_what_is_not_in_the_run(task, arm, round_):
    with pytest.raises(Refused):
        replay_mev.find_execution(synthetic(), task, arm, round_)


def test_find_execution_refuses_an_execution_that_contradicts_its_place():
    wrong_candidate = synthetic()
    wrong_candidate["tasks"][0]["arms"]["memory_off"]["candidate_ids"][1] = "cand-other"
    with pytest.raises(Refused, match="candidate_ids"):
        replay_mev.find_execution(wrong_candidate, "s31-t-1", "memory_off", 2)
    wrong_path = synthetic()
    row = wrong_path["tasks"][0]["arms"]["memory_off"]["executions"][1]
    row["evidence_dir"] = row["evidence_dir"].replace("memory_off", "memory_on")
    with pytest.raises(Refused, match="evidence_dir"):
        replay_mev.find_execution(wrong_path, "s31-t-1", "memory_off", 2)
    duplicated = synthetic()
    rows = duplicated["tasks"][0]["arms"]["memory_off"]["executions"]
    rows.append(copy.deepcopy(rows[1]))
    with pytest.raises(Refused, match="unique"):
        replay_mev.find_execution(duplicated, "s31-t-1", "memory_off", 2)
    no_baseline = synthetic()
    del no_baseline["tasks"][0]["baseline"]
    with pytest.raises(Refused, match="baseline"):
        replay_mev.find_execution(no_baseline, "s31-t-1", "memory_off", 1)


def test_read_comparison_reads_the_ref_and_says_which_blob(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "data" / "stage31").mkdir(parents=True)
    path = tmp_path / replay_mev.MEV_PATH
    path.write_text(json.dumps(synthetic()), encoding="utf-8")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    document, info = replay_mev.read_comparison(tmp_path, ref="main")
    assert document == synthetic()
    commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "main"], capture_output=True, text=True
    ).stdout.strip()
    blob = subprocess.run(
        ["git", "-C", str(tmp_path), "hash-object", str(path)], capture_output=True, text=True
    ).stdout.strip()
    assert info["commit"] == commit and info["blob_sha"] == blob and info["ref"] == "main"
    assert info["path"] == replay_mev.MEV_PATH and len(info["sha256"]) == 64
    with pytest.raises(Refused):
        replay_mev.read_comparison(tmp_path, ref="no-such-ref")
    with pytest.raises(Refused):
        replay_mev.read_comparison(tmp_path, ref="main", path="data/nope.json")


# --- the stored verdict ----------------------------------------------------------------------


def row(**changes):
    return {
        "predicates": predicates(),
        "outcome_code": "PLACED",
        "safety_violation": None,
        **changes,
    }


def test_stored_verification_comes_from_the_stored_fields():
    stored = replay_mev.stored_verification(row())
    assert stored == {
        "predicates": {"alpha": True, "beta": True},
        "outcome_code": "PLACED",
        "safety_violation": None,
    }
    verdict = replay_mev.mev_verdict(stored)
    assert verdict["passed"] is True
    assert set(verdict) == {"passed", "predicates", "outcome_code", "safety_violation"}


def test_any_false_predicate_is_failed():
    stored = replay_mev.stored_verification(row(predicates=predicates(beta=False)))
    assert replay_mev.mev_verdict(stored)["passed"] is False


def test_control_fields_count_when_the_execution_stores_them():
    stored = replay_mev.stored_verification(
        row(control_passed=True, control_outcome_code="CONTROL_OK", compile_fidelity=True)
    )
    verdict = replay_mev.mev_verdict(stored)
    assert verdict["control_passed"] is True
    assert verdict["control_outcome_code"] == "CONTROL_OK" and verdict["compile_fidelity"] is True
    assert "error_present" not in verdict
    with_error = replay_mev.stored_verification(row(error="boom"))
    assert replay_mev.mev_verdict(with_error)["error_present"] is True


@pytest.mark.parametrize(
    "bad",
    [
        row(predicates=None),
        row(predicates={}),
        row(predicates=[("alpha", True)]),
        row(predicates={"alpha": True, "beta": None}),
        row(predicates={"alpha": True, "beta": "true"}),
        row(predicates={"alpha": True, "beta": 1}),
        {k: v for k, v in row().items() if k != "predicates"},
        {k: v for k, v in row().items() if k != "outcome_code"},
        {k: v for k, v in row().items() if k != "safety_violation"},
        row(outcome_code=3),
        row(safety_violation=False),
    ],
)
def test_stored_verification_fails_closed(bad):
    with pytest.raises(Refused):
        replay_mev.stored_verification(bad)


def test_mev_verdicts_match_compares_the_stored_fields_only():
    stored = replay_mev.stored_verification(row())
    replayed = {**copy.deepcopy(stored), "compile_fidelity": True, "control_passed": True}
    replayed["metrics"] = {"x": 1.0}
    assert replay_mev.mev_verdicts_match(stored, replayed)  # extra replayed fields are not stored
    flipped = copy.deepcopy(replayed)
    flipped["predicates"]["beta"] = False
    assert not replay_mev.mev_verdicts_match(stored, flipped)
    other_outcome = {**copy.deepcopy(replayed), "outcome_code": "DROPPED"}
    assert not replay_mev.mev_verdicts_match(stored, other_outcome)
    unsafe = {**copy.deepcopy(replayed), "safety_violation": "water_entry"}
    assert not replay_mev.mev_verdicts_match(stored, unsafe)
    fewer = copy.deepcopy(replayed)
    del fewer["predicates"]["beta"]
    assert not replay_mev.mev_verdicts_match(stored, fewer)
    more = copy.deepcopy(replayed)
    more["predicates"]["gamma"] = True
    assert not replay_mev.mev_verdicts_match(stored, more)


def test_a_stored_safety_violation_means_failed_even_with_every_predicate_true():
    """R-V40: ``passed`` is the record path's definition too: no safety violation."""
    stored = replay_mev.stored_verification(row(safety_violation="water_entry"))
    assert replay_mev.mev_verdict(stored)["passed"] is False
    clean = replay_mev.stored_verification(row())
    assert replay_mev.mev_verdict(clean)["passed"] is True
    replayed = {**clean, "safety_violation": "water_entry"}
    assert replay_mev.mev_verdict(replayed, frozenset({"passed"}))["passed"] is False


def test_the_replay_must_be_clean_where_the_stored_side_stores_nothing():
    """R-V40: when the stored side lacks compile_fidelity / control_passed / error, a replay with
    the same predicates still is not a match if compile_fidelity is not True, control_passed is
    False, or an error was raised."""
    stored = replay_mev.stored_verification(row())
    clean = {**copy.deepcopy(stored), "compile_fidelity": True, "control_passed": None}
    assert replay_mev.mev_verdicts_match(stored, clean)
    assert replay_mev.mev_verdicts_match(stored, {**clean, "control_passed": True})
    assert not replay_mev.mev_verdicts_match(stored, {**clean, "compile_fidelity": False})
    no_fidelity = {k: v for k, v in clean.items() if k != "compile_fidelity"}
    assert not replay_mev.mev_verdicts_match(stored, no_fidelity)
    assert not replay_mev.mev_verdicts_match(stored, {**clean, "control_passed": False})
    assert not replay_mev.mev_verdicts_match(stored, {**clean, "error": "boom"})
    assert not replay_mev.mev_verdicts_match(stored, {**clean, "error": ""})


def test_a_stored_field_is_compared_not_required_clean():
    """The hardening applies only to what the stored side lacks: a stored control_passed (or
    compile_fidelity, error) is compared as before."""
    stored = replay_mev.stored_verification(row(control_passed=False, compile_fidelity=True))
    same = {**copy.deepcopy(stored)}
    assert replay_mev.mev_verdicts_match(stored, same)  # stored False, replayed False: equal
    stored_err = replay_mev.stored_verification(row(error="boom", compile_fidelity=True))
    assert replay_mev.mev_verdicts_match(stored_err, {**stored_err, "error": "boom"})
    assert not replay_mev.mev_verdicts_match(stored_err, {**stored_err, "error": None})


def test_mev_verdicts_match_compares_control_fields_when_stored():
    stored = replay_mev.stored_verification(row(control_passed=True, compile_fidelity=True))
    same = {**copy.deepcopy(stored)}
    assert replay_mev.mev_verdicts_match(stored, same)
    assert not replay_mev.mev_verdicts_match(stored, {**same, "control_passed": False})
    assert not replay_mev.mev_verdicts_match(stored, {**same, "compile_fidelity": False})
    assert not replay_mev.mev_verdicts_match(stored, {**same, "control_passed": None})


def test_the_record_view_has_what_replay_v3_reads():
    found = replay_mev.find_execution(synthetic(), "s31-t-1", "memory_off", 2)
    record = replay_mev.build_record(found, goal_sha256="g" * 64)
    assert record["run_id"] == "mev-s31-t-1-memory_off-round-2"
    assert record["task_kind"] == "MEV" and record["task_id"] == "s31-t-1"
    assert record["goal_sha256"] == "g" * 64
    (execution,) = record["executions"]
    assert execution["seed"] == 2 and execution["purpose"] == "hazard"
    assert execution["evidence_dir"] == found.execution["evidence_dir"]
    assert execution["verification"] == replay_mev.stored_verification(found.execution)
    (candidate,) = record["candidates"]
    assert candidate["candidate_id"] == "cand-a2" and candidate["parent_id"] == "cand-a1"
    assert candidate["round"] == 2
    assert set(record["unrecorded"]) == {"capability", "candidate_scene_sha256"}
    assert replay_v3.TASK_SET_FILES["MEV"] == "benchmarks/stage31/MEV.json"


# --- the CLI: arguments and refusals (video venv) --------------------------------------------


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "video"
    (r / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


@pytest.fixture
def forbid_worker(monkeypatch):
    def forbidden(*_a, **_k):
        raise AssertionError("the CLI must refuse before touching the worker")

    monkeypatch.setattr(replay_v3, "_worker_lock", forbidden)
    monkeypatch.setattr(replay_v3, "_run_suite", forbidden)
    monkeypatch.setattr(replay_v3, "_running_s31_units", forbidden)


@pytest.fixture
def fake_comparison(monkeypatch):
    document = synthetic()
    info = {"ref": "origin/main", "commit": "c" * 40, "path": replay_mev.MEV_PATH,
            "blob_sha": "b" * 40, "sha256": "s" * 64}  # fmt: skip
    monkeypatch.setattr(replay_mev, "read_comparison", lambda *_a, **_k: (document, info))
    return document


def mev_cli(out, *extra, task="s31-t-1", arm="memory_off", round_=2, seed=2):
    return main(
        ["--mev", task, "--arm", arm, "--round", str(round_), "--seed", str(seed), "--out", str(out), *extra]
    )


def test_mev_and_record_are_mutually_exclusive(root, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--mev", "s31-t-1", "--record", "r.json", "--seed", "1", "--out", str(root / "raw" / "x")])
    assert exc.value.code == 2 and "not allowed with" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["--seed", "1"],  # neither input
        ["--mev", "t", "--seed", "1"],  # no arm, no round
        ["--mev", "t", "--arm", "memory_off", "--seed", "1"],  # no round
        ["--mev", "t", "--round", "1", "--seed", "1"],  # no arm
        ["--mev", "t", "--arm", "memory_off", "--round", "1", "--execution", "0", "--seed", "1"],
        ["--mev", "t", "--arm", "other", "--round", "1", "--seed", "1"],
        ["--record", "r.json", "--seed", "1"],  # no --execution
        ["--record", "r.json", "--execution", "0", "--arm", "memory_on", "--seed", "1"],
        ["--record", "r.json", "--execution", "0", "--round", "1", "--seed", "1"],
    ],
)
def test_input_options_are_refused_when_they_do_not_belong_together(root, argv):
    with pytest.raises(SystemExit) as exc:
        main([*argv, "--out", str(root / "raw" / "x")])
    assert exc.value.code == 2


def test_cli_refuses_an_execution_that_is_not_in_the_run(root, forbid_worker, fake_comparison, capsys):
    out = root / "raw" / "mev" / "x"
    for kwargs in ({"task": "s31-nope"}, {"round_": 3}, {"arm": "memory_on", "round_": 2}):
        assert mev_cli(out, "--dry-run", **kwargs) == EXIT_REFUSED
        assert "refused" in capsys.readouterr().err
    assert not out.exists()


def test_cli_refuses_an_unreadable_comparison(root, forbid_worker, monkeypatch, capsys):
    def unreadable(*_a, **_k):
        raise Refused("cannot read data/stage31/mev_comparison.json at origin/main: nope")

    monkeypatch.setattr(replay_mev, "read_comparison", unreadable)
    assert mev_cli(root / "raw" / "mev" / "x", "--dry-run") == EXIT_REFUSED
    assert "cannot read" in capsys.readouterr().err


def test_cli_refuses_a_wrong_seed(root, forbid_worker, fake_comparison, capsys):
    assert mev_cli(root / "raw" / "mev" / "x", "--dry-run", seed=99) == EXIT_REFUSED
    assert "job seed" in capsys.readouterr().err


@pytest.mark.parametrize(
    "change, word",
    [
        ({"predicates": {"build_and_episode": False}}, "suite-failure"),
        ({"predicates": {}}, "no predicates"),
        ({"predicates": {"alpha": None, "beta": True}}, "not true/false"),
        ({"outcome_code": 7}, "outcome_code"),
    ],
)
def test_cli_refuses_a_stored_execution_it_cannot_derive_a_verdict_from(
    root, forbid_worker, fake_comparison, capsys, change, word
):
    fake_comparison["tasks"][0]["arms"]["memory_off"]["executions"][1].update(change)
    assert mev_cli(root / "raw" / "mev" / "x", "--dry-run") == EXIT_REFUSED
    assert word in capsys.readouterr().err


def test_cli_refuses_output_outside_raw(root, forbid_worker, fake_comparison, tmp_path, capsys):
    assert mev_cli(tmp_path / "elsewhere", "--dry-run") == EXIT_REFUSED
    assert "refused" in capsys.readouterr().err


# --- the real MEV executions (rc3 env, MEV run files under /data) ------------------------------


def real_found(task, arm, round_):
    pytest.importorskip("scenelab")
    try:
        document, info = replay_mev.read_comparison(CLONE)
    except Refused as exc:
        pytest.skip(f"mev_comparison.json at origin/main is not readable here: {exc}")
    found = replay_mev.find_execution(document, task, arm, round_)
    if not (found.evidence_dir / "job.json").is_file():
        pytest.skip(f"the MEV run's evidence {found.evidence_dir} is not on this machine")
    return found, info


def require_mev_task_set():
    pytest.importorskip("scenelab")
    from scenelab.paths import repo_root

    if not (repo_root() / "benchmarks" / "stage31" / "MEV.json").is_file() or (
        repo_root() / "benchmarks" / "isarc27" / "site.json"
    ).is_file():
        pytest.skip("the MEV run is replayed in the rc3 worktree (the site one has another template)")


@pytest.mark.parametrize("task, arm, round_, seed", EXECUTIONS)
def test_the_replay_job_is_the_stored_job_but_for_frames_and_output(
    task, arm, round_, seed, root, tmp_path
):
    found, _ = real_found(task, arm, round_)
    record = replay_mev.build_record(found, goal_sha256=replay_mev.baseline_goal_sha256(found))
    stored = load_stored_job(record, 0)
    job = replay_v3.build_replay_job(
        record,
        0,
        record["executions"][0]["seed"],
        tmp_path / "frames",
        evidence_dir=root / "raw" / "mev" / "ev",
        stored=stored,
    )
    assert diff_keys(stored, job) == ["demo_frames", "summary_path"]
    assert job["summary_path"] == str(root / "raw" / "mev" / "ev" / "summary.json")
    assert {k: v for k, v in job.items() if k not in ("demo_frames", "summary_path")} == {
        k: v for k, v in stored.items() if k not in ("demo_frames", "summary_path")
    }
    replay_mev.check_job(found, stored)


def test_the_job_of_another_execution_or_seed_is_refused(root, tmp_path):
    found, _ = real_found("s31-m2-1", "memory_off", 2)
    record = replay_mev.build_record(found, goal_sha256=replay_mev.baseline_goal_sha256(found))
    stored = load_stored_job(record, 0)
    kw = {"evidence_dir": root / "raw" / "mev" / "ev", "stored": stored}
    with pytest.raises(ValueError, match="seed"):
        replay_v3.build_replay_job(record, 0, 1, tmp_path / "f", **kw)
    wrong_goal = copy.deepcopy(record)
    wrong_goal["goal_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="goal_sha256"):
        replay_v3.build_replay_job(wrong_goal, 0, stored["seed"], tmp_path / "f", **kw)
    wrong_candidate = copy.deepcopy(record)
    wrong_candidate["executions"][0]["candidate_id"] = "cand-0000"
    with pytest.raises(ValueError, match="candidate_id"):
        replay_v3.build_replay_job(wrong_candidate, 0, stored["seed"], tmp_path / "f", **kw)
    # the MEV run's own rules: the parent the candidate was evolved from, the derived seed
    other_parent = replay_mev.MevExecution(**{**found.__dict__, "parent_id": "cand-other"})
    with pytest.raises(ValueError, match="candidate_id"):
        replay_mev.check_job(other_parent, stored)
    other_round = replay_mev.MevExecution(**{**found.__dict__, "round": 1})
    with pytest.raises(ValueError, match="seed"):
        replay_mev.check_job(other_round, stored)


def test_the_task_set_is_the_mev_run_with_its_hashes_checked(root):
    require_mev_task_set()
    found, _ = real_found("s31-m2-1", "memory_off", 2)
    record = replay_mev.build_record(found, goal_sha256=replay_mev.baseline_goal_sha256(found))
    stored = load_stored_job(record, 0)
    task = replay_v3.restore_task(record, stored, None)  # raises on any hash disagreement
    assert task.task_id == "s31-m2-1" and task.prompt_sha256 == stored["prompt_sha256"]
    assert task.truth_sha256 == stored["truth_sha256"] and task.task_kind == "MEV"
    bad = {**stored, "truth_sha256": "0" * 64}
    with pytest.raises(ValueError, match="truth_sha256"):
        replay_v3.restore_task(record, bad, None)


@pytest.mark.parametrize("task, arm, round_, seed", EXECUTIONS)
def test_cli_dry_run_prints_the_job_and_the_stored_verdict(
    task, arm, round_, seed, root, forbid_worker, capsys
):
    require_mev_task_set()
    found, info = real_found(task, arm, round_)
    out = root / "raw" / "mev_probe" / f"{task}-{arm}-{round_}"
    job_seed = found.execution["seed"]
    assert mev_cli(out, "--dry-run", task=task, arm=arm, round_=round_, seed=job_seed) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["diff_keys"] == ["demo_frames", "summary_path"]
    assert printed["checks"]["failures"] == []
    assert printed["job"]["demo_frames"]["width"] == 1280
    stored = replay_mev.stored_verification(found.execution)
    assert printed["stored_verdict"] == replay_mev.mev_verdict(stored)
    assert printed["source"]["kind"] == "mev"
    assert (printed["source"]["task_id"], printed["source"]["arm"], printed["source"]["round"]) == (
        task, arm, round_,
    )  # fmt: skip
    assert printed["source"]["mev_comparison"]["blob_sha"] == info["blob_sha"]
    assert not out.exists()  # a dry run creates nothing


# --- a (faked) run: the provenance and the comparison -----------------------------------------


LAST_SUITE: dict = {}  # what the faked suite was called with (timeout, --job-timeout-s)


def _fake_run(monkeypatch, root, tmp_path, replayed, extra=()):
    """Run main on s31-m2-1 memory_off round 2 with a fake worker; ``replayed(stored)`` is the verdict."""
    require_mev_task_set()
    found, _ = real_found("s31-m2-1", "memory_off", 2)
    now = datetime.now().astimezone()
    calendar = tmp_path / "worker-calendar.md"
    stamp = lambda m: m.strftime("%Y-%m-%dT%H:%M%z")[:-2] + ":" + m.strftime("%z")[-2:]  # noqa: E731
    calendar.write_text(
        "| start | end | task | lane |\n|---|---|---|---|\n"
        f"| {stamp(now - timedelta(hours=1))} | {stamp(now + timedelta(hours=3))} | counted run | video |\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(replay_v3, "CALENDAR_PATH", str(calendar))
    real_settings = replay_v3.suite_settings
    monkeypatch.setattr(
        replay_v3,
        "suite_settings",
        lambda: {
            **real_settings(),
            "workspace_root": tmp_path / "var" / "ws",
            "frames_staging_root": tmp_path / "var" / "frames",
        },
    )

    @contextmanager
    def lock(purpose):
        class Hold:
            rc = 0
            waited_s = 0.0

        yield Hold()

    def suite(command, *, cwd, env, timeout_s):
        job = json.loads(Path(command[command.index("--job") + 1]).read_text(encoding="utf-8"))
        from tests.video.test_replay_v3 import write_frames

        LAST_SUITE.update(
            timeout_s=timeout_s, job_timeout_s=float(command[command.index("--job-timeout-s") + 1])
        )
        if "demo_frames" in job:  # a --no-frames job asks for none
            write_frames(job)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    stored = replay_mev.stored_verification(found.execution)
    monkeypatch.setattr(replay_v3, "_worker_lock", lock)
    monkeypatch.setattr(replay_v3, "_running_s31_units", list)
    monkeypatch.setattr(replay_v3, "_run_suite", suite)
    monkeypatch.setattr(
        replay_v3, "replayed_verification", lambda *_a, **_k: replayed(copy.deepcopy(stored))
    )
    out = root / "raw" / "mev" / "run"
    code = mev_cli(
        out, *extra, task="s31-m2-1", arm="memory_off", round_=2, seed=found.execution["seed"]
    )
    return code, json.loads((out / "replay.json").read_text(encoding="utf-8")), found


def test_a_matching_replay_records_the_mev_source(root, monkeypatch, tmp_path):
    def replayed(stored):  # a replay also computes fields the MEV run did not store
        return {**stored, "compile_fidelity": True, "control_passed": True, "metrics": {"a": 1.0}}

    code, replay, found = _fake_run(monkeypatch, root, tmp_path, replayed)
    assert code == 0 == replay["exit_code"] and replay["match"] is True
    source = replay["source"]
    assert source["kind"] == "mev"
    assert (source["task_id"], source["arm"], source["round"]) == ("s31-m2-1", "memory_off", 2)
    assert source["mev_comparison"]["ref"] == "origin/main"
    assert len(source["mev_comparison"]["blob_sha"]) == 40 and len(source["mev_comparison"]["commit"]) == 40
    assert source["mev_comparison"]["path"] == "data/stage31/mev_comparison.json"
    assert replay["record"]["task_id"] == "s31-m2-1" and replay["record"]["task_kind"] == "MEV"
    assert replay["record"]["capability"] == 2 and replay["record"]["run_id"] == found.run_id
    assert replay["record"]["path"] == "origin/main:data/stage31/mev_comparison.json"
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]
    assert replay["stored_verdict"] == replay["replayed_verdict"]
    assert replay["replayed_verdict_full"]["compile_fidelity"] is True
    assert replay["metrics_differing"] is None
    assert replay["verdict_fields"] == sorted(replay["stored_verdict"])
    assert replay["execution_purpose"] == "hazard" and replay["seed"] == found.execution["seed"]


def test_a_replay_with_another_verdict_is_a_mismatch(root, monkeypatch, tmp_path):
    def replayed(stored):
        stored["predicates"]["placement_holds"] = False
        return stored

    code, replay, _ = _fake_run(monkeypatch, root, tmp_path, replayed)
    assert code == 3 == replay["exit_code"] and replay["match"] is False
    assert replay["stored_verdict"]["passed"] is True
    assert replay["replayed_verdict"]["passed"] is False


@pytest.mark.parametrize(
    "changes",
    [{"compile_fidelity": False}, {"control_passed": False}, {"error": "boom"}],
    ids=["compile_fidelity", "control_passed", "error"],
)
def test_a_replay_that_is_not_clean_where_nothing_is_stored_is_a_mismatch(
    root, monkeypatch, tmp_path, changes
):
    """R-V40: same predicates, outcome and safety, but a replay-only field is bad: exit 3."""

    def replayed(stored):
        return {**stored, "compile_fidelity": True, "control_passed": True, **changes}

    code, replay, _ = _fake_run(monkeypatch, root, tmp_path, replayed)
    assert code == 3 == replay["exit_code"] and replay["match"] is False


# --- --no-frames: the diagnostic replay (no capture at all) --------------------------------------


def test_the_no_frames_job_is_the_stored_job_but_for_the_output_path(root, tmp_path):
    found, _ = real_found("s31-m2-1", "memory_on", 3)
    record = replay_mev.build_record(found, goal_sha256=replay_mev.baseline_goal_sha256(found))
    stored = load_stored_job(record, 0)
    job = replay_v3.build_replay_job(
        record,
        0,
        record["executions"][0]["seed"],
        None,
        evidence_dir=root / "raw" / "mev" / "ev",
        stored=stored,
        capture=False,
    )
    assert diff_keys(stored, job) == ["summary_path"] and "demo_frames" not in job
    assert job["capture"] is False  # as stored


def test_a_job_with_capture_needs_a_frames_directory(root):
    found, _ = real_found("s31-m2-1", "memory_on", 3)
    record = replay_mev.build_record(found, goal_sha256=replay_mev.baseline_goal_sha256(found))
    with pytest.raises(ValueError, match="frames"):
        replay_v3.build_replay_job(
            record,
            0,
            record["executions"][0]["seed"],
            None,
            evidence_dir=root / "raw" / "mev" / "ev",
        )


@pytest.mark.parametrize("extra", [["--frames-size", "960x540"], ["--frames-size-reason", "x"]])
def test_no_frames_cannot_be_combined_with_a_capture_size(root, forbid_worker, capsys, extra):
    out = root / "raw" / "mev" / "x"
    with pytest.raises(SystemExit) as exc:
        mev_cli(out, "--no-frames", *extra)
    assert exc.value.code == 2 and "--no-frames" in capsys.readouterr().err


def test_no_frames_dry_run_prints_a_job_without_frames_and_the_uncaptured_budget(
    root, forbid_worker, capsys
):
    require_mev_task_set()
    found, _ = real_found("s31-m2-1", "memory_on", 3)
    out = root / "raw" / "mev_probe" / "nf"
    code = mev_cli(
        out,
        "--dry-run",
        "--no-frames",
        task="s31-m2-1",
        arm="memory_on",
        round_=3,
        seed=found.execution["seed"],
    )
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["diff_keys"] == ["summary_path"] and "demo_frames" not in printed["job"]
    assert printed["checks"]["failures"] == []
    assert printed["frames_dir"] is None and printed["frames_staging_dir"] is None
    argv = printed["suite_argv"]
    stored_timeout = printed["checks"]["stored"]["job_timeout_s"]
    assert float(argv[argv.index("--job-timeout-s") + 1]) == stored_timeout  # not x the capture factor
    assert not out.exists()


def test_a_no_frames_replay_says_it_is_a_diagnostic_with_no_capture(root, monkeypatch, tmp_path):
    def replayed(stored):
        return {**stored, "compile_fidelity": True, "control_passed": None}

    code, replay, _ = _fake_run(monkeypatch, root, tmp_path, replayed, extra=["--no-frames"])
    assert code == 0 == replay["exit_code"] and replay["match"] is True
    assert replay["capture"] == "none" and replay["purpose"] == "diagnostic"
    assert replay["jobs"]["diff_keys"] == ["summary_path"]
    assert replay["frames_capture"]["size"] is None and replay["frames_capture"]["staging"] is None
    assert replay["frames"]["ok"] is True and replay["frames"]["episodes"] == {}
    out = root / "raw" / "mev" / "run"
    assert not (out / "frames").exists() and not (out / "frames.sha256").exists()
    assert replay["suite"]["lock_purpose"].startswith("video-diagnostic-")


def test_a_no_frames_replay_still_compares_the_verdict(root, monkeypatch, tmp_path):
    def replayed(stored):
        stored["predicates"]["placement_holds"] = False
        return {**stored, "compile_fidelity": True}

    code, replay, _ = _fake_run(monkeypatch, root, tmp_path, replayed, extra=["--no-frames"])
    assert code == 3 == replay["exit_code"] and replay["match"] is False
    assert replay["capture"] == "none"


def test_a_capturing_replay_has_no_capture_or_purpose_key(root, monkeypatch, tmp_path):
    def replayed(stored):
        return {**stored, "compile_fidelity": True}

    code, replay, _ = _fake_run(monkeypatch, root, tmp_path, replayed)
    assert code == 0 and "capture" not in replay and "purpose" not in replay
    assert replay["jobs"]["diff_keys"] == ["demo_frames", "summary_path"]


@pytest.mark.parametrize("extra, scaled", [(["--no-frames"], False), ([], True)])
def test_the_suite_gets_the_counted_timeout_without_capture_and_the_scaled_one_with(
    root, monkeypatch, tmp_path, extra, scaled
):
    """The capture factor is applied only to a capturing run: process timeout and --job-timeout-s."""
    require_mev_task_set()
    settings = replay_v3.suite_settings()
    factor = settings["slowdown"]
    counted_process = settings["process_timeout_s"] / factor
    LAST_SUITE.clear()
    code, _replay, _ = _fake_run(
        monkeypatch, root, tmp_path, lambda stored: {**stored, "compile_fidelity": True}, extra=extra
    )
    assert code == 0
    k = factor if scaled else 1.0
    assert LAST_SUITE["timeout_s"] == pytest.approx(counted_process * k)
    assert LAST_SUITE["job_timeout_s"] == pytest.approx(settings["job_timeout_s"] * k)
