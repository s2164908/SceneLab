"""One-off exporter (A43; not part of ``make_all``): pins the registration store's ``SHA256SUMS`` and its deviation
files in the repo, into ``data/v4/registration_pins/pins.json``, before the ``evidence-freeze`` tag (PM R361: the repo
records only sha256 and byte counts; the texts ship in the anonymous package's store files).

What is recorded (all paths relative to the store root, never absolute):

* ``v4/registration/SHA256SUMS``: its sha256 and byte count, and the (path, sha256) pairs it lists, sorted by path.
  Every listed file whose path has a ``WP17-wordings-*`` component is neither opened nor hashed (``skipped``).  Every
  other listed file that exists is stream-hashed and must equal its listed sha256 (``verified``), else the export
  stops and names it; so does a listed file that does not exist (``absent`` stays in the counts, always 0).  A line
  with a carriage return, leading or trailing whitespace or an empty line other than the last stops too (a CRLF
  file would otherwise turn every entry into a missing name).  Before a listed file is hashed,
  its resolved path and its ``(st_dev, st_ino)`` (``os.stat``, metadata only) must not be those of a WP17 wordings
  file, so a symlink or hardlink cannot carry one into the hash.
* ``v4/registration/*-DEVIATIONS.md`` (the glob, directly in the registration directory, sorted by name; the files
  are append-only and not listed in ``SHA256SUMS``): name, sha256, byte count.  ``WP17-wordings-DEVIATIONS.md`` is
  one of them: like every file here it is hashed by streaming its bytes into sha256 only (never decoded, printed or
  kept), the same way ``analysis/export_anon.py`` hashes its deferred store files.

Byte counts come from ``os.stat``; the stream counts the bytes too and a file whose size or mtime changes while it is
hashed stops the export.  No timestamp is written (deterministic).  Nothing is written if a check fails.  The output is
registered in ``data/MANIFEST.json`` (``original_path`` = the registration directory's absolute path).  ``--check``
recomputes everything, writes nothing, and exits 1 naming each difference from the committed ``pins.json`` (run right
before the tag).

    uv run python -m analysis.export_registration_pins [--store DIR] [--root DIR] [--check]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STORE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27")
REGISTRATION_DIR: Final = "v4/registration"
SUMS_NAME: Final = "SHA256SUMS"
DEVIATIONS_GLOB: Final = "*-DEVIATIONS.md"
WP17_WORDINGS_GLOB: Final = "WP17-wordings-*"  # a SHA256SUMS path with such a component is never opened or hashed
OUTPUT_DIR: Final = "data/v4/registration_pins"
OUTPUT_NAME: Final = "pins.json"
SCHEMA: Final = "isarc27-registration-pins/v1"
EXPORTER: Final = "analysis/export_registration_pins.py"
REF: Final = (f"registration store {REGISTRATION_DIR}/ ({SUMS_NAME} and {DEVIATIONS_GLOB}), hashed by {EXPORTER} "
              "before the evidence-freeze tag (sha256 and byte counts only, no text copied; PM R361)")

_CHUNK: Final = 1 << 20
_SUMS_LINE: Final = re.compile(r"([0-9a-f]{64}) [ *](.+)")
VERIFIED: Final = "verified"
SKIPPED: Final = "skipped: WP17 wordings (not opened)"
ABSENT: Final = "absent"


class ExportError(ValueError):
    """A listed sha256 differs or its file is missing, SHA256SUMS is malformed, or a file changed while hashed."""


def is_wp17_wordings(rel: str) -> bool:
    return any(PurePosixPath(part).match(WP17_WORDINGS_GLOB) for part in PurePosixPath(rel).parts)


def stream_sha256(path: Path) -> tuple[str, int]:
    """sha256 and byte count of a file, streamed (``sha256sum`` semantics; the bytes go into the hash only, never
    decoded, printed or kept).  Stops if the file's size or mtime changes while it is read."""
    before = os.stat(path)
    digest = hashlib.sha256()
    count = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
            count += len(chunk)
    after = os.stat(path)
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or count != after.st_size:
        raise ExportError(f"{path.name}: changed while it was hashed")
    return digest.hexdigest(), after.st_size


