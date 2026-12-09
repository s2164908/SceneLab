"""Seeded-defect acceptance: evidence-driven repair in each class, offline (plan T18)."""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from scenelab import cli
from scenelab.eval.mvp import (
    MVP_DEFECTS,
    inject_defect,
    load_defect,
    run_mvp_demo,
    validate_mvp_demo,
)
from scenelab.eval.offline_model import OfflineDefectModel
from scenelab.storage.models import CandidateRow, CritiqueRow


def _model() -> OfflineDefectModel:
    return OfflineDefectModel()


def test_each_seeded_defect_class_is_repaired_from_evidence(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    report = run_mvp_demo(
        db_engine,
        _model(),
        condition="F",
        workspace_root=tmp_path / "ws",
    )
    assert report.ok, "\n".join(json.dumps(case.as_dict(), sort_keys=True) for case in report.cases)
    assert sorted(report.repaired_classes) == ["geometry", "lighting", "motion"]
    by_class = {case.defect_class: case for case in report.cases}
    geometry = by_class["geometry"]
    assert geometry.before_value == pytest.approx(18.0, abs=1e-3)
    assert geometry.after_value == pytest.approx(20.0, abs=1e-3)
    motion = by_class["motion"]
    assert motion.before_value == pytest.approx(18.0, abs=1e-3)
    assert motion.after_value is not None
    assert motion.after_value >= 20.5
    lighting = by_class["lighting"]
    assert lighting.before_value is not None and lighting.before_value < 1.5
    assert lighting.after_value is not None and lighting.after_value >= 1.5
    for case in report.cases:
        assert case.accepted and case.repaired and case.children >= 1


def test_injected_spec_matches_the_hidden_fixture_and_is_kept_out_of_prompts():
    geometry = inject_defect("geometry_short_pipe")
    assert float(geometry.pipe.centreline[1].z) == 18.0
    lighting = inject_defect("lighting_no_entry")
    assert float(lighting.lighting.entry_proxy_intensity) == 0.0
    motion = inject_defect("motion_short_route")
    assert float(motion.robot.waypoints[-1].z) == 18.0
    for defect_id in MVP_DEFECTS:
        case, _ = load_defect(defect_id)
        assert case.hidden_from_agents
        assert case.description


def test_parent_evidence_cites_the_defect_before_the_child_repairs_it(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    from scenelab.eval.mvp import run_defect_case

    result = run_defect_case(
        db_engine,
        _model(),
        defect_id="geometry_short_pipe",
        condition="F",
        workspace_root=tmp_path / "ws",
    )
    assert result.accepted and result.repaired
    with Session(db_engine) as session:
        candidates = list(
            session.scalars(
                select(CandidateRow)
                .where(CandidateRow.run_id == result.run_id)
                .order_by(CandidateRow.created_at)
            )
        )
        critiques = list(
            session.scalars(select(CritiqueRow).where(CritiqueRow.run_id == result.run_id))
        )
    parent = next(candidate for candidate in candidates if candidate.parent_id is None)
    child = next(candidate for candidate in candidates if candidate.parent_id is not None)
    assert parent.hard_gate_status == "fail" and child.hard_gate_status == "pass"
    assert float(parent.spec_json["pipe"]["centreline"][1]["z"]) == 18.0
    assert any(
        finding.get("metric") == "pipe_length_m"
        for critique in critiques
        for finding in critique.output_json["findings"]
    )


def test_validate_demo_marks_a_missing_class_incomplete(tmp_path):  # type: ignore[no-untyped-def]
    from scenelab.eval.mvp import CaseResult

    skeleton = CaseResult(
        defect_id="geometry_short_pipe",
        defect_class="geometry",
        condition="F",
        seed=11,
        run_id=uuid.uuid4(),
        status="ACCEPTED",
        accepted=True,
        repaired=True,
        designated_metric="pipe_length_m",
        before_value=18.0,
        after_value=20.0,
        target_value=20.0,
    )
    report = validate_mvp_demo([skeleton])
    assert not report.ok
    assert sorted(report.missing_classes) == ["lighting", "motion"]


def test_defect_repair_cli_records_the_offline_demo(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    out = tmp_path / "out"
    code = cli.main(
        [
            "defect-repair",
            "--defects",
            "geometry_short_pipe",
            "--condition",
            "F",
            "--out",
            str(out),
            "--database-url",
            db_engine.test_database_url,
        ]
    )
    assert code == 0
    payload = json.loads((out / "mvp-demo.json").read_text(encoding="utf-8"))
    assert payload["ok"] is True and payload["executor"] == "simulated"
    assert "simulated evidence" in payload["note"]
    case = payload["cases"][0]
    assert case["repaired"] and case["accepted"] and case["children"] == 1


def test_defect_repair_cli_refuses_the_unwired_unity_executor(tmp_path):
    code = cli.main(
        [
            "defect-repair",
            "--defects",
            "geometry_short_pipe",
            "--executor",
            "unity",
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2


def test_error_path_case_still_measures_the_repaired_child(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    """A parent that fails before any frame exists still records the child's measured metric."""
    from scenelab.eval.mvp import run_defect_case
    from tests.orchestration.test_pipeline import _ShortPipeFailsUnity

    result = run_defect_case(
        db_engine,
        OfflineDefectModel(),
        defect_id="geometry_short_pipe",
        condition="F",
        workspace_root=tmp_path / "ws",
        executor=_ShortPipeFailsUnity(),
    )
    assert result.accepted and result.repaired
    # The parent never produced a manifest, so the evaluation ledger uses the recorded defect value.
    assert result.before_value == pytest.approx(18.0, abs=1e-3)
    assert result.before_source == "fixture"
    assert result.after_value == pytest.approx(20.0, abs=1e-3)


def test_budget_flag_lowers_the_per_run_inference_cap_and_v_stays_uncalibrated(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    from scenelab.eval.mvp import run_defect_case
    from scenelab.storage.models import RunRow

    result = run_defect_case(
        db_engine,
        _model(),
        defect_id="geometry_short_pipe",
        condition="F",
        workspace_root=tmp_path / "ws",
        budget_usd=0.25,
    )
    with Session(db_engine) as session:
        row = session.get(RunRow, result.run_id)
    assert row is not None and float(row.budget_json["inference_usd"]) == 0.25
    # The pipeline still uses the T11 placeholder rubric/calibration hashes, and says so.
    assert result.v_calibrated is False and result.simulated is True


def test_defect_repair_cli_refuses_a_budget_above_the_policy_ceiling(tmp_path):
    for value in ("0", "-1", "10.5"):
        code = cli.main(
            [
                "defect-repair",
                "--defects",
                "geometry_short_pipe",
                "--budget-usd",
                value,
                "--out",
                str(tmp_path / "out"),
            ]
        )
        assert code == 2, value


def test_defect_repair_cli_states_that_v_is_uncalibrated(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    out = tmp_path / "out"
    code = cli.main(
        [
            "defect-repair",
            "--defects",
            "geometry_short_pipe",
            "--condition",
            "F",
            "--budget-usd",
            "1.0",
            "--out",
            str(out),
            "--database-url",
            db_engine.test_database_url,
        ]
    )
    assert code == 0
    payload = json.loads((out / "mvp-demo.json").read_text(encoding="utf-8"))
    assert payload["budget_usd"] == 1.0 and payload["v_calibrated"] is False
    assert "uncalibrated" in payload["visual_gate_note"]
