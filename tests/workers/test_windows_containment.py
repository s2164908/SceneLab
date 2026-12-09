"""T00 W1/W2: Windows Job Object containment and Windows-safe evidence handling (real processes).

These run real child processes inside real Job Objects; nothing here launches Unity. They are the
Windows twins of the POSIX process-group tests in ``test_runtime_lock.py``: Windows has no ``SIGTERM``
to observe, so they assert the property that matters, that the whole tree is gone and nothing else.
"""

from __future__ import annotations

import ctypes
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from tests.workers import support

pytestmark = support.windows_only

SLEEP_FOREVER = "import time; time.sleep(120)"


def _runtime():
    return importlib.import_module("scenelab.workers.runtime")


def _job():
    return importlib.import_module("scenelab.workers.windows_job")


def _tree_source(pid_file: Path, *, exit_code: int | None = None) -> str:
    """A main process that spawns a long-lived grandchild, records both pids, then sleeps or exits."""
    ending = f"sys.exit({exit_code})" if exit_code is not None else "time.sleep(120)"
    return (
        "import json, os, pathlib, subprocess, sys, time\n"
        f"child = subprocess.Popen([sys.executable, '-c', {SLEEP_FOREVER!r}])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text("
        "json.dumps({'main': os.getpid(), 'grandchild': child.pid}))\n"
        f"{ending}\n"
    )


def _recorded_pids(pid_file: Path, timeout: float = 15.0) -> dict[str, int]:
    assert support.wait_for(lambda: pid_file.exists() and bool(pid_file.read_text()), timeout)
    return json.loads(pid_file.read_text())


@pytest.fixture
def unrelated_process():
    process = subprocess.Popen([sys.executable, "-c", SLEEP_FOREVER])
    yield process
    process.kill()
    process.wait()


def test_windows_job_kills_descendants_on_timeout(tmp_path):
    """A hung editor and everything it started die at the deadline, and the job is empty after."""
    windows_job = _job()
    pid_file = tmp_path / "pids.json"
    stats = []
    started = time.monotonic()
    with open(os.devnull, "wb") as sink, pytest.raises(subprocess.TimeoutExpired):
        windows_job.run_in_job(
            [sys.executable, "-c", _tree_source(pid_file)],
            timeout=3.0,
            stdout=sink,
            observer=stats.append,
        )
    assert time.monotonic() - started < 15, "no window to close, so no grace wait should be paid"
    pids = _recorded_pids(pid_file)
    assert not support.pid_alive(pids["main"])
    assert not support.pid_alive(pids["grandchild"])
    # The orphan check is the job's own list: nothing may remain, and the tree was real (a launcher,
    # the interpreter and the grandchild at least), so this is not vacuous.
    assert stats[0].active_processes == 0
    assert stats[0].total_processes >= 3


def test_windows_job_kill_on_close_when_supervisor_dies(tmp_path, unrelated_process):
    """If the supervisor is killed outright (no finally blocks), the OS still kills the tree."""
    pid_file = tmp_path / "pids.json"
    supervisor_source = (
        "import os, sys, time\n"
        "from scenelab.workers import windows_job\n"
        "job = windows_job.WindowsJob()  # never closed by us: the OS must do it when we die\n"
        "sink = open(os.devnull, 'wb')\n"
        f"job.spawn([sys.executable, '-c', {_tree_source(pid_file)!r}], stdout=sink)\n"
        "time.sleep(120)\n"
    )
    supervisor = subprocess.Popen([sys.executable, "-c", supervisor_source])
    try:
        pids = _recorded_pids(pid_file)
        assert support.pid_alive(pids["main"]) and support.pid_alive(pids["grandchild"])
        supervisor.kill()  # TerminateProcess: nothing in the supervisor gets to run
        supervisor.wait(timeout=10)
        assert support.wait_for(
            lambda: (
                not support.pid_alive(pids["main"]) and not support.pid_alive(pids["grandchild"])
            )
        ), "kill-on-close did not reap the tree after the supervisor died"
        assert unrelated_process.poll() is None
    finally:
        if supervisor.poll() is None:
            supervisor.kill()
        supervisor.wait()


def test_windows_unrelated_process_survives(tmp_path, unrelated_process):
    """Only the launch's own tree is stopped; a process that merely shares the host is untouched."""
    windows_job = _job()
    with open(os.devnull, "wb") as sink, pytest.raises(subprocess.TimeoutExpired):
        windows_job.run_in_job(
            [sys.executable, "-c", _tree_source(tmp_path / "pids.json")],
            timeout=2.5,
            stdout=sink,
        )
    assert unrelated_process.poll() is None
    assert support.pid_alive(unrelated_process.pid)


