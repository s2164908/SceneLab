"""The campaign daemon: chunks under the worker lock, recovery at start, pause and stop (S3-B06).

A stand-in for ``scenelab benchmark`` (a short Python child that prints the command's JSON summary and
exits with its code) replaces the real command, so these tests need no Unity, database or model.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from scenelab.ops import daemon as d
from scenelab.ops.worker_lock import USAGE_LOG, stamp

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the daemon runs on the Linux worker"
)

TZ = timezone(timedelta(hours=11))
NIGHT = datetime(2026, 11, 9, 21, 0, tzinfo=TZ)


def _campaign(tmp_path: Path, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "campaign_id": "soak",
        "checkout": str(tmp_path),
        "benchmark_args": ["--suite", "benchmarks/engineering_v1.jsonl", "--out", "var/soak"],
        "chunk_runs": 2,
    }
    data.update(overrides)
    return data


def _write(root: Path, data: dict[str, Any], name: str = "soak.json") -> None:
    (root / "campaigns").mkdir(parents=True, exist_ok=True)
    (root / "campaigns" / name).write_text(json.dumps(data), encoding="utf-8")


class FakeBenchmark:
    """Spawns a child that prints the next queued summary and exits with its code."""

    def __init__(self, *results: tuple[int, dict[str, Any] | None, float]) -> None:
        self.results = list(results)
        self.commands: list[list[str]] = []

    def __call__(
        self, command: list[str], cwd: Path, env: dict[str, str], log: Path
    ) -> subprocess.Popen[str]:
        self.commands.append(command)
        rc, summary, seconds = self.results.pop(0) if self.results else (0, {}, 0.0)
        body = textwrap.dedent(
            f"""
            import json, sys, time
            time.sleep({seconds})
            print("log line on stdout")
            print(json.dumps({summary!r}, indent=2))
            if {rc} < 0:  # die by that signal, as a killed benchmark does
                import os
                sys.stdout.flush()
                os.kill(os.getpid(), -({rc}))
            sys.exit({rc})
            """
        )
        return subprocess.Popen(
            [sys.executable, "-c", body],
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )


def _daemon(tmp_path: Path, spawn: FakeBenchmark, **kwargs: Any) -> d.Daemon:
    params: dict[str, Any] = {
        "root": tmp_path / "daemon",
        "uv": "uv",
        "poll_s": 0.01,
        "lock_timeout_s": 5,
        "lock_poll_s": 0.05,
        "wait_poll_s": 0.05,
        "lock_root": tmp_path / "state",
        "spawn": spawn,
        "clock": lambda: NIGHT,
        "sleep": lambda _: None,
    }
    return d.Daemon(**{**params, **kwargs})


def _events(daemon: d.Daemon) -> list[str]:
    return [r["event"] for r in daemon.journal.read()]


# --- campaign files ---------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"benchmark_args": ["--suite", "x"]}, "--out"),
        ({"benchmark_args": ["--out", "o", "--live"]}, "--budget-usd"),
        ({"benchmark_args": ["--out", "o", "--max-runs", "3"]}, "--max-runs"),
        ({"benchmark_args": ["--out", "o", "--schedule-only"]}, "--schedule-only"),
        ({"checkout": "relative/path"}, "absolute"),
        ({"campaign_id": "Has Spaces"}, "slug"),
        ({"chunk_runs": 0}, "chunk_runs"),
        ({"window": {"start": "19:00"}}, "window"),
    ],
)
def test_the_daemon_refuses_a_campaign_it_cannot_run_safely(
    tmp_path: Path, change: dict[str, Any], message: str
) -> None:
    with pytest.raises(d.CampaignError, match=message):
        d.Campaign.from_json(_campaign(tmp_path, **change))


def test_a_chunk_is_the_benchmark_with_max_runs_and_the_env_file(tmp_path: Path) -> None:
    campaign = d.Campaign.from_json(
        _campaign(
            tmp_path,
            env_file="/repo/.env",
            benchmark_args=["--out", "o", "--live", "--budget-usd", "1.0"],
        )
    )
    assert campaign.chunk_command("/bin/uv") == [
        "/bin/uv", "run", "--frozen", "--env-file", "/repo/.env", "scenelab", "benchmark",
        "--out", "o", "--live", "--budget-usd", "1.0", "--max-runs", "2",
    ]  # fmt: skip
    assert campaign.out_dir == tmp_path / "o"


@pytest.mark.parametrize(
    ("hour", "minute", "allowed"),
    [
        (18, 59, False),
        (19, 0, True),
        (23, 30, True),
        (2, 0, True),
        (5, 59, True),
        (6, 0, False),
        (12, 0, False),
    ],
)
def test_a_night_window_crosses_midnight_and_keeps_a_margin(
    hour: int, minute: int, allowed: bool
) -> None:
    window = d.Window.from_json({"start": "19:00", "end": "07:00", "margin_min": 60})
    assert window.allows(datetime(2026, 11, 10, hour, minute, tzinfo=TZ)) is allowed


# --- chunks ------------------------------------------------------------------------------------ #
def test_chunks_run_under_the_lock_until_nothing_remains(tmp_path: Path) -> None:
    spawn = FakeBenchmark(
        (1, {"runs": 2, "scheduled": 4, "remaining": 2}, 0.0),
        (0, {"runs": 4, "scheduled": 4, "remaining": 0}, 0.0),
    )
    daemon = _daemon(tmp_path, spawn)
    _write(daemon.root, _campaign(tmp_path))
    assert daemon.run(until_idle=True) == 2
    events = _events(daemon)
    assert events.count("chunk_start") == 2 and events.count("chunk_end") == 2
    assert "campaign_complete" in events
    ends = [r for r in daemon.journal.read() if r["event"] == "chunk_end"]
    assert [(r["rc"], r["remaining"]) for r in ends] == [(1, 2), (0, 0)]
    assert all(cmd[-2:] == ["--max-runs", "2"] for cmd in spawn.commands)
    usage = (tmp_path / "state" / USAGE_LOG).read_text().splitlines()
    assert [line.split()[1:4] for line in usage] == [
        ["QUEUE", "s3-ops", "daemon-soak"],  # its own turn, before the lock
        ["START", "s3-ops", "daemon-soak"],
        ["END", "s3-ops", "daemon-soak"],
    ] * 2
    assert daemon.eligible(NIGHT) is None  # complete: never run again


def test_a_configuration_error_pauses_the_campaign(tmp_path: Path) -> None:
    spawn = FakeBenchmark((2, {"error": "the held-out pilot may not run: ..."}, 0.0))
    daemon = _daemon(tmp_path, spawn)
    _write(daemon.root, _campaign(tmp_path))
    daemon.run(until_idle=True)
    assert len(spawn.commands) == 1
    assert "campaign_paused" in _events(daemon)
    assert (daemon.root / "paused" / "soak").read_text().startswith("the held-out pilot")


def test_pause_file_disabled_campaigns_and_the_window_start_nothing(tmp_path: Path) -> None:
    spawn = FakeBenchmark()
    daemon = _daemon(tmp_path, spawn)
    _write(daemon.root, _campaign(tmp_path, enabled=False), "a.json")
    _write(
        daemon.root,
        _campaign(tmp_path, campaign_id="b", window={"start": "07:00", "end": "19:00"}),
        "b.json",
    )
    assert daemon.run(once=True) == 0
    _write(daemon.root, _campaign(tmp_path, campaign_id="c"), "c.json")
    (daemon.root / "PAUSE").write_text("")
    assert daemon.run(once=True) == 0
    assert spawn.commands == []


def test_a_broken_campaign_file_is_recorded_not_fatal(tmp_path: Path) -> None:
    daemon = _daemon(tmp_path, FakeBenchmark((0, {"runs": 1, "remaining": 0}, 0.0)))
    _write(daemon.root, {"campaign_id": "x"}, "broken.json")
    _write(daemon.root, _campaign(tmp_path), "soak.json")
    assert daemon.run(max_chunks=1) == 1
    invalid = [r for r in daemon.journal.read() if r["event"] == "campaign_invalid"]
    assert invalid and "broken.json" in invalid[0]["detail"]


def test_a_stop_lets_the_chunk_finish_within_the_grace(tmp_path: Path) -> None:
    spawn = FakeBenchmark((1, {"runs": 1, "remaining": 3}, 0.3))
    daemon = _daemon(tmp_path, spawn, stop_grace_s=10.0)
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    daemon.stopping = True  # SIGTERM arrived just as the chunk started
    record = daemon.run_chunk(campaign)
    assert record["event"] == "chunk_end" and record["remaining"] == 3


def test_a_stop_interrupts_a_chunk_that_outlives_the_grace(tmp_path: Path) -> None:
    spawn = FakeBenchmark((0, {}, 30.0))
    daemon = _daemon(tmp_path, spawn, stop_grace_s=0.2)
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    daemon.stopping = True
    record = daemon.run_chunk(campaign)
    assert record["event"] == "chunk_interrupted"
    assert record["rc"] != 0
    usage = (tmp_path / "state" / USAGE_LOG).read_text().splitlines()
    assert usage[-1].split()[1] == "END"  # the lock was released with the chunk


# --- fair turns: the daemon queues, then yields to the lanes queued before it ------------------- #
def _usage(tmp_path: Path) -> list[list[str]]:
    return [line.split()[1:4] for line in (tmp_path / "state" / USAGE_LOG).read_text().splitlines()]


def _log(tmp_path: Path, *lines: str) -> None:
    path = tmp_path / "state" / USAGE_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.writelines(line + "\n" for line in lines)


def _at(offset_s: float) -> str:
    return stamp(datetime.now().astimezone() + timedelta(seconds=offset_s))


class Turns:
    """The daemon's sleep while it waits its turn: on the given call, the other lanes act (the lines appended)."""

    def __init__(self, tmp_path: Path, on_call: int, *lines: str) -> None:
        self.tmp_path, self.on_call, self.lines, self.calls = tmp_path, on_call, lines, 0

    def __call__(self, _: float) -> None:
        self.calls += 1
        if self.calls == self.on_call:
            _log(self.tmp_path, *self.lines)


