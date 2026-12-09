"""Intake of the WP10 renders (the Video lane's frames) into the stripped material files and the filled
`wp10-renders/v1` file that `sample_pages` reads (WP10-expert-v1 sections 2, 3.5, 4; render request D v1).

    uv run python -m study.wp10.intake_renders build --request REQ.json --partial PARTIAL.json --raw-dir RAW \
        --out-dir OUT --visible-text VT.json --ffmpeg F --ffprobe FP --exiftool E [--denylist FILE] [--deviations FILE] [--only RUN_ID ...]

Per run in the request (`--only` restricts that, for a trial; the other rows stay null): `RAW/<run_id>/FAILED.txt` gives
`render_failed`; otherwise replay_check.json (`pose_check.ok` false gives `render_failed`), the delivered files,
frames.json (run id, fps, size, one row per file, sha256, IHDR, frame times on the 0.04 s grid, `visual_overlays`
against the water hazards of the run's build_manifest.json) are checked.  Any other problem is a structure problem:
everything found is listed, nothing is written, the exit status is 1 (Video has to fix it).  Then, per run, the scene
text D saw is leak-scanned (a hit gives `leak_scan_failed`, no material), the three stills are stripped with
check_frames and verified, the clip is encoded and its tags are checked against the D3 whitelists of ffprobe and
exiftool (WP10-expert-DEVIATIONS D3: anything off the list is a structure stop), and the output names, the tool
output and what is left in the PNGs are leak-scanned (a hit there is a bug: stop).

OUT must be new.  It is written as a sibling temporary directory and renamed when complete:
`material/<run_id>/image_{a,b,c}.png, clip.mp4`, `wp10_renders.json` (the partial with only `render_status` and
`render_sha256` filled), `INTAKE-REPORT.json`, `SHA256SUMS`.  Verdicts are never read: from the evidence only
`as_built.hazards` of build_manifest.json, from the request only the fields in `Entry`.
"""

import argparse
import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from study.wp10 import sample_pages as sp
from study.wp10.form import build_wp10_form as bf
from study.wp10.form import check_frames as cf

REQUEST_SCHEMA = "wp10-render-request/v1"
VISIBLE_TEXT_SCHEMA = "wp10-visible-text/v1"
REPLAY_SCHEMA = "video-wp10-replay-check/v2"
REPORT_SCHEMA = "wp10-intake-report/v1"
STEP_S = 0.04  # capture grid: t_k = (k + 1) x 0.04 s
TOL = 1e-6
FPS = 25
SIZE = (1280, 720)
CLIP_FRAMES = 200
WATER_OFFSET_M = -0.005
PERL = "/usr/bin/perl"  # exiftool is a perl script
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
STILLS = (("image_a", "top_first.png"), ("image_b", "top_tstar.png"), ("image_c", "follow_tstar.png"))
OUT_FILES = {"image_a": "image_a.png", "image_b": "image_b.png", "image_c": "image_c.png", "clip": "clip.mp4"}
FIXED_FILES = ("top_first.png", "top_tstar.png", "follow_tstar.png", "frames.json", "replay_check.json", "clip")
ROW_KEYS = ("path", "camera", "capture_index", "episode_time_s", "width", "height", "sha256")
# Deviation D3 (PM R256): the section 2 line "no title, encoder, creation_time, handler_name tags" is read as an exact
# whitelist of what ffmpeg 7.0.2 writes with the registered options (the muxer's own constants).  Keys are compared
# case-sensitively, values character for character; a duplicate key, or any key, group or value off the list, is a
# structure stop.
FORMAT_TAGS = {"major_brand": "isom", "minor_version": "512", "compatible_brands": "isomiso2avc1mp41"}
STREAM_TAGS = {"language": "und", "handler_name": "VideoHandler", "vendor_id": "[0][0][0][0]", "encoder": "Lavc libx264"}
ZERO_DATE = "0000:00:00 00:00:00"
DEVIATIONS = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP10-expert-DEVIATIONS.md")  # D3 is registered there
RULE_ID = "WP10-expert-DEVIATIONS D3"
X264_NOTE = ("x264 SEI user data (x264 build and host-dependent threads) is kept per PM R257; clips are not "
             "guaranteed byte-reproducible on another machine")
