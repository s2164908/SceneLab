"""Narration v2 for the overall demo and the seven single clips (V12b-1; U33, U34, U36, U38, R41):
the narration as data, its synthesis, the real-duration timeline and the subtitles.

The data, ``video/narration/v2.json`` (``load_data``), holds per video and segment:

* ``text``: the spoken text exactly as approved, i.e. the "narration v2" column of the PM-checked
  notes file (R41 applied), which ``parse_notes`` reads back so the two cannot drift; bracketed
  "(R41 ...)" notes and the ⚑ notes after ``<br>`` are not spoken, "= N3" rows take N3's text;
* ``spoken``: what the TTS reads, ``spoken_form(text, data["pronunciation"])``; it differs from
  ``text`` only by the listed respellings (spoken form vs display form, never meaning);
* ``picture``: the notes' picture cell (``ref``) and its parts (title, clip, montage window, card)
  with seconds: ``s`` from the approved V12 proposal's §3 "picture s" column and ``min_s`` from
  the notes' "min picture s" column (the shortest approved window); a montage part's length comes
  from ``video.make_physics_montage.plan_window`` (``montage_windows``);
* ``on_screen``: what is shown over the segment (title, labels, result labels, lower-third
  prompt, D1 / D2, source line) with its timing intent.

Commands (outputs below ``VIDEO_ROOT/raw/narration/v2``; the timelines below ``.../v2b``, R62)::

    video/.venv/bin/python -m video.narrate check
    video/.venv/bin/python -m video.narrate synth [--replace] [--threads N]
    video/.venv/bin/python -m video.narrate rerun [--threads N]
    video/.venv/bin/python -m video.narrate compare
    video/.venv/bin/python -m video.narrate phonemes
    video/.venv/bin/python -m video.narrate timeline [--montage-windows code|data] [--moments clips|none]
        [--narration-root DIR] [--timeline-root DIR]

* ``check``: the data against the notes file (texts, word counts, sha256), no forbidden words.
* ``synth``: verifies the model and voices files against ``models-v1.1.sha256`` (``verify_models``;
  a mismatch refuses before anything runs), then runs ``video/tts_worker.py`` with the TTS venv's
  python (``-I``, an allowlisted environment: no credential reaches it) to write
  ``<video>/<segment>.wav`` (U36: kokoro ``bm_george``, ``en-gb``, speed 1.1) and
  ``<video>/narration.json`` (engine and versions, model and voices sha256, voice, lang, speed,
  per segment the text sha256, wav sha256 and duration read back from the wav).
* ``rerun``: synthesizes everything again into ``raw/narration/v2-rerun`` and records in every
  ``narration.json`` whether each wav's sha256 is the same, and else whether the durations are and
  how far the samples differ (the first run's wavs are kept); ``compare`` redoes only that record.
  Kokoro is not byte-reproducible (``KOKORO_REPRODUCIBILITY``): ``narration.json`` and the
  timeline say so and pin the wav files used (the first run's) by sha256.
* ``phonemes``: the phonemes Kokoro reads for every spoken text (the pronunciation check; no audio).
* ``timeline``: U38 (a title shows 2.5 s; each segment lasts max(narration audio + 0.5 s, its
  picture window)) with R46 (a): every window is its minimum window (the notes' "min picture s"),
  lengthened only so that it holds its decisive moment (goal, stop, release, fall, ...) with at
  least 1 s after it; both conditions are checked and recorded per segment. R-V51: segments in one
  ``group`` (demo N7+N8, montage PM-N0..N2) are one unit, max(Σ(audio_i + 0.5 s), Σwindows) (R-V51 as
  amended: every member narration keeps its own 0.5 s), their
  narrations one after the other, 0.5 s apart, none before its own picture; the group, its members
  and the literal per-segment figure are recorded. Writes per video ``timeline.json`` and a
  non-burned ``<video>.srt`` (sentence cues of at most about ``MAX_CUE_S``, timed on the pinned
  wav's own pauses). The overall demo must be at most ``DEMO_CAP_S``: over it nothing is cut, the
  overshoot is reported and the exit code is ``EXIT_OVER_CAP``. Every check and the cap are
  reported first; a failed check exits ``EXIT_CHECK_FAILED`` whether or not the run is also over the
  cap. ``timeline.json`` and ``narration.json`` record the code (commit, dirty) that wrote them.
  R62 (changes R-V52 / U23): in ``MOMENT_TAIL_VIDEOS`` (site_tasks, adversarial) a recording's
  window ends 2 s after its decisive moment, lengthened only for the narration + 0.5 s. The
  timelines are read from the pinned wavs of ``raw/narration/v2`` (``--narration-root``) and
  written to ``raw/narration/v2b`` (``--timeline-root``): v2's own timelines are review cut v2's
  inputs, and the command refuses to write there.

Standard library only (plus ``video.preflight``; ``timeline`` imports the montage builder lazily).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import textwrap
import wave
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from video import preflight

REPO: Final = Path(__file__).resolve().parents[1]
DATA_PATH: Final = Path(__file__).with_name("narration") / "v2.json"
WORKER: Final = Path(__file__).with_name("tts_worker.py")
TTS_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/tts")
TTS_PYTHON: Final = TTS_ROOT / ".venv" / "bin" / "python"
MODELS_SHA_FILE: Final = TTS_ROOT / "models-v1.1.sha256"
MODEL_FILE: Final = "models-v1.1/kokoro-v1.0.onnx"  # as named in MODELS_SHA_FILE, relative to TTS_ROOT
VOICES_FILE: Final = "models-v1.1/voices-v1.0.bin"

VIDEOS: Final = (
    "overall_demo", "system_walkthrough", "pipe_a_vs_d", "pipe_d_lineage",
    "physics_montage", "site_tasks", "physics_fix", "adversarial",
)  # fmt: skip
DEMO: Final = "overall_demo"
FORBIDDEN_WORDS: Final = ("byte-identical", "identical")  # never spoken (V12 §3 caveat)
TITLE_S: Final = 2.5  # U38: a title shows 2.5 s
PAD_S: Final = 0.5  # U38: a segment lasts at least its narration + 0.5 s
DEMO_CAP_S: Final = 300.0
OUT_DIR: Final = ("raw", "narration", "v2")
RERUN_DIR: Final = ("raw", "narration", "v2-rerun")
# R62: the timelines (and srt) live here, read from the pinned wavs of OUT_DIR; OUT_DIR's own
# timelines are review cut v2's inputs and are never written again (the timeline command refuses).
TIMELINE_DIR: Final = ("raw", "narration", "v2b")
DEFAULT_THREADS: Final = 4
EXIT_OVER_CAP: Final = 5
EXIT_CHECK_FAILED: Final = 6
# Which picture seconds: the notes' "min picture s" (R46, the default) or V12 §3 "picture s".
POLICIES: Final = ("min", "v12")
DEFAULT_POLICY: Final = "min"
MOMENT_AFTER_S: Final = 1.0  # R46: a window holds its decisive moment with at least this after it
# R62 (PM; changes R-V52 and the user's U23 "full-length single clips"): in these single videos a
# recording's window ends MOMENT_TAIL_S after its decisive moment instead of running to the
# recording's end, so the segment lasts max(moment + 2 s, narration + 0.5 s) (U38, R46 kept); the
# full episodes stay in raw. They are the singles whose picture stood still after the moment
# (V11c (c)2, the 128x72 grey static-stretch measure); the demo and the other singles keep R46 (a).
MOMENT_TAIL_VIDEOS: Final = ("site_tasks", "adversarial")
MOMENT_TAIL_S: Final = 2.0
MOMENT_TAIL_RULE: Final = (
    "R62 (changes R-V52, U23): in site_tasks and adversarial each recording's window ends 2 s after its"
    " decisive moment, lengthened only where the narration + 0.5 s needs more (U38); R46's checks hold"
)
MAX_CUE_S: Final = 7.0  # subtitles: a cue lasts at most about this
KOKORO_REPRODUCIBILITY: Final = {
    "byte_reproducible": False,
    "statement": "Kokoro synthesis (kokoro-onnx 0.6.1, kokoro-v1.0.onnx) is not byte-reproducible: the same"
    " text, model, voice, speed and threads give different wav bytes on every run, even within one process"
    " with one thread. The wav files used are the first run's, pinned by sha256 in wavs_used; a"
    " re-synthesis cannot reproduce them.",
}
# Parts that take the extra time when the narration is longer than the picture (titles keep 2.5 s).
STRETCH_KINDS: Final = ("clip", "montage", "grid", "card", "end_card")
MONTAGE_FPS: Final = 25

SegmentRow = dict[str, Any]


class DataError(ValueError):
    """The narration data is inconsistent (with itself or with the notes)."""


class ModelMismatch(ValueError):
    """A model file is not the one ``models-v1.1.sha256`` names: nothing is synthesized."""


# =============================================================================================
# the notes file (read only): its narration and picture columns
# =============================================================================================

_ID = re.compile(r"^(?:[A-Z]{2}-)?N\d+$")
_SINGLE_HEADING = re.compile(r"^###\s+2\.\d+\s+(\w+)\s+\(single\)\s*$")
_REF = re.compile(r"^=\s*((?:[A-Z]{2}-)?N\d+)\b")
_R41_NOTE = re.compile(r"\s*\(R41\b.*\)\s*$")
_SEPARATOR = re.compile(r"^:?-{3,}:?$")


def _cells(line: str) -> list[str]:
    """A markdown table row's cells (split on unescaped pipes)."""
    parts = re.split(r"(?<!\\)\|", line.strip())
    return [p.strip() for p in parts[1:-1]]


