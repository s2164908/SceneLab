"""T04 process-level launcher tests: controlled fake editors, never a Unity installation.

The subject is :mod:`scenelab.workers.unity_cli`, the disposable-workspace launcher behind
``scenelab execute-fixture`` and ``scenelab unity tests``. Every launch here runs a controlled
stand-in written by :func:`tests.workers.support.write_fake_editor`, so the file needs no editor,
no GPU and no pinned runtime lock. The plan's T04 box names exactly these assertions: argument
arrays preserve paths with spaces, ``-nographics`` is absent from render calls, the deadline kills
the whole child tree, cancelled or failed launches retain their logs, and the immutable source
template hash never changes.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

import pytest

from scenelab.contracts.errors import ErrorCode, SceneLabError
from scenelab.workers import unity_cli
from scenelab.workers.runtime import RuntimeLock, template_sha256
from tests.workers import support

# Spaces and cmd.exe metacharacters, so a shell that re-split or re-joined the argument array
# would corrupt the workspace paths. The Windows stand-in already lives in a hostile directory
# (``tests.workers.support.HOSTILE_DIRECTORY_NAME``).
_SPACED_VAR_ROOT = "var root;literal & (x)"
_SPEC_BYTES = b'{"schema_version": "1.0", "fixture": "T04 runner test"}\n'

_TREE_SOURCE = """
import json, os, pathlib, subprocess, sys, time

child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
pathlib.Path(__PID_FILE__).write_text(json.dumps({"parent": os.getpid(), "child": child.pid}))
print("stage started", flush=True)
time.sleep(300)
"""

_LOGGING_SOURCE = """
import pathlib, sys

pathlib.Path(sys.argv[sys.argv.index("-logFile") + 1]).write_text("TEST editor log\\n")
print("starting capture", flush=True)
__TAIL__
"""

_FAILING_SOURCE = """
import pathlib, sys

pathlib.Path(sys.argv[sys.argv.index("-logFile") + 1]).write_text("TEST editor log\\n")
print("compiling scene", flush=True)
sys.exit(3)
"""

_MUTATING_SOURCE = """
import pathlib, sys

project = pathlib.Path(sys.argv[sys.argv.index("-projectPath") + 1])
for relative in (
    "Library/UnityWrite.asset",
    "Temp/unity.tmp",
    "ProjectSettings/UnityConnectSettings.asset",
    "Assets/SceneLab/Generated.cs",
):
    target = project / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("TEST workspace write\\n")