EXIF_LINE = re.compile(r"^\[(\w+)\]\s+(\w+)\s+: (.*)$")  # exiftool -a -G1 -s; the value is not stripped
EXIF_IGNORED_GROUPS = ("System", "ExifTool")  # not in the file's content
EXIF_PINNED = {  # (group, tag) -> value; every one must be present
    ("QuickTime", "MajorBrand"): "MP4 Base Media v1 [IS0 14496-12:2003]",
    ("QuickTime", "MinorVersion"): "0.2.0",
    ("QuickTime", "CompatibleBrands"): "isom, iso2, avc1, mp41",
    ("QuickTime", "HandlerType"): "Metadata",
    ("QuickTime", "HandlerVendorID"): "Apple",
    ("Track1", "HandlerType"): "Video Track",
    ("Track1", "HandlerDescription"): "VideoHandler",
    ("Track1", "MediaLanguageCode"): "und",
    ("Track1", "CompressorID"): "avc1",
    ("Track1", "CompressorName"): "Lavc libx264",
    **{(g, t): ZERO_DATE for g, t in (("QuickTime", "CreateDate"), ("QuickTime", "ModifyDate"),
                                      ("Track1", "TrackCreateDate"), ("Track1", "TrackModifyDate"),
                                      ("Track1", "MediaCreateDate"), ("Track1", "MediaModifyDate"))},
}
EXIF_NAMES = {  # structure tags: the name only
    "File": ("FileType", "FileTypeExtension", "MIMEType"),
    "QuickTime": ("MediaDataSize", "MediaDataOffset", "MovieHeaderVersion", "TimeScale", "Duration", "PreferredRate",
                  "PreferredVolume", "MatrixStructure", "PreviewTime", "PreviewDuration", "PosterTime", "SelectionTime",
                  "SelectionDuration", "CurrentTime", "NextTrackID"),
    "Track1": ("TrackHeaderVersion", "TrackID", "TrackDuration", "TrackLayer", "TrackVolume", "MatrixStructure",
               "ImageWidth", "ImageHeight", "MediaHeaderVersion", "MediaTimeScale", "MediaDuration", "GraphicsMode",
               "OpColor", "SourceImageWidth", "SourceImageHeight", "XResolution", "YResolution", "BitDepth",
               "BufferSize", "MaxBitrate", "AverageBitrate", "VideoFrameRate"),
    "Composite": ("ImageSize", "Megapixels", "AvgBitrate", "Rotation"),
}


class IntakeError(Exception):
    """A structure problem or a bug: nothing is written.  `problems` lists everything that was found."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Entry:
    """The request fields that are read (no diagnostics, no evidence hashes)."""

    run_id: str
    t_star_s: float
    window_start_s: float | None
    window_end_s: float | None
    episode_start_s: float
    episode_end_s: float
    flags: tuple[str, ...]
    evidence_dir: str


@dataclass
class RunResult:
    run_id: str
    status: str | None = None  # None until decided
    reason: str | None = None
    checks: list[str] = field(default_factory=list)
    video_sha256: dict = field(default_factory=dict)
    output_sha256: dict | None = None
    leak_hits: list[str] = field(default_factory=list)
    clip: dict | None = None
    problems: list[str] = field(default_factory=list)


# ---------- small helpers ----------


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_json(path: Path, what: str) -> tuple[object, bytes]:
    try:
        data = path.read_bytes()
        return sp.parse_json(data, what), data
    except (OSError, sp.CandidateTableError) as err:
        raise IntakeError([f"{what}: cannot read {path}: {err}"]) from err


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def is_num(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def near(a: object, b: float, tol: float = TOL) -> bool:
    return is_num(a) and abs(a - b) <= tol


def several(label: str, items: Sequence[str], limit: int = 3) -> str:
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return f"{label}: {'; '.join(items[:limit])}{more}"


def strings_of(obj: object) -> Iterator[str]:
    """Every key and string value of a parsed JSON document."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield str(key)
            yield from strings_of(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from strings_of(value)


def git_head() -> dict:
    repo = Path(__file__).resolve().parents[2]
    try:
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True,
                                    check=True).stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "dirty": None}
    return {"commit": head, "dirty": dirty}


# ---------- the capture grid ----------


def grid_t(k: int) -> float:
    return (k + 1) * STEP_S


def nearest_k(t_star_s: float) -> int:
    """The grid index nearest to t*, the earlier one on a tie (compared with a 1e-6 tolerance)."""
    guess = max(0, round(t_star_s / STEP_S) - 1)
    best: tuple[float, int] | None = None
    for k in range(max(0, guess - 2), guess + 3):
        distance = abs(grid_t(k) - t_star_s)
        if best is None or distance < best[0] - TOL:
            best = (distance, k)
    assert best is not None
    return best[1]


def first_clip_k(window_start_s: float) -> int:
    """The smallest k with t_k > ws (a frame at ws itself is outside the window (ws, ws + 8])."""
    k = max(0, int(window_start_s / STEP_S) - 3)
    while not grid_t(k) > window_start_s + TOL:
        k += 1
    return k


def expected_rows(entry: Entry) -> dict[str, tuple[str, int]]:
    """path -> (camera, capture_index) of every file frames.json must list."""
    assert entry.window_start_s is not None
    k_star, k0 = nearest_k(entry.t_star_s), first_clip_k(entry.window_start_s)
    rows = {"top_first.png": ("top", 0), "top_tstar.png": ("top", k_star), "follow_tstar.png": ("follow", k_star)}
    for i in range(CLIP_FRAMES):
        rows[f"clip/frame_{i:04d}.png"] = ("top", k0 + i)
    return rows


# ---------- the Video delivery, run by run ----------


def check_replay(doc: object, run_id: str) -> tuple[list[str], str | None]:
    """(problems, render_failed reason or None)."""
    if not isinstance(doc, dict):
        return ["replay_check.json: not an object"], None
    problems = []
    if doc.get("schema_version") != REPLAY_SCHEMA:
        problems.append(f"replay_check.json: schema_version is {doc.get('schema_version')!r}, not {REPLAY_SCHEMA!r}")
    if doc.get("run_id") != run_id:
        problems.append(f"replay_check.json: run_id is {doc.get('run_id')!r}")
    pose = doc.get("pose_check")
    if not isinstance(pose, dict) or not isinstance(pose.get("ok"), bool):
        return [*problems, "replay_check.json: pose_check.ok is not true or false"], None
    if not pose["ok"]:
        return problems, str(pose.get("reason") or "pose_check.ok is false (no reason given)")
    for part in ("position", "quaternion"):
        violations = (pose.get(part) or {}).get("violations") if isinstance(pose.get(part), dict) else None
        if violations != 0 or isinstance(violations, bool):
            problems.append(f"replay_check.json: pose_check.ok is true but {part}.violations is {violations!r}")
    return problems, None


