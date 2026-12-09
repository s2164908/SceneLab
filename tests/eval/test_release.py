"""Release manifest verification (plan T20).

A release is verified by resolving every reference in its manifest against real files. Unexecuted
checks are listed as incomplete markers and never pass; the tests below pin that distinction and each
way a manifest can fail.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from pydantic import ValidationError

from scenelab import cli
from scenelab.contracts.errors import ErrorCode
from scenelab.contracts.evidence import EvidenceManifest, NumericMetrics
from scenelab.eval.mvp import CLEAN_CASE_ID, run_defect_case
from scenelab.eval.offline_model import OfflineDefectModel
from scenelab.eval.release import (
    Demonstration,
    Incomplete,
    ReleaseManifest,
    build_manifest,
    dump_manifest,
    load_manifest,
    verify_release,
)
from scenelab.orchestration.bundle import export_bundle
from scenelab.storage.artifacts import LocalArtifactStore, StoreReader
from scenelab.workers.runtime import RuntimeLock

REPO = Path(__file__).resolve().parents[2]
SMOKE = ["artifacts/handoffs/H1a-s0-smoke-r6.json"]
REFERENCES = ["artifacts/handoffs/H2a-execution-reference-r4.json"]
EVALUATION = ["artifacts/engineering-v1-offline/summary.json"]
COPIED = [
    "schemas/v1/index.json",
    "config/runtime.lock.json",
    "config/models.lock.json",
    "config/models.v2.lock.json",
    "config/policy.yaml",
    "benchmarks/engineering_v1.jsonl",
    "benchmarks/heldout_v1.jsonl",
    "README.md",
    "plan.md",
    "docs/status.md",
    "docs/operator_guide.md",
    "docs/limitations.md",
    "docs/benchmark.md",
    "docs/unity_io_contract.md",
    *SMOKE,
    *REFERENCES,
    *EVALUATION,
]
NOT_YET = [Incomplete(check="colleague_replay", reason="no second person has replayed it yet")]


def _mini_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for relative in COPIED:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / relative, target)
    return root


def _manifest(root: Path, **kwargs) -> ReleaseManifest:  # type: ignore[no-untyped-def]
    return build_manifest(
        root,
        version="test",
        demonstrations=kwargs.pop("demonstrations", []),
        smoke=SMOKE,
        references=REFERENCES,
        evaluation_outputs=EVALUATION,
        incomplete=NOT_YET,
        **kwargs,
    )


def _status(result) -> dict[str, bool]:  # type: ignore[no-untyped-def]
    return {check.name: check.passed for check in result.checks}


def test_the_repository_itself_has_no_failed_check():
    result = verify_release(_manifest(REPO), REPO)
    assert result.failed == [], [(c.name, c.detail) for c in result.failed]
    assert result.ok


def test_unexecuted_checks_stay_visible_and_can_be_made_fatal():
    manifest = _manifest(REPO)
    lenient = verify_release(manifest, REPO)
    assert lenient.ok and not lenient.complete
    markers = {item.check for item in lenient.incomplete}
    assert {"colleague_replay", "accepted_demonstrations", "human_calibration"} <= markers
    strict = verify_release(manifest, REPO, require_complete=True)
    assert not strict.ok and strict.failed == [], "incomplete is not a failed check"


def test_a_hash_that_does_not_resolve_fails(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    manifest = _manifest(root)
    manifest.models_lock_sha256 = "0" * 64
    manifest.documents[0].sha256 = "1" * 64
    status = _status(verify_release(manifest, root))
    assert status["models lock hash resolves"] is False
    assert status["document README.md resolves"] is False
    assert status["runtime lock hash resolves"] is True


def test_editing_a_file_after_the_manifest_was_built_is_detected(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    manifest = _manifest(root)
    (root / "docs" / "benchmark.md").write_text("changed after the fact\n", encoding="utf-8")
    status = _status(verify_release(manifest, root))
    assert status["document docs/benchmark.md resolves"] is False


@pytest.mark.parametrize(
    ("label", "needle"),
    [
        ("kinematic or simple motion", "kinematic"),
        ("the URP light proxy", "URP light proxy"),
        ("a single benchmark family", "single benchmark family"),
        ("uncalibrated statistical generalization", "generalisation"),
    ],
)
def test_a_missing_limitation_fails(tmp_path, label, needle):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    path = root / "docs" / "limitations.md"
    text = path.read_text(encoding="utf-8")
    for variant in (needle, needle.capitalize(), needle.replace("s", "z")):
        text = text.replace(variant, "[removed]")
    path.write_text(text, encoding="utf-8", newline="\n")
    manifest = _manifest(root)
    assert _status(verify_release(manifest, root))[f"limitations name {label}"] is False


def test_the_operator_guide_must_list_every_failure_code_and_procedure(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    path = root / "docs" / "operator_guide.md"
    text = path.read_text(encoding="utf-8").replace(ErrorCode.WORKER_LOST.value, "LOST")
    text = text.replace("**Cancel.**", "**Stop.**")
    path.write_text(text, encoding="utf-8", newline="\n")
    status = _status(verify_release(_manifest(root), root))
    assert status["operator guide lists every run failure code"] is False
    assert status["operator guide covers cancel"] is False
    assert status["operator guide covers restart"] is True


def test_a_credential_in_an_exported_file_is_reported_without_echoing_it(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    secret = "sk-" + "a1b2c3d4e5f6g7h8i9j0k1l2"
    (root / "docs" / "benchmark.md").write_text(f"DEEPSEEK_API_KEY={secret}\n", encoding="utf-8")
    manifest = _manifest(root)
    result = verify_release(manifest, root)
    check = next(c for c in result.checks if c.name == "no credential appears in an exported file")
    assert not check.passed
    assert "docs/benchmark.md" in check.detail and secret not in check.detail


def test_a_value_copied_from_the_local_env_file_is_caught(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    (root / ".env").write_text(
        "SCENELAB_OPERATOR_TOKEN=correct-horse-battery\nPOSTGRES_DB=scenelab\n"
    )
    (root / "docs" / "benchmark.md").write_text("see correct-horse-battery and scenelab\n")
    manifest = _manifest(root)
    result = verify_release(manifest, root)
    check = next(c for c in result.checks if c.name == "no credential appears in an exported file")
    assert not check.passed and "a value from .env" in check.detail
    assert "correct-horse-battery" not in check.detail
    # An ordinary database name is not a credential and does not trip the scan on its own.
    (root / "docs" / "benchmark.md").write_text("the scenelab database\n")
    again = verify_release(_manifest(root), root)
    assert next(c for c in again.checks if c.name.startswith("no credential")).passed


def test_a_simulated_bundle_cannot_back_an_accepted_demonstration(db_engine, tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    store = LocalArtifactStore(tmp_path / "store")
    result = run_defect_case(
        db_engine,
        OfflineDefectModel(),
        defect_id=CLEAN_CASE_ID,
        condition="B",
        workspace_root=tmp_path / "ws",
        store=store,
    )
    assert result.accepted
    bundle = export_bundle(
        db_engine, result.run_id, root / "bundles" / "sim", reader=StoreReader(store)
    )
    demo = Demonstration(
        name="offline-reference", bundle_path="bundles/sim", bundle_sha256=bundle["bundle_sha256"]
    )
    verification = verify_release(_manifest(root, demonstrations=[demo]), root)
    status = _status(verification)
    assert status["demonstration offline-reference bundle hash matches the manifest"] is True
    assert status["demonstration offline-reference bundle verifies"] is False
    assert status["demonstration offline-reference is not simulated"] is False
    assert status["demonstration offline-reference has three replay episodes"] is True
    assert not verification.ok
    # The same bundle is also flagged as judged by an uncalibrated V.
    assert any(item.check == "frozen_v:offline-reference" for item in verification.incomplete)


def test_a_demonstration_with_a_missing_bundle_fails(tmp_path):  # type: ignore[no-untyped-def]
    root = _mini_repo(tmp_path)
    demo = Demonstration(name="ghost", bundle_path="bundles/none", bundle_sha256="2" * 64)
    status = _status(verify_release(_manifest(root, demonstrations=[demo]), root))
    assert status["demonstration ghost has a bundle"] is False


def test_verify_release_command_reports_incomplete_without_failing(tmp_path):  # type: ignore[no-untyped-def]
    path = tmp_path / "release.json"
    path.write_text(dump_manifest(_manifest(REPO)), encoding="utf-8", newline="\n")
    assert cli.main(["verify-release", "--manifest", str(path)]) == 0
    assert cli.main(["verify-release", "--manifest", str(path), "--require-complete"]) == 1


def test_verify_release_command_fails_a_tampered_manifest_and_rejects_garbage(tmp_path):  # type: ignore[no-untyped-def]
    manifest = _manifest(REPO)
    manifest.policy_sha256 = "f" * 64
    tampered = tmp_path / "tampered.json"
    tampered.write_text(dump_manifest(manifest), encoding="utf-8", newline="\n")
    assert cli.main(["verify-release", "--manifest", str(tampered)]) == 1
    garbage = tmp_path / "garbage.json"
    garbage.write_text(json.dumps({"version": "x"}), encoding="utf-8")
    assert cli.main(["verify-release", "--manifest", str(garbage)]) == 2
    assert cli.main(["verify-release", "--manifest", str(tmp_path / "missing.json")]) == 2


def _manifest_script():  # type: ignore[no-untyped-def]
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_release_manifest", REPO / "scripts" / "make_release_manifest.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_manifest_script_writes_a_manifest_that_verifies(tmp_path):  # type: ignore[no-untyped-def]
    module = _manifest_script()
    absent = [
        demo.bundle_path
        for demo in module.DEFAULT_DEMONSTRATIONS
        if not (REPO / demo.bundle_path / "bundle.json").is_file()
    ]
    if absent:
        # A published demonstration's bundle is a release asset (DEC-13), not part of the clone; CI
        # fetches it in its verify-release step before the tests run.
        pytest.skip(
            f"published demonstration bundles not on disk ({', '.join(absent)}): "
            "run `scenelab verify-release --fetch-assets` first"
        )
    out = tmp_path / "release.json"
    assert module.main(["--out", str(out)]) == 0
    assert cli.main(["verify-release", "--manifest", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    markers = {m["check"] for m in payload["incomplete"]}
    assert {"colleague_replay", "held_out_pilot", "extension_containment"} <= markers
    # The real engineering A/B ran on 2026-10-07, so its marker must be gone and its summary listed.
    assert "real_ab_engineering_run" not in markers
    evaluation = {entry["path"] for entry in payload["evaluation_outputs"]}
    assert "artifacts/engineering-v1/summary.json" in evaluation


def _cited_execution_records() -> list[dict]:
    """The H2a records that scripts/make_release_manifest.py cites as the release's reference evidence."""
    paths = _manifest_script().DEFAULT_REFERENCES
    assert paths, "the release cites no reference evidence"
    return [json.loads((REPO / path).read_text(encoding="utf-8")) for path in paths]


