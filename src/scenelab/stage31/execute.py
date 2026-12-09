"""The Stage 3.1 Unity V3 execution boundary.

The executor writes one job request, launches ``scripts/unity_v3_suite.py`` and hands the written
evidence back to a required verifier callback.  Unity's outcome is never accepted as the verdict:
the callback must recompute every predicate from the evidence bytes.
"""

from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Final, Literal, Protocol

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.contracts.v3.validate import validate_root
from scenelab.ops.worker_lock import fair_worker_lock, held_worker_lock
from scenelab.paths import repo_root
from scenelab.stage31.controls import derive_control_scene, derive_forced_entry_scene
from scenelab.stage31.core import (
    Candidate,
    Execution,
    Purpose,
    Stage31InfraFailure,
    Task,
    Verification,
    jsonable,
)
from scenelab.stage31.demo_media import build_episode_media, demo_frames_request
from scenelab.stage31.infra_policy import RETRYABLE_REASONS
from scenelab.stage31.scene_factory import stable_scene

SUITE_SCRIPT: Final = Path("scripts") / "unity_v3_suite.py"
V3_PROJECT: Final = Path("UnityProjectV3")
SANITIZE = str.maketrans({"/": "-", ":": "-", " ": "-"})


class InfraExecutionError(Stage31InfraFailure):
    """A job ended for an infrastructure reason from the frozen Stage 3.1 policy."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason, detail)


class EvidenceVerifier(Protocol):
    def __call__(
        self,
        *,
        task: Task,
        candidate: Candidate,
        purpose: Purpose,
        evidence_dir: Path,
        summary: Mapping[str, Any],
        goal: Mapping[str, Any] | None = None,
    ) -> Verification: ...


Runner = Callable[..., subprocess.CompletedProcess[str]]


def purpose_token(value: str) -> str:
    token = value.translate(SANITIZE)
    if not token or len(token) > 80:
        raise ValueError("purpose token must be 1..80 characters")
    return token


def classify_suite_failure(returncode: int, stderr: str, stdout: str) -> str:
    text = f"{stderr}\n{stdout}".lower()
    if "invalid mit-magic-cookie" in text or "display unavailable" in text:
        return "display_unavailable"
    if "suite timeout" in text or "timed out" in text or "timeout" in text:
        return "suite_timeout"
    if returncode in {0, 3}:
        return "harness_defect"
    if returncode != 0:
        return "unity_crash"
    return "unity_crash"


def _write_job(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(jsonable(payload), indent=2, sort_keys=True) + "\n")
    os.replace(temp, path)


def _child_environment(env: Mapping[str, str], *, lock_held: bool) -> dict[str, str]:
    """Give a suite child the held-lock token exactly when its parent holds the fair turn."""
    child = dict(env)
    if lock_held:
        child[LOCK_HELD_ENV] = f"stage31:{os.getpid()}"
    else:
        child.pop(LOCK_HELD_ENV, None)
    return child


DEMO_SIM_FRAME_FPS = (
    50  # the episode's frame is 20 ms (ManualStepClock.FrameSeconds): a capture fps must divide 50
)
DEMO_FRAMES_MAX_SIDE = 1920
# Rendering 25 frames per simulated second slows an episode: the first real capture run (humanoid fall) was stopped by the
# infra policy's job timeout (230.7 s, derived from uncaptured runs) with its step log cut mid-line.  A capturing demo
# executor scales the job and suite timeouts (not the load watchdog, which guards the editor start-up) by this factor.
DEMO_CAPTURE_TIMEOUT_FACTOR = 4.0


def demo_frames_block(spec: Mapping[str, Any]) -> dict[str, Any]:
    """The job.json ``demo_frames`` key for a demo's frame capture; refuses what the harness cannot honour."""
    directory = str(spec.get("dir", ""))
    fps, width, height = int(spec["fps"]), int(spec["width"]), int(spec["height"])
    max_frames = int(spec.get("max_frames", 1500))
    if not Path(directory).is_absolute():
        raise ValueError(f"demo_frames.dir must be an absolute path, not {directory!r}")
    if fps <= 0 or DEMO_SIM_FRAME_FPS % fps != 0:
        raise ValueError(
            f"demo_frames.fps {fps} must divide {DEMO_SIM_FRAME_FPS} (the 20 ms episode frame)"
        )
    if not (16 <= width <= DEMO_FRAMES_MAX_SIDE and 16 <= height <= DEMO_FRAMES_MAX_SIDE):
        raise ValueError(f"demo_frames size {width}x{height} is outside 16..{DEMO_FRAMES_MAX_SIDE}")
    if width % 2 or height % 2:
        raise ValueError(f"demo_frames size {width}x{height} must be even")
    if max_frames <= 0:
        raise ValueError("demo_frames.max_frames must be positive")
    return {
        "dir": directory,
        "fps": fps,
        "width": width,
        "height": height,
        "max_frames": max_frames,
    }