def test_windows_orphan_check_reports_survivor(tmp_path, monkeypatch):
    """If termination leaves a process in the job, the launch fails loudly instead of passing."""
    windows_job = _job()
    pid_file = tmp_path / "pids.json"
    monkeypatch.setattr(windows_job.WindowsJob, "terminate", lambda self, exit_code=1: None)
    with open(os.devnull, "wb") as sink, pytest.raises(subprocess.TimeoutExpired) as raised:
        # The leader exits at once and leaves a grandchild, so only the job's list can see it.
        windows_job.run_in_job(
            [sys.executable, "-c", _tree_source(pid_file, exit_code=0)],
            timeout=30,
            stdout=sink,
            grace_s=0.2,
            cleanup_s=0.5,
        )
    assert "did not empty" in str(raised.value.stderr)
    grandchild = _recorded_pids(pid_file)["grandchild"]
    # Backstop: leaving the supervisor's scope closes the handle, and kill-on-close reaps it anyway.
    assert support.wait_for(lambda: not support.pid_alive(grandchild))


def test_windows_job_normal_exit_returns_code_and_reaps_lingering_descendant(tmp_path):
    """The exit code survives, and a descendant the editor left running is reaped before we return."""
    windows_job = _job()
    pid_file = tmp_path / "pids.json"
    stats = []
    with open(os.devnull, "wb") as sink:
        code = windows_job.run_in_job(
            [sys.executable, "-c", _tree_source(pid_file, exit_code=5)],
            timeout=30,
            stdout=sink,
            observer=stats.append,
        )
    assert code == 5
    pids = _recorded_pids(pid_file)
    assert not support.pid_alive(pids["grandchild"]), "lingering descendant survived the launch"
    assert stats[0].active_processes == 0


def test_windows_job_descendant_cannot_escape_by_breaking_away(tmp_path):
    """CREATE_BREAKAWAY_FROM_JOB is either refused or leaves the child inside the job, never outside."""
    windows_job = _job()
    pid_file = tmp_path / "breakaway.json"
    source = (
        "import json, pathlib, subprocess, sys, time\n"
        "try:\n"
        f"    child = subprocess.Popen([sys.executable, '-c', {SLEEP_FOREVER!r}],\n"
        "                             creationflags=0x01000000)  # CREATE_BREAKAWAY_FROM_JOB\n"
        "    result = {'pid': child.pid}\n"
        "except OSError as exc:\n"
        "    result = {'denied': str(exc)}\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(json.dumps(result))\n"
        "time.sleep(120)\n"
    )
    with windows_job.WindowsJob() as job, open(os.devnull, "wb") as sink:
        process = job.spawn([sys.executable, "-c", source], stdout=sink)
        result = _recorded_pids(pid_file)
        if "pid" in result:
            # Nested jobs: the flag is accepted, but the inner (our) job still owns the child.
            assert result["pid"] in job.process_ids()
        job.stop(process, grace_s=0.0, cleanup_s=5.0)
        if "pid" in result:
            assert support.wait_for(lambda: not support.pid_alive(result["pid"]))


def test_windows_close_request_reaches_job_windows_and_allows_a_clean_exit(tmp_path):
    """The grace phase: WM_CLOSE reaches a window owned by the job, so the process can exit itself."""
    windows_job = _job()
    closed = tmp_path / "closed.txt"
    ready = tmp_path / "ready.txt"
    source = (
        "import ctypes, pathlib, time\n"
        "from ctypes import wintypes\n"
        "u = ctypes.WinDLL('user32', use_last_error=True)\n"
        "u.CreateWindowExW.restype = wintypes.HWND\n"
        "u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,"
        " wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,"
        " wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]\n"
        "u.IsWindow.argtypes = [wintypes.HWND]\n"
        "u.PeekMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT,"
        " wintypes.UINT]\n"
        "u.DispatchMessageW.argtypes = [ctypes.c_void_p]\n"
        "hwnd = u.CreateWindowExW(0, 'STATIC', 'scenelab-job-test', 0, 0, 0, 10, 10, None, None,"
        " None, None)\n"
        "assert hwnd, ctypes.get_last_error()\n"
        f"pathlib.Path({str(ready)!r}).write_text('ready')\n"
        "msg = wintypes.MSG()\n"
        "while u.IsWindow(hwnd):\n"
        "    while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):\n"
        "        u.DispatchMessageW(ctypes.byref(msg))\n"
        "    time.sleep(0.01)\n"
        f"pathlib.Path({str(closed)!r}).write_text('closed by WM_CLOSE')\n"
    )
    with windows_job.WindowsJob() as job, open(os.devnull, "wb") as sink:
        process = job.spawn([sys.executable, "-c", source], stdout=sink)
        assert support.wait_for(ready.exists, 15)
        # Let stop() do the asking (a second, earlier request could find the window already gone),
        # and just record how many windows it asked to close.
        posted: list[int] = []
        original = job.request_close
        job.request_close = lambda: posted.append(original()) or posted[-1]
        job.stop(process, grace_s=10.0, cleanup_s=5.0)
    assert posted and posted[0] >= 1, "no top-level window of the job received WM_CLOSE"
    assert closed.read_text() == "closed by WM_CLOSE"
    assert process.returncode == 0, "the process should have exited itself, not been terminated"