def _pinned_captures(record: dict) -> list[Path]:
    """The capture directories a record pins, found through their evidence manifests."""
    return sorted(
        {
            (REPO / path).parent
            for path in record["fixture_hashes"]
            if path.endswith("/manifest.json")
        }
    )


def test_the_cited_reference_records_still_match_the_files_they_pin():
    for record in _cited_execution_records():
        drifted = [
            path
            for path, recorded in record["fixture_hashes"].items()
            if hashlib.sha256((REPO / path).read_bytes()).hexdigest() != recorded
        ]
        assert not drifted, f"{record['handoff_id']} no longer matches {drifted}; re-record it"


def test_the_cited_captures_are_real_and_ran_under_the_current_runtime_lock():
    lock = RuntimeLock.model_validate_json(
        (REPO / "config" / "runtime.lock.json").read_text(encoding="utf-8")
    ).sha256()
    for record in _cited_execution_records():
        captures = _pinned_captures(record)
        assert captures, f"{record['handoff_id']} pins no capture"
        for capture in captures:
            manifest = EvidenceManifest.model_validate_json(
                (capture / "manifest.json").read_text(encoding="utf-8")
            )
            assert not manifest.hardware_profile.simulated, f"{capture.name} is simulated"
            assert manifest.runtime_lock_sha256 == lock, (
                f"{capture.name} ran under another runtime lock than config/runtime.lock.json"
            )


