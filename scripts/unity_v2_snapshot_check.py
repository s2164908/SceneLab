"""The W0 warm-Library snapshot check for UnityProjectV2 (S3-B03, E2's half; TP2 in 05 section 11).

A warm workspace's ``Library/`` is what a fresh job copies to skip the import. This measures that copy on
the worker's disk: the size in bytes and files, the time to copy it with ``shutil.copytree`` (what
``run_smoke(..., warm_library=...)`` does), a content hash of the source and of the copy (equal), and the
time to hash it. It launches nothing and needs no GPU, so it does not take the worker lock, but it does
read a workspace a Unity launch produced; pass one kept by ``--keep-workspace``.

By default the copies run from the page cache the hash pass just filled. ``--cold`` drops every source file's
pages first (``posix_fadvise(..., DONTNEED)``, which needs no privilege; the inode and directory caches stay
warm) and flushes writeback before each timed copy, which is closer to a job that starts after other work has
pushed the Library out of memory. A job pays the copy it gets, so ``within_target`` is judged on the slowest copy.

    uv run --frozen python scripts/unity_v2_snapshot_check.py \\
        --workspace var/ws/ab12cd34 --out var/unity-v2/snapshot-check-001
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from scenelab.cli import emit
from scenelab.paths import var_dir


def tree_stats(root: Path) -> tuple[int, int]:
    """(bytes, files) of the regular files under root; links are counted as files, not followed."""
    total = 0
    count = 0
    for path in root.rglob("*"):
        if path.is_symlink():
            count += 1
        elif path.is_file():
            total += path.stat().st_size
            count += 1
    return total, count


def evict_page_cache(root: Path) -> int:
    """Ask the kernel to drop the cached pages of every regular file under root; returns the files advised.

    ``posix_fadvise(DONTNEED)`` drops clean pages without privilege (the page cache of a file nobody else maps).
    It leaves the inode and directory caches alone, so the metadata side of the copy stays warm. Where the call
    does not exist (not Linux) nothing is dropped and 0 is returned.
    """
    advise = getattr(os, "posix_fadvise", None)
    if advise is None:
        return 0
    advised = 0
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            fd = os.open(path, os.O_RDONLY)
            try:
                advise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                advised += 1
            finally:
                os.close(fd)
    return advised


def tree_sha256(root: Path) -> str:
    """SHA-256 over the sorted relative paths and file digests of a tree."""
    outer = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink()):
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        outer.update(path.relative_to(root).as_posix().encode("utf-8"))
        outer.update(b"\0")
        outer.update(digest.hexdigest().encode("ascii"))
        outer.update(b"\n")
    return outer.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--workspace", type=Path, required=True, help="a workspace with a warm Library/"
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--repeats", type=int, default=3, help="timed copies")
    parser.add_argument(
        "--cold",
        action="store_true",
        help="drop the source's cached pages and flush writeback before each timed copy",
    )
    args = parser.parse_args(argv)

    library = (args.workspace / "Library").resolve()
    if not library.is_dir():
        emit({"error": f"{library} is not a directory"})
        return 2
    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        emit({"error": f"{out} is not empty"})
        return 2
    out.mkdir(parents=True, exist_ok=True)

    size, files = tree_stats(library)
    started = time.monotonic()
    source_hash = tree_sha256(library)
    hash_seconds = round(time.monotonic() - started, 2)
    copies: list[dict[str, Any]] = []
    copy_matches = True
    evicted = 0
    var_dir().mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="library-copy-", dir=var_dir()))
    try:
        for repeat in range(args.repeats):
            target = scratch / f"copy{repeat}" / "Library"
            if args.cold:
                os.sync()
                evicted = evict_page_cache(library)
            started = time.monotonic()
            shutil.copytree(library, target, symlinks=True)
            seconds = round(time.monotonic() - started, 2)
            if repeat == 0:
                copy_matches = tree_sha256(target) == source_hash
            copies.append({"repeat": repeat, "seconds": seconds})
            shutil.rmtree(scratch / f"copy{repeat}")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    best = min(copy["seconds"] for copy in copies)
    slowest = max(copy["seconds"] for copy in copies)
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "item": "S3-B03 E2 half: warm Library snapshot check",
        "workspace": str(args.workspace),
        "library_bytes": size,
        "library_files": files,
        "library_sha256": source_hash,
        "hash_seconds": hash_seconds,
        "copy_matches_source": copy_matches,
        "copies": copies,
        "cache": (
            f"cold: source pages dropped before each copy (posix_fadvise DONTNEED on {evicted} files)"
            if args.cold
            else "warm: the page cache the hash pass left"
        ),
        "best_copy_seconds": best,
        "slowest_copy_seconds": slowest,
        "target_copy_seconds": 10.0,
        "within_target": slowest <= 10.0,
    }
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    emit(summary)
    return 0 if copy_matches else 1


if __name__ == "__main__":
    sys.exit(main())