def check_overlays(doc: dict, water_ids: set[str]) -> list[str]:
    if "visual_overlays" not in doc:
        return ["frames.json: visual_overlays is missing"]
    overlays = doc["visual_overlays"]
    if not isinstance(overlays, list) or not all(isinstance(o, dict) for o in overlays):
        return ["frames.json: visual_overlays is not a list of objects"]
    ids = [o.get("hazard_id") for o in overlays]
    problems = []
    if not all(isinstance(i, str) for i in ids):
        return ["frames.json: a visual_overlays hazard_id is missing or not a string"]
    if len(ids) != len(set(ids)) or set(ids) != water_ids:
        problems.append(f"frames.json: visual_overlays hazard ids {sorted(map(str, ids))} are not the water hazards "
                        f"{sorted(water_ids)} of build_manifest.json")
    bad = [str(o.get("hazard_id")) for o in overlays if not near(o.get("offset_m"), WATER_OFFSET_M, 1e-9)]
    if bad:
        problems.append(f"frames.json: visual_overlays offset_m is not {WATER_OFFSET_M} for {bad}")
    return problems


def water_ids_of(entry: Entry) -> set[str]:
    """The ids of the water hazards in as_built.hazards (the only evidence read)."""
    manifest, _ = load_json(Path(entry.evidence_dir) / "build_manifest.json", f"{entry.run_id} build_manifest.json")
    try:
        return {h["id"] for h in manifest["as_built"]["hazards"] if h.get("kind") == "water"}
    except (KeyError, TypeError, AttributeError) as err:
        raise IntakeError([f"{entry.run_id}: build_manifest.json has no usable as_built.hazards ({err!r})"]) from err


def check_frames_doc(doc: object, entry: Entry, run_dir: Path, water_ids: set[str]) -> tuple[list[str], dict]:
    """(problems, {file path: sha256 on disk}) for frames.json against the files and the request entry."""
    if not isinstance(doc, dict):
        return ["frames.json: not an object"], {}
    problems = []
    if doc.get("run_id") != entry.run_id:
        problems.append(f"frames.json: run_id is {doc.get('run_id')!r}")
    if not near(doc.get("fps"), FPS, 0):
        problems.append(f"frames.json: fps is {doc.get('fps')!r}, not {FPS}")
    if doc.get("size") != list(SIZE):
        problems.append(f"frames.json: size is {doc.get('size')!r}, not {list(SIZE)}")
    problems += check_overlays(doc, water_ids)
    rows = doc.get("files")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return [*problems, "frames.json: files is not a list of objects"], {}
    paths = [r.get("path") for r in rows]
    by_path = {r["path"]: r for r in rows if isinstance(r.get("path"), str)}
    expected = expected_rows(entry)
    if len(paths) != len(set(map(str, paths))):
        problems.append("frames.json: a path is listed twice")
    absent, extra = sorted(set(expected) - set(by_path)), sorted(set(by_path) - set(expected))
    if absent or extra:
        problems.append(f"frames.json: no row for {absent[:3]} ({len(absent)}), a row for no expected file {extra[:3]} ({len(extra)})")
    last = grid_t(expected[f"clip/frame_{CLIP_FRAMES - 1:04d}.png"][1])
    if entry.window_end_s is None or last > entry.window_end_s + TOL:
        problems.append(f"the last clip frame is at t = {last}, after the window end {entry.window_end_s}")
    wrong: dict[str, list[str]] = {}
    shas: dict[str, str] = {}
    for path, (camera, k) in expected.items():
        row = by_path.get(path)
        if row is None:
            continue
        if sorted(row) != sorted(ROW_KEYS):
            wrong.setdefault("row keys", []).append(f"{path} has {sorted(row)}")
            continue
        if row["camera"] != camera:
            wrong.setdefault("camera", []).append(f"{path} is {row['camera']!r}, expected {camera}")
        if row["capture_index"] != k or isinstance(row["capture_index"], bool):
            wrong.setdefault("capture_index", []).append(f"{path} is {row['capture_index']!r}, expected {k}")
        if not near(row["episode_time_s"], grid_t(k)):
            wrong.setdefault("episode_time_s", []).append(f"{path} is {row['episode_time_s']!r}, expected {grid_t(k):.2f}")
        if [row["width"], row["height"]] != list(SIZE):
            wrong.setdefault("size", []).append(f"{path} is {row['width']!r}x{row['height']!r}")
        try:
            data = (run_dir / path).read_bytes()
            width, height = cf.png_size(cf.chunks(data)[0])
        except (OSError, cf.PngError) as err:
            wrong.setdefault("png", []).append(f"{path}: {err}")
            continue
        shas[path] = sha256_bytes(data)
        if (width, height) != SIZE:
            wrong.setdefault("IHDR", []).append(f"{path} is {width}x{height}")
        if row["sha256"] != shas[path]:
            wrong.setdefault("sha256", []).append(path)
    problems += [several(f"frames.json {label}", items) for label, items in wrong.items()]
    return problems, shas


