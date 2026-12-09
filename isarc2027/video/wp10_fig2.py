"""WP10 lane: the four frames of paper figure 2 (PM R263 + R265, Round 5; plan ``2026-11-12-wp10-frames`` Task 13).

Run from this clone's root in the video venv:

    uv run python -m video.wp10_fig2 plan [--out-dir DIR] [--redress [--redress-layers NAME[,NAME...]] [--reuse-parent]]
    uv run python -m video.wp10_fig2 run [--redress [--redress-layers NAME[,NAME...]] [--reuse-parent]]

The frames are rendered with the WP10 kinematic-playback pipeline (``video.wp10_render``: Rounds 3 and 4), in the
capture worktree of the WP1 parents (``wp10_render.SOURCES`` "parent": wp10-wp1, pin 3765e671, capture-patch base
ad5085f5), archived appearance, no new camera. Every choice is made by a fixed rule; no verdict is read.

``plan`` applies every rule read only, prints the result and writes ``plan.json`` (``RAW_ROOT``, or ``--out-dir``,
below VIDEO_ROOT); nothing is launched. A rule that finds nothing is a stop (``stops``; exit 4), never a fix:

* (a) floor edge: the WP17 run (``RUNS_ROOT/<run>/record.json``) of task ``TASK_A`` with the smallest seed, its
  execution whose purpose is ``hazard`` and whose candidate_id is ``selection.candidate_id``; FOLLOW camera, the
  last capture frame k = 749 (t = 30.00 s).
* (b) haul road: the WP17 run of ``TASK_BC`` by the same rule; TOP camera (the addendum-2 box, ``top_bounds``); PM
  R265.1 (``RULE_B``): the band is [min, max] of the ``car``/``chassis`` pose_x over the capture times t_k, k =
  0..749, widened by ``HALF_CAR_WIDTH_M`` on each side; k_b is the first k whose ``pedestrian``/``pelvis`` pose_x is
  inside it (edges included).
* (c) stop close-up: the same run; FOLLOW camera; PM R265.2 (``RULE_C``): speed = sqrt(vx^2 + vz^2) of car/chassis
  at t_k; k' is the first k with speed >= 1 m/s, k_c the first k after k' with speed < 0.1 m/s (compared exactly, as
  vx^2 + vz^2 against 1 and 0.01, decimals from the CSV text).
* (d) before / after: the candidates are the rows of the WP1 batch-1 manifest with failure_class starting "F",
  contract.rejected false and base_task_id starting "i27-", sorted by operator_id, then mutant_id; PM R265.5
  (``RULE_D``): the first whose scene spec differs from its parent's in a way the top view shows (``visible_changes``:
  a body or actor, by id, added or removed, its pose.position x or z changed, or its footprint changed: a collider's
  size_m x or z, its kind, shape or radius, or a ``scale`` field), the object in the parent's top box (its (x, z) in
  the parent or in the mutant inside the box: a removed object's parent position, an added one's mutant position). The
  box is ``top_bounds`` of the parent's WP10 entry ``wp1-parent-<base>-s11`` (the WP10 request names its evidence) and
  must be the box that deliverable's frames.json top_camera recorded. A parent without that deliverable (frames.json
  missing or unreadable) is a stop. So is one whose frames.json has ``screen_marks`` or ``redress_layers`` (final review 3, I1:
  ``renders-raw`` now holds the round-7 layout, the redress deliverables with the A02 appearance and the rings drawn on every run,
  so its ``top_first.png`` is not the archived appearance any more; the redress mode below takes the box from it and renders the
  parent frame itself). The parent frame is that deliverable's ``top_first.png`` (top k = 0;
  its sha256 as frames.json lists it); the mutant frame is rendered from ``raw-mutants/<id>/s11-l1`` with the TOP
  camera at the parent's box, k = 0. Every candidate, its full spec difference and its in-box test go to fig2.json.

``run`` (the controller's, after review) re-plans, refuses a plan with a stop or capture code off its pin, then
makes three launches, (a), (b)+(c) and (d), each in ``RAW_ROOT/<item>/a<n>/`` (log ``a<n>.log``): ``wp10_lockrun.py``
(one lockrun per launch, with its calendar row) running ``uv run --project <worktree> --frozen python
video/replay_v3.py --wp10 --capture-patch-base <base> --camera top=top_down_fit:<k> --camera follow=follow:<k>
--capture-episodes hazard --camera-bounds top=<box> --playback --water-surfaces --evidence-job <execution dir>
--run-id fig2-<item> --seed <job.json seed> --out ...``. A launch is judged by its artefacts only, as the batch
driver judges one: ``evidence/job.json`` written (else not a launch: a refusal, or lockrun's /tmp-low exit 97, which
stops the run), replay_v3's sealed closing line ``wp10 complete`` for it, and the camera frames report
(``video.frames.camera_frames_report``) without problems; otherwise incomplete, with its neutral reasons
(``wp10_render.infra_reasons``). At most ``MAX_LAUNCHES`` launches per item. The accepted launch's replayed telemetry
must reproduce the archived poses (``wp10_render.pose_check``), or the item is a render defect (no delivery, no new
launch). When all three are accepted the delivery is built in ``RAW_ROOT/delivery.partial/`` (every frame copied
with its sha256 checked) and renamed to ``DELIVER_ROOT``: ``DELIVERY_FILES``. fig2.json and README.md are scanned
for the sealed words (``wp10_render.SEALED_WORDS``); a hit refuses the delivery.

Sealing: from a WP17 record only ``task_id``, ``seed``, ``selection.candidate_id`` and ``executions[].candidate_id /
purpose / evidence_dir`` are read; from the WP1 manifest only ``failure_class``, ``contract.rejected``,
``base_task_id``, ``operator_id`` and ``mutant_id``; from the WP10 request an entry's ``run_id`` and ``evidence_dir``;
otherwise scene specs, telemetry, build_manifest.json, job.json (the seed), and of a launch what the batch driver
reads. Redress mode reads besides: the apply record's ``template_sha256`` (``wp10_render.redress_template_view``), the archived
telemetry's actor and part columns (``wp10_render.entry_kinds``) and, with ``--reuse-parent``, the batch deliverable's frames.json and
replay_check.json. Never opened: safety_events.jsonl, metrics.json, summary.json, playmode-results.xml, playmode.log,
humanoid_audit_summary.json, the WP1 results.json, the WP17 ledger.jsonl, a launch's replay.json.

A failure while the delivery is built (a Defect of an accepted launch's frames, an unreadable file) is not a traceback on
stdout: the log names the type, the traceback goes to ``RAW_ROOT/driver-error-*.txt``, nothing is delivered, and the
accepted launches are kept (the next ``run`` builds the delivery again without a launch). ``plan --out-dir`` must be
``RAW_ROOT`` or below it.

Redress mode (Task 19, PM R297/R304; ``plan|run --redress [--redress-layers L] [--reuse-parent]``): the same four images by the
same rules, drawn with Lane C's A02 appearance, the way the redress batch (``wp10_render run --redress``) draws its 72 runs. Every
launch uses the v4 redress capture worktree (``wp10_render.REDRESS_SOURCES`` "parent": wp10-redress-wp1, its pin, ``base`` = the
redress tip) and adds ``--redress-record R`` (its apply record, ``Source.redress_record``) and ``--redress-layers L`` (default
``REDRESS_LAYERS_DEFAULT``: humanoid, pedestrian, gear_humanoid, gear_pedestrian; checked and put in the canonical order by
``video.frames.check_redress_layers``) to the argv. Raw launches go to ``RAW_ROOT_REDRESS`` (run ids ``fig2-redress-<item>``) and
the delivery to ``DELIVER_ROOT_REDRESS`` (the v1 delivery is never touched). The (d) parent image is no longer the archived-appearance
``top_first.png`` of the WP10 deliverable (its appearance differs): a fourth item ``p`` renders the parent
``wp1-parent-<base>-s11``'s evidence with the same redress settings, the same top box (the one the (d) rule found) and TOP and FOLLOW
at k = 0, one extra launch; or, with ``--reuse-parent``, no launch: the redress batch's own ``top_first.png`` of that run
(``Inputs.redress_deliver``/<run>), when its frames.json is that run's, unringed, with the same layers kept, the redress template of
the apply record and the same top box, lists ``top_first.png`` as top k = 0 with its sha256 and the file has that sha256, and its
replay_check.json pose check is ok (else a stop: render it, without the option). Every launch's capture records ``redress_layers``
in both cameras (``wp10_render.redress_record``: a Defect unless it is the layers asked for and the contract's keys). fig2.json and
README.md add ``redress`` (the layers, the template record of the apply record, the driver's two appearance sentences,
``wp10_render.REDRESS_LIMITATIONS``, the parent frame's origin), per launch ``redress_layers`` (the capture's record),
``redress_kinds`` (what the archived telemetry has) and ``appearance_sentences`` (those kinds whose own layer is kept); the (d) rule
text's parent-frame sentence says how the parent frame was made.

Exit: 0 done; 4 plan: a stop, run: an item without its accepted, pose-checked launch or an error while the delivery is
built; 2 refused; 128 + N signal N.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import signal
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

from video.frames import (
    FRAME_SIZE, REDRESS_LAYER_KEYS, REDRESS_LAYERS_KEY, SCREEN_MARKS_KEY, check_redress_layers, file_sha256, manifest_water_surfaces,
    png_size, redress_layer_unknown_keys, redress_layers_problems,
)  # fmt: skip
from video.replay_common import EXIT_INCOMPLETE, EXIT_REFUSED, Refused, write_json
from video.replay_launches import now
from video.replay_v3 import LOCK_TOKEN, parse_redress_layers
from video.wp10_render import (
    ATTEMPT_DIR, CAPTURE_COUNT, EPISODE, EXIT_TMP_LOW, FOLLOW, REDRESS_LAYERS_DEFAULT, REDRESS_LIMITATIONS, REDRESS_SOURCES,
    REQUEST_PATH, SEALED_WORDS, SOURCES, TOP, UNKNOWN_REASON, Context, Source, Stopped, _device, _driver_lock, _job_seed,
    _launch, _number, _plain, _publish, _set_aside, _write_traceback, box_is_planned, camera_frames_problems, camera_rules,
    capture_time, check_capture_pins, closing_line, copy_verified, entry_kinds, infra_reasons, launch, launched,
    lockrun_command, playback_parts, playback_samples, pose_check, read_request, read_samples, redress_limitation_kinds,
    redress_record, redress_template_view, refusal_line, top_bounds, top_camera, water_overlays,
)  # fmt: skip
from video.wp10_render import DELIVER_ROOT as WP10_DELIVER
from video.wp10_render import REDRESS_DELIVER_ROOT as WP10_REDRESS_DELIVER

__all__ = ["Context", "Refused"]

RUNS_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp17-s58/raw/runs")
WP1_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp1-mutation/batch1")
REQUEST_SHA256: Final = "af25fb8d5c4f0cb9f8766d0be35171cacd76d7369ca9ab49d497baefad3f3d26"  # the WP10 batch's request
RAW_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/raw/fig2")
DELIVER_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/fig2/v1")
CAPTURE: Final = next(source for source in SOURCES if source.name == "parent")  # wp10-wp1, pin 3765e671, base ad5085f5
# Task 19 (redress mode): its own raw and delivery roots (never the v1 ones), the v4 redress capture worktree
RAW_ROOT_REDRESS: Final = Path("/mnt/cold/scenelab-isarc27/video/raw/fig2-redress")
DELIVER_ROOT_REDRESS: Final = Path("/mnt/cold/scenelab-isarc27/video/fig2/v2")
REDRESS_CAPTURE: Final = next(source for source in REDRESS_SOURCES if source.name == "parent")  # wp10-redress-wp1

PLAN_SCHEMA: Final = "video-wp10-fig2-plan/v1"
FIG2_SCHEMA: Final = "video-wp10-fig2/v1"
ATTEMPTS_SCHEMA: Final = "video-wp10-fig2-attempts/v1"
TASK_A: Final = "i27-s5-w4"
TASK_BC: Final = "i27-s8-w4"
K_A: Final = CAPTURE_COUNT - 1  # 749: t = 30.00 s
K_PARENT: Final = 0  # the parent's top_first.png and the mutant's frame
HALF_CAR_WIDTH_M: Final = Decimal("0.9")
MOVING_M_S: Final = Decimal(1)
STOPPED_M_S: Final = Decimal("0.1")
MAX_LAUNCHES: Final = 2
ITEMS: Final = ("a", "bc", "d")
ITEMS_REDRESS: Final = (*ITEMS, "p")  # p: the parent frame of (d), rendered with the redress settings (or reused)
SEED_DIR: Final = "s11-l1"  # the WP1 evidence of seed 11
CAR: Final = ("car", "chassis")
PEDESTRIAN: Final = ("pedestrian", "pelvis")
DELIVERY_FILES: Final = (
    "fig2_a.png", "fig2_b.png", "fig2_c.png", "fig2_d_parent.png", "fig2_d_mutant.png", "fig2_d_side_by_side.png",
    "fig2.json", "README.md",
)  # fmt: skip
LOG_NAME: Final = "wp10_fig2.log"

# PM R265 (Round 5), verbatim
RULE_B: Final = "车道 = 车 chassis 在整个回合里扫过的 x 范围，左右各加半个车宽 0.9 m；取行人 pelvis 第一次进入这条带的那个采集帧。"
RULE_C: Final = "车速第一次到过 ≥ 1 m/s 以后，第一个 < 0.1 m/s 的采集帧；速度用遥测里 chassis 的 (vx, vz)。"
RULE_D: Final = (
    "7 个候选按算子名排序，取第一个其变异改动在俯视帧里看得见的——判断只看变异体和父场景的场景规格之差：改了某个物体的水平"
    "位置（x、z）、俯视轮廓的尺寸，或增删了物体，且该物体在俯视范围内；只改高度、质量、摩擦这类俯视看不出的不算。不看判定，"
    "不先渲染再挑。"
)
RULE_A_TEXT: Final = (
    "(a) floor edge: the WP17 run of task i27-s5-w4 with the smallest seed; its execution whose purpose is hazard and "
    "whose candidate_id is the record's selection.candidate_id; FOLLOW camera; the last capture frame, k = 749 "
    "(t = 30.00 s)."
)
APPLIED_B: Final = (
    "As applied: the band is [min, max] of pose_x of car/chassis at the capture times t_k = "
    "(k + 1) x 0.04 s, k = 0..749 (the telemetry row whose t equals t_k as a decimal number), widened by 0.9 m on each "
    "side; the frame is the first k whose pedestrian/pelvis pose_x lies in the band, edges included; TOP camera (the "
    "addendum-2 box). WP17 run of task i27-s8-w4 with the smallest seed, its selected hazard execution."
)
RULE_B_TEXT: Final = f"PM R265.1: 「{RULE_B}」 {APPLIED_B}"
APPLIED_C: Final = (
    "As applied: speed = sqrt(vx^2 + vz^2) of car/chassis at t_k, k = 0..749, decimals from "
    "the telemetry text compared exactly (vx^2 + vz^2 against 1 and 0.01); k' is the first k with speed >= 1 m/s, the "
    "frame the first k after k' with speed < 0.1 m/s; FOLLOW camera; the run of (b)."
)
RULE_C_TEXT: Final = f"PM R265.2: 「{RULE_C}」 {APPLIED_C}"
_APPLIED_D_RULE: Final = (
    "As applied: the candidates are the WP1 batch-1 manifest rows with failure_class starting "
    "F, contract.rejected false and base_task_id starting i27-, sorted by operator_id, then mutant_id. A change is "
    "visible when a body or an actor (by its id) is added or removed, its pose.position x or z differs, or its "
    "footprint differs (a collider's size_m x or z, its kind, shape or radius, or a scale field); height, mass, friction, "
    "materials and the goal are not. The object counts when its (x, z) in the parent or in the mutant lies in the parent's top box (the "
    "addendum-2 box of WP10 entry wp1-parent-<base>-s11; a removed object: its parent position, an added one: its "
    "mutant position). "
)
APPLIED_D: Final = (
    _APPLIED_D_RULE + "Parent frame: that WP10 deliverable's top_first.png (top camera, k = 0); mutant frame: the "
    "mutant's seed-11 evidence, TOP camera with the parent's box, k = 0."
)
# redress mode (Task 19): the parent frame is not the archived-appearance one
APPLIED_D_REDRESS: Final = (
    _APPLIED_D_RULE + "Both frames carry the redress appearance (the same layers). Parent frame: the parent's seed-11 evidence "
    "of that WP10 entry, rendered again with the same redress settings and the same top box, TOP camera, k = 0 (a launch of "
    "its own, item p); mutant frame: the mutant's seed-11 evidence, TOP camera with the parent's box, k = 0."
)
APPLIED_D_REDRESS_REUSED: Final = (
    _APPLIED_D_RULE + "Both frames carry the redress appearance (the same layers). Parent frame: the redress batch's "
    "top_first.png of that WP10 entry (top camera, k = 0; same layers, same redress template, same top box, sha256 checked "
    "against its frames.json); mutant frame: the mutant's seed-11 evidence, TOP camera with the parent's box, k = 0."
)
RULE_D_TEXT: Final = f"PM R265.5: 「{RULE_D}」 {APPLIED_D}"
RULE_D_TEXT_REDRESS: Final = f"PM R265.5: 「{RULE_D}」 {APPLIED_D_REDRESS}"
RULE_D_TEXT_REDRESS_REUSED: Final = f"PM R265.5: 「{RULE_D}」 {APPLIED_D_REDRESS_REUSED}"
RENDERING_ARCHIVED: Final = "kinematic playback of the archived telemetry (actors.csv, rotations.csv); no physics; archived appearance"
RENDERING_REDRESS: Final = (
    "kinematic playback of the archived telemetry (actors.csv, rotations.csv); no physics; redress appearance: the humanoid and the "
    "pedestrian drawn as display-only A02 mannequins with their gear (the layers kept), every other redress layer undone"
)
SIDE_BY_SIDE_TEXT: Final = "the parent frame (left) and the mutant frame (right) side by side, no text"


class Stop(Exception):
    """A rule cannot be applied as written to the data (nothing found, ambiguous, or missing): stop and ask."""


@dataclass(frozen=True)
class Inputs:
    """Where the rules read (the real paths by default; tests point them at tmp dirs)."""

    runs_root: Path = RUNS_ROOT
    wp1_root: Path = WP1_ROOT
    request: Path = REQUEST_PATH
    request_sha256: str = REQUEST_SHA256
    wp10_deliver: Path = WP10_DELIVER
    capture: Source = CAPTURE
    # Task 19 (redress mode): ``redress_layers`` not None is the mode (``capture`` is then the redress capture source: ``main_with``
    # puts ``redress_capture`` there for ``--redress``); ``reuse_parent``: the (d) parent frame from the redress batch's deliverable
    # of that run (``redress_deliver``) instead of a launch of its own
    redress_capture: Source = REDRESS_CAPTURE
    redress_layers: tuple[str, ...] | None = None
    reuse_parent: bool = False
    redress_deliver: Path = WP10_REDRESS_DELIVER


# --- (a), (b): the WP17 run ---------------------------------------------------------------------------
def select_wp17_run(runs_root: Path, task_id: str) -> dict[str, Any]:
    """The run of ``task_id`` with the smallest seed under ``runs_root`` and its execution whose purpose is ``hazard``
    and whose candidate_id is ``selection.candidate_id``. Reads only those keys of each ``record.json``. Stop when
    there is no such run, two share the smallest seed, or not exactly one execution qualifies."""
    found = []
    for directory in sorted(p for p in Path(runs_root).iterdir() if p.is_dir()):
        path = directory / "record.json"
        if not path.is_file():
            continue
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("task_id") == task_id:
            found.append((record.get("seed"), directory.name, path, record))
    if not found:
        raise Stop(f"no WP17 run of task {task_id} under {runs_root}")
    if any(isinstance(seed, bool) or not isinstance(seed, int) for seed, *_ in found):
        raise Stop(f"a WP17 run of task {task_id} has no integer seed")
    seed = min(seed for seed, *_ in found)
    smallest = [row for row in found if row[0] == seed]
    if len(smallest) > 1:
        raise Stop(f"two WP17 runs of task {task_id} with seed {seed}: {', '.join(row[1] for row in smallest)}")
    _, run_id, path, record = smallest[0]
    candidate = (record.get("selection") or {}).get("candidate_id")
    executions = [
        (i, e) for i, e in enumerate(record.get("executions") or [])
        if isinstance(e, dict) and e.get("purpose") == "hazard" and candidate is not None and e.get("candidate_id") == candidate
    ]  # fmt: skip
    if len(executions) != 1:
        raise Stop(f"{run_id}: {len(executions) or 'no'} hazard execution(s) of selection.candidate_id {candidate}")
    index, execution = executions[0]
    evidence = execution.get("evidence_dir")
    if not isinstance(evidence, str) or not (Path(evidence) / "job.json").is_file():
        raise Stop(f"{run_id}: execution {index} has no evidence directory with job.json")
    return {
        "run_id": run_id, "record": str(path), "task_id": task_id, "seed": seed, "candidate_id": candidate,
        "execution_index": index, "purpose": "hazard", "evidence_dir": evidence,
    }  # fmt: skip


# --- (b), (c): the frame rules on the archived telemetry ----------------------------------------------
def capture_series(actors: Path, part: tuple[str, str], columns: Sequence[str]) -> list[tuple[Decimal, ...]]:
    """``columns`` of ``part`` at every capture time t_k, k = 0..749 (``read_samples``: the row whose t equals t_k as
    a decimal number). Stop when a sample is missing, repeated or not a number."""
    samples = read_samples(Path(actors), columns)
    if any((actor, part_id) == part for actor, part_id, _ in samples.duplicates):
        raise Stop(f"{part[0]}/{part[1]} has two rows at one t in {Path(actors).name}")
    rows = samples.rows.get(part, {})
    series = []
    for k in range(CAPTURE_COUNT):
        t = capture_time(k)
        values = [_number(cell) for cell in rows[t]] if t in rows else None
        if values is None:
            raise Stop(f"{part[0]}/{part[1]} has no row at t = {_text(t)} s (capture index {k}) in {Path(actors).name}")
        if None in values:
            raise Stop(f"{part[0]}/{part[1]} at t = {_text(t)} s: {', '.join(columns)} not all numbers")
        series.append(tuple(values))  # type: ignore[arg-type]
    return series


def _text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def band_frame(actors: Path) -> dict[str, Any]:
    """PM R265.1 on ``actors`` (telemetry/actors.csv): the band and the first capture index of the pelvis in it
    (``k`` None: never)."""
    car = [x for (x,) in capture_series(actors, CAR, ("pose_x",))]
    pedestrian = [x for (x,) in capture_series(actors, PEDESTRIAN, ("pose_x",))]
    low, high = min(car) - HALF_CAR_WIDTH_M, max(car) + HALF_CAR_WIDTH_M
    k = next((k for k, x in enumerate(pedestrian) if low <= x <= high), None)
    return {
        "car_x_min": float(min(car)), "car_x_max": float(max(car)), "half_car_width_m": float(HALF_CAR_WIDTH_M),
        "band": [float(low), float(high)], "band_text": [_text(low), _text(high)],
        "k": k, "t_s": None if k is None else float(capture_time(k)),
        "pedestrian_x": None if k is None else float(pedestrian[k]),
    }  # fmt: skip


def stop_frame(actors: Path) -> dict[str, Any]:
    """PM R265.2 on ``actors``: k' (the first capture index with speed >= 1 m/s) and the first index after it with
    speed < 0.1 m/s (``k`` None: never), speed from car/chassis (vx, vz), compared as squares (exact)."""
    squares = [vx * vx + vz * vz for vx, vz in capture_series(actors, CAR, ("vx", "vz"))]
    moving = next((k for k, s in enumerate(squares) if s >= MOVING_M_S**2), None)
    k = None if moving is None else next((k for k in range(moving + 1, CAPTURE_COUNT) if squares[k] < STOPPED_M_S**2), None)
    return {
        "k_moving": moving, "t_moving_s": None if moving is None else float(capture_time(moving)),
        "speed_moving_m_s": None if moving is None else float(squares[moving].sqrt()),
        "k": k, "t_s": None if k is None else float(capture_time(k)),
        "speed_m_s": None if k is None else float(squares[k].sqrt()),
        "thresholds_m_s": {"moving_at_least": float(MOVING_M_S), "stopped_below": float(STOPPED_M_S)},
    }  # fmt: skip


# --- (d): the scene-spec difference and what the top view shows --------------------------------------
ID_KEYS: Final = ("body_id", "actor_id", "ground_id", "joint_id", "hazard_id", "part_id", "material_id", "sensor_id")


def _flatten(value: Any, path: str, out: dict[str, Any]) -> None:
    """Leaves of a spec by path; a list item that is an object with id keys is named by them (not its index)."""
    if isinstance(value, dict):
        if not value:
            out[path] = {}
        for key, item in value.items():
            _flatten(item, f"{path}.{key}" if path else key, out)
    elif isinstance(value, list):
        if not value:
            out[path] = []
        names = []
        for i, item in enumerate(value):
            ids = [f"{key}={item[key]}" for key in ID_KEYS if isinstance(item, dict) and key in item]
            names.append(",".join(ids) or str(i))
        for i, (name, item) in enumerate(zip(names, value, strict=True)):
            _flatten(item, f"{path}[{name if names.count(name) == 1 else f'{name}#{i}'}]", out)
    else:
        out[path] = value


_ABSENT: Final = object()


def scene_diff(parent: Mapping[str, Any], mutant: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every leaf that differs between the two specs (objects by id), in path order: ``path``, ``parent``,
    ``mutant`` and, for a leaf on one side only, ``absent_in``."""
    a: dict[str, Any] = {}
    b: dict[str, Any] = {}
    _flatten(parent, "", a)
    _flatten(mutant, "", b)
    diff = []
    for path in sorted(set(a) | set(b)):
        x, y = a.get(path, _ABSENT), b.get(path, _ABSENT)
        if x is _ABSENT or y is _ABSENT or x != y:
            row = {"path": path, "parent": None if x is _ABSENT else _plain(x), "mutant": None if y is _ABSENT else _plain(y)}
            if x is _ABSENT or y is _ABSENT:
                row["absent_in"] = "parent" if x is _ABSENT else "mutant"
            diff.append(row)
    return diff