def parse_sums(text: str) -> list[tuple[str, str]]:
    """(listed path, sha256) per line of a ``sha256sum`` file; a malformed, unsafe or repeated path, a carriage
    return, leading or trailing whitespace, or an empty line before the end stops."""
    pairs: list[tuple[str, str]] = []
    seen: set[str] = set()
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # the final newline
    for lineno, line in enumerate(lines, start=1):
        if "\r" in line:
            raise ExportError(f"{SUMS_NAME} line {lineno}: carriage return (CRLF line ending?)")
        if line != line.strip():
            raise ExportError(f"{SUMS_NAME} line {lineno}: leading or trailing whitespace")
        if not line:
            raise ExportError(f"{SUMS_NAME} line {lineno}: empty line")
        match = _SUMS_LINE.fullmatch(line)
        if match is None:
            raise ExportError(f"{SUMS_NAME} line {lineno}: not '<sha256>  <path>'")
        sha, rel = match.groups()
        if rel != rel.strip():
            raise ExportError(f"{SUMS_NAME} line {lineno}: leading or trailing whitespace in the path")
        parts = rel.split("/")
        if rel.startswith("/") or "\\" in rel or any(p in ("", ".", "..") for p in parts):
            raise ExportError(f"{SUMS_NAME} line {lineno}: not a plain relative path")
        if rel in seen:
            raise ExportError(f"{SUMS_NAME} line {lineno}: {rel} listed twice")
        seen.add(rel)
        pairs.append((rel, sha))
    return pairs


def _file_id(path: Path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_dev, st.st_ino


def collect(store: Path) -> dict[str, Any]:
    reg = store / REGISTRATION_DIR
    reg_resolved = reg.resolve()
    sums_path = reg / SUMS_NAME
    sums_data = sums_path.read_bytes()
    sums_bytes = os.stat(sums_path).st_size
    if len(sums_data) != sums_bytes:
        raise ExportError(f"{SUMS_NAME}: changed while it was read")
    sums_sha = hashlib.sha256(sums_data).hexdigest()
    pairs = parse_sums(sums_data.decode("utf-8"))

    # The WP17 wordings files SHA256SUMS lists: never opened or hashed.  Their resolved paths and inode ids
    # (metadata only) guard every file that is hashed against being one of them under another name.
    sealed = [reg / rel for rel, _ in pairs if is_wp17_wordings(rel)]
    sealed_resolved = {p.resolve() for p in sealed}
    sealed_ids = {i for p in sealed if (i := _file_id(p)) is not None}

    def guard(path: Path, label: str, by_name: bool) -> None:
        resolved = path.resolve()
        if not resolved.is_relative_to(reg_resolved):
            raise ExportError(f"{label}: resolves outside {REGISTRATION_DIR}; not hashed")
        if (resolved in sealed_resolved or _file_id(path) in sealed_ids
                or (by_name and is_wp17_wordings(resolved.relative_to(reg_resolved).as_posix()))):
            raise ExportError(f"{label}: resolves to a WP17 wordings file; not hashed")
        if not path.is_file():
            raise ExportError(f"{label}: not a regular file")

    entries = []
    mismatches = []
    absent = []
    for rel, sha in sorted(pairs):
        path = reg / rel
        if is_wp17_wordings(rel):
            status = SKIPPED
        elif not path.exists():
            status = ABSENT
            absent.append(rel)
        else:
            guard(path, rel, by_name=True)
            actual, _ = stream_sha256(path)
            if actual != sha:
                mismatches.append(f"{rel}: listed {sha}, file {actual}")
            status = VERIFIED
        entries.append({"path": f"{REGISTRATION_DIR}/{rel}", "sha256": sha, "check": status})
    problems = mismatches + [f"{rel}: listed, but no such file" for rel in absent]
    if problems:
        raise ExportError(f"{SUMS_NAME} cross-check failed: " + "; ".join(problems))

    deviations = []
    for path in sorted(reg.glob(DEVIATIONS_GLOB), key=lambda p: p.name):
        if path.is_symlink():
            raise ExportError(f"{path.name}: a symlink; not hashed")
        guard(path, path.name, by_name=False)  # WP17-wordings-DEVIATIONS.md itself is stream-hashed
        sha, size = stream_sha256(path)
        deviations.append({"name": path.name, "path": f"{REGISTRATION_DIR}/{path.name}", "sha256": sha,
                           "bytes": size})

    counts = {key: sum(e["check"] == status for e in entries)
              for key, status in (("verified", VERIFIED), ("skipped_wp17_wordings", SKIPPED), ("absent", ABSENT))}
    counts["listed"] = len(entries)
    return {
        "schema": SCHEMA,
        "registration_dir": REGISTRATION_DIR,
        "sha256sums": {"path": f"{REGISTRATION_DIR}/{SUMS_NAME}", "sha256": sums_sha, "bytes": sums_bytes,
                       "counts": counts, "entries": entries},
        "deviations": {"glob": f"{REGISTRATION_DIR}/{DEVIATIONS_GLOB}",
                       "note": "append-only files, not listed in SHA256SUMS; pinned at their state at the last export (first before "
                                "the tag; re-exported after the registered appends WP10-expert-DEVIATIONS D8 and "
                                "WP3-analysis-DEVIATIONS D16, A48, and WP10-expert-DEVIATIONS D9, D10 and "
                                "WP3-analysis-DEVIATIONS D17, A49)",
                       "files": deviations},
    }


def dump(doc: Mapping) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False, ensure_ascii=True) + "\n"


