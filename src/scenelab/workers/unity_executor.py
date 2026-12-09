"""Real Unity execution port for the run pipeline (T04/T06 wiring).

The port copies the pinned template into a fresh short-path workspace, runs build → EditMode →
PlayMode → capture through the contained launcher, indexes the captured bytes into an
``EvidenceManifest`` and hands it back for fenced commit.  It never trusts a workspace it did not
create and it records the measured elapsed time so worker-second accounting stays honest.
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.contracts.evidence import (
    ArtifactKind,
    ErrorEvidence,
    ErrorStage,
    EvidenceManifest,
    ExecutionJob,
    HardwareProfile,
)
from scenelab.contracts.scene import SceneSpec
from scenelab.evidence.capture import verify_capture_outputs
from scenelab.evidence.manifest import build_manifest, store_artifact
from scenelab.paths import var_dir
from scenelab.workers import unity_cli
from scenelab.workers.phases import PhaseRecorder, phase_of, tree_size
from scenelab.workers.runtime import (
    load_runtime_lock,
    resolve_template,
    template_sha256,
    verify_runtime,
)


@dataclass
class UnityExecutionOutcome:
    manifest: EvidenceManifest | None
    elapsed_s: float
    capture_valid: bool
    stages: list[dict[str, Any]]
    output_dir: Path
    error_evidence: ErrorEvidence | None = None
    error_code: ErrorCode | None = None


class UnityExecutionError(SceneLabError):
    """A typed Unity failure that still carries its diagnostic ErrorEvidence."""

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode,
        error_evidence: ErrorEvidence | None = None,
    ) -> None:
        super().__init__(message, code=code)
        self.error_evidence = error_evidence


class UnityExecutor:
    """Executes one job on the local GPU worker and returns its manifest."""

    cancel_check: Callable[[], bool] | None = None
    # The TP1 probe's opt-in hooks (S3-B03): ``-timestamps`` on every launch, and a recorder that
    # names each phase of the job. Class-level defaults, so a job that sets neither runs as before.
    timestamps: bool = False
    phases: PhaseRecorder | None = None

    def __init__(
        self,
        runtime_lock_path: Path,
        *,
        var_root: Path | None = None,
        keep_workspace: bool = False,
        timeout_s: float | None = None,
    ) -> None:
        self.lock = load_runtime_lock(runtime_lock_path)
        verification = verify_runtime(self.lock)
        if not verification.valid:
            failed = ", ".join(check.name for check in verification.checks if not check.passed)
            raise RuntimeError(f"runtime verification failed: {failed}")
        self.var_root = var_root or var_dir()
        self.keep_workspace = keep_workspace
        self.timeout_s = timeout_s
        self.hardware = HardwareProfile(
            os=f"{platform.system()} {platform.release()}",
            cpu=platform.processor() or "unknown",
            gpu_name=self.lock.gpu_name,
            gpu_driver=self.lock.gpu_driver_version,
            # Stage 1 locks pin no device; the Windows worker ran the editor default, D3D11.
            graphics_api=self.lock.graphics_api or "D3D11",
            unity_version=self.lock.editor_version,
            simulated=False,
        )

    def __call__(
        self,
        job: ExecutionJob,
        spec: SceneSpec,
        episode: Any,
        out_dir: Path,
        *,
        store: Any,
        worker_id: str,
        template_sha256: str = "",
        runtime_lock_sha256: str = "",
    ) -> EvidenceManifest:
        del template_sha256, runtime_lock_sha256
        outcome = self.execute(job, spec, episode, out_dir, store=store, worker_id=worker_id)
        if outcome.manifest is None:
            raise UnityExecutionError(
                "the Unity run produced no committable manifest",
                code=outcome.error_code or ErrorCode.UNITY_IMPORT_ERROR,
                error_evidence=outcome.error_evidence,
            )
        return outcome.manifest

    def execute(
        self,
        job: ExecutionJob,
        spec: SceneSpec,
        episode: Any,
        out_dir: Path,
        *,
        store: Any,
        worker_id: str,
    ) -> UnityExecutionOutcome:
        phases = self.phases
        with phase_of(phases, "template_resolve"):
            # once per job, so the guard below compares one tree
            template = resolve_template(self.lock)
        with phase_of(phases, "template_hash_before"):
            template_before = template_sha256(template)
        with phase_of(phases, "workspace_prepare"):
            workspace = unity_cli.prepare_workspace(
                template,
                spec_bytes=spec.canonical_json(),
                episode_bytes=episode.canonical_json(),
                var_root=self.var_root,
                job_id=job.job_id,
            )
        started = datetime.now(UTC)
        clock = time.monotonic()
        try:
            try:
                suite_options: dict[str, Any] = {}
                if self.timestamps:
                    suite_options["timestamps"] = True
                if phases is not None:
                    suite_options["phases"] = phases
                result = unity_cli.run_build_tests(
                    self.lock,
                    workspace,
                    timeout_s=self.timeout_s or unity_cli.STAGE_TIMEOUT_S,
                    cancel_check=self.cancel_check,
                    **suite_options,
                )
            except SceneLabError as exc:
                if str(exc.code) != ErrorCode.CANCELLED:
                    raise
                out_dir.mkdir(parents=True, exist_ok=True)
                if any(out_dir.iterdir()):
                    raise RuntimeError(
                        "cancellation diagnostics cannot overwrite existing output"
                    ) from exc
                shutil.copytree(workspace.out, out_dir, dirs_exist_ok=True)
                diagnostic = self._error_evidence(
                    job, spec, store=store, out_dir=out_dir, stage_name="unknown", build_ok=False
                ).model_copy(update={"error_code": ErrorCode.CANCELLED})
                raise UnityExecutionError(
                    "Unity execution cancelled; diagnostic logs retained",
                    code=ErrorCode.CANCELLED,
                    error_evidence=diagnostic,
                ) from exc
            except subprocess.TimeoutExpired as exc:
                # The contained launcher already stopped the editor; this is an infrastructure fault
                # (a cold import on a loaded host), not evidence about the scene.
                raise UnityExecutionError(
                    f"a Unity stage exceeded its {exc.timeout:.0f} s timeout and was stopped",
                    code=ErrorCode.UNITY_TIMEOUT,
                ) from exc
            elapsed = time.monotonic() - clock
            stages = [
                {"stage": stage.stage, "exit_code": stage.exit_code} for stage in result.stages
            ]
            if phases is not None:
                with phases.phase("probe:workspace_bytes"):
                    phases.notes["workspace_bytes_before_cleanup"] = _tree_notes(workspace.root)
                    phases.notes["workspace_library_bytes"] = _tree_notes(
                        workspace.root / "Library"
                    )
                    phases.notes["workspace_out_bytes"] = _tree_notes(workspace.out)
            with phase_of(phases, "capture_verify"):
                capture = verify_capture_outputs(workspace.out)
            out_dir.mkdir(parents=True, exist_ok=True)
            if out_dir.exists() and any(out_dir.iterdir()):
                raise RuntimeError(
                    f"{out_dir} is not empty; captured evidence is never overwritten"
                )
            with phase_of(phases, "evidence_copy"):
                shutil.copytree(workspace.out, out_dir, dirs_exist_ok=True)
            manifest: EvidenceManifest | None = None
            with phase_of(phases, "template_hash_after"):
                indexable = (out_dir / "frames" / "frames.json").exists() and (
                    template_sha256(template) == template_before
                )
            if indexable:
                try:
                    with phase_of(phases, "manifest_build"):
                        manifest = build_manifest(
                            out_dir,
                            spec=spec,
                            episode=episode,
                            job=job,
                            worker_id=worker_id,
                            template_sha256=self.lock.template_sha256,
                            runtime_lock_sha256=self.lock.sha256(),
                            hardware=self.hardware,
                            started_at=started,
                            finished_at=started + timedelta(seconds=elapsed),
                            store=store,
                        )
                except (OSError, ValueError):
                    manifest = None
            failure_stage = next(
                (stage for stage in result.stages if stage.exit_code != 0), result.stages[-1]
            )
            error_evidence = None
            error_code = None
            if manifest is None:
                error_evidence = self._error_evidence(
                    job,
                    spec,
                    store=store,
                    out_dir=out_dir,
                    stage_name=failure_stage.stage,
                    build_ok=all(
                        stage.exit_code == 0 for stage in result.stages if stage.stage == "build"
                    ),
                )
                error_code = error_evidence.error_code
            return UnityExecutionOutcome(
                manifest=manifest,
                elapsed_s=elapsed,
                capture_valid=capture.valid,
                stages=stages,
                output_dir=out_dir,
                error_evidence=error_evidence,
                error_code=error_code,
            )
        finally:
            with phase_of(phases, "workspace_cleanup"):
                unity_cli.write_workspace_state(workspace.root, state="finished", job_id=job.job_id)
                if not self.keep_workspace:
                    shutil.rmtree(workspace.root, ignore_errors=True)

    def _error_evidence(
        self,
        job: ExecutionJob,
        spec: SceneSpec,
        *,
        store: Any,
        out_dir: Path,
        stage_name: str,
        build_ok: bool,
    ) -> ErrorEvidence:
        stage_map = {
            "build": ErrorStage.BUILD,
            "editmode": ErrorStage.EDITMODE,
            "playmode": ErrorStage.PLAYMODE,
        }
        stage = stage_map.get(stage_name, ErrorStage.UNKNOWN)
        code = {
            ErrorStage.BUILD: ErrorCode.UNITY_COMPILE_ERROR,
            ErrorStage.EDITMODE: ErrorCode.UNITY_TEST_FAILURE,
            ErrorStage.PLAYMODE: ErrorCode.UNITY_TEST_FAILURE,
        }.get(stage, ErrorCode.INTERNAL_ERROR)
        now = datetime.now(UTC)
        logs = []
        for name, kind in (
            ("editor.log", ArtifactKind.EDITOR_LOG),
            ("editmode.log", ArtifactKind.EDITOR_LOG),
            ("playmode.log", ArtifactKind.EDITOR_LOG),
            ("build.process.log", ArtifactKind.LOG),
            ("editmode.process.log", ArtifactKind.LOG),
            ("playmode.process.log", ArtifactKind.LOG),
        ):
            path = out_dir / name
            if path.exists():
                logs.append(store_artifact(store, job.job_id, name, kind, path.read_bytes(), now))
        xmls = []
        failed_tests: list[str] = []
        for name, kind in (
            ("editmode.xml", ArtifactKind.EDITMODE_XML),
            ("playmode.xml", ArtifactKind.PLAYMODE_XML),
        ):
            path = out_dir / name
            if path.exists():
                payload = path.read_bytes()
                xmls.append(store_artifact(store, job.job_id, name, kind, payload, now))
                failed_tests.extend(_failed_test_names(payload))
        return ErrorEvidence(
            run_id=job.run_id,
            candidate_id=job.candidate_id,
            job_id=job.job_id,
            attempt=max(1, job.attempt),
            fencing_token=max(1, job.fencing_token or 1),
            spec_sha256=spec.sha256(),
            stage=stage,
            error_code=code,
            logs=logs,
            test_xml_refs=xmls,
            failed_tests=failed_tests[:64],
            compile_ok=build_ok,
        )


def _tree_notes(path: Path) -> dict[str, int]:
    size, files = tree_size(path)
    return {"bytes": size, "files": files}


def _failed_test_names(payload: bytes) -> list[str]:
    """Names of test cases whose result is not Passed (the functional critic's primary evidence)."""
    from xml.etree import ElementTree

    try:
        root = ElementTree.fromstring(payload)
    except ElementTree.ParseError:
        return []
    names = []
    for case in root.iter("test-case"):
        if case.get("result") != "Passed":
            name = case.get("fullname") or case.get("name") or ""
            if name:
                names.append(name)
    return names