def clip_digest(shas: dict[str, str]) -> str:
    """One sha256 over the lines `path sha256` of the clip frames."""
    return sha256_bytes("".join(f"{p} {shas[p]}\n" for p in sorted(shas) if p.startswith("clip/")).encode())


def inspect_run(entry: Entry, raw_dir: Path) -> RunResult:
    """Everything the delivery of one run must satisfy, before anything is encoded."""
    result = RunResult(entry.run_id)
    run_dir = raw_dir / entry.run_id
    if not run_dir.is_dir():
        result.problems.append(f"{run_dir} is not a directory")
        return result
    failed = run_dir / "FAILED.txt"
    if failed.is_file():
        data = failed.read_bytes()
        result.status, result.reason = "render_failed", data.decode("utf-8", "replace").strip()[:4000]
        result.checks, result.video_sha256 = ["FAILED.txt present"], {"FAILED.txt": sha256_bytes(data)}
        return result
    if entry.window_start_s is None or "episode_too_short" in entry.flags:
        result.problems.append("episode_too_short: the clip is not 200 frames, which this tool does not handle")
        return result
    try:
        replay, replay_bytes = load_json(run_dir / "replay_check.json", "replay_check.json")
    except IntakeError as err:
        result.problems += err.problems
        return result
    problems, reason = check_replay(replay, entry.run_id)
    result.problems += problems
    result.video_sha256["replay_check.json"] = sha256_bytes(replay_bytes)
    if reason is not None and not problems:
        result.status, result.reason, result.checks = "render_failed", reason, ["replay_check.json: pose_check.ok is false"]
        return result
    names = {p.name for p in run_dir.iterdir()}
    result.problems += [f"{n} is missing" for n in sorted(set(FIXED_FILES) - names)]
    result.problems += [f"{n} is not part of the delivery" for n in sorted(names - set(FIXED_FILES))]
    clip_dir = run_dir / "clip"
    want = {f"frame_{i:04d}.png" for i in range(CLIP_FRAMES)}
    have = {p.name for p in clip_dir.iterdir()} if clip_dir.is_dir() else set()
    if have != want:
        result.problems.append(f"clip/ must hold exactly frame_0000.png .. frame_{CLIP_FRAMES - 1:04d}.png: "
                               f"missing {sorted(want - have)[:3]} ({len(want - have)}), extra {sorted(have - want)[:3]} ({len(have - want)})")
    if result.problems:
        return result
    frames, frames_bytes = load_json(run_dir / "frames.json", "frames.json")
    problems, shas = check_frames_doc(frames, entry, run_dir, water_ids_of(entry))
    result.problems += problems
    result.video_sha256["frames.json"] = sha256_bytes(frames_bytes)
    result.video_sha256.update({p: shas[p] for _, p in STILLS if p in shas})
    result.video_sha256["clip_frames"] = clip_digest(shas)
    result.checks = ["replay_check.json: pose_check.ok", "delivered files", "frames.json: run_id, fps, size, rows",
                     "frames.json: sha256 and IHDR 1280x720 of all 203 PNGs", "frame times on the grid",
                     "frames.json: visual_overlays"]
    return result


# ---------- strip, encode, check ----------


def pixels(parsed: list[tuple[bytes, bytes, bytes]]) -> bytes:
    return b"".join(body for kind, body, _ in parsed if kind == b"IDAT")


def check_stripped(original: bytes, stripped: bytes) -> list[str]:
    """Only allowed chunks are left and the pixel data is the same bytes."""
    problems = cf.check_png("p01_a.png", stripped)[0]  # a form file name stands in: that rule is the form's, not ours
    kept, _ = cf.chunks(original)
    out, _ = cf.chunks(stripped)
    if pixels(kept) != pixels(out):
        problems.append("pixel data (IDAT) changed")
    if [raw for _, _, raw in out] != [raw for kind, _, raw in kept if kind in cf.ALLOWED]:
        problems.append("the chunks are not the allowed ones of the original, byte for byte")
    return problems


def png_text(data: bytes) -> list[str]:
    """Printable text left in the chunks other than the pixel data."""
    found = []
    for kind, body, _ in cf.chunks(data)[0]:
        if kind != b"IDAT":
            found += [m.decode("ascii") for m in re.findall(rb"[\x20-\x7e]{4,}", body)]
    return found


def tag_problems(label: str, tags: object, want: dict[str, str]) -> list[str]:
    """The key set must be exactly `want`'s and every value exactly its value (case, spaces, type)."""
    if not isinstance(tags, dict):
        return [f"ffprobe: {label} tags are {tags!r}, expected exactly {sorted(want)}"]
    missing, extra = sorted(set(want) - set(tags)), sorted(set(tags) - set(want))
    wrong = [k for k in want if k in tags and tags[k] != want[k]]
    if not (missing or extra or wrong):
        return []
    return [f"ffprobe: {label} tags: missing {missing}, not allowed {extra}, wrong value "
            f"{[(k, tags[k]) for k in wrong]} (the D3 whitelist is {want})"]


