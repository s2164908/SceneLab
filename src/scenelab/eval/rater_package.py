"""Blinded packages for stage 3's agent raters (DEC-31, ``docs/stage3/agent_raters.md``).

Stage 3 does every human role with AI agent sessions first (FB12).  Each session reads one package and
nothing else, so the package is the whole of what a rater knows.  This module builds such a package
from any rated items (clip frame strips, GoalSpec texts, asset proposals, failure timelines), checks a
built package against its manifest, reads a filed form, unblinds it by code and flags a session
transcript that reached outside its package.

What stays out of the package: every item's identity (cell, block, defect, condition), which goes into
a key file written outside it, and any file name that could carry that identity, because every file is
renamed to a neutral one.  The order is a seeded hash order, so two raters given different seeds see
different orders and a rebuilt package with the same seed is identical.  Stage 2's calibration package
(``eval/calibration.py``) is the special case this generalises.
"""

from __future__ import annotations

import bisect
import csv
import hashlib
import json
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"
MANIFEST = "package_manifest.json"
FORM = "form.csv"
INSTRUCTIONS = "instructions.md"
ITEMS = "items"

# Clips become fixed frame strips for agent raters, who read images (agent_raters.md section 3).
STRIP_SECONDS = 10.0
STRIP_FPS = 2.0

# Rater session 1, part 1 (docs/stage3/rater_instructions/session1_clips.md): one category per gate
# (05 section 10.4), each answered yes, no or unsure, with the first frame of a yes.
SESSION1_CATEGORIES = (
    "collision",  # DM2a, DM2b
    "stuck_blocked",  # DM3
    "tip_over",  # DM5
    "feet_in_floor",  # DM4b
    "object_knocked",  # prop displacement > 0.1 m
    "mover_stopped_missing",  # OB-MOVE
    "shadow_wrong",  # DM1a, DM1b if promoted
)
SESSION1_CLIP_FIELDS = (
    *(field for category in SESSION1_CATEGORIES for field in (category, f"{category}_at")),
    "confidence",
    "comment",
)
SESSION1_OPTIONAL = (*(f"{category}_at" for category in SESSION1_CATEGORIES), "comment")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class TimedFrame:
    """One captured frame and its time in the episode, in seconds."""

    t: float
    path: Path


def frame_strip(
    frames: Sequence[TimedFrame],
    window_start: float,
    *,
    seconds: float = STRIP_SECONDS,
    fps: float = STRIP_FPS,
) -> list[TimedFrame]:
    """The frames nearest to ``window_start + k / fps`` for k = 0 .. seconds * fps - 1.

    Every clip of a session uses the same rule, so the strip itself says nothing about whether the
    item is defective.  The captured frames must cover the window to within half a strip interval;
    a tie goes to the earlier frame.
    """
    if fps <= 0 or seconds <= 0:
        raise ValueError("seconds and fps must be positive")
    count = round(seconds * fps)
    ordered = sorted(frames, key=lambda frame: frame.t)
    if not ordered:
        raise ValueError("no frames to choose from")
    times = [frame.t for frame in ordered]
    targets = [window_start + k / fps for k in range(count)]
    slack = 0.5 / fps
    if times[0] > targets[0] + slack or times[-1] < targets[-1] - slack:
        raise ValueError(
            f"frames span {times[0]:.3f}-{times[-1]:.3f} s and do not cover the window "
            f"{targets[0]:.3f}-{targets[-1]:.3f} s"
        )
    strip: list[TimedFrame] = []
    for target in targets:
        at = bisect.bisect_left(times, target)
        candidates = [i for i in (at - 1, at) if 0 <= i < len(ordered)]
        best = min(candidates, key=lambda i: (abs(times[i] - target), times[i]))
        strip.append(ordered[best])
    return strip


@dataclass(frozen=True)
class RatingItem:
    """One rated item: its secret identity, the files a rater sees and neutral captions for them."""

    key: str
    files: Sequence[Path]
    captions: Sequence[str] = field(default_factory=tuple)
    text: str | None = None  # an optional item text (a GoalSpec, a proposal), written as item.md


