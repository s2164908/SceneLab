"""T00 runtime pins and fail-closed smoke verification.

This module does not discover/install Unity, activate a licence or select a patch. A runtime
lock is written only after an operator supplies an installed editor and owned GPU template.
"""

from __future__ import annotations

import io
import json
import os
import platform
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import suppress
from pathlib import Path, PureWindowsPath
from typing import IO, Annotated, Any, Literal

import numpy as np
import OpenEXR
from defusedxml import ElementTree
from PIL import Image
from pydantic import AfterValidator, Field, StringConstraints

from scenelab.contracts.common import (
    ContractModel,
    SchemaVersion,
    Sha256Hex,
    StrictBool,
    canonical_json_bytes,
    hash_json,
    loads_strict,
    sha256_hex,
)
from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.workers import gpu, monitor, posix_guard, windows_job


def _absolute_path(value: Path) -> Path:
    # The lock pins the Windows worker's drive paths, so a POSIX host reading it must accept them.
    if not (value.is_absolute() or PureWindowsPath(str(value)).is_absolute()):
        raise ValueError("runtime paths must be absolute")
    return value


AbsolutePath = Annotated[Path, AfterValidator(_absolute_path)]
ExactEditorVersion = Annotated[
    str, StringConstraints(strict=True, pattern=r"^\d+\.\d+\.\d+[fp]\d+$")
]
ExactPackageVersion = Annotated[str, StringConstraints(strict=True, pattern=r"^\d+\.\d+\.\d+$")]
Identity = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1)]


GraphicsApi = Literal["Metal", "Vulkan", "Direct3D11", "Direct3D12", "OpenGLCore"]

# The editor's command-line switch that forces each graphics device type.
_FORCE_GRAPHICS_FLAGS: dict[str, str] = {
    "Metal": "-force-metal",
    "Vulkan": "-force-vulkan",
    "Direct3D11": "-force-d3d11",
    "Direct3D12": "-force-d3d12",
    "OpenGLCore": "-force-glcore",
}


class RuntimeLock(ContractModel):
    """Exact executable, package, source-template and intended-worker identity pins.

    GPU driver version is the actual worker driver identifier, not an inferred compatibility
    claim. Only GPU rendering is accepted. Licence keys/tokens are forbidden extra fields.

    ``graphics_api`` optionally pins the graphics device: every launch forces it and a capture on
    another device fails. ``None`` keeps the editor's default device (the stage 1 Windows lock);
    it is left out of the canonical form, so a lock without the pin keeps its hash.
    """

    schema_version: SchemaVersion = "1.0"
    editor_version: ExactEditorVersion
    editor_path: AbsolutePath
    editor_sha256: Sha256Hex
    host_os: Literal["Darwin", "Linux", "Windows"]
    gpu_name: Identity
    gpu_driver_version: Identity
    urp_version: ExactPackageVersion
    test_framework_version: ExactPackageVersion
    packages_lock_sha256: Sha256Hex
    template_path: AbsolutePath
    template_sha256: Sha256Hex
    render_mode: Literal["gpu"]
    licence_mode: Literal["personal", "pro", "enterprise", "build_server"]
    concurrent_worker_allowance: Annotated[int, Field(strict=True, ge=1, le=2)]
    graphics_api: GraphicsApi | None = None

    def canonical_json(self) -> bytes:
        return canonical_json_bytes(self.to_lock_json())

    def to_lock_json(self) -> dict[str, Any]:
        """The lock as written to disk: an unset graphics pin is omitted, not null."""
        payload = self.model_dump(mode="json")
        if payload.get("graphics_api") is None:
            payload.pop("graphics_api", None)
        return payload


def editor_command(
    editor_path: Path, args: Sequence[str], *, graphics_api: GraphicsApi | None = None
) -> list[str]:
    """One editor launch: the pinned executable, the forced graphics device if any, then args."""
    forced = [_FORCE_GRAPHICS_FLAGS[graphics_api]] if graphics_api is not None else []
    return [str(editor_path), *forced, *args]


class RuntimeCheck(ContractModel):
    name: str
    passed: StrictBool
    message: str
    observed: Any = None
    expected: Any = None


class RuntimeVerification(ContractModel):
    schema_version: SchemaVersion = "1.0"
    runtime_lock_sha256: Sha256Hex
    valid: StrictBool
    checks: list[RuntimeCheck]


class SmokeReport(ContractModel):
    schema_version: SchemaVersion = "1.0"
    runtime_lock_sha256: Sha256Hex
    valid: StrictBool
    output_dir: AbsolutePath
    verification: RuntimeVerification
    checks: list[RuntimeCheck]
    artifact_sha256: dict[str, Sha256Hex] = Field(default_factory=dict)


class RuntimeCapture(ContractModel):
    """Required runtime.json produced by the owned GPU capture entry point.

    The entry point must report observed worker identity; copying desired pins from the lock
    does not establish GPU/driver evidence. Keys/license credentials never belong here.
    """

    schema_version: SchemaVersion
    editor_version: ExactEditorVersion
    host_os: Literal["Darwin", "Linux", "Windows"]
    gpu_name: Identity
    gpu_driver_version: Identity
    render_mode: Literal["gpu"]
    graphics_device_type: GraphicsApi
    render_pipeline: Literal["UniversalRenderPipeline"]
    linear_color_space: StrictBool


