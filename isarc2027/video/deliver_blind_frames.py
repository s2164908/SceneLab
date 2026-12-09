"""Deliver the Unity frames of the blind-review request to Lane D (V3a; R42, R10, R12).

    python -m video.deliver_blind_frames --request-sha256 <64 hex> [--request <video_request.json>] \\
        [--data-root <dir with stage31/records and site/records>] [--units UNIT_ID ...] \\
        [--dry-run | --list-units]

Lane D's request (``blind-v2/video-request/v1``, default ``BLIND_REQUEST``) names 18 archived executions
by ``hazard_execution_index``, the k-th execution whose ``purpose`` is ``hazard`` (``hazard_record_index``
maps it to the index ``replay_v3 --execution`` takes). Each was recorded as one R42 cell by
``video.replay_launches --frames-fps 10`` into ``VIDEO_ROOT/raw/v3/blind/<unit_id>/`` (``launches.json`` and
``launch-<k>/``). The delivery is incremental: each run checks every selected unit and copies each one that
is complete, per unit, into ``BLIND_FRAMES_ROOT/<unit_id>/`` (the explicit constant; Lane D's tree, outside
``VIDEO_ROOT``, and the only place this tool writes besides its manifest). A unit is

* ``delivered`` when its cell is complete and right. With an accepted launch it gets the accepted launch's
  HAZARD episode frames only (never the control or forced-entry episode) under Unity's own names
  ``frame_000000.png`` ..., contiguous from 0, 30 s x fps of them (300 at 10 fps); ``frames.sha256``
  (``sha256sum -c`` format, names relative to the unit's directory) covering exactly those files and
  checked against the recording's own ``frames.sha256``; and the cell's ``launches.json`` (every launch and
  its verdict), written last. With five launches used and none accepted (R42) it gets ``launches.json``
  only, and the run says so (a ``NO ACCEPTED LAUNCH`` line, ``mode: launches_only``). Lane D takes the
  next unit;
* ``pending`` when it is not ready yet, which is normal while recording goes on: no ``launches.json`` yet,
  ``replay_launches`` has not finished the cell, or it finished without an accepted launch before using
  all five (``replay_launches --resume`` continues it). Nothing is written for a pending unit;
* ``refused`` when it is wrong, not late (listed below). Nothing is written for it, and the other units
  are still delivered;
* ``not_selected`` when ``--units`` left it out of this run (its entry in ``delivery.json`` is carried over
  from the last run of the same request).

Run it again as cells complete: units that became ready are added, files already delivered with the same
bytes are left alone, and a file with other bytes is never overwritten (that unit is refused).

The request's sha256 is passed on the command line and compared with the file; a mismatch is a
refusal. Its ``frame_spec.capture`` text must say 1280x720, a rate of ``frames.FRAME_FPS_CHOICES`` and
30 s, and the rate times 30 s must be ``frames.expected_frame_count``.

What makes a unit ``refused``:

* it is not in the records, its ``evidence_dir`` or archived ``outcome_code`` is not its record's, or its
  hazard ordinal does not name a hazard execution;
* a ``launches.json`` that is not JSON or not the R42 schema; with an accepted launch, one that
  ``cc.read_launches`` does not accept (R42: at most five, the accepted one the first match, rows equal to
  their replay.json);
* a replay in the cell that is not of the requested run, execution, purpose and seed (every
  ``replay.json`` of the cell is read) or of the request's ``job_sha256`` (the stored job.json that
  replay read);
* an accepted launch that is not a clean capture at the requested rate (``cc.check_replay_run``), is not
  1280x720 (there is no 960x540 fallback for these), whose hazard frames.json does not say the rate,
  the count and 1280x720, whose frames are not exactly ``frame_000000.png`` .. ``frame_<count - 1>.png``
  or are not 1280x720 PNGs, or whose files do not match the recording's ``frames.sha256``;
* a destination other than ``BLIND_FRAMES_ROOT/<unit_id>``, spelled or reached any other way: ``..``,
  a link below the root, a path under ``/data`` (R12); an existing destination file with different bytes,
  a file there that is not part of the delivery, or any file there for a unit that is still pending.
  ``frames/<unit_id>/`` must hold only the delivered files: anything else in it, a leftover
  ``.<name>.part`` of a killed run included, makes every later run refuse that unit until it is removed;
* a cell that parses but is not shaped as the tools write it (``launches.json`` or a ``replay.json`` that
  is not an object, ``launches`` not a list or a row not an object, ...) is refused as ``unreadable cell``,
  and the other units are still delivered.

The replay's worktree commit (rc3 for 3.1 units, the site worktree for site units) is not pinned here:
the replay must be clean and pass its setup checks (``cc.check_replay_run``), and the commit, the redress
version and the tool commit it ran at are recorded in ``delivery.json``.

Refused for the whole run (exit 2, nothing written, nothing delivered): the request or its sha256, a
``--units`` name that is not in the request, Lane D's key directory missing, or ``BLIND_FRAMES_ROOT``
being a link.

Records: ``VIDEO_ROOT/raw/v3/blind/delivery.json`` (``isarc27-video-blind-delivery/v1``, rewritten by each
non-dry run, even when nothing was ready): the request (path, sha256), the tool, the lists ``delivered``,
``pending``, ``refused`` and ``not_selected``, and for every unit of the request its status, why it is
pending or refused, the record index and seed, source cell, destination, accepted launch, file counts,
sha256 of the delivered ``frames.sha256`` and ``launches.json`` (and of the recording's), what the write did
and when the unit was last checked. ``complete`` is true only when every unit is delivered.
``--dry-run`` checks everything, prints that plan as JSON on stdout and writes nothing, not even the
manifest. ``--list-units`` needs no cells: it checks the request against the records and prints, per unit,
the record index (the value for ``replay_v3 --execution``), the seed, the ``replay_v3`` record/execution/seed
arguments, the cell directory to record into and the destination; nothing is written either. ``--units``
limits any of them to the named units.

Exit codes:
  0  done: every selected unit is delivered (or already was) or pending; pending and launches-only units
     are said so, never an error. With --dry-run: planned
  2  refused for the whole run before anything was written: the request or its sha256, a --units name,
     Lane D's key directory or BLIND_FRAMES_ROOT (the problems are printed)
  3  at least one unit is refused (REFUSED lines say why; nothing written for it); the other ready units
     were delivered
  4  incomplete: a write or the check of what was written failed after the first file; the manifest
     says which unit (the destination may hold part of a delivery: run it again)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Final

_CLONE_ROOT = Path(__file__).resolve().parents[1]
if str(_CLONE_ROOT) not in sys.path:  # run as a script
    sys.path.insert(0, str(_CLONE_ROOT))

from video import clip_common as cc  # noqa: E402
from video import frames, preflight  # noqa: E402
from video.replay_common import (  # noqa: E402
    EXIT_INCOMPLETE,
    EXIT_REFUSED,
    Refused,
    git_head,
    hazard_record_index,
    require_outside_data,
    require_under_raw,
    write_json,
)

SCHEMA: Final = "isarc27-video-blind-delivery/v1"
REQUEST_SCHEMA: Final = "blind-v2/video-request/v1"
EXIT_DELIVERED: Final = 0
EXIT_UNIT_REFUSED: Final = 3  # some unit is refused; the ready ones were delivered
READY, PENDING, REFUSED = "ready", "pending", "refused"  # a unit's state in this run's plan
DELIVERED, NOT_SELECTED, INCOMPLETE = "delivered", "not_selected", "incomplete"  # ... in delivery.json

# Lane D's tree. The one destination: nothing is written below any other path (R10 allows only
# VIDEO_ROOT for every other tool; this is the explicit exception), tests point it at a tmp path.
BLIND_KEY_DIR: Final = Path("/mnt/cold/scenelab-isarc27/human/blind-v2")
BLIND_FRAMES_ROOT: Final = BLIND_KEY_DIR / "frames"
BLIND_REQUEST: Final = BLIND_KEY_DIR / "video_request.json"
SOURCE_PARTS: Final = ("raw", "v3", "blind")  # below VIDEO_ROOT: <unit_id>/ cells and delivery.json
MANIFEST_NAME: Final = "delivery.json"
EPISODE: Final = "hazard"  # the only episode delivered
FRAMES_SHA256: Final = "frames.sha256"
LAUNCHES_JSON: Final = "launches.json"
WANTED_SIZE: Final = (1280, 720)  # Lane D's packer requires it
FAMILIES: Final = {"stage31": "stage31", "site": "site"}  # request family -> data/<dir>/records
UNIT_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")


class DeliveryRefused(Refused):
    """Refused before anything was written (exit 2); ``problems`` lists each one."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = list(problems)


