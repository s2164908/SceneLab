"""The small set of an evidence directory, copied to two disks every night (S3-B11, OD-9, F1).

The held-out pilot's and the DEC-9 re-run's raw run workspaces are about 2 GB a run and have one copy,
under ``/data/scenelab-evidence``; the operator accepted that under RK13 (2026-10-16). What can be
kept twice is small, and this module keeps it on **two** places on the worker: the mirror on ``/data``
and a directory on the system disk, which is another device:

* the evidence directory's top-level records: ``ledger.jsonl``, ``runs.csv``, ``summary.json``,
  ``summary.md`` and ``benchmark.log``;
* every ``*.json``, ``*.csv`` and ``*.xml`` file under ``workspaces/``, the per-job receipts, gate
  reports, test results and telemetry (the frames, the logs and the content-addressed store are not);
* ``workspace-hashes.jsonl``, a list of the size and sha256 of **every** file under ``workspaces/``, so
  a lost or damaged raw file is known to have existed and what it held.

**The held-out pilot is blind.** Nothing here opens a file to read what it says. Files are chosen by
their path, copied as bytes and checked by sha256; no content is parsed, printed, logged or
summarised, and the records name files and counts only. A test pins that a sentinel in a ledger never
reaches a record.

Nothing is ever deleted from a copy. The hash list is rewritten each night, but a path that vanishes or
whose hash changes is first written to ``changes.jsonl`` in both copies. Hashes of unchanged files are
reused from the previous list (same size and modification time), so a night after the first reads only
what is new. ``restore_test`` restores each copy into a fresh directory and checks it against the bytes
in the copy, the manifest written at copy time and the hash list, by hash only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from scenelab.ops.mirror import append_log, tree_digest

TOP_LEVEL = ("ledger.jsonl", "runs.csv", "summary.json", "summary.md", "benchmark.log")
RECORD_SUFFIXES = (".json", ".csv", ".xml")
WORKSPACES = "workspaces"
HASH_LIST = "workspace-hashes.jsonl"
MANIFEST = "small-set-manifest.json"
CHANGES = "changes.jsonl"
COPY_DIR = "small-sets"  # under the mirror root
RESERVED_NAMES = (".", "..", "postgres", COPY_DIR)
BLOCK = 1 << 20
COPY_TRIES = 3


def parse_small_sets(values: Sequence[str]) -> dict[str, Path]:
    """``NAME=PATH`` pairs, PATH an evidence directory; a name is a single path segment."""
    roots: dict[str, Path] = {}
    for value in values:
        name, sep, path = value.partition("=")
        if not sep or not name or "/" in name or name in RESERVED_NAMES or not path:
            raise ValueError(f"--small-set must be NAME=PATH with a plain name, got {value!r}")
        if name in roots:
            raise ValueError(f"--small-set {name} is given twice")
        roots[name] = Path(path).expanduser()
    return roots


def _stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def device_of(path: Path) -> int:
    """The device a path is on (its nearest existing parent, for a directory not made yet)."""
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return os.stat(probe).st_dev


def small_files(root: Path) -> list[str]:
    """Relative paths of the small set, chosen by name and suffix alone (nothing is opened)."""
    chosen = [name for name in TOP_LEVEL if (root / name).is_file()]
    chosen += [
        path.relative_to(root).as_posix()
        for path in _walk(root / WORKSPACES)
        if path.suffix.lower() in RECORD_SUFFIXES
    ]
    return sorted(chosen)


def _walk(top: Path) -> Iterator[Path]:
    stack = [top]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            yield Path(entry.path)
                    except OSError:
                        continue
        except OSError:
            continue


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(BLOCK), b""):
            digest.update(block)
    return digest.hexdigest()


Hasher = Callable[[Path], str]


def hash_workspaces(
    root: Path, previous: Mapping[str, Mapping[str, Any]], *, hasher: Hasher = sha256_file
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Size, modification time and sha256 of every file under ``workspaces/``.

    An entry whose size and modification time equal the previous list's keeps its hash. A file whose
    size or time moved while it was being read is left out (``unstable``) and hashed the next night.
    """
    entries: dict[str, dict[str, Any]] = {}
    stats = {"files": 0, "reused": 0, "hashed": 0, "unstable": 0, "bytes_hashed": 0}
    for path in sorted(_walk(root / WORKSPACES)):
        relative = path.relative_to(root).as_posix()
        try:
            before = path.stat()
        except OSError:
            continue
        stats["files"] += 1
        old = previous.get(relative)
        if old and old.get("size") == before.st_size and old.get("mtime_ns") == before.st_mtime_ns:
            entries[relative] = dict(old)
            stats["reused"] += 1
            continue
        try:
            digest = hasher(path)
            after = path.stat()
        except OSError:
            stats["unstable"] += 1
            continue
        if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            stats["unstable"] += 1
            continue
        entries[relative] = {
            "size": before.st_size,
            "mtime_ns": before.st_mtime_ns,
            "sha256": digest,
        }
        stats["hashed"] += 1
        stats["bytes_hashed"] += before.st_size
    return entries, stats


