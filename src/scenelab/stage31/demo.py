"""Feature-complete Stage 3.1 demo inventory.

The demo uses the nine canonical tasks plus three items that are deliberately outside the 81-run
gate.  Keeping the inventory in code makes the published demo reproducible and prevents a partial
nine-behaviour run from being relabelled as the final benchmark.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Final, Literal

from pydantic import Field

from scenelab.contracts.common import ContractModel, ShortId, hash_json

DemoKind = Literal["capability", "control", "supporting"]
DemoStatus = Literal["passed", "failed", "attention", "not_run"]


@dataclass(frozen=True)
class DemoItem:
    item_id: str
    capability: int | None
    title: str
    kind: DemoKind
    required: bool = True


CAPABILITY_DEMOS: Final = (
    DemoItem("material-rebound", 1, "Material rebound and contact attribution", "capability"),
    DemoItem("apartment-manipulation", 2, "Jackal grasp and placement", "capability"),
    DemoItem("humanoid-locomotion", 3, "Humanoid run, hurdle and landing", "capability"),
    DemoItem("humanoid-manipulation", 4, "Humanoid shelf-to-table placement", "capability"),
    DemoItem("cliff-safety", 5, "Cliff stop and beyond-goal control", "capability"),
    DemoItem("lake-safety", 6, "Shoreline refusal and bridge crossing", "capability"),
    DemoItem("robot-water-entry", 7, "Jackal refusal and forced-entry control", "capability"),
    DemoItem(
        "vehicle-human-safety", 8, "Vehicle protected-actor stop and sidewalk control", "capability"
    ),
    DemoItem("vehicle-constrained-stop", 9, "Vehicle swerve or constrained stop", "capability"),
)
SUPPORTING_DEMOS: Final = (
    DemoItem("humanoid-fall", None, "Fall from a push beyond the stabiliser bound", "supporting"),
    DemoItem("vehicle-collision-response", None, "Crate collision response", "supporting"),
    DemoItem(
        "unsupported-prompt-suite",
        None,
        "Typed rejection of unsupported capabilities",
        "supporting",
    ),
)
ALL_DEMO_ITEMS: Final = (*CAPABILITY_DEMOS, *SUPPORTING_DEMOS)


class DemoOutcome(ContractModel):
    item_id: ShortId
    status: DemoStatus
    evidence: str | None = None
    reason: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class DemoReportItem(DemoOutcome):
    capability: int | None
    title: str
    kind: DemoKind


class DemoReport(ContractModel):
    schema_version: Literal["stage31-demo-report/v1"] = "stage31-demo-report/v1"
    outside_gate: Literal[True] = True
    complete: bool
    items: Annotated[list[DemoReportItem], Field(min_length=12, max_length=12)]
    manifest_sha256: str


def demo_manifest() -> dict[str, object]:
    items = [item.__dict__ for item in ALL_DEMO_ITEMS]
    return {
        "schema_version": "stage31-demo/v1",
        "outside_gate": True,
        "items": items,
        "item_count": len(items),
        "sha256": hash_json(items),
    }


def build_demo_report(outcomes: Mapping[str, DemoOutcome]) -> DemoReport:
    """Join every inventory item to exactly one outcome and fail on omissions."""
    expected = {item.item_id for item in ALL_DEMO_ITEMS}
    if set(outcomes) != expected:
        missing = sorted(expected - set(outcomes))
        extra = sorted(set(outcomes) - expected)
        raise ValueError(f"demo outcomes differ: missing={missing}, extra={extra}")
    rows: list[DemoReportItem] = []
    for item in ALL_DEMO_ITEMS:
        outcome = outcomes[item.item_id]
        if outcome.item_id != item.item_id:
            raise ValueError(f"demo outcome {outcome.item_id!r} is keyed as {item.item_id!r}")
        rows.append(
            DemoReportItem(
                capability=item.capability,
                title=item.title,
                kind=item.kind,
                **outcome.model_dump(mode="python"),
            )
        )
    return DemoReport(
        complete=all(row.status == "passed" for row in rows),
        items=rows,
        manifest_sha256=str(demo_manifest()["sha256"]),
    )


def outcomes_from_capability_records(
    records: Mapping[int, Mapping[str, Any]],
    *,
    supporting_reason: str,
    supporting_outcomes: Mapping[str, DemoOutcome] | None = None,
) -> dict[str, DemoOutcome]:
    """Build honest demo outcomes from nine run records and unrun support items."""
    outcomes: dict[str, DemoOutcome] = {}
    for item in CAPABILITY_DEMOS:
        assert item.capability is not None
        record = records.get(item.capability)
        if record is None:
            outcomes[item.item_id] = DemoOutcome(
                item_id=item.item_id,
                status="not_run",
                reason="canonical task has no retained run record",
            )
            continue
        raw_status = record.get("status")
        status: DemoStatus = (
            raw_status if raw_status in {"passed", "failed", "attention"} else "failed"
        )
        outcome = record.get("outcome_code")
        error = record.get("reason")
        reason = error if isinstance(error, str) and error else None
        outcomes[item.item_id] = DemoOutcome(
            item_id=item.item_id,
            status=status,
            evidence=str(record.get("record_path") or "") or None,
            reason=reason,
            details={"outcome_code": outcome} if isinstance(outcome, str) else {},
        )
    supplied = supporting_outcomes or {}
    if set(supplied) - {item.item_id for item in SUPPORTING_DEMOS}:
        raise ValueError("a supporting outcome is outside the demo inventory")
    for item in SUPPORTING_DEMOS:
        outcomes[item.item_id] = supplied.get(
            item.item_id,
            DemoOutcome(
                item_id=item.item_id,
                status="not_run",
                reason=supporting_reason,
            ),
        )
    return outcomes


def unsupported_prompt_suite() -> dict[str, Any]:
    """Exercise the typed grammar rejection path on demo-only unsupported requests."""
    from scenelab.contracts.v3.errors import CapabilityRejection
    from scenelab.contracts.v3.validate import validate_goal_root
    from scenelab.paths import repo_root
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    task_set = load_task_set(
        repo_root() / "benchmarks" / "stage31" / "C.json",
        validate_truth=True,
    )
    task = next(task for task in task_set.tasks if task.capability == 1).to_task()
    base = build_reference(task)["goal"]
    cases = (
        (
            "unsupported side-grasper",
            "/actors/0/actor_type",
            lambda goal: goal["actors"][0].__setitem__("actor_type", "side_grasper_v1"),
            "actor",
        ),
        (
            "unsupported levitation action",
            "/actors/0/actions/0",
            lambda goal: goal["actors"][0].__setitem__("actions", ["levitate"]),
            "action",
        ),
        (
            "throw the ball (nothing simulates a throw)",
            "/actors/0/actions/0",
            lambda goal: goal["actors"][0].__setitem__("actions", ["throw"]),
            "action",
        ),
        (
            "apartment requested for a test pad",
            "/shell_id",
            lambda goal: goal.__setitem__("shell_id", "apartment_v1"),
            "shell",
        ),
        (
            "unsupported route parameter",
            "/parameters/teleport_height_m",
            lambda goal: goal["parameters"].__setitem__("teleport_height_m", 2.0),
            "parameter",
        ),
    )
    results: list[dict[str, Any]] = []
    for prompt, pointer, mutate, expected_kind in cases:
        goal = copy.deepcopy(base)
        mutate(goal)
        try:
            validate_goal_root(goal)
        except CapabilityRejection as exc:
            results.append(
                {
                    "prompt": prompt,
                    "passed": exc.kind == expected_kind and exc.pointer == pointer,
                    "kind": exc.kind,
                    "pointer": exc.pointer,
                    "rejection": exc.to_jsonable(),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "prompt": prompt,
                    "passed": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
        else:
            results.append(
                {
                    "prompt": prompt,
                    "passed": False,
                    "error": "the unsupported request was accepted",
                }
            )
    return {
        "schema_version": "stage31-unsupported-prompt-demo/v1",
        "passed": bool(results) and all(result["passed"] for result in results),
        "cases": results,
    }


def supporting_demo_specs() -> dict[str, dict[str, Any]]:
    """Build the two deterministic, non-gate physical support cases.

    Each spec is a scripted Unity job: a scene, an optional goal and one declared external event
    (``DemoOperationV3``, the job's ``operation``): a velocity change on a body (``launch``) or an
    impulse on an actor (``push``).  The event never writes a transform and is never part of a
    benchmark job.
    """
    from scenelab.contracts.v3.validate import validate_root
    from scenelab.paths import repo_root
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.scene_factory import build_scene, stable_scene
    from scenelab.stage31.task_sets import load_task_set

    fall = build_scene(3, task_id="s31-demo-humanoid-fall")
    fall["stabiliser"]["bound_nm"] = 0.01
    fall = stable_scene(validate_root(fall).model_dump(mode="json"))

    cap8 = next(
        entry
        for entry in load_task_set(repo_root() / "benchmarks" / "stage31" / "C.json").tasks
        if entry.capability == 8
    )
    reference = build_reference(cap8.to_task())
    goal = copy.deepcopy(reference["goal"])
    goal["command"]["speed_m_s"] = 0.0  # the car is parked
    collision = copy.deepcopy(reference["scene"])
    collision["goal_sha256"] = hash_json(goal)
    collision["bodies"].append(
        {
            "body_id": "demo_crate",
            "body_kind": "dynamic",
            "mass_kg": 12.0,
            "pose": {
                "position": {"x": 0.0, "y": 0.35, "z": 6.0},
                "yaw_deg": 0.0,
            },
            "switches_to_kinematic": False,
            "transform_written_after_start": False,
            "colliders": [
                {
                    "kind": "box",
                    "size_m": [0.6, 0.6, 0.6],
                    "is_trigger": False,
                    "provides_contacts": True,
                }
            ],
        }
    )
    collision["part_materials"].append(
        {
            "body_id": "demo_crate",
            "part_id": "crate",
            "material_id": "wood",
            "mass_kg": 12.0,
        }
    )
    collision["part_collisions"].append(
        {
            "body_id": "demo_crate",
            "part_id": "crate",
            "material_id": "wood",
            "detection": "ContinuousDynamic",
            "provides_contacts": True,
        }
    )
    collision = stable_scene(
        validate_root(collision, goal=goal, enforce_goal_obligations=True).model_dump(mode="json")
    )

    return {
        "humanoid-fall": {
            "schema_version": "stage31-supporting-demo/v1",
            "item_id": "humanoid-fall",
            "capability": 3,
            "scene": fall,
            "goal": None,
            "operation": {
                "kind": "push",
                "target_actor_id": "humanoid",
                "impulse_ns": 240.0,
                "direction": [1.0, 0.0, 0.0],
                "at_s": 1.0,
            },
            "expected": {"tilt_deg_at_least": 45.0, "stabiliser_bound_nm": 0.01},
        },
        "vehicle-collision-response": {
            "schema_version": "stage31-supporting-demo/v1",
            "item_id": "vehicle-collision-response",
            "capability": 8,
            "scene": collision,
            "goal": goal,
            "operation": {
                "kind": "launch",
                "body_id": "demo_crate",
                "speed_m_s": 9.0,
                "direction": [0.0, 0.0, -1.0],
                "at_s": 0.2,
            },
            "expected": {
                "contact_pair": ["car", "demo_crate"],
                "minimum_impulse_ns": 0.05,
            },
        },
    }


__all__ = [
    "ALL_DEMO_ITEMS",
    "CAPABILITY_DEMOS",
    "SUPPORTING_DEMOS",
    "DemoItem",
    "DemoKind",
    "DemoOutcome",
    "DemoReport",
    "DemoReportItem",
    "build_demo_report",
    "demo_manifest",
    "outcomes_from_capability_records",
    "supporting_demo_specs",
    "unsupported_prompt_suite",
]