def test_a_lane_queued_before_the_daemon_goes_first(tmp_path: Path) -> None:
    """A chunk that just ended cannot re-take the lock ahead of a lane queued during it (22 Oct, 23:30)."""
    earlier = f"{_at(-60)} QUEUE s3-dev candidate-1 (waiting for the worker lock)"
    _log(tmp_path, earlier)
    turns = Turns(tmp_path, 3, f"{_at(0)} START s3-dev candidate-1")
    spawn = FakeBenchmark((1, {"runs": 1, "remaining": 3}, 0.0))
    daemon = _daemon(tmp_path, spawn, sleep=turns, monotonic=lambda: 0.0)
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    record = daemon.run_chunk(campaign)
    assert (
        record["event"] == "chunk_end" and turns.calls >= 3
    )  # it waited, sleeping, until s3-dev started
    assert _usage(tmp_path) == [
        ["QUEUE", "s3-dev", "candidate-1"],
        ["QUEUE", "s3-ops", "daemon-soak"],
        ["START", "s3-dev", "candidate-1"],
        ["START", "s3-ops", "daemon-soak"],
        ["END", "s3-ops", "daemon-soak"],
    ]
    start = next(r for r in daemon.journal.read() if r["event"] == "chunk_start")
    assert start["yielded_to"] == [earlier]


