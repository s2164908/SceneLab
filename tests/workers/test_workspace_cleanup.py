"""Windows junctions must not be traversed by workspace retention."""

import os
import subprocess
import sys

import pytest

from scenelab.orchestration import recovery
from scenelab.orchestration.recovery import RecoveryManager
from tests.orchestration.test_workspace_safety import _owned
from tests.workers.support import make_junction


@pytest.mark.skipif(sys.platform != "win32", reason="NTFS junction regression")
def test_workspace_cleanup_preserves_nested_junction_and_its_target(tmp_path):
    workspace = _owned(tmp_path / "ws")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.log").write_bytes(b"outside diagnostic")
    make_junction(workspace / "linked", outside)
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=workspace.parent, diagnostics_root=tmp_path / "diag"
    )
    assert report.failed == [workspace.name]
    assert workspace.exists() and (outside / "keep.log").read_bytes() == b"outside diagnostic"


@pytest.mark.skipif(sys.platform != "win32", reason="NTFS junction regression")
def test_workspace_cleanup_preserves_reparse_root(tmp_path):
    workspace = _owned(tmp_path / "actual")
    root = tmp_path / "ws"
    make_junction(root, workspace.parent)
    report = RecoveryManager(None).cleanup_workspaces(
        workspaces_root=root, diagnostics_root=tmp_path / "diag"
    )
    assert not report.removed and workspace.exists()


def test_owner_liveness_is_query_only_and_distinguishes_exited_process(monkeypatch):
    completed = subprocess.Popen([sys.executable, "-c", "pass"])
    completed.wait(timeout=10)
    if sys.platform == "win32":

        def unsafe_signal(*args, **kwargs):
            raise AssertionError("a Windows PID query must not send a signal")

        monkeypatch.setattr(os, "kill", unsafe_signal)
    assert recovery._pid_alive(os.getpid())
    assert not recovery._pid_alive(completed.pid)


@pytest.mark.skipif(sys.platform != "win32", reason="Win32 query uncertainty")
@pytest.mark.parametrize("error,alive", [(5, True), (87, False), (1234, True)])
def test_windows_owner_query_retains_denied_or_unknown_process(monkeypatch, error, alive):
    import ctypes
    from types import SimpleNamespace

    kernel = SimpleNamespace(
        OpenProcess=lambda *args: None,
        GetExitCodeProcess=lambda *args: True,
        CloseHandle=lambda *args: True,
    )
    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: kernel)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: error)
    assert recovery._pid_alive(12345) is alive
