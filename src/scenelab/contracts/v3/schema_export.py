"""Export schemas/v3 from the Stage 3.1 Pydantic contracts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.v3.goal import GoalSpecV3
from scenelab.contracts.v3.hazards import HazardSet
from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.contracts.v3.truth import TaskTruthV3
from scenelab.paths import repo_root

SCHEMAS_V3: dict[str, type[BaseModel]] = {
    "GoalSpecV3": GoalSpecV3,
    "HazardSetV3": HazardSet,
    "SceneSpecV3": SceneSpecV3,
    "TaskTruthV3": TaskTruthV3,
}


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["$id"] = f"https://scenelab.invalid/schemas/v3/{model.__name__}.json"
    return schema


def default_v3_dir() -> Path:
    return repo_root() / "schemas" / "v3"


def export_schemas_v3(out_dir: Path | None = None) -> dict[str, str]:
    out = out_dir or default_v3_dir()
    out.mkdir(parents=True, exist_ok=True)
    hashes: dict[str, str] = {}
    for name, model in sorted(SCHEMAS_V3.items()):
        data = canonical_json_bytes(schema_for(model))
        hashes[name] = sha256_hex(data)
        (out / f"{name}.json").write_bytes(
            json.dumps(json.loads(data), indent=2, sort_keys=True).encode() + b"\n"
        )
    set_hash = sha256_hex(canonical_json_bytes(hashes))
    index = {"schema_version": "3.0", "schemas": hashes, "set_sha256": set_hash}
    (out / "index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {**hashes, "__set__": set_hash}


def check_schemas_v3_current(out_dir: Path | None = None) -> list[str]:
    out = out_dir or default_v3_dir()
    stale: list[str] = []
    for name, model in SCHEMAS_V3.items():
        path = out / f"{name}.json"
        if not path.is_file():
            stale.append(name)
            continue
        if canonical_json_bytes(json.loads(path.read_text())) != canonical_json_bytes(
            schema_for(model)
        ):
            stale.append(name)
    return stale


__all__ = [
    "SCHEMAS_V3",
    "check_schemas_v3_current",
    "default_v3_dir",
    "export_schemas_v3",
    "schema_for",
]
