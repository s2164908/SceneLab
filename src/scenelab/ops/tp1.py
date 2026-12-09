"""TP1 timing probe: assemble one job's ``timing.json`` and the batch summary (plan S3-B03).

TP1 asks what the Linux worker's seconds per job are made of. The reference is about 116 worker-seconds
per real job (the DEC-9 re-run's 36 jobs averaged 117.0). The acceptance is that named phases explain at
least 90% of the job's wall time. A job here is what a pilot run's job is: ``UnityExecutor.execute`` on
the pipe reference scene, from the template hash to the removal of the workspace, with ``-timestamps`` on
every launch and a ``PhaseRecorder`` around every step.

Two readings of "explained" are reported, because the first is easy to satisfy:

* ``coarse``: the share of job wall that falls inside a recorded phase, where an editor launch is one
  phase. It checks that the instrumentation leaves no gap between phases.
* ``fine``: the same, but each editor launch is replaced by the segments its own timestamped log gives,
  and time the log cannot place counts as unexplained. It says what the editor's seconds are made of.
"""

from __future__ import annotations

import re
import statistics
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.workers.phases import PROBE_PREFIX, PhaseRecorder

REFERENCE_WORKER_SECONDS = 116.0  # 00 section 1, row 9: the real Linux D/F jobs (154 jobs)
DEC9_SAMPLE_WORKER_SECONDS = 117.0  # dec9_rerun_review.md: 36 jobs of the S3-B41 re-run
ACCEPTANCE_SHARE = 0.90

_GPU_QUERY = (
    "temperature.gpu,clocks.sm,clocks.max.sm,power.draw,utilization.gpu,memory.used,pstate,"
    "clocks_throttle_reasons.active"
)


