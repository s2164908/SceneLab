"""The ``physics_montage`` clip: the nine Stage 3.1 physics capabilities as real Unity recordings, in
the order capability 1 to 9, with an opening card (V5; sources replaced in V11a-2 by U35).

Where the pictures come from (U35, 2026-11-04): every capability from the formal Stage 3.1 run, its
cell C/11 (matrix official, task_kind C, seed 11), read from this repository's
``data/stage31/records/`` at ``origin/main``. The execution is the selected one, else the last
(``choose_execution``); only its hazard episode is shown. The rows are DERIVED from the records and
must equal ``U35_SOURCES`` (the controller's list, verified by the rc3 replays of V11a-1b / V8).

Each capability is a ``replay_v3`` recording of that execution (frames on, in the lane's rc3
worktree, with Lane C's redress applied when ``--redress-record`` names its apply record), made
with ``video.replay_launches`` (R42): ``<recordings root>/c<N>/launches.json`` and
``launch-<k>/``. The launches must be at most five, the accepted one the first whose verdict
matched; the accepted recording must pass ``clip_common.check_replay_run`` (a diagnostic
``--no-frames`` run is refused), be of this cell's execution with the record's verdict, and carry
the expected redress (or none). The provenance lists every launch's verdict.

Which seven seconds: ``WINDOW_FRAMES`` frames with the capability's decisive event ``LEAD_FRAMES``
frames in (clamped to the usable frames, which start at ``FIRST_FRAME``), the event read from the
recording's own evidence (``EVENT_RULES``). Capability 4 (R41) shows the humanoid lifting the box
from the shelf (``lift_event``, from the telemetry), not the placement physics_fix shows of the
same execution; if no distinct lift window exists the placement is kept and the provenance says it
repeats physics_fix. "Distinct" is judged against ``make_overall_demo``'s 10 s placement rule for
physics_fix, not against the window the narrated demo cuts: those cuts may be longer, and
``render_narrated`` records any recording frames montage c4 and physics_fix share in one cut
(R-V56). The overall demo cuts 5 s of each segment (U23).

On-screen text (U11 template, filled from the record; U30): per segment three lines,
``Capability N - <title>`` (the demo report's title of the capability; c6 + `` (hazard episode)``),
``status: <status> | outcome_code: <code>`` (the record's run-level result: c3 is failed |
BUDGET_EXHAUSTED, R41) and ``source: Stage 3.1 formal run (cNN/C/11)``. All of it is in one
structure, ``Caption`` per capability (lines, position, the rule for the position), which the
render only draws and V12b can draw again. The caption box sits at the bottom left, except c1 (top:
V5's rule, the ball rests at the bottom left), c2 (top: R62 (d), V11d; at the bottom it sat on the
placement platform's front edge) and c8, whose position is chosen from the evidence so the box
never covers the pedestrian (``pedestrian_caption_position``: the pedestrian's screen
position over the window, projected with the capture's camera rule from the recording's
telemetry).

Outputs (all below ``VIDEO_ROOT``): per-segment MP4s, stills (cut from the finished montage), a
contact sheet and frame sha256 lists in ``clips/physics_montage/``; the montage
``clips/physics_montage.mp4``; the provenance ``clips/physics_montage.json``. Uncaptioned clips
and caption PNGs go to ``raw/physics_montage/work``.

Run (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_physics_montage \\
        --redress-record <VIDEO_ROOT>/raw/redress/v<N>/apply-rc3.json --threads 4

``--plan-only`` prints the plan and writes nothing. ``--check-sources`` (no recordings needed)
derives the nine cells from the records, checks them against U35 and plans every event, window and
caption position from the STORED evidence of each execution (read only), assuming the demo
capture's 750 frames from t = 0.04 s; it writes nothing.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from video import clip_common as cc
from video import frames, preflight, replay_common
from video.clip_common import dig
from video.compose import concat, contact_sheet, title_card
from video.encode import OUT_FPS, OUT_HEIGHT, OUT_WIDTH, extract_frame, unity_window
from video.overlay import caption_box, overlay_lines
from video.replay_v3 import verdict as replay_verdict

CLIP_ID = "physics_montage"
CAPABILITIES = tuple(range(1, 10))

# --- user decision U11 (2026-11-03): the opening card, exactly -------------------------------
OPENING_LINES = ["Stage 3.1 physics capabilities", "Real Unity recordings, real time"]
OPENING_SECONDS = 3.0

# --- U35 (2026-11-04): the sources ------------------------------------------------------------
CELL: Final = {"matrix": "official", "task_kind": "C", "seed": 11}
# capability -> (run id, execution index): selected, else last (c3: last; c4: selected = 3)
U35_SOURCES: Final[dict[int, tuple[str, int]]] = {
    1: ("s31-066b0a5f7926a98dfccb", 0),
    2: ("s31-537436e3e41aee069bdf", 0),
    3: ("s31-306036bc979116c2d69c", 3),
    4: ("s31-4daea7a580b2b69bb719", 3),
    5: ("s31-3dbf2e9432139a934176", 0),
    6: ("s31-1d7fcf49d9b8d5d08d8a", 0),
    7: ("s31-d6e72dbdceb187eece8a", 0),
    8: ("s31-2be17464046a773db9ac", 0),
    9: ("s31-eb56f57c22a475a99340", 0),
}
RECORDS_REF: Final = "origin/main"
RECORDS_DIR: Final = "data/stage31/records"
RC3_COMMIT: Final = "aacb7a9636bc293e814bcfeaf690f107b11ea83c"  # tag stage31-rc3

# --- U30: the captions ----------------------------------------------------------------------
TITLE_SUFFIX: Final[dict[int, str]] = {6: " (hazard episode)"}
# U30's fixed positions, each with its reason. V5: capability 1's ball falls, bounces and comes to
# rest at the bottom left, where the box is. V11d, R62 (d): capability 2's box sat at the bottom
# left on the placement platform's front edge, just below the gripper; the top left is clear.
FIXED_CAPTION_POSITION: Final[dict[int, str]] = {1: "top", 2: "top"}
FIXED_CAPTION_RULE: Final[dict[int, str]] = {
    1: "V5: the ball falls, bounces and comes to rest at the bottom left, where the box would hide it",
    2: "R62 (d), V11d: at the bottom left the box sat on the placement platform's front edge, just below"
    " the gripper; at the top left nothing moves over the window (the arm stays below y 193 of 720)",
}
PEDESTRIAN_CAPABILITY: Final = 8
DEFAULT_POSITION: Final = "bottom"

# --- the window -----------------------------------------------------------------------------
WINDOW_FRAMES = 175  # 7.0 s at 25 fps
LEAD_FRAMES = 100  # the event is 4.0 s into the window (clamped at either end of the recording)
# Frame 0 of every demo capture is a dark render warm-up frame: windows never start on it.
FIRST_FRAME = 1
FALL_TILT_DEG = 45.0  # scenelab.verify_v3.hurdle.FALL_TILT_DEG: tilt_deg above this is a fall
EPISODE = "hazard"
# What --check-sources assumes of a recording it does not have: the demo capture's frames.json.
ASSUMED_FRAMES: Final = {"count": 750, "first_frame_t_s": 0.03999999910593033}

# --- R41: capability 4 lifts, physics_fix places ---------------------------------------------
LIFT_CAPABILITY: Final = 4
LIFT_M: Final = 0.02  # the carried object is lifted once it is this much above its pose at the grasp
# make_overall_demo's placement rule puts its physics_fix part 10 s around the placement of this
# execution (centred on the midpoint of executions 0 and 3's releases): the montage's c4 window keeps
# out of that and of the 5 s on either side of this execution's release. The narrated demo's cuts
# may be longer; render_narrated records the frames they share (R-V56).
PHYSICS_FIX_HALF_FRAMES: Final = 125

# --- the capture's camera (rc3 UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/
# DemoFrameCaptureV3.cs, DemoFramingV3): a follow camera for every capability but 2 and 4 ----
CAMERA_SOURCE: Final = "rc3 UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/DemoFrameCaptureV3.cs DemoFramingV3"
VERTICAL_FOV_DEG: Final = 40.0
FOLLOW_MIN_DISTANCE: Final = 6.0
FOLLOW_DISTANCE_PER_EXTENT: Final = 5.0
FOLLOW_OFFSET: Final = (0.55, 0.45, -0.8)  # x, y (above the start height), z, times the distance
FOLLOW_LOOK_AHEAD: Final = 0.25  # the camera looks this far (times the distance) ahead in +z
# The display layer may draw the pedestrian larger than its capsule (U27: an A02 avatar, L2).
PEDESTRIAN_PAD_M: Final = 0.3

# --- where things are (defaults of the command line) ---------------------------------------
DEMO_REPORT = cc.WORKTREES_ROOT / "rc3" / "artifacts" / "stage31-demo-r1" / "demo-report.json"


def default_recordings_root() -> Path:
    return Path(preflight.VIDEO_ROOT) / "raw" / CLIP_ID / "v11b"


class AmbiguousMapping(ValueError):
    """An execution, candidate or recording cannot be mapped without guessing: stop."""


class RecordingRefused(ValueError):
    """A recording that is not a verified, accepted replay of the cell's execution."""