# --- the request ------------------------------------------------------------------------------


@dataclass(frozen=True)
class FrameSpec:
    size: tuple[int, int]
    fps: int
    seconds: int
    count: int  # frames per unit: seconds x fps


@dataclass(frozen=True)
class Unit:
    unit_id: str
    family: str
    task_id: str
    k: int  # hazard_execution_index: the k-th hazard execution of the record
    evidence_dir: str
    job_sha256: str
    outcome_code: str | None  # archived_outcome_code


def parse_frame_spec(spec: Any) -> FrameSpec:
    """The capture the request asks for, from ``frame_spec.capture``'s own words (the request is pinned
    by sha256, so the text is the one that was approved): exactly one ``WxH``, one ``N fps`` and one
    ``N s``; 1280x720, a rate of ``frames.FRAME_FPS_CHOICES``, and a whole episode (30 s)."""
    text = spec.get("capture") if isinstance(spec, dict) else None
    if not isinstance(text, str):
        raise Refused("the request's frame_spec has no capture text")
    sizes = re.findall(r"\b(\d{3,5})x(\d{3,5})\b", text)
    rates = re.findall(r"\b(\d+) fps\b", text)
    seconds = re.findall(r"\b(\d+) s\b", text)
    if len(sizes) != 1 or len(rates) != 1 or len(seconds) != 1:
        raise Refused(f"cannot read one size, one rate and one duration from {text!r}")
    size, fps, secs = (int(sizes[0][0]), int(sizes[0][1])), int(rates[0]), int(seconds[0])
    if size != WANTED_SIZE:
        raise Refused(f"the request asks for {size[0]}x{size[1]}, not {WANTED_SIZE[0]}x{WANTED_SIZE[1]}")
    try:
        frames.check_frame_fps(fps)
    except ValueError as exc:
        raise Refused(f"the request's rate: {exc}") from None
    count = secs * fps
    if secs != 30 or count != frames.expected_frame_count(fps):
        raise Refused(f"{secs} s at {fps} fps is {count} frames, not a whole 30 s episode")
    return FrameSpec(size, fps, secs, count)


def _unit(row: Any, index: int) -> Unit:
    if not isinstance(row, dict):
        raise Refused(f"executions[{index}] is not an object")
    unit_id, family, k = row.get("unit_id"), row.get("family"), row.get("hazard_execution_index")
    if not isinstance(unit_id, str) or UNIT_ID.fullmatch(unit_id) is None:
        raise Refused(f"executions[{index}]: unit_id {unit_id!r} is not a plain name")
    if family not in FAMILIES:
        raise Refused(f"{unit_id}: family {family!r} is not one of {sorted(FAMILIES)}")
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        raise Refused(f"{unit_id}: hazard_execution_index {k!r} is not a non-negative integer")
    task_id, evidence = row.get("task_id"), row.get("evidence_dir")
    sha = row.get("job_sha256")
    if not isinstance(task_id, str) or not isinstance(evidence, str) or not evidence:
        raise Refused(f"{unit_id}: task_id and evidence_dir must be text")
    if not isinstance(sha, str) or SHA256_HEX.fullmatch(sha) is None:
        raise Refused(f"{unit_id}: job_sha256 {sha!r} is not a sha256")
    return Unit(unit_id, str(family), task_id, k, evidence, sha, row.get("archived_outcome_code"))