def neutral_order(keys: Sequence[str], seed: str) -> list[str]:
    """The keys in the order of ``sha256(seed:key)``: stable for a seed, unrelated across seeds."""
    if len(set(keys)) != len(keys):
        raise ValueError("item keys must be unique")
    return sorted(keys, key=lambda key: _sha256(f"{seed}:{key}".encode()))


def _item_id(index: int) -> str:
    return f"item-{index:03d}"


def build_package(
    items: Sequence[RatingItem],
    *,
    role: str,
    item_set: str,
    seed: str,
    instructions: Path,
    form_fields: Sequence[str],
    package_dir: Path,
    key_path: Path,
) -> dict[str, Any]:
    """Write a blinded package for one rater session and its key; return the manifest.

    The package holds the instructions, the items under neutral ids with neutrally named files, an
    empty form and a manifest of every file's sha256.  The key, outside the package, maps each
    neutral id back to its item key.  A package is never overwritten.
    """
    if not items:
        raise ValueError("a package needs at least one item")
    if not form_fields or "item_id" in form_fields:
        raise ValueError("form_fields names the rater's fields; item_id is added by the package")
    package_dir = package_dir.resolve()
    key_path = key_path.resolve()
    if key_path.is_relative_to(package_dir):
        raise ValueError("the key must live outside the package")
    if package_dir.exists() and any(package_dir.iterdir()):
        raise FileExistsError(f"{package_dir} is not empty; a package is never overwritten")
    if key_path.exists():
        raise FileExistsError(f"{key_path} exists; a key is never overwritten")
    by_key = {item.key: item for item in items}
    if len(by_key) != len(items):
        raise ValueError("item keys must be unique")
    for item in items:
        if item.captions and len(item.captions) != len(item.files):
            raise ValueError(f"item {item.key!r}: one caption per file, or none")
        leaked = [text for text in (*item.captions, item.text or "") if item.key in text]
        if leaked:
            raise ValueError(f"item {item.key!r}: its key appears in a caption or its text")

    order = neutral_order(list(by_key), seed)
    package_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(instructions, package_dir / INSTRUCTIONS)
    key_entries: dict[str, str] = {}
    for index, key in enumerate(order, start=1):
        item = by_key[key]
        item_id = _item_id(index)
        key_entries[item_id] = key
        folder = package_dir / ITEMS / item_id
        folder.mkdir(parents=True)
        width = max(2, len(str(len(item.files))))
        for number, source in enumerate(item.files, start=1):
            shutil.copyfile(source, folder / f"{number:0{width}d}{source.suffix.lower()}")
        if item.captions:
            (folder / "captions.json").write_text(
                json.dumps(list(item.captions), indent=2) + "\n", encoding="utf-8", newline="\n"
            )
        if item.text is not None:
            (folder / "item.md").write_text(item.text, encoding="utf-8", newline="\n")
    with (package_dir / FORM).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["item_id", *form_fields])
        for item_id in key_entries:
            writer.writerow([item_id, *([""] * len(form_fields))])

    files = {
        path.relative_to(package_dir).as_posix(): _sha256(path.read_bytes())
        for path in sorted(package_dir.rglob("*"))
        if path.is_file()
    }
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "role": role,
        "item_set": item_set,
        "items": list(key_entries),
        "form_fields": list(form_fields),
        "instructions_sha256": files[INSTRUCTIONS],
        "order": "sha256(seed:key)",
        "files": files,
        "note": "agent-rated under FB12 (DEC-31); the key is not in this package",
    }
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (package_dir / MANIFEST).write_bytes(manifest_bytes)
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "note": "the key: never give this file to a rater session",
                "role": role,
                "item_set": item_set,
                "seed": seed,
                "package_manifest_sha256": _sha256(manifest_bytes),
                "items": key_entries,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def verify_package(package_dir: Path) -> list[str]:
    """Problems with a package against its manifest; empty when every file matches.

    A filed form is expected to differ from the empty one, so ``form.csv`` is only required to exist.
    """
    manifest = json.loads((package_dir / MANIFEST).read_text(encoding="utf-8"))
    problems: list[str] = []
    listed: dict[str, str] = manifest["files"]
    present = {
        path.relative_to(package_dir).as_posix()
        for path in package_dir.rglob("*")
        if path.is_file() and path.name != MANIFEST
    }
    for name in sorted(set(listed) - present):
        problems.append(f"missing: {name}")
    for name in sorted(present - set(listed)):
        problems.append(f"not in the manifest: {name}")
    for name in sorted(set(listed) & present):
        if name == FORM:
            continue
        if _sha256((package_dir / name).read_bytes()) != listed[name]:
            problems.append(f"changed: {name}")
    return problems