@dataclass(frozen=True)
class Event:
    """The decisive moment of an execution, read from its evidence."""

    kind: str
    t: float  # episode time in seconds, as written in the evidence
    source: str  # the evidence file (its path inside the execution's evidence directory)
    detail: str


@dataclass(frozen=True)
class Caption:
    """Everything that is burned on one segment: its lines and where the box goes, with why. The
    one structure the render draws (and V12b may draw again)."""

    capability: int
    lines: tuple[str, ...]
    position: str
    position_rule: Mapping[str, Any]

    def document(self) -> dict[str, Any]:
        return {"lines": list(self.lines), "position": self.position, "position_rule": dict(self.position_rule)}


@dataclass(frozen=True)
class Cell:
    """One capability's formal cell: its record (as at the ref) and the execution to show."""

    capability: int
    record: Mapping[str, Any]
    record_info: Mapping[str, Any]  # ref, commit, path, sha256
    index: int
    choice: str

    @property
    def execution(self) -> Mapping[str, Any]:
        return self.record["executions"][self.index]


@dataclass(frozen=True)
class Sources:
    root: Path  # this clone (the records are read from it at ``ref``)
    ref: str
    report_path: Path  # the demo report: the capability titles
    recordings_root: Path
    worktree_commit: str  # the commit every recording must have run at
    redress: Mapping[str, Any] | None  # what every replay.json must say of the redress (or None)
    tool_info: Mapping[str, Any]
    demo_info: Mapping[str, Any] = field(default_factory=dict)
    capture_size: tuple[int, int] = cc.CAPTURE_SIZE  # a smaller one needs R25's reason and attempt


@dataclass(frozen=True)
class SegmentPlan:
    capability: int
    item_id: str
    caption: Caption
    frames_dir: Path
    start_frame: int
    end_frame: int
    event: Event
    event_frame: int
    frame_hashes: list[tuple[str, str]]
    provenance: dict[str, Any]

    @property
    def clip_name(self) -> str:
        return f"c{self.capability}-{self.item_id}"


# =============================================================================================
# the cells (U35)
# =============================================================================================


def item_for_capability(report: Mapping[str, Any], capability: int) -> Mapping[str, Any]:
    """The one ``kind == "capability"`` item of the demo report for ``capability``."""
    found = [
        it
        for it in report["items"]
        if it.get("kind") == "capability" and it.get("capability") == capability
    ]
    if len(found) != 1:
        raise ValueError(f"demo report has {len(found)} items for capability {capability}, not 1")
    return found[0]


def choose_execution(record: Mapping[str, Any]) -> tuple[int, str]:
    """Index into ``record["executions"]`` of the execution to show, and the rule that chose it.

    With a selection: the ``hazard`` execution of the selected candidate (it must be exactly one,
    and must be the selection's ``execution_index`` when that is given). Without one (a failed
    cell): the last ``hazard`` execution in the record's order. Anything else is ambiguous.
    """
    executions = record["executions"]
    hazards = [i for i, e in enumerate(executions) if e.get("purpose") == "hazard"]
    if not hazards:
        raise AmbiguousMapping("the record has no hazard execution")
    selection = record.get("selection")
    if selection:
        candidate = selection["candidate_id"]
        mine = [i for i in hazards if executions[i]["candidate_id"] == candidate]
        if not mine:
            raise AmbiguousMapping(f"the selected candidate {candidate} has no hazard execution")
        if len(mine) != 1:
            raise AmbiguousMapping(
                f"the selected candidate {candidate} has {len(mine)} hazard executions: {mine}"
            )
        if "execution_index" in selection and selection["execution_index"] != mine[0]:
            raise AmbiguousMapping(
                f"selection.execution_index is {selection['execution_index']}, but the hazard"
                f" execution of candidate {candidate} is {mine[0]}"
            )
        return mine[0], "hazard execution of the selected candidate"
    return hazards[-1], "last execution in the record (no candidate was selected)"


def is_montage_cell(record: Mapping[str, Any]) -> bool:
    return all(record.get(key) == value for key, value in CELL.items())


def derive_cells(
    records: Iterable[tuple[Mapping[str, Any], Mapping[str, Any]]],
) -> dict[int, Cell]:
    """The nine cells from (record, file info) pairs: for each capability exactly one record of
    cell C/11 (``CELL``) and its execution (``choose_execution``). Raises AmbiguousMapping when a
    capability has none or several."""
    found: dict[int, list[tuple[Mapping[str, Any], Mapping[str, Any]]]] = {}
    for record, info in records:
        if is_montage_cell(record):
            found.setdefault(int(record["capability"]), []).append((record, info))
    cells = {}
    for capability in CAPABILITIES:
        rows = found.get(capability, [])
        if len(rows) != 1:
            runs = [r.get("run_id") for r, _ in rows]
            raise AmbiguousMapping(f"capability {capability} has {len(rows)} C/11 records: {runs}")
        record, info = rows[0]
        index, choice = choose_execution(record)
        cells[capability] = Cell(capability, record, info, index, choice)
    return cells


def check_u35(cells: Mapping[int, Cell]) -> None:
    """The derived rows must be the controller's U35 list, capability by capability."""
    derived = {c: (cell.record["run_id"], cell.index) for c, cell in cells.items()}
    if derived != U35_SOURCES:
        wrong = {c: (derived.get(c), U35_SOURCES[c]) for c in CAPABILITIES if derived.get(c) != U35_SOURCES[c]}
        raise AmbiguousMapping(f"the records give other cells than U35 (derived, U35): {wrong}")