def test_a_lane_queued_after_the_daemon_does_not_hold_it(tmp_path: Path) -> None:
    _log(tmp_path, f"{_at(-60)} QUEUE s3-dev candidate-1 (waiting for the worker lock)")
    # s3-dev starts; the yard lane queues behind the daemon, which then goes next
    turns = Turns(
        tmp_path,
        1,
        f"{_at(0)} START s3-dev candidate-1",
        f"{_at(0)} QUEUE s3-yard job-2 (waiting for the worker lock)",
    )
    daemon = _daemon(tmp_path, FakeBenchmark(), sleep=turns, monotonic=lambda: 0.0)
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    assert daemon.run_chunk(campaign)["event"] == "chunk_end"
    usage = _usage(tmp_path)
    assert usage[-2:] == [["START", "s3-ops", "daemon-soak"], ["END", "s3-ops", "daemon-soak"]]
    assert ["START", "s3-yard", "job-2"] not in usage


@pytest.mark.parametrize("kind", ["abandoned", "stalled"])
def test_a_stale_queue_line_does_not_hold_the_daemon(tmp_path: Path, kind: str) -> None:
    """A line older than six hours is abandoned at once; a recent one goes stale once the lock has sat free for
    two minutes (its waiter gave up without a CANCEL)."""
    age = -7 * 3600 if kind == "abandoned" else -60
    line = f"{_at(age)} QUEUE s3-e2 gave-up (waiting for the worker lock)"
    _log(tmp_path, line)
    ticks = iter(float(t) for t in range(0, 10_000, 30))  # the stall timer: 30 s per look
    daemon = _daemon(tmp_path, FakeBenchmark(), monotonic=lambda: next(ticks))
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    assert daemon.run_chunk(campaign)["event"] == "chunk_end"
    start = next(r for r in daemon.journal.read() if r["event"] == "chunk_start")
    assert start["yielded_to"] == ([] if kind == "abandoned" else [line])


