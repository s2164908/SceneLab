"""Platform helpers for the T00 launcher tests (plan W3).

The launcher tests need a controlled stand-in for ``Unity.exe`` that obeys the same contract on every
host. POSIX runs a shebang script. Windows cannot execute a shebang, so there the stand-in is a
``.cmd`` that is *also* the Python source: its first line is a batch header that runs the
interpreter on the file itself (``python -x`` skips that first line). One file is therefore both
the launcher and the code, so tests that append code to "the editor" and re-pin its hash behave the
same on both platforms. It lives in a directory whose name contains spaces and shell metacharacters,
and the code under test still launches it with an argument array.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

import pytest

IS_WINDOWS = sys.platform == "win32"


def source_hash(template: Path) -> str:
    """Independent fixture digest: sorted source path/content hashes, canonical JSON."""
    sources = [
        {
            "path": p.relative_to(template).as_posix(),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        for directory in ("Assets", "Packages", "ProjectSettings")
        for p in (template / directory).rglob("*")
        if p.is_file()
    ]
    raw = json.dumps(
        sorted(sources, key=lambda v: v["path"]), sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(raw.encode()).hexdigest()


# Spaces and cmd.exe metacharacters, but not % ^ ! which have no safe quoting inside a batch file.
HOSTILE_DIRECTORY_NAME = "test unity;literal-$text & (x)"
_WINERROR_PRIVILEGE_NOT_HELD = 1314


def _interpreter() -> str:
    """The real interpreter: it skips the venv launcher, which would only add a process layer."""
    base = getattr(sys, "_base_executable", "")
    return base if base and Path(base).is_file() else sys.executable


def write_fake_editor(tmp_path: Path, source: str) -> Path:
    """Write the controlled TEST executable running ``source`` and return its path."""
    if IS_WINDOWS:
        directory = tmp_path / HOSTILE_DIRECTORY_NAME
        directory.mkdir()
        editor = directory / "test-unity.cmd"
        # ``& exit`` (not ``& exit /b``) is what propagates the interpreter's exit code.
        header = f'@"{_interpreter()}" -x "%~f0" %* & exit\r\n'
        editor.write_bytes(header.encode() + source.replace("\n", "\r\n").encode())
        return editor
    editor = tmp_path / "test-unity;literal-$text"
    editor.write_text(f"#!{sys.executable}\n{source}")
    editor.chmod(0o700)
    return editor


posix_only = pytest.mark.skipif(
    IS_WINDOWS,
    reason="needs POSIX signals/process groups; its Windows twin is in test_windows_containment.py",
)
windows_only = pytest.mark.skipif(not IS_WINDOWS, reason="needs Windows Job Objects")


@lru_cache(maxsize=1)
def can_create_symlinks() -> bool:
    """False on Windows without Developer Mode or elevation (WinError 1314); true elsewhere."""
    if not IS_WINDOWS:
        return True
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / "target"
        target.write_text("x")
        try:
            os.symlink(target, Path(scratch) / "link")
        except OSError as exc:
            if getattr(exc, "winerror", None) == _WINERROR_PRIVILEGE_NOT_HELD:
                return False
            raise
    return True


needs_symlinks = pytest.mark.skipif(
    not can_create_symlinks(),
    reason="creating symlinks needs Developer Mode or elevation on Windows (WinError 1314); "
    "the junction variants run instead",
)


def make_junction(link: Path, target: Path) -> None:
    """Create an NTFS directory junction. Unlike a symlink it needs no privilege."""
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        check=True,
        capture_output=True,
    )


def remove_junctions(root: Path) -> None:
    """Delete every junction under ``root`` (the links only, never what they point at).

    The walk inspects each entry itself and never descends into a link, so it cannot wander into
    a junction's target tree.
    """
    if not root.is_dir():
        return
    pending = [root]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.is_junction():
                    os.unlink(entry.path)
                elif entry.is_dir(follow_symlinks=False):
                    pending.append(Path(entry.path))


def pid_alive(pid: int) -> bool:
    """Liveness without signalling: ``os.kill(pid, 0)`` TERMINATES the process on Windows."""
    if not IS_WINDOWS:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    process_query_limited_information = 0x1000
    still_active = 259
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return False
        return code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def force_kill(pid: int) -> None:
    """Best-effort cleanup of a process a failed test left behind."""
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False)
    elif pid_alive(pid):
        os.kill(pid, 9)


def wait_for(condition: Callable[[], bool], timeout: float = 10.0, interval: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(interval)
    return condition()


def deny_read(path: Path) -> None:
    """Make an existing file unreadable to its own owner, on every platform.

    POSIX ``chmod(0)``; on Windows chmod only toggles the read-only flag, so an explicit deny ACE
    for Everyone on FILE_READ_DATA is used (it leaves attributes readable, so ``lstat`` still works
    and only the open fails, as on POSIX).
    """
    if IS_WINDOWS:
        subprocess.run(
            ["icacls", str(path), "/deny", "*S-1-1-0:(RD)"], check=True, capture_output=True
        )
    else:
        path.chmod(0)


def restore_read(path: Path) -> None:
    if IS_WINDOWS:
        subprocess.run(
            ["icacls", str(path), "/remove:d", "*S-1-1-0"], check=False, capture_output=True
        )
    else:
        path.chmod(0o600)


# Source snippet for a fake editor to run that does what ``deny_read`` does, from inside the process.
DENY_READ_SNIPPET = (
    'subprocess.run(["icacls", str(target), "/deny", "*S-1-1-0:(RD)"], check=True, capture_output=True)'
    if IS_WINDOWS
    else "target.chmod(0)"
)
