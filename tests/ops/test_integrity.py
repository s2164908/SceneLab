"""The daily integrity report: G1b criteria from host probes and ledgers, never an outcome (S3-B06)."""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from scenelab.ops import integrity as i
from scenelab.ops.daemon import Campaign, Daemon, Journal

TZ = timezone(timedelta(hours=11))
SINCE = datetime(2026, 11, 9, 19, 0, tzinfo=TZ)
UNTIL = datetime(2026, 11, 10, 7, 0, tzinfo=TZ)


def _row(
    n: int,
    condition: str,
    worker: float,
    jobs: int,
    *,
    status: str = "FAILED",
    error: str | None = None,
) -> dict[str, Any]:
    at = SINCE + timedelta(minutes=30 * (n + 1))
    return {
        "type": "slot",
        "recorded_at": at.isoformat(),
        "slot": {"condition": condition, "seed": 11},
        "result": {
            "accepted": True,  # an outcome: the report must never read it
            "repaired": True,
            "winner_score": 0.9,
            "condition": condition,
            "error": error,
            "jobs": jobs,
            "run_id": f"run-{n}",
            "simulated": False,
            "status": status,
            "wall_seconds": worker * 1.5,
            "worker_seconds": worker,
        },
    }


def _campaign(tmp_path: Path, rows: Sequence[dict[str, Any]]) -> Campaign:
    out = tmp_path / "soak"
    out.mkdir()
    header = {"type": "header", "suite": "engineering_v1", "conditions": ["A", "B"]}
    lines = [json.dumps(header)] + [json.dumps(r) for r in rows]
    (out / "ledger.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Campaign.from_json(
        {"campaign_id": "soak", "checkout": str(tmp_path), "benchmark_args": ["--out", "soak"]}
    )


def test_ledger_rows_keep_only_the_whitelisted_fields(tmp_path: Path) -> None:
    campaign = _campaign(tmp_path, [_row(0, "A", 100.0, 4)])
    _, rows = i.ledger_rows(campaign.out_dir / "ledger.jsonl")
    assert set(rows[0]) == {*i.LEDGER_FIELDS, "recorded_at"}
    assert "accepted" not in rows[0] and "winner_score" not in rows[0]


def test_campaign_rates_times_and_drift(tmp_path: Path) -> None:
    rows = [_row(n, "AB"[n % 2], 100.0 + n, 4) for n in range(9)]
    rows.append(_row(9, "A", 50.0, 2, status="STOPPED_BUDGET"))
    rows.append(_row(10, "B", 0.0, 0, error="WORKER_LOST: editor died"))
    rows.append(_row(30, "A", 999.0, 1))  # recorded after the window closed
    section = i.campaign_section(_campaign(tmp_path, rows), SINCE, UNTIL)
    assert section["rows_total"] == 12 and section["rows_in_window"] == 11
    assert section["crash_rate"] == round(1 / 11, 4)
    assert section["cap_bound_rate"] == round(1 / 11, 4)
    assert set(section["job_seconds_by_condition"]) == {"A", "B"}
    assert section["p90_drift"]["verdict"] == "pass"
    assert "accepted" not in json.dumps(section)


def test_a_v2_campaign_counts_its_editor_hangs_per_attempt(tmp_path: Path) -> None:
    out = tmp_path / "camp"
    out.mkdir()
    at = "2026-11-09T21:00:00+11:00"
    rows = [
        {"type": "header", "campaign_id": "s1"},
        {"type": "attempt", "slot": "S1/G00/MA", "attempt": 1, "run_id": "r1", "status": "infra_failed",
         "reason": "unity_crash", "detail": "editor_hang: the editor hung before it loaded the project (playmode)",
         "ended_at": at},
        {"type": "attempt", "slot": "S1/G00/MA", "attempt": 2, "run_id": "r2", "status": "infra_failed",
         "reason": "unity_crash", "detail": "the suite exited 1 and left no summary", "ended_at": at},
        {"type": "attempt", "slot": "S1/G00/MA", "attempt": 3, "run_id": "r3", "status": "completed",
         "ended_at": at, "worker_seconds": 300.0, "job_seconds": [150.0, 150.0], "record": {"path": "x"},
         "dvc": "never read"},
    ]  # fmt: skip
    (out / "ledger.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    campaign = Campaign.from_json(
        {
            "campaign_id": "s1",
            "checkout": str(tmp_path),
            "harness": "v2",
            "benchmark_args": ["--config", "c.json", "--out", "camp"],
        }
    )
    section = i.campaign_section(campaign, SINCE, UNTIL)
    assert section["editor_hangs"] == 1 and section["editor_hang_attempts"][0]["run_id"] == "r1"
    assert section["infra_failed_by_reason"] == {"unity_crash": 2} and section["completed"] == 1
    assert section["job_seconds"]["jobs"] == 2 and "never read" not in json.dumps(section)