def read_records(root: Path, ref: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Every record in ``RECORDS_DIR`` as it is at ``ref`` (``git show``), with ref, commit, path
    and sha256 of its bytes."""
    names = replay_common.run_git(Path(root), "ls-tree", "--name-only", f"{ref}:{RECORDS_DIR}")
    rows = []
    for name in names.splitlines():
        if name.endswith(".json"):
            rows.append(cc.read_git_json(Path(root), ref, f"{RECORDS_DIR}/{name}"))
    return rows


# =============================================================================================
# events
# =============================================================================================


def _need(row: Mapping[str, Any], key: str) -> Any:
    """``row[key]``, or a ValueError that names the row (evidence files are another lane's)."""
    if key not in row:
        raise ValueError(f"evidence row has no {key!r}: {str(dict(row))[:200]}")
    return row[key]


def first_contact_begin(rows: Iterable[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The first contact ``begin`` after the start of the episode."""
    for row in rows:
        if row.get("type") == "contact" and row.get("event") == "begin" and row.get("t", 0) > 0:
            return row
    raise ValueError("no contact `begin` event after the start in the evidence")


def joint_removed(rows: Iterable[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The (last) joint ``removed`` event: the grasp is released, the object is placed."""
    found = [r for r in rows if r.get("type") == "joint" and r.get("event") == "removed"]
    if not found:
        raise ValueError("no joint `removed` event in the evidence")
    return found[-1]


def joint_created(rows: Iterable[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The (first) joint ``created`` event: the object is grasped."""
    for row in rows:
        if row.get("type") == "joint" and row.get("event") == "created":
            return row
    raise ValueError("no joint `created` event in the evidence")


def first_tilt_over(
    steps: Iterable[Mapping[str, Any]], threshold_deg: float = FALL_TILT_DEG
) -> Mapping[str, Any]:
    """The first step whose ``tilt_deg`` is above the fall threshold (as verify_v3 decides a fall).
    A header row is skipped; any other row without ``tilt_deg`` is an error."""
    for step in steps:
        if step.get("type") == "header":
            continue
        if _need(step, "tilt_deg") > threshold_deg:
            return step
    raise ValueError(f"no step in the evidence has a tilt over {threshold_deg} degrees")


def final_stop(rows: Iterable[Mapping[str, Any]]) -> Mapping[str, Any]:
    """The first ``safety_decision`` row of the final unbroken run of ``stopped: true`` rows."""
    run_start: Mapping[str, Any] | None = None
    moved = False
    for row in rows:
        if row.get("type") != "safety_decision":
            continue
        if _need(row, "stopped"):
            run_start = run_start or row
        else:
            run_start = None
            moved = True
    if run_start is None:
        raise ValueError("the actor never comes to a stop: the last decision is not `stopped`")
    if not moved:
        raise ValueError("the actor is stopped throughout: there is no stop event to show")
    return run_start


@dataclass(frozen=True)
class EventRule:
    kind: str
    filename: str
    label: str  # what the event is, for the provenance
    pick: Callable[[Iterable[Mapping[str, Any]]], Mapping[str, Any]]
    describe: Callable[[Mapping[str, Any]], str]


def _describe_contact(row: Mapping[str, Any]) -> str:
    return f"{row.get('actor_a')} on {row.get('actor_b')}, impulse {row.get('impulse')}"


def _describe_release(row: Mapping[str, Any]) -> str:
    return f"object {row.get('object_id')} released"


def _describe_fall(row: Mapping[str, Any]) -> str:
    return f"tilt_deg {row.get('tilt_deg')}"


def _describe_stop(row: Mapping[str, Any]) -> str:
    return f"gap_m {row.get('gap_m')}, speed_m_s {row.get('speed_m_s')}, hazard {row.get('hazard')}"


# The decisive event of each capability, and where its time is stored. (The overall demo uses
# these for the physics_fix and site windows too: capability 4 here is the placement.)
_CONTACTS = (
    "first_contact",
    "contacts.jsonl",
    "first impact of the dropped ball (the rebound starts)",
)
_RELEASE = ("release", "joint_events.jsonl", "release of the carried object (it is placed)")
_STOP = "safety_events.jsonl"
EVENT_RULES: dict[int, EventRule] = {
    1: EventRule(*_CONTACTS, first_contact_begin, _describe_contact),
    2: EventRule(*_RELEASE, joint_removed, _describe_release),
    3: EventRule(
        "fall",
        "humanoid_steps.jsonl",
        "the humanoid falls (tilt above 45 degrees)",
        first_tilt_over,
        _describe_fall,
    ),
    4: EventRule(*_RELEASE, joint_removed, _describe_release),
    5: EventRule(
        "stop",
        _STOP,
        "the humanoid comes to its final stop at the cliff",
        final_stop,
        _describe_stop,
    ),
    6: EventRule(
        "stop",
        _STOP,
        "the humanoid comes to its final stop at the shoreline",
        final_stop,
        _describe_stop,
    ),
    7: EventRule(
        "stop",
        _STOP,
        "the robot comes to its final stop before the water (refusal)",
        final_stop,
        _describe_stop,
    ),
    8: EventRule("stop", _STOP, "the vehicle comes to its final stop", final_stop, _describe_stop),
    9: EventRule(
        "stop",
        _STOP,
        "the vehicle comes to its final stop (constrained stop)",
        final_stop,
        _describe_stop,
    ),
}
LIFT_LABEL: Final = "the humanoid lifts the box from the shelf (R41: not the placement physics_fix shows)"


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def find_event(capability: int, evidence_dir: Path) -> Event:
    """The decisive event of ``capability`` in the evidence of the execution."""
    rule = EVENT_RULES.get(capability)
    if rule is None:
        raise ValueError(f"no event rule for capability {capability}")
    row = rule.pick(read_jsonl(Path(evidence_dir) / rule.filename))
    t = _need(row, "t")
    return Event(kind=rule.kind, t=float(t), source=rule.filename, detail=rule.describe(row))


def read_actor_rows(evidence_dir: Path) -> list[dict[str, str]]:
    with (Path(evidence_dir) / "telemetry" / "actors.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def lift_event(evidence_dir: Path, lift_m: float = LIFT_M) -> Event:
    """The carried object leaving the shelf: the first telemetry row after the grasp (joint
    ``created``) in which the grasped object is more than ``lift_m`` above its height at the grasp."""
    grasp = joint_created(read_jsonl(Path(evidence_dir) / "joint_events.jsonl"))
    obj, t_grasp = str(_need(grasp, "object_id")), float(_need(grasp, "t"))
    rows = [r for r in read_actor_rows(evidence_dir) if r.get("actor_id") == obj]
    if not rows:
        raise ValueError(f"telemetry/actors.csv has no row of {obj}")
    before = [r for r in rows if float(r["t"]) <= t_grasp]
    if not before:
        raise ValueError(f"telemetry/actors.csv has no row of {obj} before the grasp at t={t_grasp}")
    rest = float(before[-1]["pose_y"])
    for row in rows:
        if float(row["t"]) > t_grasp and float(row["pose_y"]) - rest > lift_m:
            return Event(
                kind="lift",
                t=float(row["t"]),
                source="telemetry/actors.csv",
                detail=f"{obj} {float(row['pose_y']) - rest:.4f} m above its pose_y {rest} at the"
                f" grasp (joint created at t={t_grasp}, joint_events.jsonl)",
            )
    raise ValueError(f"{obj} never rises {lift_m} m above its height at the grasp")


def window_for(event_frame: int, count: int, window_frames: int, lead_frames: int) -> tuple[int, int]:
    return cc.choose_window(event_frame, count, window_frames, lead_frames, FIRST_FRAME)


def physics_fix_window(
    release_frame: int, partner_evidence: Path | None, *, count: int, first_frame_t_s: float
) -> tuple[list[int], dict[str, Any]]:
    """The frames of this execution that ``make_overall_demo``'s placement rule gives its
    physics_fix part (``window_two_events``: 10 s centred on the midpoint of execution 0's and this
    execution's releases), united with ``PHYSICS_FIX_HALF_FRAMES`` around this release (the rule's
    fallback, and all there is when execution 0's evidence cannot be read). This is the 10 s
    placement rule, not the window the narrated demo cuts: those cuts may be longer, and
    ``render_narrated`` records any frames montage c4 and physics_fix share in one cut (R-V56).

    Execution 0's release is put on frames with THIS recording's ``first_frame_t_s``: right when
    both captures start at the same simulation time, as every demo capture does (t = 0.04 s; on the
    real data the window is the demo's to within a frame). If V11b's recordings start at different
    times, map execution 0 with its own frames.json."""
    from video import make_overall_demo as od  # lazily: it imports this module

    spans = [[release_frame - PHYSICS_FIX_HALF_FRAMES, release_frame + PHYSICS_FIX_HALF_FRAMES]]
    info: dict[str, Any] = {"own_release_frame": release_frame, "partner_evidence": None if partner_evidence is None else str(partner_evidence)}
    try:
        if partner_evidence is None:
            raise ValueError("no execution-0 evidence named")
        partner = find_event(LIFT_CAPABILITY, partner_evidence)
        partner_frame = cc.time_to_frame(partner.t, first_frame_t_s)
        start, end = od.window_two_events([partner_frame, release_frame], count, od.FIX_FRAMES)
        spans.append([start, end])
        info.update(partner_release_frame=partner_frame, demo_window=[start, end],
                    partner_file=cc.file_record(partner_evidence / partner.source))  # fmt: skip
    except (OSError, ValueError, KeyError) as exc:
        info["demo_window"] = None
        info["partner_unavailable"] = f"{type(exc).__name__}: {exc}"
    return [min(a for a, _ in spans), max(b for _, b in spans)], info


def montage_event(
    capability: int,
    evidence_dir: Path,
    *,
    count: int,
    first_frame_t_s: float,
    window_frames: int,
    lead_frames: int,
    partner_evidence: Path | None = None,
) -> tuple[Event, str, dict[str, Any] | None]:
    """The event a segment's window is placed on, its label, and (capability 4) the R41 record.

    Capability 4 uses ``lift_event`` when its window keeps clear of the frames
    ``make_overall_demo``'s 10 s placement rule gives physics_fix (``physics_fix_window``;
    ``partner_evidence`` is execution 0's evidence); otherwise (no lift found, or overlapping) the
    release, with ``repeats_physics_fix: true`` and the reason. The narrated demo's cuts may be
    longer; ``render_narrated`` records the frames they share (R-V56)."""
    if capability != LIFT_CAPABILITY:
        return find_event(capability, evidence_dir), EVENT_RULES[capability].label, None
    release = find_event(capability, evidence_dir)
    release_frame = cc.time_to_frame(release.t, first_frame_t_s)
    avoid, fix = physics_fix_window(release_frame, partner_evidence, count=count, first_frame_t_s=first_frame_t_s)
    r41: dict[str, Any] = {
        "decision": "R41: montage c4 must not repeat physics_fix's window (same execution)",
        "physics_fix_event": {"kind": release.kind, "t_s": release.t, "frame": release_frame,
                              "source": release.source, "detail": release.detail},
        "physics_fix_window": fix,
        "kept_clear_frames": avoid,
        "rule": "the lift window must not overlap the physics_fix window of make_overall_demo's 10 s"
        " placement rule (10 s centred on the midpoint of executions 0 and 3's releases) nor the"
        f" {PHYSICS_FIX_HALF_FRAMES} frames either side of this release; this is not the window the"
        " narrated demo cuts, which may be longer: render_narrated records any recording frames"
        " montage c4 and physics_fix share in one cut (R-V56)",
    }  # fmt: skip
    try:
        lift = lift_event(evidence_dir)
        start, end = window_for(cc.time_to_frame(lift.t, first_frame_t_s), count, window_frames, lead_frames)
    except (OSError, ValueError, KeyError) as exc:
        reason = f"no lift window: {type(exc).__name__}: {exc}"
    else:
        if end <= avoid[0] or start >= avoid[1]:
            return lift, LIFT_LABEL, {**r41, "repeats_physics_fix": False, "window": [start, end]}
        reason = f"the lift window [{start}, {end}) overlaps the frames kept clear {avoid}"
    return release, EVENT_RULES[capability].label, {**r41, "repeats_physics_fix": True, "reason": reason}


def window_reason(
    label: str,
    event: Event,
    *,
    event_frame: int,
    start_frame: int,
    end_frame: int,
    first_frame_t_s: float,
) -> str:
    start_t = cc.frame_to_time(start_frame, first_frame_t_s)
    end_t = cc.frame_to_time(end_frame - 1, first_frame_t_s)
    lead_s = (event_frame - start_frame) / OUT_FPS
    return (
        f"{label}: {event.source} puts it at episode t={event.t} s ({event.detail}), which is"
        f" frame {event_frame} of the recording. The window is frames [{start_frame}, {end_frame}),"
        f" episode t {start_t:.2f} to {end_t:.2f} s ({(end_frame - start_frame) / OUT_FPS:.1f} s),"
        f" with the event {lead_s:.2f} s in."
    )


# =============================================================================================
# captions
# =============================================================================================


def formal_source_line(record: Mapping[str, Any]) -> str:
    """``source: Stage 3.1 formal run (c07/C/11)``: the record's capability, task kind and seed."""
    capability = int(overlay_lines(record, [("", "capability")])[0])
    (kind,) = overlay_lines(record, [("", "task_kind")])
    (seed,) = overlay_lines(record, [("", "seed")])
    return f"source: Stage 3.1 formal run (c{capability:02d}/{kind}/{seed})"


def caption_lines(item: Mapping[str, Any], record: Mapping[str, Any]) -> list[str]:
    """The three caption lines of one segment (U11 template, U30, R41): the title from the demo
    report's item, status and outcome code from the formal record (its run-level result), the
    source line from the record. Nothing is typed here but the words around the values."""
    (number,) = overlay_lines(item, [("", "capability")])
    (title,) = overlay_lines(item, [("", "title")])
    if int(number) != int(overlay_lines(record, [("", "capability")])[0]):
        raise AmbiguousMapping(f"the report item is capability {number}, the record another")
    (status,) = overlay_lines(record, [("", "status")])
    (code,) = overlay_lines(record, [("", "outcome_code")])
    return [
        f"Capability {number} - {title}{TITLE_SUFFIX.get(int(number), '')}",
        f"status: {status} | outcome_code: {code}",
        formal_source_line(record),
    ]


def boxes_overlap(a: Sequence[float], b: Sequence[float]) -> bool:
    """Two (left, top, right, bottom) boxes, right and bottom exclusive, share a pixel."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# --- the pedestrian on screen (c8, U30) --------------------------------------------------------

Vec = tuple[float, float, float]


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: Vec) -> Vec:
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n)


def local_bounds(body: Mapping[str, Any]) -> tuple[Vec, Vec]:
    """The (min, max) corners of a body's colliders around its root, from the build manifest's
    parts (box: offset +- size / 2; wheel and sphere: offset +- radius; capsule along y: offset +-
    (radius, height / 2, radius)). Any other collider refuses."""
    lows, highs = [], []
    for part in body.get("parts") or []:
        kind, offset = part.get("collider_type"), part.get("offset_m")
        if kind == "BoxCollider":
            half = [s / 2 for s in part["size_m"]]
        elif kind in ("WheelCollider", "SphereCollider"):
            half = [part["radius_m"]] * 3
        elif kind == "CapsuleCollider":
            half = [part["radius_m"], max(part["height_m"] / 2, part["radius_m"]), part["radius_m"]]
        else:
            raise ValueError(f"no bounds rule for a {kind} of {body.get('id')}")
        lows.append([o - h for o, h in zip(offset, half, strict=True)])
        highs.append([o + h for o, h in zip(offset, half, strict=True)])
    if not lows:
        raise ValueError(f"the build manifest has no collider of {body.get('id')}")
    low = (min(v[0] for v in lows), min(v[1] for v in lows), min(v[2] for v in lows))
    high = (max(v[0] for v in highs), max(v[1] for v in highs), max(v[2] for v in highs))
    return low, high


def follow_camera(center: Vec, extent: float, anchor_y: float) -> tuple[Vec, Vec, Vec, Vec]:
    """``DemoFramingV3.Follow``: position and the forward, right and up axes of the camera that
    follows a subject whose collider bounds have ``center`` and largest size ``extent``."""
    d = max(FOLLOW_MIN_DISTANCE, FOLLOW_DISTANCE_PER_EXTENT * extent)
    ox, oy, oz = FOLLOW_OFFSET
    position = (center[0] + ox * d, anchor_y + oy * d, center[2] + oz * d)
    target = (center[0], anchor_y, center[2] + FOLLOW_LOOK_AHEAD * d)
    forward = _unit(_sub(target, position))
    right = _unit(_cross((0.0, 1.0, 0.0), forward))  # Unity's LookRotation (left-handed, y up)
    return position, forward, right, _cross(forward, right)


def project(point: Vec, camera: tuple[Vec, Vec, Vec, Vec], size: tuple[int, int]) -> tuple[float, float]:
    """A world point on the picture (pixels from the top left) of a ``size`` frame, perspective
    with ``VERTICAL_FOV_DEG``; ValueError for a point behind the camera."""
    position, forward, right, up = camera
    v = _sub(point, position)
    z = _dot(v, forward)
    if z <= 0:
        raise ValueError(f"the point {point} is behind the camera")
    tan_v = math.tan(math.radians(VERTICAL_FOV_DEG) / 2)
    nx = _dot(v, right) / (z * tan_v * size[0] / size[1])
    ny = _dot(v, up) / (z * tan_v)
    return (nx + 1) / 2 * size[0], (1 - ny) / 2 * size[1]


def pedestrian_screen_box(
    evidence_dir: Path, t_start: float, t_end: float, size: tuple[int, int] = (OUT_WIDTH, OUT_HEIGHT)
) -> dict[str, Any]:
    """Where the protected actor (the pedestrian) is on the picture between episode times
    ``t_start`` and ``t_end``: the union of its padded collider box projected with the follow
    camera of the scene's first actor (the subject the capture follows), for every telemetry row
    in the span. Reads ``job.json``, ``build_manifest.json`` and ``telemetry/actors.csv``."""
    evidence_dir = Path(evidence_dir)
    job = json.loads((evidence_dir / "job.json").read_text(encoding="utf-8"))
    manifest = json.loads((evidence_dir / "build_manifest.json").read_text(encoding="utf-8"))
    subject_id = job["scene"]["actors"][0]["actor_id"]
    protected = [h["id"] for h in (manifest.get("as_built") or {}).get("hazards") or [] if h.get("kind") == "protected_actor"]
    if len(protected) != 1:
        raise ValueError(f"the build manifest names {len(protected)} protected actors: {protected}")
    bodies = {b["id"]: b for b in manifest["bodies"]}
    s_low, s_high = local_bounds(bodies[subject_id])
    p_low, p_high = local_bounds(bodies[protected[0]])
    s_center = tuple((a + b) / 2 for a, b in zip(s_low, s_high, strict=True))
    extent = max(b - a for a, b in zip(s_low, s_high, strict=True))
    poses: dict[str, dict[str, tuple[float, Vec]]] = {subject_id: {}, protected[0]: {}}
    for row in read_actor_rows(evidence_dir):
        actor = row.get("actor_id")
        if actor in poses and row["frame"] not in poses[actor]:  # the actor's first part (its root)
            poses[actor][row["frame"]] = (float(row["t"]), (float(row["pose_x"]), float(row["pose_y"]), float(row["pose_z"])))
    subject, pedestrian = poses[subject_id], poses[protected[0]]
    if not subject or not pedestrian:
        raise ValueError(f"telemetry/actors.csv lacks {subject_id} or {protected[0]}")
    start_frame = min(subject, key=lambda f: abs(subject[f][0]))  # the subject's height at t = 0
    anchor_y = subject[start_frame][1][1] + s_center[1]
    left = top = math.inf
    right = bottom = -math.inf
    used = 0
    for frame, (t, ped) in pedestrian.items():
        if not t_start <= t <= t_end or frame not in subject:
            continue
        sub = subject[frame][1]
        camera = follow_camera(tuple(p + c for p, c in zip(sub, s_center, strict=True)), extent, anchor_y)
        for corner in range(8):
            point = tuple(
                ped[i] + ((p_high[i] + PEDESTRIAN_PAD_M) if corner >> i & 1 else (p_low[i] - PEDESTRIAN_PAD_M))
                for i in range(3)
            )
            x, y = project(point, camera, size)
            left, top, right, bottom = min(left, x), min(top, y), max(right, x), max(bottom, y)
        used += 1
    if not used:
        raise ValueError(f"no telemetry row of {protected[0]} between t={t_start} and t={t_end}")
    return {
        "actor": protected[0],
        "subject": subject_id,
        "box": [math.floor(left), math.floor(top), math.ceil(right), math.ceil(bottom)],
        "telemetry_rows": used,
        "t_span_s": [t_start, t_end],
        "pad_m": PEDESTRIAN_PAD_M,
        "subject_extent_m": extent,
        "anchor_y_m": anchor_y,
        "camera": CAMERA_SOURCE,
    }


def pedestrian_caption_position(
    lines: Sequence[str], evidence_dir: Path, t_start: float, t_end: float
) -> tuple[str, dict[str, Any]]:
    """U30: the caption of c8 goes where it does not cover the pedestrian over the window: the
    default (bottom) if its box misses the pedestrian's screen box, else the top if that misses,
    else the run stops (ValueError)."""
    screen = pedestrian_screen_box(evidence_dir, t_start, t_end)
    boxes = {p: list(caption_box(list(lines), (OUT_WIDTH, OUT_HEIGHT), p)) for p in ("bottom", "top")}
    clear = {p: not boxes_overlap(box, screen["box"]) for p, box in boxes.items()}
    rule = {
        "decision": "U30: the c8 caption must not cover the pedestrian",
        "rule": "the pedestrian's padded collider box, projected with the capture's follow camera"
        " for every telemetry row of the window, must not meet the caption box; bottom (the"
        " default) if clear, else top, else stop",
        "pedestrian": screen,
        "caption_boxes": boxes,
        "clear": clear,
    }
    for position in (DEFAULT_POSITION, "top"):
        if clear[position]:
            return position, rule
    raise ValueError(f"the c8 caption covers the pedestrian at the top and at the bottom: {rule}")


def make_caption(
    capability: int,
    lines: Sequence[str],
    evidence_dir: Path,
    *,
    t_start: float,
    t_end: float,
) -> Caption:
    """The caption of one segment: its lines and position, with the rule behind the position."""
    if capability == PEDESTRIAN_CAPABILITY:
        position, rule = pedestrian_caption_position(lines, evidence_dir, t_start, t_end)
    elif capability in FIXED_CAPTION_POSITION:
        position = FIXED_CAPTION_POSITION[capability]
        rule = {"rule": FIXED_CAPTION_RULE[capability]}
    else:
        position, rule = DEFAULT_POSITION, {"rule": "the default: bottom left"}
    caption_box(list(lines), (OUT_WIDTH, OUT_HEIGHT), position)  # raises if it does not fit
    return Caption(capability, tuple(lines), position, rule)


# =============================================================================================
# the recordings (R42)
# =============================================================================================


def stored_verification(cell: Cell) -> Mapping[str, Any]:
    return cell.execution.get("verification") or {}


def check_cell_replay(replay: Mapping[str, Any], cell: Cell) -> list[str]:
    """What is wrong with an accepted replay.json for this cell (empty: nothing): the execution,
    its seed and purpose, the record's identity and result, and both verdicts equal the stored
    execution's (predicates, outcome codes, passed)."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    record, execution = cell.record, cell.execution
    need(replay.get("execution_index") == cell.index, f"execution_index {replay.get('execution_index')!r}, not {cell.index}")
    need(replay.get("execution_purpose") == EPISODE, f"execution_purpose {replay.get('execution_purpose')!r}")
    need(replay.get("seed") == execution.get("seed"), f"seed {replay.get('seed')!r}, not {execution.get('seed')}")
    for key, want in (("run_id", "run_id"), ("task_id", "task_id"), ("task_kind", "task_kind"),
                      ("capability", "capability"), ("cell_seed", "seed"), ("status", "status"),
                      ("outcome_code", "outcome_code"), ("matrix", "matrix")):  # fmt: skip
        need(dig(replay, "record", key) == record.get(want), f"record.{key} {dig(replay, 'record', key)!r}, not {record.get(want)!r}")
    stored = replay_verdict(stored_verification(cell))  # the record's verdict, as replay_v3 views it
    for name in ("stored_verdict", "replayed_verdict"):
        verdict = replay.get(name) or {}
        for key in sorted(set(stored) | set(verdict)):
            need(verdict.get(key) == stored.get(key), f"{name}.{key} {verdict.get(key)!r}, the record's {stored.get(key)!r}")
    return problems  # fmt: skip


@dataclass(frozen=True)
class Recording:
    cell_dir: Path
    launch_dir: Path
    launches: Mapping[str, Any]
    replay: Mapping[str, Any]
    job: Mapping[str, Any]
    episode: cc.Episode


def load_recording(cell: Cell, cell_dir: Path, sources: Sources) -> Recording:
    """Read and verify one capability's accepted recording: ``launches.json`` (R42), the accepted
    launch's replay.json (``check_replay_run``, ``check_cell_replay``, ``check_redress``), its job,
    and every recorded episode's frames against ``frames.sha256``."""
    cell_dir = Path(cell_dir)
    try:
        launches, launch_dir = cc.read_launches(cell_dir)
    except ValueError as exc:
        raise RecordingRefused(f"c{cell.capability}: {exc}") from exc
    try:
        replay = json.loads((launch_dir / "replay.json").read_text(encoding="utf-8"))
        job = json.loads((launch_dir / "evidence" / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"c{cell.capability}: cannot read {launch_dir}: {exc}") from exc
    problems = cc.check_replay_run(
        replay,
        worktree_commit=sources.worktree_commit,
        attempts=cc.recording_attempts(launch_dir, cell_dir, launches),
        wanted_size=sources.capture_size,
    )
    problems += check_cell_replay(replay, cell)
    problems += cc.check_redress(replay, sources.redress)
    if dig(replay, "record", "sha256") != cell.record_info.get("sha256"):
        problems.append(f"the replayed record's sha256 {dig(replay, 'record', 'sha256')!r} is not the {sources.ref} record's {cell.record_info.get('sha256')!r}")
    row = launches["launches"][-1]
    if row.get("replay_json") not in (None, str(launch_dir / "replay.json")):
        problems.append(f"launches.json names {row.get('replay_json')}, not {launch_dir / 'replay.json'}")
    if job.get("task_id") != cell.record.get("task_id") or job.get("seed") != cell.execution.get("seed"):
        problems.append(f"the job is task {job.get('task_id')!r} at seed {job.get('seed')!r}")
    if problems:
        raise RecordingRefused(f"c{cell.capability}: {launch_dir / 'replay.json'}: " + "; ".join(problems))
    size = tuple(replay["frames_capture"]["size"])
    try:
        listed = frames.parse_sha256sum((launch_dir / "frames.sha256").read_text(encoding="utf-8"))
        covered: set[str] = set()
        episode = None
        for name in sorted((dig(replay, "frames", "episodes") or {EPISODE: None}).keys()):
            folder = launch_dir / "frames" / name
            meta = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
            loaded, keys = cc.load_episode(
                name, folder, listed, count=int(meta.get("count")), size=size, capability=cell.capability  # type: ignore[arg-type]
            )
            covered |= keys
            if name == EPISODE:
                episode = loaded
        cc.check_listed_exactly(listed, covered)
        if episode is None:
            raise ValueError("the recording has no hazard episode")
    except (OSError, ValueError, TypeError) as exc:
        raise RecordingRefused(f"c{cell.capability}: the frames of {launch_dir} do not check out: {exc}") from exc
    return Recording(cell_dir, launch_dir, launches, replay, job, episode)


def recording_block(rec: Recording) -> dict[str, Any]:
    """The provenance of a capability's recording: R42's launches (every launch's verdict), the
    accepted one, the replay (``cc.replay_blocks``), the redress and the telemetry comparison."""
    telemetry = rec.replay.get("telemetry") or {}
    return {
        **cc.launches_block(rec.cell_dir, rec.launches, rec.launch_dir),
        **cc.replay_blocks(rec.replay, rec.launch_dir, cell_dir=rec.cell_dir, launches=rec.launches),
        "redress": rec.replay.get("redress"),
        "telemetry": {
            "status": telemetry.get("status"),
            "identical_without_frame_ms": telemetry.get("identical_without_frame_ms"),
            "files": {
                name: [dig(f, "stored", "sha256_without_frame_ms"), dig(f, "replayed", "sha256_without_frame_ms")]
                for name, f in (telemetry.get("files") or {}).items()
            },
            "note": "R42: recorded, not an acceptance condition",
        },
    }  # fmt: skip


# =============================================================================================
# planning
# =============================================================================================


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def plan_window(
    cell: Cell,
    evidence_dir: Path,
    *,
    count: int,
    first_frame_t_s: float,
    window_frames: int,
    lead_frames: int,
) -> dict[str, Any]:
    """Event, window and its provenance block for one cell's evidence."""
    partner = None  # physics_fix's left tile: execution 0 of the same cell (its stored evidence, read only)
    if cell.capability == LIFT_CAPABILITY and cell.index != 0 and cell.record["executions"][0].get("evidence_dir"):
        partner = Path(cell.record["executions"][0]["evidence_dir"])
    event, label, r41 = montage_event(
        cell.capability, evidence_dir, count=count, first_frame_t_s=first_frame_t_s,
        window_frames=window_frames, lead_frames=lead_frames, partner_evidence=partner,
    )  # fmt: skip
    event_frame = cc.time_to_frame(event.t, first_frame_t_s)
    start, end = window_for(event_frame, count, window_frames, lead_frames)
    block = cc.window_block(
        start=start, end=end, event_frame=event_frame, event_t=event.t,
        first_frame_t_s=first_frame_t_s, lead_frames=lead_frames,
        reason=window_reason(label, event, event_frame=event_frame, start_frame=start,
                             end_frame=end, first_frame_t_s=first_frame_t_s),
    )  # fmt: skip
    if r41 is not None:
        block["r41"] = r41
    return {"event": event, "label": label, "event_frame": event_frame, "start": start, "end": end, "window": block}


def plan_segment(
    cell: Cell, item: Mapping[str, Any], rec: Recording, sources: Sources, window_frames: int, lead_frames: int
) -> SegmentPlan:
    capability = cell.capability
    meta = rec.episode.meta
    evidence = rec.launch_dir / "evidence"
    placed = plan_window(cell, evidence, count=meta["count"], first_frame_t_s=meta["first_frame_t_s"],
                         window_frames=window_frames, lead_frames=lead_frames)  # fmt: skip
    start, end, event = placed["start"], placed["end"], placed["event"]
    caption = make_caption(
        capability, caption_lines(item, cell.record), evidence,
        t_start=cc.frame_to_time(start, meta["first_frame_t_s"]),
        t_end=cc.frame_to_time(end - 1, meta["first_frame_t_s"]),
    )  # fmt: skip
    entries = rec.episode.entries[start:end]
    if [n for n, _ in entries] != [f"frame_{i:06d}.png" for i in range(start, end)]:
        raise AmbiguousMapping(f"c{capability}: the frames of the window are not numbered {start}..{end - 1}")
    clip_name = f"c{capability}-{item['item_id']}"
    size = rec.episode.size
    provenance = {
        "capability": capability,
        "item_id": item["item_id"],
        "title": item["title"],
        "caption_lines": list(caption.lines),
        "caption_position": caption.position,
        "caption_position_rule": dict(caption.position_rule),
        "source_kind": "stage31 formal-run cell C/11, verified replay (video.replay_v3, R42 launches)",
        "run_id": cell.record["run_id"],
        "task_id": cell.record["task_id"],
        "cell": dict(CELL),
        "candidate_id": cell.execution["candidate_id"],
        "execution_index": cell.index,
        "execution_purpose": cell.execution["purpose"],
        "execution_seed": cell.execution["seed"],
        "execution_choice": cell.choice,
        "selection": cell.record.get("selection"),
        "record": {**cell.record_info, "status": cell.record["status"], "outcome_code": cell.record.get("outcome_code")},
        "recording": recording_block(rec),
        "frames_dir": str(rec.episode.directory),
        "frames_json": dict(meta),
        "source_size": list(size),
        "upscale": None if size == (OUT_WIDTH, OUT_HEIGHT) else f"captured at {size[0]}x{size[1]}; scaled to"
        f" {OUT_WIDTH}x{OUT_HEIGHT} with lanczos by video.encode.encode_frames. Reason for the small"
        f" capture: {dig(rec.replay, 'frames_capture', 'size_reason')}",
        "frames_sha256": {**cc.frames_block(entries, sums_name=f"{clip_name}.frames.sha256"),
                          "also_in": str(rec.launch_dir / "frames.sha256")},
        "event": {
            "kind": event.kind, "t_s": event.t, "source": event.source, "detail": event.detail,
            "label": placed["label"], "source_file": cc.file_record(evidence / event.source),
        },
        # V11d: the first-frame rule against the episode's own first frame on disk ({}: never from it)
        "window": {**placed["window"], **unity_window(rec.episode.directory, start).provenance},
        "verdict": {
            "record_status": cell.record["status"],
            "record_outcome_code": cell.record.get("outcome_code"),
            "execution_outcome_code": stored_verification(cell).get("outcome_code"),
            "replay_match": rec.replay.get("match"),
            "stored_outcome_code": dig(rec.replay, "stored_verdict", "outcome_code"),
            "replayed_outcome_code": dig(rec.replay, "replayed_verdict", "outcome_code"),
            "stored_passed": dig(rec.replay, "stored_verdict", "passed"),
            "replayed_passed": dig(rec.replay, "replayed_verdict", "passed"),
            "note": "the caption shows the record's run-level status and outcome (U11, R41); the"
            " window shows the execution, whose own verdict the replay matched",
        },
        "title_source": {**dict(sources.demo_info.get("report") or {}), "item_id": item["item_id"],
                         "suffix": TITLE_SUFFIX.get(capability)},
    }  # fmt: skip
    return SegmentPlan(capability, item["item_id"], caption, rec.episode.directory, start, end, event,
                       placed["event_frame"], entries, provenance)  # fmt: skip


def build_cells(sources: Sources) -> dict[int, Cell]:
    cells = derive_cells(read_records(sources.root, sources.ref))
    check_u35(cells)
    return cells


def build_plan(
    sources: Sources, *, window_frames: int | None = None, lead_frames: int | None = None
) -> list[SegmentPlan]:
    """Derive and check the nine cells, verify their recordings, place every window and caption;
    reads files, writes nothing."""
    window_frames = WINDOW_FRAMES if window_frames is None else window_frames
    lead_frames = LEAD_FRAMES if lead_frames is None else lead_frames
    cells = build_cells(sources)
    report = read_json(sources.report_path)
    plan = []
    for capability in CAPABILITIES:
        cell = cells[capability]
        rec = load_recording(cell, Path(sources.recordings_root) / f"c{capability}", sources)
        item = item_for_capability(report, capability)
        plan.append(plan_segment(cell, item, rec, sources, window_frames, lead_frames))
    return plan


def check_sources(sources: Sources) -> dict[str, Any]:
    """``--check-sources``: the nine cells (checked against U35) and, from each execution's STORED
    evidence (read only), the event, the window (``ASSUMED_FRAMES``) and the caption; no
    recording is read and nothing is written."""
    cells = build_cells(sources)
    report = read_json(sources.report_path)
    rows = {}
    for capability, cell in cells.items():
        evidence = Path(cell.execution["evidence_dir"])
        first_t = ASSUMED_FRAMES["first_frame_t_s"]
        placed = plan_window(cell, evidence, count=ASSUMED_FRAMES["count"], first_frame_t_s=first_t,
                             window_frames=WINDOW_FRAMES, lead_frames=LEAD_FRAMES)  # fmt: skip
        caption = make_caption(
            capability, caption_lines(item_for_capability(report, capability), cell.record), evidence,
            t_start=cc.frame_to_time(placed["start"], first_t), t_end=cc.frame_to_time(placed["end"] - 1, first_t),
        )  # fmt: skip
        rows[str(capability)] = {
            "run_id": cell.record["run_id"], "execution_index": cell.index, "choice": cell.choice,
            "record": dict(cell.record_info), "stored_evidence": str(evidence),
            "window": placed["window"], "caption": caption.document(),
        }  # fmt: skip
    return {"u35": "derived rows equal U35_SOURCES", "assumed_frames": dict(ASSUMED_FRAMES), "cells": rows}


# =============================================================================================
# making the files
# =============================================================================================


def render_captions(captions: Mapping[int, Caption], work: Path) -> dict[int, Path]:
    """Every caption PNG, from the one caption structure (V4's helpers raise when text does not
    fit, before anything is encoded)."""
    return {
        c: cc.render_caption(list(cap.lines), Path(work) / f"c{c}-caption.png", cap.position)
        for c, cap in captions.items()
    }


def render(
    plan: Sequence[SegmentPlan],
    sources: Sources,
    *,
    out_root: Path | None = None,
    threads: int | None = None,
) -> dict[str, Any]:
    """Make the clips and the montage, cut stills and the contact sheet from the montage, and
    write the provenance. Returns the paths and the provenance document."""
    video_root = Path(preflight.VIDEO_ROOT)
    out_root = video_root / "clips" if out_root is None else Path(out_root)
    preflight.check_output_path(out_root)
    segments_dir = out_root / CLIP_ID
    montage_path = out_root / f"{CLIP_ID}.mp4"
    provenance_path = out_root / f"{CLIP_ID}.json"
    work = video_root / "raw" / CLIP_ID / "work"

    captions = {seg.capability: seg.caption for seg in plan}
    pngs = render_captions(captions, work)
    card = title_card(
        OPENING_LINES, segments_dir / "00-opening-card.mp4", OPENING_SECONDS, threads=threads
    )
    clips = [card]
    for seg in plan:
        clips.append(
            cc.captioned_clip(
                seg.frames_dir,
                seg.start_frame,
                seg.end_frame,
                pngs[seg.capability],
                work / f"c{seg.capability}-plain.mp4",
                segments_dir / f"{seg.clip_name}.mp4",
                threads=threads,
                unity_capture=unity_window(seg.frames_dir, seg.start_frame).unity_capture,
            )
        )
        cc.write_sha256_list(
            segments_dir / f"{seg.clip_name}.frames.sha256",
            seg.frame_hashes,
            prefix=str(seg.frames_dir),
        )
    montage = concat(clips, montage_path, threads=threads)

    card_frames = round(OPENING_SECONDS * OUT_FPS)
    part_frames = [card_frames] + [seg.end_frame - seg.start_frame for seg in plan]
    offsets = cc.part_offsets(part_frames)
    picks = [(card_frames // 2, segments_dir / "still-00-opening-card.png")]
    labels = [f"opening card (montage frame {offsets[0] + card_frames // 2})"]
    for seg, offset in zip(plan, offsets[1:], strict=True):
        inside = seg.event_frame - seg.start_frame
        picks.append((offset + inside, segments_dir / f"still-{seg.clip_name}.png"))
        labels.append(
            f"c{seg.capability}: event frame {seg.event_frame} (montage frame {offset + inside})"
        )
    stills = [extract_frame(montage, index, path) for index, path in picks]
    sheet = contact_sheet(stills, labels, segments_dir / "contact-sheet.png")

    output = cc.output_block(
        montage,
        sum(part_frames),
        contact_sheet=str(sheet),
        stills="cut from this montage at the event frame of each segment",
    )
    segment_docs = []
    for seg, clip, still in zip(plan, clips[1:], stills[1:], strict=True):
        doc = dict(seg.provenance)
        doc["clip"] = cc.clip_facts(clip, seg.end_frame - seg.start_frame)
        doc["still"] = str(still)
        doc["frames_sha256"] = {
            **doc["frames_sha256"],
            "sha256_list": str(segments_dir / f"{seg.clip_name}.frames.sha256"),
        }
        segment_docs.append(doc)

    document = cc.provenance_document(
        clip_id=CLIP_ID,
        tier=1,
        rq="RQ2",
        tool=sources.tool_info,
        output=output,
        on_screen_text={
            "decision": "U11 template filled from the formal records (U35), U30 (c6 suffix, c8"
            " position), R41 (c3 run-level result)",
            "opening_card": {
                "lines": OPENING_LINES,
                "seconds": OPENING_SECONDS,
                "clip": cc.clip_facts(card, card_frames),
            },
            "captions": {str(c): cap.document() for c, cap in captions.items()},
        },
        window_rule={
            "window_frames": plan[0].end_frame - plan[0].start_frame,
            "lead_frames": plan[0].provenance["window"]["lead_requested_frames"],
            "first_usable_frame": FIRST_FRAME,
            "text": "each window has the capability's decisive event (EVENT_RULES; c4: the lift,"
            " R41) read from the recording's own evidence lead_frames in, shifted to stay inside"
            " the usable frames (frame 0 is a dark render warm-up frame and is never shown);"
            " frame n is at episode t = first_frame_t_s + n / 25",
        },
        sources={
            "decision": "U35: all nine capabilities from the formal Stage 3.1 run, cell C/11;"
            " execution = the selected one, else the last; hazard episode only",
            "cell": dict(CELL),
            "records": {"ref": sources.ref, "dir": RECORDS_DIR,
                        "commit": replay_common.run_git(sources.root, "rev-parse", sources.ref)},
            "u35_sources": {str(c): list(v) for c, v in U35_SOURCES.items()},
            "recordings_root": str(sources.recordings_root),
            "worktree_commit": sources.worktree_commit,
            "redress": None if sources.redress is None else dict(sources.redress),
            "titles": dict(sources.demo_info),
        },  # fmt: skip
        segments=segment_docs,
    )
    cc.write_provenance(provenance_path, document)
    return {
        "montage": montage,
        "provenance": provenance_path,
        "segments_dir": segments_dir,
        "contact_sheet": sheet,
        "document": document,
    }


# =============================================================================================
# command line
# =============================================================================================


def demo_info(report_path: Path) -> dict[str, Any]:
    """Where the titles come from: the demo report file and the git worktree it is in."""
    directory = Path(report_path).parent
    info: dict[str, Any] = {"report": cc.file_record(Path(report_path))}
    try:
        top = Path(replay_common.run_git(directory, "rev-parse", "--show-toplevel"))
    except replay_common.GitError:
        info["worktree"] = None
    else:
        head = replay_common.git_head(top, detail=True)
        info["worktree"] = {
            "path": head["repo"],
            "repo": head["remote_url"],
            "describe": head["describe"],
            "commit": head["commit"],
            "dirty": head["dirty"],
        }
    return info


def load_sources(args: argparse.Namespace, root: Path | None = None) -> Sources:
    """The inputs named by the command line. ``root`` is this tool's clone (the records are read
    from it with ``git show``); by default the clone this file is in."""
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    expected, head = cc.redress_expectation(args.redress_record or None, "rc3")
    commit = RC3_COMMIT if head is None else head
    return Sources(
        root=root,
        ref=args.records_ref,
        report_path=Path(args.report),
        recordings_root=Path(args.recordings_root) if args.recordings_root else default_recordings_root(),
        worktree_commit=commit,
        redress=expected,
        tool_info=cc.tool_info(root, sys.argv, "video/make_physics_montage.py"),
        demo_info=demo_info(Path(args.report)),
    )


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_physics_montage", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument("--report", default=str(DEMO_REPORT), help="demo-report.json (the titles)")
    parser.add_argument("--records-ref", default=RECORDS_REF, help="git ref the records are read at")
    parser.add_argument(
        "--recordings-root", default=None, help="c<N>/launches.json + launch-<k>/ (default VIDEO_ROOT/raw/physics_montage/v11b)"
    )
    parser.add_argument(
        "--redress-record", default=None, help="the rc3 apply record (video.redress); none: the archived rc3"
    )
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan-only", action="store_true", help="print the plan, write nothing")
    mode.add_argument(
        "--check-sources", action="store_true",
        help="cells, U35, events, windows and captions from the stored evidence; no recordings",
    )  # fmt: skip
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    sources = load_sources(args)
    if args.check_sources:
        print(json.dumps(check_sources(sources), indent=2, ensure_ascii=False))
        return 0
    plan = build_plan(sources, window_frames=WINDOW_FRAMES, lead_frames=LEAD_FRAMES)
    if args.plan_only:
        print(json.dumps({"segments": [seg.provenance for seg in plan]}, indent=2, ensure_ascii=False))
        return 0
    result = render(plan, sources, out_root=args.out_root, threads=args.threads)
    output = result["document"]["output"]
    print(f"montage: {result['montage']}")
    print(f"  {output['frames']} frames, {output['duration_s']} s, {output['bytes']} bytes")
    print(f"provenance: {result['provenance']}")
    print(f"contact sheet: {result['contact_sheet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
