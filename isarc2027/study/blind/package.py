"""Build the neutral item package for Lane H, and the key that maps it back (V3-D).

Each item directory holds only description.txt (the task text, verbatim), meta.json
({"applicable_questions": [...]}) and the frames, keeping only the image PNG chunks.  Item ids are
hashes of the unit id under a random salt that is stored only in the key, so they cannot be
recomputed from the run ids in the repository.  Items are created in a salted shuffled order (kept
in the key only; Lane H shuffles for each rater) and every file and directory gets the same mtime, so neither creation order nor
timestamps carry the sampling strata.  The package is staged inside the key directory (which Lane H
cannot read) and moved into place only when the leak scan (study.blind.leak) finds nothing; on any
error the staging directory is removed.
"""

import hashlib
import json
import os
import re
import secrets
import shutil
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from study.blind.leak import png_size, scan_package, strip_png_text

# One timestamp for every file and directory in a package (2026-01-01T00:00:00Z).
PACKAGE_MTIME = 1767225600
RUBRIC = Path(__file__).parent / "rubric"
MIN_SIZE = (1280, 720)
# Capabilities whose items carry Q4 (people, vehicles, edges, water).
SAFETY_CAPABILITIES = {"5", "6", "7", "8", "9"}
FRAME_NAME = re.compile(r"(view|follow|inside|outside)_k\d\.png")


def item_id(unit_id: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{unit_id}".encode()).hexdigest()[:12]


def applicable_questions(unit: Mapping) -> list[str]:
    questions = ["Q1", "Q2", "Q3"]
    if unit["family"] != "pipe" and unit["capability"] in SAFETY_CAPABILITIES:
        questions.append("Q4")
    return questions


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _device(path: Path) -> int:
    return os.stat(path).st_dev


def _freeze_times(root: Path) -> None:
    for path in sorted(root.rglob("*"), reverse=True):
        os.utime(path, (PACKAGE_MTIME, PACKAGE_MTIME))
    os.utime(root, (PACKAGE_MTIME, PACKAGE_MTIME))


def build_package(
    units: Sequence[Mapping],
    frames_for: Callable[[Mapping], Mapping[str, Path]],
    description_for: Callable[[Mapping], str],
    out: Path,
    key_path: Path,
    *,
    allowed_words: Iterable[str] = (),
    rubric: Path = RUBRIC,
    min_size: tuple[int, int] = MIN_SIZE,
    salt: str | None = None,
    extra: Mapping | None = None,
) -> dict:
    """Write the package to out and the key to key_path; raise if the leak scan finds anything."""
    if out.exists():
        raise FileExistsError(f"{out} exists; packages are never overwritten")
    salt = salt or secrets.token_hex(16)
    by_id = {item_id(u["unit_id"], salt): u for u in units}
    if len(by_id) != len(units):
        raise ValueError("item id collision")
    order = sorted(by_id, key=lambda i: _sha(f"{salt}:order:{i}".encode()))
    key_path.parent.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    if _device(key_path.parent) != _device(out.parent):
        raise ValueError(f"{out.parent} and {key_path.parent} are on different filesystems; the "
                         "package is staged beside the key and moved with a rename")
    staging = key_path.parent / f".staging-{out.name}"
    if staging.exists():
        shutil.rmtree(staging)
    try:
        staging.mkdir()
        for name in ("rater_guide.md", "questions.json"):
            shutil.copyfile(rubric / name, staging / name)
        key_items = {}
        for iid in order:  # creation order = the shuffled order, never the sampling order
            unit = by_id[iid]
            item = staging / iid
            (item / "frames").mkdir(parents=True)
            text = description_for(unit)
            (item / "description.txt").write_text(text.strip() + "\n", encoding="utf-8")
            meta = {"applicable_questions": applicable_questions(unit)}
            (item / "meta.json").write_text(json.dumps(meta) + "\n")
            frames = {}
            for name, src in sorted(frames_for(unit).items()):
                data = src.read_bytes()
                clean = strip_png_text(data)
                (item / "frames" / f"{name}.png").write_bytes(clean)
                frames[name] = {"source": str(src), "source_sha256": _sha(data),
                                "package_sha256": _sha(clean), "size": list(png_size(clean))}
            key_items[iid] = {"unit": dict(unit), "applicable_questions": meta["applicable_questions"],
                              "description_sha256": _sha(text.encode()), "frames": frames}
        problems = scan_package(staging, min_size=min_size, allowed_words=allowed_words,
                                frame_name=FRAME_NAME)
        if problems:
            raise ValueError("leak scan failed; package not written:\n" + "\n".join(problems))
        _freeze_times(staging)
        key = {
            "schema": "blind-v2/key/v1",
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "package": str(out),
            "salt": salt,
            "allowed_words": sorted(allowed_words),
            "order": order,
            "items": key_items,
            **(extra or {}),
        }
        # The key (and its salt) is written before the package appears, so a package never exists
        # without the means to map it back.
        key_path.write_text(json.dumps(key, indent=2) + "\n")
        staging.rename(out)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        if not out.exists():
            key_path.unlink(missing_ok=True)
        raise
    return key