def load_runtime_lock(path: Path) -> RuntimeLock:
    """Load one explicit lock; reject duplicate keys, nonfinite JSON and extra fields."""
    return RuntimeLock.model_validate(loads_strict(path.read_bytes()))


def _file_sha256(path: Path) -> str:
    # Bounded chunks avoid loading a large editor executable into memory.
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _is_reparse_point(metadata: os.stat_result) -> bool:
    """True for any Windows reparse point: symlink, junction, mount point, cloud placeholder.

    ``os.path.islink`` is false for an NTFS junction, which can be created without any privilege,
    so link containment on Windows must read the file attributes. Always false off Windows.
    """
    return bool(getattr(metadata, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)


def _is_link(path: Path) -> bool:
    """Symlink or reparse point (junction); the entry itself is inspected, never its target."""
    metadata = path.lstat()
    return stat.S_ISLNK(metadata.st_mode) or _is_reparse_point(metadata)


def _template_files(template: Path, directory: str) -> Iterator[Path]:
    """Yield the regular files under ``template/directory``, refusing every link.

    ``rglob`` would follow a junction into another tree (or around a loop) before the caller could
    reject it, so the walk inspects each entry itself and never descends into a link.
    """
    root = template / directory
    if not root.is_dir() or _is_link(root):
        raise ValueError(f"template requires a real {directory} directory")
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                path = Path(entry.path)
                metadata = entry.stat(follow_symlinks=False)
                if stat.S_ISLNK(metadata.st_mode) or _is_reparse_point(metadata):
                    raise ValueError(
                        f"template source link is forbidden: {path.relative_to(template)}"
                    )
                if stat.S_ISDIR(metadata.st_mode):
                    pending.append(path)
                elif stat.S_ISREG(metadata.st_mode):
                    yield path


def template_sha256(template: Path) -> str:
    """Hash sorted Assets/Packages/ProjectSettings file paths and SHA-256s.

    Generated Library/Temp/Logs and checkout metadata are excluded. A link or reparse point in the
    source tree is rejected so a copied template cannot escape its source boundary or omit linked
    data.
    """
    records = []
    for directory in ("Assets", "Packages", "ProjectSettings"):
        for path in _template_files(template, directory):
            records.append(
                {"path": path.relative_to(template).as_posix(), "sha256": _file_sha256(path)}
            )
    return hash_json(sorted(records, key=lambda record: record["path"]))


def resolve_template(lock: RuntimeLock, repo: Path | None = None) -> Path:
    """The template a launch uses: this checkout's own ``UnityProject`` when it is the pinned one.

    The lock pins the template by hash; its path names where the checkout that wrote the lock keeps
    it. A clean clone on the same worker would otherwise read that other checkout's template (found by
    the X5 rehearsal, 2026-10-14), so a checkout whose own ``UnityProject`` hashes to the pinned value
    uses it. Any other checkout falls back to the pinned path, whose hash every launch still verifies.
    """
    from scenelab.paths import repo_root

    local = (repo or repo_root()) / "UnityProject"
    try:
        if (
            local.resolve() != lock.template_path.resolve()
            and local.is_dir()
            and template_sha256(local) == lock.template_sha256
        ):
            return local
    except (OSError, ValueError, SceneLabError):  # an unreadable or linked copy is never preferred
        pass
    return lock.template_path


def _check(name: str, observed: Any, expected: Any, message: str) -> RuntimeCheck:
    return RuntimeCheck(
        name=name,
        passed=observed == expected,
        message=message,
        observed=observed,
        expected=expected,
    )


def _failure(name: str, exc: Exception | str) -> RuntimeCheck:
    return RuntimeCheck(name=name, passed=False, message=str(exc)[:2000])


_VERSION_TIMEOUT_SECONDS = 30.0
_SMOKE_TIMEOUT_SECONDS = 300.0
_CLEANUP_TIMEOUT_SECONDS = 2.0
_GUARD_START_TIMEOUT_SECONDS = 10.0
# The guard runs from the very file this process imported, so a supervisor whose ``scenelab`` comes
# from ``PYTHONPATH`` (a worktree run with another checkout's environment, CONTRIBUTING.md) never
# starts another checkout's guard; ``-I`` keeps the guard's own imports to the standard library.
_GROUP_GUARD_SCRIPT = Path(posix_guard.__file__).resolve()


if sys.platform != "win32":

    def _stop_owned_process_group(process: subprocess.Popen[bytes]) -> None:
        """Stop only the new POSIX session created for this launch, then reap its leader.

        Descendants receive TERM together, with a bounded grace period, then KILL even when the
        parent exited first. Group disappearance is checked before any evidence is inspected.
        """
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            process.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)
            return
        with suppress(subprocess.TimeoutExpired):
            process.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)
        deadline = time.monotonic() + _CLEANUP_TIMEOUT_SECONDS
        while True:
            try:
                os.killpg(process.pid, 0)
            except ProcessLookupError:
                return
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(
                    process.args,
                    _CLEANUP_TIMEOUT_SECONDS,
                    stderr="Owned process group did not disappear after cleanup",
                )
            time.sleep(0.01)

    def _start_group_guard(group: int) -> subprocess.Popen[bytes]:
        """Start the ``posix_guard`` that stops ``group`` if this process dies before it can.

        The guard has a session of its own, and only this process holds its standard input. A
        guard that does not report ready fails the launch closed, like a missing containment.
        """
        guard = subprocess.Popen(
            [sys.executable, "-I", str(_GROUP_GUARD_SCRIPT), str(group)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            start_new_session=True,
        )
        if guard.stdout is not None:
            with guard.stdout:
                readable, _, _ = select.select([guard.stdout], [], [], _GUARD_START_TIMEOUT_SECONDS)
                if readable and guard.stdout.readline() == posix_guard.READY:
                    return guard
        guard.kill()
        guard.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)
        raise OSError("Unity execution is blocked: the process-group guard did not start")

    def _release_group_guard(guard: subprocess.Popen[bytes]) -> None:
        """Tell the guard the group was stopped here, then reap the guard."""
        try:
            if guard.stdin is not None:
                with guard.stdin:
                    guard.stdin.write(posix_guard.RELEASED)
            guard.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)
        except (OSError, subprocess.TimeoutExpired):
            guard.kill()  # the group is already stopped, so nothing is left for it to do
            guard.wait(timeout=_CLEANUP_TIMEOUT_SECONDS)

