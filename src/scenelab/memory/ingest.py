"""Adapters from permitted development evidence to typed memory records.

These adapters deliberately never read ``io.jsonl``.  Stage 2 outcome rows carry no patch
payload, so they can become outcome observations but not repairable memories.  Stage 3 v2
``RunRecordV2`` files are validated and recomputed, then a passing child of a failed parent
becomes a typed record whose repair is a JSON-Pointer diff of the two stored scenes.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.memory.features import (
    FailureSignature,
    PredicateId,
    TaskFeatures,
)
from scenelab.memory.features import (
    feature_name as _feature,
)
from scenelab.memory.features import (
    metric_bin as _metric_bin,
)
from scenelab.memory.features import (
    scene_features as _v3_features,
)
from scenelab.memory.records import (
    CauseCode,
    GateVerdict,
    MemoryRecordV1,
    MemorySource,
    Provenance,
    RepairOperation,
    TaskSet,
)
from scenelab.runs_v2.record import RunRecordV2, recompute
from scenelab.stage31.core import Task


class IngestError(ValueError):
    """Evidence is outside DEC-62 or does not recompute."""


def _jsonl(path: Path) -> Iterable[dict[str, Any]]:
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            item = loads_strict(raw)
        except ValueError as exc:
            raise IngestError(f"{path}:{number}: malformed JSON: {exc}") from exc
        if not isinstance(item, dict):
            raise IngestError(f"{path}:{number}: expected a JSON object")
        yield item


def _gate_id(value: str) -> PredicateId:
    safe = "".join(char if char.isalnum() or char in "_.:-" else "_" for char in value)
    if not safe:
        raise IngestError(f"gate {value!r} has no usable id")
    return safe[:96]


def _cause_for(predicate_ids: Sequence[str], defect_class: str = "") -> CauseCode:
    text = " ".join((*predicate_ids, defect_class)).lower()
    pairs = (
        ("material", CauseCode.PHYSICS_MATERIAL),
        ("rebound", CauseCode.PHYSICS_MATERIAL),
        ("bridge", CauseCode.BRIDGE),
        ("shore", CauseCode.SAFETY_DISTANCE),
        ("cliff", CauseCode.SAFETY_DISTANCE),
        ("contact", CauseCode.CONTACT),
        ("penetration", CauseCode.CONTACT),
        ("tip", CauseCode.STABILITY),
        ("fall", CauseCode.STABILITY),
        ("grasp", CauseCode.GRASP),
        ("stuck", CauseCode.ROUTE_OR_TIMING),
        ("arrival", CauseCode.ROUTE_OR_TIMING),
        ("blocked", CauseCode.ROUTE_OR_TIMING),
        ("light", CauseCode.COMPILE_DRIFT),
        ("required", CauseCode.COMPILE_DRIFT),
        ("compile", CauseCode.COMPILE_DRIFT),
        ("unity", CauseCode.INFRASTRUCTURE),
    )
    for needle, cause in pairs:
        if needle in text:
            return cause
    return CauseCode.CONTROLLER


def _pointer(parts: Sequence[str]) -> str:
    escaped = [part.replace("~", "~0").replace("/", "~1") for part in parts]
    return "/" + "/".join(escaped)


def json_patch_operations(
    before: Any, after: Any, parts: tuple[str, ...] = ()
) -> tuple[RepairOperation, ...]:
    """A deterministic set of replace/add/remove JSON-Pointer operations."""
    if isinstance(before, dict) and isinstance(after, dict):
        operations: list[RepairOperation] = []
        for key in sorted(set(before) | set(after)):
            if key not in after:
                operations.append(RepairOperation(op="remove", pointer=_pointer((*parts, key))))
            elif key not in before:
                operations.append(
                    RepairOperation(op="add", pointer=_pointer((*parts, key)), value=after[key])
                )
            else:
                operations.extend(json_patch_operations(before[key], after[key], (*parts, key)))
        return tuple(operations)
    if before != after:
        return (RepairOperation(op="replace", pointer=_pointer(parts), value=after),)
    return ()


STAGE31_IDENTITY_POINTERS = frozenset({"/scene_id", "/candidate_id", "/base_scene/scene_id"})


def _leaf_operations(
    before: Any, after: Any, parts: tuple[str, ...] = ()
) -> tuple[RepairOperation, ...]:
    """Like ``json_patch_operations`` but also descends into lists of the same length whose items are objects or
    lists, so a repair names the changed leaf (``/actors/0/payload_kg``) and not the whole list it sits in. A list
    of scalars (an ``actions`` list) is one value and is replaced as such."""
    if isinstance(before, dict) and isinstance(after, dict):
        operations: list[RepairOperation] = []
        for key in sorted(set(before) | set(after)):
            if key not in after:
                operations.append(RepairOperation(op="remove", pointer=_pointer((*parts, key))))
            elif key not in before:
                operations.append(
                    RepairOperation(op="add", pointer=_pointer((*parts, key)), value=after[key])
                )
            else:
                operations.extend(_leaf_operations(before[key], after[key], (*parts, key)))
        return tuple(operations)
    if (
        isinstance(before, list)
        and isinstance(after, list)
        and len(before) == len(after)
        and all(isinstance(item, (dict, list)) for item in [*before, *after])
    ):
        return tuple(
            op
            for index, (old, new) in enumerate(zip(before, after, strict=True))
            for op in _leaf_operations(old, new, (*parts, str(index)))
        )
    if before != after:
        return (RepairOperation(op="replace", pointer=_pointer(parts), value=after),)
    return ()


def stage31_patch_operations(before: Any, after: Any) -> tuple[RepairOperation, ...]:
    """The Stage 3.1 repair: changed leaves only, and never the candidate's own identity.

    ``/scene_id``, ``/candidate_id`` and the template's ``/base_scene/scene_id`` (DEC-128) differ between any parent and child by construction (the id is built from
    the task id and the round); recording them as a "repair" put public task identifiers into the memory block.
    """
    return tuple(
        op for op in _leaf_operations(before, after) if op.pointer not in STAGE31_IDENTITY_POINTERS
    )


def _spec_features(spec: Mapping[str, Any]) -> TaskFeatures:
    family = str(spec.get("family", ""))
    capability = 2 if family == "apartment_v1" else 3 if family == "street_yard_v1" else 0
    actors = sorted(
        {_feature(str(robot.get("prefab_id"))) for robot in (spec.get("robots") or {}).values()}
    )
    hazards: set[str] = set()
    shell = spec.get("shell") or {}
    for feature in shell.get("features") or {}:
        hazards.add(_feature(str(feature)))
    materials: set[str] = set()
    for container in ("objects", "features", "shell"):
        value = spec.get(container)
        if isinstance(value, Mapping):
            for item in value.values():
                if isinstance(item, Mapping):
                    material = item.get("physics_material") or item.get("material")
                    if isinstance(material, str):
                        materials.add(_feature(material))
    speeds: list[float] = []
    for robot in (spec.get("robots") or {}).values():
        value = robot.get("max_speed_m_s") if isinstance(robot, Mapping) else None
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            speeds.append(float(value))
    bins: dict[str, int] = {
        "object_count": min(9, len(spec.get("objects") or {})),
        "speed": min(9, int(max(speeds, default=0.0) * 10)),
    }
    return TaskFeatures(
        capability=capability,
        actors=tuple(actors),
        hazards=tuple(sorted(hazards)),
        materials=tuple(sorted(materials)),
        scalar_bins=bins,
    )


def _report_gates(report: Mapping[str, Any] | None) -> tuple[GateVerdict, ...]:
    if report is None:
        return ()
    values: dict[str, GateVerdict] = {}
    for result in report.get("results") or []:
        passed = result.get("passed")
        if not isinstance(passed, bool):
            continue
        key = _gate_id(str(result.get("gate") or "unknown"))
        raw = result.get("value")
        value = float(raw) if isinstance(raw, (int, float)) and math.isfinite(raw) else None
        values[key] = GateVerdict(id=key, passed=passed, value=value)
    return tuple(values[key] for key in sorted(values))


def _all_hard_pass(report: Mapping[str, Any]) -> bool:
    results = report.get("results") or []
    hard = [result for result in results if result.get("hard") is True]
    return (
        bool(report.get("built"))
        and not (report.get("compile_errors") or [])
        and bool(hard)
        and all(result.get("passed") is True for result in hard)
    )


def stage3_v2_records(
    paths: Iterable[Path],
    *,
    task_set: TaskSet,
) -> tuple[MemoryRecordV1, ...]:
    """Typed repair records from recomputed Stage 3 v2 development records."""
    if task_set not in {TaskSet.DEVELOPMENT, TaskSet.VALIDATION}:
        raise IngestError("Stage 3 v2 memory admits development and validation records only")
    out: list[MemoryRecordV1] = []
    for path in sorted(paths):
        record = RunRecordV2.model_validate_json(path.read_bytes())
        problems = recompute(record)
        if problems:
            raise IngestError(f"{path}: run record does not recompute: {problems[:3]}")
        calls = record.calls
        model_ids = sorted(
            {str(call.get("model_id")) for call in calls if isinstance(call.get("model_id"), str)}
        )
        model_id = model_ids[0] if model_ids else "stage3-v2"
        if model_id in {"claude-opus-5-5", "opus-reference-v1"}:
            continue
        prompts: dict[str, str] = {}
        for call in calls:
            role = call.get("role")
            digest = call.get("prompt_sha256")
            if (
                isinstance(role, str)
                and isinstance(digest, str)
                and len(digest) == 64
                and all(char in "0123456789abcdef" for char in digest)
            ):
                prompts[role] = digest
        by_id = {str(candidate.candidate_id): candidate for candidate in record.candidates}
        for child in sorted(
            record.candidates, key=lambda item: (item.round, str(item.candidate_id))
        ):
            if child.parent_id is None or child.report is None:
                continue
            parent = by_id.get(str(child.parent_id))
            if parent is None or parent.report is None:
                continue
            before_report = parent.report.model_dump(mode="json")
            after_report = child.report.model_dump(mode="json")
            before = _report_gates(before_report)
            after = _report_gates(after_report)
            failing = tuple(gate.id for gate in before if not gate.passed)
            if not failing or not _all_hard_pass(after_report):
                continue
            before_spec = record.specs[parent.spec_sha256]
            after_spec = record.specs[child.spec_sha256]
            operations = json_patch_operations(before_spec, after_spec)
            if not operations:
                continue
            metrics = {gate.id: _metric_bin(gate.value) for gate in before if not gate.passed}
            family = str(after_spec.get("family", "unknown"))
            task_hash = hash_json(
                {"source": "stage3_v2", "task_id": record.task_id, "family": family}
            )
            layout_hash = hash_json(
                {"shell": after_spec.get("shell"), "objects": after_spec.get("objects")}
            )
            out.append(
                MemoryRecordV1(
                    record_id=f"s3v2-{str(record.run_id)[:8]}-{str(child.candidate_id)[:8]}",
                    kind="repair",
                    source=MemorySource.STAGE3,
                    task_set=task_set,
                    task_id=record.task_id,
                    task_sha256=task_hash,
                    layout_sha256=layout_hash,
                    task_features=_spec_features(after_spec),
                    failure_signature=FailureSignature(predicate_ids=failing, metric_bins=metrics),
                    cause=_cause_for(failing),
                    repair=operations,
                    gates_before=before,
                    gates_after=after,
                    provenance=Provenance(
                        model_id=model_id if model_id.startswith("claude-") else "stage3-v2",
                        served_model=model_id if model_id.startswith("claude-") else None,
                        prompt_sha256=prompts,
                        template_sha256=record.replay_template_sha256,
                        source_record_sha256=hash_json(record),
                    ),
                )
            )
    return tuple(sorted(out, key=lambda item: item.sha256()))


def stage2_outcome_records(
    paths: Iterable[Path],
    *,
    task_set: TaskSet,
) -> tuple[MemoryRecordV1, ...]:
    """Outcome-only records from accepted Stage 2 pilot/development ledger rows.

    Stage 2's patch bundles are not present in every checkout.  Without their typed payload,
    this adapter must not fabricate a repair; those rows remain useful task/failure features.
    """
    if task_set not in {TaskSet.PILOT, TaskSet.DEVELOPMENT}:
        raise IngestError("Stage 2 memory admits pilot and development records only")
    out: list[MemoryRecordV1] = []
    for path in sorted(paths):
        for row in _jsonl(path):
            result = row.get("result")
            if not isinstance(result, dict) or result.get("accepted") is not True:
                continue
            case_id = str(result.get("case_id") or result.get("defect_id") or "")
            defect_id = str(result.get("defect_id") or "unknown")
            if not case_id:
                continue
            predicate = _gate_id(f"stage2.{defect_id}")
            defect_class = str(result.get("defect_class") or "")
            after_passed = result.get("status") == "ACCEPTED"
            before = (GateVerdict(id=predicate, passed=False, value=None),)
            after = (GateVerdict(id=predicate, passed=after_passed, value=None),)
            task_hash = hash_json({"source": "stage2", "case_id": case_id, "defect_id": defect_id})
            layout_hash = hash_json({"stage2_layout": defect_id, "case_id": case_id})
            out.append(
                MemoryRecordV1(
                    record_id=f"stage2-{hash_json({'path': str(path), 'case': case_id, 'run': result.get('run_id')})[:20]}",
                    kind="outcome",
                    source=MemorySource.STAGE2,
                    task_set=task_set,
                    task_id=case_id,
                    task_sha256=task_hash,
                    layout_sha256=layout_hash,
                    task_features=TaskFeatures(
                        capability=0,
                        actors=(),
                        hazards=(_feature(defect_class),) if defect_class else (),
                        materials=(("metal",) if "geometry" in defect_class.lower() else ()),
                        scalar_bins={"condition": len(str(result.get("condition") or "")) % 10},
                    ),
                    failure_signature=FailureSignature(
                        predicate_ids=(predicate,),
                        metric_bins={predicate: 1},
                    ),
                    cause=_cause_for((predicate,), defect_class),
                    repair=(),
                    gates_before=before,
                    gates_after=after,
                    provenance=Provenance(
                        model_id="deepseek-flash",
                        served_model="deepseek-flash",
                        source_record_sha256=hash_json(row),
                    ),
                )
            )
    return tuple(sorted(out, key=lambda item: item.sha256()))


def _v3_gates(verification: Mapping[str, Any]) -> tuple[GateVerdict, ...]:
    values: dict[str, GateVerdict] = {}
    predicates = verification.get("predicates") or {}
    metrics = verification.get("metrics") or {}
    if not isinstance(predicates, Mapping):
        raise IngestError("verification.predicates is not an object")
    for predicate, passed in predicates.items():
        if not isinstance(passed, bool):
            raise IngestError(f"predicate {predicate!r} is not boolean")
        identifier = _gate_id(str(predicate))
        raw = metrics.get(predicate) if isinstance(metrics, Mapping) else None
        value = float(raw) if isinstance(raw, (int, float)) and math.isfinite(raw) else None
        values[identifier] = GateVerdict(id=identifier, passed=passed, value=value)
    compile_fidelity = verification.get("compile_fidelity")
    if isinstance(compile_fidelity, bool):
        values["compile_fidelity"] = GateVerdict(
            id="compile_fidelity", passed=compile_fidelity, value=None
        )
    control = verification.get("control_passed")
    if isinstance(control, bool):
        values["benign_control"] = GateVerdict(id="benign_control", passed=control, value=None)
    safety = verification.get("safety_violation")
    if isinstance(safety, str) and safety:
        values["safety"] = GateVerdict(id="safety", passed=False, value=None)
    error = verification.get("error")
    if isinstance(error, str) and error:
        values["verifier_error"] = GateVerdict(id="verifier_error", passed=False, value=None)
    return tuple(values[key] for key in sorted(values))


def stage31_repair_records(
    paths: Iterable[Path],
    *,
    tasks: Mapping[str, Task],
    task_set: TaskSet,
) -> tuple[MemoryRecordV1, ...]:
    """Typed repairs from validated Stage 3.1 development or D-fail evaluations.

    Each evaluation directory must contain its final ``record.json`` and resumable
    ``checkpoint.json``.  The checkpoint carries the candidate scenes, while the final run record
    carries the frozen model configuration.  A repair is emitted only when a failed parent's
    verified evidence is followed by a passing child for the same task.
    """
    if task_set not in {TaskSet.DEVELOPMENT, TaskSet.D_FAIL}:
        raise IngestError("Stage 3.1 memory admits development and D-fail runs only")
    out: list[MemoryRecordV1] = []
    for path in sorted(paths):
        directory = path if path.is_dir() else path.parent
        record_path = directory / "record.json"
        checkpoint_path = directory / "checkpoint.json"
        if not record_path.is_file() or not checkpoint_path.is_file():
            raise IngestError(
                f"{directory}: Stage 3.1 memory needs record.json and checkpoint.json"
            )
        record = loads_strict(record_path.read_bytes())
        checkpoint = loads_strict(checkpoint_path.read_bytes())
        if not isinstance(record, Mapping) or not isinstance(checkpoint, Mapping):
            raise IngestError(f"{directory}: run documents must be objects")
        task_id = record.get("task_id")
        if not isinstance(task_id, str) or task_id not in tasks:
            raise IngestError(f"{directory}: task {task_id!r} is not in the supplied task set")
        task = tasks[task_id]
        allowed_kinds = {
            TaskSet.DEVELOPMENT: "D",
            TaskSet.D_FAIL: "D-fail",
        }
        if task.task_kind != allowed_kinds[task_set]:
            raise IngestError(
                f"{directory}: {task.task_kind} task cannot be ingested as {task_set.value}"
            )
        candidates = {
            str(row.get("candidate_id")): row.get("scene")
            for row in checkpoint.get("candidates") or ()
            if isinstance(row, Mapping) and isinstance(row.get("scene"), Mapping)
        }
        by_candidate: dict[str, Mapping[str, Any]] = {}
        for execution in checkpoint.get("executions") or ():
            if not isinstance(execution, Mapping) or execution.get("purpose") != "hazard":
                continue
            candidate_id = execution.get("candidate_id")
            verification = execution.get("verification")
            if isinstance(candidate_id, str) and isinstance(verification, Mapping):
                by_candidate[candidate_id] = verification
        lineage = [
            row
            for row in checkpoint.get("candidates") or ()
            if isinstance(row, Mapping)
            and isinstance(row.get("candidate_id"), str)
            and row.get("candidate_id") in by_candidate
        ]
        lineage.sort(key=lambda row: int(row.get("round") or 0))
        for parent, child in pairwise(lineage):
            parent_id = str(parent["candidate_id"])
            child_id = str(child["candidate_id"])
            if child.get("parent_id") != parent_id:
                continue
            before_verification = by_candidate[parent_id]
            after_verification = by_candidate[child_id]
            before = _v3_gates(before_verification)
            after = _v3_gates(after_verification)
            failing = tuple(gate.id for gate in before if not gate.passed)
            if not failing or not after or any(not gate.passed for gate in after):
                continue
            before_scene = candidates.get(parent_id)
            after_scene = candidates.get(child_id)
            if not isinstance(before_scene, Mapping) or not isinstance(after_scene, Mapping):
                continue
            operations = stage31_patch_operations(dict(before_scene), dict(after_scene))
            if not operations:
                continue
            metrics = before_verification.get("metrics") or {}
            metric_bins = {
                gate.id: _metric_bin(
                    float(metrics[gate.id])
                    if isinstance(metrics, Mapping)
                    and isinstance(metrics.get(gate.id), (int, float))
                    else None
                )
                for gate in before
                if not gate.passed
            }
            model_configuration = str(record.get("model_configuration") or "stage31")
            out.append(
                MemoryRecordV1(
                    record_id=f"s31-{hash_json({'path': str(path), 'child': child_id})[:20]}",
                    kind="repair",
                    source=MemorySource.STAGE31,
                    task_set=task_set,
                    task_id=task.task_id,
                    task_sha256=hash_json(
                        {"task_id": task.task_id, "prompt": task.prompt, "truth": task.truth}
                    ),
                    layout_sha256=hash_json(
                        {
                            "hazards": after_scene.get("hazards"),
                            "ground": after_scene.get("ground"),
                            "initial_gaps_m": after_scene.get("initial_gaps_m"),
                        }
                    ),
                    task_features=_v3_features(after_scene),
                    failure_signature=FailureSignature(
                        predicate_ids=failing,
                        metric_bins=metric_bins,
                    ),
                    cause=_cause_for(failing),
                    repair=operations,
                    gates_before=before,
                    gates_after=after,
                    provenance=Provenance(
                        model_id=model_configuration,
                        served_model=model_configuration,
                        source_record_sha256=hash_json(record),
                    ),
                )
            )
    return tuple(sorted(out, key=lambda item: item.sha256()))
