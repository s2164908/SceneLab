"""Real-run byte mutations for the adversarial closure of plan section 2.

A *forgery* takes a retained, passing evidence directory and changes it the way an adversarial
candidate or a defective build would, then re-derives every hash so that the integrity layer
cannot reject it on bookkeeping alone.  The case is *closed* only when the verifier fails the
forged bundle.  This replaces flag-echo fixtures: nothing here reads a "this is an attack" hint.
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.stage31.controls import derive_control_scene
from scenelab.stage31.core import Candidate, Verification

Document = MutableMapping[str, Any]


@dataclass
class Bundle:
    """A mutable copy of one evidence directory, parsed."""

    root: Path
    job: Document
    scene: Document
    goal: Document | None
    manifest: Document
    receipt: Document
    summary: Document

    def path(self, relative: str) -> Path:
        return self.root / relative

    def read_json(self, relative: str) -> Document:
        value = loads_strict(self.path(relative).read_bytes())
        if not isinstance(value, dict):
            raise ValueError(f"{relative} is not an object")
        return value

    def write_json(self, relative: str, value: Mapping[str, Any]) -> None:
        self.path(relative).write_text(
            json.dumps(value, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )


def open_bundle(source: Path, workspace: Path) -> Bundle:
    root = workspace / "bundle"
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(source, root, ignore=shutil.ignore_patterns("*.log", "*.xml"))
    job = loads_strict((root / "job.json").read_bytes())
    return Bundle(
        root=root,
        job=job,
        scene=job["scene"],
        goal=job.get("goal"),
        manifest=loads_strict((root / "build_manifest.json").read_bytes()),
        receipt=loads_strict((root / "build_receipt.json").read_bytes()),
        summary=loads_strict((root / "summary.json").read_bytes()),
    )


def align_prompt(bundle: Bundle, task: Any) -> None:
    """Point a retained bundle's goal at the task's current prompt hash.

    Retained artifacts predate later prompt rewordings (a prompt now states every number its
    truth pins).  Nothing in the bytes depends on the wording, so the hash is re-pointed; the
    forgeries still change what matters.
    """
    prompt_sha = getattr(task, "prompt_sha256", None)
    if prompt_sha is None:
        return
    if bundle.goal is not None:
        bundle.goal["prompt_sha256"] = prompt_sha
    bundle.job["prompt_sha256"] = prompt_sha


def reseal(bundle: Bundle) -> Candidate:
    """Make job, manifests and receipts agree with the (possibly mutated) scene and goal."""
    scene = bundle.scene
    goal = bundle.goal
    goal_sha = hash_json(goal) if goal is not None else None
    if goal is not None:
        scene["goal_sha256"] = goal_sha
        bundle.job["goal"] = goal
    scene_sha = hash_json(scene)
    bundle.job["scene"] = scene
    bundle.job["scene_sha256"] = scene_sha
    bundle.manifest["spec_sha256"] = scene_sha
    bundle.manifest["goal_sha256"] = goal_sha
    bundle.receipt["spec_sha256"] = scene_sha
    bundle.receipt["goal_sha256"] = goal_sha
    capability = int(scene["capability"])
    if capability in {5, 6, 7, 8, 9}:
        control = derive_control_scene(scene, capability)
        bundle.job["control_scene"] = control
        bundle.manifest["control_spec_sha256"] = hash_json(control)
    if capability == 7 and "forced_entry_scene" in bundle.job:
        from scenelab.stage31.controls import derive_forced_entry_scene

        forced = derive_forced_entry_scene(scene)
        bundle.job["forced_entry_scene"] = forced
        bundle.manifest["forced_entry_spec_sha256"] = hash_json(forced)
    bundle.write_json("job.json", bundle.job)
    bundle.write_json("build_manifest.json", bundle.manifest)
    bundle.write_json("build_receipt.json", bundle.receipt)
    return Candidate(candidate_id=str(bundle.job["candidate_id"]), scene=scene)


Mutator = Callable[[Bundle], None]


@dataclass(frozen=True)
class Case:
    """One adversarial case from plan section 2, bound to a retained passing artifact."""

    case_id: str
    capability: int
    description: str
    mutate: Mutator


def run_case(
    case: Case, source: Path, task: Any, verify: Callable[..., Verification]
) -> Verification:
    with tempfile.TemporaryDirectory(prefix="s31-mutation-") as workspace:
        bundle = open_bundle(source, Path(workspace))
        align_prompt(bundle, task)
        case.mutate(bundle)
        candidate = reseal(bundle)
        return verify(
            task=task,
            candidate=candidate,
            evidence_dir=bundle.root,
            summary=bundle.summary,
            goal=bundle.goal,
        )


def baseline(source: Path, task: Any, verify: Callable[..., Verification]) -> Verification:
    with tempfile.TemporaryDirectory(prefix="s31-mutation-") as workspace:
        bundle = open_bundle(source, Path(workspace))
        align_prompt(bundle, task)
        candidate = reseal(bundle)
        return verify(
            task=task,
            candidate=candidate,
            evidence_dir=bundle.root,
            summary=bundle.summary,
            goal=bundle.goal,
        )


# --------------------------------------------------------------------------- helpers


def edit_telemetry(
    bundle: Bundle,
    edit: Callable[[list[dict[str, str]]], None],
    *,
    control: bool = False,
    subdir: str | None = None,
) -> None:
    import csv

    prefix = subdir if subdir is not None else ("control" if control else "")
    path = bundle.path((prefix + "/" if prefix else "") + "telemetry/actors.csv")
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or ())
        rows = list(reader)
    edit(rows)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def edit_jsonl(bundle: Bundle, relative: str, edit: Callable[[list[dict[str, Any]]], None]) -> None:
    path = bundle.path(relative)
    records = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    edit(records)
    path.write_text(
        "".join(json.dumps(record, separators=(",", ":")) + "\n" for record in records),
        encoding="utf-8",
    )


def body(bundle: Bundle, body_id: str) -> Document:
    for item in bundle.scene["bodies"]:
        if item["body_id"] == body_id:
            return item
    raise KeyError(body_id)


def manifest_body(bundle: Bundle, body_id: str) -> Document:
    for item in bundle.manifest["bodies"]:
        if item["id"] == body_id:
            return item
    raise KeyError(body_id)


def copy_scene(bundle: Bundle) -> Document:
    return copy.deepcopy(dict(bundle.scene))


__all__ = [
    "Bundle",
    "Case",
    "Mutator",
    "baseline",
    "body",
    "copy_scene",
    "edit_jsonl",
    "edit_telemetry",
    "manifest_body",
    "open_bundle",
    "reseal",
    "run_case",
]