def check_probe(doc: object) -> list[str]:
    """ffprobe -show_format -show_streams -show_chapters -show_programs -of json (D3)."""
    streams = doc.get("streams") if isinstance(doc, dict) else None
    fmt = doc.get("format") if isinstance(doc, dict) else None
    if not isinstance(streams, list) or len(streams) != 1 or not isinstance(streams[0], dict) or not isinstance(fmt, dict):
        return [f"ffprobe: expected exactly one stream (no audio) and a format, got streams {streams!r}"]
    s = streams[0]
    problems = []
    for key, want in (("codec_type", "video"), ("codec_name", "h264"), ("width", SIZE[0]), ("height", SIZE[1]),
                      ("nb_frames", str(CLIP_FRAMES))):
        if s.get(key) != want:
            problems.append(f"ffprobe: {key} is {s.get(key)!r}, expected {want!r}")
    if fmt.get("nb_streams") != 1:
        problems.append(f"ffprobe: format.nb_streams is {fmt.get('nb_streams')!r}, expected 1")
    try:
        if abs(float(fmt.get("duration")) - sp.CLIP_S) > 0.04:
            problems.append(f"ffprobe: duration is {fmt.get('duration')}, expected {sp.CLIP_S} +- 0.04")
    except (TypeError, ValueError):
        problems.append(f"ffprobe: no duration ({fmt.get('duration')!r})")
    for key in ("chapters", "programs"):
        if doc.get(key) != []:
            problems.append(f"ffprobe: {key} is {doc.get(key)!r}, expected []")
    return [*problems, *tag_problems("format", fmt.get("tags"), FORMAT_TAGS), *tag_problems("stream", s.get("tags"), STREAM_TAGS)]


def parse_exif(text: str) -> tuple[dict[tuple[str, str], str], list[str]]:
    """{(group, tag): value} of `exiftool -a -G1 -s`; a line that does not parse or repeats a tag is a problem."""
    lines = text.split("\n")
    problems = [] if lines[-1] == "" and len(lines) > 1 else ["exiftool: no output, or it does not end with a newline"]
    rows: dict[tuple[str, str], str] = {}
    for line in lines[:-1]:
        match = EXIF_LINE.match(line)
        if match is None:
            problems.append(f"exiftool: the line {line!r} is not [group] tag : value")
        elif match.group(1, 2) in rows:
            problems.append(f"exiftool: [{match.group(1)}] {match.group(2)} is listed twice")
        else:
            rows[match.group(1, 2)] = match.group(3)
    return rows, problems


def check_exif(text: str) -> list[str]:
    """`exiftool -a -G1 -s` (no -n) against the D3 whitelist: pinned values, structure tags by name, nothing else."""
    rows, problems = parse_exif(text)
    for (group, name), value in rows.items():
        if group in EXIF_IGNORED_GROUPS:
            continue
        if (group, name) in EXIF_PINNED:
            if value != EXIF_PINNED[group, name]:
                problems.append(f"exiftool: [{group}] {name} = {value!r}, expected {EXIF_PINNED[group, name]!r}")
        elif name not in EXIF_NAMES.get(group, ()):
            problems.append(f"exiftool: [{group}] {name} = {value!r} is not on the D3 list")
    problems += [f"exiftool: [{g}] {n} is missing" for g, n in EXIF_PINNED if (g, n) not in rows]
    return problems


class Toolchain:
    """ffmpeg, ffprobe and exiftool by absolute path (never found on PATH); tests replace the methods."""

    def __init__(self, ffmpeg: Path, ffprobe: Path, exiftool: Path) -> None:
        self.ffmpeg, self.ffprobe, self.exiftool = ffmpeg, ffprobe, exiftool

    def _run(self, argv: Sequence[str], cwd: Path | None = None) -> str:
        done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900, stdin=subprocess.DEVNULL)
        if done.returncode:
            raise IntakeError([f"{argv[0]} exited {done.returncode}: {done.stderr.strip()[:500]}"])
        return done.stdout

    def info(self) -> dict:
        def tool(path: Path, argv: list[str], pick: Callable[[list[str]], str] = lambda lines: lines[0]) -> dict:
            lines = [line for line in self._run(argv).strip().splitlines() if line.strip()]
            return {"path": str(path), "version": pick(lines), "sha256": sha256_file(path)}

        perl = tool(Path(PERL), [PERL, "-v"], lambda lines: lines[0].strip())  # "This is perl 5, version ..."
        return {"ffmpeg": tool(self.ffmpeg, [str(self.ffmpeg), "-version"]),
                "ffprobe": tool(self.ffprobe, [str(self.ffprobe), "-version"]),
                "exiftool": {**tool(self.exiftool, [PERL, str(self.exiftool), "-ver"]), "interpreter": perl}}

    def encode(self, frames: Path, out: Path) -> None:
        """The section 2 options, plus the input frame rate and the encoder."""
        self._run([str(self.ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS), "-i",
                   str(frames), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-map_metadata", "-1", "-map_chapters", "-1",
                   "-fflags", "+bitexact", "-flags:v", "+bitexact", "-an", str(out)])

    def probe(self, clip: Path) -> dict:  # run in the clip's directory on the bare name: the output holds no path
        out = self._run([str(self.ffprobe), "-v", "error", "-show_format", "-show_streams", "-show_chapters",
                         "-show_programs", "-of", "json", clip.name], cwd=clip.parent)
        try:
            return sp.parse_json(out.encode("utf-8"), "ffprobe output")  # a repeated key is refused
        except sp.CandidateTableError as err:
            raise IntakeError([f"{clip.name}: {err}"]) from err

    def exif(self, clip: Path) -> str:
        return self._run([PERL, str(self.exiftool), "-a", "-G1", "-s", clip.name], cwd=clip.parent)


