"""Observed GPU identity for the runtime lock (plan T00 W4-W5).

The editor can report its adapter name but not a usable NVIDIA driver version on Windows, so the
supervisor observes the driver on the host and the capture entry point records it. The raw
provider value is kept next to the normalised one so the lock never claims more precision than the
observation had.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from typing import Literal

from scenelab.contracts.common import ContractModel, SchemaVersion

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NVIDIA_SMI_CANDIDATES = (
    "nvidia-smi",
    r"C:\Windows\System32\nvidia-smi.exe",
    r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
)


class GpuObservation(ContractModel):
    """One host observation of the worker GPU and driver, with its provenance."""

    schema_version: SchemaVersion = "1.0"
    source: Literal["nvidia-smi", "wmi", "unavailable"]
    gpu_name: str | None = None
    driver_version: str
    raw_driver_version: str | None = None


def normalise_nvidia_driver(raw: str) -> str:
    """Normalise a four-part Windows driver version to NVIDIA's public form.

    ``31.0.15.4630`` (WMI) and ``546.30`` (nvidia-smi) are the same driver; the last five digits
    of the four-part form are ``54630``. nvidia-smi already reports the public form, which on Linux
    has a third part (``580.95.05``), so a two- or three-part version is kept as reported.
    """
    value = raw.strip()
    if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", value):
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 5:
        tail = digits[-5:]
        return f"{int(tail[:-2])}.{tail[-2:]}"
    return value


def _run(command: list[str], timeout_s: float) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            shell=False,
            creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _from_nvidia_smi(timeout_s: float) -> GpuObservation | None:
    executable = next((path for path in _NVIDIA_SMI_CANDIDATES if shutil.which(path)), None)
    if executable is None:
        return None
    result = _run(
        [executable, "--query-gpu=name,driver_version", "--format=csv,noheader"], timeout_s
    )
    if result is None or result.returncode != 0 or not result.stdout.strip():
        return None
    first = result.stdout.strip().splitlines()[0]
    parts = [part.strip() for part in first.split(",")]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None
    return GpuObservation(
        source="nvidia-smi",
        gpu_name=parts[0],
        driver_version=normalise_nvidia_driver(parts[1]),
        raw_driver_version=parts[1],
    )


def _from_wmi(timeout_s: float) -> GpuObservation | None:
    if sys.platform != "win32":
        return None
    script = (
        "$g = Get-CimInstance Win32_VideoController | "
        "Where-Object { $_.Name -match 'NVIDIA' } | Select-Object -First 1; "
        "if ($g) { $g | Select-Object Name,DriverVersion | ConvertTo-Json -Compress }"
    )
    result = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], timeout_s)
    if result is None or result.returncode != 0 or not result.stdout.strip():
        return None
    try:
        payload = json.loads(result.stdout.strip())
    except json.JSONDecodeError:
        return None
    name = str(payload.get("Name", "")).strip()
    driver = str(payload.get("DriverVersion", "")).strip()
    if not name or not driver:
        return None
    return GpuObservation(
        source="wmi",
        gpu_name=name,
        driver_version=normalise_nvidia_driver(driver),
        raw_driver_version=driver,
    )


def observe_gpu(*, timeout_s: float = 20.0) -> GpuObservation:
    """Observe the installed NVIDIA adapter, preferring nvidia-smi over WMI.

    Returns ``source="unavailable"`` instead of raising so the caller can fail closed with a typed
    message; no lock may be generated from an unavailable observation.
    """
    observation = _from_nvidia_smi(timeout_s) or _from_wmi(timeout_s)
    if observation is not None:
        return observation
    return GpuObservation(source="unavailable", gpu_name=None, driver_version="unavailable")
