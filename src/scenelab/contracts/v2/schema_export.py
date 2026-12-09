"""Generate ``schemas/v2/*.json`` from the v2 Pydantic contracts.

The C# SceneSpec v2 DTO (S3-B23) follows these schemas field for field.  ``index.json`` records the
SHA-256 of each schema file and of the whole set, as ``schemas/v1/index.json`` does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.v2 import (
    blame,
    catalogue,
    diffengine,
    episode,
    errors,
    gates,
    goal,
    ledger,
    patch,
    runtime_lock,
    scene,
    study3,
    writemap,
)
from scenelab.contracts.v2.common import SCHEMA_VERSION_V2
from scenelab.paths import repo_root
from scenelab.verify_v2 import traces

TOP_LEVEL_CONTRACTS: dict[str, type[BaseModel]] = {
    "SceneSpec": scene.SceneSpec,
    "GoalSpec": goal.GoalSpec,
    "ScenePatch": patch.ScenePatch,
    "Catalogue": catalogue.Catalogue,
    "RoleWriteMap": writemap.RoleWriteMap,
    "PatchRejection": errors.PatchRejection,
    "LedgerFinding": ledger.LedgerFinding,
    "GateReport": gates.GateReport,
    "EpisodeProtocolV2": episode.EpisodeProtocolV2,
    "EpisodeInputsV2": episode.EpisodeInputsV2,
    # Episode traces the v2 verifier reads (S3-B10); the builder writes them (S3-B27).
    "TraceHeader": traces.TraceHeader,
    "ObjectSample": traces.ObjectSample,
    "NavSample": traces.NavSample,
    "LightSample": traces.LightSample,
    # Study 3 (S3-B37): the 3a need, the arms' replies and the survey; the 3b fragment, its record
    # and the retrieval contracts.
    "AssetNeed": study3.AssetNeed,
    "AssetProposal": study3.AssetProposal,
    "PlainProposal": study3.PlainProposal,
    "SurveyReport": study3.SurveyReport,
    "ExemplarFragment": study3.ExemplarFragment,
    "TemplateRecord": study3.TemplateRecord,
    "TemplateQuery": study3.TemplateQuery,
    "TemplateRetrieval": study3.TemplateRetrieval,
    # The stage 3 runtime lock (S3-B32): written at the G1c and G3 freezes, config/runtime.v2.lock.json.
    "RuntimeLockV2": runtime_lock.RuntimeLockV2,
}


def _tables() -> dict[str, Any]:
    """The data tables published beside the schemas (S3-B08 write maps; S3-B09 event and blame
    tables).  Placeholders ``<k>`` (object), ``<r>`` (robot), ``<l>`` (light), ``<f>`` (feature)
    and ``<subject>`` stand for ids in the blame map's pointer hints."""
    hint_templates = {
        kind.value: blame.pointer_hints(
            blame.FindingRef(
                kind,
                robot_id="<r>",
                object_id="<k>",
                light_id="<l>" if kind is not blame.FindingKind.LIGHT_POSE else None,
                feature_id="<f>",
                subject_pointer="<subject>",
            )
        )
        for kind in blame.FindingKind
    }
    hint_templates["light_pose_light"] = blame.pointer_hints(
        blame.FindingRef(blame.FindingKind.LIGHT_POSE, light_id="<l>")
    )
    return {
        "rolewritemaps": {
            k: v.model_dump(mode="json") for k, v in sorted(writemap.WRITE_MAPS.items())
        },
        "events": {
            "schema_version": SCHEMA_VERSION_V2,
            "events": {
                ev.value: {
                    "rechecks": list(rule.rechecks),
                    "hy_notifies": list(rule.hy_notifies),
                    "domain": blame.EVENT_DOMAIN[ev],
                }
                for ev, rule in diffengine.EVENT_TABLE.items()
            },
            "near_corridor_m": diffengine.NEAR_CORRIDOR_M,
            "global_domains": sorted(blame.GLOBAL_DOMAINS),
            "gate_domains": {g: sorted(d) for g, d in sorted(blame.GATE_DOMAINS.items())},
        },
        "blame": {
            "schema_version": SCHEMA_VERSION_V2,
            "routing_rule": (
                "a finding goes to each role that owns, under the organisation's RoleWriteMap with "
                "zone- or object-scoped resolution, a prefix of one of its pointer hints"
            ),
            "pointer_hints": hint_templates,
        },
    }


def schemas_v2_dir() -> Path:
    return repo_root() / "schemas" / "v2"


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://scenelab.invalid/schemas/v2/{model.__name__}.json"
    return schema


def _write(path: Path, data: Any) -> None:
    # Bytes, not write_text: the schema set feeds pinned hashes and must stay LF on every platform.
    path.write_bytes(
        (json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    )


def export_schemas_v2(out_dir: Path | None = None) -> dict[str, str]:
    out = out_dir or schemas_v2_dir()
    out.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name, model in sorted(TOP_LEVEL_CONTRACTS.items()):
        data = canonical_json_bytes(schema_for(model))
        hashes[name] = sha256_hex(data)
        _write(out / f"{name}.json", json.loads(data))
    # The data tables (write maps, event and blame tables) are published beside the schemas.
    for name, data in _tables().items():
        _write(out / f"{name}.json", data)
        hashes[name] = sha256_hex(canonical_json_bytes(data))
    set_hash = sha256_hex(canonical_json_bytes(hashes))
    _write(
        out / "index.json",
        {"schema_version": SCHEMA_VERSION_V2, "schemas": hashes, "set_sha256": set_hash},
    )
    return {**hashes, "__set__": set_hash}


def check_schemas_v2_current(out_dir: Path | None = None) -> list[str]:
    out = out_dir or schemas_v2_dir()
    stale: list[str] = []
    for name, model in TOP_LEVEL_CONTRACTS.items():
        path = out / f"{name}.json"
        if not path.is_file() or canonical_json_bytes(
            json.loads(path.read_text())
        ) != canonical_json_bytes(schema_for(model)):
            stale.append(f"v2/{name}")
    for name, data in _tables().items():
        path = out / f"{name}.json"
        if not path.is_file() or canonical_json_bytes(
            json.loads(path.read_text())
        ) != canonical_json_bytes(data):
            stale.append(f"v2/{name}")
    return stale
