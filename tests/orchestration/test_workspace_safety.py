"""A watchdog can remove only owned, finished work with archived diagnostics."""

import json
import os
import sys
import time
import zipfile
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import update

from scenelab.orchestration.recovery import RecoveryManager
from scenelab.storage.models import JobRow
from scenelab.workers.unity_cli import prepare_workspace
from tests.orchestration.test_recovery_safety import _expired_job


def _owned(root, name="1234abcd", *, state="finished", job_id=None):
    path = root / name
    (path / "out").mkdir(parents=True)
    (path / "out" / "failure.log").write_bytes(b"keep diagnostic bytes")
    metadata = {
        "schema_version": "1.0",
        "owner": "scenelab",
        "workspace_id": name,
        "state": state,
        "pid": os.getpid(),
        "job_id": job_id,
        "updated_at": (datetime.now(UTC) - timedelta(hours=30)).isoformat(),
    }
    (path / ".scenelab-workspace.json").write_text(json.dumps(metadata), encoding="utf-8")
    old = time.time() - 30 * 3600
    os.utime(path, (old, old))
    return path


def test_cleanup_keeps_unknown_and_active_workspaces(tmp_path):
    root = tmp_path / "ws"
    active = _owned(root, state="active")
    unknown = _owned(root, "abcd1234")
    (unknown / ".scenelab-workspace.json").unlink()
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=root, diagnostics_root=tmp_path / "diagnostics"
    )
    assert set(report.retained) == {active.name, unknown.name}
    assert not report.removed and active.exists() and unknown.exists()


def test_active_workspace_retention_does_not_require_dev_psutil(tmp_path, monkeypatch):
    path = _owned(tmp_path / "ws", state="active")
    monkeypatch.setitem(sys.modules, "psutil", None)
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diag"
    )
    assert path.exists() and report.retained == [path.name]


def test_cleanup_archives_diagnostics_before_removing_finished_workspace(tmp_path):
    root = tmp_path / "ws"
    workspace = _owned(root)
    diagnostics = tmp_path / "diagnostics"
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=root, diagnostics_root=diagnostics
    )
    assert report.removed == [workspace.name] and not workspace.exists()
    archives = list(diagnostics.glob("*.zip"))
    assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as archive:
        assert archive.read("out/failure.log") == b"keep diagnostic bytes"
        assert ".scenelab-workspace.json" in archive.namelist()


def test_cleanup_preserves_job_owned_workspace_when_database_is_unavailable(tmp_path):
    path = _owned(tmp_path / "ws", job_id=str(uuid4()))
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diagnostics"
    )
    assert path.exists() and report.retained == [path.name]


def test_cleanup_archive_failure_preserves_workspace(tmp_path, monkeypatch):
    path = _owned(tmp_path / "ws")

    def denied(*args, **kwargs):
        raise OSError("locked")

    monkeypatch.setattr(zipfile.ZipFile, "write", denied)
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diagnostics"
    )
    assert path.exists() and report.failed == [path.name] and not report.removed


def test_unreadable_workspace_content_cannot_be_silently_dropped(tmp_path, monkeypatch):
    path = _owned(tmp_path / "ws")
    real_walk = os.walk

    def denied_walk(*args, **kwargs):
        if kwargs.get("topdown") is False:
            return real_walk(*args, **kwargs)
        if "onerror" in kwargs:
            kwargs["onerror"](PermissionError("cannot read diagnostics"))
        return iter(())

    monkeypatch.setattr(os, "walk", denied_walk)
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diag"
    )
    assert path.exists() and report.failed == [path.name]


@pytest.mark.parametrize("value", [-1, 0, True])
def test_cleanup_rejects_invalid_retention(tmp_path, value):
    with pytest.raises(ValueError):
        RecoveryManager(None).cleanup_workspaces(workspaces_root=tmp_path, retention_hours=value)
    with pytest.raises(ValueError):
        RecoveryManager(None).cleanup_raw_evidence(store=None, retention_days=value)


def test_workspace_preparation_records_active_ownership(tmp_path):
    template = tmp_path / "template"
    for name in ("Assets", "Packages", "ProjectSettings"):
        (template / name).mkdir(parents=True)
    workspace = prepare_workspace(
        template, spec_bytes=b"{}", episode_bytes=b"{}", var_root=tmp_path
    )
    metadata = json.loads((workspace.root / ".scenelab-workspace.json").read_text())
    assert metadata["workspace_id"] == workspace.root.name
    assert metadata["owner"] == "scenelab" and metadata["state"] == "active"
    assert metadata["pid"] == os.getpid()


def test_finished_marker_never_overrides_active_database_job(db_engine, run_repository, tmp_path):
    _run_view, job = _expired_job(db_engine, run_repository)
    path = _owned(tmp_path / "ws", job_id=str(job.job_id))
    manager = RecoveryManager(db_engine)
    report = manager.cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diag"
    )
    assert path.exists() and report.retained == [path.name]
    with db_engine.begin() as tx:
        tx.execute(update(JobRow).where(JobRow.id == job.job_id).values(status="FAILED"))
    report = manager.cleanup_workspaces(
        workspaces_root=path.parent, diagnostics_root=tmp_path / "diag"
    )
    assert not path.exists() and report.removed == [path.name]


def test_cleanup_does_not_starve_later_workspaces(tmp_path):
    unknown = _owned(tmp_path / "ws", "00000000", state="active")
    finished = _owned(unknown.parent, "ffffffff")
    manager = RecoveryManager(None)
    manager.cleanup_workspaces(
        workspaces_root=unknown.parent, diagnostics_root=tmp_path / "diag", max_items=1
    )
    report = manager.cleanup_workspaces(
        workspaces_root=unknown.parent, diagnostics_root=tmp_path / "diag", max_items=1
    )
    assert report.removed == [finished.name] and unknown.exists()