@pytest.mark.parametrize("cause", ["pause", "stop", "window"])
def test_a_pause_stop_or_closed_window_while_waiting_starts_no_chunk(
    tmp_path: Path, cause: str
) -> None:
    _log(tmp_path, f"{_at(-60)} QUEUE s3-dev candidate-1 (waiting for the worker lock)")
    spawn = FakeBenchmark()
    now = [NIGHT]
    daemon = _daemon(tmp_path, spawn, monotonic=lambda: 0.0, clock=lambda: now[0])
    _write(
        daemon.root,
        _campaign(tmp_path, window={"start": "19:00", "end": "07:00", "margin_min": 30}),
    )
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None

    def meanwhile(_: float) -> None:
        if cause == "pause":
            (daemon.root / "PAUSE").write_text("")
        elif cause == "stop":
            daemon.stopping = True
        else:
            # 07:00 next morning: the window closed while it waited
            now[0] = NIGHT + timedelta(hours=10)

    daemon.sleep = meanwhile
    record = daemon.run_chunk(campaign)
    assert record["event"] == "chunk_cancelled" and spawn.commands == []
    assert _usage(tmp_path)[-2:] == [
        ["QUEUE", "s3-ops", "daemon-soak"],
        ["CANCEL", "s3-ops", "daemon-soak"],  # closes its line, so nobody yields to it
    ]


# --- recovery at start ------------------------------------------------------------------------- #
def test_an_interrupted_chunk_is_closed_and_its_runs_recovered_at_start(tmp_path: Path) -> None:
    spawn = FakeBenchmark((0, {"run_id": "r1"}, 0.0), (0, {"error": "STALE_LEASE"}, 0.0))
    seen: list[tuple[str, datetime]] = []

    def orphans(campaign: d.Campaign, since: datetime) -> list[str]:
        seen.append((campaign.campaign_id, since))
        return ["11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"]

    daemon = _daemon(tmp_path, spawn, orphans=orphans)
    _write(daemon.root, _campaign(tmp_path, env_file="/repo/.env"))
    daemon.journal.append("chunk_start", chunk_id="abc", campaign_id="soak", pid=1)  # then a reboot
    summary = daemon.recover_at_boot()
    assert summary["interrupted"] == ["abc"]
    assert [r["run_id"][:2] for r in summary["runs"]] == ["11", "22"]
    assert summary["runs"][1]["error"] == "STALE_LEASE"  # another live owner: left alone
    assert spawn.commands[0][:7] == [
        "uv",
        "run",
        "--frozen",
        "--env-file",
        "/repo/.env",
        "scenelab",
        "recover-run",
    ]
    assert seen and seen[0][0] == "soak"
    assert d.interrupted_chunks(daemon.journal.read()) == []
    # A second start finds nothing left to recover.
    assert daemon.recover_at_boot()["interrupted"] == []


