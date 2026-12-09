"""T00 preparation tests: synthetic pins/executables, never a real Unity/GPU run."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import numpy as np
import OpenEXR
import pytest
from PIL import Image
from pydantic import ValidationError

from tests.workers import support
from tests.workers.support import source_hash as _source_hash


def test_runtime_lock_rejects_unpinned_editor(tmp_path):
    """A family label must never authorize launching an unidentified editor."""
    runtime = importlib.import_module("scenelab.workers.runtime")
    data = {
        "schema_version": "1.0",
        "editor_version": "6.3 LTS",
        "editor_path": str(tmp_path / "test-unity"),
        "editor_sha256": "a" * 64,
        "host_os": "Darwin",
        "gpu_name": "TEST FIXTURE GPU",
        "gpu_driver_version": "TEST FIXTURE DRIVER",
        "urp_version": "99.8.7",
        "test_framework_version": "99.8.6",
        "packages_lock_sha256": "b" * 64,
        "template_path": str(tmp_path / "test-template"),
        "template_sha256": "c" * 64,
        "render_mode": "gpu",
        "licence_mode": "personal",
        "concurrent_worker_allowance": 1,
    }
    with pytest.raises(ValidationError, match="editor_version"):
        runtime.RuntimeLock.model_validate(data)
    data["editor_version"] = "6000.3.999f1"  # Synthetic exact pin, not an installed version.
    assert runtime.RuntimeLock.model_validate(data).editor_version == "6000.3.999f1"


def test_load_runtime_lock_rejects_ambiguous_or_secret_input(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    path = tmp_path / "runtime.lock.json"
    path.write_text(json.dumps(data))
    assert runtime.load_runtime_lock(path).editor_path == Path(data["editor_path"])
    path.write_text('{"editor_version":"a","editor_version":"b"}')
    with pytest.raises(ValueError, match="duplicate"):
        runtime.load_runtime_lock(path)
    data["licence_key"] = "DO NOT ACCEPT KEYS"
    path.write_text(json.dumps(data))
    with pytest.raises(ValidationError, match="licence_key"):
        runtime.load_runtime_lock(path)


@pytest.mark.parametrize("field", ["editor_path", "template_path"])
def test_runtime_lock_accepts_the_worker_drive_paths_on_any_host(pinned_fixture, field):
    """The committed lock pins Windows drive paths; a POSIX host must still read it."""
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    data = {**data, field: r"E:\Unity\Editor\Unity.exe"}
    assert runtime.RuntimeLock.model_validate(data)
    with pytest.raises(ValidationError, match="absolute"):
        runtime.RuntimeLock.model_validate({**data, field: r"Unity\Editor\Unity.exe"})


@pytest.mark.parametrize(
    "field,value",
    [
        ("urp_version", "^99.8.7"),
        ("test_framework_version", "latest"),
        ("editor_version", "6000.3"),
        ("editor_version", "6000.3.999b1"),
        ("editor_path", "relative/test-unity"),
        ("render_mode", "nographics"),
        ("concurrent_worker_allowance", True),
        ("gpu_driver_version", " "),
    ],
)
def test_runtime_lock_rejects_unverifiable_pins(pinned_fixture, field, value):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    data[field] = value
    with pytest.raises(ValidationError, match=field):
        runtime.RuntimeLock.model_validate(data)


def test_verify_runtime_checks_executable_version_and_source_pins(pinned_fixture):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    lock = runtime.RuntimeLock.model_validate(data)
    assert runtime.verify_runtime(lock).valid
    assert json.loads(calls.read_text().splitlines()[0]) == ["-version"]
    bad_version = lock.model_copy(update={"editor_version": "6000.3.998f1"})
    report = runtime.verify_runtime(bad_version)
    assert not report.valid
    assert "editor_version" in [check.name for check in report.checks if not check.passed]


def test_executable_hash_mismatch_fails_before_process_launch(pinned_fixture):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    Path(data["editor_path"]).write_text("#!/bin/sh\nexit 0\n")
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert not calls.exists()


def test_unreadable_executable_fails_before_process_launch(pinned_fixture, monkeypatch):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    original_open = Path.open

    def cannot_hash_editor(path, *args, **kwargs):
        if path == Path(data["editor_path"]):
            raise PermissionError("TEST fixture: executable hash cannot be read")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", cannot_hash_editor)
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert not calls.exists()


@pytest.mark.parametrize(
    "path,value,failed",
    [
        (
            "ProjectSettings/ProjectVersion.txt",
            "m_EditorVersion: 6000.3.998f1\n",
            "project_version",
        ),
        (
            "Packages/manifest.json",
            '{"dependencies":{"com.unity.render-pipelines.universal":"*"}}',
            "package_versions",
        ),
        ("Packages/packages-lock.json", '{"dependencies":{}}', "package_versions"),
        ("Assets/changed.cs", "changed source\n", "template_sha256"),
    ],
)
def test_runtime_rejects_template_drift(pinned_fixture, path, value, failed):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    (Path(data["template_path"]) / path).write_text(value)
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert failed in [check.name for check in report.checks if not check.passed]


def test_runtime_rejects_unpinned_other_manifest_packages(pinned_fixture):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    template = Path(data["template_path"])
    path = template / "Packages/manifest.json"
    manifest = json.loads(path.read_text())
    manifest["dependencies"]["com.example.mutable"] = "https://example.test/repo.git#main"
    path.write_text(json.dumps(manifest))
    data["template_sha256"] = _source_hash(template)
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert "package_versions" in [check.name for check in report.checks if not check.passed]


def test_runtime_accepts_editor_builtin_urp_and_test_framework_pins(pinned_fixture):
    """Unity 6.3 ships URP/Test Framework inside the editor: source 'builtin' with exact pins."""
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    template = Path(data["template_path"])
    lock_path = template / "Packages/packages-lock.json"
    lock = json.loads(lock_path.read_text())
    for name in ("com.unity.render-pipelines.universal", "com.unity.test-framework"):
        lock["dependencies"][name]["source"] = "builtin"
    lock_path.write_text(json.dumps(lock))
    data["packages_lock_sha256"] = hashlib.sha256(lock_path.read_bytes()).hexdigest()
    data["template_sha256"] = _source_hash(template)
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert report.valid


def test_runtime_rejects_builtin_package_with_wrong_version(pinned_fixture):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    template = Path(data["template_path"])
    lock_path = template / "Packages/packages-lock.json"
    lock = json.loads(lock_path.read_text())
    entry = lock["dependencies"]["com.unity.render-pipelines.universal"]
    entry["source"] = "builtin"
    entry["version"] = "99.8.8"
    lock_path.write_text(json.dumps(lock))
    data["packages_lock_sha256"] = hashlib.sha256(lock_path.read_bytes()).hexdigest()
    data["template_sha256"] = _source_hash(template)
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert "package_versions" in [check.name for check in report.checks if not check.passed]


def test_smoke_rejects_workspace_package_changes_after_import(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    with editor.open("a") as script:
        script.write(
            '\npathlib.Path(value("-projectPath"), "Packages/manifest.json").write_text("{}")\n'
        )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "workspace_sha256_after_smoke" in [
        check.name for check in report.checks if not check.passed
    ]


def test_smoke_rejects_editor_changed_by_final_capture(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    with editor.open("a") as script:
        script.write(
            '\nif "-executeMethod" in args:\n    pathlib.Path(__file__).write_text("changed editor bytes")\n'
        )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "editor_sha256_after_smoke" in [
        check.name for check in report.checks if not check.passed
    ]


@support.needs_symlinks
@pytest.mark.parametrize(
    "artifact",
    [
        "runtime.json",
        "editor.log",
        "editmode.xml",
        "playmode.xml",
        "rgb.png",
        "linear.exr",
        "editmode.log",
        "playmode.log",
        "smoke.json",
    ],
)
def test_smoke_rejects_evidence_symlinks_without_reading_targets(
    pinned_fixture, tmp_path, monkeypatch, artifact
):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, saved, _ = pinned_fixture
    target = saved / artifact
    if not target.exists():
        target.write_bytes(b"EXTERNAL TEST FIXTURE; preserve these bytes")
    original_bytes = target.read_bytes()
    editor = Path(data["editor_path"])
    with editor.open("a") as script:
        script.write(f"""
