"""Write or check the stage 3 runtime lock, ``config/runtime.v2.lock.json`` (S3-B32; ``contracts.v2.runtime_lock``).

    uv run --frozen python scripts/write_runtime_v2_lock.py --check                 # the lock matches the worker, template and store?
    uv run --frozen python scripts/write_runtime_v2_lock.py --write --gate G1c      # at a freeze only

The lock is built from the stage 2 lock's worker facts (``config/runtime.lock.json``, verified before every job and never
edited: the held-out pilot pins it), ``UnityProjectV2``'s template and packages-lock hashes, and the shader-cache store's
usable entries for that template (``workers.runtime_v2.build_runtime_v2_lock``). ``--write`` needs ``--gate``: the lock is
written at the G1c and G3 freezes, not before. ``--check`` compares the committed lock with one built now (the ``gate``
label aside) and exits 1 on any difference or when no lock has been written yet. ``--verify-runtime`` also checks the
worker against the lock (``verify_runtime_v2``: the editor's bytes and version, the host, the template).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scenelab.cli import emit
from scenelab.contracts.v2.runtime_lock import LOCK_PATH
from scenelab.paths import repo_root
from scenelab.workers import shader_cache
from scenelab.workers.runtime import load_runtime_lock
from scenelab.workers.runtime_v2 import (
    build_runtime_v2_lock,
    load_runtime_v2_lock,
    verify_runtime_v2,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--gate", choices=("G1c", "G2a", "G2b", "G3"), default=None)
    parser.add_argument(
        "--runtime-lock", type=Path, default=None, help="default config/runtime.lock.json"
    )
    parser.add_argument("--store", type=Path, default=None, help="default the shader-cache store")
    parser.add_argument("--out", type=Path, default=None, help=f"default {LOCK_PATH}")
    parser.add_argument("--repo", type=Path, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--verify-runtime", action="store_true")
    args = parser.parse_args(argv)
    repo = args.repo or repo_root()
    out = args.out or repo / LOCK_PATH
    runtime = load_runtime_lock(args.runtime_lock or repo / "config" / "runtime.lock.json")
    built = build_runtime_v2_lock(
        runtime, repo, args.store or shader_cache.store_root(), gate=args.gate
    )
    if args.write:
        if args.gate is None:
            emit({"error": "--write needs --gate: the lock is written at the G1c and G3 freezes"})
            return 2
        out.write_text(
            json.dumps(built.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        emit(
            {
                "written": str(out),
                "sha256": built.sha256(),
                "shader_caches": len(built.shader_caches),
            }
        )
        return 0
    if not out.is_file():
        emit({"ok": False, "error": f"no {out.name} yet: it is written at the G1c and G3 freezes"})
        return 1
    committed = load_runtime_v2_lock(out)
    now = built.model_dump(mode="json")
    then = committed.model_dump(mode="json")
    differs = sorted(k for k in now if k != "gate" and now[k] != then.get(k))
    result: dict[str, object] = {"ok": not differs, "lock": str(out), "differs": differs}
    if args.verify_runtime:
        verification = verify_runtime_v2(committed, repo)
        result["runtime_valid"] = verification.valid
        result["runtime_failed"] = [c.name for c in verification.checks if not c.passed]
        result["ok"] = bool(result["ok"]) and verification.valid
    emit(result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