def read_request(path: Path, sha256: str) -> tuple[FrameSpec, list[Unit], dict[str, Any]]:
    """The request at ``path`` if its sha256 is ``sha256`` (all 64 hex digits, any case): the capture it
    asks for, its units in order, and a record of the file. ``Refused`` otherwise."""
    if SHA256_HEX.fullmatch(str(sha256).lower()) is None:
        raise Refused(f"the request sha256 must be all 64 hex digits, not {sha256!r}")
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise Refused(f"cannot read the request {path}: {exc}") from None
    actual = hashlib.sha256(raw).hexdigest()
    if actual != str(sha256).lower():
        raise Refused(f"the request {path} has sha256 {actual}, not the {sha256} given")
    try:
        request = json.loads(raw)
    except ValueError as exc:
        raise Refused(f"the request {path} is not JSON: {exc}") from None
    if not isinstance(request, dict) or request.get("schema") != REQUEST_SCHEMA:
        raise Refused(f"the request {path} is not a {REQUEST_SCHEMA}")
    rows = request.get("executions")
    if not isinstance(rows, list) or not rows:
        raise Refused("the request lists no executions")
    units = [_unit(row, i) for i, row in enumerate(rows)]
    ids = [u.unit_id for u in units]
    if len(set(ids)) != len(ids):
        raise Refused(f"the request names a unit twice: {sorted(i for i in set(ids) if ids.count(i) > 1)}")
    spec = parse_frame_spec(request.get("frame_spec"))
    return spec, units, {"path": str(path), "sha256": actual, "bytes": len(raw), "schema": REQUEST_SCHEMA}


# --- the destination (Lane D's tree, and no other) --------------------------------------------


def require_blind_destination(path: str | os.PathLike[str]) -> Path:
    """``path`` if it is ``BLIND_FRAMES_ROOT/<unit_id>`` and is reached no other way, else ``Refused``.

    The constant is read now (tests move it). The path as written (made absolute and normalised, so
    ``root/../x`` is ``x``) must be exactly the root plus one plain name; neither the root nor that
    directory may be a link (a link to anywhere, even back inside the root, is a way to land
    elsewhere); what it resolves to must be that name below the root's own resolution, and not under
    ``/data`` (R12)."""
    root = Path(os.path.abspath(BLIND_FRAMES_ROOT))
    written = Path(os.path.abspath(path))
    if written.parent != root or UNIT_ID.fullmatch(written.name) is None:
        raise Refused(f"{path} is not a unit directory directly below {root}: the only destination")
    for link in (root, written):
        if os.path.islink(link):
            raise Refused(f"{link} is a link: nothing is delivered through a link")
    if Path(os.path.realpath(written)) != Path(os.path.realpath(root)) / written.name:
        raise Refused(f"{written} resolves to {os.path.realpath(written)}, not below {root}")
    try:
        require_outside_data(written)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    return written


# --- one unit's plan ------------------------------------------------------------------------------


@dataclass
class Artifact:
    """One file to deliver: its name in the unit's directory, sha256, and where its bytes come from."""

    name: str
    sha256: str
    size: int
    source: Path | None = None  # copied from here ...
    data: bytes | None = None  # ... or written from these bytes (frames.sha256, launches.json)
    state: str = "new"  # new | identical (already there with these bytes)


@dataclass
class UnitPlan:
    unit: Unit
    record_index: int
    seed: int
    cell: Path | None
    destination: Path | None
    accepted_launch: int | None = None
    launches: dict[str, Any] = field(default_factory=dict)  # the cell's launches.json, parsed
    artifacts: list[Artifact] = field(default_factory=list)
    recording: dict[str, Any] = field(default_factory=dict)  # what the accepted launch says
    status: str = READY  # READY (to be written), PENDING (not complete yet) or REFUSED (wrong)
    reason: str | None = None  # why PENDING
    problems: list[str] = field(default_factory=list)  # why REFUSED

    @property
    def mode(self) -> str | None:
        if self.status != READY:
            return None
        return "frames_and_launches" if self.accepted_launch is not None else "launches_only"

    def view(self, checked_at: str) -> dict[str, Any]:
        """The unit's entry of the plan and of delivery.json."""
        frame_files = [a for a in self.artifacts if frames.FRAME_FILE.fullmatch(a.name)]
        listed = {a.name: {"sha256": a.sha256, "bytes": a.size} for a in self.artifacts if a not in frame_files}
        rows = self.launches.get("launches") or []
        entry: dict[str, Any] = {
            "unit_id": self.unit.unit_id,
            "family": self.unit.family,
            "task_id": self.unit.task_id,
            "hazard_execution_index": self.unit.k,
            "record_index": self.record_index,
            "seed": self.seed,
            "status": self.status,
            "pending_reason": self.reason,
            "problems": list(self.problems),
            "checked_at": checked_at,
            "replay_v3_args": replay_args(self.unit, self.record_index, self.seed) if self.record_index >= 0 else None,
            "source": None if self.cell is None else str(self.cell),
            "destination": None if self.destination is None else str(self.destination),
            "mode": self.mode,
            "accepted_launch": self.accepted_launch,
            "launches_used": self.launches.get("launches_used"),
            "max_launches": self.launches.get("max_launches"),
            "launches_exit_code": self.launches.get("exit_code"),
            "first_started_at": rows[0].get("started_at") if rows else None,
            "last_ended_at": rows[-1].get("ended_at") if rows else None,
            "files": None,
            "frames_manifest_sha256": None,
            "recording": None,
            "states": None,
        }
        if self.status == READY:
            entry["files"] = {
                "frames": len(frame_files),
                "total": len(self.artifacts),
                FRAMES_SHA256: listed.get(FRAMES_SHA256),
                LAUNCHES_JSON: listed.get(LAUNCHES_JSON),
            }
            entry["frames_manifest_sha256"] = (
                frames.manifest_sha256([(a.name, a.sha256) for a in frame_files]) if frame_files else None
            )
            entry["recording"] = self.recording or None
            entry["states"] = {
                state: sum(1 for a in self.artifacts if a.state == state) for state in ("new", "identical")
            }
        return entry


