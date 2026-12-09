"""Best-effort peak memory sampling for the S0 timing baseline (plan T00 W6).

The editor and its helpers run inside the Windows Job Object; this module samples their combined
working set and the GPU's used VRAM while a stage runs. Sampling is diagnostic only: no gate
depends on it, and an unavailable sample is recorded as such rather than estimated.
"""

from __future__ import annotations

import contextlib
import ctypes
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_TH32CS_SNAPPROCESS = 0x00000002
_MAX_PATH = 260
_PROCESS_QUERY_INFORMATION = 0x0400
_PROCESS_VM_READ = 0x0010
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


@dataclass
class ResourcePeaks:
    peak_rss_bytes: int | None = None
    peak_vram_bytes: int | None = None
    vram_source: str = "unavailable"

    def as_dict(self) -> dict[str, object]:
        return {
            "peak_rss_bytes": self.peak_rss_bytes,
            "peak_vram_bytes": self.peak_vram_bytes,
            "vram_source": self.vram_source,
        }


class _ProcessEntry32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_ulong),
        ("cntUsage", ctypes.c_ulong),
        ("th32ProcessID", ctypes.c_ulong),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", ctypes.c_ulong),
        ("cntThreads", ctypes.c_ulong),
        ("th32ParentProcessID", ctypes.c_ulong),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_ulong),
        ("szExeFile", ctypes.c_wchar * _MAX_PATH),
    ]


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


if sys.platform == "win32":
    # ``ctypes.WinDLL`` exists only on Windows, so the Win32 sampling sits behind a platform guard
    # that mypy understands (the linux/darwin type-check views skip it); other platforms get inert
    # stubs and ``PeakSampler.start`` never starts a thread there.

    def _iter_process_ids() -> list[int]:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snapshot = kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snapshot == -1:
            return []
        entry = _ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(_ProcessEntry32W)
        process_ids: list[int] = []
        try:
            if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                return []
            while True:
                process_ids.append(int(entry.th32ProcessID))
                if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                    break
        finally:
            kernel32.CloseHandle(snapshot)
        return process_ids

    def _open_process(process_id: int, access: int) -> int | None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(access, False, process_id)
        return int(handle) if handle else None

    def _process_image_path(process_id: int) -> str | None:
        handle = _open_process(process_id, _PROCESS_QUERY_LIMITED_INFORMATION)
        if handle is None:
            return None
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            buffer = ctypes.create_unicode_buffer(_MAX_PATH * 4)
            size = ctypes.c_ulong(len(buffer))
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return None
            return buffer.value
        finally:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)

    def _working_set_bytes(process_id: int) -> int | None:
        handle = _open_process(process_id, _PROCESS_QUERY_INFORMATION | _PROCESS_VM_READ)
        if handle is None:
            return None
        try:
            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(_ProcessMemoryCounters)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return None
            return int(counters.WorkingSetSize)
        finally:
            ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)

else:

    def _iter_process_ids() -> list[int]:
        return []

    def _process_image_path(process_id: int) -> str | None:
        return None

    def _working_set_bytes(process_id: int) -> int | None:
        return None


def sample_vram_used_bytes() -> int | None:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            shell=False,
            creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    first = result.stdout.strip().splitlines()[0].strip()
    if not first.isdigit():
        return None
    return int(first) * 1024 * 1024


@dataclass
class PeakSampler:
    """Sample combined working set for processes under ``root`` plus used VRAM."""

    root: Path
    interval_s: float = 0.5
    peaks: ResourcePeaks = field(default_factory=ResourcePeaks)
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _thread: threading.Thread | None = field(default=None, repr=False)

    def _sample_once(self) -> None:
        root = str(self.root).lower()
        total = 0
        found = False
        for process_id in _iter_process_ids():
            image = _process_image_path(process_id)
            if image is None or not image.lower().startswith(root):
                continue
            working_set = _working_set_bytes(process_id)
            if working_set is None:
                continue
            found = True
            total += working_set
        if found:
            previous = self.peaks.peak_rss_bytes or 0
            self.peaks.peak_rss_bytes = max(previous, total)
        vram = sample_vram_used_bytes()
        if vram is not None:
            self.peaks.peak_vram_bytes = max(self.peaks.peak_vram_bytes or 0, vram)
            self.peaks.vram_source = "nvidia-smi"

    def _loop(self) -> None:
        while not self._stop.is_set():
            with contextlib.suppress(Exception):  # sampling must never break a smoke run
                self._sample_once()
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        if sys.platform != "win32":
            return
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> ResourcePeaks:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        return self.peaks
