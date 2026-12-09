"""TP1 assembly (S3-B03): the coarse explained share, per-phase statistics and the batch verdict."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from scenelab.ops import tp1
from scenelab.workers.phases import Phase, PhaseRecorder


def _recorder(spec: list[tuple[str, float]]) -> PhaseRecorder:
    recorder = PhaseRecorder()
    offset = 0.0
    for name, seconds in spec:
        recorder.phases.append(
            Phase(name=name, started_at=datetime.now(UTC), seconds=seconds, offset_s=offset)
        )
        offset += seconds
    return recorder


def test_coarse_share_is_the_phase_time_over_the_wall_with_and_without_the_probe() -> None:
    recorder = _recorder(
        [("template_hash_before", 2.0), ("launch:build", 90.0), ("probe:bytes", 3.0)]
    )
    explained = tp1.coarse_explained(recorder, wall_s=100.0)

    assert explained["phase_seconds"] == 95.0
    assert explained["unphased_seconds"] == 5.0
    assert explained["share"] == pytest.approx(0.95)
    # A production job would not have measured its own directory sizes: 97 s of wall, 92 s of it named.
    assert explained["production_wall_seconds"] == 97.0
    assert explained["production_share"] == pytest.approx(92.0 / 97.0, abs=1e-4)


def test_phase_seconds_add_up_by_name() -> None:
    recorder = _recorder([("a", 1.0), ("b", 2.0), ("a", 0.5)])
    assert tp1.seconds_by_name(recorder) == {"a": 1.5, "b": 2.0}
    assert [row["name"] for row in tp1.phase_table(recorder)] == ["a", "b", "a"]


def test_summarise_handles_empty_one_and_many() -> None:
    assert tp1.summarise([]) == {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
    assert tp1.summarise([4.0]) == {"n": 1, "mean": 4.0, "sd": 0.0, "min": 4.0, "max": 4.0}
    many = tp1.summarise([1.0, 2.0, 3.0])
    assert many["mean"] == 2.0 and many["sd"] == 1.0 and many["min"] == 1.0 and many["max"] == 3.0


def _job(role: str, ok: bool, wall: float, share: float, phases: dict[str, float]) -> dict:
    return {
        "role": role,
        "ok": ok,
        "wall_seconds": wall,
        "explained_coarse": {"production_wall_seconds": wall, "production_share": share},
        "phase_seconds": phases,
    }


def test_the_batch_summary_counts_only_measured_successes_and_tests_the_threshold() -> None:
    results = [
        _job("warmup", True, 140.0, 0.5, {"launch:build": 90.0}),
        _job("measured", True, 110.0, 0.97, {"launch:build": 60.0, "workspace_prepare": 5.0}),
        _job("measured", True, 120.0, 0.95, {"launch:build": 70.0, "workspace_prepare": 7.0}),
        _job("measured", False, 300.0, 0.10, {"launch:build": 290.0}),
    ]
    summary = tp1.batch_summary(results, batch_started=datetime.now(UTC), lock_waited_s=12.34)

    assert summary["jobs"] == {"measured_ok": 2, "failed": 1, "warmup": 1}
    assert summary["wall_seconds"]["mean"] == 115.0
    assert summary["phase_seconds"]["launch:build"]["mean"] == 65.0
    assert summary["phase_seconds"]["workspace_prepare"]["max"] == 7.0
    assert summary["acceptance"]["coarse_share_min"] == 0.95
    assert summary["acceptance"]["coarse_met"] is True
    assert summary["reference"]["production_wall_over_reference"] == pytest.approx(
        115.0 / 116.0, abs=1e-4
    )
    assert summary["lock_waited_s"] == 12.3


def test_a_share_under_the_threshold_fails_the_acceptance() -> None:
    results = [
        _job("measured", True, 110.0, 0.89, {"x": 1.0}),
        _job("measured", True, 110.0, 0.99, {"x": 1.0}),
    ]
    summary = tp1.batch_summary(results, batch_started=datetime.now(UTC), lock_waited_s=0.0)
    assert summary["acceptance"]["coarse_met"] is False


def test_an_empty_batch_has_no_verdict_to_claim() -> None:
    summary = tp1.batch_summary([], batch_started=datetime.now(UTC), lock_waited_s=0.0)
    assert summary["acceptance"]["coarse_met"] is False
    assert summary["wall_seconds"]["n"] == 0


# --- the timestamped editor log ---------------------------------------------------------------------

SPAWN = datetime(2026, 10, 16, 1, 46, 11, 0, tzinfo=UTC)


def _log(*events: tuple[float, str]) -> str:
    """Editor log lines in the ``-timestamps`` format, ``events`` being (seconds after spawn, message)."""
    rows = []
    for offset, message in events:
        stamp = (SPAWN + timedelta(seconds=offset)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        rows.append(f"{stamp}|0x7415e05eed80|{message}")
        rows.append("a continuation line that carries no time")
    return "\n".join(rows) + "\n"


def test_a_launch_is_split_by_its_own_markers_and_the_rest_is_unattributed() -> None:
    log = _log(
        (1.0, "Initialize engine version: 6000.3.25f1 (e1dba0a9aba4)"),
        (
            2.0,
            "[ScriptCompilation] Requested script compilation because: Assembly Definition File(s) changed",
        ),
        (5.0, "Domain Reload Profiling: 2000ms"),
        (
            12.0,
            "Asset Pipeline Refresh (id=2d9e8092fe97d669ba7824ea9ccc6dc1): Total: 6.000 seconds - Initiated by X",
        ),
        (13.0, "Running tests for ExecutionSettings with details:"),
        (16.0, "Saving results to: /x/editmode.xml"),
        (17.0, "[Physics::Module] Cleanup current backend."),
    )
    detail = tp1.launch_segments(log, SPAWN, 20.0)

    assert detail["segments"] == {
        "asset_import": 6.0,
        "unattributed": 4.0,
        "test_run": 3.0,
        "shutdown": 3.0,
        "domain_reload": 2.0,
        "startup": 1.0,
        "script_compile": 1.0,
    }
    assert detail["unattributed_seconds"] == 4.0
    assert detail["explained_share"] == 0.8
    assert detail["log_lines"] == 7  # the continuation lines are not log lines
    assert [gap["seconds"] for gap in detail["largest_unattributed_gaps"]] == [1.0] * 4
    assert detail["largest_unattributed_gaps"][0]["after"].startswith(
        ("Initialize engine", "Domain Reload", "Asset Pipeline", "Saving results")
    )


def test_the_more_specific_label_wins_where_intervals_overlap() -> None:
    log = _log(
        (1.0, "Initialize engine version: 6000.3.25f1"),
        (9.0, "Domain Reload Profiling: 1000ms"),  # [8, 9] inside the import
        (12.0, "Asset Pipeline Refresh (id=abc): Total: 6.000 seconds - Initiated by X"),  # [6, 12]
        (
            10.0,
            "[Package Manager] Done resolving packages in 0.5 seconds",
        ),  # [9.5, 10], also inside
    )
    detail = tp1.launch_segments(log, SPAWN, 13.0)

    assert detail["segments"]["domain_reload"] == 1.0
    assert detail["segments"]["package_resolve"] == 0.5
    assert detail["segments"]["asset_import"] == 4.5  # 6 s minus the two named parts inside it
    assert sum(detail["segments"].values()) == pytest.approx(13.0)


def test_a_compile_with_no_later_reload_and_a_log_with_no_markers_claim_nothing() -> None:
    compile_only = _log((2.0, "[ScriptCompilation] Requested script compilation because: x"))
    assert tp1.launch_segments(compile_only, SPAWN, 10.0)["segments"] == {"unattributed": 10.0}
    assert tp1.launch_segments("", SPAWN, 10.0)["explained_share"] == 0.0
    # Markers outside the launch are clipped to it.
    late = _log((50.0, "Asset Pipeline Refresh (id=abc): Total: 100.000 seconds - Initiated by X"))
    assert tp1.launch_segments(late, SPAWN, 10.0)["segments"] == {"asset_import": 10.0}


def test_the_fine_share_counts_unplaced_launch_time_and_time_outside_every_phase() -> None:
    recorder = _recorder([("workspace_prepare", 1.0), ("launch:build", 18.0), ("probe:bytes", 1.0)])
    fine = tp1.fine_explained(recorder, wall_s=20.5, launch_details=[{"unattributed_seconds": 1.5}])

    # 20.5 s of wall: 0.5 s outside every phase, 1.5 s of the launch its log cannot place; the probe's own
    # 1 s is not part of what a production job would have taken.
    assert fine["unexplained_seconds"] == 2.0
    assert fine["production_wall_seconds"] == 19.5
    assert fine["share"] == pytest.approx(1 - 2.0 / 19.5, abs=1e-4)


def test_the_batch_is_met_only_when_both_readings_hold_for_every_job() -> None:
    def job(coarse: float, fine: float) -> dict:
        row = _job("measured", True, 110.0, coarse, {"launch:build": 60.0})
        row["explained_fine"] = {"share": fine}
        row["launch_details"] = {"build": {"segments": {"asset_import": 30.0, "startup": 1.0}}}
        row["bytes"] = {
            "evidence_out": {"bytes": 100},
            "store_added": {"bytes": 90},
            "workspace_bytes_before_cleanup": {"bytes": 1000},
            "workspace_library_bytes": {"bytes": 900},
        }
        return row

    ok = tp1.batch_summary(
        [job(0.99, 0.95), job(0.99, 0.92)], batch_started=datetime.now(UTC), lock_waited_s=0
    )
    assert ok["acceptance"]["met"] is True
    assert ok["acceptance"]["fine_share_min"] == 0.92
    assert ok["launch_segment_seconds"]["build"]["asset_import"]["mean"] == 30.0
    assert ok["bytes_per_job"]["evidence_out"]["mean"] == 100.0

    low = tp1.batch_summary(
        [job(0.99, 0.95), job(0.99, 0.80)], batch_started=datetime.now(UTC), lock_waited_s=0
    )
    assert low["acceptance"]["coarse_met"] is True
    assert low["acceptance"]["fine_met"] is False
    assert low["acceptance"]["met"] is False
