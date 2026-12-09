#!/usr/bin/env python3
"""Run one Stage 3.1 Unity V3 job in a disposable workspace.

The suite copies ``UnityProjectV3``, builds the scene from the job's SceneSpecV3, runs the V3
EditMode tests, then runs the documented PlayMode test filtered to the job entry. It never edits
``UnityProjectV2`` and never trusts Unity's outcome as the verification verdict.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.contracts.v2.campaign import LOCK_HELD_ENV
from scenelab.ops.worker_lock import fair_worker_lock, held_worker_lock
from scenelab.paths import repo_root, var_dir
from scenelab.stage31.runtime_lock_v3 import (
    LOCK_PATH as RUNTIME_V3_LOCK_PATH,
)
from scenelab.stage31.runtime_lock_v3 import (
    SHADER_CATALOGUE_ID,
    RuntimeLockV3,
    as_runtime_lock,
    load_runtime_v3_lock,
)
from scenelab.workers import library_cache, shader_cache
from scenelab.workers.runtime import RuntimeLock, load_runtime_lock, template_sha256, verify_runtime

# Unity-internal failures of a build of a valid scene: infrastructure (retried under the policy), not the
# candidate's outcome. Seen 28 Oct: "Internal build system error. Request cancelled while reading the binlog."
INFRA_LOG_SIGNATURES: tuple[str, ...] = (
    "internal build system error",
    "request cancelled while reading the binlog",
)
EXIT_INFRA = 3
EXIT_FUNCTIONAL = 2
LOAD_MARKER = "[Project] Loading completed"
_STARTUP_UNLOAD = re.compile(r"Unloading \d+ Unused Serialized files")
_SHUTDOWN_NOISE = (
    "Application is shutting down",
    "ALC ILPP context",
    "IPCStream",
    "Microsoft.Hosting.Lifetime",
    "Unity.ILPP.Runner",
)
LOG_NAMES = (
    "build.log",
    "build.stdout.log",
    "editmode.log",
    "editmode.stdout.log",
    "playmode.log",
    "playmode.stdout.log",
)


# One workspace path for every job that may use a warm Library: the Library is bound to its absolute path,
# and jobs are serial under the worker lock, so the directory is recreated inside the lock.
FIXED_WORKSPACE = "stage31-current"
_OWNED_WORKSPACE: dict[str, Path] = {}


@dataclass(frozen=True)
class RuntimeSelection:
    lock: RuntimeLock
    unity: Path
    v3_lock: RuntimeLockV3 | None
    verification: Any
    template_sha256: str
    packages_lock_sha256: str


def _verify_project(lock: RuntimeLock, project: Path) -> Any:
    projected = lock.model_copy(
        update={
            "template_path": project,
            "template_sha256": template_sha256(project),
        }
    )
    return verify_runtime(projected)


def _select_runtime(
    args: argparse.Namespace,
    repository: Path,
    project: Path,
) -> RuntimeSelection:
    if args.shader_cache == "locked":
        path = (args.runtime_v3_lock or repository / RUNTIME_V3_LOCK_PATH).resolve()
        v3_lock = load_runtime_v3_lock(path)
        lock = as_runtime_lock(v3_lock, project.parent)
        lock = lock.model_copy(update={"template_path": project})
        verification = verify_runtime(lock)
        if not verification.valid:
            failed = [check.name for check in verification.checks if not check.passed]
            raise RuntimeError(f"worker does not match the Stage 3.1 runtime lock: {failed}")
        packages = hashlib.sha256(
            (project / "Packages" / "packages-lock.json").read_bytes()
        ).hexdigest()
        if packages != v3_lock.packages_lock_sha256:
            raise RuntimeError("UnityProjectV3 packages differ from the Stage 3.1 runtime lock")
        observed_template = template_sha256(project)
        if observed_template != v3_lock.template_sha256:
            raise RuntimeError("UnityProjectV3 template differs from the Stage 3.1 runtime lock")
        return RuntimeSelection(
            lock=lock,
            unity=Path(args.unity or v3_lock.editor_path),
            v3_lock=v3_lock,
            verification=verification,
            template_sha256=observed_template,
            packages_lock_sha256=packages,
        )

    runtime_path = (args.runtime_lock or repository / "config" / "runtime.lock.json").resolve()
    runtime = load_runtime_lock(runtime_path)
    template = template_sha256(project)
    packages = hashlib.sha256(
        (project / "Packages" / "packages-lock.json").read_bytes()
    ).hexdigest()
    return RuntimeSelection(
        lock=runtime,
        unity=Path(args.unity or runtime.editor_path),
        v3_lock=None,
        verification=None,
        template_sha256=template,
        packages_lock_sha256=packages,
    )


def _cache_key(selection: RuntimeSelection) -> shader_cache.CacheKey:
    if selection.lock.graphics_api is None:
        raise ValueError("the runtime lock has no graphics API")
    return shader_cache.CacheKey(
        unity_version=selection.lock.editor_version,
        graphics_api=selection.lock.graphics_api,
        template_sha256=selection.template_sha256,
        catalogue_sha256=hash_json({"catalogue": SHADER_CATALOGUE_ID}),
    )


def _seed_shader_cache(
    args: argparse.Namespace,
    selection: RuntimeSelection,
    project: Path,
) -> dict[str, Any]:
    record: dict[str, Any] = {"mode": args.shader_cache, "seeded": False}
    if args.shader_cache == "off":
        return record
    key = _cache_key(selection)
    record["key_id"] = key.key_id()
    store = (args.shader_cache_store or shader_cache.store_root()).resolve()
    record["store"] = str(store)
    if selection.v3_lock is not None:
        pin = next(
            (item for item in selection.v3_lock.shader_caches if item.key_id == key.key_id()),
            None,
        )
        if pin is None:
            raise RuntimeError("the Stage 3.1 runtime lock has no pin for this V3 shader key")
        entry, reason = shader_cache.lookup(key, store)
        if entry is None:
            raise RuntimeError(f"the pinned V3 shader cache is unavailable: {reason}")
        if entry.cache_sha256 != pin.cache_sha256:
            raise RuntimeError("the pinned V3 shader cache bytes differ from the runtime lock")
    else:
        entry, reason = shader_cache.lookup(key, store)
        record["reason"] = reason
        if entry is None:
            return record
    record["seeded_paths"] = shader_cache.seed(entry, project)
    record["seeded"] = True
    record["cache_sha256"] = entry.cache_sha256
    return record


def _clear_shader_cache_target(project: Path) -> list[str]:
    """Discard a copied snapshot's cache before the one-time deterministic seed.

    ``UnityProjectV3`` may contain a warm Library directory.  The suite copies that warm tree,
    but shader caches are keyed runtime state rather than part of the template: retaining them
    would either make seeding fail or bypass the selected key.
    """
    library = (project / "Library").resolve()
    if library.parent != project.resolve():
        raise ValueError("the shader-cache target is outside the workspace project")
    cleared: list[str] = []
    for name in shader_cache.CACHE_PATHS:
        target = library / name
        if target.is_symlink() or target.is_file():
            target.unlink()
            cleared.append(f"Library/{name}")
        elif target.is_dir():
            shutil.rmtree(target)
            cleared.append(f"Library/{name}")
    return cleared


def _publish_shader_cache(
    args: argparse.Namespace,
    selection: RuntimeSelection,
    project: Path,
    purpose: str,
) -> dict[str, Any]:
    record: dict[str, Any] = {"mode": args.shader_cache, "published": False}
    if args.shader_cache != "auto":
        return record
    key = _cache_key(selection)
    store = (args.shader_cache_store or shader_cache.store_root()).resolve()
    entry, reason = shader_cache.publish(
        project,
        key,
        store,
        source={
            "suite": "stage31-unity-v3",
            "purpose": purpose,
            "template_sha256": selection.template_sha256,
            "catalogue": SHADER_CATALOGUE_ID,
        },
    )
    record.update({"reason": reason, "store": str(store), "key_id": key.key_id()})
    if entry is not None:
        record.update(
            {
                "published": True,
                "cache_sha256": entry.cache_sha256,
                "files": entry.files,
                "bytes": entry.bytes,
            }
        )
    return record


def _library_key(selection: RuntimeSelection, workspace_project: Path) -> library_cache.LibraryKey:
    """The key of the tree as COPIED into the workspace.  The selection was made before the worker lock was
    held; a job can wait for it for a long time, and the copy is what the editor will open, so the hashes are
    taken from the copy (a stale hash would label a Library with a tree it was not made from)."""
    return library_cache.LibraryKey(
        unity_version=selection.lock.editor_version,
        graphics_api=str(selection.lock.graphics_api or ""),
        template_sha256=template_sha256(workspace_project),
        packages_lock_sha256=hashlib.sha256(
            (workspace_project / "Packages" / "packages-lock.json").read_bytes()
        ).hexdigest(),
        workspace_path=str(workspace_project),
    )


def _seed_library(
    args: argparse.Namespace, selection: RuntimeSelection, project: Path
) -> dict[str, Any]:
    """Seed the workspace with the primed Library for this tree, or say why the job opens cold."""
    record: dict[str, Any] = {"mode": args.library_cache, "hit": False}
    if args.library_cache == "off":
        return record
    key = _library_key(selection, project)
    store = (args.library_cache_store or library_cache.store_root()).resolve()
    record.update(key_id=key.key_id(), store=str(store), verify=args.library_verify)
    entry, reason = library_cache.lookup(key, store, verify=args.library_verify)
    record["reason"] = reason
    if entry is None:
        return record
    if args.library_cache == "locked":
        pins = selection.v3_lock.warm_library_snapshots if selection.v3_lock is not None else []
        pin = next((p for p in pins if p.key_id == key.key_id()), None)
        if pin is None or pin.snapshot_sha256 != entry.snapshot_sha256:
            record["reason"] = "the entry is not pinned by the runtime lock"
            return record
    started = time.monotonic()
    library_cache.seed(entry, project)
    record.update(
        hit=True,
        snapshot_sha256=entry.snapshot_sha256,
        files=entry.files,
        bytes=entry.bytes,
        seed_copy_s=round(time.monotonic() - started, 3),
    )
    return record


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _retain_job(job_path: Path, out: Path) -> Path:
    retained = out / "job.json"
    if job_path != retained:
        shutil.copy2(job_path, retained)
    return retained


def _run_stage(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    log: Path,
    timeout_s: float,
    job_deadline: float | None,
    load_timeout_s: float | None,
) -> dict[str, Any]:
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with log.open("w", encoding="utf-8", newline="\n") as handle:
        process = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=os.name != "nt",
        )
        stopped: str | None = None
        loaded_s: float | None = None
        next_probe = started
        while True:
            code = process.poll()
            if code is not None:
                break
            now = time.monotonic()
            if loaded_s is None and now >= next_probe:
                # The measured time to load, for the K2 watchdog (p99.9 x 1.5); 0.5 s resolution.
                next_probe = now + 0.5
                if _project_loaded(log, command):
                    loaded_s = round(now - started, 3)
            if (
                stopped is None
                and load_timeout_s is not None
                and now - started >= load_timeout_s
                and not _project_loaded(log, command)
            ):
                stopped = "editor_hang"
            elif stopped is None and job_deadline is not None and now >= job_deadline:
                # The deadline counts from the start of the suite, the build included, so it can
                # arrive before the load watchdog does: an editor that never loaded the project
                # ran nothing of the candidate, and that is the retryable hang, not a functional
                # timeout.
                stopped = "job_timeout" if _project_loaded(log, command) else "editor_hang"
            elif stopped is None and now - started >= timeout_s:
                stopped = "suite_timeout"
            if stopped is not None:
                _stop_process_tree(process)
                code = process.poll()
                break
            time.sleep(0.1)
    result = {
        "exit_code": code,
        "timed_out": stopped is not None,
        "seconds": round(time.monotonic() - started, 3),
        "log": str(log),
        "load_s": loaded_s,
    }
    if stopped is not None:
        result["stopped"] = stopped
    return result


def _infra_signature(log: Path) -> str | None:
    """The first Unity-internal failure signature in a build log, or None."""
    try:
        text = log.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return None
    for signature in INFRA_LOG_SIGNATURES:
        if signature in text:
            return signature
    return None


def _stop_process_tree(process: subprocess.Popen[Any]) -> None:
    if process.poll() is not None:
        return
    if os.name != "nt":
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    with suppress(subprocess.TimeoutExpired):
        process.wait(timeout=2)
    if process.poll() is None:
        if os.name != "nt":
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=2)


def _unity_log(command: list[str], fallback: Path) -> Path:
    """Unity's own log (``-logFile``). The stage's stdout file stays empty: Unity writes the log file."""
    if "-logFile" in command:
        index = command.index("-logFile")
        if index + 1 < len(command):
            return Path(command[index + 1])
    return fallback


def _project_loaded(log: Path, command: list[str]) -> bool:
    log = _unity_log(command, log)
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    stage_is_build = "-executeMethod" in command
    if not stage_is_build:
        return LOAD_MARKER in text
    matches = list(_STARTUP_UNLOAD.finditer(text))
    if not matches:
        return False
    after = text[matches[-1].end() :].splitlines()[1:]
    return bool(
        [
            line
            for line in after
            if line.strip() and not any(item in line for item in _SHUTDOWN_NOISE)
        ]
    )


@contextmanager
def _lock(purpose: str):
    if os.environ.get(LOCK_HELD_ENV):
        with held_worker_lock("stage31-suite", purpose) as hold:
            yield hold
    else:
        with fair_worker_lock("stage31-suite", purpose) as hold:
            yield hold


def run(args: argparse.Namespace) -> int:
    repository = repo_root()
    source_job_path = args.job.resolve()
    project = (args.project or repository / "UnityProjectV3").resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    # Build and PlayMode must consume the same immutable bytes. A generated task file can
    # otherwise be regenerated between stages, producing evidence for a different candidate.
    job_path = _retain_job(source_job_path, out)
    job = loads_strict(job_path.read_bytes())
    if not isinstance(job, dict):
        raise ValueError("job JSON must be an object")
    seed = int(job.get("seed", 0))
    purpose = str(job.get("purpose_token") or args.purpose or "stage31")
    if not project.is_dir():
        raise FileNotFoundError(f"{project} does not exist")
    selection = _select_runtime(args, repository, project)
    unity = selection.unity
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":2")
    env.setdefault("XAUTHORITY", str(Path.home() / ".Xauthority"))
    workspace_root = var_dir() / "ws"
    workspace_root.mkdir(parents=True, exist_ok=True)
    use_fixed_workspace = args.library_cache != "off"
    if use_fixed_workspace:
        workspace = workspace_root / FIXED_WORKSPACE  # created inside the worker lock
    else:
        workspace = Path(tempfile.mkdtemp(prefix=f"stage31-{purpose[:24]}-", dir=workspace_root))
    workspace_project = workspace / "UnityProjectV3"
    build_out = workspace / "build"
    edit_results = workspace / "editmode.xml"
    play_results = workspace / "playmode.xml"
    started = time.monotonic()
    job_deadline = started + args.job_timeout_s if args.job_timeout_s is not None else None
    summary: dict[str, Any] = {
        "schema_version": "stage31-unity-suite/v1",
        "job": str(source_job_path),
        "job_snapshot": str(job_path),
        "purpose": purpose,
        "seed": seed,
        "unity": str(unity),
        "template_sha256": selection.template_sha256,
        "runtime_lock": {
            "path": str(
                (args.runtime_v3_lock or repository / RUNTIME_V3_LOCK_PATH).resolve()
                if selection.v3_lock is not None
                else (args.runtime_lock or repository / "config" / "runtime.lock.json").resolve()
            ),
            "v3": selection.v3_lock is not None,
            "verified": bool(selection.verification and selection.verification.valid),
        },
        "workspace": str(workspace),
        "stages": [],
        "load_watchdog_s": args.load_watchdog_s,
        "job_timeout_s": args.job_timeout_s,
        "error": None,
        "attention": None,
    }
    try:
        with _lock(purpose):
            if use_fixed_workspace:
                shutil.rmtree(workspace, ignore_errors=True)
                workspace.mkdir()
                _OWNED_WORKSPACE["path"] = workspace
            shutil.copytree(project, workspace_project, symlinks=True)
            summary["library_cache"] = _seed_library(args, selection, workspace_project)
            if args.shader_cache != "off":
                summary["workspace_shader_cache_cleared"] = _clear_shader_cache_target(
                    workspace_project
                )
            summary["shader_cache"] = _seed_shader_cache(args, selection, workspace_project)
            common = [str(unity), "-batchmode", "-projectPath", str(workspace_project)]
            build = _run_stage(
                [
                    *common,
                    "-quit",
                    "-executeMethod",
                    "SceneLab.V3.Editor.BuildEntryV3.Build",
                    "-sceneLabV3Job",
                    str(job_path),
                    "-sceneLabOut",
                    str(build_out),
                    "-logFile",
                    str(workspace / "build.log"),
                ],
                cwd=workspace,
                env=env,
                log=workspace / "build.stdout.log",
                timeout_s=args.timeout_s,
                job_deadline=job_deadline,
                load_timeout_s=args.load_watchdog_s,
            )
            build["stage"] = "build"
            summary["stages"].append(build)
            if build.get("stopped"):
                return _stop_result(
                    summary,
                    build,
                    out,
                    workspace,
                    args.keep_workspace,
                )
            if build["exit_code"] != 0:
                signature = _infra_signature(workspace / "build.log")
                if signature is not None:
                    summary["error"] = f"build failed: Unity internal error ({signature})"
                    summary["infra_reason"] = "unity_crash"
                    return _finish(out, summary, EXIT_INFRA, workspace, args.keep_workspace)
                summary["error"] = "build failed"
                return _finish(out, summary, EXIT_FUNCTIONAL, workspace, args.keep_workspace)
            if not args.skip_editmode:
                edit = _run_stage(
                    [
                        *common,
                        "-runTests",
                        "-testPlatform",
                        "EditMode",
                        "-testFilter",
                        "SceneLab.V3",
                        "-testResults",
                        str(edit_results),
                        "-logFile",
                        str(workspace / "editmode.log"),
                    ],
                    cwd=workspace,
                    env=env,
                    log=workspace / "editmode.stdout.log",
                    timeout_s=args.timeout_s,
                    job_deadline=job_deadline,
                    load_timeout_s=args.load_watchdog_s,
                )
                edit["stage"] = "editmode"
                summary["stages"].append(edit)
                if edit.get("stopped"):
                    return _stop_result(
                        summary,
                        edit,
                        out,
                        workspace,
                        args.keep_workspace,
                    )
                if edit["exit_code"] != 0:
                    if edit_results.is_file():
                        shutil.copy2(edit_results, out / "editmode-results.xml")
                    summary["error"] = "EditMode tests failed"
                    return _finish(out, summary, EXIT_FUNCTIONAL, workspace, args.keep_workspace)
            play = _run_stage(
                [
                    *common,
                    "-runTests",
                    "-testPlatform",
                    "PlayMode",
                    "-testFilter",
                    args.playmode_filter,
                    "-testResults",
                    str(play_results),
                    "-sceneLabV3Scene",
                    "Assets/SceneLabV3/Scenes/episode.unity",
                    "-sceneLabV3ControlScene",
                    "Assets/SceneLabV3/Scenes/control.unity",
                    "-sceneLabV3Job",
                    str(job_path),
                    "-sceneLabOut",
                    str(out),
                    "-sceneLabSeed",
                    str(seed),
                    # The frozen perturbation profile: the seed draws the episode's jitter from it
                    # and its hash goes into the episode receipt.
                    "-sceneLabV3Perturbations",
                    str(repo_root() / "config" / "stage31_perturbations.json"),
                    "-logFile",
                    str(workspace / "playmode.log"),
                ],
                cwd=workspace,
                env=env,
                log=workspace / "playmode.stdout.log",
                timeout_s=args.timeout_s,
                job_deadline=job_deadline,
                load_timeout_s=args.load_watchdog_s,
            )
            play["stage"] = "playmode"
            summary["stages"].append(play)
            if play.get("stopped"):
                return _stop_result(
                    summary,
                    play,
                    out,
                    workspace,
                    args.keep_workspace,
                )
            if play["exit_code"] != 0:
                if play_results.is_file():
                    shutil.copy2(play_results, out / "playmode-results.xml")
                summary["error"] = "PlayMode episode failed"
                return _finish(out, summary, EXIT_FUNCTIONAL, workspace, args.keep_workspace)
            for path in build_out.glob("*"):
                if path.is_file():
                    shutil.copy2(path, out / path.name)
            if edit_results.is_file():
                shutil.copy2(edit_results, out / "editmode-results.xml")
            if play_results.is_file():
                shutil.copy2(play_results, out / "playmode-results.xml")
            summary["shader_cache"]["publish"] = _publish_shader_cache(
                args,
                selection,
                workspace_project,
                purpose,
            )
            summary["worker_seconds"] = round(time.monotonic() - started, 3)
            return _finish(out, summary, 0, workspace, args.keep_workspace)
    except subprocess.TimeoutExpired as exc:
        summary["error"] = f"suite timeout: {exc}"
        summary["infra_reason"] = "suite_timeout"
        return _finish(out, summary, EXIT_INFRA, workspace, args.keep_workspace)
    except Exception as exc:
        summary["attention"] = f"{type(exc).__name__}: {exc}"
        return _finish(out, summary, EXIT_INFRA, workspace, args.keep_workspace)


def prime_library(args: argparse.Namespace) -> int:
    """Open the pristine template once under the worker lock and store its Library as the tree's entry."""
    repository = repo_root()
    project = (args.project or repository / "UnityProjectV3").resolve()
    selection = _select_runtime(args, repository, project)
    env = dict(os.environ)
    env.setdefault("DISPLAY", ":2")
    env.setdefault("XAUTHORITY", str(Path.home() / ".Xauthority"))
    workspace_root = var_dir() / "ws"
    workspace_root.mkdir(parents=True, exist_ok=True)
    workspace = workspace_root / FIXED_WORKSPACE
    workspace_project = workspace / "UnityProjectV3"
    store = (args.library_cache_store or library_cache.store_root()).resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {"schema_version": "stage31-library-prime/v1", "store": str(store)}
    with _lock("prime-library"):
        shutil.rmtree(workspace, ignore_errors=True)
        workspace.mkdir()
        _OWNED_WORKSPACE["path"] = workspace
        try:
            shutil.copytree(project, workspace_project, symlinks=True)
            key = _library_key(selection, workspace_project)  # from the copy, inside the lock
            result.update(key=key.as_json(), key_id=key.key_id())
            existing, reason = library_cache.lookup(key, store, verify="full")
            if existing is not None:
                result.update(
                    primed=False,
                    reason="the key already has a valid entry",
                    snapshot_sha256=existing.snapshot_sha256,
                )
                _write_json(out / "prime.json", result)
                print(json.dumps(result, sort_keys=True))
                return 0
            launch = _run_stage(
                [
                    str(selection.unity),
                    "-batchmode",
                    "-quit",
                    "-projectPath",
                    str(workspace_project),
                    "-logFile",
                    str(workspace / "prime.log"),
                ],
                cwd=workspace,
                env=env,
                log=workspace / "prime.stdout.log",
                timeout_s=args.timeout_s,
                job_deadline=None,
                load_timeout_s=args.load_watchdog_s,
            )
            result["launch"] = launch
            if launch["exit_code"] != 0:
                shutil.copy2(workspace / "prime.log", out / "prime.log")
                result.update(primed=False, reason="the priming launch failed")
                _write_json(out / "prime.json", result)
                print(json.dumps(result, sort_keys=True))
                return EXIT_INFRA
            publishing = time.monotonic()
            entry, reason = library_cache.publish(
                workspace_project / "Library",
                key,
                store,
                source={
                    "suite": "stage31-unity-v3",
                    "prime": True,
                    "template_sha256": selection.template_sha256,
                    "packages_lock_sha256": selection.packages_lock_sha256,
                },
            )
            result.update(
                primed=entry is not None,
                reason=reason,
                publish_s=round(time.monotonic() - publishing, 1),
            )
            if entry is not None:
                result.update(
                    snapshot_sha256=entry.snapshot_sha256, files=entry.files, bytes=entry.bytes
                )
            shutil.copy2(workspace / "prime.log", out / "prime.log")
        finally:
            shutil.rmtree(workspace, ignore_errors=True)
    _write_json(out / "prime.json", result)
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("primed") else EXIT_INFRA