else:

    def _stop_owned_process_group(process: subprocess.Popen[bytes]) -> None:
        raise OSError("POSIX process groups do not exist on Windows; use the Job Object supervisor")

    def _start_group_guard(group: int) -> subprocess.Popen[bytes]:
        raise OSError("POSIX process groups do not exist on Windows; use the Job Object supervisor")

    def _release_group_guard(guard: subprocess.Popen[bytes]) -> None:
        raise OSError("POSIX process groups do not exist on Windows; use the Job Object supervisor")


def _containment_mechanism() -> Literal["posix_process_group", "windows_job_object"] | None:
    """The one place that decides which verified containment applies, or None to fail closed.

    ``verify_runtime`` and ``_run_owned_process`` both consult this, so the check that authorises a
    launch and the guard that performs it cannot disagree. Any platform that is neither verified
    POSIX nor Windows with the Job Object supervisor (for example FreeBSD) gets no mechanism.
    """
    system = platform.system()
    if system in {"Darwin", "Linux"} and os.name == "posix":
        return "posix_process_group"
    if system == "Windows" and os.name == "nt":
        return "windows_job_object"
    return None


def _run_owned_process(
    command: Sequence[str],
    *,
    timeout: float,
    stdout: IO[bytes],
    cancel_check: Callable[[], bool] | None = None,
) -> int:
    """Supervise a launch without pipes retained by descendants or unrelated process kills."""
    mechanism = _containment_mechanism()
    if mechanism == "windows_job_object":
        if cancel_check is not None:
            return windows_job.run_in_job(
                command,
                timeout=timeout,
                stdout=stdout,
                grace_s=_CLEANUP_TIMEOUT_SECONDS,
                cleanup_s=_CLEANUP_TIMEOUT_SECONDS,
                cancel_check=cancel_check,
            )
        return windows_job.run_in_job(
            command,
            timeout=timeout,
            stdout=stdout,
            grace_s=_CLEANUP_TIMEOUT_SECONDS,
            cleanup_s=_CLEANUP_TIMEOUT_SECONDS,
        )
    if mechanism != "posix_process_group":
        raise OSError(
            "Unity execution is blocked: no verified process-tree containment exists for "
            f"platform {platform.system()!r}"
        )
    process = subprocess.Popen(
        list(command), stdout=stdout, stderr=subprocess.STDOUT, shell=False, start_new_session=True
    )
    guard: subprocess.Popen[bytes] | None = None
    try:
        # The finally block below never runs if this process is killed outright; the guard then
        # stops the group instead, as closing a Job Object's handle does on Windows.
        guard = _start_group_guard(process.pid)
        if cancel_check is None:
            return process.wait(timeout=timeout)
        deadline = time.monotonic() + timeout
        while process.poll() is None:
            if cancel_check():
                raise SceneLabError("process cancellation requested", code=ErrorCode.CANCELLED)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            with suppress(subprocess.TimeoutExpired):
                process.wait(timeout=min(0.1, remaining))
        return process.wait(timeout=0)
    finally:
        try:
            _stop_owned_process_group(process)
        finally:
            if guard is not None:
                _release_group_guard(guard)


def run_owned_process(
    command: Sequence[str],
    *,
    timeout: float,
    stdout: IO[bytes],
    cancel_check: Callable[[], bool] | None = None,
) -> int:
    """Public seam over the verified containment mechanism for T03/T04 launchers.

    Callers must hold a verified ``RuntimeLock``; this function only owns the process tree.
    """
    if cancel_check is None:
        return _run_owned_process(command, timeout=timeout, stdout=stdout)
    return _run_owned_process(command, timeout=timeout, stdout=stdout, cancel_check=cancel_check)