OBJECTS: Final = (("body", "bodies", "body_id"), ("actor", "actors", "actor_id"))


def _position(obj: Mapping[str, Any], where: str) -> tuple[Decimal, Decimal]:
    try:
        position = obj["pose"]["position"]
        return Decimal(str(position["x"])), Decimal(str(position["z"]))
    except (KeyError, TypeError, ArithmeticError, ValueError):
        raise Stop(f"{where}: no pose.position x and z") from None


def _extent(collider: Mapping[str, Any]) -> str:
    """The fields of a collider besides ``size_m`` that give its horizontal extent: its ``kind`` and ``shape`` and every
    field whose name starts with ``radius`` (``radius``, ``radius_m``, ...), whole (a nested ``shape`` is compared as it
    is). A height, a trigger flag or a contact flag is not one."""
    fields = {k: v for k, v in collider.items() if k in ("kind", "shape") or str(k).startswith("radius")}
    return json.dumps(fields, sort_keys=True, default=str)


def _footprint(obj: Mapping[str, Any]) -> Any:
    """What of an object the top view outlines: for each collider its size_m x and z (indices 0, 2) and its shape
    fields (``_extent``: kind, shape, radius), the number of colliders, and every ``scale`` field (on the object, its
    pose or a collider). Any change of a collider's horizontal extent differs here (final review, Task 13 m4)."""
    colliders = [c for c in obj.get("colliders") or [] if isinstance(c, dict)]
    sizes = [
        tuple(Decimal(str(c["size_m"][i])) for i in (0, 2)) if isinstance(c.get("size_m"), list) and len(c["size_m"]) == 3 else None
        for c in colliders
    ]  # fmt: skip
    scales = [obj.get("scale"), (obj.get("pose") or {}).get("scale"), *(c.get("scale") for c in colliders)]
    return sizes, json.dumps(scales, sort_keys=True, default=str), [_extent(c) for c in colliders]