def _stop_result(
    summary: dict[str, Any],
    stage: dict[str, Any],
    out: Path,
    workspace: Path,
    keep_workspace: bool,
) -> int:
    reason = str(stage.get("stopped"))
    stage_name = str(stage.get("stage"))
    summary["error"] = f"{stage_name} stopped: {reason}"
    if reason == "job_timeout":
        return _finish(out, summary, EXIT_FUNCTIONAL, workspace, keep_workspace)
    summary["infra_reason"] = reason
    return _finish(out, summary, EXIT_INFRA, workspace, keep_workspace)


def _preserve_diagnostics(workspace: Path, out: Path, summary: dict[str, Any]) -> None:
    """Copy bounded logs and build/test evidence before the workspace is removed."""
    copied: dict[str, str] = {}
    for name in LOG_NAMES:
        source = workspace / name
        if not source.is_file():
            continue
        destination = out / name
        shutil.copy2(source, destination)
        copied[str(source)] = str(destination)
    for stage in summary.get("stages", []):
        if not isinstance(stage, dict):
            continue
        stage_log = stage.get("log")
        if isinstance(stage_log, str) and stage_log in copied:
            stage["log"] = copied[stage_log]
    build_directory = workspace / "build"
    if build_directory.is_dir():
        for source in sorted(build_directory.iterdir()):
            if source.is_file():
                destination = out / source.name
                shutil.copy2(source, destination)
                copied[str(source)] = str(destination)
    for source, destination_name in (
        (workspace / "editmode.xml", "editmode-results.xml"),
        (workspace / "playmode.xml", "playmode-results.xml"),
    ):
        if source.is_file():
            destination = out / destination_name
            shutil.copy2(source, destination)
            copied[str(source)] = str(destination)
    summary["diagnostics"] = sorted(copied.values())


