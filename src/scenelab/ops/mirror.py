"""The nightly evidence mirror to the worker's second disk (stage 3 S3-B11, OD-9, DEC-34).

``scenelab mirror run`` copies each named source directory into ``<dest>/<name>/`` with ``rsync -a``
at idle I/O priority, never deleting from the mirror: evidence that retention, a mistake or a failing
disk removes from the source stays in the mirror. It skips what a checkout can rebuild (``.git``,
``.venv``, ``.tools``, Unity ``Library`` and ``Temp``, ``node_modules``). With ``--postgres`` it also
writes a custom-format ``pg_dump`` of the run database into ``<dest>/postgres/`` (the password reaches
``pg_dump`` through its environment, never its arguments) and keeps the newest ``--keep-dumps``.

``scenelab mirror restore-test`` restores one bundle from the mirror into a fresh directory, checks
every file against the mirror byte for byte, and runs ``verify-bundle`` on the restored copy: the
acceptance test of S3-B11. Both append a JSON line to ``<dest>/mirror-log.jsonl``.

The mirror is on the same machine as the evidence. It protects against a lost or reinstalled system
disk (DEC-14 lost stage 1's raw evidence that way), not against losing the laptop: RK13 stays partly
open until an off-machine copy exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

EXCLUDES = (".git/", ".venv/", ".tools/", "Library/", "Temp/", "node_modules/", "__pycache__/")
LOG_NAME = "mirror-log.jsonl"

Runner = Callable[[Sequence[str], Mapping[str, str] | None], tuple[int, str]]


def run_command(argv: Sequence[str], env: Mapping[str, str] | None = None) -> tuple[int, str]:
    try:
        done = subprocess.run(  # a fixed argument list, never a shell
            list(argv),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env=None if env is None else dict(env),
        )
    except OSError as exc:
        return 127, f"{type(exc).__name__}: {exc}"
    return done.returncode, done.stdout + done.stderr


def _stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def append_log(dest: Path, record: Mapping[str, Any]) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with (dest / LOG_NAME).open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def parse_sources(values: Sequence[str]) -> dict[str, Path]:
    """``NAME=PATH`` pairs; a name is a single path segment so it cannot escape the mirror."""
    sources: dict[str, Path] = {}
    for value in values:
        name, sep, path = value.partition("=")
        if (
            not sep
            or not name
            or "/" in name
            or name in (".", "..", "postgres", "small-sets")
            or not path
        ):
            raise ValueError(f"--source must be NAME=PATH with a plain name, got {value!r}")
        if name in sources:
            raise ValueError(f"--source {name} is given twice")
        sources[name] = Path(path).expanduser()
    return sources


def rsync_command(source: Path, target: Path) -> list[str]:
    command = ["ionice", "-c3", "nice", "-n", "19", "rsync", "-a", "--stats", "--human-readable"]
    command += [f"--exclude={pattern}" for pattern in EXCLUDES]
    # A trailing slash copies the directory's contents into the target.
    return [*command, f"{source}/", f"{target}/"]


def _transferred(stats: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in stats.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in (
            "Number of files",
            "Number of regular files transferred",
            "Total file size",
            "Total transferred file size",
        ):
            out[key.strip()] = value.strip()
    return out


@dataclass
class MirrorOptions:
    dest: Path
    sources: dict[str, Path]
    postgres_url: str | None = None
    keep_dumps: int = 14
    run: Runner = field(default=run_command)


def libpq_target(url: str) -> tuple[list[str], dict[str, str]]:
    """pg_dump connection arguments and environment from a SQLAlchemy URL, the password in the env."""
    from sqlalchemy.engine import make_url

    parsed = make_url(url)
    args = ["--host", parsed.host or "127.0.0.1", "--port", str(parsed.port or 5432)]
    if parsed.username:
        args += ["--username", parsed.username]
    args += ["--dbname", parsed.database or ""]
    env = dict(os.environ)
    if parsed.password:
        env["PGPASSWORD"] = str(parsed.password)
    return args, env


def dump_postgres(options: MirrorOptions) -> dict[str, Any]:
    assert options.postgres_url is not None
    folder = options.dest / "postgres"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"scenelab-{datetime.now().astimezone():%Y%m%dT%H%M%S}.dump"
    args, env = libpq_target(options.postgres_url)
    partial = target.with_suffix(".dump.partial")
    started = time.monotonic()
    rc, output = options.run(
        [
            "ionice",
            "-c3",
            "nice",
            "-n",
            "19",
            "pg_dump",
            "--format=custom",
            *args,
            "--file",
            str(partial),
        ],
        env,
    )
    if rc == 0 and partial.is_file():
        partial.replace(target)
    else:
        partial.unlink(missing_ok=True)
    dumps = sorted(folder.glob("scenelab-*.dump"))
    for old in dumps[: max(0, len(dumps) - options.keep_dumps)]:
        old.unlink()
    return {
        "rc": rc,
        "file": str(target) if rc == 0 else None,
        "bytes": target.stat().st_size if rc == 0 and target.is_file() else None,
        "seconds": round(time.monotonic() - started, 1),
        "error": None if rc == 0 else output.strip()[-300:],
    }


def mirror_run(options: MirrorOptions) -> dict[str, Any]:
    """Mirror every source; a missing source is recorded, not fatal, so the others still copy."""
    started = time.monotonic()
    results: dict[str, Any] = {}
    for name, source in sorted(options.sources.items()):
        if not source.is_dir():
            results[name] = {"source": str(source), "rc": None, "error": "source missing"}
            continue
        target = options.dest / name
        target.mkdir(parents=True, exist_ok=True)
        t0 = time.monotonic()
        rc, output = options.run(rsync_command(source, target), None)
        results[name] = {
            "source": str(source),
            "rc": rc,
            "seconds": round(time.monotonic() - t0, 1),
            "stats": _transferred(output),
            "error": None if rc == 0 else output.strip()[-300:],
        }
    postgres = dump_postgres(options) if options.postgres_url else None
    usage = shutil.disk_usage(options.dest)
    record = {
        "at": _stamp(),
        "event": "mirror_run",
        "dest": str(options.dest),
        "sources": results,
        "postgres": postgres,
        "seconds": round(time.monotonic() - started, 1),
        "dest_free_gb": round(usage.free / 1e9, 1),
        "ok": all(r.get("rc") == 0 for r in results.values())
        and (postgres is None or postgres["rc"] == 0),
    }
    append_log(options.dest, record)
    return record


# --- the restore test ---------------------------------------------------------------------------- #
def find_bundles(root: Path) -> list[Path]:
    """Bundle directories (holding ``bundle.json``) under the mirror, newest first."""
    found = [p.parent for p in root.rglob("bundle.json") if (p.parent / "manifests").is_dir()]
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def tree_digest(root: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        h = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                h.update(block)
        digests[path.relative_to(root).as_posix()] = h.hexdigest()
    return digests


VerifyBundle = Callable[[Path], tuple[int, dict[str, Any]]]


def restore_test(
    dest: Path, bundle: Path, restore_root: Path, verify: VerifyBundle
) -> dict[str, Any]:
    """Restore ``bundle`` (a directory inside the mirror) and verify the restored copy."""
    bundle = bundle.resolve()
    if not bundle.is_relative_to(dest.resolve()):
        raise ValueError(f"{bundle} is not inside the mirror {dest}")
    target = restore_root / f"restore-{datetime.now().astimezone():%Y%m%dT%H%M%S}" / bundle.name
    started = time.monotonic()
    shutil.copytree(bundle, target)
    copied_s = round(time.monotonic() - started, 1)
    mirrored, restored = tree_digest(bundle), tree_digest(target)
    mismatched = sorted(
        name for name in set(mirrored) | set(restored) if mirrored.get(name) != restored.get(name)
    )
    rc, summary = verify(target)
    bundle_json = target / "bundle.json"
    record = {
        "at": _stamp(),
        "event": "restore_test",
        "bundle": str(bundle.relative_to(dest.resolve())),
        "restored_to": str(target),
        "files": len(restored),
        "bytes": sum(p.stat().st_size for p in target.rglob("*") if p.is_file()),
        "copy_seconds": copied_s,
        "bundle_json_sha256": hashlib.sha256(bundle_json.read_bytes()).hexdigest()
        if bundle_json.is_file()
        else None,
        "byte_identical": not mismatched,
        "mismatched": mismatched[:20],
        "verify_bundle_rc": rc,
        "verify_bundle": summary,
        "ok": rc == 0 and not mismatched,
    }
    append_log(dest, record)
    return record
