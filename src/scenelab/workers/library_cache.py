"""A hash-pinned warm Unity ``Library`` for ``UnityProjectV3`` (Stage 3.1 throughput).

Opening the copied project the first time imports every asset and compiles the V3 scripts: about 55 s of a
job's 100 s.  A primed ``Library`` seeded into the workspace before that first launch cuts the load to about
15 s.  Measured facts the design rests on (28 Oct 2026, ``docs/stage31/operations.md``):

* the ``Library`` is bound to the workspace's ABSOLUTE path (seeded into another path it is slower than cold),
  so the key names the path and the suite uses one fixed workspace path under the worker lock;
* an entry is made by a dedicated prime launch of the pristine template, never copied out of a job's workspace,
  so no job scene or episode state can leak into it;
* ``ShaderCache`` and ``ShaderCache.db`` are not part of an entry: they have their own pinned store.

An entry never changes.  ``lookup`` checks it against its manifest (``stat``: every file exists with its size;
``full``: every file's SHA-256); the manifest's hash is the entry's ``snapshot_sha256``, which a gate's runtime
lock pins (``warm_library_snapshots``).  A miss, a mismatch or an unpinned entry is never an error: the job
opens the project cold, and the summary says why.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final, Literal

from scenelab.contracts.common import canonical_json_bytes, sha256_hex

SCHEMA_VERSION: Final = "scenelab.stage31.warm-library/v1"
DEFAULT_STORE: Final = Path("/data/scenelab-assets/library-cache")
EXCLUDED_TOP_LEVEL: Final = (
    "ShaderCache",
    "ShaderCache.db",
)  # pinned separately (workers.shader_cache)
Verify = Literal["stat", "full"]


def store_root() -> Path:
    override = os.environ.get("SCENELAB_LIBRARY_CACHE_STORE")
    return Path(override) if override else DEFAULT_STORE


@dataclass(frozen=True)
class LibraryKey:
    unity_version: str
    graphics_api: str
    template_sha256: str
    packages_lock_sha256: str
    workspace_path: str

    def as_json(self) -> dict[str, str]:
        return asdict(self)

    def key_id(self) -> str:
        return sha256_hex(canonical_json_bytes(self.as_json()))[:32]

    def pin_key(self) -> dict[str, str]:
        """The key in the runtime lock's ``WarmLibraryPin`` shape (editor, graphics API, template, and a
        catalogue hash that folds in the package lock and the workspace path)."""
        return {
            "unity_version": self.unity_version,
            "graphics_api": self.graphics_api,
            "template_sha256": self.template_sha256,
            "catalogue_sha256": sha256_hex(
                canonical_json_bytes(
                    {
                        "warm_library": SCHEMA_VERSION,
                        "packages_lock_sha256": self.packages_lock_sha256,
                        "workspace_path": self.workspace_path,
                    }
                )
            ),
        }


@dataclass(frozen=True)
class LibraryEntry:
    path: Path
    key: LibraryKey
    snapshot_sha256: str
    files: int
    bytes: int

    @property
    def library(self) -> Path:
        return self.path / "Library"


def _library_files(root: Path) -> list[Path]:
    paths: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        if here == root:
            dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_TOP_LEVEL)
            filenames = [f for f in filenames if f not in EXCLUDED_TOP_LEVEL]
        else:
            dirnames.sort()
        for name in (*dirnames, *filenames):
            if (here / name).is_symlink():
                raise ValueError(f"{here / name}: a Library entry holds no symlinks")
        paths.extend(here / name for name in sorted(filenames))
    return paths


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest(root: Path, *, hashes: bool = True) -> list[dict[str, Any]]:
    """Every file of a Library (minus the shader caches): path, size and, when asked, sha256, sorted by path."""
    rows = []
    for path in _library_files(root):
        if path.is_symlink():
            raise ValueError(f"{path}: a Library entry holds no symlinks")
        row: dict[str, Any] = {
            "path": path.relative_to(root).as_posix(),
            "size": path.stat().st_size,
        }
        if hashes:
            row["sha256"] = _sha256_file(path)
        rows.append(row)
    return rows


def snapshot_sha256(records: list[dict[str, Any]]) -> str:
    return sha256_hex(canonical_json_bytes(records))


def lookup(
    key: LibraryKey, root: Path | None = None, *, verify: Verify = "stat"
) -> tuple[LibraryEntry | None, str]:
    """The key's entry if it exists and still matches its manifest; otherwise None and why."""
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
    declared = entry.get("manifest")
    if not isinstance(declared, list) or snapshot_sha256(declared) != entry.get("snapshot_sha256"):
        return None, "the entry's manifest does not match its recorded hash"
    library = path / "Library"
    try:
        observed = manifest(library, hashes=verify == "full")
    except (OSError, ValueError) as exc:
        return None, f"unreadable entry files: {exc}"
    expected = (
        declared
        if verify == "full"
        else [{"path": row["path"], "size": row["size"]} for row in declared]
    )
    if observed != expected:
        return None, f"the entry's files do not match its manifest ({verify} check)"
    return (
        LibraryEntry(
            path,
            key,
            str(entry["snapshot_sha256"]),
            len(declared),
            sum(int(row["size"]) for row in declared),
        ),
        "hit",
    )