@dataclass
class UnityV3Executor:
    verifier: EvidenceVerifier
    project: Path | None = None
    python: str = sys.executable
    suite_script: Path | None = None
    timeout_s: float = 2700.0
    lock_mode: Literal["auto", "held", "own", "none"] = "auto"
    runner: Runner = subprocess.run
    display: str | None = None
    xauthority: str | None = None
    capture: bool = False
    runtime_v3_lock: Path | None = None
    shader_cache: Literal["off", "auto", "locked"] = "auto"
    load_watchdog_s: float | None = None
    job_timeout_s: float | None = None
    suite_timeout_s: float | None = None
    playmode_filter: str | None = None
    skip_editmode: bool = False
    # "off": every job opens the project cold; "auto": seed the primed Library of this tree when there is
    # one; "locked": only an entry the V3 runtime lock pins. A miss always opens cold (workers.library_cache).
    library_cache: Literal["off", "auto", "locked"] = "off"
    # A declared external event for the scripted demo items (``DemoOperationV3``): never set on a
    # benchmark executor, and refused unless the execution's purpose is "demo".
    operation: Mapping[str, Any] | None = None
    # DEC-114: where a capturing DEMO executor asks Unity for episode frames (and builds the playable files from them).
    # Never set on a benchmark executor: it needs ``capture``, which only the demo sets.
    demo_media_dir: Path | None = None

    def __post_init__(self) -> None:
        if self.demo_media_dir is not None and not self.capture:
            raise ValueError(
                "demo_media_dir needs capture: only a capturing demo executor asks for frames"
            )

    # Two evaluations may prepare and call models concurrently; one Unity editor still runs at a time.
    _job_lock: ClassVar[threading.Lock] = threading.Lock()

    @staticmethod
    def _build_media(media_dir: Path) -> None:
        """The demo is outside the gate: a media failure is recorded beside the frames, never an execution failure."""
        try:
            media_dir.mkdir(parents=True, exist_ok=True)
            build_episode_media(media_dir)
        except Exception as exc:
            (media_dir / "media-error.txt").write_text(
                f"{type(exc).__name__}: {exc}\n", encoding="utf-8"
            )

    def execute(
        self,
        *,
        task: Task,
        candidate: Candidate,
        seed: int,
        purpose: Purpose,
        evidence_dir: str,
        goal: Mapping[str, Any] | None = None,
        control_scene: Mapping[str, Any] | None = None,
    ) -> Execution:
        """``control_scene``: a hand-written control episode for this launch (capability >= 5 only), validated and
        normalised as ``derive_control_scene`` normalises its own; None (the default) derives it as always."""
        root = repo_root()
        out = Path(evidence_dir)
        if not out.is_absolute():
            out = root / out
        out.mkdir(parents=True, exist_ok=True)
        project = self.project or root / V3_PROJECT
        script = self.suite_script or root / SUITE_SCRIPT
        job_path = out / "job.json"
        summary_path = out / "summary.json"
        token = purpose_token(f"stage31-{task.task_id}-{candidate.candidate_id[-12:]}-{purpose}")
        job: dict[str, Any] = {
            "schema_version": "3.0",
            "task_id": task.task_id,
            "capability": task.capability,
            "prompt_sha256": task.prompt_sha256,
            "truth_sha256": task.truth_sha256,
            "candidate_id": candidate.candidate_id,
            "scene_sha256": candidate.scene_sha256,
            "scene": jsonable(candidate.scene),
            "goal": jsonable(goal) if goal is not None else None,
            "seed": seed,
            "purpose": purpose,
            "purpose_token": token,
            "capture": self.capture or purpose == "demo",
            "summary_path": str(summary_path),
        }
        media_dir: Path | None = None
        if self.demo_media_dir is not None and self.capture:
            media_dir = (
                self.demo_media_dir / task.task_id / f"{purpose}-{candidate.candidate_id[-12:]}"
            )
            job["demo_frames"] = demo_frames_block(demo_frames_request(media_dir))
        if self.operation is not None:
            if purpose != "demo":
                raise ValueError("a declared operation is only for demo executions")
            job["operation"] = jsonable(self.operation)
        if control_scene is not None:
            if task.capability < 5:
                raise ValueError(
                    f"a control scene is only for capability >= 5, not capability {task.capability}"
                )
            job["control_scene"] = stable_scene(
                validate_root(control_scene).model_dump(mode="json")
            )
        elif task.capability >= 5:
            job["control_scene"] = derive_control_scene(candidate.scene, task.capability)
        if task.capability == 7:
            # DEC-65: the declared forced-entry override is the third episode of the same launch
            job["forced_entry_scene"] = derive_forced_entry_scene(candidate.scene)
        _write_job(job_path, job)
        command = [
            self.python,
            str(script),
            "--job",
            str(job_path),
            "--project",
            str(project),
            "--out",
            str(out),
            "--purpose",
            token,
        ]
        if self.runtime_v3_lock is not None:
            command.extend(["--runtime-v3-lock", str(self.runtime_v3_lock)])
        command.extend(["--shader-cache", self.shader_cache])
        slowdown = DEMO_CAPTURE_TIMEOUT_FACTOR if media_dir is not None else 1.0
        if self.load_watchdog_s is not None:
            command.extend(["--load-watchdog-s", str(self.load_watchdog_s)])
        if self.job_timeout_s is not None:
            command.extend(["--job-timeout-s", str(self.job_timeout_s * slowdown)])
        if self.suite_timeout_s is not None:
            command.extend(["--timeout-s", str(self.suite_timeout_s * slowdown)])
        if self.playmode_filter is not None:
            command.extend(["--playmode-filter", self.playmode_filter])
        if self.skip_editmode:
            command.append("--skip-editmode")
        if self.library_cache != "off":
            command.extend(["--library-cache", self.library_cache])
        env = dict(os.environ)
        if self.display:
            env["DISPLAY"] = self.display
        if self.xauthority:
            env["XAUTHORITY"] = self.xauthority
        try:
            started = time.monotonic()
            with self._lock(token):
                wait_seconds = time.monotonic() - started
                # The executor holds the fair worker turn for the whole suite.  Its child must use the
                # held-lock path or it will wait forever on the same flock while its parent waits for it.
                child_env = _child_environment(env, lock_held=self.lock_mode != "none")
                with self._job_lock:
                    process = self.runner(
                        command,
                        cwd=root,
                        env=child_env,
                        capture_output=True,
                        text=True,
                        timeout=self.timeout_s * slowdown,
                        check=False,
                    )
        except subprocess.TimeoutExpired as exc:
            raise InfraExecutionError("suite_timeout", token) from exc
        if media_dir is not None:
            self._build_media(media_dir)
        if not summary_path.is_file():
            reason = classify_suite_failure(process.returncode, process.stderr, process.stdout)
            raise InfraExecutionError(reason, f"{token}: no summary.json; {process.stderr[-800:]}")
        try:
            summary = loads_strict(summary_path.read_bytes())
        except Exception as exc:
            raise InfraExecutionError("unity_crash", f"{token}: malformed summary") from exc
        if not isinstance(summary, dict):
            raise InfraExecutionError("unity_crash", f"{token}: summary is not an object")
        if summary.get("attention"):
            raise InfraExecutionError(
                "harness_defect",
                str(summary.get("attention") or f"{token}: suite raised attention"),
            )
        if process.returncode == 3:
            infra_reason = summary.get("infra_reason")
            if infra_reason == "editor_hang":
                # The suite's load watchdog stopped a launch whose editor never loaded the project: nothing of the
                # candidate had run, so it is a retryable crash (the runs_v2 ruling of 23 Oct), not a harness defect.
                raise InfraExecutionError(
                    "unity_crash",
                    f"editor_hang: {token}: {summary.get('error') or 'the editor hung before it loaded the project'}",
                )
            if not isinstance(infra_reason, str) or infra_reason not in RETRYABLE_REASONS:
                raise InfraExecutionError(
                    "harness_defect",
                    f"{token}: infrastructure exit without a retryable reason: {infra_reason!r}",
                )
            raise InfraExecutionError(
                infra_reason,
                f"{token}: {summary.get('error') or infra_reason}",
            )
        worker_seconds = summary.get("worker_seconds", summary.get("wall_s", 0.0))
        if (
            isinstance(worker_seconds, bool)
            or not isinstance(worker_seconds, (int, float))
            or worker_seconds < 0
        ):
            raise InfraExecutionError("harness_defect", "summary worker_seconds is invalid")
        if process.returncode != 0:
            error = str(summary.get("error") or f"suite exited {process.returncode}")
            verification = Verification(
                predicates={"build_and_episode": False},
                compile_fidelity=False,
                safety_violation=None,
                control_passed=False,
                error=error[:1000],
            )
            return Execution(
                candidate_id=candidate.candidate_id,
                seed=seed,
                purpose=purpose,
                verification=verification,
                worker_seconds=float(worker_seconds),
                worker_wait_seconds=wait_seconds,
                evidence_dir=str(out),
            )
        try:
            verifier_arguments: dict[str, Any] = {
                "task": task,
                "candidate": candidate,
                "purpose": purpose,
                "evidence_dir": out,
                "summary": summary,
            }
            if "goal" in inspect.signature(self.verifier).parameters:
                verifier_arguments["goal"] = goal
            verification = self.verifier(**verifier_arguments)
        except Exception as exc:
            raise InfraExecutionError("harness_defect", str(exc)[:1000]) from exc
        receipt = out / "episode_receipt.json"
        receipt_sha256 = None
        if receipt.is_file():
            receipt_sha256 = hash_json(loads_strict(receipt.read_bytes()))
        perturbations = summary.get("perturbations") or {}
        if not isinstance(perturbations, dict):
            raise InfraExecutionError("harness_defect", "summary perturbations is not an object")
        return Execution(
            candidate_id=candidate.candidate_id,
            seed=seed,
            purpose=purpose,
            verification=verification,
            worker_seconds=float(worker_seconds),
            worker_wait_seconds=wait_seconds,
            evidence_dir=str(out),
            receipt_sha256=receipt_sha256,
            perturbations=perturbations,
        )

    def _lock(self, purpose: str) -> AbstractContextManager[Any]:
        if self.lock_mode == "none":
            return _null_lock()
        if self.lock_mode == "held" or (self.lock_mode == "auto" and os.environ.get(LOCK_HELD_ENV)):
            return held_worker_lock("stage31", purpose)
        return fair_worker_lock("stage31", purpose)