def materialize(entry: Entry, result: RunResult, raw_dir: Path, tmp: Path, tools: Toolchain,
                rules: Sequence[bf.LeakRule], scene_text: Sequence[str]) -> None:
    """Strip, encode and scan one run that passed inspect_run; fills `result`."""
    hits = bf.leak_hits([(f"scene text {i}: {text!r}", text) for i, text in enumerate(scene_text)], rules)
    if hits:
        result.status, result.reason, result.leak_hits = "leak_scan_failed", "the scene text hits the leak scan", hits
        result.checks.append("scene text leak scan: hit")
        return
    run_dir, out_dir = raw_dir / entry.run_id, tmp / "material" / entry.run_id
    out_dir.mkdir(parents=True)
    for key, name in STILLS:
        data = (run_dir / name).read_bytes()
        if sha256_bytes(data) != result.video_sha256[name]:
            raise IntakeError([f"{entry.run_id}: {name} changed since it was checked"])
        stripped, _ = cf.strip_png(data)
        problems = check_stripped(data, stripped)
        if problems:
            raise IntakeError([f"{entry.run_id}: {OUT_FILES[key]}: {p}" for p in problems])
        with open(out_dir / OUT_FILES[key], "xb") as handle:
            handle.write(stripped)
    result.checks.append("stills: stripped, only allowed chunks, pixel data identical")
    frames = {f"clip/frame_{i:04d}.png": sha256_file(run_dir / "clip" / f"frame_{i:04d}.png") for i in range(CLIP_FRAMES)}
    if clip_digest(frames) != result.video_sha256["clip_frames"]:
        raise IntakeError([f"{entry.run_id}: the clip frames changed since they were checked"])
    tools.encode(run_dir / "clip" / "frame_%04d.png", out_dir / OUT_FILES["clip"])
    probe, exif = tools.probe(out_dir / OUT_FILES["clip"]), tools.exif(out_dir / OUT_FILES["clip"])
    problems = [*check_probe(probe), *check_exif(exif)]
    if problems:
        raise IntakeError([f"{entry.run_id}: clip.mp4: {p}" for p in problems])
    result.checks.append("clip: ffprobe (one h264 1280x720 stream, 200 frames, 8 s) and the D3 tag whitelists (ffprobe, exiftool)")
    texts = [(f"{entry.run_id} ffprobe: {s!r}", s) for s in strings_of(probe)]
    texts += [(f"{entry.run_id} exiftool: {line!r}", line) for line in exif.split("\n")]  # every line, ignored groups too
    texts += [(f"{entry.run_id} {OUT_FILES[key]} chunk text: {s!r}", s) for key, _ in STILLS
              for s in png_text((out_dir / OUT_FILES[key]).read_bytes())]
    hits = bf.leak_hits(texts, rules)
    if hits:
        raise IntakeError([f"BUG: the metadata, not the scene, hits the leak scan: {h}" for h in hits])
    result.checks.append("leak scan: file names, ffprobe and exiftool strings, PNG chunk text, scene text")
    s = probe["streams"][0]
    result.clip = {"codec": s["codec_name"], "size": [s["width"], s["height"]], "frames": int(s["nb_frames"]),
                   "duration_s": float(probe["format"]["duration"])}
    result.status = "ok"
    result.output_sha256 = {key: sha256_file(out_dir / name) for key, name in OUT_FILES.items()}


# ---------- inputs and outputs ----------


def load_request(path: Path) -> tuple[dict, list[Entry], bytes]:
    doc, data = load_json(path, "request")
    if not isinstance(doc, dict) or doc.get("schema") != REQUEST_SCHEMA or not isinstance(doc.get("entries"), list):
        raise IntakeError([f"request: not a {REQUEST_SCHEMA} file"])
    entries, problems = [], []
    for i, e in enumerate(doc["entries"]):
        try:
            window = (e["window_start_s"], e["window_end_s"])
            entry = Entry(e["run_id"], e["t_star_s"], *window, e["episode_start_s"], e["episode_end_s"],
                          tuple(e["flags"]), e["evidence_dir"])
        except (KeyError, TypeError) as err:
            problems.append(f"request.entries[{i}]: {err!r}")
            continue
        numbers = [entry.t_star_s, entry.episode_start_s, entry.episode_end_s, *(w for w in window if w is not None)]
        if not isinstance(entry.run_id, str) or not RUN_ID.fullmatch(entry.run_id) or not all(map(is_num, numbers)) \
                or not isinstance(entry.evidence_dir, str):
            problems.append(f"request.entries[{i}]: run_id, times or evidence_dir are not usable")
        entries.append(entry)
    ids = [e.run_id for e in entries]
    if len(ids) != len(set(ids)):
        problems.append("request: a run_id is listed twice")
    if problems:
        raise IntakeError(problems)
    return doc, entries, data


def standin(doc: object) -> object:
    """A copy of a renders document in which a row with an execution and no status gets a stand-in one (parse check only)."""
    doc = copy.deepcopy(doc)
    for row in doc["rows"]:  # type: ignore[index]
        if row["execution_role"] is not None and row["render_status"] is None:
            row["render_status"] = "render_failed"
    return doc


