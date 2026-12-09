"""Retention must not recreate a deleted run store while expiring its metadata."""

from pathlib import Path

import pytest
from sqlalchemy import select, update

from scenelab.orchestration.recovery import RecoveryManager
from scenelab.storage.models import ArtifactRow, JobRow, RunRow
from tests.orchestration.test_manifest_retention import _committed, _error_only, _month_later
from tests.orchestration.test_recovery_safety import _artifact
from tests.orchestration.test_scheduler import _run
from tests.workers import test_leases

job_env = test_leases.job_env


def _deleted_root(tmp_path: Path) -> Path:
    root = tmp_path / "removed-store"
    root.mkdir()
    root.rmdir()
    return root


def test_deleted_root_expires_failed_index_metadata_and_preserves_accepted_rows(
    db_engine, run_repository, tmp_path
):
    failed, accepted = _run(run_repository), _run(run_repository)
    root = _deleted_root(tmp_path)
    with run_repository.sessions.begin() as tx:
        for run, status in [(failed, "FAILED"), (accepted, "ACCEPTED")]:
            row = tx.get(RunRow, run.run_id)
            row.status = status
            row.artifact_store_root = str(root)
        _artifact(tx, failed.run_id, "unshared")
        _artifact(tx, failed.run_id, "shared")
        _artifact(tx, accepted.run_id, "shared")

    assert RecoveryManager(db_engine).cleanup_raw_evidence() == 2
    assert not root.exists(), "retention recreated the run's deleted artifact directory"
    with run_repository.sessions() as tx:
        rows = list(tx.scalars(select(ArtifactRow)))
        assert len(rows) == 1
        assert rows[0].run_id == accepted.run_id
        assert rows[0].storage_key == "shared"
        assert tx.get(RunRow, failed.run_id).artifact_store_root == str(root)


@pytest.mark.parametrize("registry", ["manifest", "error"])
def test_deleted_root_keeps_job_evidence_metadata_without_creating_a_store(
    job_env, db_engine, tmp_path, registry
):
    run, job, _jobs, _store, manifest = _committed(job_env, tmp_path)
    if registry == "error":
        _error_only(db_engine, job.job_id, manifest)
    root = _deleted_root(tmp_path)
    with db_engine.begin() as tx:
        tx.execute(
            update(RunRow)
            .where(RunRow.id == run.run_id)
            .values(status="FAILED", artifact_store_root=str(root))
        )
        before = tx.execute(
            select(JobRow.manifest_json, JobRow.error_json).where(JobRow.id == job.job_id)
        ).one()

    assert RecoveryManager(db_engine).cleanup_raw_evidence(now=_month_later()) == 0
    assert not root.exists(), "retention recreated the run's deleted artifact directory"
    with db_engine.connect() as tx:
        after = tx.execute(
            select(JobRow.manifest_json, JobRow.error_json).where(JobRow.id == job.job_id)
        ).one()
        assert after == before