if "-executeMethod" in args:
    alias = pathlib.Path(value("-sceneLabOut")) / {artifact!r}
    alias.unlink(missing_ok=True)
    alias.symlink_to({str(target)!r})
""")
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    unsafe_reads = []
    original_open = Path.open

    def record_unsafe_read(path, *args, **kwargs):
        if path.is_symlink():
            unsafe_reads.append(str(path))
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", record_unsafe_read)
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "artifact_paths" in [check.name for check in report.checks if not check.passed]
    assert artifact not in report.artifact_sha256
    assert unsafe_reads == []
    assert target.read_bytes() == original_bytes


@support.posix_only
def test_smoke_timeout_reaps_spawned_child_and_preserves_unrelated_process(
    pinned_fixture, tmp_path, monkeypatch
):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    child_pid_file = tmp_path / "owned-child.pid"
    child_ready = tmp_path / "owned-child.ready"
    child_stopped = tmp_path / "owned-child.stopped"
    child_code = f"""import pathlib,signal,sys,time
def stop(*args):
    pathlib.Path({str(child_stopped)!r}).write_text("stopped")
    sys.exit(0)
signal.signal(signal.SIGTERM,stop)
pathlib.Path({str(child_ready)!r}).write_text("ready")
time.sleep(60)
"""
    spawn_code = f"""