def _finish(
    out: Path,
    summary: dict[str, Any],
    code: int,
    workspace: Path,
    keep_workspace: bool,
) -> int:
    summary["exit_code"] = code
    summary["wall_s"] = round(
        sum(float(stage.get("seconds") or 0) for stage in summary["stages"]), 3
    )
    summary.setdefault("worker_seconds", summary["wall_s"])
    summary["workspace_retained"] = keep_workspace
    _preserve_diagnostics(workspace, out, summary)
    # The fixed workspace belongs to whoever holds the worker lock: a run that never got the lock must
    # not remove it.
    owned = workspace.name != FIXED_WORKSPACE or _OWNED_WORKSPACE.get("path") == workspace
    if keep_workspace and owned and workspace.name == FIXED_WORKSPACE and workspace.is_dir():
        kept = workspace.with_name(f"{FIXED_WORKSPACE}-kept-{uuid.uuid4().hex[:8]}")
        shutil.move(str(workspace), str(kept))
        summary["workspace"] = str(kept)
    _write_json(out / "summary.json", summary)
    if not keep_workspace and owned:
        shutil.rmtree(workspace, ignore_errors=True)
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--job", type=Path, default=None)
    parser.add_argument("--project", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--purpose", default=None)
    parser.add_argument("--unity", default=None)
    parser.add_argument("--runtime-lock", type=Path, default=None)
    parser.add_argument(
        "--runtime-v3-lock",
        type=Path,
        default=None,
        help="the Stage 3.1 runtime lock used by --shader-cache locked",
    )
    parser.add_argument(
        "--shader-cache",
        choices=("off", "auto", "locked"),
        default="auto",
        help="seed/publish the V3 shader cache; locked also verifies the V3 runtime lock",
    )
    parser.add_argument("--shader-cache-store", type=Path, default=None)
    parser.add_argument(
        "--skip-editmode",
        action="store_true",
        help="skip the EditMode suite (the benchmark profile; the full suites run in health runs)",
    )
    parser.add_argument(
        "--playmode-filter",
        default="SceneLab.V3",
        help="Unity PlayMode test filter; defaults to the complete V3 suite",
    )
    parser.add_argument("--timeout-s", type=float, default=900.0)
    parser.add_argument(
        "--load-watchdog-s",
        type=float,
        default=None,
        help="stop a launch that has not loaded the project within this many seconds",
    )
    parser.add_argument(
        "--job-timeout-s",
        type=float,
        default=None,
        help="whole-job budget, counted from the start of the build launch",
    )
    parser.add_argument("--keep-workspace", action="store_true")
    parser.add_argument(
        "--library-cache",
        choices=("off", "auto", "locked"),
        default="off",
        help="seed the workspace with a primed, hash-checked Library (one fixed workspace path); "
        "locked also requires the V3 runtime lock to pin the entry; a miss opens the project cold",
    )
    parser.add_argument("--library-cache-store", type=Path, default=None)
    parser.add_argument(
        "--library-verify",
        choices=("stat", "full"),
        default="stat",
        help="how the entry is checked against its manifest before it is used",
    )
    parser.add_argument(
        "--prime-library",
        action="store_true",
        help="make the Library entry for the current tree (one launch of the pristine template, no job) and exit",
    )
    args = parser.parse_args(argv)
    if args.job is None and not args.prime_library:
        parser.error("--job is required unless --prime-library")
    try:
        return prime_library(args) if args.prime_library else run(args)
    except (OSError, ValueError) as exc:
        out = args.out.resolve()
        out.mkdir(parents=True, exist_ok=True)
        _write_json(
            out / "summary.json",
            {
                "schema_version": "stage31-unity-suite/v1",
                "exit_code": EXIT_INFRA,
                "attention": f"harness_defect: {type(exc).__name__}: {exc}",
            },
        )
        print(str(exc), file=sys.stderr)
        return EXIT_INFRA


if __name__ == "__main__":
    sys.exit(main())