def _video_for_heading(line: str) -> str | None:
    if re.match(r"^##\s+1\.\s+Overall demo\s*$", line):
        return DEMO
    m = _SINGLE_HEADING.match(line)
    return m.group(1) if m and m.group(1) in VIDEOS else None


def clean_narration(cell: str) -> str:
    """The spoken part of a notes narration cell: ⚑ notes after ``<br>`` and a trailing
    "(R41 ...)" note dropped, ``\\|`` unescaped, whitespace collapsed; "–" is no narration."""
    kept = [p for p in cell.split("<br>") if not p.strip().startswith("⚑")]
    text = " ".join(kept)
    text = _R41_NOTE.sub("", text).replace("\\|", "|")
    text = " ".join(text.split())
    return "" if text in ("–", "-") else text


def parse_notes(text: str) -> dict[str, list[dict[str, str]]]:
    """Every narration row of the notes per video, in order: ``id``, ``text`` (spoken, references
    resolved), ``picture`` (the picture cell as written) and ``words`` (the words cell).

    A row whose narration cell holds more unescaped pipes than the table has columns (N9's R41
    note quotes ``failed | BUDGET_EXHAUSTED``) gives the extra cells back to the narration."""
    rows: dict[str, list[dict[str, str]]] = {v: [] for v in VIDEOS}
    video: str | None = None
    header: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("#"):
            video, header = _video_for_heading(line), None
            continue
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = _cells(line)
        if header is None:
            header = cells
            continue
        if all(_SEPARATOR.match(c) for c in cells if c):
            continue
        if video is None or "narration v2" not in header or not _ID.match(cells[0]):
            continue
        n = header.index("narration v2")
        tail = len(header) - n - 1
        narration = "|".join(cells[n : len(cells) - tail])
        rows[video].append(
            {"id": cells[0], "raw": narration, "picture": cells[header.index("picture")],
             "words": cells[len(cells) - tail] if tail else ""}
        )  # fmt: skip
    by_id = {r["id"]: r for rs in rows.values() for r in rs}

    def resolve(rid: str, seen: tuple[str, ...] = ()) -> str:
        if rid in seen:
            raise DataError(f"notes: circular reference {' -> '.join((*seen, rid))}")
        cleaned = clean_narration(by_id[rid]["raw"])
        m = _REF.match(cleaned)
        return resolve(m.group(1), (*seen, rid)) if m else cleaned

    for rs in rows.values():
        for r in rs:
            r["text"] = resolve(r["id"])
    return rows


def word_count(text: str) -> int:
    """The notes' convention: whitespace-separated words of the spoken text."""
    return len(text.split())


# =============================================================================================
# the data
# =============================================================================================


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def spoken_form(text: str, rules: Sequence[Mapping[str, Any]]) -> str:
    """The text the TTS reads: every pronunciation rule (``pattern`` -> ``spoken``) applied."""
    for rule in rules:
        text = re.sub(rule["pattern"], rule["spoken"], text)
    return text


def load_data(path: Path = DATA_PATH) -> dict[str, Any]:
    """The narration data, checked: every video, unique ids, ``spoken`` = ``spoken_form(text)``,
    no forbidden word, picture parts summing to the picture seconds."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = check_data(data)
    if problems:
        raise DataError("; ".join(problems))
    return data


def segments(data: Mapping[str, Any], video: str) -> list[dict[str, Any]]:
    return list(data["videos"][video]["segments"])


def narrated(data: Mapping[str, Any], video: str) -> list[dict[str, Any]]:
    return [s for s in segments(data, video) if s["text"]]


def forbidden_in(text: str) -> list[str]:
    low = text.lower()
    return [w for w in FORBIDDEN_WORDS if w in low]


def check_data(data: Mapping[str, Any]) -> list[str]:
    problems = []
    if sorted(data.get("videos", {})) != sorted(VIDEOS):
        problems.append(f"videos are {sorted(data.get('videos', {}))}, not {sorted(VIDEOS)}")
        return problems
    rules = data.get("pronunciation", [])
    for video in VIDEOS:
        ids = [s["id"] for s in segments(data, video)]
        if len(ids) != len(set(ids)):
            problems.append(f"{video}: duplicate segment ids")
        for seg in segments(data, video):
            where = f"{video} {seg['id']}"
            if seg.get("spoken", seg["text"]) != spoken_form(seg["text"], rules):
                problems.append(f"{where}: spoken is not spoken_form(text)")
            for field in ("text", "spoken"):
                if forbidden_in(seg.get(field, "")):
                    problems.append(f"{where}: {field} contains {forbidden_in(seg[field])}")
            picture = seg["picture"]
            for key in ("s", "min_s"):
                total = sum(p[key] if key in p else p["s"] for p in picture["parts"])
                if not math.isclose(total, picture[key], abs_tol=1e-6):
                    problems.append(f"{where}: picture parts sum to {total} s, not {key} {picture[key]}")
            has_clip = any(p["kind"] != "title" for p in picture["parts"])
            for p in picture["parts"]:
                if p["kind"] == "title" and has_clip and p["s"] != TITLE_S:
                    problems.append(f"{where}: a title before a clip shows {TITLE_S} s, not {p['s']}")
                if p["kind"] == "clip" and not str(p.get("moment", "")).startswith("none") and (
                    p.get("clip") not in CLIP_MOMENTS and p.get("clip") not in NO_MOMENT_CLIPS
                ):
                    problems.append(f"{where}: clip part {p.get('clip')!r} has no decisive-moment rule (R46)")
    return problems


def check_against_notes(data: Mapping[str, Any], notes_text: str) -> list[str]:
    """The data's texts, ids, order and picture cells against the notes' narration and picture
    columns; the word counts against the notes' words cells (their first number)."""
    problems = []
    parsed = parse_notes(notes_text)
    # Words cells the notes did not update after an R41 edit: listed, with both numbers, in the data.
    stale = data.get("provenance", {}).get("notes_words_stale", {})
    for video in VIDEOS:
        mine = [(s["id"], s["text"]) for s in segments(data, video)]
        theirs = [(r["id"], r["text"]) for r in parsed[video]]
        if mine != theirs:
            for a, b in zip(mine, theirs, strict=False):
                if a != b:
                    problems.append(f"{video}: data {a!r} != notes {b!r}")
            if len(mine) != len(theirs):
                problems.append(f"{video}: {len(mine)} segments in the data, {len(theirs)} in the notes")
        for seg, row in zip(segments(data, video), parsed[video], strict=False):
            if seg["picture"]["ref"] != row["picture"]:
                problems.append(f"{video} {seg['id']}: picture ref differs from the notes")
            m = re.match(r"^(\d+)", row["words"])
            known = stale.get(f"{video}/{seg['id']}", {})
            if m and known.get("notes_say") == int(m.group(1)) and known.get("words") == word_count(row["text"]):
                continue
            if m and int(m.group(1)) != word_count(row["text"]):
                problems.append(f"{video} {seg['id']}: {word_count(row['text'])} words, the notes say {m.group(1)}")
    return problems


# =============================================================================================
# the model files
# =============================================================================================


def read_sha_file(path: Path) -> dict[str, str]:
    """``sha256sum`` lines: relative path -> sha256."""
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            out[name.strip().lstrip("*")] = digest.lower()
    return out


def verify_models(
    sha_file: Path = MODELS_SHA_FILE, root: Path = TTS_ROOT, names: Sequence[str] = (MODEL_FILE, VOICES_FILE)
) -> dict[str, dict[str, str]]:
    """Hash the model and voices files and compare with ``sha_file`` BEFORE any use: a missing entry
    or a different sha256 raises ``ModelMismatch``."""
    expected = read_sha_file(sha_file)
    out = {}
    for name in names:
        if name not in expected:
            raise ModelMismatch(f"{sha_file} lists no sha256 for {name}")
        actual = sha256_file(Path(root) / name)
        if actual != expected[name]:
            raise ModelMismatch(f"{name}: sha256 {actual}, but {sha_file} says {expected[name]}")
        out[name] = {"path": str(Path(root) / name), "sha256": actual}
    return out


# =============================================================================================
# synthesis
# =============================================================================================


def child_env(threads: int) -> dict[str, str]:
    """The TTS child's whole environment: an allowlist (no credential can reach it, R17)."""
    env = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": os.environ.get("HOME", "/nonexistent"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TMPDIR": str(Path(preflight.VIDEO_ROOT) / "tmp"),
        "OMP_NUM_THREADS": str(threads),
    }
    return env


def wav_facts(path: Path) -> dict[str, Any]:
    """Read back from the file itself: sha256, sample rate, frames, duration."""
    with wave.open(str(path), "rb") as w:
        rate, frames, channels, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
    return {
        "wav_sha256": sha256_file(path), "sample_rate": rate, "samples": frames,
        "channels": channels, "sample_width_bytes": width, "duration_s": round(frames / rate, 6),
    }  # fmt: skip


def voice_settings(data: Mapping[str, Any]) -> dict[str, Any]:
    v = data["voice"]
    return {"engine": v["engine"], "voice": v["voice"], "lang": v["lang"], "speed": float(v["speed"])}