def gpu_state() -> dict[str, str] | None:
    """One ``nvidia-smi`` sample (before a job, outside its wall), or ``None`` if unavailable."""
    try:
        done = subprocess.run(
            ["nvidia-smi", f"--query-gpu={_GPU_QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    values = [value.strip() for value in done.stdout.strip().split(",")]
    names = [name.strip() for name in _GPU_QUERY.split(",")]
    return dict(zip(names, values, strict=False))


def loadavg() -> list[float] | None:
    try:
        return [float(part) for part in Path("/proc/loadavg").read_text().split()[:3]]
    except (OSError, ValueError):
        return None


# --- log segmentation ---------------------------------------------------------------------------

# The editor log of each launch, by stage (``unity_cli.run_build_tests`` names them).
STAGE_LOG = {"build": "editor.log", "editmode": "editmode.log", "playmode": "playmode.log"}

# ``-timestamps`` writes ``<UTC time>|<thread>|<message>``; a line without that prefix continues the
# message before it.
_LOG_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z)\|0x[0-9a-fA-F]+\|(.*)$")
_PACKAGE_RESOLVE = re.compile(r"\[Package Manager\] Done resolving packages in ([\d.]+) seconds")
_ASSET_REFRESH = re.compile(r"Asset Pipeline Refresh \(id=[0-9a-f]+\): Total: ([\d.]+) seconds")
_DOMAIN_RELOAD = re.compile(r"Domain Reload Profiling: (\d+)ms")
_COMPILE = re.compile(r"\[ScriptCompilation\] Requested script compilation|Starting: .*bee_backend")
_BOOT = re.compile(r"ImportWorker Server TCP listen port|Initialize engine version")
_SHUTDOWN = re.compile(
    r"\[Physics::Module\] Cleanup current backend|Input System module state changed to: ShutdownInProgress"
)
_RUN_START = "Running tests for ExecutionSettings"
_RUN_END = "Saving results to"

# Where intervals overlap, the more specific label wins (a domain reload inside an asset refresh is a
# reload, an import inside a test run is an import).
LABEL_PRIORITY = {
    "package_resolve": 5,
    "domain_reload": 5,
    "script_compile": 5,
    "asset_import": 4,
    "shutdown": 3,
    "test_run": 2,
    "startup": 1,
}
UNATTRIBUTED = "unattributed"


@dataclass(frozen=True)
class LogLine:
    at: datetime
    message: str


def parse_log(text: str) -> list[LogLine]:
    """The timestamped lines of an editor log (continuation lines carry no time and are dropped)."""
    lines: list[LogLine] = []
    for raw in text.splitlines():
        found = _LOG_LINE.match(raw)
        if found:
            lines.append(LogLine(parse_iso(found.group(1)), found.group(2)))
    return lines


def _intervals(
    lines: Sequence[LogLine], spawn: datetime, end: datetime
) -> list[tuple[datetime, datetime, str]]:
    """Named intervals of one launch, read from the editor's own markers.

    Durations the editor reports about itself (package resolve, asset refresh, domain reload) end at the
    line that reports them. Script compilation runs from its request (or its build backend's start)
    to the start of the next domain reload. A test run is from the runner's first line to its saving of
    results; startup is the spawn to the end of engine boot; shutdown is from the first teardown line to
    the process exit. A marker that never appears simply contributes no interval.
    """
    found: list[tuple[datetime, datetime, str]] = []
    reloads: list[tuple[datetime, datetime]] = []
    compiles: list[datetime] = []
    booted: datetime | None = None
    shutdown: datetime | None = None
    run_started: datetime | None = None
    for line in lines:
        at, message = line.at, line.message
        if (hit := _PACKAGE_RESOLVE.search(message)) is not None:
            found.append((at - timedelta(seconds=float(hit.group(1))), at, "package_resolve"))
        elif (hit := _ASSET_REFRESH.search(message)) is not None:
            found.append((at - timedelta(seconds=float(hit.group(1))), at, "asset_import"))
        elif (hit := _DOMAIN_RELOAD.search(message)) is not None:
            begun = at - timedelta(milliseconds=int(hit.group(1)))
            reloads.append((begun, at))
            found.append((begun, at, "domain_reload"))
        if _COMPILE.search(message):
            compiles.append(at)
        if booted is None and _BOOT.search(message):
            booted = at
        if shutdown is None and _SHUTDOWN.search(message):
            shutdown = at
        if run_started is None and _RUN_START in message:
            run_started = at
        elif run_started is not None and message.startswith(_RUN_END):
            found.append((run_started, at, "test_run"))
            run_started = None
    for requested in compiles:
        later = [begun for begun, _ in reloads if begun > requested]
        if later:
            found.append((requested, min(later), "script_compile"))
    if booted is not None:
        found.append((spawn, booted, "startup"))
    if shutdown is not None:
        found.append((shutdown, end, "shutdown"))
    clipped = [(max(a, spawn), min(b, end), label) for a, b, label in found]
    return [(a, b, label) for a, b, label in clipped if b > a]


def launch_segments(
    log_text: str, spawn: datetime, seconds: float, *, top_gaps: int = 5
) -> dict[str, Any]:
    """Split one launch's wall time into named segments by its timestamped log.

    ``spawn`` is the wall-clock moment just before the editor was started. Every instant of the launch
    gets the highest-priority interval covering it; an instant no interval covers is ``unattributed``.
    ``explained_share`` is the share of the launch that is not.
    """
    end = spawn + timedelta(seconds=seconds)
    lines = parse_log(log_text)
    intervals = _intervals(lines, spawn, end)
    cuts = sorted({spawn, end, *[edge for a, b, _ in intervals for edge in (a, b)]})
    totals: dict[str, float] = {}
    gaps: list[dict[str, Any]] = []
    for left, right in pairwise(cuts):
        covering = [label for a, b, label in intervals if a <= left and b >= right]
        label = max(covering, key=LABEL_PRIORITY.__getitem__) if covering else UNATTRIBUTED
        length = (right - left).total_seconds()
        totals[label] = totals.get(label, 0.0) + length
        if label == UNATTRIBUTED:
            before = [line.message for line in lines if line.at <= left]
            gaps.append(
                {
                    "offset_s": _round((left - spawn).total_seconds()),
                    "seconds": _round(length),
                    "after": (before[-1][:120] if before else None),
                }
            )
    unattributed = totals.get(UNATTRIBUTED, 0.0)
    gaps.sort(key=lambda gap: -float(gap["seconds"]))
    return {
        "seconds": _round(seconds),
        "log_lines": len(lines),
        "segments": {
            label: _round(value) for label, value in sorted(totals.items(), key=lambda kv: -kv[1])
        },
        "unattributed_seconds": _round(unattributed),
        "explained_share": _round(1.0 - unattributed / seconds) if seconds > 0 else 0.0,
        "largest_unattributed_gaps": gaps[:top_gaps],
    }


def fine_explained(
    recorder: PhaseRecorder, wall_s: float, launch_details: Sequence[dict[str, Any]]
) -> dict[str, float]:
    """The share of the production wall that a named phase or a labelled log segment explains.

    Each editor launch counts only for the part of it its log places; the time inside a launch that no
    marker covers, and any time outside every phase, is unexplained.
    """
    production_wall = wall_s - recorder.probe_seconds()
    unexplained = wall_s - recorder.total_seconds()  # outside every phase
    for detail in launch_details:
        unexplained += float(detail["unattributed_seconds"])
    unexplained = max(unexplained, 0.0)
    return {
        "unexplained_seconds": _round(unexplained),
        "production_wall_seconds": _round(production_wall),
        "share": _round(1.0 - unexplained / production_wall) if production_wall > 0 else 0.0,
    }


def _round(value: float) -> float:
    return round(value, 4)


def summarise(values: Sequence[float]) -> dict[str, float | None]:
    if not values:
        return {"n": 0, "mean": None, "sd": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": _round(statistics.fmean(values)),
        "sd": _round(statistics.stdev(values)) if len(values) > 1 else 0.0,
        "min": _round(min(values)),
        "max": _round(max(values)),
    }


def coarse_explained(recorder: PhaseRecorder, wall_s: float) -> dict[str, float]:
    """Share of the job wall that falls inside a recorded phase (phases never overlap)."""
    inside = recorder.total_seconds()
    production_wall = wall_s - recorder.probe_seconds()
    production_inside = inside - recorder.probe_seconds()
    return {
        "phase_seconds": _round(inside),
        "unphased_seconds": _round(wall_s - inside),
        "share": _round(inside / wall_s) if wall_s > 0 else 0.0,
        "production_wall_seconds": _round(production_wall),
        "production_share": _round(production_inside / production_wall)
        if production_wall > 0
        else 0.0,
    }


def phase_table(recorder: PhaseRecorder) -> list[dict[str, object]]:
    return [phase.as_dict() for phase in recorder.phases]


def seconds_by_name(recorder: PhaseRecorder) -> dict[str, float]:
    totals: dict[str, float] = {}
    for phase in recorder.phases:
        totals[phase.name] = totals.get(phase.name, 0.0) + phase.seconds
    return {name: _round(value) for name, value in totals.items()}


def is_probe_phase(name: str) -> bool:
    return name.startswith(PROBE_PREFIX)


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(re.sub(r"Z$", "+00:00", value))


def _stat_of(measured: Sequence[dict[str, Any]], path: Sequence[str]) -> dict[str, float | None]:
    values: list[float] = []
    for result in measured:
        node: Any = result
        for key in path:
            node = node.get(key) if isinstance(node, dict) else None
        if isinstance(node, (int, float)):
            values.append(float(node))
    return summarise(values)


def batch_summary(
    results: Sequence[dict[str, Any]], *, batch_started: datetime, lock_waited_s: float
) -> dict[str, Any]:
    """The batch's numbers: statistics over the measured, successful jobs, and the verdict.

    The acceptance of S3-B03 is that named phases explain at least 90% of job wall. It is met only when
    both readings hold for every measured job: ``coarse`` (no gap between recorded phases) and ``fine``
    (the editor launches split by their own timestamped logs, unplaced time counted as unexplained).
    """
    measured = [r for r in results if r["role"] == "measured" and r["ok"]]
    walls = [float(r["wall_seconds"]) for r in measured]
    production_walls = [float(r["explained_coarse"]["production_wall_seconds"]) for r in measured]
    names = sorted({name for r in measured for name in r["phase_seconds"]})
    per_phase = {
        name: summarise([float(r["phase_seconds"].get(name, 0.0)) for r in measured])
        for name in names
    }
    coarse = [float(r["explained_coarse"]["production_share"]) for r in measured]
    fine = [
        float(r["explained_fine"]["share"]) for r in measured if r.get("explained_fine") is not None
    ]
    stages = sorted({stage for r in measured for stage in r.get("launch_details", {})})
    per_label: dict[str, dict[str, dict[str, float | None]]] = {}
    for stage in stages:
        labels = sorted(
            {
                label
                for r in measured
                for label in r.get("launch_details", {}).get(stage, {}).get("segments", {})
            }
        )
        per_label[stage] = {
            label: summarise(
                [
                    float(r["launch_details"][stage]["segments"].get(label, 0.0))
                    for r in measured
                    if stage in r.get("launch_details", {})
                ]
            )
            for label in labels
        }
    mean_wall = statistics.fmean(production_walls) if production_walls else None
    coarse_met = bool(coarse) and min(coarse) >= ACCEPTANCE_SHARE
    fine_met = bool(fine) and len(fine) == len(measured) and min(fine) >= ACCEPTANCE_SHARE
    return {
        "schema_version": "1.0",
        "kind": "tp1_batch_summary",
        "batch_started_at": batch_started.isoformat(timespec="seconds"),
        "lock_waited_s": round(lock_waited_s, 1),
        "jobs": {
            "measured_ok": len(measured),
            "failed": len([r for r in results if r["role"] == "measured" and not r["ok"]]),
            "warmup": len([r for r in results if r["role"] == "warmup"]),
        },
        "wall_seconds": summarise(walls),
        "production_wall_seconds": summarise(production_walls),
        "phase_seconds": per_phase,
        "launch_segment_seconds": per_label,
        "bytes_per_job": {
            "evidence_out": _stat_of(measured, ("bytes", "evidence_out", "bytes")),
            "store_added": _stat_of(measured, ("bytes", "store_added", "bytes")),
            "workspace_before_cleanup": _stat_of(
                measured, ("bytes", "workspace_bytes_before_cleanup", "bytes")
            ),
            "workspace_library": _stat_of(measured, ("bytes", "workspace_library_bytes", "bytes")),
        },
        "reference": {
            "worker_seconds_per_real_job": REFERENCE_WORKER_SECONDS,
            "dec9_rerun_sample": DEC9_SAMPLE_WORKER_SECONDS,
            "production_wall_over_reference": None
            if mean_wall is None
            else _round(mean_wall / REFERENCE_WORKER_SECONDS),
        },
        "acceptance": {
            "threshold": ACCEPTANCE_SHARE,
            "coarse_share_min": None if not coarse else _round(min(coarse)),
            "coarse_share_mean": None if not coarse else _round(statistics.fmean(coarse)),
            "coarse_met": coarse_met,
            "fine_share_min": None if not fine else _round(min(fine)),
            "fine_share_mean": None if not fine else _round(statistics.fmean(fine)),
            "fine_met": fine_met,
            "met": coarse_met and fine_met,
        },
    }
