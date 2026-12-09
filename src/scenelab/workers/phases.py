"""Named, non-overlapping phases of one worker job (TP1, plan S3-B03).

A job's wall time is only explained if every second belongs to a named phase. ``PhaseRecorder`` is the
opt-in hook the Unity executor calls around each step it takes outside the editor and around each
editor launch. It reads two clocks: the monotonic clock for durations and the UTC wall clock for the
start of each phase, so a phase can be lined up with the timestamps ``-timestamps`` puts on the
editor's log lines. Production runs leave the hook unset and pay nothing.

Phases whose name starts with ``probe:`` are the probe's own measurements (directory sizes). They are
recorded like any other phase, so the wall they add is explained too, and the report subtracts them to
give the wall a production job would have had.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROBE_PREFIX = "probe:"


@dataclass(frozen=True)
class Phase:
    name: str
    started_at: datetime  # UTC wall clock at entry
    seconds: float  # monotonic duration
    offset_s: float  # monotonic start, seconds after the recorder was created

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "started_at": self.started_at.isoformat(timespec="microseconds"),
            "offset_s": round(self.offset_s, 4),
            "seconds": round(self.seconds, 4),
        }


@dataclass
class PhaseRecorder:
    """Collects phases in the order they ran; a phase is closed even when its body raises."""

    phases: list[Phase] = field(default_factory=list)
    notes: dict[str, Any] = field(default_factory=dict)
    _origin: float = field(default_factory=time.monotonic, repr=False)

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        started_at = datetime.now(UTC)
        begin = time.monotonic()
        try:
            yield
        finally:
            end = time.monotonic()
            self.phases.append(
                Phase(
                    name=name,
                    started_at=started_at,
                    seconds=end - begin,
                    offset_s=begin - self._origin,
                )
            )

    def seconds_of(self, name: str) -> float:
        return sum(phase.seconds for phase in self.phases if phase.name == name)

    def total_seconds(self) -> float:
        return sum(phase.seconds for phase in self.phases)

    def probe_seconds(self) -> float:
        return sum(p.seconds for p in self.phases if p.name.startswith(PROBE_PREFIX))


def phase_of(recorder: PhaseRecorder | None, name: str) -> AbstractContextManager[None]:
    """``recorder.phase(name)``, or a no-op when no recorder is attached."""
    return nullcontext() if recorder is None else recorder.phase(name)


def tree_size(path: Path) -> tuple[int, int]:
    """``(bytes, files)`` under ``path``: regular files only, links not followed, unreadable skipped."""
    total = 0
    files = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                            files += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return total, files