def read_hash_list(path: Path) -> dict[str, dict[str, Any]]:
    """The entries of a hash list (the header line is skipped); a missing or torn list is empty."""
    entries: dict[str, dict[str, Any]] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return entries
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            return {}
        if isinstance(row, dict) and "path" in row and "sha256" in row:
            entries[str(row["path"])] = {k: v for k, v in row.items() if k != "path"}
    return entries


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".part-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def write_hash_list(path: Path, name: str, entries: Mapping[str, Mapping[str, Any]]) -> str:
    """Write the list (a header, then one sorted line per file); return the sha256 of the list."""
    header = {"kind": "workspace_hash_list", "name": name, "at": _stamp(), "files": len(entries)}
    lines = [json.dumps(header, sort_keys=True)]
    lines += [
        json.dumps({"path": rel, **dict(entry)}, sort_keys=True)
        for rel, entry in sorted(entries.items())
    ]
    data = ("\n".join(lines) + "\n").encode("utf-8")
    _write_atomic(path, data)
    return hashlib.sha256(data).hexdigest()


def reconcile(
    previous: Mapping[str, Mapping[str, Any]],
    entries: Mapping[str, Mapping[str, Any]],
    exists: Callable[[str], bool],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    """Merge tonight's hashes into the previous list and name what changed, losing nothing.

    A file listed before and gone now stays listed, marked ``missing``, and is reported once; a file
    whose hash differs is reported with both hashes; a file that is there but could not be hashed
    steadily (``unstable``) keeps its previous entry until the next night. New files are not events.
    """
    merged = {relative: dict(entry) for relative, entry in entries.items()}
    events: list[dict[str, str]] = []
    for relative, old in sorted(previous.items()):
        was = str(old.get("sha256"))
        if relative in entries:
            now = str(entries[relative].get("sha256"))
            if old.get("missing"):
                events.append({"path": relative, "event": "returned", "was": was, "now": now})
            elif now != was:
                events.append({"path": relative, "event": "changed", "was": was, "now": now})
        elif old.get("missing") or exists(relative):
            merged[relative] = dict(old)
        else:
            merged[relative] = {**old, "missing": True, "missing_at": _stamp()}
            events.append({"path": relative, "event": "missing", "was": was})
    return merged, events


def copy_by_path(source: Path, target: Path) -> tuple[int, int, str, bool]:
    """Copy bytes to ``target`` and hash them as they pass; never read for meaning.

    Returns ``(size, mtime_ns of the source, sha256 of what was copied, stable)``. A source that
    changed while it was read (the pilot appends to its ledger) is copied again, up to three times; the
    last copy is kept either way and ``stable`` says whether it matched the source's final state.
    """
    for attempt in range(1, COPY_TRIES + 1):
        before = source.stat()
        digest = hashlib.sha256()
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".part-")
        try:
            with os.fdopen(fd, "wb") as out, source.open("rb") as handle:
                for block in iter(lambda: handle.read(BLOCK), b""):
                    digest.update(block)
                    out.write(block)
                out.flush()
                os.fsync(out.fileno())
            after = source.stat()
            stable = (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)
            if stable or attempt == COPY_TRIES:
                os.replace(temporary, target)
                return before.st_size, before.st_mtime_ns, digest.hexdigest(), stable
        finally:
            Path(temporary).unlink(missing_ok=True)
    raise AssertionError("unreachable")  # pragma: no cover