def _package_checks(lock: RuntimeLock, template: Path) -> list[RuntimeCheck]:
    checks: list[RuntimeCheck] = []
    path = template / "Packages" / "packages-lock.json"
    try:
        checks.append(
            _check(
                "packages_lock_sha256",
                _file_sha256(path),
                lock.packages_lock_sha256,
                "Package lock content must match the pin.",
            )
        )
        manifest = loads_strict((path.parent / "manifest.json").read_bytes())["dependencies"]
        packages = loads_strict(path.read_bytes())["dependencies"]
        for name, version in manifest.items():
            if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
                raise ValueError(f"manifest package {name} requires an exact version")
            entry = packages.get(name, {})
            if entry.get("version") != version or entry.get("depth") != 0:
                raise ValueError(f"manifest package {name} must agree with its direct package lock")
        expected = {
            "com.unity.render-pipelines.universal": lock.urp_version,
            "com.unity.test-framework": lock.test_framework_version,
        }
        for name, version in expected.items():
            if manifest.get(name) != version:
                raise ValueError(f"{name} manifest version must be exactly {version}")
            entry = packages.get(name, {})
            if (
                entry.get("version") != version
                or entry.get("source") not in {"registry", "builtin"}
                or entry.get("depth") != 0
            ):
                raise ValueError(
                    f"{name} requires a direct registry/editor-builtin package locked exactly to "
                    f"{version}"
                )
        # Every registry package (including transitives) must have an exact version. Built-in
        # Unity modules are permitted; filesystem/Git dependencies are not immutable pins.
        for name, entry in packages.items():
            if not isinstance(entry, dict):
                raise ValueError(f"invalid package lock entry: {name}")
            if entry.get("source") not in {"registry", "builtin"}:
                raise ValueError(f"package {name} is not a registry/builtin immutable pin")
            if not re.fullmatch(r"\d+\.\d+\.\d+", str(entry.get("version", ""))):
                raise ValueError(f"package {name} requires an exact version")
        checks.append(
            _check(
                "package_versions",
                expected,
                expected,
                "URP/Test Framework versions agree with manifest and package lock.",
            )
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        checks.append(_failure("package_versions", exc))
    return checks


def verify_runtime(lock: RuntimeLock) -> RuntimeVerification:
    """Verify host, immutable template/packages and executable hash/version.

    This checks identity pins, not licence activation or GPU viability. Only run_smoke can
    establish those execution gates. Hash/host failures prevent even the version probe.
    """
    checks = [_check("host_os", platform.system(), lock.host_os, "Worker OS must match its lock.")]
    mechanism = _containment_mechanism()
    if mechanism == "windows_job_object":
        # A platform check cannot establish containment on Windows: the supervisor may itself run
        # inside another job (a terminal, a service host, CI). Prove it in this environment.
        containment_ok, detail = windows_job.containment_probe()
    elif mechanism == "posix_process_group":
        containment_ok, detail = True, "POSIX process-group containment"
    else:
        containment_ok, detail = False, f"no containment is implemented for {platform.system()!r}"
    checks.append(
        _check(
            "process_containment",
            containment_ok,
            True,
            f"Execution requires verified process-tree containment (POSIX process group or Windows "
            f"Job Object): {detail}.",
        )
    )
    executable_ok = False
    try:
        executable_ok = lock.editor_path.is_file() and os.access(lock.editor_path, os.X_OK)
        checks.append(
            _check(
                "editor_executable",
                executable_ok,
                True,
                "Pinned editor must be an executable file.",
            )
        )
        digest = _file_sha256(lock.editor_path)
        checks.append(
            _check(
                "editor_sha256",
                digest,
                lock.editor_sha256,
                "Editor bytes must match the executable pin.",
            )
        )
        executable_ok = (
            executable_ok and digest == lock.editor_sha256 and checks[0].passed and containment_ok
        )
    except OSError as exc:
        executable_ok = False
        checks.append(_failure("editor_sha256", exc))
    if executable_ok:
        try:
            with tempfile.TemporaryFile() as stream:
                exit_code = _run_owned_process(
                    editor_command(lock.editor_path, ["-version"], graphics_api=lock.graphics_api),
                    timeout=_VERSION_TIMEOUT_SECONDS,
                    stdout=stream,
                )
                stream.seek(0)
                version = stream.read().decode("utf-8").strip()
            checks.append(
                _check(
                    "editor_version_exit",
                    exit_code,
                    0,
                    "Editor version probe must exit successfully.",
                )
            )
            checks.append(
                _check(
                    "editor_version",
                    version,
                    lock.editor_version,
                    "Reported editor version must match exactly.",
                )
            )
            checks.append(
                _check(
                    "editor_sha256_after_probe",
                    _file_sha256(lock.editor_path),
                    lock.editor_sha256,
                    "Executable must remain unchanged during its version probe.",
                )
            )
        except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
            checks.append(_failure("editor_version", exc))
    template = resolve_template(lock)  # once, so every check below reads one tree
    try:
        text = (template / "ProjectSettings" / "ProjectVersion.txt").read_text()
        versions = re.findall(r"^m_EditorVersion:\s*(\S+)\s*$", text, re.MULTILINE)
        checks.append(
            _check(
                "project_version",
                versions,
                [lock.editor_version],
                "ProjectVersion must contain exactly one matching editor pin.",
            )
        )
    except (OSError, UnicodeError) as exc:
        checks.append(_failure("project_version", exc))
    checks.extend(_package_checks(lock, template))
    try:
        checks.append(
            _check(
                "template_sha256",
                template_sha256(template),
                lock.template_sha256,
                "Owned template source must match its pin.",
            )
        )
    except (OSError, ValueError) as exc:
        checks.append(_failure("template_sha256", exc))
    return RuntimeVerification(
        runtime_lock_sha256=lock.sha256(), valid=all(c.passed for c in checks), checks=checks
    )


_SMOKE_SOURCES = (
    "Assets/SceneLab/Editor/RuntimeSmoke.cs",
    "Assets/SceneLab/Tests/EditMode/RuntimeSmokeTests.cs",
    "Assets/SceneLab/Tests/PlayMode/RuntimeSmokeTests.cs",
)
_SMOKE_ARTIFACTS = (
    "runtime.json",
    "editor.log",
    "editmode.xml",
    "playmode.xml",
    "rgb.png",
    "linear.exr",
    "editmode.log",
    "playmode.log",
)
_SMOKE_OUTPUT_FILES = (
    *_SMOKE_ARTIFACTS,
    "editmode.process.log",
    "playmode.process.log",
    "capture.process.log",
    "probe_inputs.json",
    "timing.json",
    "smoke.json",
)


def _write_output_bytes(output: Path, name: str, payload: bytes) -> None:
    """Write one contained regular output file, refusing link/reparse-point destinations.

    Windows cannot refuse a link at open time (no O_NOFOLLOW), so the destination is opened without
    truncation, verified, and only then truncated; a link swapped in after the path check can never
    be written through.
    """
    truncate_on_open = 0 if os.name == "nt" else os.O_TRUNC
    descriptor = os.open(
        output / name,
        os.O_WRONLY
        | os.O_CREAT
        | truncate_on_open
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0),
        0o600,
    )
    with os.fdopen(descriptor, "wb") as stream:
        destination = os.fstat(stream.fileno())
        if not stat.S_ISREG(destination.st_mode) or _is_reparse_point(destination):
            raise ValueError(f"Output destination is not a contained regular file: {name}")
        if os.name == "nt":
            stream.truncate(0)
        stream.write(payload)