def seed(entry: LibraryEntry, project: Path) -> None:
    """Copy the entry's Library into ``<project>/Library``; a project is seeded once, before its first launch.
    Plain copies (never links): the editor rewrites these files in place."""
    target = project / "Library"
    if target.exists():
        raise FileExistsError(
            f"{target} exists: a workspace is seeded once, before its first launch"
        )
    shutil.copytree(entry.library, target, copy_function=shutil.copyfile, symlinks=False)
    for dirpath, _dirnames, filenames in os.walk(target):
        os.chmod(dirpath, 0o755)
        for name in filenames:
            os.chmod(Path(dirpath) / name, 0o644)


def publish(
    library: Path,
    key: LibraryKey,
    root: Path | None = None,
    *,
    source: dict[str, Any] | None = None,
) -> tuple[LibraryEntry | None, str]:
    """Store a primed Library under ``key`` unless the key already has an entry (never rewritten)."""
    store = root or store_root()
    existing, _ = lookup(key, store, verify="stat")
    if existing is not None:
        return existing, "the key already has an entry"
    if (store / key.key_id()).exists():
        return None, "the key's directory exists but is not a valid entry; left as it is"
    if not library.is_dir():
        return None, f"{library} is not a Library directory"
    manifest(library, hashes=False)  # refuses a source holding symlinks before anything is copied
    store.mkdir(parents=True, exist_ok=True)
    tmp = store / f".tmp-{key.key_id()}-{uuid.uuid4().hex[:8]}"
    try:
        tmp.mkdir()
        shutil.copytree(
            library,
            tmp / "Library",
            copy_function=shutil.copyfile,
            symlinks=False,
            ignore=lambda directory, names: (
                [n for n in names if n in EXCLUDED_TOP_LEVEL] if Path(directory) == library else []
            ),
        )
        records = manifest(tmp / "Library")
        digest = snapshot_sha256(records)
        (tmp / "entry.json").write_text(
            json.dumps(
                {
                    "schema_version": SCHEMA_VERSION,
                    "key": key.as_json(),
                    "key_id": key.key_id(),
                    "snapshot_sha256": digest,
                    "files": len(records),
                    "bytes": sum(int(r["size"]) for r in records),
                    "manifest": records,
                    "built_from": source or {},
                },
                indent=0,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        os.rename(tmp, store / key.key_id())
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    found, reason = lookup(key, store, verify="stat")
    return found, reason


def pins(
    store: Path, *, unity_version: str, graphics_api: str, template_sha256: str
) -> list[dict[str, Any]]:
    """The store's valid entries for this editor, graphics API and template, in ``WarmLibraryPin`` shape."""
    out = []
    for directory in sorted(store.iterdir()) if store.is_dir() else []:
        entry_file = directory / "entry.json"
        if directory.name.startswith(".") or not entry_file.is_file():
            continue
        entry = json.loads(entry_file.read_text(encoding="utf-8"))
        key = LibraryKey(**entry["key"])
        if (key.unity_version, key.graphics_api, key.template_sha256) != (
            unity_version,
            graphics_api,
            template_sha256,
        ):
            continue
        found, _ = lookup(key, store, verify="full")
        if found is None:
            continue  # a damaged entry is never pinned
        out.append(
            {
                "key_id": key.key_id(),
                "key": key.pin_key(),
                "snapshot_sha256": found.snapshot_sha256,
            }
        )
    return sorted(out, key=lambda pin: pin["key_id"])


__all__ = [
    "DEFAULT_STORE",
    "LibraryEntry",
    "LibraryKey",
    "lookup",
    "manifest",
    "pins",
    "publish",
    "seed",
    "snapshot_sha256",
    "store_root",
]