def test_status_reads_the_journal_only(tmp_path: Path) -> None:
    daemon = _daemon(tmp_path, FakeBenchmark((1, {"runs": 1, "remaining": 5}, 0.0)))
    _write(daemon.root, _campaign(tmp_path))
    daemon.run(max_chunks=1)
    report = d.status(daemon.root)
    assert report["campaigns"][0]["campaign_id"] == "soak"
    assert report["campaigns"][0]["last_chunk"]["remaining"] == 5
    assert report["running_chunk"] == [] and report["paused"] is False


def test_last_json_object_skips_log_lines() -> None:
    text = 'progress {not json}\n{\n  "runs": 3,\n  "remaining": 0\n}\n'
    assert d.last_json_object(text) == {"runs": 3, "remaining": 0}
    assert d.last_json_object("no json at all") is None


def test_a_chunk_killed_under_a_live_daemon_is_recovered_at_once(tmp_path: Path) -> None:
    """The driver dies (SIGKILL, the OOM killer) while the daemon lives: recover without a restart."""
    spawn = FakeBenchmark((-9, None, 0.0), (0, {"error": None}, 0.0))
    found: list[datetime] = []

    def orphans(campaign: d.Campaign, since: datetime) -> list[str]:
        found.append(since)
        return ["33333333-3333-3333-3333-333333333333"]

    daemon = _daemon(tmp_path, spawn, orphans=orphans)
    _write(daemon.root, _campaign(tmp_path))
    campaign = daemon.eligible(NIGHT)
    assert campaign is not None
    record = daemon.run_chunk(campaign)
    assert record["event"] == "chunk_end" and record["rc"] == -9
    recovery = [r for r in daemon.journal.read() if r["event"] == "chunk_recovery"]
    assert recovery and recovery[0]["runs"][0]["run_id"].startswith("3333")
    assert (
        spawn.commands[1][-5:-3] == ["scenelab", "recover-run"]
        or "recover-run" in spawn.commands[1]
    )
    start = next(r for r in daemon.journal.read() if r["event"] == "chunk_start")
    assert found == [datetime.fromisoformat(start["at"])]


# --- the X11 cookie of display :2 ---------------------------------------------------------------------


def test_the_vnc_display_gets_its_own_cookie_not_the_gnome_sessions(tmp_path: Path) -> None:
    """After the 18 Oct reboot every unit inherited the GNOME session's XAUTHORITY, which :2 refuses."""
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    inherited = {"PATH": "/usr/bin", "XAUTHORITY": "/run/user/1000/.mutter-Xwaylandauth.V8OAX3"}
    env = d.display_environment(inherited, ":2", home=tmp_path)
    assert env["DISPLAY"] == ":2" and env["XAUTHORITY"] == str(tmp_path / ".Xauthority")
    assert env["PATH"] == "/usr/bin" and inherited["XAUTHORITY"].endswith(
        "V8OAX3"
    )  # input untouched


def test_another_display_keeps_the_inherited_cookie_and_a_missing_file_changes_nothing(
    tmp_path: Path,
) -> None:
    inherited = {"XAUTHORITY": "/run/user/1000/.mutter-Xwaylandauth.X"}
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    assert (
        d.display_environment(inherited, ":0", home=tmp_path)["XAUTHORITY"]
        == inherited["XAUTHORITY"]
    )
    assert d.display_environment(inherited, ":0", home=tmp_path)["DISPLAY"] == ":0"
    empty = tmp_path / "empty"
    empty.mkdir()
    assert (
        d.display_environment(inherited, ":2", home=empty)["XAUTHORITY"] == inherited["XAUTHORITY"]
    )
    assert "XAUTHORITY" not in d.display_environment({}, ":2", home=empty)


