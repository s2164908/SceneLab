"""A restarted driver and collector must use the run's recorded local artifact root."""

from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from scenelab.contracts.errors import SceneLabError
from scenelab.orchestration.pipeline import pipeline_for_tests
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.storage.artifacts import LocalArtifactStore
from scenelab.storage.models import RunRow
from tests.orchestration.test_manifest_retention import _committed, _month_later
from tests.orchestration.test_scheduler import _run
from tests.workers import test_leases

job_env = test_leases.job_env


def test_driver_records_canonical_store_and_refuses_a_changed_root(
    db_engine, run_repository, tmp_path
):
    run = _run(run_repository)
    root = tmp_path / "out" / "store"
    driver = pipeline_for_tests(db_engine, None, store=LocalArtifactStore(root))
    with driver.owning(run.run_id), Session(db_engine) as tx:
        assert getattr(tx.get(RunRow, run.run_id), "artifact_store_root", None) == str(
            root.resolve()
        )
    restarted = pipeline_for_tests(db_engine, None, store=LocalArtifactStore(root / ".." / "store"))
    with restarted.owning(run.run_id):
        pass
    wrong = pipeline_for_tests(db_engine, None, store=LocalArtifactStore(tmp_path / "wrong"))
    with pytest.raises(SceneLabError, match="store"), wrong.owning(run.run_id):
        pytest.fail("the driver must stop before writing into another store")


def test_default_retention_uses_recorded_root_after_driver_restart(
    job_env, db_engine, tmp_path, monkeypatch
):
    run, _job, _jobs, memory, manifest = _committed(job_env, tmp_path)
    local = LocalArtifactStore(tmp_path / "custom-output" / "store")
    for key in memory.keys():  # noqa: SIM118 - artifact stores are not iterable mappings
        local.put(key, memory.get(key))
    driver = pipeline_for_tests(db_engine, None, store=local)
    with driver.owning(run.run_id):
        pass
    monkeypatch.setenv("SCENELAB_VAR_DIR", str(tmp_path / "unrelated-default"))
    with db_engine.begin() as tx:
        tx.execute(update(RunRow).where(RunRow.id == run.run_id).values(status="FAILED"))
    assert RecoveryManager(db_engine).cleanup_raw_evidence(now=_month_later()) == len(
        {ref.storage_key for ref in manifest.artifacts}
    )
    assert not any(local.exists(ref.storage_key) for ref in manifest.artifacts)
    with db_engine.connect() as tx:
        assert Path(tx.scalar(select(RunRow.artifact_store_root))).is_absolute()