def _box_xz(box: Mapping[str, Any]) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """(x min, x max, z min, z max) of a ``top_bounds`` box, exact from its ``--camera-bounds`` argument."""
    cx, _, cz, sx, _, sz = (Decimal(v) for v in box["argument"].partition("=")[2].split(","))
    return cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2


def visible_changes(parent: Mapping[str, Any], mutant: Mapping[str, Any], box: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each body or actor (by id) that is added, removed, moved in x or z or whose footprint differs, with its
    (x, z) in each spec and ``in_top_box``: either position inside ``box`` (``top_bounds``), edges included."""
    x0, x1, z0, z1 = _box_xz(box)
    changes = []
    for kind, key, id_key in OBJECTS:
        before = {o.get(id_key): o for o in parent.get(key) or [] if isinstance(o, dict)}
        after = {o.get(id_key): o for o in mutant.get(key) or [] if isinstance(o, dict)}
        for name in sorted(set(before) | set(after), key=str):
            a, b = before.get(name), after.get(name)
            pa = None if a is None else _position(a, f"parent {key}[{id_key}={name}]")
            pb = None if b is None else _position(b, f"mutant {key}[{id_key}={name}]")
            if a is None or b is None:
                what = ["added" if a is None else "removed"]
            else:
                what = [f"position_{axis}" for axis, i in (("x", 0), ("z", 1)) if pa[i] != pb[i]]  # type: ignore[index]
                what += ["footprint"] if _footprint(a) != _footprint(b) else []
            if not what:
                continue
            inside = any(x0 <= p[0] <= x1 and z0 <= p[1] <= z1 for p in (pa, pb) if p is not None)
            changes.append({
                "object": kind, "id": name, "changes": what,
                "parent_xz": None if pa is None else [float(v) for v in pa],
                "mutant_xz": None if pb is None else [float(v) for v in pb], "in_top_box": inside,
            })  # fmt: skip
    return changes


MANIFEST_KEYS: Final = ("mutant_id", "operator_id", "base_task_id", "failure_class")


def candidates(manifest: Path) -> list[dict[str, Any]]:
    """The (d) candidates: manifest rows with failure_class starting "F", contract.rejected false and base_task_id
    starting "i27-", sorted by (operator_id, mutant_id); only ``MANIFEST_KEYS`` are kept (and only they and
    ``contract.rejected`` are read)."""
    rows = json.loads(Path(manifest).read_text(encoding="utf-8"))["rows"]
    chosen = [
        {key: row.get(key) for key in MANIFEST_KEYS} for row in rows
        if str(row.get("failure_class") or "").startswith("F") and (row.get("contract") or {}).get("rejected") is False
        and str(row.get("base_task_id") or "").startswith("i27-")
    ]  # fmt: skip
    return sorted(chosen, key=lambda row: (str(row["operator_id"]), str(row["mutant_id"])))


def parent_run_id(base: str) -> str:
    return f"wp1-parent-{base}-s11"


def parent_entry(inputs: Inputs, base: str, cache: dict[str, Any]) -> dict[str, Any]:
    """The parent's WP10 entry (``run_id`` and ``evidence_dir`` from the request), its box (``top_bounds``), whether
    the deliverable's frames.json top_camera recorded that box, and its top_first.png (top camera, k = 0)."""
    if base in cache:
        return cache[base]
    if "request" not in cache:
        cache["request"] = read_request(inputs.request, inputs.request_sha256)
    run_id = parent_run_id(base)
    entries = [e for e in cache["request"]["entries"] if isinstance(e, dict) and e.get("run_id") == run_id]
    if len(entries) != 1:
        raise Stop(f"(d) the WP10 request has {len(entries)} entries {run_id}")
    evidence = str(entries[0].get("evidence_dir"))
    box = top_bounds(Path(evidence))
    deliverable = Path(inputs.wp10_deliver) / run_id
    try:
        frames = json.loads((deliverable / "frames.json").read_text(encoding="utf-8"))
        if not isinstance(frames, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as exc:  # a parent without its WP10 deliverable is a stop, not a traceback
        raise Stop(f"(d) {deliverable}/frames.json cannot be used ({type(exc).__name__})") from None
    if inputs.redress_layers is None and (final := [key for key in (SCREEN_MARKS_KEY, REDRESS_LAYERS_KEY) if key in frames]):
        # final review 3, I1: this mode copies the deliverable's top_first.png as the archived-appearance parent frame; a redress
        # deliverable (A02 appearance) or a ringed one (rings drawn) is no longer that. The redress mode renders its own (item p).
        raise Stop(
            f"(d) {deliverable}/frames.json has {' and '.join(final)}: the parent frame is not the archived appearance any more "
            "(the redress mode renders its own parent frame)"
        )
    recorded = frames.get("top_camera") or {}
    equal = box_is_planned(recorded.get("bounds_center"), recorded.get("bounds_size"), {"top_bounds": box})
    listed = [f for f in frames.get("files") or [] if isinstance(f, dict) and f.get("path") == "top_first.png"]
    image = None  # redress mode: the parent frame is item p's (this deliverable's appearance is the archived one)
    if inputs.redress_layers is None and len(listed) == 1 and listed[0].get("camera") == TOP and listed[0].get("capture_index") == K_PARENT:
        image = {
            "name": "fig2_d_parent.png", "source": str(deliverable / "top_first.png"), "camera": TOP, "k": K_PARENT,
            "t_s": float(capture_time(K_PARENT)), "sha256": listed[0].get("sha256"),
        }  # fmt: skip
    cache[base] = {
        "run_id": run_id, "evidence_dir": evidence, "deliverable": str(deliverable), "box": box,
        "deliverable_box": {"bounds_center": recorded.get("bounds_center"), "bounds_size": recorded.get("bounds_size")},
        "deliverable_box_equal": equal, "image": image,
    }  # fmt: skip
    return cache[base]


def plan_d(inputs: Inputs) -> dict[str, Any]:
    """(d): every candidate with its spec difference and visible changes; the selected one, its parent and its
    seed-11 evidence. Stop when none qualifies or the selected one's parent frame or box cannot be used."""
    root = Path(inputs.wp1_root)
    cache: dict[str, Any] = {}
    table = []
    for row in candidates(root / "mutants" / "manifest.json"):
        base = row["base_task_id"]
        parent_spec = json.loads((root / "parents" / f"{base}.scene.json").read_text(encoding="utf-8"), parse_float=Decimal)
        mutant_spec = json.loads((root / "mutants" / row["mutant_id"] / "scene.json").read_text(encoding="utf-8"), parse_float=Decimal)
        parent = parent_entry(inputs, base, cache)
        changes = visible_changes(parent_spec, mutant_spec, parent["box"])
        table.append({
            **row, "parent_spec": str(root / "parents" / f"{base}.scene.json"),
            "mutant_spec": str(root / "mutants" / row["mutant_id"] / "scene.json"), "parent_run": parent["run_id"],
            "top_box": {"min": parent["box"]["min"], "max": parent["box"]["max"]},
            "diff": scene_diff(parent_spec, mutant_spec), "visible_changes": changes,
            "visible": any(change["in_top_box"] for change in changes),
        })  # fmt: skip
    selected = next((row for row in table if row["visible"]), None)
    if selected is None:
        raise Stop(f"(d) no candidate of {len(table)} has a change the top view shows")
    parent = parent_entry(inputs, selected["base_task_id"], cache)
    if not parent["deliverable_box_equal"]:
        raise Stop(f"(d) {parent['deliverable']}/frames.json top_camera is not the box {parent['box']['argument']}")
    image = parent["image"]
    if inputs.redress_layers is None:  # the archived mode copies that deliverable's frame; the redress mode renders its own
        if image is None:
            raise Stop(f"(d) {parent['deliverable']}/frames.json does not list top_first.png as top camera k = 0")
        if file_sha256(Path(image["source"])) != image["sha256"]:
            raise Stop(f"(d) {image['source']} is not the file its frames.json lists (sha256)")
    evidence = root / "raw-mutants" / selected["mutant_id"] / SEED_DIR
    return {
        "candidates": table, "selected": selected["mutant_id"], "parent": parent, "evidence_dir": str(evidence),
        "source": {key: selected[key] for key in MANIFEST_KEYS},
    }


# --- the plan --------------------------------------------------------------------------------------
def launch_item(
    item: str, evidence: str, cameras: Mapping[str, list[int]], box: Mapping[str, Any], images: list[dict[str, Any]],
    source: Mapping[str, Any], capture: Source, redress: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """What one launch needs: the evidence, its job seed, its water surfaces, the cameras, the box and the images,
    with the addendum-3a sample check of the evidence (a stop when a sample is missing or repeated). Redress mode
    (``redress``: ``redress_settings``): the apply record, the layers kept and what the archived telemetry has (the kinds
    whose appearance sentence applies); the run id is then ``fig2-redress-<item>``."""
    flags: list[str] = []
    job = Path(evidence) / "job.json"
    seed = _job_seed(evidence, file_sha256(job), flags)
    if seed is None:
        raise Stop(f"({item}) {job}: no integer seed ({', '.join(flags)})")
    samples = playback_samples(Path(evidence))
    if samples["first_missing"] is not None or samples["first_duplicate"] is not None:
        raise Stop(f"({item}) {evidence}: the telemetry is not complete at the capture times: {samples}")
    kinds = None if redress is None else entry_kinds(evidence)
    if redress is not None and kinds is None:
        raise Stop(f"({item}) {evidence}: telemetry/actors.csv cannot be read for the kinds the redress draws")
    return {
        "item": item, "run_id": f"fig2-redress-{item}" if redress else f"fig2-{item}", "source": dict(source),
        "evidence_dir": evidence, "job_seed": seed, "job_sha256": file_sha256(job), "worktree": str(capture.worktree),
        "capture_patch_base": capture.base, "capture_pin": capture.pin, "cameras": {TOP: cameras[TOP], FOLLOW: cameras[FOLLOW]},
        "top_bounds": dict(box), "water_surfaces": manifest_water_surfaces(Path(evidence), EPISODE), "playback_samples": samples,
        "images": images, "redress_record": None if redress is None else redress["record"],
        "redress_layers": None if redress is None else list(redress["layers"]), "redress_kinds": [] if kinds is None else kinds,
    }  # fmt: skip


def redress_settings(inputs: Inputs) -> dict[str, Any] | None:
    """The redress mode's settings, ``None`` for the archived appearance: the apply record of the capture source, the layers
    (``check_redress_layers``: the C# rules, the canonical order) and the record's template (``wp10_render.redress_template_view``),
    and the driver's two appearance sentences. Refused (exit 2) when the mode cannot be set up."""
    if inputs.redress_layers is None:
        return None
    record = inputs.capture.redress_record
    if record is None:
        raise Refused(f"the capture source {inputs.capture.worktree} has no redress apply record")
    try:
        layers = check_redress_layers(list(inputs.redress_layers))
    except ValueError as exc:
        raise Refused(f"--redress-layers: {exc}") from None
    template = redress_template_view(record)
    if template is None:
        raise Refused(f"the redress apply record {record} is missing or has no redress template")
    return {
        "layers": layers, "record": str(record), "template": template, "capture_patch_base": inputs.capture.base,
        "appearance_sentences": dict(REDRESS_LIMITATIONS), "reuse_parent": bool(inputs.reuse_parent),
    }  # fmt: skip


def appearance_sentences(item: Mapping[str, Any]) -> dict[str, str]:
    """The driver's appearance sentences of a launch (``wp10_render.redress_limitation_kinds``: each kind the archived telemetry
    has whose own layer is kept), by kind."""
    kinds = redress_limitation_kinds({"redress_layers": item["redress_layers"], "redress_kinds": item["redress_kinds"]})
    return {kind: REDRESS_LIMITATIONS[kind] for kind in kinds}


def _image(name: str, camera: str, k: int, rule: str) -> dict[str, Any]:
    return {"name": name, "camera": camera, "k": k, "t_s": float(capture_time(k)), "rule": rule}


def _read_object(path: Path, what: str) -> dict[str, Any]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Stop(f"(p) --reuse-parent: {path} cannot be used ({type(exc).__name__}); render the parent without the option") from None
    if not isinstance(doc, dict):
        raise Stop(f"(p) --reuse-parent: {path} is not an object ({what})")
    return doc


def reuse_parent(inputs: Inputs, parent: Mapping[str, Any], redress: Mapping[str, Any]) -> dict[str, Any]:
    """``--reuse-parent``: the redress batch's ``top_first.png`` of the (d) parent run (``Inputs.redress_deliver``/<run>) as the
    parent frame, when it is the same drawing: its frames.json is that run's, has no ``screen_marks`` (the rings are drawn on a
    copy: not this file), records the layers kept (``redress_layers_problems``, no key the contract does not have), the apply record's
    redress template and the parent's top box (``box_is_planned``), lists ``top_first.png`` as the top camera's k = 0 with a sha256
    which the file has, and its replay_check.json pose check is ok. A Stop otherwise (render the parent without the option)."""
    run_id = parent["run_id"]
    directory = Path(inputs.redress_deliver) / run_id
    frames = _read_object(directory / "frames.json", "frames.json")
    check = _read_object(directory / "replay_check.json", "replay_check.json")
    problems = []
    if frames.get("run_id") != run_id:
        problems.append("its frames.json is another run's")
    if SCREEN_MARKS_KEY in frames:
        problems.append("rings are drawn on it (the unringed copy is not this directory)")
    problems += redress_layers_problems(frames, redress["layers"])
    recorded = frames.get(REDRESS_LAYERS_KEY)
    if unknown := redress_layer_unknown_keys(recorded):
        problems.append(f"{REDRESS_LAYERS_KEY} has keys the contract does not: {unknown}")
    if frames.get("redress_template") != redress["template"]:
        problems.append("its redress template is not the apply record's")
    box = frames.get("top_camera") or {}
    if not box_is_planned(box.get("bounds_center"), box.get("bounds_size"), {"top_bounds": parent["box"]}):
        problems.append("its top box is not the parent's")
    listed = [f for f in frames.get("files") or [] if isinstance(f, dict) and f.get("path") == "top_first.png"]
    if not (len(listed) == 1 and listed[0].get("camera") == TOP and listed[0].get("capture_index") == K_PARENT
            and isinstance(listed[0].get("sha256"), str)):  # fmt: skip
        problems.append("it does not list top_first.png as the top camera's k = 0")
    pose = check.get("pose_check")
    if not (isinstance(pose, dict) and pose.get("ok") is True):
        problems.append("its pose check is not ok")
    if problems:
        raise Stop(f"(p) --reuse-parent: {directory}: {'; '.join(problems)}")
    image = directory / "top_first.png"
    try:
        sha = file_sha256(image)
        summary = pose_summary(pose)
    except (OSError, KeyError, TypeError) as exc:
        raise Stop(f"(p) --reuse-parent: {image} or its pose check cannot be read ({type(exc).__name__})") from None
    if sha != listed[0]["sha256"]:
        raise Stop(f"(p) --reuse-parent: {image} is not the file its frames.json lists (sha256)")
    return {
        "deliverable": str(directory), "source": str(image), "sha256": sha, "frames_json_sha256": file_sha256(directory / "frames.json"),
        "redress_layers": {key: recorded[key] for key in REDRESS_LAYER_KEYS}, "pose_check": summary,
    }  # fmt: skip


def build_plan(inputs: Inputs) -> dict[str, Any]:
    """Every rule, read only. ``stops`` names each rule that could not be applied (its item is then absent). Redress mode
    (``inputs.redress_layers``): every launch carries the apply record and the layers, and (d)'s parent frame is item ``p``."""
    capture = check_capture_pins([(str(inputs.capture.worktree), inputs.capture.pin)])
    redress = redress_settings(inputs)
    rule_d = RULE_D_TEXT if redress is None else (RULE_D_TEXT_REDRESS_REUSED if inputs.reuse_parent else RULE_D_TEXT_REDRESS)
    items: dict[str, Any] = {}
    stops = []
    try:
        run = select_wp17_run(inputs.runs_root, TASK_A)
        evidence = run["evidence_dir"]
        items["a"] = launch_item(
            "a", evidence, {TOP: [K_A], FOLLOW: [K_A]}, top_bounds(Path(evidence)),
            [_image("fig2_a.png", FOLLOW, K_A, RULE_A_TEXT)], run, inputs.capture, redress,
        )  # fmt: skip
    except Stop as exc:
        stops.append(f"(a) {exc}")
    try:
        run = select_wp17_run(inputs.runs_root, TASK_BC)
        evidence = run["evidence_dir"]
        actors = Path(evidence) / "telemetry" / "actors.csv"
        band, stop = band_frame(actors), stop_frame(actors)
        if band["k"] is None:
            raise Stop(f"(b) no capture frame has the pedestrian pelvis in the band {band['band_text']} m")
        if stop["k"] is None:
            raise Stop(f"(c) no capture frame below 0.1 m/s after the first at 1 m/s or more (k' = {stop['k_moving']})")
        items["bc"] = launch_item(
            "bc", evidence, {TOP: [band["k"]], FOLLOW: [stop["k"]]}, top_bounds(Path(evidence)),
            [_image("fig2_b.png", TOP, band["k"], RULE_B_TEXT), _image("fig2_c.png", FOLLOW, stop["k"], RULE_C_TEXT)],
            run, inputs.capture, redress,
        )  # fmt: skip
        items["bc"].update(band=band, stop=stop)
    except Stop as exc:
        stops.append(str(exc) if str(exc).startswith("(") else f"(b)(c) {exc}")
    try:
        d = plan_d(inputs)
        items["d"] = launch_item(
            "d", d["evidence_dir"], {TOP: [K_PARENT], FOLLOW: [K_PARENT]}, d["parent"]["box"],
            [_image("fig2_d_mutant.png", TOP, K_PARENT, rule_d)], d["source"], inputs.capture, redress,
        )  # fmt: skip
        items["d"].update(candidates=d["candidates"], selected=d["selected"], parent=d["parent"])
        if redress is not None:  # the parent frame: rendered with the same settings and the same box, or the batch's
            parent = d["parent"]
            items["p"] = launch_item(
                "p", parent["evidence_dir"], {TOP: [K_PARENT], FOLLOW: [K_PARENT]}, parent["box"],
                [_image("fig2_d_parent.png", TOP, K_PARENT, rule_d)],
                {"run_id": parent["run_id"], "evidence_dir": parent["evidence_dir"]}, inputs.capture, redress,
            )  # fmt: skip
            items["p"]["reuse"] = reuse_parent(inputs, parent, redress) if inputs.reuse_parent else None
    except Stop as exc:
        stops.append(str(exc) if str(exc).startswith("(") else f"(d) {exc}")
    return {
        "schema_version": PLAN_SCHEMA, "capture_worktree": capture, "items": items, "stops": stops, "redress": redress,
        "rules": {"a": RULE_A_TEXT, "b": RULE_B_TEXT, "c": RULE_C_TEXT, "d": rule_d},
        "inputs": {"runs_root": str(inputs.runs_root), "wp1_root": str(inputs.wp1_root), "wp10_request": str(inputs.request),
                   "wp10_request_sha256": inputs.request_sha256, "wp10_deliverables": str(inputs.wp10_deliver)},
    }  # fmt: skip


def _say(line: str) -> None:
    """Print ``line`` unless it holds a sealed word (then a neutral note; plan.json has the full text)."""
    print(line if not SEALED_WORDS.search(line) else "(line withheld: see plan.json)", flush=True)


def plan_lines(plan: Mapping[str, Any]) -> list[str]:
    """The plan as the few lines ``plan`` prints."""
    lines = []
    cap = next(iter(plan["capture_worktree"].values()))
    lines.append(f"capture: {cap['worktree']} at {cap['head']} (clean {cap['clean']})")
    redress = plan.get("redress")
    if redress is not None:
        template = redress["template"]
        lines.append(
            f"redress: layers {','.join(redress['layers'])}, tip {redress['capture_patch_base']}, apply record {redress['record']}, "
            f"template {template['sha256']} ({template['origin']}), parent frame "
            f"{'reused from the redress batch (--reuse-parent)' if redress['reuse_parent'] else 'rendered (item p)'}"
        )
    items = plan["items"]
    for name, item in items.items():
        cams = item["cameras"]
        lines.append(
            f"({name}) launch {item['run_id']}: evidence {item['evidence_dir']}, seed {item['job_seed']}, top {cams[TOP]}, "
            f"follow {cams[FOLLOW]}, box {item['top_bounds']['argument']}, water {len(item['water_surfaces'])}"
        )
        for image in item["images"]:
            lines.append(f"    {image['name']}: {image['camera']} k {image['k']} (t {image['t_s']:g} s)")
        if item["redress_layers"] is not None:
            drawn = ", ".join(appearance_sentences(item)) or "none"
            lines.append(f"    redress kinds in the telemetry: {', '.join(item['redress_kinds']) or 'none'}; appearance sentences: {drawn}")
        if item.get("reuse"):
            lines.append(f"    no launch: {item['reuse']['source']} (sha256 {item['reuse']['sha256']})")
    if "a" in items:
        s = items["a"]["source"]
        lines.append(f"(a) WP17 run {s['run_id']}: task {s['task_id']}, seed {s['seed']}, execution {s['execution_index']}")
    if "bc" in items:
        s, band, stop = items["bc"]["source"], items["bc"]["band"], items["bc"]["stop"]
        lines.append(f"(b)(c) WP17 run {s['run_id']}: task {s['task_id']}, seed {s['seed']}, execution {s['execution_index']}")
        lines.append(
            f"(b) band [{band['band_text'][0]}, {band['band_text'][1]}] m (chassis x {band['car_x_min']:g} .. "
            f"{band['car_x_max']:g}, +/- 0.9 m); k_b {band['k']} (t {band['t_s']:g} s), pelvis x {band['pedestrian_x']:g}"
        )
        lines.append(
            f"(c) first speed >= 1 m/s: k' {stop['k_moving']} (t {stop['t_moving_s']:g} s, {stop['speed_moving_m_s']:.4g} "
            f"m/s); k_c {stop['k']} (t {stop['t_s']:g} s, {stop['speed_m_s']:.4g} m/s)"
        )
    if "d" in items:
        lines.append("(d) candidates, by operator:")
        for n, row in enumerate(items["d"]["candidates"], 1):
            mark = "SELECTED" if row["mutant_id"] == items["d"]["selected"] else ("visible" if row["visible"] else "not visible")
            seen = "; ".join(
                f"{c['object']} {c['id']} {'+'.join(c['changes'])} {c['parent_xz']} -> {c['mutant_xz']} "
                f"{'in' if c['in_top_box'] else 'outside'} the box" for c in row["visible_changes"]
            ) or "no visible change"
            lines.append(f"  {n}. {row['mutant_id']}: {mark}: {seen} ({len(row['diff'])} spec differences)")
        parent = items["d"]["parent"]
        lines.append(f"(d) parent {parent['run_id']}: box {parent['box']['argument']}, deliverable box equal {parent['deliverable_box_equal']}")
    for stop in plan["stops"]:
        lines.append(f"STOP {stop}")
    return lines


# --- a launch -------------------------------------------------------------------------------------------
def replay_argv(item: Mapping[str, Any], out: Path, uv: str) -> list[str]:
    """replay_v3's command line of an item's launch (the batch driver's, with this item's cameras; in redress mode with the
    apply record and the layers kept, where ``wp10_render.replay_command`` puts them)."""
    cams = item["cameras"]
    return [
        uv, "run", "--project", item["worktree"], "--frozen", "python", "video/replay_v3.py", "--wp10",
        "--capture-patch-base", item["capture_patch_base"],
        "--camera", f"{TOP}=top_down_fit:{','.join(map(str, cams[TOP]))}",
        "--camera", f"{FOLLOW}=follow:{','.join(map(str, cams[FOLLOW]))}",
        "--capture-episodes", EPISODE, "--camera-bounds", item["top_bounds"]["argument"],
        "--playback", "--water-surfaces",
        *(["--redress-record", item["redress_record"], "--redress-layers", ",".join(item["redress_layers"])]
          if item["redress_layers"] is not None else []),  # redress mode: as wp10_render.replay_command adds them
        "--evidence-job", item["evidence_dir"], "--run-id", item["run_id"],
        "--seed", str(item["job_seed"]), "--out", str(out),
    ]  # fmt: skip


def purpose(item: Mapping[str, Any], n: int) -> str:
    text = f"video-wp10-{item['run_id']}-a{n}"
    if not LOCK_TOKEN.fullmatch(text):
        raise Refused(f"the lock purpose {text!r} is not a lock token")
    return text


def frames_problems(item: Mapping[str, Any], out: Path, size: tuple[int, int]) -> list[str]:
    """replay_v3's camera frames report on what the launch left (``wp10_render.camera_frames_problems``, the cameras
    parsed from this launch's argv by replay_v3's own parser): all its problems, missing files included."""
    return camera_frames_problems(item, out, size, replay_argv(item, Path(out), "uv"))


def judge(item: Mapping[str, Any], out: Path, log_path: Path, size: tuple[int, int]) -> dict[str, Any]:
    """A launched attempt: accepted when replay_v3's closing line says complete for it and the camera frames report
    has no problem; else incomplete with the neutral reasons the artefacts show."""
    closing, note = closing_line(log_path, out)
    problems = frames_problems(item, out, size)
    if closing == "complete" and not problems:
        return {"result": "accepted", "reasons": []}
    reasons = [r for r in infra_reasons(item, out, closing, note, frames=False) if not (problems and r == UNKNOWN_REASON)]
    return {"result": "incomplete", "reasons": reasons + problems[:5] + ([f"camera frames: {len(problems) - 5} more"] if len(problems) > 5 else [])}


def read_state(run_dir: Path, item: Mapping[str, Any]) -> dict[str, Any]:
    path = run_dir / "attempts.json"
    state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
        "schema_version": ATTEMPTS_SCHEMA, "item": item["item"], "run_id": item["run_id"], "attempts": [], "refusals": [],
    }  # fmt: skip
    if state.get("schema_version") != ATTEMPTS_SCHEMA or state.get("run_id") != item["run_id"]:
        raise Refused(f"{path} is not the attempts of {item['run_id']}")
    return state


def accepted_attempt(state: Mapping[str, Any]) -> int | None:
    return next((row["attempt"] for row in state["attempts"] if row["result"] == "accepted"), None)


def run_item(item: Mapping[str, Any], ctx: Context) -> str:
    """One item's launches (at most ``MAX_LAUNCHES``): ``accepted`` (pose check ok), ``render_defect``,
    ``exhausted``, ``refused`` or ``tmp_low``. An ``a<n>`` directory attempts.json does not list is judged from its
    artefacts (launched: complete or not; else set aside)."""
    run_dir = ctx.raw_root / item["item"]
    run_dir.mkdir(parents=True, exist_ok=True)
    state = read_state(run_dir, item)
    write = lambda: write_json(run_dir / "attempts.json", state)  # noqa: E731
    recorded = {row["attempt"] for row in state["attempts"]}
    for path in sorted(run_dir.iterdir()):
        named = ATTEMPT_DIR.fullmatch(path.name)
        if not (path.is_dir() and named) or int(named.group(1)) in recorded:
            continue
        if launched(path):
            state["attempts"].append({"attempt": int(named.group(1)), **judge(item, path, run_dir / f"{path.name}.log", ctx.size),
                                      "out": str(path), "recovered": True})  # fmt: skip
        else:
            state["refusals"].append({"launch": path.name, "reason": "no evidence/job.json: not launched", "set_aside": _set_aside(run_dir, path.name)})
        state["attempts"].sort(key=lambda row: row["attempt"])
        write()
    while accepted_attempt(state) is None and len(state["attempts"]) < MAX_LAUNCHES:
        n = max((row["attempt"] for row in state["attempts"]), default=0) + 1
        name, out = f"a{n}", run_dir / f"a{n}"
        argv = lockrun_command(item["worktree"], purpose(item, n), f"video WP10 figure 2 {item['run_id']} {name}", replay_argv(item, out, ctx.uv))
        ctx.log(f"{item['run_id']} {name}: launching (lockrun): {out}")
        rc, row = _launch(ctx, argv, run_dir / f"{name}.log")
        if not launched(out):
            kind = "tmp_low" if rc == EXIT_TMP_LOW else "refused"
            reason = refusal_line(Path(row["log"]), rc) if kind == "refused" else f"lockrun exit {rc} (/tmp low, no lock taken)"
            state["refusals"].append({"launch": name, **row, "reason": reason, "set_aside": _set_aside(run_dir, name)})
            write()
            ctx.log(f"{item['run_id']} {name}: not launched ({kind})")
            return kind
        state["attempts"].append({"attempt": n, **judge(item, out, run_dir / f"{name}.log", ctx.size), **row, "out": str(out)})
        write()
        ctx.log(f"{item['run_id']} {name}: {state['attempts'][-1]['result']} ({row['duration_s']:.0f} s): {out}")
    n = accepted_attempt(state)
    if n is None:
        ctx.log(f"{item['run_id']}: {MAX_LAUNCHES} launches, none complete")
        return "exhausted"
    check = pose_check(Path(item["evidence_dir"]), run_dir / f"a{n}" / "evidence")
    state.pop("render_defect", None)
    if not check["ok"]:
        state["render_defect"] = {"attempt": n, "reason": check["reason"], "first_violation": check["first_violation"]}
    write()
    if not check["ok"]:
        ctx.log(f"{item['run_id']}: render defect in a{n} (see {run_dir / 'attempts.json'}); no delivery")
        return "render_defect"
    ctx.log(f"{item['run_id']}: a{n} accepted, pose check ok")
    return "accepted"


def pose_summary(check: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "ok": check["ok"], "tolerances": check["tolerances"], "capture_times": check["capture_times"],
        "parts": check["parts"], "reason": check["reason"],
        **{kind: {k: check[kind][k] for k in ("samples_compared", "violations", "max_abs_diff")} for kind in ("position", "quaternion")},
    }  # fmt: skip


# --- the delivery --------------------------------------------------------------------------------------
def side_by_side(left: Path, right: Path, out: Path, size: tuple[int, int]) -> None:
    """``left`` and ``right`` (each ``size``) next to each other in one PNG of (2 x width, height), nothing added."""
    from PIL import Image

    with Image.open(left) as a, Image.open(right) as b:
        if a.size != tuple(size) or b.size != tuple(size):
            raise ValueError(f"side by side: {a.size} and {b.size}, not {tuple(size)}")
        canvas = Image.new("RGB", (2 * size[0], size[1]))
        canvas.paste(a.convert("RGB"), (0, 0))
        canvas.paste(b.convert("RGB"), (size[0], 0))
    canvas.save(out, format="PNG")


def _copy(src: Path, dst: Path, size: tuple[int, int]) -> str:
    sha = copy_verified(src, dst)
    if png_size(dst) != tuple(size):
        raise ValueError(f"{src} is {png_size(dst)}, not {tuple(size)}")
    return sha


def _reused_parent(item: Mapping[str, Any], staging: Path, ctx: Context) -> tuple[dict[str, Any], dict[str, Any]]:
    """Redress mode, ``--reuse-parent``: the batch's ``top_first.png`` copied (sha256 compared before and after, and to the planned
    one) as the parent frame; its launch record and its image row."""
    reuse = item["reuse"]
    image = item["images"][0]
    sha = _copy(Path(reuse["source"]), staging / image["name"], ctx.size)
    if sha != reuse["sha256"]:
        raise Refused(f"{reuse['source']}: sha256 {sha}, not the planned {reuse['sha256']}")
    launch_record = {
        "run_id": item["source"]["run_id"], "attempt": "reused from the redress batch", "out": reuse["deliverable"],
        "evidence_dir": item["evidence_dir"], "reused": reuse, "redress_layers": reuse["redress_layers"],
        "redress_kinds": item["redress_kinds"], "appearance_sentences": appearance_sentences(item), "pose_check": reuse["pose_check"],
    }  # fmt: skip
    row = {
        **image, "run": item["source"]["run_id"], "evidence_dir": item["evidence_dir"], "launch": None, "frame": reuse["source"],
        "sha256": sha, "width": ctx.size[0], "height": ctx.size[1],
    }  # fmt: skip
    return launch_record, row


def build_delivery(plan: Mapping[str, Any], ctx: Context) -> Path:
    """The delivery from the accepted launches, published to ``ctx.deliver_root``."""
    staging = ctx.raw_root / "delivery.partial"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    redress = plan.get("redress")
    images, launches = [], {}
    for name in item_names(plan):
        item = plan["items"][name]
        if item.get("reuse"):
            launches[name], row = _reused_parent(item, staging, ctx)
            images.append(row)
            continue
        run_dir = ctx.raw_root / name
        n = accepted_attempt(read_state(run_dir, item))
        out = run_dir / f"a{n}"
        frames = out / "frames" / EPISODE
        entry = {"top_bounds": item["top_bounds"], "water_surfaces": item["water_surfaces"], "redress_layers": item["redress_layers"]}
        check = pose_check(Path(item["evidence_dir"]), out / "evidence")
        if not check["ok"]:
            raise Refused(f"{item['run_id']}: the pose check of a{n} is not ok")
        launches[name] = {
            "run_id": item["run_id"], "attempt": f"a{n}", "out": str(out), "evidence_dir": item["evidence_dir"],
            "job_seed": item["job_seed"], "cameras": item["cameras"], "top_camera": top_camera(frames, entry),
            "camera_rules": camera_rules(frames), "visual_overlays": water_overlays(frames, entry),
            **playback_parts(frames), "pose_check": pose_summary(check),
            **({} if redress is None else {  # the capture's own record (both cameras, the contract's keys), what the telemetry has
                "redress_layers": redress_record(frames, entry), "redress_kinds": item["redress_kinds"],
                "appearance_sentences": appearance_sentences(item),
            }),  # fmt: skip
        }  # fmt: skip
        for image in item["images"]:
            src = frames / image["camera"] / f"frame_{image['k']:06d}.png"
            images.append({
                **image, "run": item["source"].get("run_id") or item["source"].get("mutant_id"),
                "evidence_dir": item["evidence_dir"], "launch": f"{item['run_id']}/a{n}", "frame": str(src),
                "sha256": _copy(src, staging / image["name"], ctx.size), "width": ctx.size[0], "height": ctx.size[1],
            })  # fmt: skip
    d = plan["items"]["d"]
    parent = d["parent"]
    if redress is None:  # the archived mode: the WP10 deliverable's own top_first.png (the redress mode has item p)
        sha = _copy(Path(parent["image"]["source"]), staging / "fig2_d_parent.png", ctx.size)
        if sha != parent["image"]["sha256"]:
            raise Refused(f"{parent['image']['source']}: sha256 {sha}, not the planned {parent['image']['sha256']}")
        images.append({
            **parent["image"], "run": parent["run_id"], "evidence_dir": parent["evidence_dir"], "launch": None,
            "frame": parent["image"]["source"], "rule": plan["rules"]["d"], "width": ctx.size[0], "height": ctx.size[1],
        })  # fmt: skip
    side_by_side(staging / "fig2_d_parent.png", staging / "fig2_d_mutant.png", staging / "fig2_d_side_by_side.png", ctx.size)
    images.append({
        "name": "fig2_d_side_by_side.png", "camera": TOP, "k": K_PARENT, "t_s": float(capture_time(K_PARENT)),
        "rule": SIDE_BY_SIDE_TEXT, "run": f"{parent['run_id']} and {d['selected']}", "evidence_dir": None, "launch": None,
        "frame": None, "sha256": file_sha256(staging / "fig2_d_side_by_side.png"), "width": 2 * ctx.size[0],
        "height": ctx.size[1],
    })  # fmt: skip
    order = {name: i for i, name in enumerate(DELIVERY_FILES)}
    images.sort(key=lambda image: order[image["name"]])
    bc = plan["items"]["bc"]
    doc = {
        "schema_version": FIG2_SCHEMA, "created": now().isoformat(timespec="seconds"),
        "rendering": RENDERING_ARCHIVED if redress is None else RENDERING_REDRESS,
        "capture_worktree": plan["capture_worktree"], "rules": dict(plan["rules"]),
        "images": images, "band": bc["band"], "stop": bc["stop"], "candidates": d["candidates"], "selected": d["selected"],
        "parent": {k: parent[k] for k in ("run_id", "evidence_dir", "deliverable", "box", "deliverable_box", "deliverable_box_equal")},
        "launches": launches,
        **({} if redress is None else {"redress": {
            "layers": redress["layers"], "template": redress["template"], "record": redress["record"],
            "capture_patch_base": redress["capture_patch_base"], "appearance_sentences": redress["appearance_sentences"],
            "parent_frame": (
                {"reused_from": plan["items"]["p"]["reuse"]["source"], "sha256": plan["items"]["p"]["reuse"]["sha256"]}
                if plan["items"]["p"].get("reuse") else {"launch": launches["p"]["run_id"] + "/" + launches["p"]["attempt"]}
            ),
        }}),  # fmt: skip
    }  # fmt: skip
    write_json(staging / "fig2.json", doc)
    (staging / "README.md").write_text(readme(doc), encoding="utf-8")
    for text in ((staging / "fig2.json").read_text(encoding="utf-8"), (staging / "README.md").read_text(encoding="utf-8")):
        if SEALED_WORDS.search(text):
            raise Refused("the delivery text would contain a sealed word: nothing delivered (see the staging directory)")
    if sorted(p.name for p in staging.iterdir()) != sorted(DELIVERY_FILES):
        raise ValueError(f"{staging}: the files are not the delivery's")
    _publish(staging, ctx.deliver_root, ctx.raw_root)
    return ctx.deliver_root


def readme(doc: Mapping[str, Any]) -> str:
    """README.md: what fig2.json says, for a reader (Chinese / English), with the three R265 rules verbatim."""
    images = {image["name"]: image for image in doc["images"]}
    band, stop = doc["band"], doc["stop"]
    cap = next(iter(doc["capture_worktree"].values()))
    redress = doc.get("redress")
    if redress is None:
        head = [
            "# Paper figure 2 frames / 论文图 2 画面 (WP10 lane, PM R263 + R265)",
            "",
            "Kinematic playback of the archived telemetry, no physics, archived appearance (no redress), the WP10 cameras.",
            "运动学回放存档遥测（无物理），存档外观，WP10 相机。",
        ]
    else:
        head = [
            "# Paper figure 2 frames, redress appearance / 论文图 2 画面，A02 外观 (WP10 lane, PM R263 + R265, R297/R304)",
            "",
            "Kinematic playback of the archived telemetry, no physics; the same four images by the same rules as v1, drawn with the "
            f"A02 appearance (redress layers kept: {', '.join(redress['layers'])}), the WP10 cameras.",
            f"运动学回放存档遥测（无物理）；四张图与 v1 同规则，改用 A02 外观（保留的 redress 层：{', '.join(redress['layers'])}），WP10 相机。",
        ]
    lines = [
        *head,
        f"Capture worktree / 采集工作树: `{cap['worktree']}` at `{cap['head']}`.",
        "",
        "## Images / 画面",
        "",
        "| file | run | camera | k | t (s) | sha256 |",
        "|---|---|---|---|---|---|",
        *(f"| {i['name']} | {i['run']} | {i['camera']} | {i['k']} | {i['t_s']:.2f} | `{i['sha256']}` |" for i in doc["images"]),
        "",
        "## (a) Floor edge / 楼板边缘",
        "",
        doc["rules"]["a"],
        f"Evidence / 证据: `{images['fig2_a.png']['evidence_dir']}`.",
        "",
        "## (b) Haul road / 运输道路",
        "",
        f"PM R265.1（原文）: 「{RULE_B}」",
        "",
        APPLIED_B,
        f"Band / 车道带: [{band['band_text'][0]}, {band['band_text'][1]}] m (chassis x {band['car_x_min']:g} .. "
        f"{band['car_x_max']:g}); first frame / 首帧 k = {band['k']}, t = {band['t_s']:.2f} s, pelvis x = {band['pedestrian_x']:g}.",
        f"Evidence / 证据: `{images['fig2_b.png']['evidence_dir']}`.",
        "",
        "## (c) Stop close-up / 停车特写",
        "",
        f"PM R265.2（原文）: 「{RULE_C}」",
        "",
        APPLIED_C,
        f"First speed >= 1 m/s / 首次 ≥ 1 m/s: k' = {stop['k_moving']} (t = {stop['t_moving_s']:.2f} s, "
        f"{stop['speed_moving_m_s']:.4g} m/s); frame / 采集帧 k = {stop['k']} (t = {stop['t_s']:.2f} s, {stop['speed_m_s']:.4g} m/s).",
        "",
        "## (d) Before / after / 变异前后",
        "",
        f"PM R265.5（原文）: 「{RULE_D}」",
        "",
        doc["rules"]["d"].partition("」 ")[2],
        f"Parent / 父场景: {doc['parent']['run_id']}, top box / 俯视范围 x [{doc['parent']['box']['min'][0]:g}, "
        f"{doc['parent']['box']['max'][0]:g}], z [{doc['parent']['box']['min'][2]:g}, {doc['parent']['box']['max'][2]:g}].",
        "",
        "| # | mutant | operator | visible changes (top box) / 俯视可见改动 | other spec differences / 其他规格差异 | chosen |",
        "|---|---|---|---|---|---|",
    ]
    for n, row in enumerate(doc["candidates"], 1):
        seen = "; ".join(
            f"{c['object']} {c['id']}: {'+'.join(c['changes'])} {c['parent_xz']} -> {c['mutant_xz']}, "
            f"{'inside' if c['in_top_box'] else 'outside'}" for c in row["visible_changes"]
        ) or "none"
        other = len(row["diff"])
        lines.append(f"| {n} | {row['mutant_id']} | {row['operator_id']} | {seen} | {other} leaf difference(s) | {'yes' if row['mutant_id'] == doc['selected'] else ''} |")
    lines += [
        "",
        f"fig2_d_side_by_side.png: {SIDE_BY_SIDE_TEXT}.",
        "",
        "## Pose check / 姿态核对",
        "",
        *(f"- {name}: {lr['run_id']}/{lr['attempt']}, ok {lr['pose_check']['ok']}, largest position difference "
          f"{lr['pose_check']['position']['max_abs_diff']} m, rotation component {lr['pose_check']['quaternion']['max_abs_diff']}"
          for name, lr in doc["launches"].items()),
        "",
        "fig2.json holds every rule, each candidate's full spec difference and each launch's camera records.",
        "",
    ]  # fmt: skip
    if redress is not None:
        lines += redress_readme(doc, redress)
    return "\n".join(lines)


def redress_readme(doc: Mapping[str, Any], redress: Mapping[str, Any]) -> list[str]:
    """The redress mode's README section: layers, the apply record and its template, the parent frame's origin, each launch's
    recorded layers and the driver's appearance sentences (``wp10_render.REDRESS_LIMITATIONS``) of the kinds each launch draws."""
    template = redress["template"]
    frame = redress["parent_frame"]
    lines = [
        "## Appearance / 外观 (redress)",
        "",
        f"Layers kept / 保留的层: {', '.join(redress['layers'])}; every other redress layer is undone at capture time.",
        f"Redress tip / 基底: `{redress['capture_patch_base']}` (plus the capture commits); apply record / 应用记录: `{redress['record']}`.",
        f"Redress template / 模板: sha256 `{template['sha256']}` (origin {template['origin']}; archived template `{template['base_sha256']}`).",
        "Parent frame of (d) / (d) 父场景画面: "
        + (f"reused: the redress batch's `{frame['reused_from']}` (sha256 `{frame['sha256']}`)." if "reused_from" in frame
           else f"rendered again with the same settings: launch {frame['launch']}."),  # fmt: skip
        "",
        "Appearance sentences (the driver's, written into every redress deliverable's limitations) / 外观说明:",
        "",
        *(f"- {kind}: {sentence}" for kind, sentence in redress["appearance_sentences"].items()),
        "",
        "| launch | layers recorded by the capture (kept) | kinds in the telemetry | sentences that apply |",
        "|---|---|---|---|",
        *(f"| {lr['run_id']}/{lr['attempt']} | {', '.join(lr['redress_layers']['kept'])} | {', '.join(lr['redress_kinds']) or 'none'} | "
          f"{', '.join(lr['appearance_sentences']) or 'none'} |" for lr in doc["launches"].values()),  # fmt: skip
        "",
    ]
    return lines


def item_names(plan: Mapping[str, Any]) -> tuple[str, ...]:
    """The items of a plan in the order they run: ``ITEMS``, and in redress mode ``p`` (the (d) parent frame) after them."""
    return ITEMS_REDRESS if plan.get("redress") is not None else ITEMS


def run(plan: Mapping[str, Any], ctx: Context) -> int:
    """The three items' launches (redress mode: and the parent frame's, unless it is reused), then the delivery. Refused (before any launch) for a plan with a stop, capture
    code off its pin, a missing worktree venv, or a delivery root on another filesystem than the raw root."""
    if plan["stops"]:
        raise Refused(f"the plan has a stop: {'; '.join(plan['stops'])}")
    items = plan["items"]
    check_capture_pins({(item["worktree"], item["capture_pin"]) for item in items.values()})
    missing = sorted({str(Path(item["worktree"]) / ".venv" / "bin" / "python") for item in items.values()
                      if not (Path(item["worktree"]) / ".venv" / "bin" / "python").is_file()})  # fmt: skip
    if missing:
        raise Refused(f"no worktree venv python: {missing}")
    ctx.raw_root.mkdir(parents=True, exist_ok=True)
    if _device(ctx.raw_root) != _device(ctx.deliver_root):
        raise Refused(f"{ctx.deliver_root} and {ctx.raw_root} are not on one filesystem (the delivery is renamed)")
    write_json(ctx.raw_root / "plan.json", plan)
    results = {}
    for name in item_names(plan):
        if items[name].get("reuse"):  # redress mode, --reuse-parent: the batch's frame, nothing to launch
            results[name] = "reused"
            continue
        results[name] = run_item(items[name], ctx)
        if results[name] == "tmp_low":
            break
    ctx.log("run: " + ", ".join(f"{name} {result}" for name, result in results.items()))
    if any(results.get(name) not in ("accepted", "reused") for name in item_names(plan)):
        return EXIT_INCOMPLETE
    try:
        deliver = build_delivery(plan, ctx)
    except Refused:
        raise  # already a neutral refusal (the pose check, the sealed-word scan): main_with prints it
    except Exception as exc:  # noqa: BLE001 (a Defect of an accepted launch's frames, an unreadable file: nothing is delivered)
        where = _write_traceback(ctx.raw_root, exc)  # the traceback goes to a file under raw, the log names only the type
        ctx.log(f"run: no delivery: error ({type(exc).__name__}); traceback in {where}; the accepted launches are kept")
        return EXIT_INCOMPLETE
    ctx.log(f"run: delivered: {deliver}")
    return 0


# --- command line ----------------------------------------------------------------------------------------
def _log_to(path: Path) -> Any:
    def log(message: str) -> None:
        line = f"{now().isoformat(timespec='seconds')} wp10_fig2: {message}"
        _say(line)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    return log


def _redress(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "redress", False))


def _raw_root(args: argparse.Namespace) -> Path:
    return RAW_ROOT_REDRESS if _redress(args) else RAW_ROOT


def _deliver_root(args: argparse.Namespace) -> Path:
    return DELIVER_ROOT_REDRESS if _redress(args) else DELIVER_ROOT


def _plan_dir(out_dir: str | None, root: Path = RAW_ROOT) -> Path:
    """Where plan.json goes: ``root`` (the mode's raw root), or ``--out-dir`` when it is ``root`` or below it (compared as
    ``wp10_render.cmd_compare`` does: absolute, links resolved); Refused otherwise."""
    if not out_dir:
        return root
    out = Path(os.path.abspath(out_dir))
    if os.path.commonpath([os.path.realpath(root), os.path.realpath(out)]) != os.path.realpath(root):
        raise Refused(f"--out-dir {out} is not below {root}")
    return out


def cmd_plan(args: argparse.Namespace, inputs: Inputs) -> int:
    out = _plan_dir(args.out_dir, _raw_root(args))
    plan = build_plan(inputs)
    write_json(out / "plan.json", plan)
    for line in plan_lines(plan):
        _say(line)
    _say(f"plan: {len(plan['items'])} launches, {len(plan['stops'])} stops: {out / 'plan.json'}")
    return EXIT_INCOMPLETE if plan["stops"] else 0


def cmd_run(args: argparse.Namespace, inputs: Inputs) -> int:
    uv = shutil.which("uv")
    if uv is None:
        raise Refused("uv is not on PATH")
    raw_root, deliver_root = _raw_root(args), _deliver_root(args)
    raw_root.mkdir(parents=True, exist_ok=True)
    with _driver_lock(raw_root):
        plan = build_plan(inputs)
        ctx = Context(raw_root=raw_root, deliver_root=deliver_root, launcher=launch, uv=uv, size=FRAME_SIZE, log=_log_to(raw_root / LOG_NAME))

        def stop(signum: int, frame: Any) -> None:
            raise Stopped(signum)

        previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
        try:
            return run(plan, ctx)
        except Stopped as exc:
            ctx.log(f"stopped by signal {exc.signum}; the launch in progress is judged from its artefacts next time")
            return 128 + exc.signum
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def _add_redress_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--redress", action="store_true",
        help=f"the A02 appearance (Task 19, PM R297/R304): the v4 redress capture worktree, --redress-record and --redress-layers on "
        f"every launch; raw {RAW_ROOT_REDRESS}, delivery {DELIVER_ROOT_REDRESS}; the (d) parent frame is rendered again (item p)",
    )
    parser.add_argument(
        "--redress-layers", type=parse_redress_layers, default=None, metavar="NAME[,NAME...]",
        help="with --redress: the layers kept (default " + ",".join(REDRESS_LAYERS_DEFAULT) + ")",
    )
    parser.add_argument(
        "--reuse-parent", action="store_true",
        help="with --redress: no launch for the (d) parent frame; the redress batch's own top_first.png of that run when it is "
        "the same drawing (sha256, layers, template, box and pose check checked; a stop otherwise)",
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="apply the rules read only and write plan.json")
    plan.add_argument("--out-dir", default=None, help=f"where plan.json goes: the raw root ({RAW_ROOT}, redress: {RAW_ROOT_REDRESS}) or below it")
    _add_redress_options(plan)
    _add_redress_options(sub.add_parser("run", help="the launches and the delivery (the controller's)"))
    return parser


def main_with(argv: list[str] | None, inputs: Inputs) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.redress and (args.redress_layers is not None or args.reuse_parent):
        parser.error("--redress-layers and --reuse-parent need --redress")
    if args.redress:
        layers = tuple(args.redress_layers or REDRESS_LAYERS_DEFAULT)
        inputs = dataclasses.replace(inputs, capture=inputs.redress_capture, redress_layers=layers, reuse_parent=args.reuse_parent)
    try:
        return {"plan": cmd_plan, "run": cmd_run}[args.command](args, inputs)
    except Refused as exc:
        _say(f"wp10_fig2: refused: {exc}")
        return EXIT_REFUSED


def main(argv: list[str] | None = None) -> int:
    return main_with(argv, Inputs())


if __name__ == "__main__":
    sys.exit(main())