def test_a_slower_last_third_fails_the_drift_criterion() -> None:
    rows = [
        {"worker_seconds": s * 4, "jobs": 4} for s in (100, 100, 100, 100, 100, 100, 130, 130, 130)
    ]
    assert i.drift(rows)["verdict"] == "fail"
    assert i.drift(rows[:5])["verdict"] == "unchecked"


def test_thermal_share_counts_only_thermal_and_hardware_slowdown(tmp_path: Path) -> None:
    log = tmp_path / "thermal.csv"
    stamps = [(SINCE + timedelta(minutes=m)).strftime("%Y/%m/%d %H:%M:%S.000") for m in range(5)]
    reasons = ["0x0000000000000004", "0x0000000000000001", "0x0000000000000020", "0x0", "0x4"]
    log.write_text(
        "\n".join(
            f"{s}, {70 + n}, 1500 MHz, 80.00 W, {r}"
            for n, (s, r) in enumerate(zip(stamps, reasons, strict=True))
        )
        + "\nnot a sample\n",
        encoding="utf-8",
    )
    result = i.thermal(log, SINCE, UNTIL)
    assert result["samples"] == 5 and result["throttled"] == 1 and result["max_temp_c"] == 74
    assert result["verdict"] == "fail"  # 20% > 5%
    assert i.thermal(tmp_path / "missing.csv", SINCE, UNTIL)["verdict"] == "unchecked"


def test_duty_factor_and_interrupted_chunks_from_the_journal(tmp_path: Path) -> None:
    journal = Journal(tmp_path / "journal.jsonl")
    lines = [
        {
            "at": (SINCE + timedelta(hours=1)).isoformat(),
            "event": "chunk_start",
            "chunk_id": "a",
            "lock_wait_s": 12,
        },
        {"at": (SINCE + timedelta(hours=4)).isoformat(), "event": "chunk_end", "chunk_id": "a"},
        {"at": (SINCE + timedelta(hours=5)).isoformat(), "event": "chunk_start", "chunk_id": "b"},
        {
            "at": (SINCE + timedelta(hours=8)).isoformat(),
            "event": "chunk_interrupted",
            "chunk_id": "b",
        },
        {"at": (SINCE + timedelta(hours=8)).isoformat(), "event": "boot_recovery"},
    ]
    journal.path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    section = i.daemon_section(journal, SINCE, UNTIL)
    assert section["duty_factor"] == 0.5  # 6 busy hours of 12
    assert section["chunks_ended"] == 1 and section["chunks_interrupted"] == 1
    assert section["boot_recoveries"] == 1 and section["lock_wait_s"] == 12
    assert section["verdict"] == "fail"


class FakeHost:
    """Answers the report's read-only probes the way a healthy worker would."""

    def __init__(self, *, boots: list[datetime] | None = None, display_ok: bool = True) -> None:
        self.boots = boots or []
        self.display_ok = display_ok

    def __call__(self, argv: Sequence[str]) -> tuple[int, str]:
        if argv[:2] == ["journalctl", "--list-boots"]:
            first = [{"first_entry": int(b.timestamp() * 1e6)} for b in self.boots]
            return 0, json.dumps(
                first or [{"first_entry": int((SINCE - timedelta(days=3)).timestamp() * 1e6)}]
            )
        if argv[0] == "journalctl":
            return 1, ""  # -g matched nothing
        if argv[0] == "xdpyinfo":
            return (0 if self.display_ok else 1), ""
        if argv[:3] == ["systemctl", "--user", "show-environment"]:
            return (
                0,
                "DISPLAY=:0\nXAUTHORITY=/run/user/1000/.mutter-Xwaylandauth.V8OAX3\nHOME=/home/x\n",
            )
        if argv[0] == "nvidia-smi":
            return 0, "595.99.02\n"
        if argv[0] == "ps":
            started = (SINCE - timedelta(days=2)).strftime("%a %b %d %H:%M:%S %Y")
            return 0, f"  26387 {started} /usr/bin/Xtigervnc :2 -localhost=1 -desktop host:2\n"
        raise AssertionError(argv)


def test_host_and_x11_probes(tmp_path: Path) -> None:
    assert i.host_events(SINCE, UNTIL, FakeHost())["verdict"] == "pass"
    rebooted = i.host_events(SINCE, UNTIL, FakeHost(boots=[SINCE + timedelta(hours=3)]))
    assert rebooted["verdict"] == "fail" and len(rebooted["boots_in_window"]) == 1
    x11 = i.x11_session(":2", SINCE, FakeHost())
    assert x11["verdict"] == "pass" and x11["answers"]
    assert i.x11_session(":2", SINCE, FakeHost(display_ok=False))["verdict"] == "fail"