def test_windows_process_id_list_grows_when_the_initial_buffer_is_too_small(tmp_path, monkeypatch):
    """ERROR_MORE_DATA is handled: a job with more processes than the first buffer still reports all."""
    windows_job = _job()
    monkeypatch.setattr(windows_job, "_INITIAL_PROCESS_ID_CAPACITY", 1)
    pid_file = tmp_path / "pids.json"
    with windows_job.WindowsJob() as job, open(os.devnull, "wb") as sink:
        process = job.spawn([sys.executable, "-c", _tree_source(pid_file)], stdout=sink)
        pids = _recorded_pids(pid_file)
        members = job.process_ids()
        assert pids["main"] in members and pids["grandchild"] in members and len(members) >= 3
        job.stop(process, grace_s=0.0, cleanup_s=5.0)


def test_windows_job_structures_match_the_win32_abi():
    """A wrong ctypes layout would silently corrupt SetInformationJobObject; pin the x64 sizes."""
    windows_job = _job()
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        pytest.skip("the pinned sizes are the 64-bit Windows ABI")
    assert ctypes.sizeof(windows_job._BasicLimit) == 64
    assert ctypes.sizeof(windows_job._IoCounters) == 48
    assert ctypes.sizeof(windows_job._ExtendedLimit) == 144
    assert ctypes.sizeof(windows_job._BasicAccounting) == 48


def test_windows_job_rejects_use_after_close():
    windows_job = _job()
    job = windows_job.WindowsJob()
    job.close()
    job.close()  # closing twice is harmless
    with pytest.raises(ValueError, match="closed"):
        job.process_ids()


def test_windows_containment_probe_proves_containment_in_this_environment():
    """verify_runtime must rest on a real job (nested under any outer job), not on the OS name."""
    windows_job = _job()
    ok, detail = windows_job.containment_probe()
    assert ok, detail
    assert _runtime()._containment_mechanism() == "windows_job_object"


def test_windows_verify_runtime_reports_the_job_object_mechanism(pinned_fixture):
    runtime = _runtime()
    data, _, _ = pinned_fixture
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    containment = next(c for c in report.checks if c.name == "process_containment")
    assert containment.passed and "Job Object" in containment.message
    assert report.valid


def test_windows_smoke_timeout_kills_the_whole_tree_through_run_smoke(
    pinned_fixture,
    tmp_path,
    monkeypatch,
    unrelated_process,
):
    """End to end through the real launch path, with the .cmd fake living in a hostile directory."""
    runtime = _runtime()
    data, _, _ = pinned_fixture
    pid_file = tmp_path / "hung.json"
    editor = Path(data["editor_path"])
    hang = (
        "import json, os, subprocess, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
        f"pathlib.Path({str(pid_file)!r}).write_text(json.dumps("
        "{'main': os.getpid(), 'grandchild': child.pid}))\n"
        "time.sleep(120)\n"
    )
    editor.write_text(
        editor.read_text().replace('if "-runTests" in args:', hang + 'if "-runTests" in args:')
    )
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    monkeypatch.setattr(runtime, "_SMOKE_TIMEOUT_SECONDS", 4.0)
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "editmode_exit" in [check.name for check in report.checks if not check.passed]
    pids = _recorded_pids(pid_file)
    assert not support.pid_alive(pids["main"]) and not support.pid_alive(pids["grandchild"])
    assert unrelated_process.poll() is None


# --- W2: reparse points (junctions) need no privilege, so they are tested without elevation -------