def _probe_inputs_payload(observation: gpu.GpuObservation) -> bytes:
    payload = {
        "schema_version": "1.0",
        "gpu_name": observation.gpu_name,
        "gpu_driver_version": observation.driver_version,
        "source": observation.source,
        "raw_driver_version": observation.raw_driver_version,
    }
    return (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _artifact_paths(output: Path) -> RuntimeCheck:
    """Reject links, escaped paths and nonregular evidence before any reads/writes.

    Missing artifacts are handled by their individual completeness checks. Existing files
    must be regular files under the exact physical output directory chosen before launch.
    """
    try:
        if (
            output.is_symlink()
            or _is_reparse_point(output.lstat())
            or output.resolve(strict=True) != output
            or not output.is_dir()
        ):
            raise ValueError("Smoke output directory changed or resolves outside its chosen path")
        for name in _SMOKE_OUTPUT_FILES:
            path = output / name
            try:
                metadata = path.lstat()
            except FileNotFoundError:
                continue
            if (
                not stat.S_ISREG(metadata.st_mode)
                or _is_reparse_point(metadata)
                or path.resolve(strict=True) != path
            ):
                raise ValueError(
                    f"Evidence must be a contained regular file, not a link or special file: {name}"
                )
        return RuntimeCheck(
            name="artifact_paths",
            passed=True,
            message="All existing evidence/report/log paths are contained regular files.",
        )
    except (OSError, ValueError) as exc:
        return _failure("artifact_paths", exc)


def _read_evidence_bytes(path: Path, output: Path) -> bytes:
    """Open without following links, then retain one finalized byte snapshot for all checks."""
    if path.parent != output or path.resolve(strict=True) != path:
        raise ValueError("Evidence path escaped its chosen output directory")
    before = path.lstat()
    if _is_reparse_point(before):
        raise ValueError("Evidence is a link or reparse point, not a regular file")
    # O_NOFOLLOW/O_NONBLOCK exist only on POSIX; Windows has no flag to refuse a link, so the
    # reparse-point check above and the identity comparison below are what stop a swapped target.
    # O_BINARY is Windows-only too and stops the C runtime translating line endings.
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    descriptor = os.open(path, flags)
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(opened.st_mode)
            or _is_reparse_point(opened)
            or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino)
        ):
            raise ValueError("Evidence is not the finalized regular file checked before opening")
        payload = stream.read()
        after = os.fstat(stream.fileno())
    current = path.lstat()

    def identity(metadata: os.stat_result) -> tuple[int, int, int, int, int]:
        return (
            metadata.st_dev,
            metadata.st_ino,
            metadata.st_size,
            metadata.st_mtime_ns,
            metadata.st_ctime_ns,
        )

    def differing(
        first: os.stat_result, second: os.stat_result, *, ignore: tuple[str, ...] = ()
    ) -> list[str]:
        labels = ("device", "file id", "size", "mtime", "ctime")
        pairs = zip(labels, identity(first), identity(second), strict=True)
        return [label for label, left, right in pairs if left != right and label not in ignore]

    # On Windows st_ctime is the creation time, and the path-based lstat taken after the handle was
    # closed was measured to disagree with the open handle's value for freshly written files (9 of
    # 40 in a loop; NTFS refreshes the directory-entry copy lazily), so it cannot be compared across
    # the close there. File id, size and mtime still catch a replaced or rewritten file, and ctime is
    # still compared between the two reads of the one open handle. POSIX compares everything.
    after_close_ignore = ("ctime",) if os.name == "nt" else ()
    changed = [
        *differing(opened, after),
        *differing(after, current, ignore=after_close_ignore),
    ]
    if changed or path.resolve(strict=True) != path:
        detail = ", ".join(changed) if changed else "path resolution"
        raise ValueError(f"Evidence changed while its finalized bytes were being read ({detail})")
    return payload


