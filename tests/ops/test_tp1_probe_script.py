"""``scripts/tp1_timing_probe.py`` end to end with a stand-in executor (S3-B03): no Unity, no GPU.

The real batch holds the one worker for about half an hour, so a bug after its first job would waste the
slot. This drives ``main`` with an executor that records phases and writes timestamped logs the way the
real one does, and reads back what a probe commits.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from scenelab.ops import worker_lock as worker_lock_module
from scenelab.workers.phases import PhaseRecorder

REPO = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "tp1_timing_probe", REPO / "scripts" / "tp1_timing_probe.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class FakeExecutor:
    """Records the phases and notes a real ``UnityExecutor`` would, and leaves timestamped logs."""

    timestamps = False
    phases: PhaseRecorder | None = None

    def __init__(self, *_: Any, **__: Any) -> None:
        self.lock = SimpleNamespace(
            sha256=lambda: "l" * 64, template_sha256="t" * 64, editor_version="6000.3.25f1"
        )
        self.fail_next = False

    def execute(self, job, spec, episode, out_dir: Path, *, store, worker_id):
        assert self.timestamps is True and self.phases is not None
        phases = self.phases
        out_dir.mkdir(parents=True)
        with phases.phase("workspace_prepare"):
            time.sleep(0.01)
        launches = []
        for stage, log in (("build", "editor.log"), ("editmode", "editmode.log")):
            with phases.phase(f"launch:{stage}"):
                spawn = datetime.now(UTC)
                time.sleep(0.05)
                lines = [
                    f"{_stamp(spawn + timedelta(seconds=0.010))}|0x1|Initialize engine version: 6000.3.25f1",
                    f"{_stamp(spawn + timedelta(seconds=0.040))}|0x1|[Physics::Module] Cleanup current backend.",
                ]
                (out_dir / log).write_text("\n".join(lines) + "\n", encoding="utf-8")
            launches.append(
                {
                    "stage": stage,
                    "exit_code": 0,
                    "started_at": spawn.isoformat(timespec="microseconds"),
                    "seconds": 0.05,
                    "log": f"{stage}.process.log",
                }
            )
        phases.notes["launches"] = launches
        with phases.phase("probe:workspace_bytes"):
            phases.notes["workspace_bytes_before_cleanup"] = {"bytes": 1000, "files": 10}
            phases.notes["workspace_library_bytes"] = {"bytes": 900, "files": 9}
            phases.notes["workspace_out_bytes"] = {"bytes": 100, "files": 2}
        (out_dir / "frames.json").write_text("{}", encoding="utf-8")
        return SimpleNamespace(
            manifest=None if self.fail_next else object(),
            stages=[{"stage": "build", "exit_code": 0}, {"stage": "editmode", "exit_code": 0}],
            capture_valid=True,
        )


def test_the_probe_writes_a_timing_json_per_job_and_a_summary(tmp_path, monkeypatch) -> None:
    module = _load()
    monkeypatch.setattr(module, "UnityExecutor", FakeExecutor)

    @contextlib.contextmanager
    def no_lock(lane, purpose, **_):
        hold = worker_lock_module.LockHold(lane, purpose, waited_s=0.0)
        yield hold

    monkeypatch.setattr(module, "worker_lock", no_lock)
    monkeypatch.setattr(module.tp1, "gpu_state", lambda: {"temperature.gpu": "50"})
    out, raw = tmp_path / "out", tmp_path / "raw"

    code = module.main(
        ["--out", str(out), "--raw", str(raw), "--jobs", "2", "--warmup", "1", "--seeds", "11,22"]
    )

    assert code == 0
    assert sorted(path.name for path in out.iterdir()) == [
        "job-01",
        "job-02",
        "summary.json",
        "warmup-01",
    ]
    first = json.loads((out / "job-01" / "timing.json").read_text(encoding="utf-8"))
    assert first["role"] == "measured" and first["ok"] is True and first["timestamps_flag"] is True
    assert first["episode_seed"] == 11
    assert [p["name"] for p in first["phases"]] == [
        "workspace_prepare",
        "launch:build",
        "launch:editmode",
        "probe:workspace_bytes",
    ]
    assert set(first["launch_details"]) == {"build", "editmode"}
    assert first["launch_details"]["build"]["segments"]["startup"] > 0
    assert first["explained_coarse"]["share"] > 0.9
    assert 0.0 <= first["explained_fine"]["share"] <= 1.0
    assert first["bytes"]["workspace_library_bytes"] == {"bytes": 900, "files": 9}
    assert first["bytes"]["evidence_out"]["files"] >= 3
    assert first["gpu_before"] == {"temperature.gpu": "50"}
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["jobs"] == {"measured_ok": 2, "failed": 0, "warmup": 1}
    assert summary["wall_seconds"]["n"] == 2
    assert set(summary["acceptance"]) >= {"coarse_met", "fine_met", "met", "fine_share_min"}
    assert (raw / "job-02" / "out" / "editor.log").is_file()
    # Evidence is never overwritten: a second run into the same directories refuses.
    assert module.main(["--out", str(out), "--raw", str(raw), "--jobs", "1"]) == 2


def test_a_failed_job_is_recorded_retried_and_does_not_count(tmp_path, monkeypatch) -> None:
    module = _load()

    class Flaky(FakeExecutor):
        calls = 0

        def execute(self, *args, **kwargs):
            type(self).calls += 1
            self.fail_next = type(self).calls == 1  # the first measured attempt yields no manifest
            return super().execute(*args, **kwargs)

    monkeypatch.setattr(module, "UnityExecutor", Flaky)

    @contextlib.contextmanager
    def no_lock(lane, purpose, **_):
        yield worker_lock_module.LockHold(lane, purpose, waited_s=0.0)

    monkeypatch.setattr(module, "worker_lock", no_lock)
    monkeypatch.setattr(module.tp1, "gpu_state", lambda: None)
    out = tmp_path / "out"

    code = module.main(
        ["--out", str(out), "--raw", str(tmp_path / "raw"), "--jobs", "1", "--warmup", "0"]
    )

    assert code == 0
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["jobs"] == {"measured_ok": 1, "failed": 1, "warmup": 0}
    assert json.loads((out / "job-01" / "timing.json").read_text(encoding="utf-8"))["ok"] is False
    assert json.loads((out / "job-02" / "timing.json").read_text(encoding="utf-8"))["ok"] is True


def test_dry_run_checks_the_fixture_and_touches_nothing(tmp_path, capsys) -> None:
    module = _load()
    assert (
        module.main(["--out", str(tmp_path / "o"), "--raw", str(tmp_path / "r"), "--dry-run"]) == 0
    )
    assert json.loads(capsys.readouterr().out)["jobs"] == 10
    assert not (tmp_path / "o").exists()


def test_the_script_documents_how_it_is_queued() -> None:
    text = (REPO / "scripts" / "tp1_timing_probe.py").read_text(encoding="utf-8")
    assert "systemd-run --user --unit=s3-ops-tp1-r1" in text