def test_the_user_managers_xauthority_is_compared_with_the_home_cookie(tmp_path: Path) -> None:
    """After the 18 Oct reboot the manager's XAUTHORITY was GNOME's; :2 refuses it."""
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    differs = i.x11_auth(
        ":2", FakeHost(), home=tmp_path, environ={"XAUTHORITY": str(tmp_path / ".Xauthority")}
    )
    assert differs["user_manager_xauthority"].endswith(".mutter-Xwaylandauth.V8OAX3")
    assert differs["units_inherit_a_different_cookie"] is True
    assert (
        differs["home_xauthority_exists"] is True and differs["this_probe_used_home_cookie"] is True
    )
    other = i.x11_auth(
        ":2", FakeHost(), home=tmp_path, environ={"XAUTHORITY": "/run/user/1000/.mutter-X"}
    )
    assert other["this_probe_used_home_cookie"] is False

    class SameCookie(FakeHost):
        def __call__(self, argv: Sequence[str]) -> tuple[int, str]:
            if argv[:3] == ["systemctl", "--user", "show-environment"]:
                return 0, f"XAUTHORITY={tmp_path}/.Xauthority\n"
            return super().__call__(argv)

    assert (
        i.x11_auth(":2", SameCookie(), home=tmp_path, environ={})[
            "units_inherit_a_different_cookie"
        ]
        is False
    )

    class NoXauthority(FakeHost):
        def __call__(self, argv: Sequence[str]) -> tuple[int, str]:
            if argv[:3] == ["systemctl", "--user", "show-environment"]:
                return 0, "DISPLAY=:0\n"
            return super().__call__(argv)

    unset = i.x11_auth(":2", NoXauthority(), home=tmp_path, environ={})
    assert (
        unset["user_manager_xauthority"] is None
        and unset["units_inherit_a_different_cookie"] is False
    )
    assert unset["this_probe_used"] is None and unset["this_probe_used_home_cookie"] is False
    assert (
        i.x11_auth(":2", lambda argv: (127, "no systemctl"), home=tmp_path, environ={})[
            "user_manager_xauthority"
        ]
        is None
    )


def test_the_kernel_and_the_gpu_driver_are_recorded(tmp_path: Path) -> None:
    versions = i.host_versions(FakeHost())
    assert versions["gpu_driver"] == "595.99.02" and versions["kernel"]
    assert i.host_versions(lambda argv: (127, "no nvidia-smi"))["gpu_driver"] is None


@pytest.mark.skipif(sys.platform == "win32", reason="the daemon runs on the Linux worker")
def test_the_summary_shows_the_versions_and_the_cookie_next_to_the_lock_check(
    tmp_path: Path,
) -> None:
    options = i.IntegrityOptions(
        since=SINCE,
        until=UNTIL,
        check_worker=False,
        thermal_log=tmp_path / "none.csv",
        disks=(str(tmp_path),),
        run=FakeHost(),
    )
    report = i.build_integrity_report(options, Daemon(root=tmp_path / "daemon"), [])
    assert report["runtime_lock"]["gpu_driver"] == "595.99.02" and report["runtime_lock"]["kernel"]
    assert report["x11_auth"]["units_inherit_a_different_cookie"] is True
    _, md_path = i.write_reports(report, tmp_path / "out")
    text = md_path.read_text(encoding="utf-8")
    assert "Runtime lock: unchecked; kernel " in text and "GPU driver 595.99.02." in text
    assert (
        "X11 cookie: the user manager's XAUTHORITY is /run/user/1000/.mutter-Xwaylandauth.V8OAX3"
        in text
    )
    assert "must set XAUTHORITY themselves" in text


