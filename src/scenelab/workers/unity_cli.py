"""Disposable Unity workspaces and launch sequences (plan T03/T04).

Every launch goes through the verified runtime lock's containment seam, uses an argument array
(never a shell), and keeps each stage's log. The template is copied to a short workspace root
because Unity package-cache paths approach the Windows 260-character limit.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from scenelab.contracts.v2.campaign import ATTEMPT_ENV
from scenelab.workers.phases import PhaseRecorder, phase_of
from scenelab.workers.runtime import RuntimeLock, editor_command, run_owned_process

STAGE_TIMEOUT_S = 300.0


def dto_matches_canonical(dto: object, canonical: object) -> bool:
    """Compare a JsonUtility round-trip with the canonical fixture structurally.

    Unity's JsonUtility serialises float32 values and cannot represent null strings/objects: a
    nullable string becomes ``""`` and a null object becomes a struct of empty fields. Both are
    lossless for the fields the contracts use, so the comparison treats ``""`` and a null-shaped
    empty object as equal to ``null`` while still failing on any field-name, value or shape drift.
    """
    if isinstance(dto, dict) and isinstance(canonical, dict):
        if set(dto) != set(canonical):
            return False
        return all(dto_matches_canonical(dto[key], canonical[key]) for key in dto)
    if isinstance(dto, list) and isinstance(canonical, list):
        if len(dto) != len(canonical):
            return False
        return all(
            dto_matches_canonical(one, other) for one, other in zip(dto, canonical, strict=True)
        )
    if isinstance(dto, bool) or isinstance(canonical, bool):
        return dto == canonical
    if isinstance(dto, (int, float)) and isinstance(canonical, (int, float)):
        return math.isclose(float(dto), float(canonical), rel_tol=1e-6, abs_tol=1e-6)
    if canonical is None and isinstance(dto, str):
        return dto == ""
    if canonical is None and isinstance(dto, dict):
        return all(
            value == "" or value == 0.0 or value is False or value is None for value in dto.values()
        )
    if dto is None and isinstance(canonical, str):
        return canonical == ""
    return dto == canonical


@dataclass
class Workspace:
    root: Path
    spec_path: Path
    episode_path: Path
    out: Path


@dataclass
class StageResult:
    stage: str
    exit_code: int
    log_path: Path
    seconds: float = 0.0  # wall time of the launch, spawn to exit
    started_at: datetime | None = None  # UTC wall clock just before the spawn


@dataclass
class SuiteResult:
    workspace: Workspace
    stages: list[StageResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(stage.exit_code == 0 for stage in self.stages)


def prepare_workspace(
    template: Path,
    *,
    spec_bytes: bytes,
    episode_bytes: bytes,
    var_root: Path,
    job_id: uuid.UUID | None = None,
) -> Workspace:
    """Copy the immutable template into a fresh short-path disposable workspace."""
    ws_root = var_root / "ws" / uuid.uuid4().hex[:8]
    ws_root.mkdir(parents=True)
    write_workspace_state(ws_root, state="active", job_id=job_id)
    for name in ("Assets", "Packages", "ProjectSettings"):
        shutil.copytree(template / name, ws_root / name)
    (ws_root / "in").mkdir()
    (ws_root / "out").mkdir()
    spec_path = ws_root / "in" / "spec.json"
    episode_path = ws_root / "in" / "episode.json"
    spec_path.write_bytes(spec_bytes)
    episode_path.write_bytes(episode_bytes)
    return Workspace(
        root=ws_root, spec_path=spec_path, episode_path=episode_path, out=ws_root / "out"
    )


def write_workspace_state(root: Path, *, state: str, job_id: uuid.UUID | None = None) -> None:
    """Atomic ownership/lifecycle marker for conservative watchdog cleanup."""
    marker = root / ".scenelab-workspace.json"
    temporary = root / ".scenelab-workspace.tmp"
    payload = {
        "schema_version": "1.0",
        "owner": "scenelab",
        "workspace_id": root.name,
        "state": state,
        "pid": os.getpid(),
        "job_id": None if job_id is None else str(job_id),
        "updated_at": datetime.now(UTC).isoformat(),
    }
    attempt = os.environ.get(ATTEMPT_ENV)
    if (
        attempt
    ):  # a campaign attempt's job: its recovery reclaims this workspace if the attempt dies
        payload["attempt"] = attempt
    temporary.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(marker)


def run_stage(
    lock: RuntimeLock,
    workspace: Workspace,
    stage: str,
    args: list[str],
    *,
    timeout_s: float = STAGE_TIMEOUT_S,
    cancel_check: Callable[[], bool] | None = None,
    timestamps: bool = False,
) -> StageResult:
    """Run one Unity launch inside the verified containment and keep its process log.

    ``timestamps`` adds the editor's ``-timestamps`` flag, which prefixes every editor log line with
    its time (the TP1 probe reads them; production launches leave it off).
    """
    command = editor_command(
        lock.editor_path,
        ["-timestamps", *args] if timestamps else args,
        graphics_api=lock.graphics_api,
    )
    log_path = workspace.out / f"{stage}.process.log"
    started_at = datetime.now(UTC)
    started = time.monotonic()
    with log_path.open("wb") as stream:
        if cancel_check is None:
            exit_code = run_owned_process(command, timeout=timeout_s, stdout=stream)
        else:
            exit_code = run_owned_process(
                command, timeout=timeout_s, stdout=stream, cancel_check=cancel_check
            )
    return StageResult(
        stage=stage,
        exit_code=exit_code,
        log_path=log_path,
        seconds=time.monotonic() - started,
        started_at=started_at,
    )


def run_build_tests(
    lock: RuntimeLock,
    workspace: Workspace,
    *,
    timeout_s: float = STAGE_TIMEOUT_S,
    cancel_check: Callable[[], bool] | None = None,
    timestamps: bool = False,
    phases: PhaseRecorder | None = None,
) -> SuiteResult:
    """Build the scene, then run the EditMode and PlayMode suites (plan T03).

    With ``timestamps`` every launch carries ``-timestamps``; with ``phases`` each launch is a phase
    named ``launch:<stage>`` (the TP1 probe; production calls pass neither).
    """
    project = str(workspace.root)
    out = str(workspace.out)
    result = SuiteResult(workspace=workspace)
    stages = [
        (
            "build",
            [
                "-batchmode",
                "-quit",
                "-projectPath",
                project,
                "-executeMethod",
                "SceneLab.Editor.SceneBuildEntry.Build",
                "-sceneLabSpec",
                str(workspace.spec_path),
                "-sceneLabEpisode",
                str(workspace.episode_path),
                "-sceneLabOut",
                out,
                "-logFile",
                str(workspace.out / "editor.log"),
            ],
        ),
        (
            "editmode",
            [
                "-batchmode",
                "-runTests",
                "-projectPath",
                project,
                "-testPlatform",
                "EditMode",
                "-testResults",
                str(workspace.out / "editmode.xml"),
                "-sceneLabOut",
                out,
                "-logFile",
                str(workspace.out / "editmode.log"),
            ],
        ),
        (
            "playmode",
            [
                "-batchmode",
                "-runTests",
                "-projectPath",
                project,
                "-testPlatform",
                "PlayMode",
                "-testResults",
                str(workspace.out / "playmode.xml"),
                "-sceneLabOut",
                out,
                "-sceneLabEpisode",
                str(workspace.episode_path),
                "-logFile",
                str(workspace.out / "playmode.log"),
            ],
        ),
    ]
    for stage, args in stages:
        options: dict[str, object] = {"timeout_s": timeout_s}
        if cancel_check is not None:
            options["cancel_check"] = cancel_check
        if timestamps:
            options["timestamps"] = True
        with phase_of(phases, f"launch:{stage}"):
            stage_result = run_stage(lock, workspace, stage, args, **options)  # type: ignore[arg-type]
        result.stages.append(stage_result)
        if phases is not None and stage_result.started_at is not None:
            phases.notes.setdefault("launches", []).append(
                {
                    "stage": stage,
                    "exit_code": stage_result.exit_code,
                    "started_at": stage_result.started_at.isoformat(timespec="microseconds"),
                    "seconds": round(stage_result.seconds, 4),
                    "log": stage_result.log_path.name,
                }
            )
        if stage_result.exit_code != 0:
            break
    return result