def _verify_tests(payload: bytes | None, suite: str) -> RuntimeCheck:
    name = f"{suite.lower()}_tests"
    try:
        if payload is None:
            raise ValueError(f"{suite} XML is missing or unreadable")
        root = ElementTree.fromstring(payload)
        cases = list(root.iter("test-case"))
        if root.tag != "test-run" or root.get("result") != "Passed":
            raise ValueError(f"{suite} XML does not report a passed NUnit test-run")
        if int(root.get("total", "0")) != len(cases) or not cases:
            raise ValueError(f"{suite} must execute at least one test with consistent totals")
        if int(root.get("passed", "0")) != len(cases) or any(
            case.get("result") != "Passed" for case in cases
        ):
            raise ValueError(f"{suite} contains failing, skipped or unexecuted tests")
        if int(root.get("failed", "0")) or int(root.get("skipped", "0")):
            raise ValueError(f"{suite} has failed/skipped tests")
        prefix = f"SceneLab.{suite}Tests.RuntimeSmokeTests."
        if not any(case.get("fullname", "").startswith(prefix) for case in cases):
            raise ValueError(f"{suite} did not execute the owned RuntimeSmokeTests")
        return RuntimeCheck(
            name=name,
            passed=True,
            message=f"{len(cases)} executed and passing {suite} tests, including RuntimeSmokeTests.",
        )
    except Exception as exc:
        return _failure(name, exc)


def _verify_rgb(payload: bytes | None) -> RuntimeCheck:
    try:
        if payload is None:
            raise ValueError("RGB frame is missing or unreadable")
        with Image.open(io.BytesIO(payload)) as frame:
            if frame.format != "PNG" or frame.mode != "RGB" or frame.size != (1280, 720):
                raise ValueError("RGB frame must be a 1280x720 RGB PNG")
            frame.load()
            if not np.any(np.asarray(frame) > 0):
                raise ValueError("RGB frame is completely black")
        return RuntimeCheck(
            name="rgb_frame", passed=True, message="Decoded nonblack 1280x720 RGB PNG."
        )
    except Exception as exc:
        return _failure("rgb_frame", exc)


def _verify_linear(payload: bytes | None) -> RuntimeCheck:
    try:
        if payload is None:
            raise ValueError("Linear frame is missing or unreadable")
        with OpenEXR.File(io.BytesIO(payload), separate_channels=True) as frame:
            channels = frame.channels()
            if not {"R", "G", "B"} <= channels.keys():
                raise ValueError("Linear EXR requires R/G/B channels")
            pixels = [channels[channel].pixels for channel in ("R", "G", "B")]
            if any(p.shape != (720, 1280) or p.dtype.kind != "f" for p in pixels):
                raise ValueError("Linear EXR must contain 1280x720 floating-point RGB channels")
            if any(not np.isfinite(p).all() or np.any(p < 0) for p in pixels):
                raise ValueError("Linear EXR contains nonfinite or negative radiance")
            if not any(np.any(p > 0) for p in pixels):
                raise ValueError("Linear EXR is completely black")
        return RuntimeCheck(
            name="linear_frame",
            passed=True,
            message="Decoded finite nonblack 1280x720 floating-point RGB EXR.",
        )
    except Exception as exc:
        return _failure("linear_frame", exc)


def _verify_gpu(lock: RuntimeLock, payload: bytes | None) -> RuntimeCheck:
    try:
        if payload is None:
            raise ValueError("Observed GPU runtime metadata is missing or unreadable")
        observed = RuntimeCapture.model_validate(loads_strict(payload))
        for name in ("editor_version", "host_os", "gpu_name", "gpu_driver_version", "render_mode"):
            if getattr(observed, name) != getattr(lock, name):
                raise ValueError(f"Observed capture {name} does not match runtime lock")
        if lock.graphics_api is not None and observed.graphics_device_type != lock.graphics_api:
            raise ValueError(
                f"Observed capture graphics_device_type {observed.graphics_device_type} does not "
                f"match the runtime lock's {lock.graphics_api}"
            )
        if not observed.linear_color_space:
            raise ValueError("GPU capture must use linear color space")
        return RuntimeCheck(
            name="gpu_identity",
            passed=True,
            message="Observed GPU/driver, editor and linear URP rendering match the intended worker pins.",
        )
    except Exception as exc:
        return _failure("gpu_identity", exc)


