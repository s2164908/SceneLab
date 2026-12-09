"""Manifest construction and independent verification tests (plan T05, synthetic bytes)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from PIL import Image

from scenelab.contracts.evidence import HardwareProfile, MaskLabel
from scenelab.evidence.manifest import build_manifest
from scenelab.evidence.metrics import calculate_metrics
from scenelab.evidence.verify import evaluate_hard_gates, verify_manifest
from scenelab.storage.artifacts import InMemoryArtifactStore, StoreReader
from tests.evidence.support import reference_job, spec_and_episode, write_capture


def _build(tmp_path, **kwargs):  # type: ignore[no-untyped-def]
    spec, episode = spec_and_episode()
    job = reference_job(spec)
    capture = write_capture(tmp_path / "capture", **kwargs)
    store = InMemoryArtifactStore()
    now = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)
    manifest = build_manifest(
        capture,
        spec=spec,
        episode=episode,
        job=job,
        worker_id="test-worker",
        template_sha256="a" * 64,
        runtime_lock_sha256="b" * 64,
        hardware=HardwareProfile(
            os="Windows",
            cpu="test-cpu",
            gpu_name="TEST GPU",
            gpu_driver="1.2.3",
            graphics_api="Direct3D11",
            unity_version="6000.3.25f1",
        ),
        started_at=now,
        finished_at=now + timedelta(minutes=3),
        store=store,
    )
    return manifest, job, store, capture


def test_manifest_verifies_and_hard_gates_pass(tmp_path):
    manifest, job, store, _ = _build(tmp_path)
    reader = StoreReader(store)
    report = verify_manifest(manifest, job, reader)
    assert report.ok, report.failures
    gates = evaluate_hard_gates(manifest, reader)
    assert gates.valid, [check for check in gates.checks if not check.passed]
    metrics = calculate_metrics(manifest, reader)
    assert metrics.luminance is not None and metrics.luminance.measurable
    assert metrics.luminance.exit_mid_ratio == pytest.approx(12.0, rel=1e-6)
    assert metrics.luminance.near_mid_ratio == pytest.approx(4.0, rel=1e-6)


def test_verifier_rejects_wrong_seed_and_late_token(tmp_path):
    manifest, job, store, _ = _build(tmp_path)
    reader = StoreReader(store)
    wrong_seed = job.model_copy(update={"seed": 12})
    report = verify_manifest(manifest, wrong_seed, reader)
    assert not report.ok
    assert "wrong_seed" in {failure.code for failure in report.failures}
    stale = job.model_copy(update={"fencing_token": 2})
    report2 = verify_manifest(manifest, stale, reader)
    assert "stale_fencing_token" in {failure.code for failure in report2.failures}


def test_verifier_rejects_unreadable_or_corrupt_artifacts(tmp_path):
    manifest, job, store, _ = _build(tmp_path)
    victim = manifest.artifacts[0]
    store.corrupt(victim.storage_key, b"corrupted")
    report = verify_manifest(manifest, job, StoreReader(store))
    assert not report.ok
    assert "artifact_unreadable" in {failure.code for failure in report.failures}


def test_verifier_rejects_bad_mask_dimensions_and_empty_playmode(tmp_path):
    manifest, job, store, _capture = _build(tmp_path)
    spec_mask = manifest.frames[0].mask_artifact_id
    ref = manifest.artifact(spec_mask)
    assert ref is not None
    key = ref.storage_key
    small = Image.fromarray(np.zeros((360, 640), dtype=np.uint8), mode="L")
    import io

    buffer = io.BytesIO()
    small.save(buffer, format="PNG")
    store.corrupt(key, buffer.getvalue())
    report = verify_manifest(manifest, job, StoreReader(store))
    assert not report.ok

    manifest2, job2, store2, _ = _build(tmp_path / "second", playmode_cases=0)
    report2 = verify_manifest(manifest2, job2, StoreReader(store2))
    assert not report2.ok
    assert "xml_no_tests" in {failure.code for failure in report2.failures}


@pytest.mark.parametrize("label", [int(value) for value in MaskLabel])
def test_verifier_accepts_every_contract_mask_label(tmp_path, label):
    """SUPPORT_DECK (6) is a real capture label; the verifier's set is the contract's, not a copy."""
    manifest, job, store, _ = _build(tmp_path, mask_value=label, interior_regions=False)
    report = verify_manifest(manifest, job, StoreReader(store))
    assert "mask_labels" not in {failure.code for failure in report.failures}, report.failures


def test_verifier_rejects_a_mask_label_outside_the_contract(tmp_path):
    beyond = max(int(value) for value in MaskLabel) + 1
    manifest, job, store, _ = _build(tmp_path, mask_value=beyond, interior_regions=False)
    report = verify_manifest(manifest, job, StoreReader(store))
    assert not report.ok
    assert "mask_labels" in {failure.code for failure in report.failures}


def test_verifier_rejects_non_finite_telemetry(tmp_path):
    def poison(rows):  # type: ignore[no-untyped-def]
        rows[750][6] = float("nan")

    manifest, job, store, _ = _build(tmp_path, telemetry_mutator=poison)
    report = verify_manifest(manifest, job, StoreReader(store))
    assert not report.ok
    assert "telemetry_finite" in {failure.code for failure in report.failures}


def test_manifest_rejects_spec_that_does_not_match_the_job(tmp_path):
    spec, episode = spec_and_episode()
    job = reference_job(spec).model_copy(update={"candidate_snapshot_sha256": "c" * 64})
    capture = write_capture(tmp_path / "capture")
    store = InMemoryArtifactStore()
    now = datetime(2026, 10, 5, 12, 0, 0, tzinfo=UTC)
    try:
        build_manifest(
            capture,
            spec=spec,
            episode=episode,
            job=job,
            worker_id="test-worker",
            template_sha256="a" * 64,
            runtime_lock_sha256="b" * 64,
            hardware=HardwareProfile(
                os="Windows",
                cpu="test",
                gpu_name="TEST GPU",
                gpu_driver="1.2.3",
                graphics_api="Direct3D11",
                unity_version="6000.3.25f1",
            ),
            started_at=now,
            finished_at=now + timedelta(minutes=1),
            store=store,
        )
    except ValueError as exc:
        assert "snapshot" in str(exc)
    else:  # pragma: no cover - the guard must fire
        raise AssertionError("a mismatched spec must be rejected")
