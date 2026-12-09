"""Write or check ``config/runtime.v3.lock.json`` for the V3 Unity template.

    uv run --frozen python scripts/write_runtime_v3_lock.py --check
    uv run --frozen python scripts/write_runtime_v3_lock.py --write --gate RC0

The lock is absent during development and written at the RC0/RC2 freezes only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scenelab.contracts.common import loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.runtime_lock_v3 import (
    LOCK_PATH,
    RuntimeLockV3,
    build_runtime_v3_lock,
)
from scenelab.workers import shader_cache
from scenelab.workers.runtime import load_runtime_lock


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--gate", choices=("RC0", "RC2"), default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument(
        "--library-store",
        default=None,
        help="pin the warm-Library entries of this tree found in this store (default: not pinned)",
    )
    parser.add_argument("--repo", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    repo = repo_root() if args.repo is None else Path(args.repo)
    out = repo / (args.out or LOCK_PATH)
    try:
        built = build_runtime_v3_lock(
            load_runtime_lock(repo / "config" / "runtime.lock.json"),
            repo,
            shader_cache.store_root(),
            gate=args.gate,
            library_store=Path(args.library_store) if args.library_store else None,
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    if args.write:
        if args.gate is None:
            print(json.dumps({"ok": False, "error": "--write needs --gate RC0 or --gate RC2"}))
            return 2
        if not built.shader_caches:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": "an RC0/RC2 V3 lock needs at least one verified shader-cache pin",
                    }
                )
            )
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(built.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps({"written": str(out), "sha256": built.sha256()}))
        return 0
    if not out.is_file():
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"no {out.name} yet: it is written at RC0 and RC2 only",
                }
            )
        )
        return 1
    committed = RuntimeLockV3.model_validate(loads_strict(out.read_bytes()))
    then = committed.model_dump(mode="json")
    now = built.model_dump(mode="json")
    differs = sorted(key for key in now if key != "gate" and now[key] != then.get(key))
    print(json.dumps({"ok": not differs, "differs": differs, "lock": str(out)}, indent=2))
    return 0 if not differs else 1


if __name__ == "__main__":
    sys.exit(main())