def probe_gpu_capture(
    *,
    template: Path,
    output_dir: Path,
    editor_path: Path,
    timeout_s: float = _SMOKE_TIMEOUT_SECONDS,
    graphics_api: GraphicsApi | None = None,
) -> RuntimeCapture:
    """Run one owned capture launch to observe runtime identity without any lock (T00 W5).

    This is the first phase of the two-phase lock flow: the probe compares nothing against a lock,
    it only records observed facts. The generator builds a lock from the result and only then does
    ``verify_runtime``/``run_smoke`` check observed facts against pinned values.
    """
    template = template.resolve()
    output = output_dir.resolve()
    if not template.is_dir():
        raise ValueError(f"template is not a directory: {template}")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("probe output must be a new or empty directory")
    output.mkdir(parents=True, exist_ok=True)
    workspace = output / "workspace"
    workspace.mkdir()
    for name in ("Assets", "Packages", "ProjectSettings"):
        shutil.copytree(template / name, workspace / name)
    observation = gpu.observe_gpu()
    _write_output_bytes(output, "probe_inputs.json", _probe_inputs_payload(observation))
    args = [
        "-batchmode",
        "-quit",
        "-projectPath",
        str(workspace),
        "-executeMethod",
        "SceneLab.Editor.RuntimeSmoke.Capture",
        "-sceneLabOut",
        str(output),
        "-logFile",
        str(output / "editor.log"),
    ]
    with (output / "capture.process.log").open("wb") as log:
        exit_code = _run_owned_process(
            editor_command(editor_path, args, graphics_api=graphics_api),
            timeout=timeout_s,
            stdout=log,
        )
    if exit_code != 0:
        raise ValueError(
            f"capture probe exited with code {exit_code}; see {output / 'capture.process.log'}"
        )
    payload = _read_evidence_bytes(output / "runtime.json", output)
    return RuntimeCapture.model_validate(loads_strict(payload))


