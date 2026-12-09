"""The daemon end to end, offline: real ``scenelab benchmark`` chunks against the disposable database.

The chunk command is the real one (simulated executor, offline model, no Unity and no spend), launched
through a stand-in for ``uv run`` so the test uses this environment. Then the integrity report reads
the campaign, and the boot-recovery query finds a run that never reached a terminal state.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from scenelab.eval.harness import ENGINEERING_SUITE
from scenelab.ops import daemon as d
from scenelab.ops import integrity as i

pytestmark = [
    pytest.mark.skipif(sys.platform == "win32", reason="the daemon runs on the Linux worker"),
    pytest.mark.slow,  # about 13 s: two real offline benchmark chunks
]


def _uv_stand_in(tmp_path: Path) -> str:
    """``uv run --frozen [--env-file F] scenelab ARGS`` -> ``scenelab ARGS`` in this interpreter."""
    shim = tmp_path / "uv"
    shim.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "assert args[:2] == ['run', '--frozen'], args\n"
        "args = args[2:]\n"
        "if args[:1] == ['--env-file']:\n"
        "    args = args[2:]\n"
        "assert args[0] == 'scenelab', args\n"
        "from scenelab.cli import main\n"
        "raise SystemExit(main(args[1:]))\n",
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return str(shim)


def test_the_daemon_drives_benchmark_chunks_to_completion(db_engine, tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("DATABASE_URL", db_engine.test_database_url)
    root = tmp_path / "daemon"
    (root / "campaigns").mkdir(parents=True)
    campaign = {
        "campaign_id": "offline-soak",
        "checkout": str(tmp_path),
        "chunk_runs": 1,
        "benchmark_args": [
            "--suite",
            str(ENGINEERING_SUITE),
            "--cases",
            "eng-clean-reference",
            "--conditions",
            "A,B",
            "--replicates",
            "1",
            "--out",
            "out",
            "--keep-evidence",
        ],
    }
    (root / "campaigns" / "offline-soak.json").write_text(json.dumps(campaign), encoding="utf-8")
    daemon = d.Daemon(
        root=root,
        uv=_uv_stand_in(tmp_path),
        poll_s=0.01,
        lock_timeout_s=30,
        lock_poll_s=0.05,
        wait_poll_s=0.05,
        lock_root=tmp_path / "state",
        orphans=d.database_orphans(db_engine.test_database_url),
        sleep=lambda _: None,
    )
    started = datetime.now().astimezone() - timedelta(minutes=1)
    assert daemon.run(until_idle=True) == 2  # two slots, one per chunk
    ends = [r for r in daemon.journal.read() if r["event"] == "chunk_end"]
    assert [(r["rc"], r["runs"], r["remaining"]) for r in ends] == [(1, 1, 1), (0, 2, 0)]
    assert "campaign_complete" in [r["event"] for r in daemon.journal.read()]
    ledger = (tmp_path / "out" / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(ledger) == 3  # the header and two slots

    # The integrity report reads the campaign pooled and outcome-blind.
    options = i.IntegrityOptions(
        since=started,
        until=datetime.now().astimezone() + timedelta(minutes=1),
        check_worker=False,
        disks=(str(tmp_path),),
        run=lambda argv: (127, "not on the worker"),
    )
    report = i.build_integrity_report(options, daemon)
    section = report["campaigns"][0]
    assert section["rows_in_window"] == 2 and section["crash_rate"] == 0.0
    assert set(section["job_seconds_by_condition"]) <= {"A", "B"}
    assert report["daemon"]["chunks_ended"] == 2 and report["daemon"]["verdict"] == "pass"
    assert "accepted" not in json.dumps(report)
    run_ids = [json.loads(line)["result"]["run_id"] for line in ledger[1:]]
    evidence = i.verify_job_evidence(db_engine.test_database_url, run_ids)
    assert evidence["verdict"] == "pass" and evidence["jobs_checked"] > 0, evidence
    # One flipped byte in the kept store is found.
    victim = next(p for p in sorted((tmp_path / "out" / "store").rglob("*")) if p.is_file())
    victim.write_bytes(b"x" + victim.read_bytes()[1:])
    broken = i.verify_job_evidence(db_engine.test_database_url, run_ids)
    assert broken["verdict"] == "fail" and broken["failures"]

    # Both runs are terminal, so a boot recovery finds nothing; a run left CREATED is found.
    finder = d.database_orphans(db_engine.test_database_url)
    loaded = d.Campaign.from_json(campaign)
    assert finder(loaded, started) == []
    from scenelab.contracts.runs import Caller, CallerRole, RunRequest
    from scenelab.storage.repository import RunRepository

    view = RunRepository(db_engine).create_run(
        RunRequest(
            prompt="a straight pipe 20 metres long",
            benchmark_fixture="pipe20",
            condition="A",
            seed=11,
        ),
        Caller(caller_id="operator", role=CallerRole.OPERATOR),
        "daemon-orphan-test",
    )
    assert finder(loaded, started) == [str(view.run_id)]