def test_the_cited_captures_carry_the_framing_measurement_and_a_framing_defect():
    """V's framing half needs a framing-measured reference, and the release cites the defect capture."""
    clipped = 0
    for record in _cited_execution_records():
        for capture in _pinned_captures(record):
            metrics = NumericMetrics.model_validate_json(
                (capture / "numeric_metrics.json").read_text(encoding="utf-8")
            )
            framing = metrics.framing
            assert framing is not None and framing.measurable, f"{capture.name} has no framing"
            clipped += sum(framing.robot_border_pixels.values())
            clipped += sum(framing.opening_border_pixels.values())
    assert clipped > 0, "no cited capture shows the robot or the pipe mouth cut by the frame edge"


def _pipeline_frozen_v() -> tuple[str | None, str | None]:
    """The rubric and calibration hashes a real run with V's own critic is judged with, or None while
    they are placeholders.

    Taken from the pipeline builder of every real run (a policy that refuses simulated evidence) and judged
    by RunPipeline's own ``visual_calibrated`` rule, so the check follows the V freeze (WS1 item 9).  The
    released evidence was judged with V's critic; DEC-43's live critic is not V's (S3-B48).
    """
    from types import SimpleNamespace
    from unittest import mock

    from scenelab.agents.visual_gate import visual_gate_hashes
    from scenelab.orchestration.pipeline import RunPipeline
    from scenelab.policy import load_policy

    policy = load_policy()
    assert not policy.security.allow_simulated_evidence
    with mock.patch("scenelab.agents.visual_gate.critic_is_vs", return_value=True):
        rubric, calibration = visual_gate_hashes(policy)
    probe = SimpleNamespace(rubric_sha256=rubric, calibration_sha256=calibration)
    if RunPipeline.visual_calibrated.fget(probe):
        return rubric, calibration
    return None, None