@dataclass
class SmallSetOptions:
    dest: Path  # the mirror root on /data
    system_dest: Path  # a directory on the system disk, another device from the evidence
    roots: dict[str, Path]
    require_other_device: bool = True
    hasher: Hasher = field(default=sha256_file)


def copy_dirs(options: SmallSetOptions, name: str) -> dict[str, Path]:
    return {"mirror": options.dest / COPY_DIR / name, "system": options.system_dest / name}


def _read_manifest(directory: Path) -> dict[str, dict[str, Any]]:
    try:
        data = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    files = data.get("files") if isinstance(data, dict) else None
    return files if isinstance(files, dict) else {}


def copy_set(directory: Path, root: Path, relatives: Sequence[str], name: str) -> dict[str, Any]:
    """Bring one copy up to date: copy what is new or changed, write its manifest, delete nothing."""
    manifest = _read_manifest(directory)
    started = time.monotonic()
    counts = {"files": len(relatives), "copied": 0, "skipped": 0, "unstable": 0, "bytes_copied": 0}
    files: dict[str, dict[str, Any]] = dict(manifest)  # a file the source later loses stays listed
    for relative in relatives:
        source, target = root / relative, directory / relative
        try:
            current = source.stat()
        except OSError:
            continue
        kept = manifest.get(relative)
        if (
            kept
            and kept.get("size") == current.st_size
            and kept.get("mtime_ns") == current.st_mtime_ns
            and target.is_file()
            and target.stat().st_size == current.st_size
        ):
            counts["skipped"] += 1
            continue
        try:
            size, mtime_ns, digest, stable = copy_by_path(source, target)
        except OSError:
            counts["unstable"] += 1
            continue
        files[relative] = {"size": size, "mtime_ns": mtime_ns, "sha256": digest}
        counts["copied"] += 1
        counts["bytes_copied"] += size
        if not stable:
            counts["unstable"] += 1
    document = {
        "kind": "small_set_manifest",
        "name": name,
        "root": str(root),
        "at": _stamp(),
        "files": files,
    }
    _write_atomic(
        directory / MANIFEST, (json.dumps(document, indent=1, sort_keys=True) + "\n").encode()
    )
    return {**counts, "seconds": round(time.monotonic() - started, 1)}


