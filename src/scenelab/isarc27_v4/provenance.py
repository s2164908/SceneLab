"""Which scenelab (and so which verifier) a v4 tool ran with.

Records the package file, the checkout it sits in, the ``repo_root()`` the executor and envelopes are read from
(it can differ from the package's checkout under ``SCENELAB_HOME``), the checkout HEAD, the committed trees of
``verify_v3``, ``src/scenelab`` and ``config``, and whether the working tree of the code that decides a verdict
is dirty.  Any git field that cannot be read is ``None``; the runner refuses to launch on that.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import scenelab
from scenelab.paths import repo_root

# The working-tree paths whose uncommitted changes would change a verdict or the runtime.
DIRTY_PATHS = ("src", "scripts", "config", "UnityProjectV3")


def _run(root: Path, *args: str) -> str | None:
    """Stripped stdout of ``git -C root args`` (empty string when git printed nothing); None when git fails."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return done.stdout.strip()


def _git(root: Path, *args: str) -> str | None:
    return _run(root, *args) or None


def _is_dirty(root: Path) -> bool | None:
    """True when ``git status --porcelain`` of the code paths is non-empty; None when git fails."""
    top = _git(root, "rev-parse", "--show-toplevel")
    if top is None:
        return None
    status = _run(Path(top), "status", "--porcelain", "--", *DIRTY_PATHS)
    return None if status is None else bool(status)


def provenance(script: str | Path) -> dict[str, Any]:
    package_file = Path(scenelab.__file__).resolve()
    here = package_file.parent
    root = repo_root().resolve()
    dirty_here, dirty_root = _is_dirty(here), _is_dirty(root)
    dirty: bool | None
    if dirty_here is None or dirty_root is None:
        dirty = None
    else:
        dirty = dirty_here or dirty_root
    return {
        "scenelab_file": str(package_file),
        "script": str(Path(script).resolve()),
        "repo_root": str(root),
        "git_head": _git(here, "rev-parse", "HEAD"),
        "verify_v3_tree": _git(here, "rev-parse", "HEAD:src/scenelab/verify_v3"),
        "scenelab_tree": _git(here, "rev-parse", "HEAD:src/scenelab"),
        "config_tree": _git(here, "rev-parse", "HEAD:config"),
        "dirty": dirty,
    }