def replay_args(unit: Unit, index: int, seed: int) -> list[str]:
    """The record, execution (the record index, not the hazard ordinal) and seed arguments of the
    ``replay_v3`` command that records this unit."""
    return [
        "--record", f"data/{FAMILIES[unit.family]}/records/{unit.unit_id}.json",
        "--execution", str(index), "--seed", str(seed),
    ]  # fmt: skip


def resolve_unit(unit: Unit, data_root: Path) -> tuple[int, int, list[str]]:
    """``(record index, seed, problems)``: the record of the unit's family, the execution its hazard
    ordinal names (``hazard_record_index``), and whether the request agrees with that record (run_id,
    task_id, the execution's evidence_dir and archived outcome_code). The index and seed are only
    meaningful without problems."""
    path = Path(data_root) / FAMILIES[unit.family] / "records" / f"{unit.unit_id}.json"
    try:
        record = _read_json(path)
        index = hazard_record_index(record, unit.k)
    except (OSError, ValueError, Refused) as exc:
        return -1, -1, [f"{unit.unit_id}: {exc}"]
    execution = record["executions"][index]
    problems = [
        f"{unit.unit_id}: {what} is {got!r} in {path.name}, the request's is {want!r}"
        for what, got, want in (
            ("run_id", record.get("run_id"), unit.unit_id),
            ("task_id", record.get("task_id"), unit.task_id),
            (f"evidence_dir of execution {index}", execution.get("evidence_dir"), unit.evidence_dir),
            (
                f"outcome_code of execution {index}",
                (execution.get("verification") or {}).get("outcome_code"),
                unit.outcome_code,
            ),
        )
        if got != want
    ]
    seed = execution.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        problems.append(f"{unit.unit_id}: execution {index} has no integer seed")
        seed = -1
    return index, seed, problems


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _identity_problems(replay: dict[str, Any], unit: Unit, index: int, seed: int, where: str) -> list[str]:
    """Whether a replay.json is of the requested run, execution, purpose and seed (and of the request's
    job: the stored job.json it read has the request's sha256)."""
    problems: list[str] = []

    def need(got: Any, want: Any, what: str) -> None:
        if got != want:
            problems.append(f"{where}: {what} is {got!r}, the request's is {want!r}")

    record = replay.get("record") or {}
    need(record.get("run_id"), unit.unit_id, "run_id")
    need(record.get("task_id"), unit.task_id, "task_id")
    need(replay.get("execution_index"), index, "execution_index")
    need(replay.get("execution_purpose"), "hazard", "execution_purpose")
    need(replay.get("seed"), seed, "seed")
    stored = replay.get("stored_evidence") or {}
    need(stored.get("record_evidence_dir"), unit.evidence_dir, "stored evidence_dir")
    if not isinstance(stored.get("dir"), str):
        problems.append(f"{where}: names no stored evidence directory to check the request's job_sha256")
        return problems
    job = Path(stored["dir"]) / "job.json"
    try:
        have = hashlib.sha256(job.read_bytes()).hexdigest()
    except OSError as exc:
        problems.append(f"{where}: cannot read the stored job {job} to check the request's job_sha256: {exc}")
    else:
        need(have, unit.job_sha256, f"job_sha256 of {job}")
    return problems


def _hazard_frames(
    launch: Path, spec: FrameSpec
) -> tuple[list[tuple[str, str]], dict[str, Any], list[str]]:
    """The accepted launch's hazard frames: ``(name, sha256)`` in order, the hazard ``frames.json``, and
    what is wrong (the count, names and contiguity, rate, size, and the recording's own sha256 list)."""
    directory = launch / "frames" / EPISODE
    problems: list[str] = []
    meta: dict[str, Any] = {}
    try:
        loaded = _read_json(directory / "frames.json")
    except (OSError, ValueError) as exc:
        problems.append(f"{directory}/frames.json is unreadable: {exc}")
    else:
        if isinstance(loaded, dict):
            meta = loaded  # an empty object is compared too: every key is then wrong
            for key, want in (("fps", spec.fps), ("count", spec.count), ("width", spec.size[0]), ("height", spec.size[1])):
                if meta.get(key) != want:
                    problems.append(f"{directory}/frames.json {key} is {meta.get(key)!r}, not {want}")
            if meta.get("episode") not in (None, EPISODE):
                problems.append(f"{directory}/frames.json is of episode {meta.get('episode')!r}")
        else:
            problems.append(f"{directory}/frames.json is not an object ({type(loaded).__name__})")
    try:
        numbers = frames.frame_numbers(directory)
    except ValueError as exc:
        return [], meta, [*problems, str(exc)]
    wanted = list(range(spec.count))
    if numbers != wanted:
        missing = sorted(set(wanted) - set(numbers))[:5]
        extra = sorted(set(numbers) - set(wanted))[:5]
        problems.append(
            f"{directory}: {len(numbers)} frame files, not frame_000000.png .. frame_{spec.count - 1:06d}.png "
            f"({spec.count} contiguous from 0): missing {missing}, extra {extra}"
        )
        return [], meta, problems
    wrong = []
    for n in numbers:
        try:
            size = frames.png_size(directory / f"frame_{n:06d}.png")
        except (OSError, ValueError) as exc:
            wrong.append(f"frame_{n:06d}.png ({exc})")
            continue
        if size != spec.size:
            wrong.append(f"frame_{n:06d}.png is {size[0]}x{size[1]}")
    if wrong:
        problems.append(
            f"{len(wrong)} of {spec.count} hazard frames are not {spec.size[0]}x{spec.size[1]} "
            f"(Lane D's packer requires it; no smaller capture is delivered): {wrong[:3]}"
        )
        return [], meta, problems
    entries = frames.hash_frames(directory, 0, spec.count)
    try:
        listed = frames.parse_sha256sum((launch / FRAMES_SHA256).read_text(encoding="utf-8"))
        frames.check_against_sha_list(entries, listed, prefix=f"frames/{EPISODE}")
    except (OSError, ValueError) as exc:
        problems.append(f"the hazard frames do not match the recording's {launch / FRAMES_SHA256}: {exc}")
    return entries, meta, problems