@pytest.mark.skipif(sys.platform == "win32", reason="the daemon runs on the Linux worker")
def test_a_refused_display_is_hinted_when_the_probe_used_another_cookie(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XAUTHORITY", "/run/user/1000/.mutter-Xwaylandauth.V8OAX3")
    options = i.IntegrityOptions(
        since=SINCE,
        until=UNTIL,
        check_worker=False,
        thermal_log=tmp_path / "none.csv",
        disks=(str(tmp_path),),
        run=FakeHost(display_ok=False),
    )
    report = i.build_integrity_report(options, Daemon(root=tmp_path / "daemon"), [])
    assert report["criteria"]["x11_survived"] == "fail" and "XAUTHORITY" in report["x11"]["hint"]


@pytest.mark.skipif(sys.platform == "win32", reason="the daemon runs on the Linux worker")
def test_the_report_is_written_with_every_criterion_and_no_outcome(tmp_path: Path) -> None:
    rows = [_row(n, "AB"[n % 2], 100.0, 4) for n in range(8)]
    campaign = _campaign(tmp_path, rows)
    options = i.IntegrityOptions(
        since=SINCE,
        until=UNTIL,
        check_worker=False,
        thermal_log=tmp_path / "none.csv",
        disks=(str(tmp_path),),
        run=FakeHost(),
    )
    report = i.build_integrity_report(options, Daemon(root=tmp_path / "daemon"), [campaign])
    assert set(report["criteria"]) == {
        "no_sleep_or_restart",
        "x11_survived",
        "no_orphaned_unity",
        "runtime_lock_matches",
        "thermal_throttle_le_5pct",
        "p90_drift_le_10pct",
        "evidence_verifies",
        "no_interrupted_chunk",
    }
    assert report["criteria"]["no_sleep_or_restart"] == "pass"
    assert report["criteria"]["runtime_lock_matches"] == "unchecked"
    assert report["all_pass"] is False  # unchecked is not a pass
    text = json.dumps(report)
    for outcome in ("accepted", "repaired", "winner_score", "ACCEPTED"):
        assert outcome not in text
    json_path, md_path = i.write_reports(report, tmp_path / "out")
    assert json_path.name == "integrity_report_2026-11-10.json"
    assert "| no_sleep_or_restart | pass |" in md_path.read_text(encoding="utf-8")


def _v2_campaign(tmp_path: Path, rows: list[dict[str, Any]]) -> Campaign:
    out = tmp_path / "camp"
    out.mkdir(exist_ok=True)
    (out / "ledger.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
    )
    return Campaign.from_json(
        {
            "campaign_id": "g1b-soak",
            "checkout": str(tmp_path),
            "harness": "v2",
            "benchmark_args": ["--config", "c.json", "--out", "camp"],
        }
    )


def test_a_v2_runs_evidence_is_its_record_re_hashed_to_the_ledger_row(tmp_path: Path) -> None:
    """The G1b soak runs the v2 harness, whose runs are not in the stage 2 database: without this an empty database
    check passed 'evidence verifies' vacuously. Only the record's path and hash are read, never its content."""
    at = "2026-11-09T21:00:00+11:00"
    (tmp_path / "camp" / "runs" / "r1").mkdir(parents=True)
    (tmp_path / "camp" / "runs" / "r2").mkdir(parents=True)
    good = tmp_path / "camp" / "runs" / "r1" / "run_record.json"
    good.write_bytes(b'{"dvc": "never read"}')
    bad = tmp_path / "camp" / "runs" / "r2" / "run_record.json"
    bad.write_bytes(b"{}")
    sha = hashlib.sha256(good.read_bytes()).hexdigest()
    rows = [
        {"type": "header"},
        {"type": "attempt", "slot": "S1/R00/A", "status": "completed", "ended_at": at,
         "record": {"path": "runs/r1/run_record.json", "sha256": sha}},
        {"type": "attempt", "slot": "S1/R00/B3", "status": "completed", "ended_at": at,
         "record": {"path": "runs/r2/run_record.json", "sha256": sha}},
        {"type": "attempt", "slot": "S1/R00/MA-verdict", "status": "infra_failed", "ended_at": at},
    ]  # fmt: skip
    campaign = _v2_campaign(tmp_path, rows)
    result = i.v2_record_evidence(campaign, SINCE, UNTIL)
    assert result["records"] == 2 and result["verdict"] == "fail"
    assert result["failures"] == [{"slot": "S1/R00/B3", "error": "sha256 mismatch"}]
    bad.write_bytes(good.read_bytes())
    assert i.v2_record_evidence(campaign, SINCE, UNTIL)["verdict"] == "pass"
    (tmp_path / "e").mkdir()
    empty = _v2_campaign(tmp_path / "e", [{"type": "header"}])
    assert i.v2_record_evidence(empty, SINCE, UNTIL)["verdict"] == "unchecked"


def test_the_morning_summary_reads_a_v2_campaign_section() -> None:
    """It used the stage 2 section's cap-bound rate, which a v2 section has not: a KeyError the morning after."""
    report: dict[str, Any] = {
        "window": {"since": "2026-11-09T19:00:00+11:00", "until": "2026-11-10T07:00:00+11:00"},
        "rows_in_window": 3,
        "daemon": {"duty_factor": 0.93},
        "all_pass": True,
        "criteria": {"no_sleep_or_restart": "pass"},
        "runtime_lock": {"verdict": "pass"},
        "campaigns": [
            {
                "campaign_id": "g1b-soak",
                "harness": "v2",
                "rows_in_window": 3,
                "rows_total": 3,
                "completed": 2,
                "infra_failed_by_reason": {"unity_crash": 1},
                "editor_hangs": 1,
                "attention": 0,
            }
        ],
        "disk": {},
        "vnc_log_bytes": None,
    }
    text = i.morning_summary(report)
    assert "g1b-soak (v2): 3 attempts" in text and "editor hangs 1" in text
