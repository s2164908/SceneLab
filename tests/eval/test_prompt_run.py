"""``scenelab run``: one prompt through the whole pipeline, offline (plan T13).

These tests establish the wiring and the honesty of the report (what came from a planner, what was a
fallback, what the verdict rests on); how a live model plans or judges is measured by real runs.
"""

from __future__ import annotations

import json

import pytest

from scenelab import cli
from scenelab.eval.offline_model import OfflineDefectModel
from scenelab.eval.pipeline_support import OfflinePlanner
from scenelab.eval.prompt_run import default_prompt, run_prompt_case


class _Context:
    idempotency_key = "scene:test:0"


def test_the_offline_planner_gives_distinct_valid_variants_and_says_it_is_a_fallback():
    planner = OfflinePlanner()
    proposals = [
        planner.propose_or_reference(None, [], _Context(), fixture_id="pipe20", variant=(i, 3))
        for i in (1, 2, 3)
    ]
    assert len({proposal.scene.sha256() for proposal in proposals}) == 3
    assert [float(p.scene.lighting.entry_proxy_intensity) for p in proposals] == [
        800.0,
        1000.0,
        1200.0,
    ]
    for proposal in proposals:
        assert proposal.provenance.fallback and proposal.provenance.model is None
        assert proposal.provenance.output_sha256 == proposal.scene.sha256()
    single = planner.propose_or_reference(None, [], _Context(), fixture_id="pipe20")
    assert single.scene.sha256() == proposals[0].scene.sha256()


def test_an_offline_run_ranks_three_scenes_and_reports_no_planner_scene(db_engine, tmp_path):
    report = run_prompt_case(
        db_engine,
        OfflineDefectModel(),
        prompt=default_prompt(),
        condition="D",
        workspace_root=tmp_path / "ws",
    )
    assert report.status == "ACCEPTED" and report.accepted, "\n".join(report.steps)
    assert report.initial_candidates == 3 and report.initial_hard_pass == 3
    assert [scene["origin"] for scene in report.scenes] == ["fallback"] * 3
    assert report.planner_scenes == 0 and report.goal_fallback
    # Everything passes, so the offline evolution role has nothing to repair and no child is
    # branched: the first ranking picks the winner that is replayed.
    assert report.rankings == 1 and report.children == 0
    assert any(step.startswith("replay-scheduled") for step in report.steps)
    assert report.winner_candidate_id is not None and report.winner_score is not None
    assert report.winner_metrics is not None
    assert report.winner_metrics["pipe_length_m"] == pytest.approx(20.0, abs=1e-3)
    assert report.simulated and not report.v_calibrated
    assert report.jobs >= 3 + 3  # the initial candidates and the three replays
    assert report.visual_gates.get("pass", 0) == 3
    assert report.as_dict()["planner_scenes"] == 0


def test_condition_a_runs_one_scene_and_never_ranks(db_engine, tmp_path):
    report = run_prompt_case(
        db_engine,
        OfflineDefectModel(),
        prompt=default_prompt(),
        condition="A",
        workspace_root=tmp_path / "ws",
    )
    assert report.accepted
    assert report.initial_candidates == 1 and len(report.scenes) == 1
    assert report.rankings == 0 and report.tasks == {}


def test_the_budget_flag_lowers_the_cap_of_a_prompt_run(db_engine, tmp_path):
    from sqlalchemy.orm import Session

    from scenelab.storage.models import RunRow

    report = run_prompt_case(
        db_engine,
        OfflineDefectModel(),
        prompt=default_prompt(),
        condition="B",
        workspace_root=tmp_path / "ws",
        budget_usd=0.25,
    )
    with Session(db_engine) as session:
        row = session.get(RunRow, report.run_id)
    assert row is not None and float(row.budget_json["inference_usd"]) == 0.25


def test_the_round_and_candidate_caps_bound_a_prompt_run(db_engine, tmp_path):
    from sqlalchemy.orm import Session

    from scenelab.storage.models import RunRow

    report = run_prompt_case(
        db_engine,
        OfflineDefectModel(),
        prompt=default_prompt(),
        condition="D",
        workspace_root=tmp_path / "ws",
        exploration_rounds=0,
        candidate_cap=2,
    )
    with Session(db_engine) as session:
        row = session.get(RunRow, report.run_id)
    assert row is not None
    assert row.budget_json["exploration_rounds"] == 0 and row.budget_json["candidate_cap"] == 2
    # Three planner variants were proposed but only two fit under the cap.
    assert report.initial_candidates == 2 and report.candidates == 2 and report.accepted