def run_smoke(
    lock: RuntimeLock, output_dir: Path, *, warm_library: Path | None = None
) -> SmokeReport:
    """Run isolated EditMode/PlayMode tests and GPU capture; retain diagnostic evidence.

    The operator-owned template must implement SceneLab.Editor.RuntimeSmoke.Capture(), accept
    -sceneLabOut, and write runtime.json/rgb.png/linear.exr. This checkout does not fabricate
    that template or its pins. Each process has a five-minute limit, with no shell or nographics.
    Fresh output is mandatory so a prior successful frame/test cannot satisfy a failed launch.
    Source filenames are only preflight; actual execution and evidence prove entrypoint validity.
    ``warm_library`` optionally seeds the disposable workspace with a Library snapshot captured
    from an earlier run; the immutable template hash never includes Library.
    """
    output = output_dir.resolve()
    verification = verify_runtime(lock)
    checks: list[RuntimeCheck] = []
    evidence: dict[str, bytes] = {}
    stage_timings: list[dict[str, object]] = []
    template = resolve_template(lock)  # once, so the checks and the copy read one tree
    if output == template.resolve() or template.resolve() in output.parents:
        checks.append(
            _failure("output_dir", "Smoke output cannot be inside the immutable template.")
        )
    elif output.exists() and (not output.is_dir() or any(output.iterdir())):
        checks.append(
            _failure(
                "output_dir",
                "Smoke output must be a new or empty directory; existing evidence is never reused.",
            )
        )
    else:
        try:
            output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            checks.append(_failure("output_dir", exc))
        missing = [name for name in _SMOKE_SOURCES if not (template / name).is_file()]
        if missing:
            checks.append(
                _failure(
                    "smoke_template",
                    "Owned smoke template is missing required sources: " + ", ".join(missing),
                )
            )
        else:
            checks.append(
                RuntimeCheck(
                    name="smoke_template",
                    passed=True,
                    message="Smoke source filenames are present; method validity remains an execution/evidence gate.",
                )
            )
        if verification.valid and all(c.passed for c in checks):
            try:
                output.mkdir(parents=True, exist_ok=True)
                workspace = output / "workspace"
                workspace.mkdir()
                for name in ("Assets", "Packages", "ProjectSettings"):
                    shutil.copytree(template / name, workspace / name)
                if template_sha256(workspace) != lock.template_sha256:
                    raise ValueError("Copied workspace does not match the immutable template pin")
                if warm_library is not None:
                    shutil.copytree(warm_library, workspace / "Library")
                _write_output_bytes(
                    output, "probe_inputs.json", _probe_inputs_payload(gpu.observe_gpu())
                )
                stages = [
                    (
                        "editmode",
                        [
                            "-batchmode",
                            "-runTests",
                            "-projectPath",
                            str(workspace),
                            "-testPlatform",
                            "EditMode",
                            "-testFilter",
                            "SceneLab.EditModeTests.RuntimeSmokeTests",
                            "-testResults",
                            str(output / "editmode.xml"),
                            "-logFile",
                            str(output / "editmode.log"),
                        ],
                    ),
                    (
                        "playmode",
                        [
                            "-batchmode",
                            "-runTests",
                            "-projectPath",
                            str(workspace),
                            "-testPlatform",
                            "PlayMode",
                            "-testFilter",
                            "SceneLab.PlayModeTests.RuntimeSmokeTests",
                            "-testResults",
                            str(output / "playmode.xml"),
                            "-logFile",
                            str(output / "playmode.log"),
                        ],
                    ),
                    (
                        "capture",
                        [
                            "-batchmode",
                            "-quit",
                            "-projectPath",
                            str(workspace),
                            "-executeMethod",
                            "SceneLab.Editor.RuntimeSmoke.Capture",
                            "-sceneLabOut",
                            str(output),
                            "-logFile",
                            str(output / "editor.log"),
                        ],
                    ),
                ]
                for stage, args in stages:
                    sampler = monitor.PeakSampler(lock.editor_path.parent)
                    sampler.start()
                    started = time.monotonic()
                    try:
                        paths_check = _artifact_paths(output)
                        if not paths_check.passed:
                            checks.append(paths_check)
                            break
                        if template_sha256(workspace) != lock.template_sha256:
                            raise ValueError(
                                "Workspace sources/packages changed during a preceding Unity launch"
                            )
                        if _file_sha256(lock.editor_path) != lock.editor_sha256:
                            raise ValueError("Editor executable changed after runtime verification")
                        with (output / f"{stage}.process.log").open("wb") as log:
                            exit_code = _run_owned_process(
                                editor_command(
                                    lock.editor_path, args, graphics_api=lock.graphics_api
                                ),
                                stdout=log,
                                timeout=_SMOKE_TIMEOUT_SECONDS,
                            )
                        checks.append(
                            _check(
                                f"{stage}_exit",
                                exit_code,
                                0,
                                f"{stage} process must exit successfully.",
                            )
                        )
                        if exit_code:
                            break
                    except (OSError, ValueError, subprocess.SubprocessError) as exc:
                        checks.append(_failure(f"{stage}_exit", exc))
                        break
                    finally:
                        peaks = sampler.stop()
                        stage_timings.append(
                            {
                                "stage": stage,
                                "seconds": round(time.monotonic() - started, 3),
                                **peaks.as_dict(),
                            }
                        )
                        try:
                            checks.append(
                                _check(
                                    f"editor_sha256_after_{stage}",
                                    _file_sha256(lock.editor_path),
                                    lock.editor_sha256,
                                    "Every launch must leave the pinned executable unchanged, including failed/timed-out launches.",
                                )
                            )
                        except OSError as exc:
                            checks.append(_failure(f"editor_sha256_after_{stage}", exc))
                checks.append(
                    _check(
                        "workspace_sha256_after_smoke",
                        template_sha256(workspace),
                        lock.template_sha256,
                        "Smoke must not resolve new packages or change pinned source/settings.",
                    )
                )
                try:
                    checks.append(
                        _check(
                            "editor_sha256_after_smoke",
                            _file_sha256(lock.editor_path),
                            lock.editor_sha256,
                            "Editor executable must remain pinned after the final launch.",
                        )
                    )
                except OSError as exc:
                    checks.append(_failure("editor_sha256_after_smoke", exc))
            except (OSError, ValueError) as exc:
                checks.append(_failure("smoke_workspace", exc))
            paths_check = _artifact_paths(output)
            checks.append(paths_check)
            if paths_check.passed:
                for name in _SMOKE_ARTIFACTS:
                    try:
                        evidence[name] = _read_evidence_bytes(output / name, output)
                    except (OSError, ValueError) as exc:
                        checks.append(_failure(f"artifact_read.{name}", exc))
                checks.extend(
                    [
                        _verify_tests(evidence.get("editmode.xml"), "EditMode"),
                        _verify_tests(evidence.get("playmode.xml"), "PlayMode"),
                        _verify_rgb(evidence.get("rgb.png")),
                        _verify_linear(evidence.get("linear.exr")),
                        _verify_gpu(lock, evidence.get("runtime.json")),
                    ]
                )
                for name in ("editor.log", "editmode.log", "playmode.log"):
                    checks.append(
                        _check(
                            name,
                            bool(evidence.get(name)),
                            True,
                            "Every launch requires a nonempty saved editor log.",
                        )
                    )
                timing = {
                    "schema_version": "1.0",
                    "warm_library": str(warm_library) if warm_library is not None else None,
                    "stages": stage_timings,
                    "total_seconds": round(
                        sum(
                            entry["seconds"]
                            for entry in stage_timings
                            if isinstance(entry["seconds"], float)
                        ),
                        3,
                    ),
                    "editor_sha256": lock.editor_sha256,
                    "template_sha256": lock.template_sha256,
                    "runtime_lock_sha256": lock.sha256(),
                }
                try:
                    _write_output_bytes(
                        output,
                        "timing.json",
                        (json.dumps(timing, indent=2, sort_keys=True) + "\n").encode("utf-8"),
                    )
                except (OSError, ValueError) as exc:
                    checks.append(_failure("timing_write", exc))
    hashes = {name: sha256_hex(payload) for name, payload in evidence.items()}
    paths_check = _artifact_paths(output)
    if not paths_check.passed or not any(c.name == "artifact_paths" for c in checks):
        checks.append(paths_check)
    report = SmokeReport(
        runtime_lock_sha256=lock.sha256(),
        valid=verification.valid and bool(checks) and all(c.passed for c in checks),
        output_dir=output,
        verification=verification,
        checks=checks,
        artifact_sha256=hashes,
    )
    # Never overwrite prior evidence, including a prior smoke.json, on a rejected output path.
    if paths_check.passed and not any(c.name == "output_dir" for c in checks):
        try:
            _write_output_bytes(output, "smoke.json", report.canonical_json() + b"\n")
        except (OSError, ValueError) as exc:
            checks.append(_failure("smoke_report_write", exc))
            report = report.model_copy(update={"valid": False, "checks": checks})
    return report
