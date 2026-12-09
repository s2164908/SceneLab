"""The shader-cache store's entries (S3-B32): what each key holds, and whether its files still match its manifest.

    uv run --frozen python scripts/shader_cache_store.py list     # every entry: key, cache_sha256, files, where it was built from
    uv run --frozen python scripts/shader_cache_store.py verify   # exit 1 if an entry's files no longer match its manifest

``--store`` overrides the store (default ``SCENELAB_SHADER_CACHE_STORE`` or ``/data/scenelab-assets/shader-cache``). The
``cache_sha256`` values are what a stage 3 lock would pin (``artifacts/shader-cache-r1/README.md``, "The lock").
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from scenelab.cli import emit
from scenelab.workers import shader_cache


def entries(store: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for directory in (
        sorted(p for p in store.iterdir() if p.is_dir() and not p.name.startswith("."))
        if store.is_dir()
        else []
    ):
        record: dict[str, Any] = {"key_id": directory.name}
        try:
            entry = json.loads((directory / "entry.json").read_text(encoding="utf-8"))
            key = shader_cache.CacheKey(**entry["key"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
            out.append({**record, "ok": False, "reason": f"unreadable entry: {exc}"})
            continue
        found, reason = shader_cache.lookup(key, store)
        out.append(
            {
                **record,
                "key": key.as_json(),
                "cache_sha256": entry.get("cache_sha256"),
                "files": len(entry.get("manifest", [])),
                "built_from": entry.get("built_from"),
                "built_at": entry.get("built_at"),
                "ok": found is not None and key.key_id() == directory.name,
                "reason": reason
                if key.key_id() == directory.name
                else "the directory is not named for its key",
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("list", "verify"))
    parser.add_argument("--store", type=Path, default=None)
    args = parser.parse_args(argv)
    store = args.store or shader_cache.store_root()
    found = entries(store)
    emit({"store": str(store), "entries": found})
    return 1 if args.command == "verify" and not all(e["ok"] for e in found) else 0


if __name__ == "__main__":
    raise SystemExit(main())