import signal,subprocess,time
child = subprocess.Popen([sys.executable, "-c", {child_code!r}])
pathlib.Path({str(child_pid_file)!r}).write_text(str(child.pid))
def stop_parent(*args):
    child.wait(timeout=5)
    sys.exit(0)
signal.signal(signal.SIGTERM,stop_parent)
while not pathlib.Path({str(child_ready)!r}).exists():
    time.sleep(0.01)
time.sleep(60)
"""
    editor.write_text(
        editor.read_text().replace(
            'if "-runTests" in args:', spawn_code + '\nif "-runTests" in args:'
        )
    )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    # Keep the RED run bounded while exercising subprocess.run's original timeout behavior.
    original_run = subprocess.run

    def short_timeout(command, *args, **kwargs):
        if "-projectPath" in command:
            kwargs["timeout"] = 0.8
        return original_run(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", short_timeout)
    monkeypatch.setattr(runtime, "_SMOKE_TIMEOUT_SECONDS", 0.8, raising=False)
    unrelated = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True
    )
    child_pid = None
    try:
        report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
        child_pid = int(child_pid_file.read_text())
        assert not report.valid
        assert "editmode_exit" in [check.name for check in report.checks if not check.passed]
        assert child_stopped.exists()
        with pytest.raises(ProcessLookupError):
            os.kill(child_pid, 0)
        assert unrelated.poll() is None
    finally:
        if child_pid is None and child_pid_file.exists():
            child_pid = int(child_pid_file.read_text())
        if child_pid is not None:
            with suppress(ProcessLookupError):
                os.kill(child_pid, signal.SIGTERM)
        unrelated.terminate()
        unrelated.wait(timeout=5)


def test_unverified_platform_still_fails_closed(pinned_fixture, monkeypatch):
    """A platform with no verified containment (not POSIX, not Windows) must never launch the editor.

    This replaces the earlier test that pinned Windows itself as the blocker: Windows now has the
    Job Object supervisor, so the fail-closed default is proved on a platform that has none.
    """
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    monkeypatch.setattr(platform, "system", lambda: "FreeBSD")
    assert runtime._containment_mechanism() is None
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    failed = {check.name for check in report.checks if not check.passed}
    assert "process_containment" in failed
    assert not calls.exists()
    with (
        pytest.raises(OSError, match="no verified process-tree containment"),
        open(os.devnull, "wb") as sink,
    ):
        runtime._run_owned_process([data["editor_path"], "-version"], timeout=5, stdout=sink)
    assert not calls.exists()


def test_source_presence_does_not_accept_capture_without_outputs(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    editor.write_text(
        editor.read_text().replace(
            'for name in ("runtime.json", "rgb.png", "linear.exr"):', "for name in ():"
        )
    )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert next(c for c in report.checks if c.name == "smoke_template").passed
    assert next(c for c in report.checks if c.name == "capture_exit").passed
    assert {"rgb_frame", "linear_frame", "gpu_identity"} <= {
        c.name for c in report.checks if not c.passed
    }


@support.posix_only
def test_version_timeout_reaps_child_with_inherited_output(pinned_fixture, tmp_path, monkeypatch):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    child_pid_file = tmp_path / "version-child.pid"
    child_ready = tmp_path / "version-child.ready"
    child_stopped = tmp_path / "version-child.stopped"
    child_code = f"""import pathlib,signal,sys,time
