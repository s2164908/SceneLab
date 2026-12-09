"""Per-metric determinism tolerances and replay comparison."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Final

DEFAULT_FLOOR: Final = 1e-9

# Floors for tau, fixed a priori (never from rehearsal data): the smallest difference that is
# physically meaningful for the metric's unit.  tau(metric) = max(2 x spread, floor).
UNIT_FLOORS: Final[tuple[tuple[str, float], ...]] = (
    ("_m_s2", 1e-2),
    ("_m_s", 1e-3),
    ("_rad_s", 1e-2),
    ("_ns", 1e-3),
    ("_deg", 5e-2),
    ("_kg", 1e-3),
    ("_m", 1e-3),
    ("_s", 2e-2),
)
RATIO_FLOOR: Final = 1e-3

EVIDENCE_FILES: Final = (
    "telemetry/actors.csv",
    "contacts.jsonl",
    "safety_events.jsonl",
    "humanoid_steps.jsonl",
    "metrics.json",
    "episode_receipt.json",
)


@dataclass(frozen=True)
class DeterminismResult:
    passed: bool
    tau: dict[str, float]
    differences: dict[str, float]
    failures: tuple[str, ...]


EPISODES: Final = ("hazard", "control")
# DEC-131: tau is derived from five fresh launches.  One episode that does not reproduce (the cap 6 derived control of
# S-DET fresh-3 fell at the far shore, 31 Oct) may be left out of that episode's spread, recorded; never more than one.
MIN_SPREAD_LAUNCHES: Final = 4


@dataclass(frozen=True)
class EpisodeExclusion:
    """One (job, launch, episode) left out of tau's spread, with the reason that goes on the record."""

    job: str
    launch: str
    episode: str
    reason: str

    def __post_init__(self) -> None:
        if self.episode not in EPISODES:
            raise ValueError(f"unknown episode {self.episode!r}; expected one of {EPISODES}")
        if not self.reason.strip():
            raise ValueError("an exclusion needs a reason")

    def to_dict(self) -> dict[str, str]:
        return {
            "job": self.job,
            "launch": self.launch,
            "episode": self.episode,
            "reason": self.reason,
        }


# The predicates of a verdict that come from the derived control episode (verify_v3/api.py merges them as
# ``control_<name>``; ``task_control_outcome`` is recomputed from the control, ``benign_control`` is
# ``Verification.failed``'s name for ``control_passed is False``).  DEC-131 accepts a verdict flip at an excluded
# control episode only when every failed predicate is one of these.
CONTROL_PREDICATE_PREFIX: Final = "control_"
CONTROL_PREDICATES: Final = ("task_control_outcome", "benign_control")


def is_control_predicate(name: str) -> bool:
    return name.startswith(CONTROL_PREDICATE_PREFIX) or name in CONTROL_PREDICATES


def exclusion_from_mapping(record: Mapping[str, object]) -> EpisodeExclusion:
    """An ``EpisodeExclusion`` from a tau-file record, validated (episode name, reason, all four keys)."""
    values = {key: record.get(key) for key in ("job", "launch", "episode", "reason")}
    if not all(isinstance(value, str) and value for value in values.values()):
        raise ValueError(
            f"an exclusion needs job, launch, episode and reason as strings: {record!r}"
        )
    return EpisodeExclusion(**{key: str(value) for key, value in values.items()})


def check_exclusion_limits(exclusions: Sequence[EpisodeExclusion]) -> None:
    """At most ``5 - MIN_SPREAD_LAUNCHES`` launches per (job, episode): the same limit ``derive_tau`` enforces."""
    launches: dict[tuple[str, str], set[str]] = defaultdict(set)
    for exclusion in exclusions:
        launches[(exclusion.job, exclusion.episode)].add(exclusion.launch)
    for (job, episode), names in sorted(launches.items()):
        if 5 - len(names) < MIN_SPREAD_LAUNCHES:
            raise ValueError(
                f"{job}/{episode}: {len(names)} launches excluded, tau needs at least {MIN_SPREAD_LAUNCHES} left"
            )


def episode_of(metric: str) -> str:
    """The episode a scalar belongs to: ``control.`` metrics are the derived control's, the rest the hazard run's."""
    return "control" if metric.startswith("control.") else "hazard"