def test_the_manifest_script_records_the_frozen_v_hashes_the_pipeline_uses():
    """At the V freeze (X1) the release must carry the real hashes; until then it carries none."""
    module = _manifest_script()
    recorded = (module.FROZEN_V_RUBRIC_SHA256, module.FROZEN_V_CALIBRATION_SHA256)
    assert recorded == _pipeline_frozen_v(), (
        "set FROZEN_V_* in scripts/make_release_manifest.py to the hashes RunPipeline uses"
    )


def test_the_manifest_script_passes_the_v_hashes_it_is_given(tmp_path):  # type: ignore[no-untyped-def]
    module = _manifest_script()
    default, given = tmp_path / "default.json", tmp_path / "given.json"
    assert module.main(["--out", str(default)]) == 0
    rubric, calibration = "1" * 64, "2" * 64
    argv = ["--out", str(given), "--rubric-sha256", rubric, "--calibration-sha256", calibration]
    assert module.main(argv) == 0
    unchanged = load_manifest(default)
    assert (unchanged.rubric_sha256, unchanged.calibration_sha256) == (
        module.FROZEN_V_RUBRIC_SHA256,
        module.FROZEN_V_CALIBRATION_SHA256,
    )
    manifest = load_manifest(given)
    assert (manifest.rubric_sha256, manifest.calibration_sha256) == (rubric, calibration)
    result = verify_release(manifest, REPO)
    # With the hashes set the verifier adds no "not set" marker, but the agent-rated calibration keeps
    # the standing human_calibration marker (DEC-17): no person has rated the calibration set.
    [marker] = [item for item in result.incomplete if item.check == "human_calibration"]
    assert "agent raters" in marker.reason and "not set" not in marker.reason


def test_a_malformed_frozen_v_hash_is_rejected():
    for rubric, calibration in (("not-a-hash", "2" * 64), ("1" * 64, "F" * 64)):
        with pytest.raises(ValidationError):
            _manifest(REPO, rubric_sha256=rubric, calibration_sha256=calibration)