def check_inputs(request: dict, partial_bytes: bytes, partial: object, entries: Sequence[Entry],
                 todo: Sequence[Entry], only: bool) -> dict[str, dict]:
    """The partial must be the one the request was made for; returns its rows by run_id."""
    problems = []
    if request.get("renders_partial_sha256") != sha256_bytes(partial_bytes):
        problems.append("the partial's sha256 is not the request's renders_partial_sha256")
    try:
        sp.parse_renders(standin(partial))  # the unfilled partial itself has null statuses, which the parser refuses
    except (sp.CandidateTableError, KeyError, TypeError) as err:
        raise IntakeError([*problems, f"partial: {err!r}"]) from err
    if dumps(partial) != partial_bytes.decode("utf-8"):
        problems.append("partial: not written as json.dumps(indent=2, ensure_ascii=False) + newline, so it cannot be "
                        "refilled without changing other bytes")
    rows = {r["run_id"]: r for r in partial["rows"]}  # type: ignore[index]
    with_execution = {rid for rid, r in rows.items() if r["execution_role"] is not None}
    if not only and with_execution != {e.run_id for e in entries}:
        problems.append("the rows of the partial with an execution are not the request's entries: "
                        f"{sorted(with_execution ^ {e.run_id for e in entries})[:5]}")
    for e in todo:
        row = rows.get(e.run_id)
        if row is None or row["execution_role"] is None:
            problems.append(f"{e.run_id}: no partial row with an execution")
            continue
        if row["render_status"] is not None or row["render_sha256"] is not None:
            problems.append(f"{e.run_id}: the partial row already has a render_status")
        if not near(row["episode_start_s"], e.episode_start_s) or not near(row["episode_end_s"], e.episode_end_s) \
                or (row["t_star_s"] is not None and not near(row["t_star_s"], e.t_star_s)):
            problems.append(f"{e.run_id}: t* or the episode bounds differ between the request and the partial")
        elif row["t_star_s"] is None and not near(e.t_star_s, (row["episode_start_s"] + row["episode_end_s"]) / 2):
            problems.append(f"{e.run_id}: a midpoint row (t* null in the partial) needs the request's t* to be the middle "
                            f"of the episode, got {e.t_star_s}")
        window = sp.clip_window(e.t_star_s, e.episode_start_s, e.episode_end_s)
        if window is None or e.window_start_s is None:
            if not (window is None and e.window_start_s is None):
                problems.append(f"{e.run_id}: the request's window is not clip_window of its t* and episode")
        elif not near(e.window_start_s, window[0]) or not near(e.window_end_s, window[1]):
            problems.append(f"{e.run_id}: the request's window is not clip_window of its t* and episode")
    if problems:
        raise IntakeError(problems)
    return rows


def load_visible_text(path: Path, wanted: Sequence[str], all_ids: Sequence[str]) -> tuple[dict[str, list[str]], bytes]:
    doc, data = load_json(path, "visible-text")
    if not isinstance(doc, dict) or doc.get("schema") != VISIBLE_TEXT_SCHEMA or not isinstance(doc.get("runs"), dict) \
            or set(doc) != {"schema", "runs"}:
        raise IntakeError([f"visible-text: not a {VISIBLE_TEXT_SCHEMA} file"])
    runs = doc["runs"]
    problems = [f"visible-text: no entry for {rid}" for rid in wanted if rid not in runs]
    problems += [f"visible-text: {rid!r} is not a run of the request" for rid in runs if rid not in all_ids]
    problems += [f"visible-text: {rid} is not a list of strings" for rid, v in runs.items()
                 if not isinstance(v, list) or not all(isinstance(s, str) for s in v)]
    if problems:
        raise IntakeError(problems)
    return runs, data


def write_outputs(tmp: Path, partial: dict, results: dict[str, RunResult], header: dict) -> None:
    doc = copy.deepcopy(partial)
    for row in doc["rows"]:
        r = results.get(row["run_id"])
        if r is not None:
            row["render_status"], row["render_sha256"] = r.status, r.output_sha256
    (tmp / "wp10_renders.json").write_text(dumps(doc), encoding="utf-8")
    counts = {s: sum(r.status == s for r in results.values()) for s in sp.RENDER_STATUSES}
    report = {"schema": REPORT_SCHEMA, **header, "counts": {"runs": len(results), **counts},
              "runs": [{"run_id": r.run_id, "status": r.status, "reason": r.reason, "checks": r.checks,
                        "video_sha256": r.video_sha256, "output_sha256": r.output_sha256, "leak_hits": r.leak_hits,
                        "clip": r.clip} for r in results.values()]}
    (tmp / "INTAKE-REPORT.json").write_text(dumps(report), encoding="utf-8")
    files = sorted(p for p in tmp.rglob("*") if p.is_file())
    (tmp / "SHA256SUMS").write_text("".join(f"{sha256_file(p)}  {p.relative_to(tmp)}\n" for p in files), encoding="utf-8")


def check_renders_file(path: Path, only: bool) -> None:
    """The written file must pass the sampler's parser; with --only the rows left null get a stand-in status first."""
    doc, _ = load_json(path, "wp10_renders.json")
    try:
        sp.parse_renders(standin(doc) if only else doc)
    except sp.CandidateTableError as err:
        raise IntakeError([f"wp10_renders.json does not pass parse_renders: {err}"]) from err


