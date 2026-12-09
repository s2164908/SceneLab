"""Worker job HTTP surface: claim, heartbeat, permits and fenced commit (plan T05)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
from scenelab.contracts.evidence import ExecutionJob, JobKind, JobStatus
from scenelab.contracts.runs import BudgetLimits, Caller, CallerRole, RunRequest
from scenelab.contracts.scene import validate_scene
from scenelab.evidence.manifest import build_manifest, hardware_profile
from scenelab.orchestration.leases import JobRepository
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from scenelab.workers.runtime import RuntimeLock
from tests.evidence.support import write_capture
from tests.trace_support import trace_file

WORKER = {"Authorization": "Bearer worker-test-token-123456"}
N8N = {"Authorization": "Bearer n8n-test-token-123456"}


def _lock() -> RuntimeLock:
    return RuntimeLock(
        editor_version="6000.3.999f1",
        editor_path=Path("C:/test/Unity.exe"),
        editor_sha256="a" * 64,
        host_os="Windows",
        gpu_name="TEST GPU",
        gpu_driver_version="1.2.3",
        urp_version="99.8.7",
        test_framework_version="99.8.6",
        packages_lock_sha256="b" * 64,
        template_path=Path("C:/test/template"),
        template_sha256="c" * 64,
        render_mode="gpu",
        licence_mode="personal",
        concurrent_worker_allowance=1,
    )


@pytest.fixture()
def worker_client(db_engine, run_repository):  # type: ignore[no-untyped-def]
    from scenelab.api.auth import TokenAuth
    from scenelab.main import create_app

    spec = validate_scene(
        json.loads(
            (Path(__file__).resolve().parents[2] / "fixtures" / "scenes" / "pipe20.json").read_text(
                encoding="utf-8"
            )
        )
    )
    run = run_repository.create_run(
        RunRequest(
            prompt="worker http test",
            benchmark_fixture="pipe20",
            condition="B",
            seed=11,
            budget=BudgetLimits(),
        ),
        Caller(caller_id="n8n", role=CallerRole.N8N),
        "http-1",
    )
    with run_repository.transaction() as tx:
        candidate = run_repository.create_candidate(tx, run.run_id, None, spec, None, "http-c1")
    with db_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO workers (id, hardware_profile, enabled, capabilities) "
                "VALUES ('unity-01', '{}'::jsonb, true, '{}'::jsonb) "
                "ON CONFLICT (id) DO UPDATE SET enabled = true"
            )
        )
    jobs = JobRepository(db_engine)
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=run.run_id,
        candidate_id=candidate.candidate_id,
        candidate_snapshot_sha256=spec.sha256(),
        kind=JobKind.REFERENCE,
        seed=11,
        attempt=1,
        status=JobStatus.READY,
    )
    with jobs.transaction() as tx:
        jobs.create_job(tx, job)
    store = InMemoryArtifactStore()
    auth = TokenAuth(
        {
            "worker-test-token-123456": Caller(caller_id="worker-test", role="worker"),
            "n8n-test-token-123456": Caller(caller_id="n8n", role="n8n"),
        }
    )
    with TestClient(
        create_app(
            repository=run_repository,
            auth=auth,
            jobs=jobs,
            artifact_store=store,
            artifact_reader=StoreReader(store),
        )
    ) as client:
        yield client, spec, job, jobs, store


def _manifest(tmp_path, spec, job, lease, store):  # type: ignore[no-untyped-def]
    capture = write_capture(tmp_path / "capture", seed=job.seed)
    now = datetime.now(UTC)
    current = job.model_copy(
        update={
            "attempt": lease["attempt"],
            "fencing_token": lease["fencing_token"],
            "status": JobStatus.RUNNING,
        }
    )
    return build_manifest(
        capture,
        spec=spec,
        episode=make_episode_inputs(spec, EPISODE_V1, job.seed),
        job=current,
        worker_id="unity-01",
        template_sha256="c" * 64,
        runtime_lock_sha256=_lock().sha256(),
        hardware=hardware_profile(_lock(), graphics_api="Direct3D11"),
        started_at=now,
        finished_at=now + timedelta(minutes=3),
        store=store,
    )


def test_worker_claim_heartbeat_and_commit_over_http(worker_client, tmp_path):
    client, spec, job, _jobs, store = worker_client
    traces: list[dict[str, object]] = []

    def call(method: str, path: str, *, headers: dict[str, str], payload: dict[str, object]):
        response = client.request(method, path, headers=headers, json=payload)
        try:
            body = response.json()
        except ValueError:  # pragma: no cover - non-JSON error page
            body = response.text
        traces.append(
            {
                "method": method,
                "path": path,
                "authorization": "Bearer <redacted>",
                "status": response.status_code,
                "request": payload,
                "response": body,
            }
        )
        return response

    assert call("POST", f"/v1/jobs/{job.job_id}/claim", headers=N8N, payload={}).status_code == 403
    claim = call(
        "POST",
        f"/v1/jobs/{job.job_id}/claim",
        headers=WORKER,
        payload={"worker_id": "unity-01", "claim_id": "c1"},
    )
    assert claim.status_code == 200, claim.text
    lease = claim.json()
    assert lease["attempt"] == 1 and lease["fencing_token"] == 1
    assert lease["snapshot"]["spec_sha256"] == spec.sha256()
    heartbeat = call(
        "POST",
        f"/v1/jobs/{job.job_id}/heartbeat",
        headers=WORKER,
        payload={"worker_id": "unity-01", "attempt": 1, "fencing_token": 1},
    )
    assert heartbeat.status_code == 200
    manifest = _manifest(tmp_path, spec, job, lease, store)
    commit_body = {
        "worker_id": "unity-01",
        "attempt": 1,
        "fencing_token": 1,
        "manifest": manifest.model_dump(mode="json"),
    }
    commit = call(
        "POST",
        f"/v1/jobs/{job.job_id}/commit",
        headers=WORKER,
        payload=commit_body,
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["status"] == "SUCCEEDED"
    assert commit.json()["manifest_sha256"] == manifest.sha256()
    late = call("POST", f"/v1/jobs/{job.job_id}/commit", headers=WORKER, payload=commit_body)
    assert late.status_code == 409
    assert late.json()["code"] == "STALE_LEASE"
    traces_path = trace_file("leases/http-traces.json", tmp_path)
    traces_path.write_text(
        json.dumps({"exchanges": traces}, indent=2, sort_keys=True) + "\n",
        newline="\n",
        encoding="utf-8",
    )


def test_upload_permits_require_a_leased_job(worker_client):
    client, _spec, job, jobs, _store = worker_client
    request = {
        "kind": "mask",
        "logical_name": "frames/chase_t0_mask.png",
        "size_bytes": 4,
        "content_sha256": "d" * 64,
        "mime_type": "image/png",
    }
    before = client.post(
        f"/v1/jobs/{job.job_id}/uploads/permit",
        headers=WORKER,
        json={"worker_id": "unity-01", "request": request},
    )
    assert before.status_code == 409 and before.json()["code"] == "JOB_NOT_READY"
    jobs.claim_job(job.job_id, "unity-01", "c1")
    after = client.post(
        f"/v1/jobs/{job.job_id}/uploads/permit",
        headers=WORKER,
        json={"worker_id": "unity-01", "request": request},
    )
    assert after.status_code == 200, after.text
    permit = after.json()
    assert permit["storage_key"].startswith("cas/sha256/dd/")
    assert permit["max_bytes"] == 4
