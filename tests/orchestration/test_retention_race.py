"""Raw retention must exclude an in-flight job write (plan T17; hand-over audit 2026-10-07, item 1).

``commit_result`` verifies a job's content-addressed bytes, and ``fail_job`` publishes its diagnostic,
while holding only a row lock on the job. In that window the job has no manifest yet, and its lease can
lapse by the collector's clock, so retention sees neither a live lease nor a reference and would delete
bytes the open transaction is about to reference. Each test drives the production repository method and
runs one retention batch from inside its transaction.
"""

import threading
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import JobStatus
from scenelab.orchestration import leases
from scenelab.orchestration.leases import JobRepository
from scenelab.orchestration.recovery import RecoveryManager
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.storage.models import RunRow
from tests.orchestration.test_recovery_safety import _artifact
from tests.orchestration.test_scheduler import _run
from tests.workers import test_leases

job_env = test_leases.job_env


def _keys(manifest):
    return {ref.storage_key for ref in manifest.artifacts}


def _index_aged_copies(run_repository, keys):
    """A month-old failed run whose raw-artifact index already lists ``keys``.

    Captures are deterministic, so a later job produces identical bytes under the same keys.
    """
    old = _run(run_repository)
    with run_repository.sessions.begin() as tx:
        tx.get(RunRow, old.run_id).status = "FAILED"
        for key in sorted(keys):
            _artifact(tx, old.run_id, key, days=30)


def _collect(db_engine, store, jobs):
    """One retention batch, run as the watchdog would once the job's lease has lapsed."""
    lapsed = datetime.now(UTC) + timedelta(seconds=jobs.lease_seconds + 5)
    return RecoveryManager(db_engine).cleanup_raw_evidence(store=store, now=lapsed)


def _prepared(job_env, run_repository, tmp_path, store=None):
    spec, _run_view, job, jobs = job_env
    lease = jobs.claim_job(job.job_id, "unity-01", "claim-retention-race")
    store = store or InMemoryArtifactStore()
    manifest = test_leases._manifest(tmp_path, spec, job, lease, store)
    _index_aged_copies(run_repository, _keys(manifest))
    return job, jobs, lease, store, manifest


def test_retention_cannot_delete_bytes_while_a_commit_is_verifying(
    job_env, db_engine, run_repository, tmp_path, monkeypatch
):
    job, jobs, lease, store, manifest = _prepared(job_env, run_repository, tmp_path)
    keys = _keys(manifest)
    collected = []
    verify = leases.verify_manifest

    def verify_then_collect(*args, **kwargs):
        report = verify(*args, **kwargs)  # every byte has been read; the commit is still open
        collected.append(_collect(db_engine, store, jobs))
        return report

    monkeypatch.setattr(leases, "verify_manifest", verify_then_collect)
    committed = jobs.commit_result(
        job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
    )
    missing = sorted(key for key in keys if not store.exists(key))
    assert committed.status is JobStatus.SUCCEEDED
    assert not missing, f"the commit succeeded but {len(missing)} of {len(keys)} keys are missing"
    assert collected == [0], "retention must defer while a job write is open"
    # Once committed, the manifest is the reference that protects the bytes.
    _collect(db_engine, store, jobs)
    assert all(store.exists(key) for key in keys)


def test_retention_cannot_delete_bytes_while_a_diagnostic_is_being_published(
    job_env, db_engine, run_repository, tmp_path, monkeypatch
):
    job, jobs, lease, store, diagnostic = _prepared(job_env, run_repository, tmp_path)
    keys = _keys(diagnostic)
    collected = []
    now = JobRepository._now

    def now_then_collect(tx):
        moment = now(tx)  # the one lease check has passed; the transaction publishes next
        if not collected:
            collected.append(_collect(db_engine, store, jobs))
        return moment

    monkeypatch.setattr(JobRepository, "_now", staticmethod(now_then_collect))
    failed = jobs.fail_job(
        job.job_id,
        "unity-01",
        lease.attempt,
        lease.fencing_token,
        error_code=ErrorCode.UNITY_TEST_FAILURE,
        diagnostic_manifest=diagnostic,
    )
    missing = sorted(key for key in keys if not store.exists(key))
    assert failed.manifest_sha256 == diagnostic.sha256()
    assert not missing, f"the diagnostic was published but {len(missing)} keys are missing"
    assert collected == [0], "retention must defer while a job write is open"


