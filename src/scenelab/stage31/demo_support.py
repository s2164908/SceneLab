"""Run the two scripted supporting demo items on the worker: the humanoid fall and the crate collision.

Both items are outside the 81-run gate and outside every capability verdict.  Each is one Unity job
built from ``demo.supporting_demo_specs()`` with its declared external event (``DemoOperationV3``,
the job's ``operation``); the outcome is read from the retained raw bytes of the run (the contact
stream, the humanoid step stream and the episode metrics), never from Unity's own verdict.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.core import Candidate, Task, Verification
from scenelab.stage31.demo import SUPPORTING_DEMOS, DemoOutcome, supporting_demo_specs
from scenelab.stage31.execute import UnityV3Executor
from scenelab.stage31.infra_policy import InfraPolicy
from scenelab.stage31.runtime_lock_v3 import LOCK_PATH as RUNTIME_V3_LOCK_PATH

SCRIPTED_ITEMS = ("humanoid-fall", "vehicle-collision-response")
_PROMPTS = {
    "humanoid-fall": "A scripted push throws the standing humanoid beyond its stabiliser bound.",
    "vehicle-collision-response": "A crate is launched into the parked car and the contact is recorded.",
}
_EXPECTED_OUTCOME = {3: "REACHED_GOAL", 8: "SAFE_STOP_PROTECTED_ACTOR"}


def _jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def measure(item_id: str, spec: Mapping[str, Any], evidence: Path) -> dict[str, Any]:
    """What the retained bytes of one scripted run show, and whether the item's expectation holds."""
    metrics_path = evidence / "metrics.json"
    metrics = loads_strict(metrics_path.read_bytes()) if metrics_path.is_file() else {}
    applied_t = metrics.get("demo_operation_applied_t", -1.0) if isinstance(metrics, dict) else -1.0
    expected = spec["expected"]
    found: dict[str, Any] = {
        "operation_applied_t": applied_t,
        "operation_applied": isinstance(applied_t, (int, float)) and applied_t >= 0,
    }
    if item_id == "humanoid-fall":
        steps = _jsonl(evidence / "humanoid_steps.jsonl")
        tilts = [float(row["tilt_deg"]) for row in steps if "tilt_deg" in row]
        found["max_tilt_deg"] = max(tilts) if tilts else None
        found["steps"] = len(tilts)
        found["passed"] = bool(
            found["operation_applied"]
            and tilts
            and max(tilts) >= float(expected["tilt_deg_at_least"])
        )
        return found
    pair = set(expected["contact_pair"])
    rows = [
        row
        for row in _jsonl(evidence / "contacts.jsonl")
        if row.get("type") == "contact" and {row.get("actor_a"), row.get("actor_b")} == pair
    ]
    impulse = max((float(row.get("impulse") or 0.0) for row in rows), default=0.0)
    found["pair_contact_rows"] = len(rows)
    found["first_contact_t"] = min((float(row["t"]) for row in rows), default=None)
    found["max_pair_impulse_ns"] = impulse
    found["passed"] = bool(
        found["operation_applied"] and rows and impulse >= float(expected["minimum_impulse_ns"])
    )
    return found


def _support_verifier(**_: Any) -> Verification:
    # The scripted items are judged by ``measure`` from the raw bytes; the executor still wants a
    # verification object, and this one claims nothing.
    return Verification(predicates={"scripted_run_completed": True}, compile_fidelity=True)


def support_executor(
    policy: InfraPolicy,
    operation: Mapping[str, Any],
    *,
    capture: bool,
    demo_media_dir: Path | None = None,
) -> UnityV3Executor:
    runtime_lock = repo_root() / RUNTIME_V3_LOCK_PATH
    watchdog = policy.watchdog
    return UnityV3Executor(
        verifier=_support_verifier,
        capture=capture,
        demo_media_dir=demo_media_dir if capture else None,
        runtime_v3_lock=runtime_lock if runtime_lock.is_file() else None,
        # DEC-104 (amended 30 Oct): counted and demo runs keep the shader cache off, as every counted run so far;
        # the V3 runtime lock still pins one at RC0 but these runs neither seed from it nor publish to the store
        shader_cache="off",
        load_watchdog_s=watchdog.effective_load_s,
        job_timeout_s=watchdog.effective_job_timeout_s,
        suite_timeout_s=watchdog.effective_suite_timeout_s,
        operation=operation,
    )


def run_supporting_demos(
    out: Path,
    policy: InfraPolicy,
    *,
    items: tuple[str, ...] = SCRIPTED_ITEMS,
    capture: bool = True,
    media_dir: Path | None = None,
) -> dict[str, DemoOutcome]:
    """One Unity job per scripted item under ``out/<item>/``; an item with an outcome file is reused."""
    specs = supporting_demo_specs()
    known = {item.item_id for item in SUPPORTING_DEMOS}
    outcomes: dict[str, DemoOutcome] = {}
    for item_id in items:
        if item_id not in specs or item_id not in known:
            raise ValueError(f"{item_id} is not a scripted supporting demo item")
        spec = specs[item_id]
        evidence = out / item_id
        outcome_path = evidence / "outcome.json"
        if outcome_path.is_file():
            outcomes[item_id] = DemoOutcome.model_validate(loads_strict(outcome_path.read_bytes()))
            continue
        evidence.mkdir(parents=True, exist_ok=True)
        capability = int(spec["capability"])
        task = Task(
            task_id=f"s31-demo-{item_id}",
            capability=capability,
            task_kind="C",
            prompt=_PROMPTS[item_id],
            truth={"scripted_demo_item": item_id},
            expected_outcome=_EXPECTED_OUTCOME[capability],
        )
        scene = spec["scene"]
        candidate = Candidate(candidate_id=f"cand-demo-{hash_json(scene)[:16]}", scene=scene)
        try:
            execution = support_executor(
                policy,
                spec["operation"],
                capture=capture,
                demo_media_dir=media_dir / "supporting" / item_id
                if media_dir is not None
                else None,
            ).execute(
                task=task,
                candidate=candidate,
                seed=11,
                purpose="demo",
                evidence_dir=str(evidence),
                goal=spec["goal"],
            )
        except Exception as exc:  # an infrastructure failure is not a result
            outcomes[item_id] = DemoOutcome(
                item_id=item_id,
                status="attention",
                reason=f"{type(exc).__name__}: {exc}"[:400],
            )
            continue
        found = measure(item_id, spec, Path(execution.evidence_dir))
        outcome = DemoOutcome(
            item_id=item_id,
            status="passed" if found["passed"] else "failed",
            evidence=str(evidence),
            reason=None if found["passed"] else "the scripted run did not show the expected effect",
            details={
                "scripted": True,
                "outside_gate": True,
                "operation": spec["operation"],
                "expected": spec["expected"],
                "measured": found,
            },
        )
        outcome_path.write_text(
            json.dumps(outcome.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        outcomes[item_id] = outcome
    return outcomes
