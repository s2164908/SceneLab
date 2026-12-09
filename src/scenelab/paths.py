"""Repository-relative locations (config, schemas, fixtures, prompts, artifacts).

The prototype runs from a source checkout (``uv run ...``); ``SCENELAB_HOME`` overrides the
discovered root for operators who install elsewhere.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def repo_root() -> Path:
    override = os.environ.get("SCENELAB_HOME")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").is_file() and (parent / "plan.md").exists():
            return parent
    # src layout fallback: src/scenelab/paths.py -> repo root is parents[2]
    return here.parents[2]


def config_dir() -> Path:
    return repo_root() / "config"


def schemas_dir() -> Path:
    return repo_root() / "schemas" / "v1"


def fixtures_dir() -> Path:
    return repo_root() / "fixtures"


def prompts_dir() -> Path:
    return repo_root() / "prompts"


def artifacts_dir() -> Path:
    return repo_root() / "artifacts"


def var_dir() -> Path:
    """Local mutable runtime state (artifact store, workspaces); git-ignored."""
    return Path(os.environ.get("SCENELAB_VAR_DIR", repo_root() / "var")).resolve()


def dotnet_wrapper() -> Path:
    """The ``scripts/dotnet.sh`` wrapper that runs the repo-local .NET SDK with repo-local caches."""
    return repo_root() / "scripts" / "dotnet.sh"
