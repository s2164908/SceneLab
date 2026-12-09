"""Windows Job Object process-tree containment for Unity launches (plan T00 W1, section 4.1).

POSIX launches are contained by a new session and ``killpg`` (``runtime._stop_owned_process_group``).
Windows has no process groups with that guarantee, so a launch runs inside an anonymous Job Object:

* the job has ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` and no breakaway flag, so when the supervisor
  dies for any reason the operating system kills the whole tree, and no descendant can leave it;
* the child is created *suspended*, assigned to the job, and only then resumed, so it cannot start
  (or spawn) anything before it is contained;
* Windows has no ``SIGTERM``. The grace phase is a best-effort ``WM_CLOSE`` to the top-level windows
  owned by the job, a bounded wait, then ``TerminateJobObject``;
* the orphan check is the job's own process-id list: after termination it must be empty.

Only the standard library (``ctypes``) is used; a new dependency is an explicit decision
(``docs/dev_conventions.md``). Everything Win32-specific lives under ``sys.platform == "win32"`` so
that the module imports, and type-checks, on every platform; off Windows the public functions raise
``OSError`` instead of pretending to contain anything.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import IO, Any

PROBE_TIMEOUT_SECONDS = 20.0
# Slots allocated for the job's process-id list; the query is repeated with more on ERROR_MORE_DATA.
_INITIAL_PROCESS_ID_CAPACITY = 64


@dataclass(frozen=True)
class JobStats:
    """Accounting the operating system kept for one job (valid until the job handle is closed)."""

    total_processes: int
    active_processes: int
    peak_job_memory_bytes: int
    peak_process_memory_bytes: int
    user_time_s: float
    kernel_time_s: float


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    from functools import lru_cache

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _user32 = ctypes.WinDLL("user32", use_last_error=True)

    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION = 1
    _JOB_OBJECT_BASIC_PROCESS_ID_LIST = 3
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _CREATE_SUSPENDED = 0x00000004
    _CREATE_NO_WINDOW = 0x08000000
    _PROCESS_TERMINATE = 0x0001
    _PROCESS_SET_QUOTA = 0x0100
    _THREAD_SUSPEND_RESUME = 0x0002
    _TH32CS_SNAPTHREAD = 0x00000004
    _WM_CLOSE = 0x0010
    _ERROR_MORE_DATA = 234
    _INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
    _SUSPEND_FAILED = 0xFFFFFFFF

    class _BasicLimit(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_ulonglong)
            for name in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class _ExtendedLimit(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimit),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _BasicAccounting(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", wintypes.LARGE_INTEGER),
            ("TotalKernelTime", wintypes.LARGE_INTEGER),
            ("ThisPeriodTotalUserTime", wintypes.LARGE_INTEGER),
            ("ThisPeriodTotalKernelTime", wintypes.LARGE_INTEGER),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    class _ThreadEntry32(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ThreadID", wintypes.DWORD),
            ("th32OwnerProcessID", wintypes.DWORD),
            ("tpBasePri", wintypes.LONG),
            ("tpDeltaPri", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
        ]

    _WndEnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _declare(function: Any, argtypes: list[Any], restype: Any) -> None:
        # Explicit prototypes: the default int conversion truncates 64-bit handles.
        function.argtypes = argtypes
        function.restype = restype

    _declare(_kernel32.CreateJobObjectW, [wintypes.LPVOID, wintypes.LPCWSTR], wintypes.HANDLE)
    _declare(
        _kernel32.SetInformationJobObject,
        [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD],
        wintypes.BOOL,
    )
    _declare(
        _kernel32.QueryInformationJobObject,
        [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID],
        wintypes.BOOL,
    )
    _declare(_kernel32.AssignProcessToJobObject, [wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL)
    _declare(_kernel32.TerminateJobObject, [wintypes.HANDLE, wintypes.UINT], wintypes.BOOL)
    _declare(_kernel32.CloseHandle, [wintypes.HANDLE], wintypes.BOOL)
    _declare(
        _kernel32.OpenProcess, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    )
    _declare(_kernel32.CreateToolhelp32Snapshot, [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE)
    _declare(
        _kernel32.Thread32First, [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32)], wintypes.BOOL
    )
    _declare(
        _kernel32.Thread32Next, [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32)], wintypes.BOOL
    )
    _declare(_kernel32.OpenThread, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE)
    _declare(_kernel32.ResumeThread, [wintypes.HANDLE], wintypes.DWORD)
    _declare(_user32.EnumWindows, [_WndEnumProc, wintypes.LPARAM], wintypes.BOOL)
    _declare(
        _user32.GetWindowThreadProcessId,
        [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)],
        wintypes.DWORD,
    )
    _declare(
        _user32.PostMessageW,
        [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM],
        wintypes.BOOL,
    )

    def _win_error(action: str) -> OSError:
        code = ctypes.get_last_error()
        return OSError(code, f"{action} failed: {ctypes.FormatError(code).strip()}", None, code)

    class _ProcessIdList(ctypes.Structure):
        """Typed view of JOBOBJECT_BASIC_PROCESS_ID_LIST; ``_id_list_type`` supplies the layout."""

        NumberOfAssignedProcesses: int
        NumberOfProcessIdsInList: int
        ProcessIdList: Any

    @lru_cache(maxsize=8)
    def _id_list_type(capacity: int) -> type[_ProcessIdList]:
        return type(
            f"_ProcessIdList{capacity}",
            (_ProcessIdList,),
            {
                "_fields_": [
                    ("NumberOfAssignedProcesses", wintypes.DWORD),
                    ("NumberOfProcessIdsInList", wintypes.DWORD),
                    ("ProcessIdList", ctypes.c_size_t * capacity),
                ]
            },
        )

    def _resume_new_process(pid: int) -> None:
        """Resume the single suspended initial thread of a process created with CREATE_SUSPENDED."""
        snapshot = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPTHREAD, 0)
        if snapshot in (None, _INVALID_HANDLE_VALUE):
            raise _win_error("CreateToolhelp32Snapshot")
        resumed = 0
        try:
            entry = _ThreadEntry32()
            entry.dwSize = ctypes.sizeof(_ThreadEntry32)
            more = _kernel32.Thread32First(snapshot, ctypes.byref(entry))
            while more:
                if entry.th32OwnerProcessID == pid:
                    thread = _kernel32.OpenThread(_THREAD_SUSPEND_RESUME, False, entry.th32ThreadID)
                    if not thread:
                        raise _win_error("OpenThread")
                    try:
                        previous = _kernel32.ResumeThread(thread)
                    finally:
                        _kernel32.CloseHandle(thread)
                    if previous == _SUSPEND_FAILED:
                        raise _win_error("ResumeThread")
                    resumed += 1
                more = _kernel32.Thread32Next(snapshot, ctypes.byref(entry))
        finally:
            _kernel32.CloseHandle(snapshot)
        if resumed != 1:
            raise OSError(f"expected to resume exactly one suspended thread, resumed {resumed}")

    class WindowsJob:
        """One anonymous kill-on-close Job Object (use as a context manager)."""

        def __init__(self) -> None:
            handle = _kernel32.CreateJobObjectW(None, None)
            if not handle:
                raise _win_error("CreateJobObjectW")
            self._handle: int | None = handle
            limits = _ExtendedLimit()
            # KILL_ON_JOB_CLOSE: the OS kills the tree if the supervisor dies. No breakaway flag is
            # set, so descendants cannot leave the job. DIE_ON_UNHANDLED_EXCEPTION suppresses crash
            # dialogs that would hang an unattended launch.
            limits.BasicLimitInformation.LimitFlags = (
                _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | _JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION
            )
            ok = _kernel32.SetInformationJobObject(
                handle,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(limits),
                ctypes.sizeof(limits),
            )
            if not ok:
                error = _win_error("SetInformationJobObject")
                self.close()
                raise error

        def __enter__(self) -> WindowsJob:
            return self

        def __exit__(self, *exc_info: object) -> None:
            self.close()

        def _require_handle(self) -> int:
            if self._handle is None:
                raise ValueError("the job object is closed")
            return self._handle

        def close(self) -> None:
            """Close the handle. Anything still in the job is killed by KILL_ON_JOB_CLOSE."""
            handle, self._handle = self._handle, None
            if handle is not None:
                _kernel32.CloseHandle(handle)

        def _assign(self, pid: int) -> None:
            process = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
            if not process:
                raise _win_error("OpenProcess")
            try:
                if not _kernel32.AssignProcessToJobObject(self._require_handle(), process):
                    raise _win_error("AssignProcessToJobObject")
            finally:
                _kernel32.CloseHandle(process)

        def spawn(self, command: Sequence[str], *, stdout: IO[bytes]) -> subprocess.Popen[bytes]:
            """Start ``command`` (an argument array, never a shell string) inside the job.

            The process is created suspended, assigned, then resumed, so it cannot run a single
            instruction, and therefore cannot spawn a descendant, before it is contained.
            """
            process = subprocess.Popen(
                list(command),
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=subprocess.STDOUT,
                shell=False,
                creationflags=_CREATE_SUSPENDED | _CREATE_NO_WINDOW,
            )
            try:
                self._assign(process.pid)
                _resume_new_process(process.pid)
            except BaseException:
                with suppress(OSError):
                    process.kill()
                process.wait()
                raise
            return process

        def process_ids(self) -> list[int]:
            """Process ids currently in the job (the orphan check asserts this is empty)."""
            handle = self._require_handle()
            capacity = _INITIAL_PROCESS_ID_CAPACITY
            while True:
                buffer = _id_list_type(capacity)()
                ok = _kernel32.QueryInformationJobObject(
                    handle,
                    _JOB_OBJECT_BASIC_PROCESS_ID_LIST,
                    ctypes.byref(buffer),
                    ctypes.sizeof(buffer),
                    None,
                )
                if ok:
                    count = buffer.NumberOfProcessIdsInList
                    return [int(pid) for pid in buffer.ProcessIdList[:count]]
                if ctypes.get_last_error() != _ERROR_MORE_DATA:
                    raise _win_error("QueryInformationJobObject(process ids)")
                capacity = max(capacity * 2, buffer.NumberOfAssignedProcesses + 16)

        def request_close(self) -> int:
            """Best-effort ``WM_CLOSE`` to every top-level window owned by a process in the job."""
            members = set(self.process_ids())
            if not members:
                return 0
            posted = 0

            def visit(hwnd: int, _: int) -> bool:
                nonlocal posted
                owner = wintypes.DWORD()
                _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
                if owner.value in members and _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0):
                    posted += 1
                return True

            callback = _WndEnumProc(visit)  # keep a reference alive for the duration of the call
            _user32.EnumWindows(callback, 0)
            return posted

        def terminate(self, exit_code: int = 1) -> None:
            """Kill every process in the job (and any it may still create)."""
            if not _kernel32.TerminateJobObject(self._require_handle(), exit_code):
                raise _win_error("TerminateJobObject")

        def wait_until_empty(self, timeout: float) -> bool:
            deadline = time.monotonic() + timeout
            while True:
                if not self.process_ids():
                    return True
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.01)

        def stats(self) -> JobStats:
            handle = self._require_handle()
            accounting = _BasicAccounting()
            if not _kernel32.QueryInformationJobObject(
                handle,
                _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION,
                ctypes.byref(accounting),
                ctypes.sizeof(accounting),
                None,
            ):
                raise _win_error("QueryInformationJobObject(accounting)")
            limits = _ExtendedLimit()
            if not _kernel32.QueryInformationJobObject(
                handle,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(limits),
                ctypes.sizeof(limits),
                None,
            ):
                raise _win_error("QueryInformationJobObject(limits)")
            return JobStats(
                total_processes=accounting.TotalProcesses,
                active_processes=accounting.ActiveProcesses,
                peak_job_memory_bytes=limits.PeakJobMemoryUsed,
                peak_process_memory_bytes=limits.PeakProcessMemoryUsed,
                user_time_s=accounting.TotalUserTime / 1e7,
                kernel_time_s=accounting.TotalKernelTime / 1e7,
            )

        def stop(
            self, process: subprocess.Popen[bytes], *, grace_s: float, cleanup_s: float
        ) -> None:
            """Stop the whole tree, mirroring the POSIX TERM, wait, KILL, verify sequence.

            If the main process is still running and some process in the job owns a window, the
            windows are asked to close and the process is given ``grace_s``. With no window there is
            nobody to ask, so waiting would only delay the kill; descendants that outlive an
            already-exited leader are terminated promptly. Raises ``subprocess.TimeoutExpired`` if
            the job did not empty (the orphan check).
            """
            if process.poll() is None and self.request_close():
                with suppress(subprocess.TimeoutExpired):
                    process.wait(timeout=grace_s)
            self.terminate()
            process.wait(timeout=cleanup_s)
            if not self.wait_until_empty(cleanup_s):
                raise subprocess.TimeoutExpired(
                    process.args, cleanup_s, stderr="Owned job did not empty after termination"
                )

    def run_in_job(
        command: Sequence[str],
        *,
        timeout: float,
        stdout: IO[bytes],
        grace_s: float = 2.0,
        cleanup_s: float = 2.0,
        observer: Callable[[JobStats], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> int:
        """Run ``command`` to completion inside a fresh job and return its exit code.

        Raises ``subprocess.TimeoutExpired`` after the whole tree has been stopped when the main
        process outlives ``timeout``. Whatever the outcome, the tree is stopped and checked empty
        before this returns, so no evidence is inspected while a descendant could still write it.
        """
        with WindowsJob() as job:
            process = job.spawn(command, stdout=stdout)
            try:
                if cancel_check is None:
                    return process.wait(timeout=timeout)
                from scenelab.contracts.errors import ErrorCode, SceneLabError

                deadline = time.monotonic() + timeout
                while process.poll() is None:
                    if cancel_check():
                        raise SceneLabError(
                            "process cancellation requested", code=ErrorCode.CANCELLED
                        )
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    with suppress(subprocess.TimeoutExpired):
                        process.wait(timeout=min(0.1, remaining))
                return process.wait(timeout=0)
            finally:
                try:
                    job.stop(process, grace_s=grace_s, cleanup_s=cleanup_s)
                finally:
                    if observer is not None:
                        with suppress(OSError):
                            observer(job.stats())

    def containment_probe() -> tuple[bool, str]:
        """Prove, in this environment, that a job can contain and kill a real child process.

        Nested jobs are required when the supervisor itself already runs inside a job (a terminal,
        a service host, a CI agent), so a platform check alone cannot establish containment.
        """
        try:
            with WindowsJob() as job, open(os.devnull, "wb") as sink:
                process = job.spawn(
                    [sys.executable, "-c", "import time; time.sleep(60)"], stdout=sink
                )
                try:
                    members = job.process_ids()
                    if process.pid not in members:
                        return False, f"child {process.pid} is not in the job (members: {members})"
                finally:
                    job.stop(process, grace_s=0.0, cleanup_s=PROBE_TIMEOUT_SECONDS / 4)
            return True, "a probe child was contained in a job, terminated, and the job emptied"
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            return False, f"Job Object containment probe failed: {exc}"

else:

    class WindowsJob:  # pragma: no cover - never constructed off Windows
        def __init__(self) -> None:
            raise OSError("Windows Job Objects are only available on Windows")

    def run_in_job(
        command: Sequence[str],
        *,
        timeout: float,
        stdout: IO[bytes],
        grace_s: float = 2.0,
        cleanup_s: float = 2.0,
        observer: Callable[[JobStats], None] | None = None,
        cancel_check: Callable[[], bool] | None = None,
    ) -> int:
        raise OSError("Windows Job Objects are only available on Windows")

    def containment_probe() -> tuple[bool, str]:
        return False, "Windows Job Objects are only available on Windows"