def test_reparse_point_detection_covers_symlinks_and_junctions(tmp_path):
    runtime = _runtime()
    plain = tmp_path / "plain.txt"
    plain.write_text("x")
    target = tmp_path / "target"
    target.mkdir()
    junction = tmp_path / "junction"
    support.make_junction(junction, target)
    assert not runtime._is_reparse_point(plain.lstat())
    assert not runtime._is_reparse_point(target.lstat())
    assert runtime._is_reparse_point(junction.lstat())
    assert runtime._is_link(junction) and not runtime._is_link(plain)
    # os.path.islink is False for a junction, which is exactly why the attribute check exists.
    assert not junction.is_symlink()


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
def test_smoke_rejects_evidence_junctions_without_reading_targets(
    pinned_fixture,
    tmp_path,
    artifact,
):
    """The junction twin of the symlink test: an evidence path that is a link never counts."""
    runtime = _runtime()
    data, _, _ = pinned_fixture
    external = tmp_path / "external"
    external.mkdir()
    sentinel = external / "secret.txt"
    sentinel.write_bytes(b"EXTERNAL TEST FIXTURE; preserve these bytes")
    editor = Path(data["editor_path"])
    with editor.open("a") as script:
        script.write(f"""
if "-executeMethod" in args:
    import subprocess
    alias = pathlib.Path(value("-sceneLabOut")) / {artifact!r}
    alias.unlink(missing_ok=True)
    subprocess.run(["cmd", "/c", "mklink", "/J", str(alias), {str(external)!r}],
                   check=True, capture_output=True)
""")
    data["editor_sha256"] = hashlib.sha256(editor.read_bytes()).hexdigest()
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), tmp_path / "smoke")
    assert not report.valid
    assert "artifact_paths" in [check.name for check in report.checks if not check.passed]
    assert artifact not in report.artifact_sha256
    assert sentinel.read_bytes() == b"EXTERNAL TEST FIXTURE; preserve these bytes"


def test_smoke_rejects_late_report_junction(pinned_fixture, tmp_path, monkeypatch):
    """The report destination is swapped for a link after validation: never written through."""
    runtime = _runtime()
    data, _, _ = pinned_fixture
    output = tmp_path / "smoke"
    external = tmp_path / "external-report"
    external.mkdir()
    sentinel = external / "keep.txt"
    sentinel.write_bytes(b"EXTERNAL TEST FIXTURE; preserve these bytes")
    original_verify_gpu = runtime._verify_gpu

    def replace_report_after_snapshots(lock, payload):
        result = original_verify_gpu(lock, payload)
        support.make_junction(output / "smoke.json", external)
        return result

    monkeypatch.setattr(runtime, "_verify_gpu", replace_report_after_snapshots)
    report = runtime.run_smoke(runtime.RuntimeLock.model_validate(data), output)
    assert not report.valid
    assert "artifact_paths" in [check.name for check in report.checks if not check.passed]
    assert next(check for check in report.checks if check.name == "gpu_identity").passed
    assert (output / "smoke.json").is_dir()  # still the junction: nothing replaced or wrote it
    assert sentinel.read_bytes() == b"EXTERNAL TEST FIXTURE; preserve these bytes"
    assert sorted(path.name for path in external.iterdir()) == ["keep.txt"]


@pytest.mark.parametrize("directory", ["Assets", "Packages", "ProjectSettings"])
def test_template_hash_rejects_junctions_without_following_them(
    pinned_fixture, tmp_path, directory
):
    runtime = _runtime()
    data, _, _ = pinned_fixture
    template = Path(data["template_path"])
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "leaked.cs").write_text("// outside the template\n")
    support.make_junction(template / directory / "linked", outside)
    with pytest.raises(ValueError, match="link is forbidden"):
        runtime.template_sha256(template)
    # verify_runtime reports it as a failed template check rather than hashing foreign content.
    report = runtime.verify_runtime(runtime.RuntimeLock.model_validate(data))
    assert not report.valid
    assert "template_sha256" in [check.name for check in report.checks if not check.passed]


def test_template_hash_rejects_a_junction_used_as_a_whole_directory(pinned_fixture, tmp_path):
    runtime = _runtime()
    data, _, _ = pinned_fixture
    template = Path(data["template_path"])
    real = tmp_path / "real-assets"
    (template / "Assets").rename(real)
    support.make_junction(template / "Assets", real)
    with pytest.raises(ValueError, match="real Assets directory"):
        runtime.template_sha256(template)


def test_template_hash_is_unchanged_by_the_windows_aware_walk(pinned_fixture):
    """The explicit scandir walk must hash exactly what the original rglob walk hashed."""
    runtime = _runtime()
    data, _, _ = pinned_fixture
    assert runtime.template_sha256(Path(data["template_path"])) == support.source_hash(
        Path(data["template_path"])
    )