def run_worker(
    job: Mapping[str, Any],
    work: Path,
    *,
    threads: int,
    python: Path = TTS_PYTHON,
    runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Run the worker on ``job`` (written to ``work``) and return its result document."""
    work.mkdir(parents=True, exist_ok=True)
    job_path, result_path = work / "job.json", work / "result.json"
    job_path.write_text(json.dumps(job, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if result_path.exists():
        result_path.unlink()
    cmd = [str(python), "-I", str(WORKER), str(job_path), str(result_path)]
    run = runner(cmd, env=child_env(threads), cwd=str(work), check=False, capture_output=True, text=True)
    if run.returncode != 0 or not result_path.exists():
        raise RuntimeError(f"tts worker exit {run.returncode}: {(run.stderr or '')[-2000:]}")
    return json.loads(result_path.read_text(encoding="utf-8"))


def code_identity(command: Sequence[str] | None = None, root: Path = REPO) -> dict[str, Any]:
    """Which code wrote a file, as the clip provenance records it (``clip_common.tool_info`` /
    ``git_identity``, R23): this clone's remote, path, branch, commit, describe and whether the tree
    is dirty (untracked files count), with the script and the command line. Fails closed:
    ``replay_common.GitError`` when git cannot say (it is not imported from clip_common, which needs
    the video venv's encoders)."""
    from video import replay_common

    def need(what: str, *args: str) -> str:
        try:
            value = replay_common.run_git(Path(root), *args)
        except replay_common.GitError as exc:
            raise replay_common.GitError(f"git gave no {what} for {root}: {exc}") from exc
        if not value:
            raise replay_common.GitError(f"git gave no {what} for {root}")
        return str(value)

    return {
        "repo": need("remote url", "config", "--get", "remote.origin.url"),
        "path": str(root),
        "branch": need("branch", "rev-parse", "--abbrev-ref", "HEAD"),
        "commit": need("commit", "rev-parse", "HEAD"),
        "describe": need("description", "describe", "--tags", "--always"),
        "dirty": bool(replay_common.run_git(Path(root), "status", "--porcelain")),
        "script": "video/narrate.py",
        "command": list(sys.argv if command is None else command),
    }


def _repo_relative(path: Path) -> str:
    resolved = Path(path).resolve()
    return str(resolved.relative_to(REPO)) if resolved.is_relative_to(REPO) else str(path)


def reproducibility_block(rows: Sequence[Mapping[str, Any]], measured: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """``KOKORO_REPRODUCIBILITY`` with the wav files used, pinned by sha256 (this run's)."""
    block: dict[str, Any] = {**KOKORO_REPRODUCIBILITY, "wavs_used": {r["id"]: r["wav_sha256"] for r in rows}}
    if measured is not None:
        block["measured"] = dict(measured)
    return block


def synthesize(
    data: Mapping[str, Any],
    out_root: Path,
    *,
    data_path: Path = DATA_PATH,
    videos: Sequence[str] = VIDEOS,
    threads: int = DEFAULT_THREADS,
    replace: bool = False,
    runner: Callable[..., Any] = subprocess.run,
    python: Path = TTS_PYTHON,
    sha_file: Path = MODELS_SHA_FILE,
    tts_root: Path = TTS_ROOT,
) -> dict[str, dict[str, Any]]:
    """Every narrated segment of ``videos`` to ``out_root/<video>/<id>.wav`` in one worker run;
    one ``narration.json`` per video. The model files are verified first (``verify_models``)."""
    preflight.check_output_path(out_root)
    models = verify_models(sha_file, tts_root)
    for video in videos:
        if (out_root / video / "narration.json").exists() and not replace:
            raise FileExistsError(f"{out_root / video}/narration.json exists (use --replace)")
    voice = voice_settings(data)
    items = []
    for video in videos:
        (out_root / video).mkdir(parents=True, exist_ok=True)
        for seg in narrated(data, video):
            items.append({"id": f"{video}/{seg['id']}", "text": seg["spoken"], "wav": str(out_root / video / f"{seg['id']}.wav")})
    job = {
        "mode": "synth", "voice": voice["voice"], "lang": voice["lang"], "speed": voice["speed"], "threads": threads,
        "model": models[MODEL_FILE], "voices": models[VOICES_FILE], "items": items,
    }  # fmt: skip
    result = run_worker(job, out_root / "_work", threads=threads, runner=runner, python=python)
    by_id = {r["id"]: r for r in result["items"]}
    docs = {}
    for video in videos:
        rows = []
        for seg in narrated(data, video):
            r = by_id[f"{video}/{seg['id']}"]
            facts = wav_facts(Path(r["wav"]))
            if facts["samples"] != r["samples"] or facts["sample_rate"] != r["sample_rate"]:
                raise RuntimeError(f"{video} {seg['id']}: the wav does not hold what the worker wrote")
            rows.append({
                "id": seg["id"], "text": seg["text"], "spoken": seg["spoken"],
                "text_sha256": sha256_bytes(seg["text"].encode("utf-8")),
                "spoken_sha256": sha256_bytes(seg["spoken"].encode("utf-8")),
                "wav": r["wav"], **facts, "phonemes": r["phonemes"],
            })  # fmt: skip
        doc = {
            "schema": "scenelab.video.narration-synth/v2",
            "video": video,
            "engine": {"name": voice["engine"], "versions": result["engine"], "python": result["python"],
                       "providers": result["providers"], "threads": result["threads"]},  # fmt: skip
            "model": {**models[MODEL_FILE], "verified_against": str(sha_file)},
            "voices": {**models[VOICES_FILE], "verified_against": str(sha_file)},
            "models_sha_file": {"path": str(sha_file), "sha256": sha256_file(sha_file)},
            "voice": voice["voice"], "lang": voice["lang"], "speed": voice["speed"],
            "decisions": data["provenance"]["decisions"],
            "data": {"path": _repo_relative(data_path), "sha256": sha256_file(data_path)},
            "notes": data["provenance"]["notes"],
            "pronunciation": data["pronunciation"],
            "tool": {"script": "video/narrate.py", "worker": "video/tts_worker.py", "git": code_identity()},
            "reproducibility": reproducibility_block(rows),
            "segments": rows,
            "total_audio_s": round(sum(r["duration_s"] for r in rows), 6),
        }
        (out_root / video / "narration.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        docs[video] = doc
    return docs


def max_sample_difference(first: Path, second: Path) -> int | None:
    """The largest absolute difference between two 16-bit mono wavs' samples (None: not comparable)."""
    from array import array

    def samples(path: Path) -> tuple[int, array]:
        with wave.open(str(path), "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return 0, array("h")
            data = array("h")
            data.frombytes(w.readframes(w.getnframes()))
            return w.getframerate(), data

    (ra, a), (rb, b) = samples(first), samples(second)
    if ra != rb or len(a) != len(b) or not a:
        return None
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def compare_runs(first: Mapping[str, Any], second: Mapping[str, Any], second_dir: Path) -> dict[str, Any]:
    """Whether every segment's wav sha256 (and, failing that, its duration and samples) is the same
    in two synthesis runs of one video."""
    a = {r["id"]: r for r in first["segments"]}
    b = {r["id"]: r for r in second["segments"]}
    differ = sorted(k for k in a if k not in b or a[k]["wav_sha256"] != b[k]["wav_sha256"])
    sample_diff = {}
    for k in differ:
        if k in b and Path(a[k]["wav"]).exists() and Path(b[k]["wav"]).exists():
            sample_diff[k] = max_sample_difference(Path(a[k]["wav"]), Path(b[k]["wav"]))
    return {
        "rule": "synthesized twice from the same data, model, voice and threads; the first run's wavs are used",
        "second_run_dir": str(second_dir),
        "same_wav_sha256": not differ and set(a) == set(b),
        "segments_differing": differ,
        "same_durations": set(a) == set(b) and all(a[k]["duration_s"] == b[k]["duration_s"] for k in a),
        "max_abs_sample_difference_16bit": sample_diff,
        "second_run_wav_sha256": {k: r["wav_sha256"] for k, r in b.items()},
        "second_run_durations_s": {k: r["duration_s"] for k, r in b.items()},
    }


def record_determinism(first_root: Path, second_root: Path, videos: Sequence[str] = VIDEOS) -> bool:
    """Write ``compare_runs`` into every first-run ``narration.json``; True if all wavs are the same."""
    same = True
    for video in videos:
        first = load_narration(first_root, video)
        first["determinism"] = compare_runs(first, load_narration(second_root, video), second_root / video)
        d = first["determinism"]
        first["reproducibility"] = reproducibility_block(first["segments"], {
            "runs": 2, "segments": len(first["segments"]), "segments_with_other_bytes": len(d["segments_differing"]),
            "same_durations": d["same_durations"], "second_run_dir": d["second_run_dir"],
            "used": "the first run (this file's wavs)",
        })  # fmt: skip
        # the synthesis's own code stays in ``tool``; this rewrite of the file is recorded beside it
        first["rewritten_by"] = {"command": "compare", "code": code_identity()}
        same &= first["determinism"]["same_wav_sha256"]
        (first_root / video / "narration.json").write_text(json.dumps(first, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{video}: same wav sha256: {d['same_wav_sha256']}; same durations: {d['same_durations']};"
              f" max sample difference: {d['max_abs_sample_difference_16bit']}")  # fmt: skip
    return same


def load_narration(out_root: Path, video: str) -> dict[str, Any]:
    return json.loads((out_root / video / "narration.json").read_text(encoding="utf-8"))


# =============================================================================================
# the timeline (U38, R46, R-V51)
# =============================================================================================

# The approved V12 lengths (§3: single c1, c2 9 s and c3-c9 7 s, i.e. make_physics_montage's
# WINDOW_FRAMES; demo c1, c2 8 s and c3-c9 5 s, i.e. make_overall_demo's MONTAGE_FRAMES).
MONTAGE_REQUEST_FRAMES: Final = {
    "single": {c: (225 if c in (1, 2) else 175) for c in range(1, 10)},
    "demo": {c: (200 if c in (1, 2) else 125) for c in range(1, 10)},
}

MontageWindows = Mapping[str, Mapping[int, Mapping[str, Any]]]
Moments = Mapping[str, Mapping[str, Any]]


def montage_windows(*, root: Path = REPO) -> dict[str, dict[int, dict[str, Any]]]:
    """Every montage window, as ``video.make_physics_montage`` places it: the nine formal C/11
    cells derived from the records and checked against U35 (``build_cells``), each window placed
    by ``plan_window`` on the execution's STORED evidence over the assumed capture
    (``ASSUMED_FRAMES``; V11b's recordings are not read, so every window is ``planned``), at the
    approved V12 lengths (``MONTAGE_REQUEST_FRAMES``). The single uses the montage's own lead, the
    demo the demo's (``make_overall_demo.MONTAGE_LEAD_FRAMES``). ``event_offset_s`` is the decisive
    event's place in the window, ``available_s`` the recording left from the window's start."""
    from video import make_overall_demo as od
    from video import make_physics_montage as pm

    sources = pm.load_sources(pm.parse_args([]), root)
    cells = pm.build_cells(sources)
    first_t = pm.ASSUMED_FRAMES["first_frame_t_s"]
    count = pm.ASSUMED_FRAMES["count"]
    out: dict[str, dict[int, dict[str, Any]]] = {"single": {}, "demo": {}}
    for which, lead in (("single", pm.LEAD_FRAMES), ("demo", od.MONTAGE_LEAD_FRAMES)):
        for capability, cell in cells.items():
            want = MONTAGE_REQUEST_FRAMES[which][capability]
            placed = pm.plan_window(
                cell, Path(cell.execution["evidence_dir"]), count=count,
                first_frame_t_s=first_t, window_frames=want, lead_frames=lead,
            )  # fmt: skip
            frames = placed["end"] - placed["start"]
            out[which][capability] = {
                "s": frames / MONTAGE_FPS, "frames": frames, "requested_frames": want,
                "start_frame": placed["start"], "end_frame": placed["end"], "event_frame": placed["event_frame"],
                "event_kind": placed["event"].kind, "event_label": placed["label"],
                "event_offset_s": (placed["event_frame"] - placed["start"]) / MONTAGE_FPS,
                "available_s": (count - placed["start"]) / MONTAGE_FPS,
                "run_id": cell.record["run_id"], "execution_index": cell.index,
                "event": placed["window"].get("reason"), "status": "planned",
                "basis": "make_physics_montage.plan_window on the stored evidence over ASSUMED_FRAMES"
                f" {dict(pm.ASSUMED_FRAMES)}; the V11b recordings are not read",
            }  # fmt: skip
    return out


# Which recording's decisive moment each clip part of the data shows, and how its window sits:
# ``start`` from the episode's first frame (it then ends after the moment), ``centre`` around the
# midpoint of two executions' moments (physics_fix, make_overall_demo.window_two_events).
CLIP_MOMENTS: Final = {
    "pipe_a_vs_d": ("pipe", "pipe_a_vs_d", ("a_final", "d_winner")),
    "pipe_d_lineage": ("pipe", "pipe_d_lineage", ("d_root", "d_winner")),
    "site_tasks s2": ("site", "i27-s2-w2"),
    "site_tasks s5 side by side": ("site", "i27-s5-w1"),
    "site_tasks s8 side by side": ("site", "i27-s8-w1"),
    "physics_fix side by side": ("fix",),
    "adversarial side by side": ("adversarial",),
}
# Picture parts that have no decisive moment, said explicitly (R46 check 1 is "not applicable" for
# them, with this reason). Any other clip part must be in CLIP_MOMENTS: a renamed one raises.
NO_MOMENT_CLIPS: Final = {
    "pipe_d_lineage interior stills": "still pairs at t = 0, 10 and 20 s (U18): no decisive moment",
}
NO_MOMENT_KINDS: Final = {
    "title": "a title card",
    "card": "a text card",
    "end_card": "the end card",
    "grid": "the 2×2 title grid of approved windows (each is checked in its own segment)",
}
# A part may also say so itself: ``"moment": "none: <reason>"``.
# Checks that need the final picture: they are recorded, flagged and run at render (V12b-2).
RENDER_CHECKS: Final = {
    ("overall_demo", "N21"): {
        "id": "R41-N21",
        "check": "the vehicle's stop and the verify_v3 failed verdict of the forged log are inside the shown window",
        "why": "the adversarial picture comes from V11b's recording; the planned stop is checked here,"
        " the real one only at render",
        "status": "to run at render",
    },
}


def decisive_moments(clips_root: Path | None = None) -> dict[str, dict[str, Any]]:
    """The decisive moment of every clip part (``CLIP_MOMENTS``), read only from the delivered
    clips' provenance (pipe: ``goal_reached_time_s`` of both tiles) and the evidence they name
    (``make_overall_demo.stage31_event``: release / stop). Offsets are seconds from the episode's
    first frame. The pipe clips are the recordings the videos show (``recorded``); the redressed
    site, physics_fix and adversarial episodes are re-recorded by V11b with the same inputs, so
    their moments are ``planned`` and are checked again at render."""
    from video import make_overall_demo as od
    from video.clip_common import dig

    root = Path(clips_root) if clips_root else Path(preflight.VIDEO_ROOT) / "clips"

    def doc(name: str) -> dict[str, Any]:
        return json.loads((root / f"{name}.json").read_text(encoding="utf-8"))

    def stage31(capability: int, directory: str, t0: float) -> dict[str, Any]:
        ev = od.stage31_event(int(capability), Path(directory) / "evidence")
        return {"kind": ev["kind"], "t_s": ev["t_s"], "offset_s": round(ev["t_s"] - t0, 6), "file": ev["file"]["path"]}

    out: dict[str, dict[str, Any]] = {}
    for clip, rule in CLIP_MOMENTS.items():
        if rule[0] == "pipe":
            d = doc(rule[1])
            recs = d["sources"]["recordings"]
            events = []
            for role in rule[2]:
                t0 = float(dig(recs[role], "frames", "frames_json", "first_frame_t_s"))
                t = float(dig(recs[role], "verdict_comparison", "observed", "goal_reached_time_s"))
                events.append({"tile": role, "kind": "goal_reached", "t_s": t, "offset_s": round(t - t0, 6)})
            count = int(dig(recs[rule[2][0]], "frames", "count"))
            out[clip] = {"align": "start", "events": events, "recording_s": count / MONTAGE_FPS,
                         "source": str(root / f"{rule[1]}.json"), "status": "recorded"}  # fmt: skip
        elif rule[0] == "site":
            cell = doc("site_tasks")["sources"]["cells"][rule[1]]
            t0 = float(dig(cell, "episodes", "hazard", "frames_json", "first_frame_t_s"))
            out[clip] = {"align": "start", "events": [{"tile": "hazard", **stage31(cell["capability"], cell["directory"], t0)}],
                         "recording_s": int(dig(cell, "clip_frames", "episode_frames")) / MONTAGE_FPS,
                         "source": str(root / "site_tasks.json"), "status": "planned"}  # fmt: skip
        elif rule[0] == "fix":
            d = doc("physics_fix")
            cap = dig(d, "sources", "record", "capability")
            events = []
            for name, r in sorted(d["sources"]["recordings"].items()):
                t0 = float(dig(r, "episode", "frames_json", "first_frame_t_s"))
                events.append({"tile": name, **stage31(cap, r["directory"], t0)})
            out[clip] = {"align": "centre", "events": events,
                         "recording_s": int(dig(d, "clip_frames", "episode_frames")) / MONTAGE_FPS,
                         "source": str(root / "physics_fix.json"), "status": "planned"}  # fmt: skip
        else:
            d = doc("adversarial")
            r = d["sources"]["recording"]
            t0 = float(dig(r, "episode", "frames_json", "first_frame_t_s"))
            out[clip] = {"align": "start", "events": [{"tile": "formal run", **stage31(dig(d, "sources", "record", "capability"), r["directory"], t0)}],
                         "recording_s": int(dig(d, "clip_frames", "episode_frames")) / MONTAGE_FPS,
                         "source": str(root / "adversarial.json"), "status": "planned"}  # fmt: skip
    return out


def _frame_ceil(seconds: float) -> float:
    return math.ceil(seconds * MONTAGE_FPS - 1e-6) / MONTAGE_FPS


def part_moment(
    part: Mapping[str, Any], montage: MontageWindows | None, moments: Moments | None
) -> tuple[dict[str, Any] | None, str]:
    """The decisive moment a picture part must hold (seconds from the part's own start), or None
    with the reason: ``not applicable: ...`` (``NO_MOMENT_KINDS``, ``NO_MOMENT_CLIPS``, or the part's
    own ``moment: "none: ..."``) or ``skipped: ...`` (no moments or montage placement given).
    A clip part in none of these raises ``DataError``: a renamed clip never loses its check."""
    explicit = str(part.get("moment", ""))
    if explicit.startswith("none"):
        return None, f"not applicable: {explicit.partition(':')[2].strip() or 'marked on the part'}"
    kind = part["kind"]
    if kind in NO_MOMENT_KINDS:
        return None, f"not applicable: {NO_MOMENT_KINDS[kind]}"
    if kind == "montage":
        if montage is None:
            return None, "skipped: the montage windows are not placed (--montage-windows data)"
        w = montage[part["which"]][part["capability"]]
        if "event_offset_s" not in w:
            return None, "skipped: the montage window was given without its placement"
        return {"align": "lead", "events": [{"kind": w["event_kind"], "offset_s": w["event_offset_s"]}],
                "available_s": w["available_s"], "status": w["status"], "source": "make_physics_montage.plan_window"}, ""  # fmt: skip
    if kind != "clip":
        raise DataError(f"picture part kind {kind!r} has no moment rule")
    clip = part.get("clip")
    if clip in NO_MOMENT_CLIPS:
        return None, f"not applicable: {NO_MOMENT_CLIPS[clip]}"
    if clip not in CLIP_MOMENTS:
        raise DataError(f"clip part {clip!r} is in neither CLIP_MOMENTS nor NO_MOMENT_CLIPS: its moment check would be lost")
    if moments is None:
        return None, "skipped: no decisive moments given (--moments none)"
    if clip not in moments:
        raise DataError(f"no decisive moment was read for clip part {clip!r}")
    return {**moments[clip], "available_s": moments[clip]["recording_s"]}, ""


def centred_start(events: Sequence[float], length: float, available: float) -> float:
    """A window of ``length`` centred on the midpoint of the events, kept inside the recording."""
    mid = (min(events) + max(events)) / 2
    return min(max(mid - length / 2, 0.0), max(available - length, 0.0))


def moment_required_s(moment: Mapping[str, Any]) -> float:
    """The shortest window that holds the moment with ``MOMENT_AFTER_S`` after it."""
    offsets = [e["offset_s"] for e in moment["events"]]
    if moment["align"] != "centre":
        return _frame_ceil(max(offsets) + MOMENT_AFTER_S)
    length = _frame_ceil(max(offsets) - min(offsets) + MOMENT_AFTER_S)
    while length < moment["available_s"]:
        start = centred_start(offsets, length, moment["available_s"])
        if start <= min(offsets) and max(offsets) + MOMENT_AFTER_S <= start + length + 1e-9:
            return length
        length = round(length + 1 / MONTAGE_FPS, 6)
    return moment["available_s"]


def moment_check(moment: Mapping[str, Any] | None, shown_s: float, why_none: str = "not applicable") -> dict[str, Any]:
    """R46 check 1: the shown window holds its decisive moment with at least 1 s after it (and fits
    in the recording). Without a moment: status ``not applicable`` or ``skipped`` with the reason."""
    if moment is None:
        status, _, reason = why_none.partition(":")
        return {"status": status.strip(), "reason": reason.strip()}
    offsets = [e["offset_s"] for e in moment["events"]]
    if moment["align"] == "centre":
        start = centred_start(offsets, shown_s, moment["available_s"])
        before_ok = start <= min(offsets) + 1e-9
    else:
        start, before_ok = 0.0, True
    after = start + shown_s - max(offsets)
    fits = shown_s <= moment["available_s"] + 1e-9
    ok = before_ok and after >= MOMENT_AFTER_S - 1e-9 and fits
    return {
        "status": "pass" if ok else "FAIL", "events": list(moment["events"]), "align": moment["align"],
        "window_in_recording_s": [round(start, 6), round(start + shown_s, 6)],
        "after_last_moment_s": round(after, 6), "needs_after_s": MOMENT_AFTER_S, "fits_recording": fits,
        "source_status": moment.get("status"),
        **({"recheck_at_render": True} if moment.get("status") == "planned" else {}),
    }  # fmt: skip


def part_seconds(part: Mapping[str, Any], policy: str, montage: MontageWindows | None,
                 moment: Mapping[str, Any] | None = None, video: str = "") -> tuple[float, str]:  # fmt: skip
    """A picture part's window in seconds under ``policy`` and where that number comes from. R62:
    a recording of a ``MOMENT_TAIL_VIDEOS`` single (R46 policy, a moment from the episode's start)
    ends ``MOMENT_TAIL_S`` after its decisive moment, on the frame grid."""
    if part["kind"] == "montage" and montage is not None:
        return float(montage[part["which"]][part["capability"]]["s"]), "make_physics_montage.plan_window (planned)"
    if policy == "min":
        if video in MOMENT_TAIL_VIDEOS and part["kind"] == "clip" and moment is not None and moment["align"] == "start":
            last = max(e["offset_s"] for e in moment["events"])
            seconds = min(_frame_ceil(last + MOMENT_TAIL_S), float(moment.get("available_s", math.inf)))
            return seconds, (f"R62: the decisive moment ({last} s) + {MOMENT_TAIL_S} s, in place of the notes'"
                             f" 'min picture s' {float(part.get('min_s', part['s']))}")  # fmt: skip
        return float(part.get("min_s", part["s"])), "notes 'min picture s' (R46)"
    return float(part["s"]), "V12 §3 'picture s'"


def _units(segs: Sequence[Mapping[str, Any]]) -> list[list[Mapping[str, Any]]]:
    """Consecutive segments sharing a ``group`` form one unit (R-V51); every other segment is its own."""
    units: list[list[Mapping[str, Any]]] = []
    for seg in segs:
        if units and seg.get("group") and units[-1][-1].get("group") == seg.get("group"):
            units[-1].append(seg)
        else:
            units.append([seg])
    return units


def _settle(flat: list[dict[str, Any]], unit: Sequence[Mapping[str, Any]], audio_s: Mapping[str, float], start: float):
    """Lengths, segment picture starts, audio starts and the narration's need, once the extra time
    (split evenly over the stretchable parts) covers the narration."""
    stretch = [i for i, f in enumerate(flat) if f["part"]["kind"] in STRETCH_KINDS] or list(range(len(flat)))
    first_part = [next(i for i, f in enumerate(flat) if f["seg"] == si) for si in range(len(unit))]
    extra = 0.0
    for _ in range(100):
        lengths = [f["base"] + (extra / len(stretch) if i in stretch else 0.0) for i, f in enumerate(flat)]
        seg_start = [start + sum(lengths[: first_part[si]]) for si in range(len(unit))]
        audio_start: dict[int, float] = {}
        prev_end = None
        for si, seg in enumerate(unit):
            a = audio_s.get(seg["id"])
            if a is None:
                continue
            audio_start[si] = seg_start[si] if prev_end is None else max(prev_end + PAD_S, seg_start[si])
            prev_end = audio_start[si] + a
        need = (prev_end + PAD_S - start) if prev_end is not None else 0.0
        if need <= sum(lengths) + 1e-9:
            return lengths, audio_start, need, extra
        extra += need - sum(lengths)
    raise RuntimeError("timeline: the unit did not settle")  # pragma: no cover - the extra only grows


def layout_unit(
    unit: Sequence[Mapping[str, Any]],
    audio_s: Mapping[str, float],
    start: float,
    policy: str,
    montage: MontageWindows | None,
    moments: Moments | None = None,
    video: str = "",
) -> tuple[list[SegmentRow], float, dict[str, Any] | None]:
    """One unit under U38 / R46 / R-V51.

    Each part's window is its policy window, lengthened (on the frame grid) where it would not hold
    its decisive moment with 1 s after it. The first narration starts with the unit, each next one
    0.5 s after the previous ends but never before its own segment's picture; the unit lasts
    max(last narration end + 0.5 s, the windows), so a group lasts max(Σ(audio_i + 0.5 s), Σwindows)
    (R-V51 as amended: each member narration keeps its own 0.5 s; the sum is a lower bound, reached
    when no narration waits for its picture).
    Extra time goes evenly to the stretchable parts (``STRETCH_KINDS``; a unit of titles only holds
    its titles). Returns the rows, the unit's length and, for a group, its record."""
    flat = []
    for si, seg in enumerate(unit):
        for part in seg["picture"]["parts"]:
            moment, why_none = part_moment(part, montage, moments)
            seconds, basis = part_seconds(part, policy, montage, moment, video)
            need = moment_required_s(moment) if moment else 0.0
            base = max(seconds, need)
            flat.append({"seg": si, "part": part, "base": base, "policy_s": seconds, "basis": basis, "moment": moment,
                         "why_none": why_none, "extended_s": round(base - seconds, 6) if base > seconds + 1e-9 else 0.0})  # fmt: skip
    lengths, audio_start, need, extra = _settle(flat, unit, audio_s, start)
    rows = []
    t = start
    for si, seg in enumerate(unit):
        parts = []
        for i, f in enumerate(flat):
            if f["seg"] != si:
                continue
            part = {k: v for k, v in f["part"].items() if k not in ("s", "min_s")}
            part.update(policy_window_s=round(f["policy_s"], 6), window_basis=f["basis"], window_s=round(f["base"], 6),
                        extended_for_moment_s=f["extended_s"], start_s=round(t, 6), shown_s=round(lengths[i], 6),
                        moment_check=moment_check(f["moment"], lengths[i], f["why_none"]))  # fmt: skip
            parts.append(part)
            t += lengths[i]
        a = audio_s.get(seg["id"])
        row: SegmentRow = {
            "id": seg["id"], "group": seg.get("group"), "start_s": parts[0]["start_s"], "end_s": round(t, 6),
            "duration_s": round(t - parts[0]["start_s"], 6),
            "picture_window_s": round(sum(p["window_s"] for p in parts), 6),
            "audio_s": a, "parts": parts, "statuses": sorted({p.get("status", "card") for p in parts}),
        }  # fmt: skip
        if a is not None:
            row.update(audio_start_s=round(audio_start[si], 6), audio_end_s=round(audio_start[si] + a, 6),
                       target_s=round(a + PAD_S, 6))  # fmt: skip
        if (video, seg["id"]) in RENDER_CHECKS:
            planned = [p["moment_check"] for p in parts if p["moment_check"]["status"] in ("pass", "FAIL", "skipped")]
            row["render_checks"] = [{**RENDER_CHECKS[(video, seg["id"])], "planned_check": planned}]
        rows.append(row)
    duration = sum(lengths)
    unit_need = round(need, 6)
    for row in rows:
        row["unit_bound_by"] = "narration" if extra > 1e-9 else "picture"
    group = None
    if len(unit) > 1:
        windows = sum(f["base"] for f in flat)
        literal = sum(
            max((audio_s[s["id"]] + PAD_S) if s["id"] in audio_s else 0.0, sum(f["base"] for f in flat if f["seg"] == si))
            for si, s in enumerate(unit)
        )  # fmt: skip
        group = {
            "group": unit[0]["group"], "members": [s["id"] for s in unit],
            "rule": "R-V51: a group whose narration deliberately spans its windows is timed as one unit:"
            " max(Σ(audio_i + 0.5 s), Σwindows) (as amended); every narration starts 0.5 s after the previous, never before"
            " its own picture; the extra time is split evenly over the members' windows",
            "start_s": round(start, 6), "duration_s": round(duration, 6), "narration_s": unit_need,
            "windows_s": round(windows, 6), "bound_by": "narration" if extra > 1e-9 else "picture",
            "literal_per_segment_s": round(literal, 6),
            "literal_rule": "each member alone: max(its audio + 0.5 s, its window)",
            "difference_s": round(duration - literal, 6),
        }  # fmt: skip
    return rows, duration, group


def narration_checks(
    rows: Sequence[SegmentRow], unit_end: float, measured_audio_s: Mapping[str, float] | None, *, grouped: bool
) -> None:
    """R46 check 2, independent of the solve: each narration, at its laid-out start and with its
    measured length (the wav's own duration when given), ends at least 0.5 s before the next
    narration of its unit starts, or before the unit ends; the segment then holds its narration
    + 0.5 s (a group as one unit, R-V51)."""
    voiced = sorted((r for r in rows if r.get("audio_s") is not None), key=lambda r: r["audio_start_s"])
    limits = {r["id"]: nxt["audio_start_s"] for r, nxt in zip(voiced, voiced[1:], strict=False)}
    for row in rows:
        if row.get("audio_s") is None:
            row["narration_check"] = {"status": "pass", "rule": "no narration"}
            continue
        measured = (measured_audio_s or {}).get(row["id"], row["audio_s"])
        limit = limits.get(row["id"], unit_end)
        has = limit - row["audio_start_s"]
        row["narration_check"] = {
            "status": "pass" if has + 1e-6 >= measured + PAD_S else "FAIL",
            "rule": "R46: the window is at least the narration + 0.5 s" + (" (the group as one unit, R-V51)" if grouped else ""),
            "audio_measured_s": measured, "audio_source": "wav file" if measured_audio_s is not None else "layout",
            "needs_s": round(measured + PAD_S, 6), "has_s": round(has, 6),
            "until": "the next narration of the group" if row["id"] in limits else "the end of the segment" + (" group" if grouped else ""),
        }  # fmt: skip


def layout_video(
    data: Mapping[str, Any],
    video: str,
    audio_s: Mapping[str, float],
    *,
    policy: str = DEFAULT_POLICY,
    montage: MontageWindows | None = None,
    moments: Moments | None = None,
    measured_audio_s: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """One video's timeline (``layout_unit`` per unit) with both R46 checks per segment; the
    narration check measures against ``measured_audio_s`` (each wav's own duration, read from the
    file) when given, not against the durations the layout was solved from."""
    if policy not in POLICIES:
        raise ValueError(f"policy {policy!r} is not one of {POLICIES}")
    missing = [s["id"] for s in narrated(data, video) if s["id"] not in audio_s]
    if missing:
        raise DataError(f"{video}: no audio for {missing}")
    rows: list[SegmentRow] = []
    groups = []
    t = 0.0
    for unit in _units(segments(data, video)):
        unit_rows, duration, group = layout_unit(unit, audio_s, t, policy, montage, moments, video)
        narration_checks(unit_rows, t + duration, measured_audio_s, grouped=len(unit) > 1)
        rows += unit_rows
        if group:
            groups.append(group)
        t += duration
    ran = [p["moment_check"]["status"] for r in rows for p in r["parts"]]
    failures = [
        f"{r['id']} {p['kind']}: {p['moment_check']['status']}" for r in rows for p in r["parts"]
        if p["moment_check"]["status"] == "FAIL"
    ] + [f"{r['id']}: narration {r['narration_check']['status']}" for r in rows if r["narration_check"]["status"] != "pass"]  # fmt: skip
    doc: dict[str, Any] = {
        "video": video, "policy": policy, "segments": rows, "groups": groups, "total_s": round(t, 6),
        "literal_per_segment_total_s": round(t + sum(g["literal_per_segment_s"] - g["duration_s"] for g in groups), 6),
        "checks": {
            "moments_checked": sum(s in ("pass", "FAIL") for s in ran),
            "moments_skipped": sum(s == "skipped" for s in ran),
            "moments_not_applicable": sum(s == "not applicable" for s in ran),
            "narration_measured_from": "the wav files" if measured_audio_s is not None else "the layout's audio durations (no wav read)",
            "all_pass": not failures, "failures": failures,
            "moment_rule": f"R46: each window holds its decisive moment (goal, stop, release, fall, ...) with at least {MOMENT_AFTER_S} s after it",
            "narration_rule": "R46: each window is at least its narration + 0.5 s",
            "render_checks": [c for r in rows for c in r.get("render_checks", [])],
        },
    }  # fmt: skip
    if video == DEMO:
        doc["cap"] = cap_check(t)
    return doc


def cap_check(total_s: float, cap_s: float = DEMO_CAP_S) -> dict[str, Any]:
    over = total_s - cap_s
    return {"cap_s": cap_s, "total_s": round(total_s, 6), "within": over <= 1e-9, "over_by_s": round(max(over, 0.0), 6)}


# --- subtitles ---------------------------------------------------------------------------------

# Cue splitting: sentences first; a cue still longer than MAX_CUE_S is cut at ; or : and then at
# commas, packing the clauses greedily so that each cue stays under the limit where it can.
_SPLITTERS: Final = (
    re.compile(r"(?<=[.!?])\s+"),  # sentences
    re.compile(r"(?<=[;:])\s+"),  # then clauses
    re.compile(r"(?<=,)\s+"),
    re.compile(r"\s+"),  # last resort: words, in even chunks
)
GAP_MIN_S: Final = 0.05
GAP_MAX_S: Final = 1.5
GAP_FRAME_S: Final = 0.01
GAP_QUIET_DB: Final = -40.0  # Kokoro's own pause rule (kokoro_onnx.pauses): a 10 ms frame this far below the loudest
GAP_SEARCH_S: Final = 1.0  # a boundary moves to a pause at most this far from its estimate
MIN_CUE_S: Final = 1.2  # a clause shorter than this (estimated) joins the next one


def silent_gaps(wav: Path) -> list[tuple[float, float]]:
    """The pauses in a 16-bit mono wav, by Kokoro's own rule: runs of 10 ms frames whose RMS is
    40 dB or more below the loudest frame's, of ``GAP_MIN_S`` to ``GAP_MAX_S``."""
    from array import array

    try:
        with wave.open(str(wav), "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                return []
            rate = w.getframerate()
            samples = array("h")
            samples.frombytes(w.readframes(w.getnframes()))
    except (OSError, wave.Error, EOFError):
        return []
    frame = max(1, int(GAP_FRAME_S * rate))
    rms = [math.sqrt(math.sumprod(c, c) / frame) for c in (samples[i : i + frame] for i in range(0, len(samples) - frame + 1, frame))]
    if not rms or max(rms) == 0:
        return []
    quiet_level = max(rms) * 10 ** (GAP_QUIET_DB / 20)
    gaps, run_start = [], None
    for k, value in enumerate([*rms, math.inf]):
        if value <= quiet_level:
            if run_start is None:
                run_start = k
        elif run_start is not None:
            if GAP_MIN_S - 1e-9 <= (k - run_start) * GAP_FRAME_S <= GAP_MAX_S:
                gaps.append((run_start * frame / rate, k * frame / rate))
            run_start = None
    return gaps


def _pieces(display: str, spoken: str, level: int) -> list[tuple[str, str]]:
    d, s = _SPLITTERS[level].split(display), _SPLITTERS[level].split(spoken)
    if len(d) != len(s):  # the respellings never touch punctuation or word count; keep whole if they ever do
        return [(display, spoken)]
    return list(zip(d, s, strict=True))


def _pack(pieces: Sequence[tuple[str, str]], seconds: float, limit: float) -> list[tuple[str, str]]:
    """Pieces packed greedily (by spoken characters) into chunks of at most ``limit`` estimated
    seconds; a chunk shorter than ``MIN_CUE_S`` takes the next piece whatever its length."""
    total = sum(len(s) for _, s in pieces) or 1
    out: list[tuple[list[str], list[str], float]] = []
    for d, s in pieces:
        est = seconds * len(s) / total
        if out and (out[-1][2] + est <= limit or out[-1][2] < MIN_CUE_S):
            out[-1] = (out[-1][0] + [d], out[-1][1] + [s], out[-1][2] + est)
        else:
            out.append(([d], [s], est))
    return [(" ".join(d), " ".join(s)) for d, s, _ in out]


def _boundary(gaps: Sequence[tuple[float, float]], est: float, after: float, before: float, longest: bool) -> tuple[float, float]:
    """The pause a boundary estimated at ``est`` moves to: the longest within ``GAP_SEARCH_S``
    (between sentences: their pause is the longest) or the nearest (between clauses)."""
    near = [g for g in gaps if g[0] > after and g[1] < before and abs((g[0] + g[1]) / 2 - est) <= GAP_SEARCH_S]
    if not near:
        return est, est
    if longest:
        return max(near, key=lambda g: (round(g[1] - g[0], 2), -abs((g[0] + g[1]) / 2 - est)))
    return min(near, key=lambda g: abs((g[0] + g[1]) / 2 - est))


def split_cues(
    display: str,
    spoken: str,
    duration: float,
    gaps: Sequence[tuple[float, float]],
    max_s: float = MAX_CUE_S,
    level: int = 0,
    t0: float = 0.0,
) -> list[tuple[str, float, float]]:
    """The cues of one narration as (display text, start, end) seconds from its audio start.

    Sentences first; a cue longer than ``max_s`` is split again at ; and :, then commas, then (last
    resort) words, packed into chunks. Boundaries are estimated in proportion to the spoken
    characters and moved to a pause in the audio itself (``silent_gaps``, ``_boundary``): a cue ends
    where the pause begins and the next starts where it ends."""
    t1 = t0 + duration
    if level >= len(_SPLITTERS) or (level > 0 and duration <= max_s):
        return [(display, t0, t1)]
    pieces = _pieces(display, spoken, level)
    if level == len(_SPLITTERS) - 1:
        pieces = _pack(pieces, duration, min(max_s, duration / math.ceil(duration / max_s) * 1.05))
    elif level > 0:
        pieces = _pack(pieces, duration, max_s)
    if len(pieces) == 1:
        return split_cues(display, spoken, duration, gaps, max_s, level + 1, t0)
    bounds, used = [], t0
    for i, (_, s) in enumerate(pieces[:-1]):
        # re-anchored on the previous boundary: the rest of the audio shared by the rest of the text
        rest = sum(len(x) for _, x in pieces[i:]) or 1
        gap = _boundary(gaps, used + (t1 - used) * len(s) / rest, used, t1, longest=level == 0)
        bounds.append(gap)
        used = gap[1]
    starts = [t0] + [g[1] for g in bounds]
    ends = [g[0] for g in bounds] + [t1]
    cues = []
    for (d, s), a, b in zip(pieces, starts, ends, strict=True):
        if b - a > max_s:
            cues += split_cues(d, s, b - a, gaps, max_s, level + 1, a)
        else:
            cues.append((d, a, b))
    return cues


def srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def make_srt(
    timeline: Mapping[str, Any],
    texts: Mapping[str, str],
    width: int = 42,
    *,
    spoken: Mapping[str, str] | None = None,
    wavs: Mapping[str, Path] | None = None,
    max_s: float | None = MAX_CUE_S,
) -> str:
    """The cues of every narrated segment inside its audio (``split_cues``; ``max_s=None``: one cue
    per segment), with the approved (display) text wrapped at ``width`` characters, numbered from 1."""
    cues = []
    for row in timeline["segments"]:
        if row.get("audio_s") is None:
            continue
        text = texts[row["id"]]
        if max_s is None:
            parts = [(text, 0.0, row["audio_s"])]
        else:
            gaps = silent_gaps(wavs[row["id"]]) if wavs and row["id"] in wavs else []
            parts = split_cues(text, (spoken or texts)[row["id"]], row["audio_s"], gaps, max_s)
        for piece, a, b in parts:
            lines = textwrap.wrap(piece, width=width, break_long_words=False, break_on_hyphens=False)
            start, end = row["audio_start_s"] + a, row["audio_start_s"] + b
            cues.append(f"{len(cues) + 1}\n{srt_time(start)} --> {srt_time(end)}\n" + "\n".join(lines) + "\n")
    return "\n".join(cues)


def srt_cue_seconds(srt: str) -> list[float]:
    """Every cue's length, read back from an .srt."""
    out = []
    for m in re.finditer(r"(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)", srt):
        h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, m.groups())
        out.append((h2 * 3600 + m2 * 60 + s2 + ms2 / 1000) - (h1 * 3600 + m1 * 60 + s1 + ms1 / 1000))
    return out


def timeline_table(doc: Mapping[str, Any]) -> str:
    lines = [f"{doc['video']} ({doc['policy']}): total {doc['total_s']:.2f} s"]
    lines.append("| id | audio s | audio+0.5 s | window s | segment s | start s | bound | checks |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in doc["segments"]:
        a = "–" if r["audio_s"] is None else f"{r['audio_s']:.2f}"
        tgt = "–" if r["audio_s"] is None else f"{r['target_s']:.2f}"
        bound = r["unit_bound_by"] + (f" ({r['group']})" if r["group"] else "")
        moments = [p["moment_check"]["status"] for p in r["parts"] if p["moment_check"]["status"] in ("pass", "FAIL", "skipped")]
        checks = "/".join(moments + [r["narration_check"]["status"]]) + (" +render" if r.get("render_checks") else "")
        lines.append(f"| {r['id']} | {a} | {tgt} | {r['picture_window_s']:.2f} | {r['duration_s']:.2f}"
                     f" | {r['start_s']:.2f} | {bound} | {checks} |")  # fmt: skip
    return "\n".join(lines)


def pinned_audio(out_root: Path, video: str, narration: Mapping[str, Any]) -> dict[str, Any]:
    """The wav files the timeline uses, pinned: each file's sha256 now must be the one
    ``narration.json`` recorded (the first run's); Kokoro is not byte-reproducible, so a re-synthesis
    cannot stand in for them."""
    used = {}
    for row in narration["segments"]:
        wav = Path(row["wav"])
        actual = sha256_file(wav)
        if actual != row["wav_sha256"]:
            raise DataError(f"{video} {row['id']}: {wav} has sha256 {actual}, not the pinned {row['wav_sha256']}")
        with wave.open(str(wav), "rb") as w:
            measured = round(w.getnframes() / w.getframerate(), 6)
        used[row["id"]] = {"wav": str(wav), "sha256": actual, "duration_s": row["duration_s"], "duration_measured_s": measured}
    repro = narration.get("reproducibility", {})
    return {
        **KOKORO_REPRODUCIBILITY, "run": "first", "wavs_used": used,
        "second_run_dir": (narration.get("determinism") or {}).get("second_run_dir"),
        "measured": repro.get("measured"),
    }  # fmt: skip


def r62_applied(timeline: Mapping[str, Any]) -> bool:
    """Whether R62 set any window of this timeline (``window_basis`` "R62: ..."): only then does
    its document carry ``rule_r62`` (not, e.g., under ``--moments none``, where no moment is read)."""
    return any(str(p.get("window_basis", "")).startswith("R62") for r in timeline["segments"] for p in r["parts"])


def build_timelines(
    data: Mapping[str, Any],
    out_root: Path,
    *,
    montage: MontageWindows | None,
    moments: Moments | None = None,
    videos: Sequence[str] = VIDEOS,
    tool: Mapping[str, Any] | None = None,
    narration_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Per video: ``timeline.json`` (R46 min windows, R62 for ``MOMENT_TAIL_VIDEOS``; the V12 §3
    windows as the alternative) and ``<video>.srt`` (from the main timeline, split into sentence
    cues), written below ``out_root``. The narration (``narration.json`` and its pinned wavs, by
    path and sha256) is read from ``narration_root`` (default: ``out_root``); nothing is
    synthesized. Refused (``DataError``): ``out_root`` is the v2 root (review cut v2's timelines),
    or a video has no narration under ``narration_root``; ValueError: ``out_root`` is outside
    ``VIDEO_ROOT``."""
    preflight.check_output_path(out_root)
    frozen = Path(preflight.VIDEO_ROOT).joinpath(*OUT_DIR)
    if os.path.realpath(out_root) == os.path.realpath(frozen):
        raise DataError(f"{out_root} holds review cut v2's timelines; R62's go to {Path(preflight.VIDEO_ROOT).joinpath(*TIMELINE_DIR)}")
    narration_root = Path(out_root) if narration_root is None else Path(narration_root)
    out = {}
    for video in videos:
        try:
            narration = load_narration(narration_root, video)
        except (OSError, ValueError) as exc:
            raise DataError(f"{video}: no readable narration.json under {narration_root}: {exc}") from exc
        audio = {r["id"]: r["duration_s"] for r in narration["segments"]}
        texts = {s["id"]: s["text"] for s in segments(data, video)}
        spoken = {s["id"]: s["spoken"] for s in segments(data, video)}
        for seg in narrated(data, video):
            row = next(r for r in narration["segments"] if r["id"] == seg["id"])
            if row["text_sha256"] != sha256_bytes(seg["text"].encode("utf-8")) or row["spoken"] != seg["spoken"]:
                raise DataError(f"{video} {seg['id']}: the synthesized text is not the data's (synthesize again)")
        pinned = pinned_audio(narration_root, video, narration)
        measured = {k: v["duration_measured_s"] for k, v in pinned["wavs_used"].items()}
        main = layout_video(data, video, audio, policy="min", montage=montage, moments=moments, measured_audio_s=measured)
        alt = layout_video(data, video, audio, policy="v12", montage=montage, moments=moments, measured_audio_s=measured)
        wavs = {k: Path(v["wav"]) for k, v in pinned["wavs_used"].items()}
        srt = make_srt(main, texts, spoken=spoken, wavs=wavs)
        doc = {
            "schema": "scenelab.video.narration-timeline/v3",
            "video": video,
            "tool": code_identity() if tool is None else dict(tool),
            "rule": "U38: a title shows 2.5 s; each segment lasts max(narration audio + 0.5 s, its picture"
            " window). R46 (a): every window is its minimum window, lengthened only to hold its decisive"
            " moment with 1 s after it. R-V51 (amended): a group is one unit, max(Σ(audio_i + 0.5 s), Σwindows)",
            "narration": {"path": str(narration_root / video / "narration.json"),
                          "sha256": sha256_file(narration_root / video / "narration.json")},
            "audio": pinned,
            "montage_windows": None if montage is None else {w: {str(c): v for c, v in m.items()} for w, m in montage.items()},
            "moments": None if moments is None else dict(moments),
            "timeline": main,
            "alternative_v12_windows": {
                "rule": "V12 §3 'picture s' as the windows (superseded by R46)", "total_s": alt["total_s"],
                "segments": [{k: r[k] for k in ("id", "duration_s", "picture_window_s", "unit_bound_by")} for r in alt["segments"]],
            },
            "subtitles": {
                "path": str(out_root / video / f"{video}.srt"), "max_cue_s": MAX_CUE_S,
                "method": "sentence cues (then ; : , and, last, words for a cue over max_cue_s); each boundary is"
                " estimated by spoken characters from the previous one and moved to a pause in the pinned wav"
                " (10 ms frames 40 dB below the loudest, Kokoro's own pause rule; between sentences the longest"
                " pause within 1 s); the display text is the cue text",
                "longest_cue_s": round(max(srt_cue_seconds(srt), default=0.0), 3), "cues": len(srt_cue_seconds(srt)),
            },
        }  # fmt: skip
        if video == DEMO:
            doc["alternative_v12_windows"]["cap"] = alt["cap"]
        if r62_applied(main):
            doc["rule_r62"] = MOMENT_TAIL_RULE
        (out_root / video).mkdir(parents=True, exist_ok=True)
        (out_root / video / "timeline.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        (out_root / video / f"{video}.srt").write_text(srt, encoding="utf-8")
        out[video] = doc
    return out


# --- phonemes (the pronunciation check) ---------------------------------------------------------


def phonemes(
    data: Mapping[str, Any],
    out_root: Path,
    *,
    threads: int = 1,
    runner: Callable[..., Any] = subprocess.run,
    python: Path = TTS_PYTHON,
    sha_file: Path = MODELS_SHA_FILE,
    tts_root: Path = TTS_ROOT,
) -> dict[str, Any]:
    """The phonemes Kokoro reads for every distinct spoken text (worker mode ``phonemes``: espeak-ng
    through Kokoro's own tokenizer, no audio), written to ``out_root/phonemes.json``; compared with
    the phonemes recorded at synthesis where a ``narration.json`` exists."""
    preflight.check_output_path(out_root)
    models = verify_models(sha_file, tts_root)
    voice = voice_settings(data)
    first: dict[str, str] = {}
    for video in VIDEOS:
        for seg in narrated(data, video):
            first.setdefault(seg["spoken"], f"{video}/{seg['id']}")
    job = {
        "mode": "phonemes", "voice": voice["voice"], "lang": voice["lang"], "speed": voice["speed"], "threads": threads,
        "model": models[MODEL_FILE], "voices": models[VOICES_FILE],
        "items": [{"id": sid, "text": text} for text, sid in first.items()],
    }  # fmt: skip
    result = run_worker(job, out_root / "_work-phonemes", threads=threads, runner=runner, python=python)
    recorded: dict[str, str] = {}
    for video in VIDEOS:
        path = out_root / video / "narration.json"
        if path.exists():
            for r in json.loads(path.read_text(encoding="utf-8"))["segments"]:
                recorded[f"{video}/{r['id']}"] = r.get("phonemes", "")
    items = [{"id": r["id"], "spoken": next(t for t, s in first.items() if s == r["id"]), "phonemes": r["phonemes"],
              "same_as_synthesis": recorded.get(r["id"]) == r["phonemes"] if r["id"] in recorded else None}
             for r in result["items"]]  # fmt: skip
    doc = {"schema": "scenelab.video.narration-phonemes/v2", "lang": voice["lang"], "engine": result["engine"],
           "pronunciation": data["pronunciation"], "items": items}  # fmt: skip
    (out_root / "phonemes.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


# =============================================================================================
# command line
# =============================================================================================


def out_root(parts: Sequence[str] = OUT_DIR) -> Path:
    return Path(preflight.VIDEO_ROOT).joinpath(*parts)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="video.narrate", description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--data", default=str(DATA_PATH))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="the data against the notes file")
    s = sub.add_parser("synth", help="synthesize every segment")
    s.add_argument("--replace", action="store_true", help="overwrite an earlier run's outputs")
    s.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    r = sub.add_parser("rerun", help="synthesize again and compare the wav sha256")
    r.add_argument("--threads", type=int, default=DEFAULT_THREADS)
    sub.add_parser("compare", help="only the determinism comparison of the two runs already made")
    sub.add_parser("phonemes", help="the phonemes Kokoro reads for every spoken text (no audio)")
    t = sub.add_parser("timeline", help="the U38 / R46 / R62 timeline and the .srt per video")
    t.add_argument("--narration-root", default=None,
                   help="narration.json and the pinned wavs (default VIDEO_ROOT/raw/narration/v2)")  # fmt: skip
    t.add_argument("--timeline-root", default=None,
                   help="where timeline.json and the .srt go (default VIDEO_ROOT/raw/narration/v2b; never the v2 root)")  # fmt: skip
    t.add_argument(
        "--montage-windows", choices=("code", "data"), default="code",
        help="code: placed by make_physics_montage.plan_window (default); data: the nominal V12 seconds"
        " of the data file, unplaced (no montage moment check)",
    )  # fmt: skip
    t.add_argument(
        "--moments", choices=("clips", "none"), default="clips",
        help="clips: the decisive moments from VIDEO_ROOT/clips provenance and evidence (default); none: unchecked",
    )  # fmt: skip
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    data_path = Path(args.data)
    data = load_data(data_path)
    if args.command == "check":
        notes = Path(data["provenance"]["notes"]["path"])
        problems = check_against_notes(data, notes.read_text(encoding="utf-8"))
        if sha256_file(notes) != data["provenance"]["notes"]["sha256"]:
            problems.append(f"{notes}: sha256 is not the recorded {data['provenance']['notes']['sha256']}")
        for p in problems:
            print(f"problem: {p}")
        print("ok" if not problems else f"{len(problems)} problems")
        return 0 if not problems else 1
    if args.command == "synth":
        docs = synthesize(data, out_root(), data_path=data_path, threads=args.threads, replace=args.replace)
        for video, doc in docs.items():
            print(f"{video}: {len(doc['segments'])} segments, {doc['total_audio_s']:.2f} s of audio")
        return 0
    if args.command in ("rerun", "compare"):
        first_root, second_root = out_root(), out_root(RERUN_DIR)
        if args.command == "rerun":
            synthesize(data, second_root, data_path=data_path, threads=args.threads, replace=True)
        same = record_determinism(first_root, second_root)
        print("deterministic" if same else "NOT deterministic: the first run's wavs are used")
        return 0
    if args.command == "phonemes":
        doc = phonemes(data, out_root())
        differ = [i["id"] for i in doc["items"] if i["same_as_synthesis"] is False]
        print(f"{len(doc['items'])} texts; phonemes differ from synthesis for {differ}")
        return 0
    narration_root = Path(args.narration_root) if args.narration_root else out_root()
    timeline_root = Path(args.timeline_root) if args.timeline_root else out_root(TIMELINE_DIR)
    try:  # a wrong root, one outside VIDEO_ROOT or the v2 root is a refusal (exit 6), never a traceback
        preflight.check_output_path(timeline_root)
        montage = montage_windows() if args.montage_windows == "code" else None
        moments = decisive_moments() if args.moments == "clips" else None
        docs = build_timelines(data, timeline_root, montage=montage, moments=moments, narration_root=narration_root)
    except (OSError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_CHECK_FAILED
    failed = []
    for doc in docs.values():
        print(timeline_table(doc["timeline"]))
        for g in doc["timeline"]["groups"]:
            print(f"  group {g['group']} {g['members']}: {g['duration_s']:.2f} s (literal per segment {g['literal_per_segment_s']:.2f} s)")
        print(f"  (V12 §3 windows: {doc['alternative_v12_windows']['total_s']:.2f} s;"
              f" longest subtitle cue {doc['subtitles']['longest_cue_s']:.2f} s)")  # fmt: skip
        failed += [f"{doc['video']} {f}" for f in doc["timeline"]["checks"]["failures"]]
    # every check and the cap are reported before the exit code is chosen: a failed check (6) is
    # never hidden by an over-cap run (5)
    cap = docs[DEMO]["timeline"]["cap"]
    ran = sum(doc["timeline"]["checks"]["moments_checked"] for doc in docs.values())
    skipped = sum(doc["timeline"]["checks"]["moments_skipped"] for doc in docs.values())
    if failed:
        print(f"CHECKS FAILED ({len(failed)}): {failed}")
    if not cap["within"]:
        print(f"OVER THE CAP: the overall demo is {cap['total_s']:.2f} s,"
              f" {cap['over_by_s']:.2f} s over {cap['cap_s']:.0f} s; nothing was cut")  # fmt: skip
    else:
        print(f"overall demo {cap['total_s']:.2f} s, within {cap['cap_s']:.0f} s")
    if not failed:
        if ran == 0:
            reasons = ", ".join(sorted({f"--moments {args.moments}" if args.moments == "none" else "",
                                        f"--montage-windows {args.montage_windows}" if args.montage_windows == "data" else ""} - {""}))  # fmt: skip
            print(f"narration checks pass; moment checks skipped ({reasons or 'none applicable'})")
        else:
            print(f"every check passes ({ran} moment checks ran" + (f", {skipped} skipped)" if skipped else ")"))
    if failed:
        return EXIT_CHECK_FAILED
    return EXIT_OVER_CAP if not cap["within"] else 0


if __name__ == "__main__":
    sys.exit(main())