def _destination_state(plan: UnitPlan) -> list[str]:
    """Compare the plan with what the destination holds now (read only): mark identical files, and
    return the problems: a link, a different file, a file that is not part of the delivery."""
    problems: list[str] = []
    dest = plan.destination
    if dest is None or not dest.exists():
        return problems
    if not dest.is_dir():
        return [f"{dest} exists and is not a directory"]
    planned = {a.name: a for a in plan.artifacts}
    for entry in sorted(dest.iterdir()):
        if entry.name not in planned:
            problems.append(f"{entry} is not part of this delivery (remove it, or it is another delivery's)")
            continue
        art = planned[entry.name]
        if entry.is_symlink() or not entry.is_file():
            problems.append(f"{entry} is not a plain file")
        elif entry.stat().st_size != art.size or hashlib.sha256(entry.read_bytes()).hexdigest() != art.sha256:
            problems.append(f"{entry} exists with different bytes: never overwritten")
        else:
            art.state = "identical"
    return problems


def _progress(launches: dict[str, Any]) -> str:
    rows = launches.get("launches")
    used = len(rows) if isinstance(rows, list) else launches.get("launches_used")
    return f"{used} of {launches.get('max_launches')} launches"


def plan_unit(unit: Unit, spec: FrameSpec, *, data_root: Path, source_root: Path) -> UnitPlan:
    """Check one unit's record and cell and plan what is delivered. The plan's ``status`` is READY (its
    ``artifacts`` are to be written), PENDING (the cell is not complete yet: ``reason``) or REFUSED
    (``problems``); a wrong cell is refused whether or not it is complete. Reads the cell and the
    destination, writes nothing."""
    uid = unit.unit_id
    plan = UnitPlan(unit, -1, -1, None, None)

    def refuse(*problems: str) -> UnitPlan:
        plan.status, plan.reason, plan.artifacts = REFUSED, None, []
        plan.problems += [f"{uid}: {p}" for p in problems]
        return plan

    # the record: which execution the request names, and that the request agrees with the record
    index, seed, record_problems = resolve_unit(unit, data_root)
    if record_problems:
        plan.problems = record_problems
        plan.status = REFUSED
        return plan
    plan.record_index, plan.seed = index, seed
    try:
        plan.destination = require_blind_destination(Path(BLIND_FRAMES_ROOT) / uid)
        plan.cell = cell = Path(source_root) / uid
        require_under_raw(cell)
    except (Refused, ValueError) as exc:
        return refuse(str(exc))
    launches_path = cell / LAUNCHES_JSON
    if not launches_path.is_file():
        plan.status, plan.reason = PENDING, f"no {LAUNCHES_JSON} yet: the cell has not been recorded"
        return _pending_destination(plan)
    try:
        launches_bytes = launches_path.read_bytes()
        launches = json.loads(launches_bytes)
    except (OSError, ValueError) as exc:
        return refuse(f"unreadable cell: {launches_path} is unusable: {exc}")
    if not isinstance(launches, dict):
        return refuse(f"unreadable cell: {launches_path} is not a JSON object ({type(launches).__name__})")
    rows = launches.get("launches")
    if rows is not None and not isinstance(rows, list):
        return refuse(f"unreadable cell: {launches_path}: 'launches' is not a list ({type(rows).__name__})")
    for i, row in enumerate(rows or []):
        if not isinstance(row, dict):
            return refuse(f"unreadable cell: {launches_path}: launches[{i}] is not an object ({type(row).__name__})")
    plan.launches, plan.accepted_launch = launches, launches.get("accepted_launch")
    problems: list[str] = []
    if launches.get("schema") != cc.LAUNCHES_SCHEMA:
        problems.append(f"{launches_path} has schema {launches.get('schema')!r}")

    # every replay of the cell is of the requested execution
    replays = 0
    for row in rows or []:
        replay_path = cell / f"launch-{row.get('launch')}" / "replay.json"
        try:
            replay = _read_json(replay_path)
        except (OSError, ValueError):
            continue
        if not isinstance(replay, dict):
            return refuse(f"unreadable cell: {replay_path} is not a JSON object ({type(replay).__name__})")
        replays += 1
        problems += _identity_problems(replay, unit, index, seed, str(replay_path))

    # is it complete? (a cell that replay_launches is still working on is pending, not wrong)
    wanted = cc.MAX_LAUNCHES
    launches_artifact = Artifact(LAUNCHES_JSON, _sha256(launches_bytes), len(launches_bytes), data=launches_bytes)
    if launches.get("complete") is not True:
        reason = f"replay_launches has not finished the cell ({_progress(launches)} so far)"
    elif plan.accepted_launch is None:
        rows = launches.get("launches")
        if not isinstance(rows, list) or not (len(rows) == launches.get("launches_used") == launches.get("max_launches") == wanted):
            errors = [r.get("error") for r in rows if isinstance(r, dict) and r.get("error")] if isinstance(rows, list) else []
            reason = (
                f"no launch accepted after {_progress(launches)} (exit_code {launches.get('exit_code')!r}"
                f"{'; ' + errors[-1] if errors else ''}): R42 reports a unit only after all {wanted}; "
                "continue it with replay_launches --resume"
            )
        else:
            reason = None
            plan.artifacts = [launches_artifact]
    else:
        reason = None
    if reason is not None:
        plan.status, plan.reason = PENDING, reason
        if problems:
            return refuse(*problems)
        return _pending_destination(plan)
    if plan.accepted_launch is not None:
        try:
            summary, accepted_dir = cc.read_launches(cell)
        except ValueError as exc:
            return refuse(*problems, str(exc))
        plan.launches = summary
        problems += _accepted_problems(plan, spec, accepted_dir, launches_artifact)
    if not replays:
        problems.append(f"no launch-<k>/replay.json in {cell}: nothing says which execution it is")
    if not problems:
        problems += _destination_state(plan)
    if problems:
        return refuse(*problems)
    return plan