def load_form(package_dir: Path, *, optional: Sequence[str] = ()) -> list[dict[str, str]]:
    """The filed form: one row per item, every rater field filled except those named optional."""
    manifest = json.loads((package_dir / MANIFEST).read_text(encoding="utf-8"))
    fields: list[str] = manifest["form_fields"]
    expected: list[str] = manifest["items"]
    with (package_dir / FORM).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ["item_id", *fields]:
            raise ValueError(f"form columns {reader.fieldnames} are not item_id + {fields}")
        rows = [dict(row) for row in reader]
    ids = [row["item_id"] for row in rows]
    if sorted(ids) != sorted(expected) or len(set(ids)) != len(ids):
        missing = sorted(set(expected) - set(ids))
        extra = sorted(set(ids) - set(expected))
        raise ValueError(f"form items differ: missing {missing}, unknown {extra}, or repeated")
    blank = [
        f"{row['item_id']}.{name}"
        for row in rows
        for name in fields
        if name not in optional and not (row.get(name) or "").strip()
    ]
    if blank:
        raise ValueError(f"unfilled form fields: {blank[:10]}")
    return rows


def unblind(rows: Sequence[dict[str, str]], key_path: Path) -> list[dict[str, str]]:
    """The form rows with each item's key added; refuses a key for another package."""
    key = json.loads(key_path.read_text(encoding="utf-8"))
    items: dict[str, str] = key["items"]
    if sorted(row["item_id"] for row in rows) != sorted(items):
        raise ValueError("this key belongs to another package")
    return [{**row, "key": items[row["item_id"]]} for row in rows]


_PATH = re.compile(r"(?<![\w.])(/(?:[\w.@+-]+/)*[\w.@+-]+)")
_WEB = re.compile(r"\b(WebFetch|WebSearch|curl|wget|https?://)", re.IGNORECASE)
SYSTEM_PREFIXES = ("/usr/", "/bin/", "/lib", "/etc/", "/proc/", "/dev/", "/sys/", "/opt/")


@dataclass(frozen=True)
class TranscriptAudit:
    """What a rater session's transcript shows outside its package; the manager decides."""

    outside_paths: list[str]
    web_access: list[str]

    @property
    def clean(self) -> bool:
        return not self.outside_paths and not self.web_access


def audit_transcript(
    transcript: str,
    package_dir: Path,
    *,
    allow_web: bool = False,
    allowed_prefixes: Sequence[str] = SYSTEM_PREFIXES,
) -> TranscriptAudit:
    """Flag absolute paths outside the package and any web access in an exported transcript.

    This is a screen, not a verdict: a flagged path may be harmless (a tool's own message), so the
    manager reads each flag before voiding a form (agent_raters.md section 4).
    """
    root = package_dir.resolve().as_posix().rstrip("/") + "/"
    outside = sorted(
        {
            path
            for path in _PATH.findall(transcript)
            if not (path + "/").startswith(root)
            and not path.startswith(tuple(allowed_prefixes))
            and path.count("/") > 1
        }
    )
    web = [] if allow_web else sorted({match.group(1) for match in _WEB.finditer(transcript)})
    return TranscriptAudit(outside_paths=outside, web_access=web)