def test_retention_defers_while_any_job_write_holds_the_row_lock(
    job_env, db_engine, run_repository, tmp_path
):
    """Claim, heartbeat, commit, fail and reap all start with ``SELECT ... FOR UPDATE`` on the job."""
    job, jobs, _lease, store, manifest = _prepared(job_env, run_repository, tmp_path)
    keys = _keys(manifest)
    with db_engine.begin() as writer:
        writer.execute(text("SELECT id FROM jobs WHERE id = :id FOR UPDATE"), {"id": job.job_id})
        assert _collect(db_engine, store, jobs) == 0
        assert all(store.exists(key) for key in keys)
    # The deferral is not a stuck state: with the writer gone, the same batch runs.
    assert _collect(db_engine, store, jobs) == len(keys)
    assert store.keys() == []


class _SlowStore(InMemoryArtifactStore):
    """Pauses inside the first delete, as a slow object store would, so the batch stays open."""

    def __init__(self):
        super().__init__()
        self.deleting = threading.Event()
        self.resume = threading.Event()

    def delete(self, key):
        super().delete(key)
        self.deleting.set()
        assert self.resume.wait(30), "the test never resumed the retention batch"


def test_a_commit_cannot_start_while_a_retention_batch_is_open(
    job_env, db_engine, run_repository, tmp_path
):
    """The other order: a commit that verified bytes mid-batch could lose them before it commits."""
    store = _SlowStore()
    job, jobs, lease, _store, manifest = _prepared(job_env, run_repository, tmp_path, store)
    batch = threading.Thread(target=_collect, args=(db_engine, store, jobs), daemon=True)
    outcome = []
    committed = threading.Event()

    def commit():
        try:
            outcome.append(
                jobs.commit_result(
                    job.job_id,
                    "unity-01",
                    lease.attempt,
                    lease.fencing_token,
                    manifest,
                    StoreReader(store),
                )
            )
        except SceneLabError as exc:
            outcome.append(exc)
        committed.set()

    writer = threading.Thread(target=commit, daemon=True)
    try:
        batch.start()
        assert store.deleting.wait(30), "the retention batch never started deleting"
        writer.start()
        assert not committed.wait(1.0), "a commit ran while a retention batch was open"
    finally:
        store.resume.set()
    batch.join(30)
    writer.join(30)
    assert committed.is_set() and not batch.is_alive()
    # The commit then verified what the batch left behind, so nothing was committed.
    assert isinstance(outcome[0], SceneLabError)
    assert outcome[0].code == ErrorCode.ARTIFACT_INVALID
    assert jobs.get_job(job.job_id).manifest_id is None


def test_a_commit_fails_closed_when_retention_won_the_race(
    job_env, db_engine, run_repository, tmp_path
):
    """Retention first, commit second: verification reads the bytes, so nothing is committed."""
    job, jobs, lease, store, manifest = _prepared(job_env, run_repository, tmp_path)
    assert _collect(db_engine, store, jobs) == len(_keys(manifest))
    with pytest.raises(SceneLabError) as caught:
        jobs.commit_result(
            job.job_id, "unity-01", lease.attempt, lease.fencing_token, manifest, StoreReader(store)
        )
    assert caught.value.code == ErrorCode.ARTIFACT_INVALID
    view = jobs.get_job(job.job_id)
    assert view.status is JobStatus.RUNNING and view.manifest_id is None
