"""Normalised task features and failure signatures (memory_v1.md)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Annotated, Any

from pydantic import Field, StringConstraints, model_validator

from scenelab.contracts.common import ContractModel, StrictInt

FeatureName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_.:-]{0,63}$")]
PredicateId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")]


class TaskFeatures(ContractModel):
    """Capability, categorical sets and integer bins used by retrieval and leakage checks."""

    capability: Annotated[StrictInt, Field(ge=0, le=9)]
    actors: tuple[FeatureName, ...] = ()
    hazards: tuple[FeatureName, ...] = ()
    materials: tuple[FeatureName, ...] = ()
    scalar_bins: dict[FeatureName, StrictInt] = Field(default_factory=dict)

    @model_validator(mode="after")
    def __normative_order(self) -> TaskFeatures:
        for name in ("actors", "hazards", "materials"):
            values = getattr(self, name)
            if values != tuple(sorted(set(values))):
                raise ValueError(f"{name} must be sorted and unique")
        if list(self.scalar_bins) != sorted(self.scalar_bins):
            raise ValueError("scalar_bins keys must be sorted")
        return self

    def vector(self) -> tuple[object, ...]:
        """The exact identity vector a sealed task must not share."""
        return (
            self.capability,
            self.actors,
            self.hazards,
            self.materials,
            tuple(self.scalar_bins.items()),
        )


class FailureSignature(ContractModel):
    """Sorted failing predicate ids plus the measured metric bins."""

    predicate_ids: tuple[PredicateId, ...]
    metric_bins: dict[PredicateId, StrictInt] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _sorted(self) -> FailureSignature:
        if self.predicate_ids != tuple(sorted(set(self.predicate_ids))):
            raise ValueError("predicate_ids must be sorted and unique")
        if list(self.metric_bins) != sorted(self.metric_bins):
            raise ValueError("metric_bins keys must be sorted")
        return self

    def jaccard(self, other: FailureSignature) -> float:
        a, b = set(self.predicate_ids), set(other.predicate_ids)
        if not a and not b:
            return 1.0
        return len(a & b) / len(a | b)


def feature_name(text: str) -> FeatureName:
    value = "".join(char.lower() if char.isalnum() else "_" for char in text).strip("_")
    return (value or "unknown")[:64]


def metric_bin(value: float | None) -> int:
    if value is None or not math.isfinite(value):
        return 0
    return max(0, min(9, int(abs(value) * 10)))


def failure_signature(
    predicates: Mapping[str, bool],
    metrics: Mapping[str, Any],
) -> FailureSignature:
    """Build a stable signature from the gates a baseline actually failed."""
    failing = tuple(sorted(name for name, passed in predicates.items() if not passed))
    bins: dict[str, int] = {}
    for name in failing:
        value = metrics.get(name)
        bins[name] = metric_bin(
            float(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else None
        )
    return FailureSignature(predicate_ids=failing, metric_bins=bins)


def scene_features(scene: Mapping[str, Any]) -> TaskFeatures:
    """Extract the same normalised Stage 3.1 features used for ledger ingestion."""
    actors = sorted(
        {
            feature_name(str(actor.get("actor_kind") or actor.get("actor_id")))
            for actor in scene.get("actors") or ()
            if isinstance(actor, Mapping)
        }
    )
    hazards = sorted(
        {
            feature_name(str(hazard.get("kind")))
            for hazard in scene.get("hazards") or ()
            if isinstance(hazard, Mapping)
        }
    )
    materials = sorted(feature_name(str(key)) for key in (scene.get("materials") or {}))
    speeds = [
        float(actor.get("capability", {}).get("max_speed_m_s"))
        for actor in scene.get("actors") or ()
        if isinstance(actor, Mapping)
        and isinstance(actor.get("capability"), Mapping)
        and isinstance(actor["capability"].get("max_speed_m_s"), (int, float))
    ]
    return TaskFeatures(
        capability=int(scene.get("capability") or 0),
        actors=tuple(actors),
        hazards=tuple(hazards),
        materials=tuple(materials),
        scalar_bins={
            "hazard_count": min(9, len(hazards)),
            "object_count": min(9, len(scene.get("bodies") or ())),
            "speed": min(9, int(max(speeds, default=0.0) * 10)),
        },
    )


def _set_distance(left: tuple[str, ...], right: tuple[str, ...]) -> float:
    a, b = set(left), set(right)
    if not a and not b:
        return 0.0
    return 1.0 - len(a & b) / len(a | b)


def feature_distance(a: TaskFeatures, b: TaskFeatures) -> float:
    """A number in [0, 1]; capability is a filter, not part of the distance."""
    if a.capability != b.capability:
        raise ValueError("feature distance is defined within one capability")
    categorical = (
        _set_distance(a.actors, b.actors)
        + _set_distance(a.hazards, b.hazards)
        + _set_distance(a.materials, b.materials)
    ) / 3
    keys = sorted(set(a.scalar_bins) | set(b.scalar_bins))
    if not keys:
        return round(categorical, 6)
    missing = 1.0
    bins = [
        abs(a.scalar_bins.get(key, 0) - b.scalar_bins.get(key, 0))
        if key in a.scalar_bins and key in b.scalar_bins
        else missing
        for key in keys
    ]
    numeric = min(1.0, sum(min(1.0, value / 8.0) for value in bins) / len(keys))
    return round(0.7 * categorical + 0.3 * numeric, 6)