class _NullLock:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_args: object) -> None:
        return None


def _null_lock() -> _NullLock:
    return _NullLock()


def verification_from_summary(summary: Mapping[str, Any]) -> Verification:
    """Test-double parser for suite summaries; never use this as a production verifier."""
    raw = summary.get("verification")
    if not isinstance(raw, Mapping):
        raise ValueError("summary has no verification block")
    predicates = raw.get("predicates")
    if not isinstance(predicates, Mapping) or not predicates:
        raise ValueError("verification.predicates must be a non-empty object")
    safety = raw.get("safety_violation")
    safety_values = raw.get("safety_violations")
    if safety is None and isinstance(safety_values, Sequence) and safety_values:
        safety = str(safety_values[0])
    metrics = raw.get("metrics") or {}
    return Verification(
        predicates={str(k): bool(v) for k, v in predicates.items()},
        compile_fidelity=bool(raw.get("compile_fidelity")),
        safety_violation=None if safety is None else str(safety),
        control_passed=raw.get("control_passed"),
        metrics={str(k): float(v) for k, v in metrics.items()},
        outcome_code=raw.get("outcome_code"),
        control_outcome_code=raw.get("control_outcome_code"),
        error=raw.get("error"),
    )


__all__ = [
    "EvidenceVerifier",
    "InfraExecutionError",
    "UnityV3Executor",
    "classify_suite_failure",
    "purpose_token",
    "verification_from_summary",
]