def _pending_destination(plan: UnitPlan) -> UnitPlan:
    """A pending unit gets nothing written; if its destination already holds files the delivery is
    inconsistent (a cell that was delivered and is no longer complete): refuse instead of hiding it."""
    dest = plan.destination
    if dest is not None and dest.is_dir() and any(dest.iterdir()):
        plan.status, plan.reason, plan.artifacts = REFUSED, None, []
        plan.problems.append(
            f"{plan.unit.unit_id}: not ready yet, but {dest} already holds files: the cell no longer "
            "matches what was delivered"
        )
    return plan


def _accepted_problems(plan: UnitPlan, spec: FrameSpec, accepted_dir: Path, launches_artifact: Artifact) -> list[str]:
    """Check the accepted launch and plan its frames: the problems (empty: ``plan.artifacts`` and
    ``plan.recording`` are filled)."""
    try:
        replay = _read_json(accepted_dir / "replay.json")
    except (OSError, ValueError) as exc:
        return [f"{accepted_dir}/replay.json is unreadable: {exc}"]
    if not isinstance(replay, dict):
        return [f"unreadable cell: {accepted_dir}/replay.json is not a JSON object ({type(replay).__name__})"]
    problems: list[str] = []
    capture = replay.get("frames_capture") or {}
    commit = cc.dig(replay, "worktree", "commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        problems.append(f"{accepted_dir}/replay.json names no worktree commit")
    if capture.get("size") != list(spec.size):
        problems.append(
            f"the accepted launch was captured at {capture.get('size')}, not "
            f"{spec.size[0]}x{spec.size[1]}: the blind frames have no smaller fallback"
        )
    else:
        problems += [
            f"{accepted_dir}/replay.json: {p}"
            for p in cc.check_replay_run(
                replay, worktree_commit=str(commit), attempts=[], wanted_size=spec.size, out_size=spec.size, fps=spec.fps
            )
        ]
    entries, meta, frame_problems = _hazard_frames(accepted_dir, spec)
    problems += frame_problems
    if problems:
        return problems
    directory = accepted_dir / "frames" / EPISODE
    artifacts = [Artifact(name, sha, (directory / name).stat().st_size, source=directory / name) for name, sha in entries]
    listing = "".join(f"{sha}  {name}\n" for name, sha in entries).encode("utf-8")
    sums = Artifact(FRAMES_SHA256, _sha256(listing), len(listing), data=listing)
    plan.artifacts = [*artifacts, sums, launches_artifact]  # launches.json last: it marks the unit complete
    own = accepted_dir / FRAMES_SHA256
    plan.recording = {
        "launch_dir": str(accepted_dir),
        "replay_json": cc.file_record(accepted_dir / "replay.json"),
        "recording_frames_sha256": cc.file_record(own),
        "hazard_frames_json": meta,
        "capture": {k: capture.get(k) for k in ("fps", "size")},
        "worktree_commit": commit,
        "redress": cc.dig(replay, "redress", "version"),
        "tool_commit": cc.dig(replay, "tool", "commit"),
    }
    return []


# --- writing ----------------------------------------------------------------------------------


def _write(art: Artifact, target: Path) -> None:
    """``art`` at ``target`` through a temporary name in the same directory, so a file is either absent
    or whole."""
    temp = target.with_name(f".{target.name}.part")
    try:
        if art.source is not None:
            shutil.copyfile(art.source, temp)
        else:
            temp.write_bytes(art.data or b"")
        os.replace(temp, target)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def write_unit(plan: UnitPlan) -> list[str]:
    """Write what is not already there, then check the directory: exactly the planned files with the
    planned sha256. Returns the problems (empty: verified)."""
    dest = plan.destination
    require_blind_destination(dest)  # again, now that something is about to be written
    Path(BLIND_FRAMES_ROOT).mkdir(exist_ok=True)
    dest.mkdir(exist_ok=True)
    for art in plan.artifacts:
        target = dest / art.name
        if art.state == "identical":
            continue
        if target.exists() or target.is_symlink():
            return [f"{target} appeared since the check: not overwritten"]
        _write(art, target)
    problems = []
    names = sorted(p.name for p in dest.iterdir())
    if names != sorted(a.name for a in plan.artifacts):
        problems.append(f"{dest} holds {len(names)} files, not the planned {len(plan.artifacts)}")
    for art in plan.artifacts:
        got = frames.file_sha256(dest / art.name) if (dest / art.name).is_file() else None
        if got != art.sha256:
            problems.append(f"{dest / art.name}: sha256 {got}, planned {art.sha256}")
    return problems


# --- the run ----------------------------------------------------------------------------------


def source_root() -> Path:
    """``VIDEO_ROOT/raw/v3/blind``, read now (tests move VIDEO_ROOT)."""
    return Path(preflight.VIDEO_ROOT).joinpath(*SOURCE_PARTS)


def _plan_or_refuse(unit: Unit, spec: FrameSpec, data_root: Path, sources: Path) -> UnitPlan:
    """``plan_unit``, except that a cell whose JSON has a shape nobody checked for (it parses, but a field
    is not what the tools write) refuses that unit as ``unreadable cell`` instead of aborting the run: one
    bad cell never stops the others. The shapes that matter are checked in ``plan_unit`` with their own
    messages; this is the net under them."""
    try:
        return plan_unit(unit, spec, data_root=data_root, source_root=sources)
    except (AttributeError, TypeError, KeyError, IndexError) as exc:
        plan = UnitPlan(unit, -1, -1, None, None, status=REFUSED)
        plan.problems = [f"{unit.unit_id}: unreadable cell: {type(exc).__name__}: {exc}"]
        return plan


def select_units(units: list[Unit], names: Sequence[str] | None) -> list[Unit]:
    """The units a run looks at: all of them, or the ``--units`` names (in the request's order, each
    once). A name that is not in the request is a refusal of the whole run."""
    if not names:
        return units
    wanted = [name for part in names for name in part.split(",") if name]
    known = {u.unit_id for u in units}
    unknown = sorted(set(wanted) - known)
    if unknown:
        raise DeliveryRefused([f"--units names {unknown}, which the request does not have"])
    return [u for u in units if u.unit_id in set(wanted)]


def _previous_entries(path: Path, request_sha256: str) -> dict[str, dict[str, Any]]:
    """The unit entries of the last ``delivery.json`` if it is of this request; none otherwise."""
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
        if previous.get("schema") == SCHEMA and previous["request"]["sha256"] == request_sha256:
            return {e["unit_id"]: e for e in previous["units"] if isinstance(e, dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return {}


def deliver(
    request_path: Path,
    request_sha256: str,
    *,
    data_root: Path | None = None,
    dry_run: bool = False,
    units: Sequence[str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Check the selected units (``units``: names, default all) and deliver those that are ready
    (nothing with ``dry_run``): ``(exit code, manifest)``. ``DeliveryRefused`` for the whole run,
    before anything is written: the request, a ``units`` name it lacks, Lane D's key directory, a root
    that is a link. Pending and refused units are in the manifest and get nothing written."""
    spec, all_units, request = read_request(Path(request_path), request_sha256)
    selected = select_units(all_units, units)
    data = Path(data_root) if data_root is not None else _CLONE_ROOT / "data"
    sources = source_root()
    root = Path(BLIND_FRAMES_ROOT)
    if not root.parent.is_dir():  # the key directory is Lane D's: never created here
        raise DeliveryRefused([f"Lane D's key directory {root.parent} does not exist"])
    if os.path.islink(root):
        raise DeliveryRefused([f"{root} is a link: nothing is delivered through a link"])
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    plans = [_plan_or_refuse(unit, spec, data, sources) for unit in selected]
    by_unit = {p.unit.unit_id: p for p in plans}
    carried = _previous_entries(sources / MANIFEST_NAME, request["sha256"]) if len(selected) < len(all_units) else {}
    entries: list[dict[str, Any]] = []
    for unit in all_units:
        if unit.unit_id in by_unit:
            entries.append(by_unit[unit.unit_id].view(now))
        elif unit.unit_id in carried:  # not looked at in this run: what the last run saw
            entries.append({**carried[unit.unit_id], "carried_over": True})
        else:
            entries.append(
                {"unit_id": unit.unit_id, "family": unit.family, "task_id": unit.task_id,
                 "hazard_execution_index": unit.k, "status": NOT_SELECTED}  # fmt: skip
            )
    failed: list[str] = []
    if not dry_run:
        for entry in entries:
            plan = by_unit.get(entry["unit_id"])
            if plan is None or plan.status != READY:
                continue
            try:
                unit_problems = write_unit(plan)
            except (OSError, Refused) as exc:
                unit_problems = [f"{type(exc).__name__}: {exc}"]
            entry["verified"] = not unit_problems
            entry["status"] = INCOMPLETE if unit_problems else DELIVERED
            failed += [f"{plan.unit.unit_id}: {p}" for p in unit_problems]

    def ids(*statuses: str) -> list[str]:
        return [e["unit_id"] for e in entries if e["status"] in statuses]

    refused = ids(REFUSED)
    code = EXIT_INCOMPLETE if failed else EXIT_UNIT_REFUSED if any(
        by_unit.get(i) is not None for i in refused
    ) else EXIT_DELIVERED
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": now,
        "dry_run": dry_run,
        "tool": {**git_head(_CLONE_ROOT), "script": str(Path(__file__).resolve())},
        "request": request,
        "expected": {
            "episode": EPISODE,
            "size": list(spec.size),
            "fps": spec.fps,
            "seconds": spec.seconds,
            "frames_per_unit": spec.count,
        },
        "source_root": str(sources),
        "destination_root": str(BLIND_FRAMES_ROOT),
        "selected": [u.unit_id for u in selected],
        "units": entries,
        "delivered": ids(DELIVERED),
        "ready": ids(READY),  # only in a dry run: what a real run would deliver
        "pending": ids(PENDING),
        "refused": refused,
        "not_selected": ids(NOT_SELECTED),
        "without_accepted_launch": [e["unit_id"] for e in entries if e.get("mode") == "launches_only" and e["status"] in (DELIVERED, READY)],
        "problems": failed,
        "complete": all(e["status"] == DELIVERED for e in entries),
        "exit_code": code,
    }
    if not dry_run:
        write_json(sources / MANIFEST_NAME, manifest)
    return code, manifest


def list_units(
    request_path: Path, request_sha256: str, *, data_root: Path | None = None, units: Sequence[str] | None = None
) -> dict[str, Any]:
    """What each unit is to be recorded as, from the request and the records alone (no cell needed):
    per unit the record index, seed, ``replay_v3`` arguments, cell directory and destination.
    ``DeliveryRefused`` when a unit disagrees with its record."""
    spec, all_units, request = read_request(Path(request_path), request_sha256)
    data = Path(data_root) if data_root is not None else _CLONE_ROOT / "data"
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    for unit in select_units(all_units, units):
        index, seed, unit_problems = resolve_unit(unit, data)
        problems += unit_problems
        try:
            destination = str(require_blind_destination(Path(BLIND_FRAMES_ROOT) / unit.unit_id))
        except Refused as exc:
            problems.append(f"{unit.unit_id}: {exc}")
            destination = None
        rows.append(
            {
                "unit_id": unit.unit_id,
                "family": unit.family,
                "task_id": unit.task_id,
                "hazard_execution_index": unit.k,
                "record_index": index,
                "seed": seed,
                "replay_v3_args": replay_args(unit, index, seed),
                "frames_fps": spec.fps,
                "cell": str(source_root() / unit.unit_id),
                "destination": destination,
            }
        )
    if problems:
        raise DeliveryRefused(problems)
    return {"request": request, "frames_fps": spec.fps, "frames_per_unit": spec.count, "units": rows}


def _say(manifest: dict[str, Any]) -> None:
    """One line per unit looked at in this run, on stderr, and a count."""
    selected = set(manifest["selected"])
    word = {DELIVERED: "delivered", READY: "ready (dry run)"}
    for entry in manifest["units"]:
        uid, status = entry["unit_id"], entry["status"]
        if uid not in selected or entry.get("carried_over"):
            continue
        if status in (DELIVERED, READY, INCOMPLETE) and entry["mode"] == "launches_only":
            print(
                f"deliver_blind_frames: NO ACCEPTED LAUNCH: {uid}: launches.json only "
                f"({entry['launches_used']} launches, none matched the archive)",
                file=sys.stderr,
            )
        elif status in (DELIVERED, READY, INCOMPLETE):
            unchanged = " (already there, unchanged)" if entry["states"]["new"] == 0 else ""
            print(
                f"deliver_blind_frames: {word.get(status, status)}: {uid}: {entry['files']['frames']} frames of launch "
                f"{entry['accepted_launch']} + {FRAMES_SHA256} + {LAUNCHES_JSON} -> {entry['destination']}{unchanged}",
                file=sys.stderr,
            )
        elif status == PENDING:
            print(f"deliver_blind_frames: PENDING: {uid}: {entry['pending_reason']}", file=sys.stderr)
        elif status == REFUSED:
            for problem in entry["problems"]:
                print(f"deliver_blind_frames: REFUSED: {problem}", file=sys.stderr)
    counts = {k: len(manifest[k]) for k in ("delivered", "ready", "pending", "refused", "not_selected")}
    shown = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in counts.items() if n or k == "delivered")
    print(f"deliver_blind_frames: {len(manifest['units'])} units: {shown}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    doc = __doc__ or ""
    parser = argparse.ArgumentParser(
        description=doc.splitlines()[0],
        epilog=doc[doc.index("Exit codes:") :].strip(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--request", type=Path, default=BLIND_REQUEST, help="Lane D's video_request.json")
    parser.add_argument(
        "--request-sha256", required=True, metavar="HEX64", help="the request's sha256 (all 64 digits); the run refuses on a mismatch"
    )
    parser.add_argument(
        "--data-root", type=Path, default=None, metavar="DIR",
        help="holds stage31/records and site/records (default: this clone's data/)",
    )  # fmt: skip
    parser.add_argument(
        "--units", nargs="+", action="extend", default=None, metavar="UNIT_ID",
        help="only these units of the request (names, space or comma separated; default: all). The others are "
        "not looked at; delivery.json keeps their last entry",
    )  # fmt: skip
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="check everything and print the plan as JSON; write nothing"
    )
    mode.add_argument(
        "--list-units", action="store_true",
        help="no cells needed: print each unit's record index (replay_v3 --execution), seed, cell directory and "
        "destination as JSON; write nothing",
    )  # fmt: skip
    args = parser.parse_args(argv)
    try:
        if args.list_units:
            listed = list_units(args.request, args.request_sha256, data_root=args.data_root, units=args.units)
            print(json.dumps(listed, indent=2, sort_keys=True))
            return EXIT_DELIVERED
        code, manifest = deliver(
            args.request, args.request_sha256, data_root=args.data_root, dry_run=args.dry_run, units=args.units
        )
    except DeliveryRefused as exc:
        for problem in exc.problems:
            print(f"deliver_blind_frames: refused: {problem}", file=sys.stderr)
        return EXIT_REFUSED
    except Refused as exc:
        print(f"deliver_blind_frames: refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    _say(manifest)
    if args.dry_run:
        print(json.dumps(manifest, indent=2, sort_keys=True))
        print("deliver_blind_frames: dry run: nothing was written", file=sys.stderr)
    else:
        for problem in manifest["problems"]:
            print(f"deliver_blind_frames: INCOMPLETE: {problem}", file=sys.stderr)
        print(f"deliver_blind_frames: manifest {source_root() / MANIFEST_NAME}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