def test_a_chunk_runs_with_the_cookie_of_its_display(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".Xauthority").write_text("cookie", encoding="utf-8")
    monkeypatch.setattr(d.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setenv("XAUTHORITY", "/run/user/1000/.mutter-Xwaylandauth.V8OAX3")
    campaign = d.Campaign.from_json(_campaign(tmp_path))
    daemon = object.__new__(d.Daemon)
    env = daemon._environment(campaign)
    assert env["DISPLAY"] == ":2" and env["XAUTHORITY"] == str(tmp_path / ".Xauthority")


# --- the display is opened before a chunk starts ------------------------------------------------------


def test_no_chunk_starts_on_a_display_that_will_not_open(tmp_path: Path) -> None:
    """Each launch on a display Unity cannot open is a recorded failure; the daemon asks first."""
    spawn = FakeBenchmark((0, {"runs": 2, "scheduled": 2, "remaining": 0}, 0.0))
    seen: list[tuple[str, dict[str, str]]] = []

    def refused(display: str, env: dict[str, str]) -> tuple[bool, str]:
        seen.append((display, env))
        return False, "Invalid MIT-MAGIC-COOKIE-1 key"

    daemon = _daemon(tmp_path, spawn, display_probe=refused)
    _write(daemon.root, _campaign(tmp_path))
    assert daemon.run(until_idle=True) == 0
    assert spawn.commands == []
    unavailable = [r for r in daemon.journal.read() if r["event"] == "display_unavailable"]
    assert len(unavailable) == 1
    assert unavailable[0]["display"] == ":2" and "MIT-MAGIC-COOKIE" in unavailable[0]["detail"]
    assert seen[0][1]["DISPLAY"] == ":2"  # the probe gets the environment the chunk would get
    assert (
        daemon.eligible(NIGHT) is not None
    )  # nothing was paused or lost: it can run once the display opens


def test_an_outage_is_journalled_once_and_the_campaign_resumes_when_the_display_returns(
    tmp_path: Path,
) -> None:
    spawn = FakeBenchmark((0, {"runs": 2, "scheduled": 2, "remaining": 0}, 0.0))
    answers = iter([(False, "down"), (False, "down"), (False, "down"), (True, "")])
    daemon = _daemon(tmp_path, spawn, display_probe=lambda display, env: next(answers))
    _write(daemon.root, _campaign(tmp_path))
    assert daemon.run(max_chunks=1) == 1  # three refusals, then the chunk
    events = _events(daemon)
    assert events.count("display_unavailable") == 1 and events.count("display_available") == 1
    assert (
        events.index("display_unavailable")
        < events.index("display_available")
        < events.index("chunk_start")
    )
    assert len(spawn.commands) == 1


def test_a_single_chunk_run_gives_up_on_a_display_that_will_not_open(tmp_path: Path) -> None:
    spawn = FakeBenchmark()
    daemon = _daemon(tmp_path, spawn, display_probe=lambda display, env: (False, "no display"))
    _write(daemon.root, _campaign(tmp_path))
    assert daemon.run(once=True) == 0 and spawn.commands == []
    assert "display_unavailable" in _events(daemon)


def test_probe_display_opens_the_display_with_the_given_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], dict[str, str]]] = []

    def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append((argv, kwargs["env"]))
        return subprocess.CompletedProcess(argv, 0, "name of display: :2\n" * 50, "")

    monkeypatch.setattr(d.subprocess, "run", run)
    assert d.probe_display(":2", {"XAUTHORITY": "/home/x/.Xauthority"}) == (True, "")
    assert calls == [(["xdpyinfo", "-display", ":2"], {"XAUTHORITY": "/home/x/.Xauthority"})]

    refused = subprocess.CompletedProcess([], 1, "", "Invalid MIT-MAGIC-COOKIE-1 key\n" + "x" * 500)
    monkeypatch.setattr(d.subprocess, "run", lambda argv, **kw: refused)
    ok, why = d.probe_display(":2", {})
    assert ok is False and why.startswith("Invalid MIT-MAGIC-COOKIE-1 key") and len(why) == 300

    def missing(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("xdpyinfo")

    monkeypatch.setattr(d.subprocess, "run", missing)
    assert (
        d.probe_display(":2", {})[0] is True
    )  # not installed: the display is not checked, not refused

    def slow(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(argv, 20)

    monkeypatch.setattr(d.subprocess, "run", slow)
    assert d.probe_display(":2", {})[0] is False


def test_only_the_run_command_checks_the_display() -> None:
    import argparse

    from scenelab.commands.daemon import make_daemon

    def args(action: str) -> argparse.Namespace:
        return argparse.Namespace(
            action=action,
            poll_seconds=60.0,
            lock_timeout_seconds=3600.0,
            stop_grace_seconds=600.0,
            database_url=None,
        )

    assert make_daemon(args("run"), Path("/nonexistent/daemon")).display_probe is d.probe_display
    assert make_daemon(args("recover"), Path("/nonexistent/daemon")).display_probe is None


# --- the stage 3 harness: "harness": "v2" (docs/stage3/campaign_v2.md) -------------------------------------------- #
def _v2(tmp_path: Path, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "campaign_id": "study1",
        "harness": "v2",
        "benchmark_args": [
            "--config",
            "config/campaigns/study1.json",
            "--out",
            "/data/scenelab-evidence/s1/raw",
        ],
    }
    return _campaign(tmp_path, **{**fields, **overrides})


def test_a_v2_campaign_runs_the_harness_with_the_daemons_lock_token(tmp_path: Path) -> None:
    from scenelab.contracts.v2.campaign import EXIT_ATTENTION, LOCK_HELD_ENV

    assert (d.LOCK_HELD_ENV, d.EXIT_ATTENTION) == (LOCK_HELD_ENV, EXIT_ATTENTION)
    campaign = d.Campaign.from_json(_v2(tmp_path))
    command = campaign.chunk_command("uv")
    assert command[-6:] == [*campaign.benchmark_args, "--max-runs", str(campaign.chunk_runs)]
    assert command[command.index("scenelab") + 1 : command.index("scenelab") + 3] == [
        "campaign-v2",
        "run",
    ]
    daemon = _daemon(tmp_path, FakeBenchmark())
    assert daemon._environment(campaign)[LOCK_HELD_ENV].startswith("daemon:")
    stage2 = d.Campaign.from_json(_campaign(tmp_path))
    assert (
        LOCK_HELD_ENV not in daemon._environment(stage2)
        and stage2.chunk_command("uv")[4] == "benchmark"
    )
    with pytest.raises(d.CampaignError, match="--config"):
        d.Campaign.from_json(_v2(tmp_path, benchmark_args=["--out", "x"]))
    with pytest.raises(d.CampaignError, match="harness"):
        d.Campaign.from_json(_campaign(tmp_path, harness="v3"))


@pytest.mark.parametrize("rc", [3, 1])  # exit 3, or an "attention" in the summary
def test_a_v2_chunks_attention_pauses_the_campaign_and_raises_attention(
    tmp_path: Path, rc: int
) -> None:
    spawn = FakeBenchmark(
        (rc, {"runs": 0, "remaining": 40, "attention": "the pinned shader cache is damaged"}, 0.0)
    )
    daemon = _daemon(tmp_path, spawn)
    _write(daemon.root, _v2(tmp_path), name="study1.json")
    assert daemon.run(until_idle=True) == 1
    events = _events(daemon)
    assert "campaign_attention" in events and "campaign_paused" in events
    assert "chunk_recovery" not in events  # the harness keeps its slot open; nothing to recover
    assert (
        "ATTENTION: the pinned shader cache is damaged"
        in (daemon.root / "paused" / "study1").read_text()
    )
    assert "study1 the pinned shader cache is damaged" in (daemon.root / "ATTENTION").read_text()
    assert (
        daemon.eligible(NIGHT) is None and len(spawn.commands) == 1
    )  # nothing more runs until the operator acts
