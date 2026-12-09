"""Episode traces the v2 verifier reads (05 §12.1): ``objects.jsonl``, ``navtrace.jsonl`` and the
light poses of telemetry v2.

The builder (E2, S3-B27) writes them; the field names here are E1's proposal for that contract and
follow the SceneSpec v2 conventions (metres, Unity frame, yaw about +y, t = 0 at the end of the 2 s
pre-roll).  Every 0.5 s ``objects.jsonl`` holds one line per object with its world OBB and
``navtrace.jsonl`` one line per robot; light poses come every step.  The verifier recomputes every
obligation from these bytes; no model reads them.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Final

from pydantic import Field

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictInt, loads_strict
from scenelab.contracts.v2.common import Angle, Vec3
from scenelab.contracts.v2.geometry import Obb2

TraceTime = Annotated[FiniteFloat, Field(ge=-2.0, le=32.0)]
TRACE_PERIOD_S: Final = 0.5


class ObjectSample(ContractModel):
    """One ``objects.jsonl`` line: an object's world OBB at time ``t`` (yaw-only, centre and half
    extents in metres).  Motif members appear with their ``<motif_id>/<k>`` ids."""

    t: TraceTime
    id: Annotated[str, Field(min_length=1, max_length=64)]
    center: Vec3
    half_extents: Vec3
    yaw_deg: Angle

    def footprint(self) -> Obb2:
        return Obb2(
            self.center.x, self.center.z, self.half_extents.x, self.half_extents.z, self.yaw_deg
        )


class NavSample(ContractModel):
    """One ``navtrace.jsonl`` line: a robot's root position and heading at time ``t``, its speed,
    the navigation path status and the remaining path corners."""

    t: TraceTime
    robot_id: Annotated[str, Field(min_length=1, max_length=64)]
    position: Vec3
    yaw_deg: Angle
    speed_m_s: Annotated[FiniteFloat, Field(ge=0, le=20)]
    path_status: Annotated[str, Field(pattern=r"^(complete|partial|invalid|none)$")]
    corners: Annotated[list[Vec3], Field(max_length=256)] = Field(default_factory=list)


class LightSample(ContractModel):
    """A GoalSpec-fixed light's world pose at time ``t`` (``sun`` for the sun: its forward axis is
    the direction the light travels)."""

    t: TraceTime
    light_id: Annotated[str, Field(min_length=1, max_length=64)]
    position: Vec3
    yaw_deg: Angle
    pitch_deg: Angle
    roll_deg: Angle


class TraceHeader(ContractModel):
    """Identifies the episode a trace set belongs to."""

    spec_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    episode_seed: StrictInt
    simulated: bool  # true for traces from the kinematic test generator, never evidence


@dataclass(frozen=True)
class EpisodeTrace:
    header: TraceHeader
    objects: tuple[ObjectSample, ...] = ()
    nav: tuple[NavSample, ...] = ()
    lights: tuple[LightSample, ...] = ()
    _by_object: dict[str, list[ObjectSample]] = field(default_factory=dict, compare=False)

    def object_samples(self, oid: str) -> list[ObjectSample]:
        if not self._by_object:
            for s in self.objects:
                self._by_object.setdefault(s.id, []).append(s)
        return self._by_object.get(oid, [])

    def robot_path(self, robot_id: str) -> list[tuple[float, float]]:
        """The executed path in x-z, in time order (episode rows only, t >= 0)."""
        rows = sorted(
            (s for s in self.nav if s.robot_id == robot_id and s.t >= 0), key=lambda s: s.t
        )
        return [(s.position.x, s.position.z) for s in rows]

    def robot_at(self, robot_id: str, t: float = 0.0) -> NavSample | None:
        rows = [s for s in self.nav if s.robot_id == robot_id]
        return min(rows, key=lambda s: abs(s.t - t)) if rows else None

    def light_at(self, light_id: str, t: float = 0.0) -> LightSample | None:
        rows = [s for s in self.lights if s.light_id == light_id]
        return min(rows, key=lambda s: abs(s.t - t)) if rows else None


def _read_jsonl(path: Path, model: Any) -> Iterator[Any]:
    with path.open("rb") as fh:
        for n, line in enumerate(fh, start=1):
            if line.strip():
                try:
                    yield model.model_validate(loads_strict(line))
                except ValueError as exc:
                    raise ValueError(f"{path.name} line {n}: {exc}") from None


def load_trace(directory: Path) -> EpisodeTrace:
    """Read ``trace_header.json``, ``objects.jsonl``, ``navtrace.jsonl`` and ``lights.jsonl``."""
    header = TraceHeader.model_validate(
        loads_strict((directory / "trace_header.json").read_bytes())
    )
    return EpisodeTrace(
        header=header,
        objects=tuple(_read_jsonl(directory / "objects.jsonl", ObjectSample)),
        nav=tuple(_read_jsonl(directory / "navtrace.jsonl", NavSample)),
        lights=tuple(_read_jsonl(directory / "lights.jsonl", LightSample))
        if (directory / "lights.jsonl").is_file()
        else (),
    )


def write_trace(trace: EpisodeTrace, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)

    def dump(rows: Iterable[ContractModel]) -> bytes:
        return b"".join(r.canonical_json() + b"\n" for r in rows)

    (directory / "trace_header.json").write_bytes(trace.header.canonical_json() + b"\n")
    (directory / "objects.jsonl").write_bytes(dump(trace.objects))
    (directory / "navtrace.jsonl").write_bytes(dump(trace.nav))
    (directory / "lights.jsonl").write_bytes(dump(trace.lights))


def trace_json(trace: EpisodeTrace) -> dict[str, Any]:
    return {
        "header": trace.header.model_dump(mode="json"),
        "objects": [s.model_dump(mode="json") for s in trace.objects],
        "nav": [s.model_dump(mode="json") for s in trace.nav],
        "lights": [s.model_dump(mode="json") for s in trace.lights],
    }


__all__ = [
    "EpisodeTrace",
    "LightSample",
    "NavSample",
    "ObjectSample",
    "TraceHeader",
    "load_trace",
    "write_trace",
]