print("wrote workspace files", flush=True)
__TAIL__
"""


def _prepare(lock: RuntimeLock, tmp_path: Path) -> unity_cli.Workspace:
    """A fresh disposable workspace under a path with spaces and shell metacharacters."""
    return unity_cli.prepare_workspace(
        lock.template_path,
        spec_bytes=_SPEC_BYTES,
        episode_bytes=_SPEC_BYTES,
        var_root=tmp_path / _SPACED_VAR_ROOT,
    )


def _relock(data: dict, executable: Path) -> RuntimeLock:
    """Re-pin a freshly written controlled executable into the fixture's lock."""
    return RuntimeLock.model_validate(
        {
            **data,
            "editor_path": str(executable),
            "editor_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        }
    )


def _editor(tmp_path: Path, name: str, source: str) -> Path:
    """A controlled editor in its own hostile directory (the fixture owns its own)."""
    directory = tmp_path / name
    directory.mkdir()
    return support.write_fake_editor(directory, source)


def _invocations(calls: Path) -> list[list[str]]:
    return [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()]


def test_stage_arguments_keep_spaced_paths_in_single_elements(pinned_fixture, tmp_path):
    """Each launch is an argument array; no shell may re-split the spaced workspace paths."""
    data, _, calls = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    workspace = _prepare(lock, tmp_path)
    assert " " in str(workspace.root)

    result = unity_cli.run_build_tests(lock, workspace, timeout_s=120)

    assert [stage.stage for stage in result.stages] == ["build", "editmode", "playmode"]
    assert result.ok
    # The controlled editor really ran every stage and wrote its outputs into the workspace.
    assert (workspace.out / "runtime.json").is_file()
    assert (workspace.out / "editmode.xml").is_file()
    assert (workspace.out / "playmode.xml").is_file()

    project, out = str(workspace.root), str(workspace.out)
    expected = [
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
    ]
    recorded = _invocations(calls)
    assert recorded == expected
    for args in recorded:
        # A path with spaces arrives as one untouched element on both platforms.
        assert args[args.index("-projectPath") + 1] == project
        assert args[args.index("-sceneLabOut") + 1] == out
        assert " " in args[args.index("-projectPath") + 1]


def test_render_and_test_launches_never_disable_graphics(pinned_fixture, tmp_path):
    """GPU capture must never be launched with ``-nographics`` (plan W4/S0 rule)."""
    data, _, calls = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    workspace = _prepare(lock, tmp_path)
    assert unity_cli.run_build_tests(lock, workspace, timeout_s=120).ok

    recorded = _invocations(calls)
    assert len(recorded) == 3
    platforms = []
    for args in recorded:
        assert "-nographics" not in args
        assert "-batchmode" in args
        if "-runTests" in args:
            platforms.append(args[args.index("-testPlatform") + 1])
    # The PlayMode suite carries the render/capture tests (EvidenceCaptureTests.CaptureNineFrames),
    # so this covers the render path without needing a real editor.
    assert platforms == ["EditMode", "PlayMode"]


def test_run_stage_streams_into_its_log_and_honours_the_caller_deadline(
    pinned_fixture, tmp_path, monkeypatch
):
    """The containment seam receives an argument array, the caller's timeout, and the open log."""
    data, _, _ = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    workspace = _prepare(lock, tmp_path)
    seen: dict[str, object] = {}
    deadlines: list[float] = []

    def fake_run(command, *, timeout, stdout):
        seen["command"] = list(command)
        deadlines.append(timeout)
        stdout.write(b"TEST captured output\n")
        return 0

    monkeypatch.setattr(unity_cli, "run_owned_process", fake_run)
    default = unity_cli.run_stage(lock, workspace, "playmode", ["-batchmode", "-runTests"])
    short = unity_cli.run_stage(
        lock, workspace, "playmode", ["-batchmode", "-runTests"], timeout_s=7.5
    )

    assert default.exit_code == 0 and short.exit_code == 0
    assert seen["command"] == [str(lock.editor_path), "-batchmode", "-runTests"]
    assert short.log_path == workspace.out / "playmode.process.log"
    assert short.log_path.read_bytes() == b"TEST captured output\n"
    # The short-policy deadline reaches the supervisor; the module default is the fallback only.
    assert deadlines == [unity_cli.STAGE_TIMEOUT_S, 7.5]


def test_run_stage_forces_the_locks_pinned_graphics_device(pinned_fixture, tmp_path, monkeypatch):
    """Every job stage launches on the device the lock pins (A4-007), and only a pin adds a flag.

    ``run_stage`` is the launch path of real jobs (``UnityExecutor``), ``scenelab unity tests`` and
    ``execute-fixture``; the smoke and the probe have their own call sites, so a stage that dropped
    the pin would render on the editor's default device while the manifest still names the pin.
    """
    data, _, _ = pinned_fixture
    commands: list[list[str]] = []

    def fake_run(command, *, timeout, stdout):
        commands.append(list(command))
        return 0

    monkeypatch.setattr(unity_cli, "run_owned_process", fake_run)
    pinned = RuntimeLock.model_validate({**data, "graphics_api": "Vulkan"})
    unpinned = RuntimeLock.model_validate(data)
    assert unpinned.graphics_api is None
    unity_cli.run_stage(pinned, _prepare(pinned, tmp_path / "pinned"), "build", ["-batchmode"])
    unity_cli.run_stage(unpinned, _prepare(unpinned, tmp_path / "plain"), "build", ["-batchmode"])

    assert commands[0] == [str(pinned.editor_path), "-force-vulkan", "-batchmode"]
    assert commands[1] == [str(unpinned.editor_path), "-batchmode"]
    assert not any(part.startswith("-force-") for part in commands[1])


def test_timeout_kills_the_whole_child_tree(pinned_fixture, tmp_path):
    """A short-policy deadline must stop the process tree, not just the launcher."""
    data, _, _ = pinned_fixture
    pid_file = tmp_path / "tree-pids.json"
    editor = _editor(
        tmp_path, "runner editor", _TREE_SOURCE.replace("__PID_FILE__", repr(str(pid_file)))
    )
    lock = _relock(data, editor)
    workspace = _prepare(lock, tmp_path)
    pids: dict[str, int] = {}
    try:
        started = time.monotonic()
        with pytest.raises(subprocess.TimeoutExpired):
            unity_cli.run_stage(
                lock, workspace, "playmode", ["-batchmode", "-runTests"], timeout_s=5.0
            )
        elapsed = time.monotonic() - started
        assert elapsed < 60, "the caller's deadline must bound the launch, never the 300 s default"
        pids = json.loads(pid_file.read_text(encoding="utf-8"))
        assert not support.pid_alive(pids["parent"])
        assert support.wait_for(lambda: not support.pid_alive(pids["child"]), timeout=15)
    finally:
        for pid in pids.values():
            support.force_kill(int(pid))


def test_cancel_running_editor_kills_children_and_retains_logs(pinned_fixture, tmp_path):
    data, _, _ = pinned_fixture
    pid_file = tmp_path / "cancel-tree-pids.json"
    editor = _editor(
        tmp_path, "cancel editor", _TREE_SOURCE.replace("__PID_FILE__", repr(str(pid_file)))
    )
    lock = _relock(data, editor)
    workspace = _prepare(lock, tmp_path)
    source_hash = template_sha256(lock.template_path)
    try:
        with pytest.raises(SceneLabError) as caught:
            unity_cli.run_stage(
                lock,
                workspace,
                "playmode",
                ["-batchmode", "-runTests"],
                timeout_s=120,
                cancel_check=pid_file.exists,
            )
        assert caught.value.code == ErrorCode.CANCELLED
        pids = json.loads(pid_file.read_text(encoding="utf-8"))
        assert not support.pid_alive(pids["parent"])
        assert support.wait_for(lambda: not support.pid_alive(pids["child"]), timeout=15)
        assert "stage started" in (workspace.out / "playmode.process.log").read_text()
        assert template_sha256(lock.template_path) == source_hash
    finally:
        if pid_file.exists():
            for pid in json.loads(pid_file.read_text()).values():
                support.force_kill(pid)


def test_cancelled_executor_keeps_diagnostic_bytes_before_workspace_cleanup(
    pinned_fixture, tmp_path
):
    import uuid

    from scenelab.contracts.episode import EPISODE_V1, make_episode_inputs
    from scenelab.contracts.evidence import ExecutionJob
    from scenelab.storage.artifacts import InMemoryArtifactStore
    from scenelab.workers.unity_executor import UnityExecutionError, UnityExecutor
    from tests.agents.critic_support import clean_spec

    data, _, _ = pinned_fixture
    pid_file = tmp_path / "executor-tree-pids.json"
    editor = _editor(
        tmp_path, "cancel executor", _TREE_SOURCE.replace("__PID_FILE__", repr(str(pid_file)))
    )
    executor = object.__new__(UnityExecutor)
    executor.lock = _relock(data, editor)
    executor.var_root = tmp_path / "executor-var"
    executor.keep_workspace, executor.timeout_s = False, 120
    executor.cancel_check = pid_file.exists
    spec = clean_spec()
    job = ExecutionJob(
        job_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        candidate_id=uuid.uuid4(),
        candidate_snapshot_sha256=spec.sha256(),
        kind="reference",
        seed=11,
        attempt=1,
        fencing_token=1,
        status="RUNNING",
    )
    store = InMemoryArtifactStore()
    try:
        with pytest.raises(UnityExecutionError) as caught:
            executor.execute(
                job,
                spec,
                make_episode_inputs(spec, EPISODE_V1, 11),
                tmp_path / "retained",
                store=store,
                worker_id="fake-editor",
            )
        assert caught.value.code == ErrorCode.CANCELLED
        assert caught.value.error_evidence is not None and caught.value.error_evidence.logs
        assert any(
            b"stage started" in store.get(ref.storage_key)
            for ref in caught.value.error_evidence.logs
        )
        assert not list((executor.var_root / "ws").iterdir())
    finally:
        if pid_file.exists():
            for pid in json.loads(pid_file.read_text()).values():
                support.force_kill(pid)


def test_timeout_retains_the_partial_stage_log(pinned_fixture, tmp_path):
    """Evidence already written to the stage log survives the kill that follows a timeout."""
    data, _, _ = pinned_fixture
    editor = _editor(
        tmp_path,
        "runner editor",
        _LOGGING_SOURCE.replace("__TAIL__", "import time\ntime.sleep(300)\n"),
    )
    lock = _relock(data, editor)
    workspace = _prepare(lock, tmp_path)

    with pytest.raises(subprocess.TimeoutExpired):
        unity_cli.run_stage(
            lock,
            workspace,
            "capture",
            ["-batchmode", "-logFile", str(workspace.out / "capture.log")],
            timeout_s=5.0,
        )

    log = workspace.out / "capture.process.log"
    assert b"starting capture" in log.read_bytes()
    assert (workspace.out / "capture.log").read_text(encoding="utf-8") == "TEST editor log\n"


def test_failed_stage_stops_the_sequence_and_retains_its_logs(pinned_fixture, tmp_path):
    """A non-zero stage is recorded, its logs are kept, and later stages must not launch."""
    data, _, _ = pinned_fixture
    editor = _editor(tmp_path, "runner editor", _FAILING_SOURCE)
    lock = _relock(data, editor)
    workspace = _prepare(lock, tmp_path)

    result = unity_cli.run_build_tests(lock, workspace, timeout_s=120)

    assert [stage.stage for stage in result.stages] == ["build"]
    assert result.stages[0].exit_code == 3
    assert not result.ok
    assert b"compiling scene" in result.stages[0].log_path.read_bytes()
    assert (workspace.out / "editor.log").read_text(encoding="utf-8") == "TEST editor log\n"
    assert not (workspace.out / "editmode.xml").exists()
    assert not (workspace.out / "playmode.xml").exists()


def test_unlaunchable_stage_still_creates_its_log(pinned_fixture, tmp_path):
    """A launch that cannot even start leaves an (empty) log behind for diagnosis."""
    data, _, calls = pinned_fixture
    broken = RuntimeLock.model_validate(
        {**data, "editor_path": str(tmp_path / "missing editor dir" / "test-unity-missing")}
    )
    workspace = _prepare(broken, tmp_path)

    with pytest.raises(OSError):
        unity_cli.run_stage(broken, workspace, "build", ["-batchmode"])

    log = workspace.out / "build.process.log"
    assert log.is_file() and log.read_bytes() == b""
    assert not calls.exists()


def test_immutable_template_survives_finished_and_killed_runs(pinned_fixture, tmp_path):
    """Writes a launch makes inside its disposable copy must never reach the pinned source."""
    data, _, _ = pinned_fixture
    lock = RuntimeLock.model_validate(data)
    template, before = lock.template_path, template_sha256(lock.template_path)
    assert before == lock.template_sha256
    write = "TEST workspace write\n"

    finished = _relock(
        data,
        _editor(tmp_path, "finished editor", _MUTATING_SOURCE.replace("__TAIL__", "")),
    )
    workspace = _prepare(finished, tmp_path)
    assert unity_cli.run_build_tests(finished, workspace, timeout_s=120).ok
    assert (workspace.root / "Library" / "UnityWrite.asset").read_text(encoding="utf-8") == write
    assert (workspace.root / "Assets" / "SceneLab" / "Generated.cs").read_text(
        encoding="utf-8"
    ) == write
    assert template_sha256(workspace.root) != before
    assert template_sha256(template) == before
    assert not (template / "Library").exists()
    assert not (template / "Assets" / "SceneLab" / "Generated.cs").exists()

    killed = _relock(
        data,
        _editor(
            tmp_path,
            "killed editor",
            _MUTATING_SOURCE.replace("__TAIL__", "import time\ntime.sleep(300)\n"),
        ),
    )
    killed_workspace = _prepare(killed, tmp_path)
    with pytest.raises(subprocess.TimeoutExpired):
        unity_cli.run_stage(
            killed,
            killed_workspace,
            "build",
            ["-batchmode", "-projectPath", str(killed_workspace.root)],
            timeout_s=5.0,
        )
    assert (killed_workspace.root / "Library" / "UnityWrite.asset").is_file()
    assert template_sha256(template) == before