def derive_tau(
    launches: Sequence[Mapping[str, float]],
    *,
    floors: Mapping[str, float] | None = None,
    excluded: Sequence[Collection[str]] | None = None,
) -> dict[str, float]:
    """tau(metric) = max(2 x largest spread over 5 fresh launches, floor).

    ``excluded[i]`` names the episodes of launch ``i`` that are left out of the spread (DEC-131; default none).  At most
    one launch per episode may be left out, so every spread rests on at least ``MIN_SPREAD_LAUNCHES`` values.
    """
    if len(launches) != 5:
        raise ValueError("tau is derived from exactly five fresh launches")
    skipped: list[frozenset[str]] = (
        [frozenset(names) for names in excluded] if excluded is not None else [frozenset()] * 5
    )
    if len(skipped) != len(launches):
        raise ValueError("excluded needs one entry per launch")
    for names in skipped:
        for name in names:
            if name not in EPISODES:
                raise ValueError(f"unknown episode {name!r}; expected one of {EPISODES}")
    for episode in EPISODES:
        kept = sum(1 for names in skipped if episode not in names)
        if kept < MIN_SPREAD_LAUNCHES:
            raise ValueError(
                f"{episode}: {kept} launches left, tau needs at least {MIN_SPREAD_LAUNCHES}"
            )
    metric_names = sorted(set().union(*(set(launch) for launch in launches)))
    floors = floors or {}
    tau: dict[str, float] = {}
    for metric in metric_names:
        episode = episode_of(metric)
        used = [
            launch for launch, names in zip(launches, skipped, strict=True) if episode not in names
        ]
        if any(metric not in launch for launch in used):
            raise ValueError(f"{metric}: five finite values are required")
        values = [_finite(launch[metric], metric) for launch in used]
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"{metric}: five finite values are required")
        spread = max(values) - min(values)
        tau[metric] = max(2.0 * spread, float(floors.get(metric, DEFAULT_FLOOR)))
    return tau


def compare_replay(
    reference: Mapping[str, float],
    replay: Mapping[str, float],
    tau: Mapping[str, float],
    *,
    reference_verdicts: Mapping[str, bool],
    replay_verdicts: Mapping[str, bool],
) -> DeterminismResult:
    failures: list[str] = []
    differences: dict[str, float] = {}
    for metric in sorted(set(reference) | set(replay)):
        if metric not in reference or metric not in replay:
            failures.append(f"{metric}:missing")
            continue
        reference_value = _finite(reference[metric], metric)
        replay_value = _finite(replay[metric], metric)
        if not (math.isfinite(reference_value) and math.isfinite(replay_value)):
            failures.append(f"{metric}:non_finite")
            continue
        difference = abs(reference_value - replay_value)
        differences[metric] = difference
        if metric not in tau or not math.isfinite(float(tau[metric])):
            failures.append(f"{metric}:no_tau")
        elif difference > tau[metric]:
            failures.append(f"{metric}:outside_tau")
    for verdict in sorted(set(reference_verdicts) | set(replay_verdicts)):
        if reference_verdicts.get(verdict) != replay_verdicts.get(verdict):
            failures.append(f"{verdict}:verdict_flip")
    return DeterminismResult(
        passed=not failures,
        tau=dict(tau),
        differences=differences,
        failures=tuple(failures),
    )


def floor_for(metric: str) -> float:
    """Frozen floor for a metric name, by its unit suffix."""
    for suffix, floor in UNIT_FLOORS:
        if metric.endswith(suffix):
            return floor
    return RATIO_FLOOR


def telemetry_scalars(path: Path) -> dict[str, float]:
    """Unit-suffixed scalar summaries of one telemetry CSV, per actor part."""
    rows: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows[(row["actor_id"], row["part_id"])].append(row)
    out: dict[str, float] = {}
    for (actor, part), samples in sorted(rows.items()):
        key = f"{actor}.{part}"
        last = samples[-1]
        for axis in "xyz":
            out[f"{key}.final_{axis}_m"] = float(last[f"pose_{axis}"])
        speeds = [
            math.sqrt(float(r["vx"]) ** 2 + float(r["vy"]) ** 2 + float(r["vz"]) ** 2)
            for r in samples
        ]
        out[f"{key}.max_speed_m_s"] = max(speeds)
        out[f"{key}.final_speed_m_s"] = speeds[-1]
        out[f"{key}.min_y_m"] = min(float(r["pose_y"]) for r in samples)
        out[f"{key}.max_y_m"] = max(float(r["pose_y"]) for r in samples)
        path_length = 0.0
        for a, b in pairwise(samples):
            path_length += math.dist(
                (float(a["pose_x"]), float(a["pose_y"]), float(a["pose_z"])),
                (float(b["pose_x"]), float(b["pose_y"]), float(b["pose_z"])),
            )
        out[f"{key}.path_length_m"] = path_length
    return out


