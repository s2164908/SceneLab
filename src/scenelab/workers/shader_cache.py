"""The keyed shader-cache store: the shader-complete half of S3-B32's warm snapshot (05 §12.2).

Every job copies the template into a fresh workspace without a ``Library`` (``unity_cli.prepare_workspace``), so the editor
compiles every shader variant it needs on first use and caches it in the workspace's ``Library/ShaderCache``. The first
PlayMode launch's capture warm-up alone compiles five variants (URP Lit, SSAO, builtin extra, ShadowProbe, Unlit): about
3 s, and an unstaged job's build launch compiles about 330 more (``artifacts/first-launch-r1/``). The later launches of
the same job reuse them, and so does a workspace seeded with that cache: the same compiled programs, so the renders are
byte-identical.

The store keeps one cache per key, read-only, with the sha256 of its manifest:

* **Key**: the Unity version and graphics API (the runtime lock), the workspace's template hash as the first launch sees it
  (``template_sha256`` of the template with any staged bytes copied in, so a staged avatar has its own key), and the
  catalogue's hash (the bundle; one catalogue per family, so the family is in it). The scene is not in the key: a cache
  built from one scene of a catalogue serves its other scenes (``artifacts/shader-cache-r1/``).
* **Build once**: the first job of a key that passes publishes its workspace's cache (``publish``); later jobs of the key
  are seeded from it before their first launch (``lookup`` and ``seed``). An entry is never rewritten.
* **Never a failure**: a missing key, an entry whose files no longer match its manifest, or a store that cannot be read
  or written leaves the job as it was before the store existed: it compiles. Unity checks every cached program against
  its shader's hash, so a cache that no longer matches only costs a recompile.

The store lives with the admitted assets on the second disk (``/data/scenelab-assets/shader-cache``;
``SCENELAB_SHADER_CACHE_STORE`` overrides it). Layout: ``<store>/<key_id>/entry.json`` (schema, key, ``cache_sha256``, the
file manifest, where it was built from), ``ShaderCache/`` and ``ShaderCache.db``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import canonical_json_bytes, sha256_hex
from scenelab.contracts.v2.runtime_lock import SHADER_CACHE_SCHEMA, shader_cache_key_id

SCHEMA_VERSION: Final = SHADER_CACHE_SCHEMA
CACHE_PATHS: Final = ("ShaderCache", "ShaderCache.db")  # under Library/
DEFAULT_STORE: Final = Path("/data/scenelab-assets/shader-cache")


def store_root() -> Path:
    override = os.environ.get("SCENELAB_SHADER_CACHE_STORE")
    return Path(override) if override else DEFAULT_STORE


@dataclass(frozen=True)
class CacheKey:
    unity_version: str
    graphics_api: str
    template_sha256: str
    catalogue_sha256: str

    def as_json(self) -> dict[str, str]:
        return asdict(self)

    def key_id(self) -> str:
        # one formula for the store and the stage 3 lock (contracts.v2.runtime_lock pins entries by it)
        return shader_cache_key_id(self.as_json())


@dataclass(frozen=True)
class CacheEntry:
    path: Path
    key: CacheKey
    cache_sha256: str
    files: int
    bytes: int

    def as_json(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "key_id": self.key.key_id(),
            "cache_sha256": self.cache_sha256,
            "files": self.files,
            "bytes": self.bytes,
        }


def manifest(root: Path) -> list[dict[str, Any]]:
    """Every file of ``ShaderCache/`` and ``ShaderCache.db`` under ``root``: its path, size and sha256, sorted by path."""
    records = []
    for name in CACHE_PATHS:
        top = root / name
        paths = [top] if top.is_file() else sorted(p for p in top.rglob("*") if p.is_file())
        for path in paths:
            data = path.read_bytes()
            records.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
    return sorted(records, key=lambda r: r["path"])


def manifest_sha256(records: list[dict[str, Any]]) -> str:
    return sha256_hex(canonical_json_bytes(records))


def lookup(key: CacheKey, root: Path | None = None) -> tuple[CacheEntry | None, str]:
    """The key's entry if it exists and its files still match its manifest; otherwise None and why."""
    path = (root or store_root()) / key.key_id()
    entry_file = path / "entry.json"
    if not entry_file.is_file():
        return None, "no entry for the key"
    try:
        entry = json.loads(entry_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"unreadable entry.json: {exc}"
    if entry.get("schema_version") != SCHEMA_VERSION or entry.get("key") != key.as_json():
        return None, "the entry was written for another key or schema"
    try:
        records = manifest(path)
    except OSError as exc:
        return None, f"unreadable entry files: {exc}"
    observed = manifest_sha256(records)
    if observed != entry.get("cache_sha256") or records != entry.get("manifest"):
        return (
            None,
            f"the entry's files do not match its manifest ({observed} against {entry.get('cache_sha256')})",
        )
    return CacheEntry(path, key, observed, len(records), sum(r["size"] for r in records)), "hit"


def _make_writable(tree: Path) -> None:
    for dirpath, _dirnames, filenames in os.walk(tree):
        os.chmod(dirpath, 0o755)
        for name in filenames:
            os.chmod(Path(dirpath) / name, 0o644)


def seed(entry: CacheEntry, workspace_root: Path) -> list[str]:
    """Copy the entry's cache into ``<workspace>/Library`` (writable, so the editor can add what it compiles). It refuses
    to overwrite: a workspace is seeded once, before its first launch."""
    library = workspace_root / "Library"
    library.mkdir(parents=True, exist_ok=True)
    seeded = []
    for name in CACHE_PATHS:
        source, target = entry.path / name, library / name
        if not source.exists():
            continue
        if target.exists():
            raise FileExistsError(
                f"{target} exists: a workspace is seeded once, before its first launch"
            )
        if source.is_dir():
            shutil.copytree(source, target, copy_function=shutil.copyfile)
            _make_writable(target)
        else:
            shutil.copyfile(source, target)
            os.chmod(target, 0o644)
        seeded.append(f"Library/{name}")
    return seeded


def publish(
    workspace_root: Path,
    key: CacheKey,
    root: Path | None = None,
    *,
    source: dict[str, Any] | None = None,
) -> tuple[CacheEntry | None, str]:
    """Store the workspace's shader cache under ``key`` unless the key already has an entry (which is never rewritten).
    The entry is written beside its final place and renamed into it, then made read-only."""
    store = root or store_root()
    existing, _ = lookup(key, store)
    if existing is not None:
        return existing, "the key already has an entry"
    if (store / key.key_id()).exists():
        return None, "the key's directory exists but is not a valid entry; left as it is"
    library = workspace_root / "Library"
    if not (library / "ShaderCache").is_dir():
        return None, "the workspace has no Library/ShaderCache"
    store.mkdir(parents=True, exist_ok=True)
    tmp = store / f".tmp-{key.key_id()}-{uuid.uuid4().hex[:8]}"
    try:
        tmp.mkdir()
        for name in CACHE_PATHS:
            source_path = library / name
            if source_path.is_dir():
                shutil.copytree(source_path, tmp / name, copy_function=shutil.copyfile)
            elif source_path.is_file():
                shutil.copyfile(source_path, tmp / name)
        records = manifest(tmp)
        digest = manifest_sha256(records)
        entry = {
            "schema_version": SCHEMA_VERSION,
            "key": key.as_json(),
            "key_id": key.key_id(),
            "cache_sha256": digest,
            "manifest": records,
            "built_from": source or {},
            "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        (tmp / "entry.json").write_text(
            json.dumps(entry, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        for dirpath, _, filenames in os.walk(tmp):
            for name in filenames:
                os.chmod(Path(dirpath) / name, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        os.rename(tmp, store / key.key_id())
    except OSError as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        return None, f"could not publish: {exc}"
    final = store / key.key_id()
    for dirpath, dirnames, _ in os.walk(final):
        for name in dirnames:
            os.chmod(Path(dirpath) / name, 0o555)
    os.chmod(final, 0o555)
    return CacheEntry(
        final, key, digest, len(records), sum(r["size"] for r in records)
    ), "published"
