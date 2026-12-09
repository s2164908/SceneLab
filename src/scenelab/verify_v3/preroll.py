"""Pre-roll impacts (DEC-78): contacts that begin before t = 0 with a relative normal speed.

The logger folds everything that touches before t = 0 into one ``at_start`` row, so a bounce or a
landing inside the pre-roll leaves no event there.  The evidence layer writes
``preroll_contacts.jsonl`` (a header, then one ``preroll_begin`` row per pair per step up to and
including t = 0) and the metric ``preroll_impacts``, the count of rows above 0.05 m/s.  This module
recomputes the verdict from the rows.

A row above the limit is exempt only when (a) it is a support contact of the body's own (feet or
wheels on ground, an object on the support it starts on), (b) it is not one of the capability's
measured pairs, which come from the fixed table below and never from anything a scene declares, and
(c) the body is at or below the limit at every telemetry sample in [-0.10, 0) s.  Exempt contacts
are reported in the metrics, not hidden.  The raw count must equal the metric.  A missing file
passes until REQUIRE_PREROLL_IMPACT_METRIC flips, which happens at RC0 with the Library-cache record.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.verify_v3.at_start import SUPPORT_ROLES
from scenelab.verify_v3.hazard_ids import hazard_actor_ids
from scenelab.verify_v3.telemetry import Telemetry

LIMIT_M_S = 0.05
QUIET_WINDOW_S = 0.10
FILE = "preroll_contacts.jsonl"
SPEED_KEYS = ("relative_normal_speed_mps", "relative_normal_speed")

# Actor-id prefixes of the two sides of each capability's measured contact pairs.
MEASURED_PAIRS: Mapping[int, tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]] = {
    1: ((("pvc_ball",), ("",)),),
    2: ((("pick_box",), ("jackal_arm", "jackal")),),
    3: ((("humanoid",), ("hazard", "hurdle", "obstruction", "water")),),
    4: ((("pick_box",), ("humanoid",)),),
    5: ((("humanoid",), ("hazard", "hurdle", "obstruction", "water")),),
    6: ((("humanoid",), ("hazard", "hurdle", "obstruction", "water")),),
    7: ((("jackal",), ("water", "hazard")),),
    8: ((("car",), ("pedestrian", "obstruction", "hazard")),),
    9: ((("car",), ("pedestrian", "obstruction", "hazard")),),
}


@dataclass(frozen=True)
class PrerollFindings:
    """``present`` is whether the file exists; ``raw_count`` the rows above the limit."""

    present: bool
    raw_count: int
    impacts: tuple[str, ...]
    exempt: tuple[str, ...]
    exempt_peak_m_s: float
    problems: tuple[str, ...] = ()

    @property
    def metrics(self) -> dict[str, float]:
        return {
            "preroll_impacts_exempt": float(len(self.exempt)),
            "preroll_impacts_exempt_peak_m_s": self.exempt_peak_m_s,
            "preroll_impacts_unexempt": float(len(self.impacts)),
        }


def _is_measured(capability: int, actor_a: str, actor_b: str) -> bool:
    for left, right in MEASURED_PAIRS.get(capability, ()):
        for one, other in ((actor_a, actor_b), (actor_b, actor_a)):
            if one.startswith(left) and other.startswith(right) and one != other:
                return True
    return False


def _speed(row: Mapping[str, Any]) -> float | None:
    for key in SPEED_KEYS:
        value = row.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return abs(float(value)) if math.isfinite(value) else None
    return None


def preroll_findings(
    evidence_dir: Path,
    telemetry: Telemetry | None,
    *,
    capability: int,
    build_manifest: Mapping[str, Any] | None,
    scene: Mapping[str, Any] | None = None,
) -> PrerollFindings:
    path = evidence_dir / FILE
    if not path.is_file():
        return PrerollFindings(False, 0, (), (), 0.0)
    rows: list[Mapping[str, Any]] = []
    problems: list[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = loads_strict(line)
        except ValueError:
            problems.append(f"{FILE}:{number}: not JSON")
            continue
        if isinstance(row, dict) and row.get("type") != "header":
            rows.append(row)
    roles = {
        str(body.get("id")): str(body.get("role"))
        for body in (build_manifest or {}).get("bodies") or ()
        if isinstance(body, Mapping)
    }
    hazards = hazard_actor_ids(scene, build_manifest)
    window: dict[tuple[str, str], list[float]] = {}
    for sample in telemetry.samples if telemetry is not None else ():
        if -QUIET_WINDOW_S - 1e-9 <= sample.t < -1e-9:
            window.setdefault((sample.actor_id, sample.part_id), []).append(
                math.sqrt(sum(c * c for c in sample.velocity))
            )

    def supportive(actor: str) -> bool:
        return actor == "ground" or roles.get(actor) in SUPPORT_ROLES

    impacts: list[str] = []
    exempt: list[str] = []
    peak_exempt = 0.0
    raw = 0
    for row in rows:
        speed = _speed(row)
        actor_a, part_a = str(row.get("actor_a")), str(row.get("part_a"))
        actor_b, part_b = str(row.get("actor_b")), str(row.get("part_b"))
        if speed is None:
            problems.append(f"{FILE}: a row for {actor_a}/{actor_b} has no speed")
            impacts.append(f"{actor_a}.{part_a}|{actor_b}.{part_b}@missing")
            continue
        if speed <= LIMIT_M_S:
            continue
        raw += 1
        label = f"{actor_a}.{part_a}|{actor_b}.{part_b}@{speed:.3f}"
        sides = (actor_a, actor_b)
        own_support = sum(supportive(actor) for actor in sides) == 1 and not any(
            actor in hazards for actor in sides
        )
        moving = [
            body for body in ((actor_a, part_a), (actor_b, part_b)) if not supportive(body[0])
        ]
        quiet = all(window.get(body) and max(window[body]) <= LIMIT_M_S for body in moving)
        if own_support and not _is_measured(capability, actor_a, actor_b) and quiet:
            exempt.append(label)
            peak_exempt = max(peak_exempt, speed)
        else:
            impacts.append(label)
    return PrerollFindings(
        True,
        raw,
        tuple(sorted(impacts)),
        tuple(sorted(exempt)),
        peak_exempt,
        tuple(problems),
    )


def preroll_passes(findings: PrerollFindings, metric: float | None, *, required: bool) -> bool:
    """The predicate: file present, no remaining row, and the raw count equals the metric."""
    if not findings.present or metric is None:
        return not required
    return (
        not findings.impacts
        and not findings.problems
        and int(metric) == findings.raw_count
        and metric == int(metric)
    )


__all__ = ["MEASURED_PAIRS", "PrerollFindings", "preroll_findings", "preroll_passes"]
