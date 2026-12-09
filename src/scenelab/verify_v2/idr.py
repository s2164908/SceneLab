"""IDR, the intent-drift rate (03 §7.2; 06 §4): how far a run's selected candidate has moved the
prompt's protected objects away from its root.

IDR is the share of the motion, navigation, render and physics fields of the GoalSpec's protected
objects that differ between the selected candidate and its root.  It is logged per run and reported
per cell; it is descriptive and never a gate (the protected-id locks of 03 §7.2 already deny the
changes that would delete a hazard).  A protected object missing from the selected candidate counts
every one of its fields as changed.  Computed from the two specs alone; no model.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec

IDR_SECTIONS: Final[tuple[str, ...]] = ("motion", "nav", "render", "physics")


def _leaves(node: Any, prefix: str) -> dict[str, Any]:
    if isinstance(node, dict) and node:
        out: dict[str, Any] = {}
        for key, value in node.items():
            out.update(_leaves(value, f"{prefix}/{key}"))
        return out
    if isinstance(node, list) and node:
        out = {}
        for i, value in enumerate(node):
            out.update(_leaves(value, f"{prefix}/{i}"))
        return out
    return {prefix: node}


@dataclass(frozen=True)
class IntentDrift:
    fields_total: int
    fields_changed: int
    changed: tuple[str, ...]
    missing_objects: tuple[str, ...]
    per_object: dict[str, tuple[int, int]] = field(default_factory=dict)  # id -> (changed, total)

    @property
    def rate(self) -> float | None:
        """None when the GoalSpec protects no object (IDR is undefined, not zero)."""
        return None if self.fields_total == 0 else self.fields_changed / self.fields_total


def intent_drift(root: SceneSpec, selected: SceneSpec, goal: GoalSpec) -> IntentDrift:
    return drift_of(root, selected, goal.protected_ids)


def drift_of(root: SceneSpec, selected: SceneSpec, protected_ids: Sequence[str]) -> IntentDrift:
    """IDR from the protected ids alone (a run record keeps them; 06 §4.3's analysis)."""
    protected = [pid for pid in protected_ids if pid in root.objects]
    total = changed = 0
    changed_ptrs: list[str] = []
    missing: list[str] = []
    per: dict[str, tuple[int, int]] = {}
    for oid in protected:
        before_doc = root.objects[oid].model_dump(mode="json")
        after_obj = selected.objects.get(oid)
        after_doc = after_obj.model_dump(mode="json") if after_obj is not None else None
        if after_doc is None:
            missing.append(oid)
        n_total = n_changed = 0
        for section in IDR_SECTIONS:
            before = _leaves(before_doc[section], f"/objects/{oid}/{section}")
            after = _leaves(after_doc[section], f"/objects/{oid}/{section}") if after_doc else {}
            # A field counts once whether it changed, appeared or disappeared (keyframes may be
            # added or removed); the denominator is the root's fields.
            keys = before.keys() | after.keys()
            diff = sorted(k for k in keys if before.get(k, _ABSENT) != after.get(k, _ABSENT))
            n_total += len(before)
            n_changed += min(len(diff), len(before)) if after_doc is not None else len(before)
            changed_ptrs.extend(diff if after_doc is not None else sorted(before))
        per[oid] = (n_changed, n_total)
        total += n_total
        changed += n_changed
    return IntentDrift(
        fields_total=total,
        fields_changed=changed,
        changed=tuple(changed_ptrs),
        missing_objects=tuple(missing),
        per_object=per,
    )


class _Absent:
    pass


_ABSENT: Final = _Absent()
