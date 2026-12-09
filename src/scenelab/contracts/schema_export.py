"""Generate ``schemas/v1/*.json`` from the Pydantic contracts.

The C# DTOs (``UnityProject/Assets/SceneLab``) must match these schemas field-for-field.  An
``index.json`` records the SHA-256 of each schema file and of the whole set so a handoff or a
runtime lock can pin the exact contract version.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from scenelab.contracts import agents, episode, errors, events, evidence, goals, runs, scene
from scenelab.contracts.common import SCHEMA_VERSION, canonical_json_bytes, sha256_hex
from scenelab.paths import schemas_dir

# Name -> model.  These are the wire-level / stored contracts; internal helpers are not exported.
TOP_LEVEL_CONTRACTS: dict[str, type[BaseModel]] = {
    # scene / goal / episode
    "SceneSpec": scene.SceneSpec,
    "ScenePatch": scene.ScenePatch,
    "GoalSpec": goals.GoalSpec,
    "EpisodeProtocol": episode.EpisodeProtocol,
    "EpisodeInputs": episode.EpisodeInputs,
    # execution and evidence
    "ExecutionJob": evidence.ExecutionJob,
    "EvidenceManifest": evidence.EvidenceManifest,
    "ErrorEvidence": evidence.ErrorEvidence,
    "HardGateReport": evidence.HardGateReport,
    "VisualGateReport": evidence.VisualGateReport,
    "NumericMetrics": evidence.NumericMetrics,
    "SceneInspection": evidence.SceneInspection,
    "CaptureProfile": evidence.CaptureProfile,
    # agents
    "InvocationContext": agents.InvocationContext,
    "ImplementationPlan": agents.ImplementationPlan,
    "MutationProposal": agents.MutationProposal,
    "Critique": agents.Critique,
    "CritiqueDraft": agents.CritiqueDraft,
    "GoalDraft": agents.GoalDraft,
    "ImplementationDraft": agents.ImplementationDraft,
    "PairwiseJudgement": agents.PairwiseJudgement,
    "SearchQuery": agents.SearchQuery,
    "SearchResult": agents.SearchResult,
    "ComparisonRecord": agents.ComparisonRecord,
    "RankingDecision": agents.RankingDecision,
    "MetaReviewDecision": agents.MetaReviewDecision,
    "ModelQuote": agents.ModelQuote,
    "ModelResponse": agents.ModelResponse,
    # runs / API
    "RunRequest": runs.RunRequest,
    "BudgetLimits": runs.BudgetLimits,
    "RunView": runs.RunView,
    "CandidateView": runs.CandidateView,
    "JobLease": runs.JobLease,
    "JobView": runs.JobView,
    "UploadRequest": runs.UploadRequest,
    "UploadPermit": runs.UploadPermit,
    "CandidatePermit": runs.CandidatePermit,
    "InvocationPermit": runs.InvocationPermit,
    "ExecutionPermit": runs.ExecutionPermit,
    "TaskView": runs.TaskView,
    "RunResult": runs.RunResult,
    "EventView": events.EventView,
    "ErrorEnvelope": errors.ErrorEnvelope,
}


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://scenelab.invalid/schemas/v1/{model.__name__}.json"
    return schema


def export_schemas(out_dir: Path | None = None) -> dict[str, str]:
    """Write every schema plus ``index.json``; return ``{name: sha256}`` (and ``__set__``)."""
    out = out_dir or schemas_dir()
    out.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name, model in sorted(TOP_LEVEL_CONTRACTS.items()):
        data = canonical_json_bytes(schema_for(model))
        hashes[name] = sha256_hex(data)
        (out / f"{name}.json").write_bytes(
            json.dumps(json.loads(data), indent=2, sort_keys=True, ensure_ascii=False).encode()
            + b"\n"
        )
    set_hash = sha256_hex(canonical_json_bytes(hashes))
    index = {"schema_version": SCHEMA_VERSION, "schemas": hashes, "set_sha256": set_hash}
    # newline="\n": write_text would emit CRLF on Windows, and index.json feeds pinned hashes.
    (out / "index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", newline="\n"
    )
    return {**hashes, "__set__": set_hash}


def check_schemas_current(out_dir: Path | None = None) -> list[str]:
    """Return names whose committed schema differs from the current Pydantic contracts."""
    out = out_dir or schemas_dir()
    stale: list[str] = []
    for name, model in TOP_LEVEL_CONTRACTS.items():
        path = out / f"{name}.json"
        if not path.is_file():
            stale.append(name)
            continue
        on_disk = json.loads(path.read_text())
        if canonical_json_bytes(on_disk) != canonical_json_bytes(schema_for(model)):
            stale.append(name)
    return stale