def stop(*args):
    pathlib.Path({str(child_stopped)!r}).write_text("stopped")
    sys.exit(0)
signal.signal(signal.SIGTERM,stop)
pathlib.Path({str(child_ready)!r}).write_text("ready")
print("TEST child inherits version output", flush=True)
time.sleep(60)
"""
    spawn_code = f"""
    import signal,subprocess,time
    child = subprocess.Popen([sys.executable, "-c", {child_code!r}])
    pathlib.Path({str(child_pid_file)!r}).write_text(str(child.pid))
    def stop_parent(*args):
        child.wait(timeout=5)
        sys.exit(0)
    signal.signal(signal.SIGTERM,stop_parent)
    while not pathlib.Path({str(child_ready)!r}).exists():
        time.sleep(0.01)
    time.sleep(60)
"""
    editor.write_text(
        editor.read_text().replace(
            'if args == ["-version"]:', 'if args == ["-version"]:' + spawn_code
        )
    )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    monkeypatch.setattr(runtime, "_VERSION_TIMEOUT_SECONDS", 0.8)
    child_pid = None
    try:
        report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
        child_pid = int(child_pid_file.read_text())
        assert not report.valid
        assert child_stopped.exists()
        with pytest.raises(ProcessLookupError):
            os.kill(child_pid, 0)
    finally:
        if child_pid is None and child_pid_file.exists():
            child_pid = int(child_pid_file.read_text())
        if child_pid is not None:
            with suppress(ProcessLookupError):
                os.kill(child_pid, signal.SIGTERM)


_SLEEP_FOREVER = "import time; time.sleep(120)"


@support.posix_only
@pytest.mark.parametrize("ending", [signal.SIGKILL, signal.SIGTERM], ids=["sigkill", "sigterm"])
def test_supervisor_death_stops_the_whole_tree(tmp_path, ending):
    """POSIX twin of ``test_windows_job_kill_on_close_when_supervisor_dies``.

    A supervisor killed outright, or by a ``SIGTERM`` it does not handle, runs no ``finally`` block,
    so its own ``killpg`` never happens; the launch's group must still be stopped (WS2 item 9).
    """
    pid_file = tmp_path / "pids.json"
    tree = (
        "import json, os, pathlib, subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', {_SLEEP_FOREVER!r}])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text("
        "json.dumps({'main': os.getpid(), 'grandchild': child.pid}))\n"
        "time.sleep(120)\n"
    )
    supervisor_source = (
        "import os, sys\n"
        "from scenelab.workers.runtime import run_owned_process\n"
        "with open(os.devnull, 'wb') as sink:\n"
        f"    run_owned_process([sys.executable, '-c', {tree!r}], timeout=120, stdout=sink)\n"
    )
    unrelated = subprocess.Popen([sys.executable, "-c", _SLEEP_FOREVER], start_new_session=True)
    supervisor = subprocess.Popen([sys.executable, "-c", supervisor_source])
    pids: dict[str, int] = {}
    try:
        assert support.wait_for(lambda: pid_file.exists() and bool(pid_file.read_text()), 15)
        pids = json.loads(pid_file.read_text())
        assert support.pid_alive(pids["main"]) and support.pid_alive(pids["grandchild"])
        supervisor.send_signal(ending)
        supervisor.wait(timeout=10)
        assert support.wait_for(
            lambda: not any(support.pid_alive(pid) for pid in pids.values()), timeout=15
        ), "the launch's process group outlived its supervisor"
        assert unrelated.poll() is None
    finally:
        for pid in pids.values():
            support.force_kill(pid)
        if supervisor.poll() is None:
            supervisor.kill()
        supervisor.wait()
        unrelated.kill()
        unrelated.wait()


@support.posix_only
def test_a_launch_without_its_group_guard_fails_closed(tmp_path, monkeypatch):
    """No guard, no launch: the editor that already started is stopped and the error is raised."""
    runtime = importlib.import_module("scenelab.workers.runtime")
    monkeypatch.setattr(runtime, "_GROUP_GUARD_SCRIPT", tmp_path / "no_such_guard.py")
    pid_file = tmp_path / "pid.txt"
    tree = (
        "import os, pathlib, time\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "time.sleep(120)\n"
    )
    with (
        open(os.devnull, "wb") as sink,
        pytest.raises(OSError, match="process-group guard did not start"),
    ):
        runtime.run_owned_process([sys.executable, "-c", tree], timeout=10, stdout=sink)
    if pid_file.exists():
        assert not support.pid_alive(int(pid_file.read_text()))


@support.posix_only
def test_the_group_guard_comes_from_the_supervisors_own_checkout(tmp_path):
    """A supervisor that imports ``scenelab`` from ``PYTHONPATH`` starts that checkout's guard.

    CONTRIBUTING.md tells a worktree run on another checkout's environment to put its own ``src`` on
    ``PYTHONPATH``. ``python -I -m`` ignores that path, so the guard came from the environment's
    checkout instead, and a checkout without the module failed every launch closed. The shadow copy
    below marks its guard, which must be the one that runs.
    """
    runtime = importlib.import_module("scenelab.workers.runtime")
    shadow = tmp_path / "shadow"
    shutil.copytree(
        Path(runtime.__file__).resolve().parents[1],
        shadow / "scenelab",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    marker = tmp_path / "guard-from-the-shadow-checkout"
    guard = shadow / "scenelab" / "workers" / "posix_guard.py"
    entry = 'if __name__ == "__main__":\n'
    assert entry in guard.read_text()
    guard.write_text(
        guard.read_text().replace(entry, f"{entry}    open({str(marker)!r}, 'w').close()\n")
    )
    supervisor_source = (
        "import os, sys\n"
        "import scenelab\n"
        f"assert scenelab.__file__.startswith({str(shadow)!r}), scenelab.__file__\n"
        "from scenelab.workers.runtime import run_owned_process\n"
        "with open(os.devnull, 'wb') as sink:\n"
        "    sys.exit(run_owned_process([sys.executable, '-c', 'pass'], timeout=60, stdout=sink))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", supervisor_source],
        env={**os.environ, "PYTHONPATH": str(shadow)},
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")[-2000:]
    assert marker.exists(), "the guard came from another checkout than the supervisor's"


def test_smoke_retains_typed_report_for_unreadable_artifact(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    # chmod(0) on POSIX; an explicit deny-read ACE on Windows, where chmod cannot hide a file.
    with editor.open("a") as script:
        script.write(
            '\nif "-executeMethod" in args:\n'
            "    import subprocess\n"
            '    target = pathlib.Path(value("-sceneLabOut"), "rgb.png")\n'
            f"    {support.DENY_READ_SNIPPET}\n"
        )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    output = tmp_path / "smoke"
    try:
        report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), output)
        assert not report.valid
        assert "artifact_read.rgb.png" in [
            check.name for check in report.checks if not check.passed
        ]
        assert "rgb.png" not in report.artifact_sha256
        assert json.loads((output / "smoke.json").read_text())["valid"] is False
    finally:
        if (output / "rgb.png").exists():
            support.restore_read(output / "rgb.png")


def test_smoke_report_write_failure_is_typed(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    editor = Path(data["editor_path"])
    with editor.open("a") as script:
        script.write("""