def test_run_cli_writes_the_report_and_a_bundle_and_exits_zero_for_an_accepted_run(
    db_engine, tmp_path
):
    out = tmp_path / "out"
    code = cli.main(
        [
            "run",
            "--condition",
            "D",
            "--out",
            str(out),
            "--database-url",
            db_engine.test_database_url,
        ]
    )
    assert code == 0
    payload = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert payload["accepted"] is True and payload["executor"] == "simulated"
    assert payload["planner_scenes"] == 0 and payload["condition"] == "D"
    assert "simulated evidence" in payload["note"] and "uncalibrated" in payload["visual_gate_note"]
    bundle = payload["bundle"]
    assert bundle["run_id"] == payload["run_id"]
    assert bundle["verified"] is True and bundle["problems"] == [], bundle
    assert (out / "bundles" / payload["run_id"] / "bundle.json").is_file()


def test_run_cli_reads_the_prompt_from_a_file_and_refuses_bad_arguments(tmp_path):
    missing = cli.main(["run", "--prompt-file", str(tmp_path / "absent.txt")])
    assert missing == 2
    empty = tmp_path / "empty.txt"
    empty.write_text("   \n", encoding="utf-8")
    assert cli.main(["run", "--prompt-file", str(empty)]) == 2
    assert cli.main(["run", "--prompt", "x" * 8001]) == 2
    for value in ("0", "-1", "10.5"):
        assert cli.main(["run", "--budget-usd", value]) == 2, value
    assert cli.main(["run", "--live"]) == 2, "--live needs the real executor"
    assert cli.main(["run", "--max-steps", "0"]) == 2
    for flag, value in (("--rounds", "-1"), ("--rounds", "4"), ("--candidate-cap", "0")):
        assert cli.main(["run", flag, value]) == 2, (flag, value)
    assert cli.main(["run", "--candidate-cap", "13"]) == 2
    assert cli.main(["run", "--fixture", "PIPE20"]) == 2
    assert cli.main(["run", "--prompt", "a", "--prompt-file", str(empty)]) == 2


class _VisionCrash(OfflineDefectModel):
    """The offline roles, except that the first vision call dies as a crashed host would."""

    def generate_vision(self, role, payload, frames, context):  # type: ignore[no-untyped-def]
        raise RuntimeError("the host went away")


def test_an_interrupted_run_resumes_without_repeating_finished_work(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    import pytest
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from scenelab.eval.prompt_run import resume_prompt_case
    from scenelab.storage.artifacts import LocalArtifactStore
    from scenelab.storage.models import CandidateRow, JobRow, RunRow

    store = LocalArtifactStore(tmp_path / "store")
    with pytest.raises(RuntimeError, match="host went away"):
        run_prompt_case(
            db_engine,
            _VisionCrash(),
            prompt=default_prompt(),
            condition="D",
            workspace_root=tmp_path / "ws",
            store=store,
        )
    with Session(db_engine) as session:
        run = session.scalars(select(RunRow).order_by(RunRow.created_at.desc())).first()
        assert run is not None and run.status == "EXPLORING"
        run_id = run.id
        finished = list(session.scalars(select(JobRow).where(JobRow.run_id == run_id)))
    assert len(finished) == 3 and all(job.status == "SUCCEEDED" for job in finished)

    report = resume_prompt_case(
        db_engine,
        OfflineDefectModel(),
        run_id,
        store=store,
        workspace_root=tmp_path / "ws",
    )
    assert report.run_id == run_id and report.accepted, "\n".join(report.steps)
    # The three finished jobs were not executed again: three initial executions and three replays.
    assert report.jobs == 6 and report.initial_candidates == 3 and report.candidates == 3
    assert not any(step == "execute:reference" for step in report.steps)
    with Session(db_engine) as session:
        assert (
            len(list(session.scalars(select(CandidateRow).where(CandidateRow.run_id == run_id))))
            == 3
        )


def test_resume_refuses_an_unknown_run_and_flags_that_would_change_the_run(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    import uuid

    url = db_engine.test_database_url
    assert cli.main(["run", "--resume", str(uuid.uuid4()), "--database-url", url]) == 2
    for flag, value in (
        ("--condition", "D"),
        ("--seed", "22"),
        ("--prompt", "x"),
        ("--rounds", "1"),
    ):
        assert cli.main(["run", "--resume", str(uuid.uuid4()), flag, value]) == 2, flag