def intake(*, request: Path, partial: Path, raw_dir: Path, out_dir: Path, visible_text: Path, tools: Toolchain,
           denylist: Path | None = None, deviations: Path = DEVIATIONS, only: Sequence[str] | None = None,
           log: Callable[[str], None] = lambda _: None) -> dict:
    """Runs the intake; raises IntakeError (nothing written) or returns the report."""
    denylist = denylist or bf.DENYLIST
    if out_dir.exists():
        raise IntakeError([f"{out_dir} already exists: give a new directory"])
    if not out_dir.parent.is_dir():
        raise IntakeError([f"{out_dir.parent} is not a directory"])
    if not denylist.is_file():
        raise IntakeError([f"the denylist {denylist} does not exist: real material is not scanned without the author names"])
    try:
        deviations_bytes = deviations.read_bytes()
    except OSError as err:
        raise IntakeError([f"the deviations file {deviations} (D3 is registered there) cannot be read: {err}"]) from err
    if b"D3" not in deviations_bytes:
        raise IntakeError([f"{deviations} does not mention D3: not the registered deviations file"])
    rules = bf.leak_rules(denylist)
    names = bf.leak_hits([(f"output file name {n}", n) for n in OUT_FILES.values()], rules)
    if names:
        raise IntakeError([f"BUG: {h}" for h in names])
    request_doc, entries, request_bytes = load_request(request)
    unknown = sorted(set(only or ()) - {e.run_id for e in entries})
    if unknown:
        raise IntakeError([f"--only: {unknown} are not in the request"])
    todo = [e for e in entries if only is None or e.run_id in only]
    partial_doc, partial_bytes = load_json(partial, "partial")
    check_inputs(request_doc, partial_bytes, partial_doc, entries, todo, only is not None)
    scene_text, vt_bytes = load_visible_text(visible_text, [e.run_id for e in todo], [e.run_id for e in entries])
    problems: list[str] = []
    results: dict[str, RunResult] = {}
    for entry in todo:
        try:
            results[entry.run_id] = inspect_run(entry, raw_dir)
        except IntakeError as err:
            problems += [f"{entry.run_id}: {p}" for p in err.problems]
            continue
        problems += [f"{entry.run_id}: {p}" for p in results[entry.run_id].problems]
    if problems:
        raise IntakeError(problems)
    header = {"created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "generator": {"module": "study.wp10.intake_renders", **git_head()},
              "request": {"path": str(request), "sha256": sha256_bytes(request_bytes)},
              "partial": {"path": str(partial), "sha256": sha256_bytes(partial_bytes)},
              "visible_text": {"path": str(visible_text), "sha256": sha256_bytes(vt_bytes)},
              "denylist": {"path": str(denylist), "sha256": sha256_file(denylist)},
              "deviations": {"path": str(deviations), "sha256": sha256_bytes(deviations_bytes), "rule": RULE_ID},
              "note": X264_NOTE, "tools": tools.info(),
              "only": list(only) if only is not None else None}
    tmp = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.", suffix=".tmp", dir=out_dir.parent))
    try:
        for n, entry in enumerate(todo, start=1):
            if results[entry.run_id].status is None:
                materialize(entry, results[entry.run_id], raw_dir, tmp, tools, rules, scene_text[entry.run_id])
            log(f"[{n}/{len(todo)}] {entry.run_id}: {results[entry.run_id].status}")
        write_outputs(tmp, partial_doc, results, header)  # type: ignore[arg-type]
        check_renders_file(tmp / "wp10_renders.json", only is not None)
        if out_dir.exists():
            raise IntakeError([f"{out_dir} appeared while the intake ran"])
        tmp.chmod(0o755)
        os.rename(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return json.loads((out_dir / "INTAKE-REPORT.json").read_text(encoding="utf-8"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="check the deliveries, write the material files and the filled renders file")
    for name in ("request", "partial", "raw-dir", "out-dir", "visible-text", "ffmpeg", "ffprobe", "exiftool"):
        b.add_argument(f"--{name}", required=True, type=Path)
    b.add_argument("--denylist", type=Path, default=None, help=f"default {bf.DENYLIST}")
    b.add_argument("--deviations", type=Path, default=DEVIATIONS, help=f"recorded in the report; default {DEVIATIONS}")
    b.add_argument("--only", nargs="+", metavar="RUN_ID", help="a trial: only these runs; the other rows stay null")
    args = parser.parse_args(argv)
    for tool in (args.ffmpeg, args.ffprobe, args.exiftool):
        if not tool.is_absolute() or not tool.is_file():
            print(f"PROBLEM {tool}: tools are given by absolute path", file=sys.stderr)
            return 1
    try:
        report = intake(request=args.request, partial=args.partial, raw_dir=args.raw_dir, out_dir=args.out_dir,
                        visible_text=args.visible_text, tools=Toolchain(args.ffmpeg, args.ffprobe, args.exiftool),
                        denylist=args.denylist, deviations=args.deviations, only=args.only, log=print)
    except IntakeError as err:
        for problem in err.problems:
            print(f"PROBLEM {problem}", file=sys.stderr)
        print(f"{len(err.problems)} problem(s): nothing written", file=sys.stderr)
        return 1
    print(f"written to {args.out_dir}: {report['counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