if "-executeMethod" in args:
    report = pathlib.Path(value("-sceneLabOut"), "smoke.json")
    report.write_text("TEST fixture: unwritable output")
    report.chmod(0)
""")
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    output = tmp_path / "smoke"
    try:
        report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), output)
        assert not report.valid
        assert "smoke_report_write" in [check.name for check in report.checks if not check.passed]
    finally:
        if (output / "smoke.json").exists():
            (output / "smoke.json").chmod(0o600)


@support.needs_symlinks
def test_smoke_rejects_late_report_symlink(pinned_fixture, tmp_path, monkeypatch):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    output = tmp_path / "smoke"
    external = tmp_path / "external-report.json"
    external_bytes = b"EXTERNAL TEST FIXTURE; preserve these bytes"
    external.write_bytes(external_bytes)
    original_verify_gpu = runtime._verify_gpu

    def replace_report_after_snapshots(lock, payload):
        result = original_verify_gpu(lock, payload)
        # Replace the destination after real validation of all saved artifact snapshots.
        (output / "smoke.json").symlink_to(external)
        return result

    monkeypatch.setattr(runtime, "_verify_gpu", replace_report_after_snapshots)
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), output)

    assert not report.valid
    assert "artifact_paths" in [check.name for check in report.checks if not check.passed]
    assert next(check for check in report.checks if check.name == "gpu_identity").passed
    assert (
        report.artifact_sha256["rgb.png"]
        == hashlib.sha256((output / "rgb.png").read_bytes()).hexdigest()
    )
    assert (output / "smoke.json").is_symlink()
    assert external.read_bytes() == external_bytes


def test_smoke_uses_isolated_workspace_and_verifies_actual_evidence(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    lock = runtime.RuntimeLock.model_validate(data)
    output = tmp_path / "smoke output;literal"
    report = runtime.run_smoke(lock, output)
    assert report.valid, [(c.name, c.message) for c in report.checks if not c.passed]
    assert (output / "smoke.json").is_file()
    assert {
        "runtime.json",
        "editor.log",
        "editmode.xml",
        "playmode.xml",
        "rgb.png",
        "linear.exr",
    } <= report.artifact_sha256.keys()
    invocations = [json.loads(line) for line in calls.read_text().splitlines()]
    assert all("-nographics" not in command for command in invocations)
    launches = [command for command in invocations if "-projectPath" in command]
    assert len(launches) == 3
    assert all(
        command[command.index("-projectPath") + 1] != data["template_path"] for command in launches
    )
    assert _source_hash(Path(data["template_path"])) == data["template_sha256"]


@pytest.mark.parametrize(
    "defect,expected",
    [
        ("zero_tests", "editmode_tests"),
        ("failed_test", "playmode_tests"),
        ("unnamed_test", "editmode_tests"),
        ("black_rgb", "rgb_frame"),
        ("wrong_size", "rgb_frame"),
        ("corrupt_rgb", "rgb_frame"),
        ("missing_hdr", "linear_frame"),
        ("nonfinite_hdr", "linear_frame"),
        ("wrong_gpu", "gpu_identity"),
        ("null_renderer", "gpu_identity"),
        ("wrong_driver", "gpu_identity"),
        ("nonlinear", "gpu_identity"),
    ],
)
def test_smoke_rejects_incomplete_or_false_evidence(pinned_fixture, tmp_path, defect, expected):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, artifacts, _ = pinned_fixture
    if defect == "zero_tests":
        (artifacts / "editmode.xml").write_text('<test-run total="0" passed="0" result="Passed"/>')
    elif defect == "failed_test":
        (artifacts / "playmode.xml").write_text(
            '<test-run total="1" passed="0" failed="1" result="Failed"><test-case fullname="SceneLab.PlayModeTests.RuntimeSmokeTests.RuntimeIsReady" result="Failed"/></test-run>'
        )
    elif defect == "unnamed_test":
        (artifacts / "editmode.xml").write_text(
            '<test-run total="1" passed="1" result="Passed"><test-case fullname="UnrelatedTest" result="Passed"/></test-run>'
        )
    elif defect == "black_rgb":
        Image.new("RGB", (1280, 720)).save(artifacts / "rgb.png")
    elif defect == "wrong_size":
        Image.new("RGB", (1, 1), "white").save(artifacts / "rgb.png")
    elif defect == "corrupt_rgb":
        (artifacts / "rgb.png").write_bytes(b"corrupt")
    elif defect == "missing_hdr":
        (artifacts / "linear.exr").unlink()
    elif defect == "nonfinite_hdr":
        channels = {c: np.full((720, 1280), np.nan, dtype=np.float32) for c in ("R", "G", "B")}
        OpenEXR.File({}, channels).write(str(artifacts / "linear.exr"))
    else:
        path = artifacts / "runtime.json"
        metadata = json.loads(path.read_text())
        key, value = {
            "wrong_gpu": ("gpu_name", "OTHER GPU"),
            "null_renderer": ("graphics_device_type", "Null"),
            "wrong_driver": ("gpu_driver_version", "OTHER DRIVER"),
            "nonlinear": ("linear_color_space", False),
        }[defect]
        metadata[key] = value
        path.write_text(json.dumps(metadata))
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert expected in [check.name for check in report.checks if not check.passed]


def test_smoke_missing_owned_entry_fails_before_launch(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    (Path(data["template_path"]) / "Assets/SceneLab/Editor/RuntimeSmoke.cs").unlink()
    data["template_sha256"] = _source_hash(Path(data["template_path"]))
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "smoke_template" in [check.name for check in report.checks if not check.passed]
    assert all("-executeMethod" not in json.loads(line) for line in calls.read_text().splitlines())
    saved_report = json.loads((tmp_path / "smoke" / "smoke.json").read_text())
    assert saved_report["valid"] is False


def test_smoke_never_reuses_existing_output(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    output = tmp_path / "old-evidence"
    output.mkdir()
    sentinel = output / "rgb.png"
    sentinel.write_bytes(b"previous evidence")
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), output)
    assert not report.valid
    assert sentinel.read_bytes() == b"previous evidence"


def test_runtime_scripts_exit_two_for_unavailable_lock(repo_root, tmp_path):
    for script in ("verify_runtime.py", "unity_smoke.py"):
        command = [
            sys.executable,
            str(repo_root / "scripts" / script),
            "--lock",
            str(tmp_path / "absent.json"),
        ]
        if script == "unity_smoke.py":
            command += ["--out", str(tmp_path / "smoke")]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        assert result.returncode == 2
        assert "absent.json" in result.stderr


def test_a_lock_without_a_graphics_pin_keeps_its_hash_and_bytes(pinned_fixture):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    lock = runtime.RuntimeLock.model_validate(data)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert lock.graphics_api is None
    assert lock.sha256() == hashlib.sha256(canonical).hexdigest()
    assert "graphics_api" not in lock.to_lock_json()
    pinned = runtime.RuntimeLock.model_validate({**data, "graphics_api": "Vulkan"})
    assert pinned.to_lock_json()["graphics_api"] == "Vulkan"
    assert pinned.sha256() != lock.sha256()
    with pytest.raises(ValidationError):
        runtime.RuntimeLock.model_validate({**data, "graphics_api": "Null"})


def test_the_committed_windows_stage1_lock_keeps_its_recorded_hash(repo_root):
    runtime = importlib.import_module("scenelab.workers.runtime")
    path = repo_root / "config" / "runtime.windows-stage1.lock.json"
    lock = runtime.load_runtime_lock(path)
    # The stage 1 D/F ledger header and handoffs pin these two hashes of the Windows lock.
    assert hashlib.sha256(path.read_bytes()).hexdigest() == (
        "e1494d297a7079462bdf40b90ed1b02017061d03716ef2993243adbd01fc2e82"
    )
    assert lock.sha256() == "7252a9a99717141d2a2e4f477f8b7633428716cfbf87ccb123a8c563069de392"
    assert lock.graphics_api is None


def test_a_checkout_launches_from_its_own_template_when_it_is_the_pinned_one(
    pinned_fixture, tmp_path
):
    """A clean clone on the worker must not read the template of the checkout that wrote the lock
    (the X5 rehearsal, 2026-10-14): a checkout whose own UnityProject has the pinned hash uses it, and
    any other checkout falls back to the pinned path, whose hash every launch still verifies."""
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    lock = runtime.RuntimeLock.model_validate(data)
    clone = tmp_path / "clone"
    shutil.copytree(lock.template_path, clone / "UnityProject")
    assert runtime.resolve_template(lock, repo=clone) == clone / "UnityProject"
    # its own copy edited: the pinned template, never the drifted copy
    (clone / "UnityProject" / "Packages" / "manifest.json").write_text("{}")
    assert runtime.resolve_template(lock, repo=clone) == lock.template_path
    # no template of its own, or the pinned checkout itself: the pinned path
    assert runtime.resolve_template(lock, repo=tmp_path / "elsewhere") == lock.template_path
    assert runtime.resolve_template(lock, repo=lock.template_path.parent) == lock.template_path


def test_editor_command_forces_only_a_pinned_graphics_device():
    runtime = importlib.import_module("scenelab.workers.runtime")
    editor = Path("/opt/unity/Editor/Unity")
    assert runtime.editor_command(editor, ["-version"]) == [str(editor), "-version"]
    assert runtime.editor_command(editor, ["-version"], graphics_api="Vulkan") == [
        str(editor),
        "-force-vulkan",
        "-version",
    ]


def test_a_pinned_graphics_device_is_forced_on_every_launch(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    # The fixture capture reports Metal, so pinning Metal must pass.
    lock = runtime.RuntimeLock.model_validate({**data, "graphics_api": "Metal"})
    report = runtime.run_smoke(lock, tmp_path / "smoke")
    assert report.valid, [(c.name, c.message) for c in report.checks if not c.passed]
    invocations = [json.loads(line) for line in calls.read_text().splitlines()]
    assert invocations
    assert all(command[0] == "-force-metal" for command in invocations)


def test_a_capture_on_another_graphics_device_fails_the_smoke(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, _ = pinned_fixture
    lock = runtime.RuntimeLock.model_validate({**data, "graphics_api": "Vulkan"})
    report = runtime.run_smoke(lock, tmp_path / "smoke")
    assert not report.valid
    failed = {check.name: check.message for check in report.checks if not check.passed}
    assert "gpu_identity" in failed
    assert "graphics_device_type" in failed["gpu_identity"]


def test_the_probe_forces_the_requested_graphics_device(pinned_fixture, tmp_path):
    runtime = importlib.import_module("scenelab.workers.runtime")
    data, _, calls = pinned_fixture
    capture = runtime.probe_gpu_capture(
        template=Path(data["template_path"]),
        output_dir=tmp_path / "probe",
        editor_path=Path(data["editor_path"]),
        graphics_api="OpenGLCore",
    )
    assert capture.graphics_device_type == "Metal"
    (command,) = [json.loads(line) for line in calls.read_text().splitlines()]
    assert command[0] == "-force-glcore"
    assert "-executeMethod" in command