def contact_scalars(path: Path) -> dict[str, float]:
    """Contact-stream summaries: begin counts, impulse sum and first-contact time."""
    begins = 0
    impulse = 0.0
    first_t: float | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("type") != "contact" or record.get("event") != "begin":
            continue
        begins += 1
        impulse += float(record.get("impulse") or 0.0)
        t = float(record["t"])
        first_t = t if first_t is None else min(first_t, t)
    out = {"contacts.begin_count": float(begins), "contacts.impulse_sum_ns": impulse}
    if first_t is not None:
        out["contacts.first_begin_s"] = first_t
    return out


def evidence_hashes(directory: Path) -> dict[str, str]:
    """sha256 of every present evidence file, including the control episode's."""
    hashes: dict[str, str] = {}
    for prefix in ("", "control/"):
        for name in EVIDENCE_FILES:
            path = directory / prefix / name
            if path.is_file():
                hashes[prefix + name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def launch_scalars(directory: Path) -> dict[str, float]:
    """All scalar metrics of one launch (hazard and control episodes)."""
    scalars: dict[str, float] = {}
    for prefix in ("", "control/"):
        base = directory / prefix
        label = "control." if prefix else ""
        if (base / "telemetry" / "actors.csv").is_file():
            for key, value in telemetry_scalars(base / "telemetry" / "actors.csv").items():
                scalars[label + key] = value
        if (base / "contacts.jsonl").is_file():
            for key, value in contact_scalars(base / "contacts.jsonl").items():
                scalars[label + key] = value
    return scalars


def seeds_are_distinct_trials(directories: Mapping[int, Path]) -> tuple[bool, list[str]]:
    """The seed must change what the episode does: telemetry bytes differ across seeds.

    Three seeds whose telemetry is byte-identical are one trial counted three times (found in
    cap 1's first seed set, 28 Oct).  Returns (ok, the seed pairs that are identical).
    """
    digests: dict[int, str | None] = {}
    for seed, directory in directories.items():
        path = directory / "telemetry" / "actors.csv"
        digests[seed] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    identical = [
        f"{a}={b}"
        for a, b in pairwise(sorted(digests))
        if digests[a] is not None and digests[a] == digests[b]
    ]
    missing = [f"{seed}:missing" for seed, digest in digests.items() if digest is None]
    return (not identical and not missing), [*identical, *missing]


def _draw_only(value: object) -> object:
    """The perturbation block minus each entity's read-back `position`: along/lateral/yaw are the
    draw, the position is where the placed body settled (launch nondeterminism, part of tau)."""
    if isinstance(value, dict):
        return {k: _draw_only(v) for k, v in value.items() if k != "position"}
    if isinstance(value, list):
        return [_draw_only(v) for v in value]
    return value


def tau_launches_share_one_draw(directories: Sequence[Path]) -> tuple[bool, str]:
    """DEC-69: the fresh launches that set tau repeat one perturbation draw, so their spread is
    launch nondeterminism only.  Returns (ok, reason).  The draw is compared without the entities'
    read-back positions (millimetre settle differences between launches are what tau measures)."""
    blocks: set[str] = set()
    for directory in directories:
        path = directory / "episode_receipt.json"
        if not path.is_file():
            return False, f"{directory}: no episode receipt"
        block = json.loads(path.read_text(encoding="utf-8")).get("perturbation")
        if not isinstance(block, dict):
            return False, f"{directory}: no perturbation block"
        blocks.add(json.dumps(_draw_only(block), sort_keys=True))
    if len(blocks) != 1:
        return (
            False,
            f"{len(blocks)} different perturbation draws among {len(directories)} launches",
        )
    return True, "one draw"


def _finite(value: float, metric: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{metric}: value is not numeric") from exc


__all__ = [
    "CONTROL_PREDICATES",
    "CONTROL_PREDICATE_PREFIX",
    "DEFAULT_FLOOR",
    "EPISODES",
    "EVIDENCE_FILES",
    "MIN_SPREAD_LAUNCHES",
    "RATIO_FLOOR",
    "UNIT_FLOORS",
    "DeterminismResult",
    "EpisodeExclusion",
    "check_exclusion_limits",
    "compare_replay",
    "contact_scalars",
    "derive_tau",
    "episode_of",
    "evidence_hashes",
    "exclusion_from_mapping",
    "floor_for",
    "is_control_predicate",
    "launch_scalars",
    "seeds_are_distinct_trials",
    "tau_launches_share_one_draw",
    "telemetry_scalars",
]