def small_set_one(options: SmallSetOptions, name: str, root: Path) -> dict[str, Any]:
    if not root.is_dir():
        return {"source": str(root), "ok": False, "error": "source missing"}
    dirs = copy_dirs(options, name)
    if options.require_other_device and device_of(dirs["system"]) == device_of(root):
        return {
            "source": str(root),
            "ok": False,
            "error": f"the system copy {dirs['system']} is on the same device as the evidence",
        }
    started = time.monotonic()
    previous = read_hash_list(dirs["system"] / HASH_LIST) or read_hash_list(
        dirs["mirror"] / HASH_LIST
    )
    entries, hash_stats = hash_workspaces(root, previous, hasher=options.hasher)
    entries, events = reconcile(previous, entries, lambda relative: (root / relative).exists())
    relatives = small_files(root)
    copies: dict[str, Any] = {}
    list_digest = ""
    for where, directory in dirs.items():
        directory.mkdir(parents=True, exist_ok=True)
        if events:
            with (directory / CHANGES).open("a", encoding="utf-8", newline="\n") as handle:
                for event in events:
                    handle.write(json.dumps({"at": _stamp(), **event}, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        copies[where] = copy_set(directory, root, relatives, name)
        list_digest = write_hash_list(directory / HASH_LIST, name, entries)
    return {
        "source": str(root),
        "ok": True,
        "error": None,
        "seconds": round(time.monotonic() - started, 1),
        "hash_list": {
            **hash_stats,
            "listed": len(entries),
            "sha256": list_digest,
            "changes": len(events),
        },
        "small_files": len(relatives),
        "copies": copies,
    }


def small_set_run(options: SmallSetOptions) -> dict[str, Any]:
    """Copy every named evidence directory's small set to both places; a failure is recorded, not fatal."""
    started = time.monotonic()
    results: dict[str, Any] = {}
    for name, root in sorted(options.roots.items()):
        try:
            results[name] = small_set_one(options, name, root)
        except OSError as exc:
            results[name] = {
                "source": str(root),
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
    record = {
        "at": _stamp(),
        "event": "small_set_run",
        "sets": results,
        "seconds": round(time.monotonic() - started, 1),
        "ok": bool(results) and all(r.get("ok") for r in results.values()),
    }
    for directory in (options.dest, options.system_dest):
        append_log(directory, record)
    return record


# --- the restore test ---------------------------------------------------------------------------- #
def restore_test(options: SmallSetOptions, name: str, restore_root: Path) -> dict[str, Any]:
    """Restore each copy of one small set into a fresh directory and check it by hash only.

    Three checks per copy: the restored bytes equal the copy's; every file the copy's manifest lists
    has the sha256 the manifest recorded when it was copied; every restored workspace file that the hash
    list also lists has the hash the list records for the evidence's own file.
    """
    started = time.monotonic()
    stamp = f"restore-{datetime.now().astimezone():%Y%m%dT%H%M%S}"
    results: dict[str, Any] = {}
    manifests: dict[str, dict[str, str]] = {}
    for where, directory in copy_dirs(options, name).items():
        if not (directory / MANIFEST).is_file():
            results[where] = {"ok": False, "error": "no manifest: nothing was copied here"}
            continue
        target = restore_root / stamp / where / name
        shutil.copytree(directory, target)
        copied, restored = tree_digest(directory), tree_digest(target)
        manifest = _read_manifest(directory)
        listed = read_hash_list(target / HASH_LIST)
        differing = sorted(
            n for n in set(copied) | set(restored) if copied.get(n) != restored.get(n)
        )
        bad_manifest = sorted(
            rel for rel, entry in manifest.items() if restored.get(rel) != entry.get("sha256")
        )
        bad_list = sorted(
            rel
            for rel, digest in restored.items()
            if rel in listed and listed[rel].get("sha256") != digest
        )
        manifests[where] = {rel: str(entry.get("sha256")) for rel, entry in manifest.items()}
        results[where] = {
            "restored_to": str(target),
            "files": len(restored),
            "bytes": sum(p.stat().st_size for p in target.rglob("*") if p.is_file()),
            "manifest_files": len(manifest),
            "listed_files": len(listed),
            "byte_identical": not differing,
            "manifest_mismatches": bad_manifest[:20],
            "hash_list_mismatches": bad_list[:20],
            "differing": differing[:20],
            "ok": not differing and not bad_manifest and not bad_list and bool(manifest),
            "error": None,
        }
    agree = len(manifests) == 2 and manifests["mirror"] == manifests["system"]
    record = {
        "at": _stamp(),
        "event": "small_set_restore_test",
        "name": name,
        "copies": results,
        "copies_agree": agree,
        "seconds": round(time.monotonic() - started, 1),
        "ok": len(results) == 2 and all(r["ok"] for r in results.values()),
    }
    for directory in (options.dest, options.system_dest):
        append_log(directory, record)
    return record