def original_path(store: Path) -> str:
    """The MANIFEST ``original_path``: the registration directory, absolute, like the other store entries (PM R362;
    the anonymous export's path table rewrites it)."""
    return f"{store.absolute() / REGISTRATION_DIR}/"


def write(doc: Mapping, root: Path, store: Path) -> Path:
    out = root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    path = out / OUTPUT_NAME
    path.write_text(dump(doc), encoding="utf-8", newline="\n")
    add_entry(root / "data/MANIFEST.json", path, repo=REPO_SLUG, ref=REF, original_path=original_path(store),
              extra={"exporter": EXPORTER})
    return path


def _keyed(items: Any, key: str) -> dict[str, Any] | None:
    if isinstance(items, list) and all(isinstance(i, dict) and key in i for i in items):
        keys = [i[key] for i in items]
        if len(set(keys)) == len(keys):
            return {k: i for k, i in zip(keys, items)}
    return None


def differences(committed: Any, current: Any, where: str = "") -> list[str]:
    """Each difference as one line: ``<where>: committed <a>, now <b>``; list entries are matched by name / path."""
    if isinstance(committed, dict) and isinstance(current, dict):
        out = []
        for key in sorted(set(committed) | set(current)):
            sub = f"{where}.{key}" if where else key
            if key not in current:
                out.append(f"{sub}: in the committed file only")
            elif key not in committed:
                out.append(f"{sub}: new (not in the committed file)")
            else:
                out += differences(committed[key], current[key], sub)
        return out
    if isinstance(committed, list) and isinstance(current, list):
        for key in ("name", "path"):
            a, b = _keyed(committed, key), _keyed(current, key)
            if a is not None and b is not None:
                out = differences(a, b, where)
                if not out and list(a) != list(b):
                    out.append(f"{where}: order differs")
                return out
    if committed != current:
        return [f"{where}: committed {json.dumps(committed)}, now {json.dumps(current)}"]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", type=Path, default=STORE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="recompute and compare with the committed file")
    args = parser.parse_args(argv)
    try:
        doc = collect(args.store)
    except (ExportError, OSError, UnicodeDecodeError) as error:
        print(f"export_registration_pins: {error}", file=sys.stderr)
        return 1
    counts = doc["sha256sums"]["counts"]
    summary = (f"{counts['listed']} SHA256SUMS entries ({counts['verified']} verified, "
               f"{counts['skipped_wp17_wordings']} WP17 wordings skipped, {counts['absent']} absent), "
               f"{len(doc['deviations']['files'])} deviation files")
    if args.check:
        committed_path = args.root / OUTPUT_DIR / OUTPUT_NAME
        try:
            committed = json.loads(committed_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"export_registration_pins: --check: cannot read {OUTPUT_DIR}/{OUTPUT_NAME}", file=sys.stderr)
            return 1
        diffs = differences(committed, doc)
        if not diffs and committed_path.read_text(encoding="utf-8") != dump(doc):
            diffs = ["the committed file is not in the exporter's canonical form"]
        for line in diffs:
            print(f"DIFF {line}")
        print(f"export_registration_pins --check: {summary}; {len(diffs)} differences")
        return 1 if diffs else 0
    path = write(doc, args.root, args.store)
    print(f"export_registration_pins: {summary} -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
