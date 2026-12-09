"""WP10 expert-review frames: the driver (plan, run, finalize-failed), the replay check (compare) and brightness.

Video lane, PM R194 / R199 / R213 / R222 / R236; plan ``2026-11-12-wp10-frames`` Tasks 3, 6, 8, 11 and 17. Run from this clone's
root in the video venv (the replays themselves run under the old repository's worktree venvs). Since PM R222 (Lane D
addendum 3 and 3a) the frames are a kinematic playback of the ARCHIVED telemetry, not a re-simulation (see
"Kinematic playback" below):

    uv run python -m video.wp10_render plan --request-sha256 <sha256> --top-first-index {0,1} [--request JSON] \\
        [--redress [--redress-layers NAME[,NAME...]]]
    uv run python -m video.wp10_render run --request-sha256 <sha256> --top-first-index {0,1} [--request JSON] \\
        [--only RUN_ID ...] [--baseline] [--redress [--redress-layers NAME[,NAME...]]]
    uv run python -m video.wp10_render finalize-failed RUN_ID --reason TEXT [--redress]
    uv run python -m video.wp10_render compare <evidence dir A> <evidence dir B> --out <RAW_ROOT>/<...>.json
    uv run python -m video.wp10_render brightness RUN_ID [--attempt aN] [--redress]

``plan``: reads Lane D's request (``REQUEST_PATH``; refused unless its sha256 is ``--request-sha256``)
and, per entry: the source by the evidence directory's prefix (``SOURCES``: benchmark, site, WP1
parent), the capture worktree and its capture-patch base, the frozen worktree, the record
(``<evidence_dir>/../../record.json`` for old runs; its existence is checked, it is never opened),
the job seed (the evidence's ``job.json``, whose sha256 must be the request's), the follow index
k* (the capture time nearest ``t_star_s``, the earlier on a tie; a t* outside the grid is flagged),
the top_first index (``--top-first-index``, required; Lane D addendum 2 section 1: 0), the clip: the
capture indices with t_k in (ws, ws + 8] (addendum 1 section 2), which must be exactly 200 and lie
in 0..749, and the top camera's box (``top_bounds``, addendum 2 section 2, from the archived
``telemetry/actors.csv`` and ``build_manifest.json`` only), and the sample check of addendum 3a
(``playback_samples``: every (actor_id, part_id) of the archived ``telemetry/actors.csv`` and
``telemetry/rotations.csv`` has a row in each file at every capture time, the row whose ``t`` equals t_k; the first
missing (part, k) flags the entry ``telemetry_sample_missing``, a (t, actor_id, part_id) listed twice in either file
``telemetry_duplicate_row`` (never resolved by taking one row), an unreadable file ``telemetry_unreadable``), and the water
surfaces of Round 4 (PM R236 (b), Lane D addendum 4; the height is addendum 5's: ``water_surfaces``,
``video.frames.water_surfaces`` applied to the archived ``build_manifest.json`` ``as_built``, the scene the hazard
episode builds: every hazard of kind water, its polygon as given, y = surface_y_m + ``WATER_OFFSET_M`` = surface_y_m -
0.005, i.e. 0.005 m BELOW the declared surface; ``[]`` for a run without water, the flag
``water_surfaces_unavailable`` when the rule refuses the manifest). ``plan`` prints each water run's hazard ids and the
count and ids of the runs with water (also ``with_water`` in plan.json: Lane D lists 19 of the 102). Capture grid: t_k = (k + 1) x 0.04 s,
k = 0..749; decimal arithmetic throughout (the request is parsed with ``Decimal``). An entry that
breaks a rule is flagged and not run (no silent fix). ``plan`` and ``run`` refuse (exit 2, before any
launch) unless every capture worktree is clean (no tracked file differs) at its pinned commit
(``Source.pin``: the reviewed capture code with Tasks 4, 7 and 10's C#; Task 5 review m6); the check is recorded in
plan.json (``capture_worktrees``). The plan is written to ``RAW_ROOT/plan.json``; exit 0, or 4 when an
entry is flagged.

``run``: one entry after another (``--only``: these run ids), each in ``RAW_ROOT/<run_id>/``:

* a deliverable directory that is complete for this plan is skipped; one holding only
  ``FAILED.txt`` is final and skipped; one that is not complete for this plan but is final anyway (its frames.json has
  ``screen_marks``, or ``redress_layers`` that the plan does not ask for: see "Round-7 layout" below) is logged ``flagged``, not
  run, and left alone (no rebuild, no replace, no launch, no baseline); an exhausted run is skipped (it waits for ``finalize-failed``);
  an accepted attempt already recorded (e.g. after a new ``--top-first-index``) is turned into the
  deliverable again without a launch;
* otherwise attempts a<n> (n = 1..5, numbering continues after earlier ones): ``wp10_lockrun.py``
  (the old worktree's venv python; one lockrun call per launch, the worker lock is never taken
  otherwise) running ``uv run --project <worktree> --frozen python video/replay_v3.py --wp10
  --capture-patch-base <base> --camera top=top_down_fit:all --camera follow=follow:<k*>
  --capture-episodes hazard --camera-bounds top=cx,cy,cz,sx,sy,sz --playback --water-surfaces (--record R --execution N
  --expect-evidence-dir <evidence_dir> | --evidence-job DIR --run-id ID) --seed <job seed> --out
  RAW_ROOT/<run_id>/a<n>``; its output goes to ``RAW_ROOT/<run_id>/a<n>.log``.
* What happened is read from the artefacts, never from lockrun's exit code (final review I2): a
  launch happened iff ``a<n>/evidence/job.json`` exists (replay_v3 writes it just before the suite
  starts). A launch is accepted when replay_v3's sealed closing line in ``a<n>.log`` says ``wp10
  complete`` for ``a<n>/replay.json`` and the frames the deliverable needs are there (a lockrun failure
  after a complete replay keeps the replay); otherwise it is incomplete, one of the at most five
  launches, and ``attempts.json`` records its neutral infrastructure reasons (``infra_reasons``, PM
  R213: only what the artefacts show; ``UNKNOWN_REASON`` when they show nothing). No ``job.json``: not a launch, its number used again (what it left is moved to
  ``RAW_ROOT/<run_id>/not-launched/``). lockrun's 97 (/tmp low, no lock taken) then records nothing
  and stops the batch at once; anything else is a refusal (ruling C): recorded with replay_v3's own
  (sealed) refusal line and nothing else of the log, tried again by the next ``run``, the batch goes
  on; three refusals in a row stop it. An ``a<k>`` directory that ``attempts.json`` does not list (the
  driver stopped meanwhile) is judged the same way from its marker and closing line (complete:
  accepted; none: interrupted), else set aside.
* Five launches without acceptance: the run is ``exhausted`` in ``attempts.json``; no ``FAILED.txt``
  is written (final review I3). Two entries in a row that launched and ended without a deliverable (exhausted, a render
  defect, or a Defect of the accepted attempt's frames: the top camera's record, the playback, the overlays) stop the batch.
* ``--baseline`` (trial only): also one ``--wp10 --no-frames`` replay of the entry in the FROZEN
  worktree of its source, into ``RAW_ROOT/<run_id>/baseline/``, judged the same way (once: a
  complete or incomplete one is not repeated; one not launched is tried again by the next ``run``).

``finalize-failed RUN_ID --reason TEXT`` (PM R213, R222): writes ``DELIVER_ROOT/<run_id>/FAILED.txt`` after
the controller has looked, only for (1) a run in state ``render_defect`` (``attempts.json`` ``render_defect``: the
replay's telemetry is not the archived one within the tolerances; FAILED.txt names the part, the frame and the
differences), (2) an entry the plan flags ``telemetry_sample_missing`` or ``telemetry_duplicate_row`` (``RAW_ROOT/plan.json``
names the request; the entry is recomputed from it; FAILED.txt names the part and the frame without a sample, or the
repeated key), or (3) a run whose
``attempts.json`` shows exactly five launches, none accepted, each an infrastructure failure with its recorded
reasons (a refusal is never a launch and never qualifies), and not every one of them of unknown cause (then the
controller investigates first); FAILED.txt lists each launch's reasons. Each ends with ``TEXT`` (one line, no
sealed word).

Kinematic playback (PM R222). Every attempt runs ``--playback``: Unity places each telemetry part at its
archived pose every frame (no physics) and its own telemetry of the replay records those poses. When an attempt is
accepted, ``pose_check`` compares, for every (actor_id, part_id) of the archived telemetry and every capture time
t_k, the replay's ``telemetry/actors.csv`` and ``telemetry/rotations.csv`` rows with the archived ones (each position
coordinate within ``POSITION_TOL``; the archived quaternion normalised to unit length, sign-unified with the replayed
one, q and -q being one rotation, every component within ``QUATERNION_TOL``: Lane D addendum 3b; exact decimals).
Not within the tolerances: a render defect, no deliverable, ``attempts.json`` ``render_defect`` with the neutral reason (part, capture index, differences); the accepted attempt stays accepted
and is not repeated (a later ``run`` checks it again). The deliverable's ``replay_check.json`` (schema v2) holds
that check and the parts that follow their parent or are not drawn (from ``playback.json``); its ``frames.json``
adds ``rendering``, the alignment rule (addendum 3a), those two part lists and the limitations. The old v1
comparisons (``compare``) are no longer part of the deliverable.

Water surfaces (Round 4, Lane D addendum 4; the height, addendum 5: 0.005 m below surface_y_m). Every attempt passes
``--water-surfaces``: replay_v3 puts the rule's surfaces for the stored build_manifest.json into the job (``demo_frames.water_surfaces``) and the capture draws them (an
appearance layer: no collider, not in the telemetry) and records them in every camera's frames.json ``visual_overlays``;
replay_v3's frames check requires exactly the requested ones. The deliverable's frames.json always has ``visual_overlays``
(``[]`` for a run without water): per surface the hazard id, source, polygon, ``surface_y_m``, ``offset_m`` (-0.005),
``y_requested`` (surface_y_m + offset_m), ``y`` as drawn (float32), material, shader, colour, triangles, collider false,
in_telemetry false and ``physics`` ("no collider, not in telemetry"), copied from the top camera's record. A run with water also gets
``WATER_LIMITATION`` at the end of ``limitations``. An accepted attempt whose cameras' overlays are not the planned
surfaces is a Defect (nothing delivered, no relaunch), like a missing part list.

Redress mode (Round 7, PM R295, R296/R297/R299; ``plan --redress`` / ``run --redress [--redress-layers NAME[,NAME...]]``;
``finalize-failed`` and ``brightness`` take ``--redress`` for its roots). The placeholder humanoid and the scripted
pedestrian are drawn as Lane C's A02 mannequins (redress L1 and L2) and the gear on them (L3), every other redress layer being undone at
capture time. Only the runs whose archived telemetry has a humanoid (an actor ``humanoid`` with a ``torso`` part) or a
pedestrian (an actor ``pedestrian``) are planned (``telemetry_kinds``: 44 + 28 = 72 of the 102), each on its redress source
(``REDRESS_SOURCES``: ``Source.redress_record`` = the apply record of the redress of its base under ``REDRESS_APPLY_ROOT``:
Lane C's v1 rc3 and v2 site, and for the WP1 parents of the v4-frozen base the record ``video.redress record-wp1`` makes, the site
series applied there; ``base`` = the redress tip = the apply record's HEAD, ``worktree`` = the tip plus the capture commits, pinned like
``SOURCES``, ``frozen`` = the redress worktree itself, or for the v4 base the archived one: ``Source.frozen_redressed``). A run on
a base without a redress source is reported as "no redress base" (plan.json ``redress.no_redress_base``) and not planned (none
with the real sources); ``plan`` prints the runs per base and kind, and each base's redressed template. The layers kept are
``--redress-layers`` (default ``REDRESS_LAYERS_DEFAULT``: humanoid, pedestrian, gear_humanoid, gear_pedestrian, for every run:
a layer with nothing to draw changes nothing; the C# dependency rules are checked before anything runs and the list is kept
in the canonical order, which is how the capture records ``kept``); an attempt's replay_v3 command adds ``--redress-record R
--redress-layers L`` (a ``--baseline`` replay in a frozen redress worktree only ``--redress-record R``). The accepted
attempt's TOP and FOLLOW cameras must both have written ``redress_layers`` with ``kept`` = L and the six counts (replay_v3's
frames check; ``redress_record``: a Defect otherwise or when the two differ), which the deliverable's frames.json carries as
``redress_layers`` (absent in the delivered runs'), with ``redress_template`` (``sha256`` of the redressed template, ``origin``
``manifest`` or ``computed`` (the v4 base: Lane C's manifest has no value, the video lane computed it), ``base_sha256``) and, in
``limitations``, the sentence of each kind in the run's telemetry whose layer is kept (``REDRESS_LIMITATIONS``). Raw output
goes to ``REDRESS_RAW_ROOT`` and the deliverables to ``REDRESS_DELIVER_ROOT``, never over the delivered runs'.

Round-7 layout of the delivered tree (final review 3, I1). ``DELIVER_ROOT`` (``renders-raw``) no longer holds the first
deliveries: it now holds the round-7 deliverables, the 72 runs with a humanoid or a pedestrian drawn with the A02 appearance
(``redress_layers`` and ``redress_template`` in frames.json), and every run ringed by ``video.wp10_rings`` (``screen_marks``). They are
final. So ``run`` without ``--redress`` leaves such a directory alone (``final_deliverable_reason``: the plan of that run has no
layers, so a redress deliverable is not complete for it, and the old accepted attempt in ``RAW_ROOT`` would otherwise be turned into
the v1 pictures again, replacing it), and ``_publish`` refuses to move aside a directory whose frames.json has ``screen_marks``,
whatever calls it.

``RAW_ROOT/<run_id>/attempts.json`` records each launch (number, accepted / incomplete /
interrupted, its reasons, exit, times, paths), each refusal, the baseline, ``exhausted`` and
``finalized``. A deliverable is built in ``RAW_ROOT/<run_id>/deliverable.partial/`` (every frame
copied with its sha256 compared before and after the copy, and its size checked) and renamed to
``DELIVER_ROOT/<run_id>/`` (one filesystem); a directory it replaces is moved to
``RAW_ROOT/<run_id>/replaced-<time>/``. The deliverable holds exactly ``top_first.png``,
``top_tstar.png``, ``follow_tstar.png``, ``clip/frame_0000.png`` .. ``clip/frame_0199.png``,
``frames.json`` (with ``top_camera``: the box, orientation and final pose the top camera recorded,
addendum 2) and ``replay_check.json`` (Global Constraint 4). SIGTERM or SIGINT stops the driver: the
running lockrun is passed SIGTERM (it stops its child) and nothing final is written for that
attempt (its directory is judged from its artefacts next time). At the end a neutral summary is
logged: how many entries are accepted, still incomplete, refused, exhausted, not produced
(FAILED.txt), flagged, in error or not reached, and the run ids of all but the first. A driver
error in one entry logs only its type; the traceback goes to ``RAW_ROOT/<run_id>/driver-error-*.txt``.
Exit: 0 every selected entry has its deliverable; 5 the batch stopped early (three refusals in a
row, two entries in a row exhausted, with a render defect or with a Defect of the accepted attempt's frames, or lockrun
exit 97); 4 otherwise (an entry refused, still
incomplete, exhausted, not produced, flagged or in error); 2 the driver refused to start; 128 + N
stopped by signal N.

``compare``: the replay check's comparison of any two evidence directories, as JSON at ``--out``
(below ``RAW_ROOT``). ``brightness``: the mean R, G, B and Rec. 709 luma of the accepted attempt's
top frames 0 and 1 and its follow frame, and the frame-0 / frame-1 ratios (addendum 1 section 3),
printed and written to ``RAW_ROOT/<run_id>/brightness.json``.

Sealing (Global Constraint 1). The driver never opens a ``replay.json``: acceptance is replay_v3's
sealed closing line in ``--wp10`` mode (which never encodes the verdict comparison), the launch
marker and the frame files. From an archived evidence directory it reads only ``job.json`` (the
seed), ``build_manifest.json`` (``as_built`` hazard polygons, water surfaces and goal point), ``telemetry/actors.csv``,
``telemetry/rotations.csv``, ``contacts.jsonl`` and ``preroll_contacts.jsonl``, and looks up the
names of the evidence files replay_v3 checks; the record's path is handed to replay_v3. Of a launch
it reads only replay_v3's refusal or closing line in its log, the ``suite timeout:`` line replay_v3
writes into ``suite.stderr.log``, the per-camera ``frames.json`` and frame files, ``frames/hazard/playback.json``
(the capture's own record of the playback; no verdict in it), and the replayed
telemetry and contact files. Its log lines
carry only run ids, attempts, accepted / incomplete / refused, durations and paths; the
deliverables only the fields listed below.

The comparison of ``compare`` / ``compare_evidence`` (trial analysis; the deliverable's ``replay_check.json`` is
``pose_check``), per file, sides a and b:

* every file: ``present``, ``sha256`` of both sides and ``byte_identical``.
* ``telemetry/rotations.csv`` (any file with qx, qy, qz, qw): the quaternion sign rule
  (``QUATERNION_RULE``, final review m1) before the per-column figures; ``quaternion`` records the rule,
  the rows compared, the rows taken as -b and the largest quaternion distance.
* ``telemetry/actors.csv``, ``telemetry/rotations.csv``: rows are matched by the row key (frame,
  actor_id, part_id; a key seen again gets an occurrence number; by file line when a header lacks a
  key column); the columns other than the key that both headers have are compared cell by cell. A
  cell pair is numeric when both cells are finite decimal numbers; one that is not (NaN, empty,
  text on either side) is compared as text. Per column: the largest absolute difference over its
  numeric cell pairs (exact decimal, written as a float), the number of matched rows whose numeric
  values differ, and the number of differing cell pairs that are not numeric on both sides. A column
  with at least one numeric cell pair is listed under ``numeric_columns``, any other under
  ``non_numeric_columns``; ``non_numeric_cells_differing`` totals the differing non-numeric cell
  pairs of all columns. Also the row counts, the rows and columns only on one side, whether the
  headers and the row order are equal, and the first difference: walking side a's rows in file
  order, the first row missing from b or with a differing cell (first such column in header order),
  else the first row of b missing from a; with the key, both file line numbers (the header is line
  1), the column and both values.
* ``contacts.jsonl`` (rows ``"type": "contact"``) and ``preroll_contacts.jsonl`` (rows
  ``"type": "preroll_begin"``), as ``ContactLoggerV3`` writes them: a contact pair is the unordered
  pair of the row's two parts, ``actor_a/part_a`` and ``actor_b/part_b`` sorted by code point and
  joined by ``|`` (the C# logger's own unordered key). The pair set is every pair of those rows. A
  pair's first-contact time is the ``t`` of its first begin row (``event`` ``begin``; every preroll row
  is one). The first-contact order is the sequence of the pairs that have a begin row, sorted by
  first-contact time, a tie (the same physics step) by pair name, a pair without a numeric ``t``
  last (by name): Unity's callback order within a step does not count. ``first_contact_order_equal``
  compares the two sequences of pairs only, not their times (a pair on one side only makes them
  differ as well); ``first_divergence`` is the first position where they differ, with each side's
  pair there and its time. The times are reported apart: over the pairs with a first-contact time
  on both sides, how many, the largest absolute difference and its pair (a tie: the earlier one in
  side a's order; no pair when the largest is 0). Also line counts, unparsed lines, rows, pairs,
  whether the pair sets are equal and the pairs only on one side.
"""

from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager, redirect_stderr
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Final

from video.frames import (
    BOUNDS_EXPLICIT, CAMERA_FRAMINGS, FRAME_FILE, FRAME_SIZE, OVERLAYS_KEY, PLAYBACK_KEYS, PLAYBACK_TELEMETRY,
    REDRESS_LAYER_NAMES, REDRESS_LAYERS_KEY, SCREEN_MARKS_KEY, WATER_OFFSET_M, camera_frames_report, check_redress_layers,
    expected_frame_count, file_sha256, manifest_water_surfaces, overlay_problems, png_size, read_playback,
    redress_layer_unknown_keys, redress_layers_problems,
)  # fmt: skip
from video.replay_common import (
    EXIT_INCOMPLETE, EXIT_REFUSED, GitError, Refused, require_under_raw, run_git, write_json,
)  # fmt: skip
from video.replay_launches import now
# replay_v3's --run-id rule, and the worker lock's token rule (the old repo's worker_lock._TOKEN, at most 80
# characters): plan flags a run id whose longest lock purpose (``baseline_purpose``) breaks it.
from video.replay_v3 import LOCK_TOKEN, RUN_ID, TRACEBACK_NAME, evidence_presence, parse_redress_layers
from video.replay_v3 import parse_args as replay_parse_args

REQUEST_PATH: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp10/render-request/wp10_render_request.json")
RAW_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/raw/wp10")
DELIVER_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp10/renders-raw")
# Round 7 (redress mode): the same layout beside the delivered runs', never inside it
REDRESS_RAW_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/raw/wp10-redress")
REDRESS_DELIVER_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp10/renders-redress")
REDRESS_APPLY_ROOT: Final = Path("/mnt/cold/scenelab-isarc27/video/raw/redress")  # v<N>/apply-<target>.json
CLONE_ROOT: Final = Path(__file__).resolve().parents[1]
OLD_REPO: Final = Path.home() / "Dev" / "projects" / "SceneLab-video"

PLAN_SCHEMA: Final = "video-wp10-plan/v1"
FRAMES_SCHEMA: Final = "video-wp10-frames/v1"
CHECK_SCHEMA: Final = "video-wp10-replay-check/v2"  # v2 (Task 8, PM R222): the pose check replaces the v1 files
COMPARE_SCHEMA: Final = "video-wp10-evidence-compare/v1"
BRIGHTNESS_SCHEMA: Final = "video-wp10-brightness/v1"
ATTEMPTS_SCHEMA: Final = "video-wp10-attempts/v1"

FPS: Final = 25
CAPTURE_STEP: Final = Decimal("0.04")  # t_k = (k + 1) x 0.04 s
CAPTURE_COUNT: Final = expected_frame_count(FPS)  # 750: k = 0..749
CLIP_SECONDS: Final = Decimal(8)
CLIP_FRAMES: Final = 200
MAX_ATTEMPTS: Final = 5  # R199
EXPECT_MIN: Final = "10"  # lockrun's calendar row: expected minutes
EXIT_TMP_LOW: Final = 97  # wp10_lockrun: /tmp below 1.5 GiB, the worker lock was not taken
EXIT_STOPPED_EARLY: Final = 5  # run: the batch stopped early (ruling C)
MAX_REFUSALS_IN_A_ROW: Final = 3  # ruling C: three refusals in a row stop the batch
REFUSAL_LINE: Final = "replay_v3: refused:"  # replay_v3's own refusal line (sealed in --wp10 mode)
# replay_v3's one closing line per launch in --wp10 mode (sealed, ``replay_v3._wp10_status``): "replay_v3: wp10
# complete|incomplete: <out>/replay.json"; after an unexpected error "replay_v3: wp10 incomplete: <out>/<traceback
# file>", which names the file even when it could not be written (``replay_v3._sealed_error``)
CLOSING_LINE: Final = re.compile(r"replay_v3: wp10 (complete|incomplete): (.*)")
# the neutral reasons of an incomplete launch (PM R213) that are not derived from a counted artefact
NO_CLOSING_REASON: Final = "no replay_v3 closing line in the launch's log"
INTERRUPTED_REASON: Final = (
    "launch started (evidence/job.json written), not recorded by the driver, no replay_v3 closing line in its log"
)
UNKNOWN_REASON: Final = "replay_v3 closed the launch as incomplete; no cause in the artefacts the driver reads"
LAUNCH_MARKER: Final = Path("evidence") / "job.json"  # replay_v3 writes it just before the suite starts
# final review I3, Task 9, final review 2 m3: two entries in a row without a deliverable after a launch (exhausted, a
# render defect or a Defect) stop the batch
MAX_NO_DELIVERABLE_IN_A_ROW: Final = 2
BOUNDS_MARGIN_M: Final = Decimal(1)  # Lane D addendum 2: 1 m on each side, in x and z
TOP_CAMERA_KEYS: Final = (  # Task 4's top-camera frames.json keys, copied into the deliverable's frames.json
    "bounds_center", "bounds_size", "bounds_source", "orientation", "image_right_axis", "image_up_axis",
    "position", "rotation", "distance_m", "far_clip_m",
)  # fmt: skip
BOUNDS_TOLERANCE_M: Final = Decimal("0.001")  # the camera's recorded box (float32) against the requested one
# Global Constraint 1's verdict words: never in a FAILED.txt reason (finalize-failed) or anything delivered
SEALED_WORDS: Final = re.compile(r"pass|outcome|verdict|match|status|predicate|compile_fidelity|control_|majority", re.I)
EPISODE: Final = "hazard"
TOP: Final = "top"
FOLLOW: Final = "follow"
LOG_NAME: Final = "wp10_render.log"
LOCK_NAME: Final = ".wp10_render.lock"
FAILED_NAME: Final = "FAILED.txt"
ATTEMPT_DIR: Final = re.compile(r"a([1-9][0-9]*)")
ROW_KEY: Final = ("frame", "actor_id", "part_id")
TELEMETRY_FILES: Final = ("telemetry/actors.csv", "telemetry/rotations.csv")
CONTACT_FILES: Final = {"contacts.jsonl": "contact", "preroll_contacts.jsonl": "preroll_begin"}
QUATERNION: Final = ("qx", "qy", "qz", "qw")
QUATERNION_RULE: Final = (
    "qx, qy, qz, qw are one unit quaternion per row, and q and -q are the same rotation: in every row found on "
    "both sides whose four cells are numbers on both sides, b is taken as b or -b, whichever is nearer to a (Euclidean "
    "distance over the four components; a tie keeps b), and the four columns' figures use that b; "
    "rows_sign_flipped counts the rows taken as -b; max_distance is the largest min(|a - b|, |a + b|) over "
    "those rows (final review m1)"
)
REC709: Final = (0.2126, 0.7152, 0.0722)
# Kinematic playback of the archived telemetry (PM R222; Lane D addendum 3 and 3a)
RENDERING: Final = "kinematic playback of the archived telemetry (actors.csv, rotations.csv); no physics"


def _fixed(value: Decimal) -> str:
    """A plain decimal without trailing zeros (2.000000 -> 2): what ``--camera-bounds`` gets, and the tolerances and
    times in the rule texts (0.00001)."""
    return format(value.normalize(), "f")


def alignment_rule(first_t: Decimal) -> str:
    """The alignment rule (addendum 3a) as written into a run's frames.json; ``first_t`` is the first time of that
    run's archived telemetry (it differs per run, e.g. -2.16 or -2.06)."""
    return (
        "The pose drawn in capture frame k is the row of the archived telemetry (telemetry/actors.csv: position; "
        "telemetry/rotations.csv: orientation) whose t equals t_k = (k + 1) x 0.04 s, compared as exact decimal "
        "numbers (the file writes t as text such as 0.04 or 30). There is no interpolation and no earlier row is "
        "held. A part with no row at some t_k makes the run a render defect (the run is not rendered; the part and "
        f"the frame are named). This run's telemetry starts at {_fixed(first_t)} s"
        + (" (the pre-roll, t < 0)" if first_t < 0 else "")
        + "; the frames are t_k = 0.04 .. 30.00 s only, the pre-roll is not rendered (Lane D addendum 3, section 3a)"
    )


LIMITATIONS: Final = (
    "Only the parts the telemetry lists are placed from it. A part the telemetry does not list moves rigidly with "
    "its parent object, keeping its built pose relative to the parent, so any motion of such a part relative to its "
    "parent is not drawn; parts_following_parent lists the scene parts that move with their parent. A telemetry "
    "part that the built scene does not have is not drawn and is listed in parts_not_drawn"
)
# Round 4 (PM R236 (b), Lane D addendum 4, section 3): the water surface layer. Added to ``limitations`` of the runs that
# have water; the surfaces themselves are frames.json ``visual_overlays``. The sentence was Lane D's verbatim; with
# addendum 5 (the water 0.005 m below surface_y_m) it says so, in the controller's wording (Task 12 fix round 1).
WATER_LIMITATION: Final = (
    "The water surface is an appearance layer drawn from the as-built water polygon 5 mm below the declared surface "
    "height (so that a bridge deck at that height stays visible); it takes no part in physics, and its colour and "
    "height are set by the rendering rule, not by the simulation. The archived scene draws only the pit, not a water "
    "surface."
)
WATER_PHYSICS: Final = "no collider, not in telemetry"  # written into every overlay of the deliverable


# Round 7 (PM R295, R296/R299): one sentence per kind of run whose placeholder is drawn as Lane C's A02 mannequin. The kind
# is what the archived telemetry has (``telemetry_kinds``), the layer of the same name is what draws it.
REDRESS_LIMITATIONS: Final = {
    "humanoid": (
        "The simulator's placeholder humanoid is drawn as a display-only articulated mannequin (Unity Starter Assets A02) "
        "posed from its 15 physics links each frame; its collision shapes and poses are those of the simulation."
    ),
    "pedestrian": (
        "The scripted pedestrian is drawn as a display-only mannequin (Unity Starter Assets A02) whose root position and "
        "heading follow the archived telemetry each frame; its walking limb motion is added for display and is not simulated."
    ),
}
REDRESS_KINDS: Final = tuple(REDRESS_LIMITATIONS)
REDRESS_LAYERS_DEFAULT: Final = REDRESS_LAYER_NAMES  # humanoid, pedestrian, gear_humanoid, gear_pedestrian


def limitations_text(water: bool, kinds: Sequence[str] = ()) -> str:
    """frames.json ``limitations``: the generic text, and after it, for a run with water the water sentence, then the
    sentence of each of ``kinds`` (``redress_limitation_kinds``) in the order given."""
    sentences = [*([WATER_LIMITATION] if water else []), *(REDRESS_LIMITATIONS[kind] for kind in kinds)]
    return f"{LIMITATIONS}. " + " ".join(sentences) if sentences else LIMITATIONS


def redress_limitation_kinds(entry: Mapping[str, Any]) -> list[str]:
    """The kinds of ``entry`` whose sentence goes into its limitations: the kinds the telemetry has (``redress_kinds``) whose
    own layer (the one of the same name) is kept. ``[]`` for an entry that is not a redress one."""
    layers = entry.get("redress_layers") or []
    return [kind for kind in entry.get("redress_kinds") or [] if kind in layers]


# The two tolerances of the pose check (Lane D addendum 3, section 3). The ONLY place their values are written: the
# rule texts, the check and replay_check.json (``pose_check.tolerances``) all read these.
POSITION_TOL: Final = Decimal("0.00001")  # metres: the largest distance between archived and replayed position
# the largest component difference between the normalised archived quaternion and the sign-unified replayed one
# (Lane D addendum 3, section 3b: the archive writes 5 decimals, the last one is 1e-5)
QUATERNION_TOL: Final = Decimal("0.00001")
RENDER_FLAGS: Final = ("telemetry_sample_missing", "telemetry_duplicate_row")  # plan flags that are render defects
POSE_FILES: Final = {  # telemetry file -> (what it holds, the columns that are the pose)
    "telemetry/actors.csv": ("position", ("pose_x", "pose_y", "pose_z")),
    "telemetry/rotations.csv": ("quaternion", QUATERNION),
}
POSE_RULES: Final = {
    "capture_times": "t_k = (k + 1) x 0.04 s, k = 0..749; a row is the one whose t equals t_k as a decimal number "
    "(the files write t as text, e.g. 0.04, 30), for every (actor_id, part_id) of the archived telemetry",
    "position": "each of pose_x, pose_y, pose_z of the replayed row differs from the archived row by at most "
    f"{_fixed(POSITION_TOL)} m",
    "duplicate_rows": "a (t, actor_id, part_id) listed twice in either telemetry file is a defect, never resolved",
    "quaternion": "archived quaternion normalised, sign-unified, component-wise at most "
    f"{_fixed(QUATERNION_TOL)}: the archived (qx, qy, qz, qw) is scaled to unit length, the replayed row is "
    "taken with the sign nearer to it (q and -q are one rotation), and each of the four component differences "
    "is compared (Lane D addendum 3, section 3b)",
}

FRAMING_RULES: Final = {
    "top_down_fit": (
        "top_down_fit with explicit bounds (Lane D addendum 2, section 2): the box is the union of every "
        "telemetry/actors.csv position of role dynamic_actor at t >= 0 (x, y, z), every as_built hazard "
        "polygon of build_manifest.json (x, z) and as_built.goal_point (x, z), widened by 1 m on each side in "
        "x and z; its y range runs from min(0, the lowest of those telemetry y) to the highest, not widened. "
        "The camera looks straight down at the box's centre from the smallest distance (at least 1.5 m) that "
        "keeps all eight corners in frame with a 0.9 margin at a 40 degree vertical field of view, the "
        "image's horizontal axis along the box's longer horizontal side (a tie: world +x to the right); fixed "
        "for the episode. top_camera gives the box, the orientation and the pose the camera used"
    ),
    "follow": (
        "follow: the subject is the actor or robot with the smallest entity id; with d = max(6 m, 5 x its "
        "largest bounds extent) the camera sits at (x + 0.55 d, y0 + 0.45 d, z - 0.8 d) and looks at "
        "(x, y0, z + 0.25 d), where (x, z) follow the subject's centre and y0 is its height at the start "
        "(DemoFramingV3.Follow)"
    ),
    "static_fit_no_subject": (
        "static_fit_no_subject: no actor or robot to follow; a fixed oblique camera fitted to the bounds "
        "of every scene entity outside the shell, view direction (1, 0.5, -0.45), 40 degree vertical "
        "field of view, 0.9 margin (DemoFramingV3.Fit)"
    ),
}


class Stopped(BaseException):
    """SIGTERM / SIGINT while running: nothing final is written for the attempt in progress."""

    def __init__(self, signum: int) -> None:
        super().__init__(f"signal {signum}")
        self.signum = signum


@dataclass(frozen=True)
class Source:
    """Where a run's evidence lives and which worktrees replay it."""

    name: str
    prefix: str  # the evidence directory's prefix, ending in "/"
    population: str  # the request's population for this source
    worktree: Path  # the capture-patched copy
    base: str  # its capture-patch base commit
    frozen: Path  # the frozen worktree (--baseline)
    pin: str  # the capture worktree's HEAD the batch runs (Task 5 review m6: Task 4's, Task 7's and Task 10's C# in place)
    # redress mode only (Round 7): Lane C's apply record of this source's redress (``video.redress apply``); ``base`` is then
    # the redress tip (the apply record's HEAD), ``worktree`` the redress tip plus the capture commits, ``frozen`` the
    # redress worktree itself (the ``--baseline`` replay)
    redress_record: Path | None = None
    # redress mode: whether ``frozen`` is the redress worktree itself (so its ``--baseline`` replay takes ``--redress-record``);
    # the v4 base has no redress-only worktree, its frozen worktree is the archived one
    frozen_redressed: bool = True


SOURCES: tuple[Source, ...] = (
    Source(
        "benchmark", "/data/scenelab-stage31/runs/benchmark/", "old_run",
        OLD_REPO / "wp10-rc3", "aacb7a9636bc293e814bcfeaf690f107b11ea83c", OLD_REPO / "rc3",
        "f2002bb7fb3849e6fca3a7893e31e3fb78506e08",
    ),
    Source(
        "site", "/mnt/cold/scenelab-isarc27/site/", "old_run",
        OLD_REPO / "wp10-site", "002a0e581220112ee14cf29c18e9beaf13871b2d", OLD_REPO / "site",
        "21c4e469e7013af61b518a1d52834d2eca8c6196",
    ),
    Source(
        "parent", "/mnt/cold/scenelab-isarc27/v4/wp1-mutation/", "wp1_parent",
        OLD_REPO / "wp10-wp1", "ad5085f545745818b2d85d644a732ad4982c9b79", OLD_REPO / "wp1-frozen",
        "3765e6713d8cef5dd3be5e449265a64a699633cd",
    ),
)  # fmt: skip


# Round 7 (PM R295, R299): the redress capture worktrees (video/wp10-cam-redress-rc3: Lane C's v1 rc3 tip + the capture
# commits; video/wp10-cam-redress-site: the v2 site tip + the capture commits; video/wp10-cam-redress-wp1: the v2 site series
# applied on the v4-frozen base by ``git am --3way`` + the capture commits, its apply record made by ``video.redress
# record-wp1``). Pins as above: the controller updates them with the C# commits (Task 18: 0a9a3355, 4367aad2, 7ec27980).
REDRESS_SOURCES: tuple[Source, ...] = (
    Source(
        "benchmark", "/data/scenelab-stage31/runs/benchmark/", "old_run",
        OLD_REPO / "wp10-redress-rc3", "3af211e55d6c3039bb8324b24fa01710200f7bc4", OLD_REPO / "redress-v1-rc3",
        "0a9a3355b14c9e73534eba6deba9f2dbf2d6a012", REDRESS_APPLY_ROOT / "v1" / "apply-rc3.json",
    ),
    Source(
        "site", "/mnt/cold/scenelab-isarc27/site/", "old_run",
        OLD_REPO / "wp10-redress-site", "ac829adca4d487e5bbcc4d7d21354dd4313d05b6", OLD_REPO / "redress-v2-site",
        "4367aad2d4ef801c825e2c5c73763a69d53fffb2", REDRESS_APPLY_ROOT / "v2" / "apply-site.json",
    ),
    Source(
        "parent", "/mnt/cold/scenelab-isarc27/v4/wp1-mutation/", "wp1_parent",
        OLD_REPO / "wp10-redress-wp1", "e3ddc30b8ef1c1abee751a3a5a4075430a5720a2", OLD_REPO / "wp1-frozen",
        "7ec27980a78f46897a44b443ea9e9904562886ea", REDRESS_APPLY_ROOT / "v2" / "apply-wp1.json", False,
    ),
)  # fmt: skip


def capture_pin(worktree: Path | str, pin: str) -> dict[str, Any]:
    """The capture worktree against its pinned commit (read only: ``git rev-parse HEAD`` and ``git status
    --porcelain --untracked-files=no``): ``{worktree, pin, head, clean, problem}``; ``problem`` is None
    when HEAD is the pin and no tracked file differs from it."""
    record: dict[str, Any] = {"worktree": str(worktree), "pin": pin, "head": None, "clean": None, "problem": None}
    try:
        record["head"] = run_git(Path(worktree), "rev-parse", "HEAD")
        record["clean"] = run_git(Path(worktree), "status", "--porcelain", "--untracked-files=no") == ""
    except (GitError, OSError) as exc:
        record["problem"] = f"{worktree}: git cannot read it ({type(exc).__name__})"
        return record
    if record["head"] != pin:
        record["problem"] = f"{worktree}: HEAD {record['head']} is not the pinned {pin}"
    elif not record["clean"]:
        record["problem"] = f"{worktree}: tracked files differ from HEAD"
    return record


def check_capture_pins(pairs: Iterable[tuple[str, str]]) -> dict[str, dict[str, Any]]:
    """Every capture worktree (path, pin) checked by ``capture_pin``; Refused, before anything runs,
    naming every one that is not clean at its pin."""
    records = {worktree: capture_pin(worktree, pin) for worktree, pin in sorted(set(pairs))}
    problems = [r["problem"] for r in records.values() if r["problem"]]
    if problems:
        raise Refused("the capture code is not the pinned one: " + "; ".join(problems))
    return records


# --- the capture grid ------------------------------------------------------------------------------
def capture_time(k: int) -> Decimal:
    """Episode time of capture index ``k``: (k + 1) x 0.04 s."""
    return (k + 1) * CAPTURE_STEP


def nearest_index(t: Decimal) -> int:
    """The capture index whose time is nearest ``t`` (k = 0..749), the earlier on a tie."""
    return min(range(CAPTURE_COUNT), key=lambda k: (abs(capture_time(k) - t), k))


def clip_indices(window_start: Decimal) -> list[int]:
    """Every integer k with t_k in (ws, ws + 8], not limited to 0..749 (the caller flags that)."""
    low = window_start / CAPTURE_STEP  # lo < k + 1 <= hi
    high = (window_start + CLIP_SECONDS) / CAPTURE_STEP
    return list(range(math.floor(low), math.floor(high)))


def _decimal(value: Any) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise ValueError(f"{value!r} is not a number")
    return Decimal(value)


# --- the archived telemetry at the capture times (Lane D addendum 3 and 3a) -------------------------------
@dataclass
class Samples:
    """The rows of one telemetry CSV at the capture times: ``rows[(actor_id, part_id)][t_k]`` is the raw cells of
    the pose columns; ``parts`` is every (actor_id, part_id) the file names at any time; ``duplicates`` every row
    (at ANY time, the pre-roll too) whose (t, actor_id, part_id) an earlier row of the file already has, in file
    order. A duplicate is a defect (never resolved by taking one of the rows); the first row is what ``rows`` holds."""

    rows: dict[tuple[str, str], dict[Decimal, tuple[str, ...]]] = field(default_factory=dict)
    parts: set[tuple[str, str]] = field(default_factory=set)
    duplicates: list[tuple[str, str, Decimal]] = field(default_factory=list)  # (actor_id, part_id, t) seen again


def read_samples(path: Path, columns: Sequence[str]) -> Samples:
    """``path`` (actors.csv or rotations.csv) at the capture times: a row is taken when the value of its ``t``
    equals some t_k exactly as a decimal number (the writer's ``t`` text is ``0.###``, e.g. 0.04, 30, and the archived
    and the replayed files come from the same writer; no tolerance and no float is involved). A repeated
    (t, actor_id, part_id) is recorded in ``duplicates``. OSError, UnicodeDecodeError or ValueError (a missing
    column)."""
    wanted = {capture_time(k) for k in range(CAPTURE_COUNT)}
    samples = Samples()
    seen: set[tuple[Decimal, str, str]] = set()
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        absent = [c for c in ("t", "actor_id", "part_id", *columns) if c not in (reader.fieldnames or [])]
        if absent:
            raise ValueError(f"{Path(path).name} lacks the columns {absent}")
        for row in reader:
            part = (row.get("actor_id") or "", row.get("part_id") or "")
            samples.parts.add(part)
            t = _number(row.get("t") or "")
            if t is None:
                continue
            if (t, *part) in seen:
                samples.duplicates.append((*part, t))
                continue
            seen.add((t, *part))
            if t in wanted:
                samples.rows.setdefault(part, {})[t] = tuple(row.get(c) or "" for c in columns)
    return samples


def playback_samples(evidence_dir: Path) -> dict[str, Any]:
    """Addendum 3a, at plan time: every (actor_id, part_id) of the archived ``telemetry/actors.csv`` and
    ``telemetry/rotations.csv`` must have a row at every t_k, k = 0..749, in each of the two files. Returns the
    number of parts, of missing samples and ``first_missing``: the smallest k at which a sample is missing, for the
    first part in (actor_id, part_id) order, the actors file before the rotations file (None: complete). Also the
    number of duplicated rows (a repeated (t, actor_id, part_id) in either file, at any time) and
    ``first_duplicate`` (file order). OSError, UnicodeDecodeError or ValueError when a file cannot be read."""
    evidence = Path(evidence_dir)
    tables = {name: read_samples(evidence / name, columns) for name, (_, columns) in POSE_FILES.items()}
    parts = sorted(set().union(*(table.parts for table in tables.values())))
    first = None
    missing = 0
    for k in range(CAPTURE_COUNT):
        t = capture_time(k)
        for actor, part in parts:
            for name, table in tables.items():
                if t not in table.rows.get((actor, part), {}):
                    missing += 1
                    first = first or {"actor_id": actor, "part_id": part, "file": name, "capture_index": k, "t": float(t)}
    duplicated = [(name, *dup) for name, table in tables.items() for dup in table.duplicates]
    return {
        "parts": len(parts), "capture_times": CAPTURE_COUNT, "samples_missing": missing, "first_missing": first,
        "duplicate_rows": len(duplicated),
        "first_duplicate": None if not duplicated else {
            "file": duplicated[0][0], "actor_id": duplicated[0][1], "part_id": duplicated[0][2], "t": float(duplicated[0][3]),
        },
    }  # fmt: skip


def sample_problem(first: Mapping[str, Any]) -> str:
    """Addendum 3a's reason for a part without a sample: the part, the frame and the file."""
    return (
        f"{first['actor_id']}/{first['part_id']} has no row at t = {_fmt(first['t'])} s "
        f"(capture index {first['capture_index']}) in {first['file']}"
    )


def duplicate_problem(first: Mapping[str, Any], side: str = "archived") -> str:
    """The reason for a repeated row: the key (t, actor_id, part_id) and the file."""
    return (
        f"{first['actor_id']}/{first['part_id']} has two rows at t = {_fmt(first['t'])} s "
        f"in the {side} {first['file']}"
    )


def _fmt(value: float) -> str:
    """A number in a reason: at most 9 significant digits, plain decimal."""
    return _fixed(Decimal(f"{value:.9g}"))


def first_telemetry_time(evidence_dir: Path) -> Decimal:
    """The first ``t`` of the archived ``telemetry/actors.csv`` (exact decimal; ValueError when it has none)."""
    with (Path(evidence_dir) / "telemetry" / "actors.csv").open(encoding="utf-8", newline="") as handle:
        times = [t for row in csv.DictReader(handle) if (t := _number(row.get("t") or "")) is not None]
    if not times:
        raise ValueError("telemetry/actors.csv has no row with a numeric t")
    return min(times)


def pose_check(archived: Path, replayed: Path) -> dict[str, Any]:
    """Addendum 3, section 3: the replay's own telemetry against the archived one at every capture time t_k,
    for every (actor_id, part_id) of the archived files. Position: each of pose_x, pose_y, pose_z of the
    two rows at most ``POSITION_TOL`` apart (the writer rounds each coordinate on its own). Orientation (addendum 3b): the archived (qx, qy, qz, qw)
    scaled to unit length, the replayed row with the sign nearer to it (q and -q are one rotation), every
    component difference at most ``QUATERNION_TOL``. Exact decimal arithmetic (the tolerances are the module
    constants; nothing else writes their values). A row missing on either side, a pose that is not a
    number, or a (t, actor_id, part_id) listed twice in either file (never resolved by taking one of the rows) is
    a violation. Records, per kind, the samples compared, the violations, the largest difference and
    where it is; the first violation (smallest k, then the part, then position before orientation); ``ok``
    (no violation) and a neutral ``reason`` when not ok. Reads only the two telemetry files of each directory."""
    archived, replayed = Path(archived), Path(replayed)
    check: dict[str, Any] = {
        "ok": True,
        "tolerances": {"position_m": float(POSITION_TOL), "quaternion_component": float(QUATERNION_TOL)},
        "rules": dict(POSE_RULES),
        "capture_times": CAPTURE_COUNT,
        "parts": {"archived": 0, "only_in_replay": 0},
        "replayed_unreadable": {},
        "duplicate_rows": {"archive": 0, "replay": 0},
        "files": {},
    }
    firsts: list[tuple[int, str, str, int, dict[str, Any]]] = []
    duplicates: list[dict[str, Any]] = []  # archive before replay, each in file order
    grid = {capture_time(k): k for k in range(CAPTURE_COUNT)}
    parts_archived: set[tuple[str, str]] = set()
    parts_replayed: set[tuple[str, str]] = set()
    for order, (name, (kind, columns)) in enumerate(POSE_FILES.items()):
        a = read_samples(archived / name, columns)
        try:
            b = read_samples(replayed / name, columns)
        except (OSError, UnicodeDecodeError, ValueError) as exc:  # no replayed row: every sample is a violation
            b, check["replayed_unreadable"][name] = Samples(), type(exc).__name__
        parts_archived |= a.parts
        parts_replayed |= b.parts
        for side, table in (("archive", a), ("replay", b)):
            check["duplicate_rows"][side] += len(table.duplicates)
            duplicates += [
                {"kind": "duplicate", "side": side, "file": name, "actor_id": actor, "part_id": part, "t": float(t),
                 "capture_index": grid.get(t), "problem": "duplicate_row", "abs_diff": None, "limit": None}
                for actor, part, t in table.duplicates[:1]
            ]  # fmt: skip
        stat, first = _compare_pose(kind, columns, a, b)
        stat["file"] = name
        check[kind] = stat
        check["files"][name] = {
            "archived_sha256": file_sha256(archived / name),
            "replayed_sha256": file_sha256(replayed / name) if (replayed / name).is_file() else None,
        }
        if first is not None:
            firsts.append((first["capture_index"], first["actor_id"], first["part_id"], order, first))
    check["parts"] = {"archived": len(parts_archived), "only_in_replay": len(parts_replayed - parts_archived)}
    duplicates.sort(key=lambda d: d["side"] != "archive")  # stable: the archive's first, then the replay's
    check["first_violation"] = (  # a repeated row makes the comparison ambiguous: it comes before any difference
        duplicates[0] if duplicates else min(firsts, key=lambda f: f[:4])[4] if firsts else None
    )
    check["ok"] = check["first_violation"] is None
    check["reason"] = None if check["ok"] else _defect_reason(check)
    return check


def _compare_pose(
    kind: str, columns: Sequence[str], a: Samples, b: Samples
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """One telemetry file's samples, archived ``a`` against replayed ``b`` (see ``pose_check``); ``columns`` are
    the pose columns, the names of the components."""
    limit = POSITION_TOL if kind == "position" else QUATERNION_TOL
    stat: dict[str, Any] = {
        "limit": float(limit), "samples_compared": 0, "violations": 0, "missing_in_archive": 0,
        "missing_in_replay": 0, "not_numbers": 0, "max_abs_diff": None, "max_abs_diff_at": None,
    }  # fmt: skip
    if kind == "quaternion":
        stat["samples_sign_flipped"] = 0
    first = None
    largest: Decimal | None = None
    ordered = sorted(a.parts)
    for k in range(CAPTURE_COUNT):
        t = capture_time(k)
        for part in ordered:
            where = {"kind": kind, "actor_id": part[0], "part_id": part[1], "capture_index": k, "t": float(t)}
            row_a, row_b = a.rows.get(part, {}).get(t), b.rows.get(part, {}).get(t)
            problem = None
            if row_a is None or row_b is None:
                problem = "missing_in_archive" if row_a is None else "missing_in_replay"
                stat[problem] += 1
            else:
                va, vb = [_number(c) for c in row_a], [_number(c) for c in row_b]
                if None in va or None in vb or (kind == "quaternion" and not any(va)):
                    problem = "not_a_number"
                    stat["not_numbers"] += 1
            if problem is not None:
                stat["violations"] += 1
                first = first or {**where, "problem": problem, "abs_diff": None, "limit": float(limit)}
                continue
            stat["samples_compared"] += 1
            if kind == "position":  # exact decimals, each coordinate on its own (the writer rounds each one)
                diffs = [abs(x - y) for x, y in zip(va, vb, strict=True)]  # type: ignore[operator]
            else:
                length = sum((x * x for x in va), Decimal(0)).sqrt()  # type: ignore[operator]
                unit = [x / length for x in va]  # type: ignore[operator]  # the archived row, scaled to length 1
                plus = sum(((x - y) ** 2 for x, y in zip(unit, vb, strict=True)), Decimal(0))  # type: ignore[operator]
                minus = sum(((x + y) ** 2 for x, y in zip(unit, vb, strict=True)), Decimal(0))  # type: ignore[operator]
                sign = -1 if minus < plus else 1
                stat["samples_sign_flipped"] += sign == -1
                diffs = [abs(x - sign * y) for x, y in zip(unit, vb, strict=True)]  # type: ignore[operator]
            diff = max(diffs)
            component = columns[diffs.index(diff)]
            if largest is None or diff > largest:
                largest = diff
                stat["max_abs_diff"] = float(diff)
                stat["max_abs_diff_at"] = {**where, "component": component} if diff > 0 else None
            if diff > limit:
                stat["violations"] += 1
                first = first or {
                    **where, "problem": "differs", "abs_diff": float(diff), "limit": float(limit), "component": component,
                }  # fmt: skip
    return stat, first


def _defect_reason(check: Mapping[str, Any]) -> str:
    """The neutral reason of a render defect (FAILED.txt, D section 3.5): the part, the frame and what differs,
    then the largest differences of the run."""
    v = check["first_violation"]
    if v["problem"] == "duplicate_row":
        return duplicate_problem(v, "archived" if v["side"] == "archive" else "replayed")
    what = {
        "missing_in_replay": "the replayed telemetry has no row for it",
        "missing_in_archive": "the archived telemetry has no row for it",
        "not_a_number": "a pose value is not a number (or the archived quaternion has length 0)",
    }.get(v["problem"])
    if what is None:
        unit = " m" if v["kind"] == "position" else ""
        what = (
            f"the replayed {'position' if v['kind'] == 'position' else 'rotation'} differs from the archived row by "
            f"{_fmt(v['abs_diff'])}{unit} in {v['component']} (limit {_fmt(v['limit'])}{unit})"
        )
    largest = [
        f"{label} {_fmt(check[kind]['max_abs_diff'])}{unit}"
        for kind, label, unit in (("position", "position", " m"), ("quaternion", "rotation component", ""))
        if check[kind]["max_abs_diff"] is not None
    ]
    return (
        f"{v['actor_id']}/{v['part_id']} at capture index {v['capture_index']} (t = {_fmt(v['t'])} s): {what}"
        + (f"; largest differences over the run: {', '.join(largest)}" if largest else "")
    )


# --- plan -------------------------------------------------------------------------------------------
def read_request(path: Path, sha256: str) -> dict[str, Any]:
    """The request, parsed with Decimal floats; Refused unless its bytes have sha256 ``sha256``."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise Refused(f"cannot read the request {path}: {exc}") from None
    actual = hashlib.sha256(data).hexdigest()
    if actual != sha256.strip().lower():
        raise Refused(f"the request {path} has sha256 {actual}, not --request-sha256 {sha256}")
    try:
        doc = json.loads(data.decode("utf-8"), parse_float=Decimal)
    except ValueError as exc:
        raise Refused(f"the request {path} is not JSON: {exc}") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise Refused(f"the request {path} has no list of entries")
    return doc


def _source_of(evidence_dir: Any, sources: Sequence[Source]) -> Source | None:
    if not isinstance(evidence_dir, str) or not os.path.isabs(evidence_dir):
        return None
    normal = os.path.normpath(evidence_dir) + "/"
    return next((s for s in sources if normal.startswith(s.prefix)), None)


def _job_seed(evidence_dir: str, requested: Any, flags: list[str]) -> int | None:
    """The job seed from ``<evidence_dir>/job.json`` (nothing else of it is used)."""
    try:
        data = (Path(evidence_dir) / "job.json").read_bytes()
        seed = json.loads(data.decode("utf-8")).get("seed")
    except (OSError, ValueError, AttributeError):
        flags.append("job_unreadable")
        return None
    if requested is None:
        flags.append("job_sha256_missing")
    elif hashlib.sha256(data).hexdigest() != requested:
        flags.append("job_sha256_not_requested")
    if isinstance(seed, bool) or not isinstance(seed, int):
        flags.append("job_seed_invalid")
        return None
    return seed


def _xz(point: Any, where: str) -> tuple[Decimal, Decimal]:
    if not isinstance(point, list) or len(point) != 2:
        raise ValueError(f"{where} is not an [x, z] point")
    try:
        x, z = _decimal(point[0]), _decimal(point[1])
    except ValueError:
        raise ValueError(f"{where} is not an [x, z] point of numbers") from None
    if not (x.is_finite() and z.is_finite()):
        raise ValueError(f"{where} is not finite")
    return x, z


def top_bounds(evidence_dir: Path) -> dict[str, Any]:
    """The top camera's box (Lane D addendum 2, section 2), from the archived ``telemetry/actors.csv``
    and ``build_manifest.json`` only: the union of (a) every position (pose_x, pose_y, pose_z) of a row of
    role ``dynamic_actor`` at t >= 0, (b) every point of every ``as_built.hazards[].polygon`` ([x, z]; a
    hazard without a polygon is skipped) and (c) ``as_built.goal_point`` ([x, z], when present); widened by
    ``BOUNDS_MARGIN_M`` on each side in x and z. y runs from min(0, the lowest telemetry y) to the highest
    telemetry y, not widened (the polygons and the goal have no y; 0 is the ground). Exact decimals;
    ValueError (or OSError) names what is missing or malformed."""
    evidence = Path(evidence_dir)
    xs: list[Decimal] = []
    ys: list[Decimal] = []
    zs: list[Decimal] = []
    rows = 0
    with (evidence / "telemetry" / "actors.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row.get("role") != "dynamic_actor":
                continue
            t = _number(row.get("t") or "")
            if t is None or t < 0:
                continue
            pose = [_number(row.get(column) or "") for column in ("pose_x", "pose_y", "pose_z")]
            if any(value is None for value in pose):
                raise ValueError(f"telemetry/actors.csv line {reader.line_num}: a dynamic_actor pose is not a number")
            xs.append(pose[0])  # type: ignore[arg-type]
            ys.append(pose[1])  # type: ignore[arg-type]
            zs.append(pose[2])  # type: ignore[arg-type]
            rows += 1
    if not rows:
        raise ValueError("telemetry/actors.csv has no row of role dynamic_actor at t >= 0")
    manifest = json.loads((evidence / "build_manifest.json").read_text(encoding="utf-8"), parse_float=Decimal)
    as_built = manifest.get("as_built") if isinstance(manifest, dict) else None
    if not isinstance(as_built, dict):
        raise ValueError("build_manifest.json has no as_built object")
    hazards = as_built.get("hazards") or []
    if not isinstance(hazards, list):
        raise ValueError("build_manifest.json as_built.hazards is not a list")
    polygons = points = 0
    for i, hazard in enumerate(hazards):
        if not isinstance(hazard, dict):
            raise ValueError(f"as_built.hazards[{i}] is not an object")
        polygon = hazard.get("polygon")
        if polygon is None:
            continue  # some hazard kinds (e.g. a vehicle path) have no polygon
        if not isinstance(polygon, list) or not polygon:
            raise ValueError(f"as_built.hazards[{i}].polygon is not a list of points")
        for j, point in enumerate(polygon):
            x, z = _xz(point, f"as_built.hazards[{i}].polygon[{j}]")
            xs.append(x)
            zs.append(z)
            points += 1
        polygons += 1
    goal = as_built.get("goal_point")
    if goal is not None:
        x, z = _xz(goal, "as_built.goal_point")
        xs.append(x)
        zs.append(z)
    low = (min(xs) - BOUNDS_MARGIN_M, min(Decimal(0), min(ys)), min(zs) - BOUNDS_MARGIN_M)
    high = (max(xs) + BOUNDS_MARGIN_M, max(ys), max(zs) + BOUNDS_MARGIN_M)
    center = [(a + b) / 2 for a, b in zip(low, high, strict=True)]
    size = [b - a for a, b in zip(low, high, strict=True)]
    return {
        "center": [float(v) for v in center],
        "size": [float(v) for v in size],
        "min": [float(v) for v in low],
        "max": [float(v) for v in high],
        "argument": f"{TOP}=" + ",".join(_fixed(v) for v in (*center, *size)),
        "sources": {"telemetry_rows": rows, "hazard_polygons": polygons, "polygon_points": points,
                    "goal_point": goal is not None},  # fmt: skip
    }


def telemetry_kinds(evidence_dir: Path) -> list[str]:
    """The kinds of redressed placeholder an archived run has (Round 7), from ``telemetry/actors.csv`` only (a streaming
    read of the actor and part columns): ``humanoid`` when an actor ``humanoid`` has a ``torso`` part, ``pedestrian`` when
    an actor ``pedestrian`` is listed; in that order (``REDRESS_KINDS``), ``[]`` for a run with neither. OSError for an
    unreadable file, ValueError for one without those columns."""
    humanoid = pedestrian = False
    with (Path(evidence_dir) / "telemetry" / "actors.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        if "actor_id" not in header or "part_id" not in header:
            raise ValueError("telemetry/actors.csv has no actor_id and part_id columns")
        actor, part = header.index("actor_id"), header.index("part_id")
        for row in reader:
            if len(row) <= max(actor, part):
                continue
            humanoid = humanoid or (row[actor] == "humanoid" and row[part] == "torso")
            pedestrian = pedestrian or row[actor] == "pedestrian"
            if humanoid and pedestrian:
                break
    return [kind for kind, has in (("humanoid", humanoid), ("pedestrian", pedestrian)) if has]


def entry_kinds(evidence_dir: Any) -> list[str] | None:
    """``telemetry_kinds`` of ``evidence_dir``; None when it cannot be read."""
    try:
        return telemetry_kinds(Path(str(evidence_dir)))
    except (OSError, ValueError):  # UnicodeDecodeError is a ValueError
        return None


REDRESS_TEMPLATE_KEY: Final = "redress_template"  # frames.json: ``{sha256, origin, base_sha256}`` of a redress run


def redress_template_view(record_path: Any) -> dict[str, Any] | None:
    """What a redress apply record says of the redressed template, for frames.json ``redress_template`` (Round 7): ``sha256``
    (the record's ``template_sha256.redress``), ``origin`` (``manifest``: Lane C's own value; ``computed``: the video lane's, for
    the v4 base, which Lane C's manifest has no value for: the record then has ``template_sha256.origin``) and ``base_sha256``
    (the archived template it was made from). None when the record cannot be read (the plan flags it)."""
    try:
        template = json.loads(Path(str(record_path)).read_text(encoding="utf-8"))["template_sha256"]
        view = {"sha256": template["redress"], "origin": "computed" if template.get("origin") else "manifest",
                "base_sha256": template["base"]}  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return view if all(isinstance(v, str) and v for v in view.values()) else None


def plan_entry(
    entry: Mapping[str, Any], top_first_index: int, sources: Sequence[Source], *,
    redress_layers: Sequence[str] | None = None, redress_kinds: Sequence[str] | None = None,
) -> dict[str, Any]:
    """One request entry as the driver runs it; ``flags`` lists every rule it breaks.

    Redress mode (Round 7): ``redress_layers`` are the layers kept (``demo_frames.redress_layers``), ``sources`` the
    ``REDRESS_SOURCES`` (a source without ``redress_record`` is the flag ``no_redress_base``), and ``redress_kinds`` what
    the run's telemetry has (``telemetry_kinds``; None: it could not be read, the flag ``redress_kinds_unavailable``)."""
    flags: list[str] = []
    run_id = entry.get("run_id")
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        flags.append("run_id_invalid")
    elif not all(LOCK_TOKEN.fullmatch(p) for p in (attempt_purpose(run_id, MAX_ATTEMPTS), baseline_purpose(run_id))):
        flags.append("lock_purpose_too_long")
    evidence_dir = entry.get("evidence_dir")
    source = _source_of(evidence_dir, sources)
    record = redress_template = None
    if source is None:
        flags.append("unknown_source")
    else:
        if entry.get("population") != source.population:
            flags.append("population_not_source")
        if source.population != "wp1_parent":
            record = os.path.normpath(os.path.join(str(evidence_dir), "..", "..", "record.json"))
            if not os.path.isfile(record):  # handed to replay_v3, never opened here
                flags.append("record_missing")
        if redress_layers is not None:
            if source.redress_record is None:
                flags.append("no_redress_base")
            elif not Path(source.redress_record).is_file():  # handed to replay_v3
                flags.append("redress_record_missing")
            else:
                redress_template = redress_template_view(source.redress_record)  # the record is the lane's own, not evidence
                if redress_template is None:
                    flags.append("redress_record_unreadable")
    if redress_layers is not None and redress_kinds is None:
        flags.append("redress_kinds_unavailable")
    index = entry.get("execution_index")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        flags.append("execution_index_invalid")
    seed = bounds = bounds_problem = samples = samples_problem = water = water_problem = None
    if isinstance(evidence_dir, str):
        seed = _job_seed(evidence_dir, (entry.get("evidence_sha256") or {}).get("job.json"), flags)
        try:
            bounds = top_bounds(Path(evidence_dir))
        except (OSError, ValueError, AttributeError) as exc:
            flags.append("top_bounds_unavailable")
            bounds_problem = f"{type(exc).__name__}: {exc}"[:300]
        try:  # Round 4: the water to draw, by the one rule (video.frames.water_surfaces) from the archived as_built
            water = manifest_water_surfaces(Path(evidence_dir), EPISODE)
        except (OSError, ValueError) as exc:  # a missing manifest, bad JSON, or a water hazard the rule refuses
            flags.append("water_surfaces_unavailable")
            water_problem = f"{type(exc).__name__}: {exc}"[:300]
        try:  # addendum 3a: a sample for every part at every capture time, or the run is a render defect
            samples = playback_samples(Path(evidence_dir))
        except (OSError, ValueError) as exc:  # UnicodeDecodeError is a ValueError
            flags.append("telemetry_unreadable")
            samples_problem = f"{type(exc).__name__}: {exc}"[:300]
        else:
            found = []
            if samples["first_missing"] is not None:
                flags.append("telemetry_sample_missing")
                found.append(sample_problem(samples["first_missing"]))
            if samples["first_duplicate"] is not None:  # never resolved by taking one of the rows
                flags.append("telemetry_duplicate_row")
                found.append(duplicate_problem(samples["first_duplicate"]))
            samples_problem = "; ".join(found) or None
    tstar_index = window_rule = None
    clip: list[int] = []
    try:
        t_star = _decimal(entry.get("t_star_s"))
        tstar_index = nearest_index(t_star)
    except ValueError:
        t_star = None
        flags.append("t_star_invalid")
    if t_star is not None and not capture_time(0) <= t_star <= capture_time(CAPTURE_COUNT - 1):
        flags.append("t_star_outside_capture_grid")  # no silent clamp to k = 0 or 749
    try:
        start, end = _decimal(entry.get("window_start_s")), _decimal(entry.get("window_end_s"))
    except ValueError:
        start = end = None
        flags.append("window_invalid")
    if start is not None and end is not None:
        if end != start + CLIP_SECONDS:
            flags.append("window_end_not_start_plus_8")
        clip = clip_indices(start)
        if len(clip) != CLIP_FRAMES:
            flags.append(f"clip_count_{len(clip)}")
        if clip and (clip[0] < 0 or clip[-1] >= CAPTURE_COUNT):
            flags.append("clip_outside_capture")
        if clip and t_star is not None:
            window_rule = (
                f"clip/frame_0000.png .. clip/frame_{len(clip) - 1:04d}.png: the {len(clip)} top-camera "
                f"capture frames with t_k in (ws, ws + 8 s] = ({start}, {start + CLIP_SECONDS}] s, "
                f"t_k = (k + 1) x 0.04 s (k = 0..{CAPTURE_COUNT - 1}), here k = {clip[0]}..{clip[-1]} "
                "(WP10 render request D v1, addendum 1, section 2). top_first.png: top camera k = "
                f"{top_first_index} (addendum 2, section 1: the top camera's first frame, k = 0"
                f"{'' if top_first_index == 0 else '; this run was planned with another index'}). "
                "top_tstar.png and follow_tstar.png: the "
                f"capture time nearest t* = {t_star} s, the earlier one on a tie: k = {tstar_index} "
                "(addendum 1, section 4)."
            )
    if top_first_index not in (0, 1):
        raise ValueError(f"top_first_index {top_first_index} is not 0 or 1")
    return {
        "run_id": run_id,
        "population": entry.get("population"),
        "source": None if source is None else source.name,
        "evidence_dir": evidence_dir,
        "worktree": None if source is None else str(source.worktree),
        "capture_patch_base": None if source is None else source.base,
        "capture_pin": None if source is None else source.pin,
        "frozen_worktree": None if source is None else str(source.frozen),
        "redress_record": None if source is None or source.redress_record is None else str(source.redress_record),
        "frozen_redressed": None if source is None else source.frozen_redressed,
        "redress_layers": None if redress_layers is None else list(redress_layers),
        "redress_template": redress_template,
        "redress_kinds": [] if redress_layers is None else list(redress_kinds or []),
        "record": record,
        "execution_index": index,
        "job_seed": seed,
        "t_star_s": None if t_star is None else float(t_star),
        "tstar_index": tstar_index,
        "top_first_index": top_first_index,
        "window_start_s": None if start is None else float(start),
        "clip_indices": clip,
        "window_rule": window_rule,
        "top_bounds": bounds,
        "top_bounds_problem": bounds_problem,
        "playback_samples": samples,
        "playback_samples_problem": samples_problem,
        "water_surfaces": water,
        "water_surfaces_problem": water_problem,
        "flags": flags,
    }


def build_plan(
    doc: Mapping[str, Any], top_first_index: int, sources: Sequence[Source] | None = None
) -> list[dict[str, Any]]:
    """Every entry of the request, in its order, planned; a run id seen twice is flagged on both."""
    sources = SOURCES if sources is None else sources
    plan = [plan_entry(entry, top_first_index, sources) for entry in doc["entries"]]
    counts = Counter(entry["run_id"] for entry in plan)
    for entry in plan:
        if counts[entry["run_id"]] > 1:
            entry["flags"].append("duplicate_run_id")
    return plan


NO_REDRESS_BASE: Final = "no redress base"


def plan_redress(
    doc: Mapping[str, Any], top_first_index: int, layers: Sequence[str],
    redress_sources: Sequence[Source] | None = None, base_sources: Sequence[Source] | None = None,
) -> dict[str, Any]:
    """The plan of redress mode (Round 7, PM R295, R296/R299): the entries of the request whose archived telemetry has a
    humanoid (an actor ``humanoid`` with a ``torso``) or a pedestrian (an actor ``pedestrian``), ``telemetry_kinds``, each
    planned on its redress source (``REDRESS_SOURCES``) with ``layers`` kept. Returns ``entries`` (planned, in the
    request's order, a run id seen twice flagged on both), ``no_redress_base`` (``{run_id, source, kinds, reason}``: such a
    run whose source is one of ``base_sources`` (the delivered runs' ``SOURCES``) but has no redress source; not planned:
    none with the real ``REDRESS_SOURCES``, whose v4 base has its own redress worktree) and ``not_redress`` (the run ids with
    neither a humanoid nor a pedestrian). ``layers`` are checked by ``video.frames.check_redress_layers`` (ValueError: an
    unknown or repeated layer, gear without an avatar) and kept in the canonical order.
    A run whose telemetry cannot be read is classified by its source alone: planned with the flag
    ``redress_kinds_unavailable``, or ``no_redress_base`` with ``kinds`` None."""
    redress_sources = REDRESS_SOURCES if redress_sources is None else redress_sources
    base_sources = SOURCES if base_sources is None else base_sources
    layers = check_redress_layers(list(layers))  # the C# rules, and the canonical order the capture records ``kept`` in
    entries: list[dict[str, Any]] = []
    no_base: list[dict[str, Any]] = []
    not_redress: list[str] = []
    for raw in doc["entries"]:
        kinds = entry_kinds(raw.get("evidence_dir"))
        if kinds == []:
            not_redress.append(raw.get("run_id"))
            continue
        evidence_dir = raw.get("evidence_dir")
        if _source_of(evidence_dir, redress_sources) is None and (known := _source_of(evidence_dir, base_sources)) is not None:
            no_base.append({"run_id": raw.get("run_id"), "source": known.name, "kinds": kinds, "reason": NO_REDRESS_BASE})
            continue
        entries.append(plan_entry(raw, top_first_index, redress_sources, redress_layers=layers, redress_kinds=kinds))
    counts = Counter(entry["run_id"] for entry in entries)
    for entry in entries:
        if counts[entry["run_id"]] > 1:
            entry["flags"].append("duplicate_run_id")
    return {"entries": entries, "no_redress_base": no_base, "not_redress": not_redress}


def redress_summary(result: Mapping[str, Any], layers: Sequence[str]) -> dict[str, Any]:
    """plan.json ``redress`` and what ``plan`` prints in redress mode: the layers, the runs per base (source) and kind, the
    runs without a redress base, and how many runs are no redress run at all."""
    bases: dict[str, Any] = {}
    for entry in result["entries"]:
        base = bases.setdefault(
            str(entry["source"]),
            {"worktree": entry["worktree"], "base": entry["capture_patch_base"], "record": entry["redress_record"],
             "template": entry["redress_template"], "kinds": {kind: [] for kind in REDRESS_KINDS}},
        )  # fmt: skip
        for kind in entry["redress_kinds"]:
            base["kinds"][kind].append(entry["run_id"])
    return {
        "layers": list(layers),
        "planned": len(result["entries"]),
        "bases": bases,
        "no_redress_base": list(result["no_redress_base"]),
        "not_redress": {"count": len(result["not_redress"]), "run_ids": list(result["not_redress"])},
    }


def water_run_ids(plan: Sequence[Mapping[str, Any]]) -> list[str]:
    """The run ids of the planned entries that have at least one water surface to draw, in plan order."""
    return [entry["run_id"] for entry in plan if entry["water_surfaces"]]


def plan_document(
    plan: list[dict[str, Any]], request: Path, sha256: str, top_first_index: int,
    capture_worktrees: Mapping[str, Any] | None = None, redress: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    wet = water_run_ids(plan)
    return {
        "schema_version": PLAN_SCHEMA,
        "request": {"path": str(request), "sha256": sha256},
        "top_first_index": top_first_index,
        "capture_worktrees": capture_worktrees,
        "entries": plan,
        "flagged": [entry["run_id"] for entry in plan if entry["flags"]],
        "with_water": {"count": len(wet), "run_ids": wet},  # Lane D addendum 4: 19 of the 102
        **({} if redress is None else {"redress": redress}),  # redress mode only (Round 7)
    }


# --- the deliverable --------------------------------------------------------------------------------
def deliverable_images(entry: Mapping[str, Any]) -> list[tuple[str, str, int]]:
    """``(path in the deliverable, camera, capture index)`` of every picture."""
    k, first = entry["tstar_index"], entry["top_first_index"]
    return [
        ("top_first.png", TOP, first),
        ("top_tstar.png", TOP, k),
        ("follow_tstar.png", FOLLOW, k),
        *((f"clip/frame_{i:04d}.png", TOP, c) for i, c in enumerate(entry["clip_indices"])),
    ]


def deliverable_names(entry: Mapping[str, Any]) -> set[str]:
    return {path for path, _, _ in deliverable_images(entry)} | {"frames.json", "replay_check.json"}


def _listing(directory: Path) -> set[str]:
    return {p.relative_to(directory).as_posix() for p in directory.rglob("*") if not p.is_dir()}


def deliverable_complete(entry: Mapping[str, Any], deliver: Path) -> bool:
    """Exactly the deliverable's files, and a frames.json naming this run and this plan's indices."""
    if not deliver.is_dir() or _listing(deliver) != deliverable_names(entry):
        return False
    if {p.relative_to(deliver).as_posix() for p in deliver.rglob("*") if p.is_dir()} != {"clip"}:
        return False
    try:
        frames = json.loads((deliver / "frames.json").read_text(encoding="utf-8"))
        check = json.loads((deliver / "replay_check.json").read_text(encoding="utf-8"))
        listed = {f["path"]: (f["camera"], f["capture_index"]) for f in frames["files"]}
    except (OSError, ValueError, TypeError, KeyError):
        return False
    return (
        frames.get("schema_version") == FRAMES_SCHEMA
        and frames.get("run_id") == entry["run_id"]
        and frames.get("rendering") == RENDERING
        and listed == {path: (camera, k) for path, camera, k in deliverable_images(entry)}
        and isinstance(frames.get("top_camera"), dict)
        and set(frames["top_camera"]) == set(TOP_CAMERA_KEYS)
        and box_is_planned(frames["top_camera"]["bounds_center"], frames["top_camera"]["bounds_size"], entry)
        and overlay_problems(frames, entry["water_surfaces"]) == []  # Round 4: the planned surfaces, or [] and none
        and (WATER_LIMITATION in str(frames.get("limitations"))) == bool(entry["water_surfaces"])
        and redress_complete(frames, entry)  # Round 7: the layers kept and the sentence of each kind drawn, or neither
        and check.get("schema_version") == CHECK_SCHEMA
        and check.get("run_id") == entry["run_id"]
    )


def redress_complete(frames: Mapping[str, Any], entry: Mapping[str, Any]) -> bool:
    """Whether a delivered frames.json says what ``entry`` asks about the redress (Round 7): ``redress_layers`` with ``kept`` =
    the planned layers (and absent for an entry without), and exactly the limitation sentences of
    ``redress_limitation_kinds`` (none of the others)."""
    limitations = str(frames.get("limitations"))
    kinds = redress_limitation_kinds(entry)
    return (
        redress_layers_problems(frames, entry.get("redress_layers")) == []
        and frames.get("redress_template") == entry.get("redress_template")  # None: absent, as in the delivered runs'
        and (REDRESS_TEMPLATE_KEY in frames) == (entry.get("redress_layers") is not None)
        and all((sentence in limitations) == (kind in kinds) for kind, sentence in REDRESS_LIMITATIONS.items())
    )


def delivered_frames(deliver: Path) -> dict[str, Any] | None:
    """``deliver/frames.json`` as an object, or ``None`` (no such directory or file, unreadable, not an object)."""
    try:
        doc = json.loads((Path(deliver) / "frames.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def final_deliverable_reason(entry: Mapping[str, Any], deliver: Path) -> str | None:
    """Why the directory ``deliver`` is final, whatever ``entry`` plans (final review 3, I1): its frames.json has
    ``screen_marks`` (``video.wp10_rings`` drew the rings on its pictures), or ``redress_layers`` that ``entry`` does not ask for
    (a redress deliverable in the root of the normal plan: the round-7 layout of ``DELIVER_ROOT``). ``None`` for anything else,
    also for a directory that has no readable frames.json. A final directory is never rebuilt, replaced or launched for, however
    incomplete it is for this plan: ``deliverable_complete`` is the only thing that lets ``run`` skip it as done."""
    frames = delivered_frames(deliver)
    if frames is None:
        return None
    if SCREEN_MARKS_KEY in frames:
        return f"its frames.json has {SCREEN_MARKS_KEY} (the rings are drawn on its pictures)"
    if REDRESS_LAYERS_KEY in frames and entry.get("redress_layers") is None:
        return f"its frames.json has {REDRESS_LAYERS_KEY}, which this plan does not ask for (a redress deliverable)"
    return None


def not_produced(deliver: Path) -> bool:
    """The deliverable directory holds only FAILED.txt (final)."""
    return deliver.is_dir() and _listing(deliver) == {FAILED_NAME} and not any(
        p.is_dir() for p in deliver.iterdir()
    )


def _missing_frames(out: Path, entry: Mapping[str, Any]) -> list[str]:
    frames = out / "frames" / EPISODE
    return [
        f"{camera}/frame_{k:06d}.png"
        for _, camera, k in deliverable_images(entry)
        if not (frames / camera / f"frame_{k:06d}.png").is_file()
    ]


def copy_verified(src: Path, dst: Path) -> str:
    """Copy ``src`` to ``dst``; the sha256 of both must agree. Returns it."""
    before = file_sha256(src)
    shutil.copyfile(src, dst)
    after = file_sha256(dst)
    if after != before:
        raise OSError(f"{dst}: sha256 {after} after the copy, {before} before")
    return after


class Defect(ValueError):
    """An accepted attempt lacks something the deliverable must carry (nothing is invented for it)."""


class RenderDefect(Exception):
    """The replay's telemetry does not reproduce the archived poses within the tolerances (Lane D addendum 3,
    section 3): no deliverable; ``check`` is ``pose_check``'s result."""

    def __init__(self, check: Mapping[str, Any]) -> None:
        super().__init__(check["reason"])
        self.check = check


def playback_parts(frames: Path) -> dict[str, list[Any]]:
    """The parts that follow their parent and the telemetry parts not drawn, from ``playback.json`` of the
    accepted attempt (``PLAYBACK_KEYS``). Defect when the file or a list is absent."""
    try:
        doc = read_playback(frames)
    except ValueError as exc:
        raise Defect(f"{frames}/playback.json: {exc}") from None
    parts = {}
    for name, key in (("parts_following_parent", PLAYBACK_KEYS["following"]), ("parts_not_drawn", PLAYBACK_KEYS["not_drawn"])):
        if not isinstance(doc.get(key), list):
            raise Defect(f"{frames}/playback.json: {key} is not a list")
        parts[name] = doc[key]
    return parts


def top_camera(frames: Path, entry: Mapping[str, Any]) -> dict[str, Any]:
    """The top camera's box, orientation and final pose, copied from the accepted attempt's
    ``top/frames.json`` (Task 4's keys, ``TOP_CAMERA_KEYS``). Defect when a key is absent, the box is not
    the explicit one, or it is not the requested box (within ``BOUNDS_TOLERANCE_M``: the camera keeps
    float32)."""
    meta = json.loads((frames / TOP / "frames.json").read_text(encoding="utf-8"), parse_float=Decimal)
    missing = [key for key in TOP_CAMERA_KEYS if key not in meta]
    if missing:
        raise Defect(f"{frames / TOP}/frames.json lacks {missing}")
    if meta["bounds_source"] != BOUNDS_EXPLICIT:
        raise Defect(f"{frames / TOP}/frames.json: bounds_source {meta['bounds_source']!r}, not {BOUNDS_EXPLICIT!r}")
    if not box_is_planned(meta["bounds_center"], meta["bounds_size"], entry):
        raise Defect(f"{frames / TOP}/frames.json: the box used is not the requested one ({entry['top_bounds']['argument']})")
    return {key: _plain(meta[key]) for key in TOP_CAMERA_KEYS}


def water_overlays(frames: Path, entry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The deliverable's ``visual_overlays`` (Round 4, Lane D addendum 4, section 3; the height, addendum 5), from the
    accepted attempt's TOP camera ``visual_overlays`` as the capture recorded them (hazard id, source, polygon, ``y`` as
    drawn (float32: the 0.005 m below a surface at 0.0 reads -0.004999999888241291), material, shader, colour,
    triangles, no collider, not in the telemetry) plus, from the plan, the surface's ``surface_y_m``, the ``offset_m``
    (-0.005) and ``y_requested`` (= surface_y_m + offset_m, in decimal arithmetic: -0.005 for a surface at 0.0);
    ``[]`` (the key is always there) for a run without water. Defect unless EVERY camera's list is exactly the planned
    surfaces (replay_v3 checks the same; this is the driver's own look at what it copies)."""
    planned = entry["water_surfaces"]
    recorded: dict[str, Any] = {}
    for camera in (TOP, FOLLOW):
        meta = json.loads((frames / camera / "frames.json").read_text(encoding="utf-8"))
        problems = overlay_problems(meta, planned)
        if problems:
            raise Defect(f"{frames / camera}/frames.json: {'; '.join(problems[:3])}")
        recorded[camera] = meta.get(OVERLAYS_KEY)
    return [
        {
            "hazard_id": drawn["hazard_id"], "source": drawn["source"], "polygon": drawn["polygon"],
            "surface_y_m": surface["surface_y_m"], "offset_m": WATER_OFFSET_M, "y_requested": surface["y"], "y": drawn["y"],
            "material": drawn["material"], "shader": drawn["shader"], "color": drawn["color"],
            "triangles": drawn["triangles"], "collider": drawn["collider"], "in_telemetry": drawn["in_telemetry"],
            "physics": WATER_PHYSICS,
        }  # fmt: skip
        for drawn, surface in zip(recorded[TOP], planned, strict=True)
    ]


def redress_record(frames: Path, entry: Mapping[str, Any]) -> dict[str, Any] | None:
    """The deliverable's ``redress_layers`` (Round 7, Task 18's final record: ``kept`` in the canonical order and the six counts,
    ``video.frames.REDRESS_LAYER_KEYS``), copied from the accepted attempt's TOP camera; ``None`` for an entry without redress
    layers (the key must then be absent from both cameras). Defect unless EVERY camera's record has ``kept`` = the planned layers
    and the counts (replay_v3 checks the same), no key the contract does not have (``video.frames.redress_layer_unknown_keys``:
    nothing a capture adds is delivered unseen; replay_v3's frames check leaves it to this Defect), and the two cameras recorded
    the same thing: one capture made both. The record is therefore the contract's keys exactly; the file is written with sorted
    keys."""
    planned = entry.get("redress_layers")
    recorded: dict[str, Any] = {}
    for camera in (TOP, FOLLOW):
        meta = json.loads((frames / camera / "frames.json").read_text(encoding="utf-8"))
        problems = redress_layers_problems(meta, planned)
        record = meta.get(REDRESS_LAYERS_KEY)
        if not problems and (unknown := redress_layer_unknown_keys(record)):
            problems = [f"{REDRESS_LAYERS_KEY} has keys the contract does not: {unknown}"]
        if problems:
            raise Defect(f"{frames / camera}/frames.json: {'; '.join(problems[:3])}")
        recorded[camera] = record
    if recorded[TOP] != recorded[FOLLOW]:
        raise Defect(f"{frames}: the top and follow cameras record different {REDRESS_LAYERS_KEY}")
    return None if planned is None else _plain(recorded[TOP])


def box_is_planned(center: Any, size: Any, entry: Mapping[str, Any]) -> bool:
    """Whether a recorded box (centre, size) is this plan's ``top_bounds`` within ``BOUNDS_TOLERANCE_M``
    (the camera keeps float32)."""
    requested = [Decimal(v) for v in entry["top_bounds"]["argument"].partition("=")[2].split(",")]
    try:
        used = [Decimal(str(v)) if isinstance(v, float) else _decimal(v) for v in (*center, *size)]
    except (TypeError, ValueError, InvalidOperation):
        return False
    return len(used) == 6 and all(abs(a - b) <= BOUNDS_TOLERANCE_M for a, b in zip(used, requested, strict=True))


def _plain(value: Any) -> Any:
    """JSON-ready: the Decimals of a parsed frames.json back to floats."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def camera_rules(frames: Path) -> dict[str, str]:
    """The rule text of each camera, by the framing its frames.json records."""
    rules = {}
    for camera, requested in ((TOP, "top_down_fit"), (FOLLOW, "follow")):
        framing = json.loads((frames / camera / "frames.json").read_text(encoding="utf-8")).get("framing")
        if framing not in CAMERA_FRAMINGS[requested] or framing not in FRAMING_RULES:
            raise ValueError(f"{frames / camera}: framing {framing!r} is not one of {CAMERA_FRAMINGS[requested]}")
        rules[camera] = FRAMING_RULES[framing]
    return rules


def _publish(staging: Path, deliver: Path, run_dir: Path) -> None:
    """Rename ``staging`` to ``deliver``; a directory already there is moved under ``run_dir``, unless its frames.json has
    ``screen_marks``: a ringed deliverable is final (final review 3, I1) and is never moved aside (``Refused``, nothing renamed)."""
    deliver.parent.mkdir(parents=True, exist_ok=True)
    if deliver.exists() or deliver.is_symlink():
        if (frames := delivered_frames(deliver)) is not None and SCREEN_MARKS_KEY in frames:
            raise Refused(f"{deliver}: its frames.json has {SCREEN_MARKS_KEY} (final); it is never moved aside")
        stamp = now().strftime("%Y%m%dT%H%M%S")
        aside = run_dir / f"replaced-{stamp}"
        n = 1
        while aside.exists():
            n += 1
            aside = run_dir / f"replaced-{stamp}-{n}"
        os.rename(deliver, aside)
    os.rename(staging, deliver)


def _staging(run_dir: Path) -> Path:
    staging = run_dir / "deliverable.partial"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    return staging


def build_deliverable(entry: Mapping[str, Any], ctx: Context, run_dir: Path, attempt: int) -> Path:
    """The deliverable of ``entry`` from accepted attempt a<attempt>, published to DELIVER_ROOT."""
    run_id, name = entry["run_id"], f"a{attempt}"
    out = run_dir / name
    frames = out / "frames" / EPISODE
    top = top_camera(frames, entry)  # a Defect before anything is copied
    parts = playback_parts(frames)
    overlays = water_overlays(frames, entry)
    redress = redress_record(frames, entry)
    check = pose_check(Path(entry["evidence_dir"]), out / "evidence")
    if not check["ok"]:  # PM R222 / addendum 3 section 3: a render defect, no deliverable
        raise RenderDefect(check)
    staging = _staging(run_dir)
    (staging / "clip").mkdir()
    files = []
    for path, camera, k in deliverable_images(entry):
        target = staging / path
        sha = copy_verified(frames / camera / f"frame_{k:06d}.png", target)
        width, height = png_size(target)
        if (width, height) != tuple(ctx.size):
            raise ValueError(f"{frames / camera}/frame_{k:06d}.png is {width}x{height}, not {ctx.size[0]}x{ctx.size[1]}")
        files.append({
            "path": path, "camera": camera, "capture_index": k,
            "episode_time_s": float(capture_time(k)), "width": width, "height": height, "sha256": sha,
        })  # fmt: skip
    write_json(staging / "frames.json", {
        "schema_version": FRAMES_SCHEMA,
        "run_id": run_id,
        "fps": FPS,
        "size": list(ctx.size),
        "rendering": RENDERING,
        "alignment_rule": alignment_rule(first_telemetry_time(Path(entry["evidence_dir"]))),
        "limitations": limitations_text(bool(overlays), redress_limitation_kinds(entry)),
        **parts,
        OVERLAYS_KEY: overlays,
        **({} if redress is None else {REDRESS_LAYERS_KEY: redress, REDRESS_TEMPLATE_KEY: entry["redress_template"]}),  # Round 7
        "camera_rules": camera_rules(frames),
        "window_rule": entry["window_rule"],
        "top_camera": top,
        "files": files,
    })  # fmt: skip
    write_json(staging / "replay_check.json", {
        "schema_version": CHECK_SCHEMA,
        "run_id": run_id,
        "attempt": name,
        "rendering": RENDERING,
        "pose_check": check,
        **parts,
    })  # fmt: skip
    if _listing(staging) != deliverable_names(entry):
        raise ValueError(f"{staging}: the files are not the deliverable's")
    deliver = ctx.deliver_root / run_id
    _publish(staging, deliver, run_dir)
    return deliver


def _neutral(text: str) -> str:
    """``text`` for a log line, unless it holds a sealed word (a part name could): the full text stays in
    attempts.json / plan.json under raw."""
    return text if not SEALED_WORDS.search(text) else "(text withheld: see attempts.json / plan.json)"


def infra_failure(row: Mapping[str, Any]) -> bool:
    """A recorded launch that was an infrastructure failure: incomplete or interrupted, with its neutral
    artefact reasons (rows recorded before PM R213 have none and do not qualify)."""
    reasons = row.get("reasons")
    return (
        row.get("result") in ("incomplete", "interrupted")
        and isinstance(reasons, list)
        and bool(reasons)
        and all(isinstance(reason, str) and reason.strip() for reason in reasons)
    )


def failed_text(run_id: str, rows: Sequence[Mapping[str, Any]], reason: str) -> str:
    """FAILED.txt (PM R213): each launch's infrastructure reasons, then the controller's text."""
    lines = [
        f"WP10 render of {run_id}: not produced.",
        f"{len(rows)} launches ended without a complete replay, each an infrastructure failure (R199 allows at "
        f"most {MAX_ATTEMPTS}):",
        *(f"a{row['attempt']}: {'; '.join(row['reasons'])}" for row in rows),
        reason,
    ]
    return "\n".join(lines) + "\n"


def planned_entry(raw_root: Path, run_id: str) -> Mapping[str, Any] | None:
    """The plan entry of ``run_id`` as ``plan`` would make it now: recomputed from the request that
    ``RAW_ROOT/plan.json`` names (its sha256 checked again) and the archived telemetry, so nothing in
    plan.json itself is trusted. None when plan.json, the request or the entry is not there."""
    try:
        doc = json.loads((Path(raw_root) / "plan.json").read_text(encoding="utf-8"))
        request = read_request(Path(doc["request"]["path"]), doc["request"]["sha256"])
        top_first = doc["top_first_index"]
    except (OSError, ValueError, KeyError, TypeError, Refused):
        return None
    raw = next((e for e in request["entries"] if isinstance(e, dict) and e.get("run_id") == run_id), None)
    if raw is None:
        return None
    layers = (doc.get("redress") or {}).get("layers")  # a redress plan (Round 7): the same sources and layers
    if layers is None:
        return plan_entry(raw, top_first, SOURCES)
    return plan_entry(raw, top_first, REDRESS_SOURCES, redress_layers=layers, redress_kinds=entry_kinds(raw.get("evidence_dir")))


def failed_text_render(run_id: str, what: str, detail: str, reason: str) -> str:
    """FAILED.txt of a render defect (D section 3.5, render_failed): which rule broke, where (part, frame,
    differences), then the controller's text."""
    return f"WP10 render of {run_id}: not produced.\n{what}\n{detail}\n{reason}\n"


def _finalize_basis(run_id: str, state: dict[str, Any] | None, flagged: Mapping[str, Any] | None) -> Callable[[str], str]:
    """Why ``run_id`` may be finalized, as the function that makes its FAILED.txt from the controller's text
    (``finalize_failed``); Refused when none of the three kinds applies."""
    defect = None if state is None else state.get("render_defect")
    if defect is not None:  # PM R222: the replay's telemetry is not the archived one
        if not isinstance(defect, dict) or not isinstance(defect.get("reason"), str) or not defect["reason"]:
            raise Refused(f"{run_id}: render_defect in attempts.json has no reason")
        what = "The render was a kinematic playback of the archived telemetry; the replay's telemetry is not the archived one:"
        return lambda text: failed_text_render(run_id, what, defect["reason"], text)
    if flagged is not None and "telemetry_sample_missing" in flagged["flags"]:  # addendum 3a
        what = "The archived telemetry has no sample for a capture time (Lane D addendum 3a), so the run cannot be rendered:"
        return lambda text: failed_text_render(run_id, what, flagged["playback_samples_problem"], text)
    if flagged is not None and "telemetry_duplicate_row" in flagged["flags"]:
        what = "The archived telemetry lists a row twice (the same t, actor_id and part_id), so the run cannot be rendered:"
        return lambda text: failed_text_render(run_id, what, flagged["playback_samples_problem"], text)
    if state is None:
        raise Refused(f"{run_id}: no attempts.json, and the plan does not flag the run {' or '.join(RENDER_FLAGS)}")
    if state.get("accepted") is not None:
        raise Refused(f"{run_id}: attempt a{state['accepted']} was accepted")
    rows = sorted(state.get("attempts") or [], key=lambda row: row.get("attempt", 0))
    if len(rows) != MAX_ATTEMPTS:  # R213: the run's (at most five) launches; exhausted is exactly five
        raise Refused(f"{run_id}: {len(rows)} launch(es) recorded, not {MAX_ATTEMPTS}: the run is not exhausted")
    not_infra = [f"a{row.get('attempt')}" for row in rows if not infra_failure(row)]
    if not_infra:
        raise Refused(
            f"{run_id}: {', '.join(not_infra)} not a recorded infrastructure failure (incomplete or interrupted, "
            "with its artefact reasons)"
        )
    if all(row["reasons"] == [UNKNOWN_REASON] for row in rows):
        raise Refused(f"{run_id}: no launch has a cause in its artefacts ({UNKNOWN_REASON!r}): investigate first")
    return lambda text: failed_text(run_id, rows, text)


def finalize_failed(
    raw_root: Path, deliver_root: Path, run_id: str, reason: str,
    planned: Callable[[Path, str], Mapping[str, Any] | None] = planned_entry,
) -> Path:
    """Write ``DELIVER_ROOT/<run_id>/FAILED.txt`` after the controller has looked (final review I3, PM R213,
    R222). Three kinds of run qualify (``_finalize_basis``), each with the neutral reason it records:

    * a render defect: ``attempts.json`` has ``render_defect`` (the replay's telemetry is not the archived one
      within the tolerances): the part, the frame and the differences;
    * an entry the plan flags ``telemetry_sample_missing`` (addendum 3a; ``planned`` recomputes the entry from the
      request): the part and the frame without a sample; or ``telemetry_duplicate_row``: the repeated key;
    * an exhausted run (PM R213): ``attempts.json`` shows exactly five launches, none accepted, every one an
      infrastructure failure (``infra_failure``; a refusal is never a launch and never qualifies) and not all of
      unknown cause.

    Refused unless ``reason`` is one line of at most 500 characters with no sealed word (``SEALED_WORDS``), the
    whole text has none, and the deliverable directory does not exist."""
    run_dir = Path(raw_root) / run_id
    try:
        state = read_state(run_dir)
    except (OSError, ValueError) as exc:
        raise Refused(f"{run_dir / 'attempts.json'} cannot be read: {type(exc).__name__}") from None
    if state is not None and (
        not isinstance(state, dict) or state.get("schema_version") != ATTEMPTS_SCHEMA or state.get("run_id") != run_id
    ):
        raise Refused(f"{run_dir / 'attempts.json'} is not the attempts of {run_id}")
    unrun = state is None or (not state.get("attempts") and state.get("render_defect") is None)
    make_body = _finalize_basis(run_id, state, planned(raw_root, run_id) if unrun else None)
    text = " ".join(reason.split())
    if not text or len(text) > 500:
        raise Refused("--reason must be one line of 1 to 500 characters")
    if (word := SEALED_WORDS.search(text)) is not None:
        raise Refused(f"--reason contains the sealed word {word.group(0)!r}")
    body = make_body(text)
    if SEALED_WORDS.search(body) is not None:
        raise Refused("the FAILED.txt text would contain a sealed word")
    deliver = Path(deliver_root) / run_id
    if deliver.exists() or deliver.is_symlink():
        raise Refused(f"{deliver} exists: move it aside first")
    staging = _staging(run_dir)
    (staging / FAILED_NAME).write_text(body, encoding="utf-8")
    _publish(staging, deliver, run_dir)
    if state is None:  # a run the plan flagged never launched: attempts.json is made to record the finalize
        state = {"schema_version": ATTEMPTS_SCHEMA, "run_id": run_id, "attempts": [], "accepted": None, "baseline": None}
    state["finalized"] = {"at": now().isoformat(timespec="seconds"), "reason": text, "path": str(deliver / FAILED_NAME)}
    write_state(run_dir, state)
    return deliver / FAILED_NAME


# --- attempts -----------------------------------------------------------------------------------------
def read_state(run_dir: Path) -> dict[str, Any] | None:
    path = Path(run_dir) / "attempts.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_state(run_dir: Path, state: Mapping[str, Any]) -> None:
    write_json(Path(run_dir) / "attempts.json", state)


def launched(out: Path) -> bool:
    """A launch happened iff replay_v3 wrote ``<out>/evidence/job.json`` (just before the suite starts;
    final review I2): a lockrun or replay_v3 failure before that is not a launch."""
    return (Path(out) / LAUNCH_MARKER).is_file()


def closing_line(log_path: Path, out: Path) -> tuple[str | None, str | None]:
    """replay_v3's closing line for the launch into ``out``, the last one in its log: (``complete`` |
    ``incomplete`` | None, a note on an unexpected error: the traceback file's name when that file is there, else
    that there is none: replay_v3 always names ``<out>/replay_v3.traceback.txt`` even when it could not write it).
    A line naming another launch's path is not this launch's. Nothing else of the log is kept."""
    try:
        lines = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None, None
    for line in reversed(lines):
        match = CLOSING_LINE.fullmatch(line.strip())
        if match is None:
            continue
        word, rest = match.groups()
        if rest == str(Path(out) / "replay.json"):
            return word, None
        if word == "incomplete" and Path(rest).parent == Path(out):  # the traceback file in --out
            return word, f"traceback in {Path(rest).name}" if Path(rest).is_file() else "no traceback file"
    return None, None


def _last_time(path: Path) -> Decimal | None:
    """The largest ``t`` of a telemetry CSV (None: no readable row)."""
    with Path(path).open(encoding="utf-8", newline="", errors="replace") as handle:
        times = [t for row in csv.DictReader(handle) if (t := _number(row.get("t") or "")) is not None]
    return max(times) if times else None


_COVERED_FRAME_PROBLEMS: Final = ("no frames.json", "requested frame(s) missing", "no frames directory")


def camera_frames_problems(
    entry: Mapping[str, Any], out: Path, size: tuple[int, int], argv: Sequence[str], *, ignore: Sequence[str] = ()
) -> list[str]:
    """replay_v3's own check of the camera frames (``video.frames.camera_frames_report``) on what the launch into
    ``out`` left, with the cameras parsed from ``argv`` (the launch's replay_v3 command line, built by the caller:
    the batch driver's ``replay_command``, or the figure-2 tool's) by ``replay_v3.parse_args``; ``entry`` has the
    stored ``evidence_dir`` and the planned ``water_surfaces``. Every problem of the report, as
    ``camera frames: <problem>`` (``a problem (text withheld)`` when it holds a sealed word), except those that contain
    one of ``ignore``; when the check itself could not run, one line saying so. Shared by ``frames_problems`` and
    ``video.wp10_fig2`` (final review 2, Task 13 m1)."""
    try:
        with redirect_stderr(io.StringIO()):
            args = replay_parse_args(list(argv)[list(argv).index("video/replay_v3.py") + 1 :])
        stored = {key: Path(entry["evidence_dir"]) / name for key, name in PLAYBACK_TELEMETRY.items()}
        report = camera_frames_report(
            Path(out) / "frames", [EPISODE], [EPISODE], args.camera, size=tuple(size), fps=FPS,
            playback=stored if args.playback else None,
            water_surfaces=entry["water_surfaces"] if args.water_surfaces else None,
            redress_layers=args.redress_layers,
        )
    except (SystemExit, OSError, ValueError, KeyError, TypeError):
        return ["camera frames: the check could not run"]
    problems = [p for p in report["problems"] if not any(c in p for c in ignore)]
    return [f"camera frames: {p}" if not SEALED_WORDS.search(p) else "camera frames: a problem (text withheld)" for p in problems]


def frames_problems(entry: Mapping[str, Any], out: Path, size: tuple[int, int]) -> list[str]:
    """``camera_frames_problems`` of this attempt (the argv of ``replay_command``) other than missing files, which
    the counted reason already gives; at most five, then a count of the rest."""
    shown = camera_frames_problems(entry, out, size, replay_command(entry, Path(out), "uv"), ignore=_COVERED_FRAME_PROBLEMS)
    return shown[:5] + ([f"camera frames: {len(shown) - 5} more problem(s)"] if len(shown) > 5 else [])


def infra_reasons(
    entry: Mapping[str, Any], out: Path, closing: str | None, note: str | None, *, frames: bool,
    size: tuple[int, int] = FRAME_SIZE,
) -> list[str]:
    """Why a launch did not complete, in neutral words, derived only from its artefacts and replay_v3's
    closing line (PM R213; final review m1): never from replay.json, summary.json or anything
    verdict-bearing. The facts, each when the artefacts show it: no closing line; an unexpected error
    (its traceback file, or that the file named in the closing line is not there); the suite's timeout (the line replay_v3 writes
    at the start of ``suite.stderr.log``); no suite summary and other missing evidence (names only, as
    replay_v3's ``evidence_presence``); the replayed telemetry ending before the stored one or without
    an episode time; missing camera frames (counted) and the other problems of replay_v3's own frames
    check. ``UNKNOWN_REASON`` only when none of these is found (a suite killed after writing all its
    files, a summary reporting an infrastructure stop: the driver may not read those)."""
    out = Path(out)
    reasons = []
    if closing is None:
        reasons.append(NO_CLOSING_REASON)
    if note is not None:
        reasons.append(f"replay_v3 stopped on an unexpected error ({note})")
    elif (out / TRACEBACK_NAME).is_file():
        reasons.append(f"replay_v3 stopped on an unexpected error ({TRACEBACK_NAME} written)")
    try:
        stderr = (out / "suite.stderr.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        stderr = []
    if any(line.startswith("suite timeout:") for line in stderr):
        reasons.append("suite timed out")
    missing = evidence_presence(Path(entry["evidence_dir"]), out / "evidence")["missing"]
    if "summary.json" in missing:
        reasons.append("no suite summary (summary.json missing)")
    others = [name for name in missing if name != "summary.json"]
    if others:
        reasons.append("evidence file missing: " + ", ".join(others))
    replayed = out / "evidence" / "telemetry" / "actors.csv"
    if replayed.is_file():
        try:
            mine, stored = _last_time(replayed), _last_time(Path(entry["evidence_dir"]) / "telemetry" / "actors.csv")
        except OSError:
            mine = stored = None
        if mine is None:
            reasons.append("hazard telemetry has no episode time")
        elif stored is not None and mine < stored:
            reasons.append(f"hazard telemetry cut short: t = {mine} s of {stored} s")
    if frames:
        directory = out / "frames" / EPISODE
        top = sum((directory / TOP / f"frame_{k:06d}.png").is_file() for k in range(CAPTURE_COUNT))
        follow = int((directory / FOLLOW / f"frame_{entry['tstar_index']:06d}.png").is_file())
        no_json = [c for c in (TOP, FOLLOW) if not (directory / c / "frames.json").is_file()]
        if top < CAPTURE_COUNT or follow < 1 or no_json:
            json_note = f"; no frames.json: {', '.join(no_json)}" if no_json else ""
            reasons.append(f"camera frames missing (top {top} of {CAPTURE_COUNT}, follow {follow} of 1{json_note})")
        reasons += frames_problems(entry, out, size)
    return reasons or [UNKNOWN_REASON]


def attempt_row(
    entry: Mapping[str, Any], out: Path, log_path: Path, n: int, size: tuple[int, int] = FRAME_SIZE
) -> dict[str, Any]:
    """A launched attempt's result: accepted when replay_v3's closing line says complete and the frames the
    deliverable needs are there (whatever lockrun exited with: a lockrun failure after a complete replay
    keeps the replay), else incomplete with its infrastructure reasons."""
    closing, note = closing_line(log_path, out)
    if closing == "complete" and not _missing_frames(out, entry):
        return {"attempt": n, "result": "accepted", "reasons": []}
    return {"attempt": n, "result": "incomplete", "reasons": infra_reasons(entry, out, closing, note, frames=True, size=size)}


def load_state(run_dir: Path, entry: Mapping[str, Any], size: tuple[int, int] = FRAME_SIZE) -> dict[str, Any]:
    """attempts.json (a new one when absent). An ``a<k>`` directory it does not list (the driver stopped
    meanwhile) is a launch only when it has ``evidence/job.json``: then its result comes from the closing
    line in ``a<k>.log`` (complete: accepted, so a launch that completed is never lost; incomplete; none:
    interrupted). Without the marker it is set aside like a refusal (not a launch)."""
    run_id = entry["run_id"]
    state = read_state(run_dir) or {
        "schema_version": ATTEMPTS_SCHEMA, "run_id": run_id, "attempts": [], "accepted": None, "baseline": None,
    }  # fmt: skip
    if state.get("schema_version") != ATTEMPTS_SCHEMA or state.get("run_id") != run_id:
        raise ValueError(f"{run_dir / 'attempts.json'} is not the attempts of {run_id}")
    recorded = {row["attempt"] for row in state["attempts"]}
    found = sorted(
        int(match.group(1))
        for p in run_dir.iterdir()
        if p.is_dir() and (match := ATTEMPT_DIR.fullmatch(p.name))
    )
    orphans = [k for k in found if k not in recorded]
    for k in orphans:
        name = f"a{k}"
        out = run_dir / name
        if not launched(out):
            moved = _set_aside(run_dir, name)
            state.setdefault("set_aside", []).append({"launch": name, "why": "no evidence/job.json: not launched", "set_aside": moved})
            continue
        row = {**attempt_row(entry, out, run_dir / f"{name}.log", k, size), "exit": None, "out": str(out), "recovered": True}
        if row["result"] == "incomplete" and closing_line(run_dir / f"{name}.log", out)[0] is None:
            reasons = [INTERRUPTED_REASON, *(r for r in row["reasons"] if r != NO_CLOSING_REASON)]
            row = {**row, "result": "interrupted", "reasons": reasons}
        state["attempts"].append(row)
        if row["result"] == "accepted" and state["accepted"] is None:
            state["accepted"] = k
    if orphans:
        state["attempts"].sort(key=lambda row: row["attempt"])
        write_state(run_dir, state)
    return state


def exhausted(state: Mapping[str, Any]) -> bool:
    """Five launches and none accepted (R199): the run waits for the controller's ``finalize-failed``."""
    return state["accepted"] is None and len(state["attempts"]) >= MAX_ATTEMPTS


def attempt_purpose(run_id: str, n: int) -> str:
    return f"video-wp10-{run_id}-a{n}"


def baseline_purpose(run_id: str) -> str:
    return f"video-wp10-{run_id}-baseline"


def refusal_line(log_path: Path, rc: int) -> str:
    """replay_v3's own refusal line (sealed in ``--wp10`` mode) from a launch's log, the last one, or a
    neutral note; nothing else of the log is kept."""
    try:
        lines = Path(log_path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    found = [line.strip() for line in lines if line.startswith(REFUSAL_LINE)]
    return found[-1][:300] if found else f"exit {rc}; no replay_v3 refusal line"


def _set_aside(run_dir: Path, name: str) -> list[str]:
    """Move the directory ``name`` and ``name.log`` of a launch that did not happen to
    ``not-launched/<name>-<time>[.log]``, so its number is free again."""
    stamp = now().strftime("%Y%m%dT%H%M%S%f")
    moved = []
    for source, suffix in ((run_dir / name, ""), (run_dir / f"{name}.log", ".log")):
        if source.exists() or source.is_symlink():
            (run_dir / "not-launched").mkdir(exist_ok=True)
            target = run_dir / "not-launched" / f"{name}-{stamp}{suffix}"
            os.rename(source, target)
            moved.append(str(target))
    return moved


def lockrun_command(worktree: str, purpose: str, task: str, child: Sequence[str]) -> list[str]:
    python = str(Path(worktree) / ".venv" / "bin" / "python")
    return [python, "video/wp10_lockrun.py", "--purpose", purpose, "--task", task, "--expect-min", EXPECT_MIN, "--", *child]


def replay_command(entry: Mapping[str, Any], out: Path, uv: str, *, baseline: bool = False) -> list[str]:
    """The replay_v3 command of an attempt (capture-patched worktree, two cameras) or of the baseline
    (frozen worktree, no frames)."""
    worktree = entry["frozen_worktree"] if baseline else entry["worktree"]
    args = [uv, "run", "--project", worktree, "--frozen", "python", "video/replay_v3.py", "--wp10"]
    if baseline:
        args.append("--no-frames")
        if entry.get("redress_record") is not None and entry.get("frozen_redressed", True):  # the redress worktree itself
            args += ["--redress-record", entry["redress_record"]]
    else:
        args += [
            "--capture-patch-base", entry["capture_patch_base"],
            "--camera", "top=top_down_fit:all", "--camera", f"follow=follow:{entry['tstar_index']}",
            "--capture-episodes", EPISODE, "--camera-bounds", entry["top_bounds"]["argument"],
            "--playback",  # PM R222: render the archived telemetry, no physics
            "--water-surfaces",  # Round 4: draw the as-built water polygons (an appearance layer, no physics)
        ]  # fmt: skip
        if entry.get("redress_layers") is not None:  # Round 7: the redress tip + the capture patch, these layers kept
            args += ["--redress-record", entry["redress_record"], "--redress-layers", ",".join(entry["redress_layers"])]
    if entry["record"] is None:
        args += ["--evidence-job", entry["evidence_dir"], "--run-id", entry["run_id"]]
    else:  # replay_v3 refuses unless the record's execution is the request's evidence (final review m2)
        args += ["--record", entry["record"], "--execution", str(entry["execution_index"]),
                 "--expect-evidence-dir", entry["evidence_dir"]]  # fmt: skip
    return [*args, "--seed", str(entry["job_seed"]), "--out", str(out)]


def launch(argv: Sequence[str], *, cwd: Path, log_path: Path) -> int:
    """Run ``argv`` (a lockrun) with its output appended to ``log_path``; its exit code. When the
    driver is stopped meanwhile, the lockrun gets SIGTERM (it stops its child) and is waited for."""
    with Path(log_path).open("ab") as log:
        process = subprocess.Popen(list(argv), cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try:
            return process.wait()
        except BaseException:
            process.send_signal(signal.SIGTERM)
            process.wait()
            raise


@dataclass
class Batch:
    """What one ``run`` has seen across its entries: refusals in a row (ruling C), entries in a row that launched and
    ended without a deliverable (exhausted, a render defect, or a Defect of the accepted attempt; final review I3,
    Task 9, final review 2 m3), and why it stops."""

    refusals_in_a_row: int = 0
    no_deliverable_in_a_row: int = 0
    stop: str | None = None

    def saw(self, kind: str) -> None:
        """A launch's kind: ``tmp_low`` and ``refused`` (not launches), or a launch."""
        if kind == "tmp_low":
            self.stop = "lockrun exit 97 (/tmp low; the worker lock was not taken)"
        elif kind == "refused":
            self.refusals_in_a_row += 1
            if self.refusals_in_a_row >= MAX_REFUSALS_IN_A_ROW:
                self.stop = f"{self.refusals_in_a_row} refusals in a row"
        else:
            self.refusals_in_a_row = 0

    def ended(self, result: str) -> None:
        """An entry that launched in this run ended ``exhausted``, ``render_defect``, ``defect`` (a ``Defect`` of its
        accepted attempt: the top camera's record, the playback or the overlays; all three count towards the stop) or
        ``accepted`` (which resets the count)."""
        if result in ("exhausted", "render_defect", "defect"):  # no deliverable and the controller must look: alike
            self.no_deliverable_in_a_row += 1
            if self.no_deliverable_in_a_row >= MAX_NO_DELIVERABLE_IN_A_ROW:
                self.stop = f"{self.no_deliverable_in_a_row} entries in a row exhausted or with a render defect"
        elif result == "accepted":
            self.no_deliverable_in_a_row = 0


@dataclass
class Context:
    raw_root: Path
    deliver_root: Path
    launcher: Callable[..., int]
    uv: str
    size: tuple[int, int] = FRAME_SIZE
    baseline: bool = False
    clone_root: Path = CLONE_ROOT
    log: Callable[[str], None] = print
    clock: Callable[[], float] = field(default=time.monotonic)
    batch: Batch = field(default_factory=Batch)


def _launch(ctx: Context, argv: list[str], log_path: Path) -> tuple[int, dict[str, Any]]:
    started_at, start = now().isoformat(timespec="seconds"), ctx.clock()
    rc = int(ctx.launcher(argv, cwd=ctx.clone_root, log_path=log_path))
    seconds = ctx.clock() - start
    return rc, {
        "exit": rc, "started_at": started_at, "ended_at": now().isoformat(timespec="seconds"),
        "duration_s": round(seconds, 1), "log": str(log_path),
    }  # fmt: skip


def _not_launched(
    ctx: Context, run_dir: Path, state: dict[str, Any], run_id: str, name: str, rc: int, row: dict[str, Any]
) -> str:
    """No ``evidence/job.json``: not a launch, no number used, what it left set aside. lockrun's 97 (/tmp
    low) records nothing and stops the batch; anything else is a refusal (replay_v3's refusal line
    recorded, tried again by the next ``run``; three in a row stop the batch). Returns the kind."""
    kind = "tmp_low" if rc == EXIT_TMP_LOW else "refused"
    reason = refusal_line(Path(row["log"]), rc) if kind == "refused" else None
    moved = _set_aside(run_dir, name)
    if kind == "refused":
        record = {key: value for key, value in row.items() if key != "log"}
        state.setdefault("refusals", []).append({"launch": name, **record, "reason": reason, "set_aside": moved})
        write_state(run_dir, state)
        ctx.log(f"{run_id} {name}: refused, not launched ({row['duration_s']:.0f} s); tried again by the next run")
    else:
        ctx.log(f"{run_id} {name}: not launched: lockrun exit {rc} (/tmp low, no lock taken)")
    ctx.batch.saw(kind)
    return kind


def run_attempts(entry: Mapping[str, Any], ctx: Context, run_dir: Path, state: dict[str, Any]) -> str:
    """Launch until one is accepted or five are used (R199), or one is not launched (a refusal, or lockrun
    finding /tmp low): ``accepted``, ``exhausted``, ``refused`` or ``tmp_low``. A launch is decided by its
    artefacts (``launched``, ``attempt_row``), never by lockrun's exit code."""
    run_id = entry["run_id"]
    while state["accepted"] is None and len(state["attempts"]) < MAX_ATTEMPTS:
        n = max((row["attempt"] for row in state["attempts"]), default=0) + 1
        name = f"a{n}"
        out = run_dir / name
        argv = lockrun_command(
            entry["worktree"], attempt_purpose(run_id, n), f"video WP10 frames {run_id} {name}",
            replay_command(entry, out, ctx.uv),
        )  # fmt: skip
        ctx.log(f"{run_id} {name}: launching (lockrun): {out}")
        rc, launch_row = _launch(ctx, argv, run_dir / f"{name}.log")
        if not launched(out):
            return _not_launched(ctx, run_dir, state, run_id, name, rc, launch_row)
        row = {**attempt_row(entry, out, run_dir / f"{name}.log", n, ctx.size), **launch_row, "out": str(out)}
        state["attempts"].append(row)
        if row["result"] == "accepted":
            state["accepted"] = n
        if exhausted(state):
            state["exhausted"] = {"at": now().isoformat(timespec="seconds"), "launches": len(state["attempts"])}
        write_state(run_dir, state)
        ctx.batch.saw("launched")
        ctx.log(f"{run_id} {name}: {row['result']} ({launch_row['duration_s']:.0f} s): {out}")
    return "accepted" if state["accepted"] is not None else "exhausted"


def run_baseline(entry: Mapping[str, Any], ctx: Context, run_dir: Path, state: dict[str, Any]) -> None:
    """One ``--wp10 --no-frames`` replay in the frozen worktree (trial only), decided like an attempt by
    its artefacts. A complete or incomplete one is never repeated; one that was not launched is set aside
    and tried again by the next ``run``. A ``baseline/`` the state does not list is recovered from its
    log when it was launched, else set aside."""
    run_id, out = entry["run_id"], run_dir / "baseline"
    if state.get("baseline") is None and out.exists() and launched(out):
        closing, note = closing_line(run_dir / "baseline.log", out)
        result = "complete" if closing == "complete" else "incomplete"
        reasons = [] if result == "complete" else infra_reasons(entry, out, closing, note, frames=False)
        state["baseline"] = {"result": result, "reasons": reasons, "out": str(out), "recovered": True}
        write_state(run_dir, state)
    if state.get("baseline") is not None:
        ctx.log(f"{run_id} baseline: done before; skipped: {out}")
        return
    if out.exists() or (run_dir / "baseline.log").exists():
        state.setdefault("set_aside", []).append(
            {"launch": "baseline", "why": "no evidence/job.json: not launched", "set_aside": _set_aside(run_dir, "baseline")}
        )
        write_state(run_dir, state)
    argv = lockrun_command(
        entry["frozen_worktree"], baseline_purpose(run_id), f"video WP10 baseline {run_id}",
        replay_command(entry, out, ctx.uv, baseline=True),
    )  # fmt: skip
    ctx.log(f"{run_id} baseline: launching (lockrun): {out}")
    rc, row = _launch(ctx, argv, run_dir / "baseline.log")
    if not launched(out):
        _not_launched(ctx, run_dir, state, run_id, "baseline", rc, row)
        return
    closing, note = closing_line(run_dir / "baseline.log", out)
    result = "complete" if closing == "complete" else "incomplete"
    reasons = [] if result == "complete" else infra_reasons(entry, out, closing, note, frames=False)
    state["baseline"] = {"result": result, "reasons": reasons, **row, "out": str(out)}
    write_state(run_dir, state)
    ctx.batch.saw("launched")
    ctx.log(f"{run_id} baseline: {result} ({row['duration_s']:.0f} s): {out}")


def run_entry(entry: Mapping[str, Any], ctx: Context) -> str:
    """One entry: ``accepted`` (its deliverable is there), ``exhausted`` (five launches, none complete:
    no FAILED.txt, that is ``finalize-failed``), ``failed`` (FAILED.txt), ``refused``, ``incomplete``
    (lockrun found /tmp low before the next launch) or ``flagged``."""
    run_id = entry["run_id"]
    deliver = ctx.deliver_root / run_id
    if entry["flags"]:
        defective = any(flag in entry["flags"] for flag in RENDER_FLAGS)
        if defective and not_produced(deliver):  # finalize-failed wrote it
            ctx.log(f"{run_id}: {FAILED_NAME} written before; skipped: {deliver}")
            return "failed"
        reason = entry.get("playback_samples_problem") if defective else None
        ctx.log(f"{run_id}: flagged ({', '.join(entry['flags'])}); not run" + (f": {_neutral(reason)}" if reason else ""))
        return "flagged"
    if (final := final_deliverable_reason(entry, deliver)) is not None and not deliverable_complete(entry, deliver):
        # final review 3, I1: a delivered directory of another layout (rings drawn, or the redress) is not this plan's, and it is
        # final: no rebuild from an old accepted attempt, no replace, no launch (not even a baseline); nothing is written
        ctx.log(
            f"{run_id}: flagged (a delivered directory that is not this plan's); not run, never rebuilt or replaced: "
            f"{deliver}: {final}"
        )
        return "flagged"
    run_dir = ctx.raw_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    state = load_state(run_dir, entry, ctx.size)
    if not_produced(deliver):
        ctx.log(f"{run_id}: {FAILED_NAME} written before; skipped: {deliver}")
        result = "failed"
    elif deliverable_complete(entry, deliver):
        ctx.log(f"{run_id}: deliverable complete; skipped: {deliver}")
        result = "accepted"
    elif exhausted(state):
        if "exhausted" not in state:
            state["exhausted"] = {"at": now().isoformat(timespec="seconds"), "launches": len(state["attempts"])}
            write_state(run_dir, state)
        ctx.log(f"{run_id}: exhausted before; waiting for finalize-failed: {run_dir / 'attempts.json'}")
        result = "exhausted"
    else:
        before = len(state["attempts"])
        outcome = run_attempts(entry, ctx, run_dir, state)
        if state["accepted"] is not None:
            try:
                build_deliverable(entry, ctx, run_dir, state["accepted"])
            except RenderDefect as defect:  # PM R222: a render defect is final, whatever else a launch would do
                check = defect.check
                state["render_defect"] = {
                    "attempt": state["accepted"], "at": now().isoformat(timespec="seconds"), "reason": check["reason"],
                    "first_violation": check["first_violation"],
                    "position_max_abs_diff_m": check["position"]["max_abs_diff"],
                    "quaternion_max_abs_diff": check["quaternion"]["max_abs_diff"],
                }  # fmt: skip
                write_state(run_dir, state)
                ctx.log(
                    f"{run_id}: render defect in a{state['accepted']}: {_neutral(check['reason'])}; no deliverable; "
                    "FAILED.txt only by finalize-failed"
                )
                result = "render_defect"
            except Defect:  # run_plan logs it as an error; it still counts towards the stop when this run launched
                if len(state["attempts"]) > before:
                    ctx.batch.ended("defect")
                raise
            else:
                if state.pop("render_defect", None) is not None:  # the cause was fixed since: nothing is left to finalize
                    write_state(run_dir, state)
                ctx.log(f"{run_id}: delivered from a{state['accepted']}: {deliver}")
                result = "accepted"
        elif outcome == "exhausted":  # R199 / I3: no FAILED.txt here; the controller looks first
            ctx.log(f"{run_id}: exhausted ({MAX_ATTEMPTS} launches, none complete); FAILED.txt only by finalize-failed")
            result = "exhausted"
        else:
            result = "refused" if outcome == "refused" else "incomplete"
        if len(state["attempts"]) > before:  # it launched in this run
            ctx.batch.ended(result)
    if ctx.baseline and ctx.batch.stop is None:
        run_baseline(entry, ctx, run_dir, state)
    return result


SUMMARY: Final = {
    "accepted": "accepted",
    "incomplete": "still incomplete",
    "refused": "refused",
    "exhausted": "exhausted (FAILED.txt only by finalize-failed)",
    "render_defect": "render defect (FAILED.txt only by finalize-failed)",
    "failed": "failed (FAILED.txt)",
    "flagged": "flagged",
    "error": "error",
    "not_reached": "not reached",
}


def log_summary(ctx: Context, results: Mapping[str, str]) -> None:
    """Counts per outcome, then the run ids of every outcome but accepted (no verdicts)."""
    ctx.log("run: summary: " + ", ".join(
        f"{label} {sum(r == key for r in results.values())}" for key, label in SUMMARY.items()
    ))  # fmt: skip
    for key, label in list(SUMMARY.items())[1:]:
        ids = [run_id for run_id, r in results.items() if r == key]
        if ids:
            ctx.log(f"run: {label}: {' '.join(ids)}")


def _write_traceback(run_dir: Path, exc: BaseException) -> str:
    """The traceback of a driver error, under raw (deferred T3 M2: the log names only the type)."""
    try:
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / f"driver-error-{now().strftime('%Y%m%dT%H%M%S%f')}.txt"
        path.write_text("".join(traceback.format_exception(exc)), encoding="utf-8")
        return str(path)
    except OSError:
        return "none (it could not be written)"


def _device(path: Path) -> int:
    while not path.exists():
        path = path.parent
    return os.stat(path).st_dev


def run_plan(plan: list[dict[str, Any]], ctx: Context, only: Iterable[str] | None = None) -> int:
    """Run the selected entries in plan order until done or the batch stops (ruling C); log the
    summary. 0 when each has its deliverable, 5 when the batch stopped early, else 4. Refused (before
    any launch) for an unknown ``only`` id, a missing worktree venv, or a deliverable root on another
    filesystem than the raw root."""
    known = {entry["run_id"] for entry in plan}
    wanted = None if only is None else list(dict.fromkeys(only))
    if wanted is not None and (unknown := [r for r in wanted if r not in known]):
        raise Refused(f"--only names run ids that are not in the request: {unknown}")
    selected = [entry for entry in plan if wanted is None or entry["run_id"] in wanted]
    missing = set()
    for entry in selected:
        if entry["flags"]:
            continue
        for worktree in [entry["worktree"], *([entry["frozen_worktree"]] if ctx.baseline else [])]:
            python = Path(worktree) / ".venv" / "bin" / "python"  # lockrun_command's interpreter
            if not python.is_file():
                missing.add(str(python))
    if missing:
        raise Refused(f"no worktree venv python: {sorted(missing)}")
    check_capture_pins((e["worktree"], e["capture_pin"]) for e in selected if not e["flags"])
    ctx.raw_root.mkdir(parents=True, exist_ok=True)
    if _device(ctx.raw_root) != _device(ctx.deliver_root):
        raise Refused(f"{ctx.deliver_root} and {ctx.raw_root} are not on one filesystem (deliverables are renamed)")
    ctx.log(f"run: {len(selected)} entries ({sum(bool(e['flags']) for e in selected)} flagged); baseline {ctx.baseline}")
    results: dict[str, str] = {}
    for entry in selected:
        if ctx.batch.stop is not None:
            results[entry["run_id"]] = "not_reached"
            continue
        try:
            results[entry["run_id"]] = run_entry(entry, ctx)
        except Exception as exc:  # noqa: BLE001 (one entry's error stops only that entry; its state is kept)
            where = _write_traceback(ctx.raw_root / str(entry["run_id"]), exc)
            ctx.log(f"{entry['run_id']}: error ({type(exc).__name__}); traceback in {where}; no deliverable written")
            results[entry["run_id"]] = "error"
    log_summary(ctx, results)
    if ctx.batch.stop is not None:
        ctx.log(f"run: stopped early: {ctx.batch.stop}")
        return EXIT_STOPPED_EARLY
    return 0 if all(r == "accepted" for r in results.values()) else EXIT_INCOMPLETE


# --- the comparison -----------------------------------------------------------------------------------
def _number(text: str) -> Decimal | None:
    try:
        value = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return value if value.is_finite() else None


@dataclass
class _Table:
    header: list[str]
    rows: list[tuple[int, tuple[Any, ...], dict[str, str]]]  # (file line, key, cells)
    duplicate_keys: int
    malformed_rows: int


def _reader(data: bytes) -> Any:
    return csv.reader(io.StringIO(data.decode("utf-8", errors="replace"), newline=""))


def _keyed(*datas: bytes) -> bool:
    """Whether every header has the row key's columns (else rows are matched by line number)."""
    return all(all(c in next(_reader(data), []) for c in ROW_KEY) for data in datas)


def _table(data: bytes, keyed: bool) -> _Table:
    reader = _reader(data)
    header = next(reader, [])
    seen: Counter[tuple[str, ...]] = Counter()
    rows, malformed = [], 0
    for cells in reader:
        if len(cells) != len(header):
            malformed += 1
            continue
        named = dict(zip(header, cells, strict=True))
        base = tuple(named[c] for c in ROW_KEY) if keyed else (str(reader.line_num),)
        seen[base] += 1
        rows.append((reader.line_num, (*base, seen[base]), named))
    return _Table(header, rows, sum(n - 1 for n in seen.values()), malformed)


def _key_view(key: tuple[Any, ...], keyed: bool) -> dict[str, Any]:
    view: dict[str, Any] = dict(zip(ROW_KEY, key[:3], strict=True)) if keyed else {"line": int(key[0])}
    if key[-1] > 1:
        view["occurrence"] = key[-1]
    return view


def _sha256s(data: Mapping[str, bytes], labels: tuple[str, str]) -> dict[str, str | None]:
    return {label: hashlib.sha256(data[label]).hexdigest() if label in data else None for label in labels}


def compare_csv(a: Path, b: Path, labels: tuple[str, str] = ("a", "b")) -> dict[str, Any]:
    """Telemetry CSV ``a`` against ``b``, row by row on the row key and column by column."""
    la, lb = labels
    present = {la: Path(a).is_file(), lb: Path(b).is_file()}
    data = {label: Path(p).read_bytes() for label, p in ((la, a), (lb, b)) if present[label]}
    keyed = _keyed(*data.values())
    tables = {label: _table(raw, keyed) for label, raw in data.items()}
    block: dict[str, Any] = {
        "present": present,
        "sha256": _sha256s(data, labels),
        "rows": {label: len(tables[label].rows) if label in tables else None for label in labels},
        "duplicate_row_keys": {label: tables[label].duplicate_keys if label in tables else None for label in labels},
        "malformed_rows": {label: tables[label].malformed_rows if label in tables else None for label in labels},
    }
    keys = ("byte_identical", "header_equal", "row_order_equal", f"rows_only_in_{la}", f"rows_only_in_{lb}",
            f"columns_only_in_{la}", f"columns_only_in_{lb}", "numeric_columns", "non_numeric_columns",
            "non_numeric_cells_differing", "first_difference", "quaternion")  # fmt: skip
    block.update(dict.fromkeys(keys))
    if len(tables) < 2:
        return block
    ta, tb = tables[la], tables[lb]
    block["byte_identical"] = data[la] == data[lb]
    common = [c for c in ta.header if c in tb.header and c not in ROW_KEY]
    b_rows = {key: (line, cells) for line, key, cells in tb.rows}
    a_keys = {key for _, key, _ in ta.rows}
    largest: dict[str, Decimal] = {}  # columns with a numeric cell pair: the largest |a - b|
    differing = dict.fromkeys(common, 0)  # numeric cell pairs that differ
    other_differing = dict.fromkeys(common, 0)  # cell pairs not numeric on both sides that differ (as text)
    first = None
    quaternion = all(c in common for c in QUATERNION)
    q_rows = q_flipped = 0
    q_largest: Decimal | None = None

    def difference(key, line_a, line_b, column=None, value_a=None, value_b=None, flipped=False):
        view = {"key": _key_view(key, keyed), f"line_{la}": line_a, f"line_{lb}": line_b,
                "column": column, la: value_a, lb: value_b}  # fmt: skip
        if flipped:  # the quaternion sign rule took this row's b as -b: the value shown is -b, as compared
            view.update({lb: _fixed(-_number(value_b)), "quaternion_sign": -1, f"{lb}_as_written": value_b})  # type: ignore[operator]
        return view

    for line, key, cells in ta.rows:
        other = b_rows.get(key)
        if other is None:
            first = first or difference(key, line, None)
            continue
        sign = 1
        if quaternion:  # final review m1: q and -q are one rotation
            qa, qb = [_number(cells[c]) for c in QUATERNION], [_number(other[1][c]) for c in QUATERNION]
            if None not in qa and None not in qb:
                plus = sum((x - y) ** 2 for x, y in zip(qa, qb, strict=True))  # type: ignore[operator]
                minus = sum((x + y) ** 2 for x, y in zip(qa, qb, strict=True))  # type: ignore[operator]
                sign = -1 if minus < plus else 1
                q_rows += 1
                q_flipped += sign == -1
                distance = min(plus, minus).sqrt()
                q_largest = distance if q_largest is None else max(q_largest, distance)
        for column in common:
            value_a, value_b = cells[column], other[1][column]
            number_a, number_b = _number(value_a), _number(value_b)
            if number_a is not None and number_b is not None:
                if column in QUATERNION and quaternion:
                    number_b = sign * number_b
                delta = abs(number_a - number_b)
                differs = delta != 0
                differing[column] += differs
                largest[column] = max(largest.get(column, delta), delta)
            else:
                differs = value_a != value_b
                other_differing[column] += differs
            if differs and first is None:
                flipped = sign == -1 and column in QUATERNION and number_b is not None and _number(value_a) is not None
                first = difference(key, line, other[0], column, value_a, value_b, flipped)
    if first is None:
        first = next((difference(key, None, line) for line, key, _ in tb.rows if key not in a_keys), None)
    block.update({
        "header_equal": ta.header == tb.header,
        "row_order_equal": [key for _, key, _ in ta.rows] == [key for _, key, _ in tb.rows],
        f"rows_only_in_{la}": len(a_keys - set(b_rows)),
        f"rows_only_in_{lb}": len(set(b_rows) - a_keys),
        f"columns_only_in_{la}": [c for c in ta.header if c not in tb.header],
        f"columns_only_in_{lb}": [c for c in tb.header if c not in ta.header],
        "numeric_columns": {
            c: {"max_abs_diff": float(largest[c]), "rows_differing": differing[c],
                "non_numeric_cells_differing": other_differing[c]}
            for c in common if c in largest
        },
        "non_numeric_columns": {c: {"cells_differing": other_differing[c]} for c in common if c not in largest},
        "non_numeric_cells_differing": sum(other_differing.values()),
        "first_difference": first,
        "quaternion": None if not quaternion else {
            "columns": list(QUATERNION), "rule": QUATERNION_RULE, "rows_compared": q_rows,
            "rows_sign_flipped": q_flipped, "max_distance": None if q_largest is None else float(q_largest),
        },
    })  # fmt: skip
    return block


def _contact_rows(data: bytes, row_type: str) -> tuple[int, list[tuple[int, str, bool, Decimal | None]], int]:
    """(lines, rows as (line, pair, is a begin, t), unparsed lines) of a ContactLoggerV3 file."""
    lines = data.decode("utf-8", errors="replace").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    rows, unparsed = [], 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line, parse_float=Decimal)
        except ValueError:
            unparsed += 1
            continue
        if not isinstance(row, dict) or row.get("type") != row_type:
            continue
        names = [row.get(k) for k in ("actor_a", "part_a", "actor_b", "part_b")]
        if not all(isinstance(name, str) for name in names):
            unparsed += 1
            continue
        pair = "|".join(sorted((f"{names[0]}/{names[1]}", f"{names[2]}/{names[3]}")))
        t = row.get("t")
        t = Decimal(t) if isinstance(t, (int, Decimal)) and not isinstance(t, bool) else None
        rows.append((number, pair, row_type == "preroll_begin" or row.get("event") == "begin", t))
    return len(lines), rows, unparsed


def first_contacts(rows: Iterable[tuple[int, str, bool, Decimal | None]]) -> dict[str, Decimal | None]:
    """Each pair's first-contact time: the ``t`` of its first begin row in file order (None: not a number)."""
    first: dict[str, Decimal | None] = {}
    for _, pair, begin, t in rows:
        if begin and pair not in first:
            first[pair] = t
    return first


def first_contact_order(first: Mapping[str, Decimal | None]) -> list[str]:
    """The pairs by first-contact time; a tie (the same physics step) by pair name; no time last, by name."""
    return sorted(first, key=lambda pair: (first[pair] is None, first[pair] or 0, pair))


def compare_contacts(a: Path, b: Path, row_type: str, labels: tuple[str, str] = ("a", "b")) -> dict[str, Any]:
    """contacts.jsonl / preroll_contacts.jsonl ``a`` against ``b``: the pair sets, the first-contact order
    (pairs only) and, apart, the first-contact times of the pairs on both sides."""
    la, lb = labels
    present = {la: Path(a).is_file(), lb: Path(b).is_file()}
    data = {label: Path(p).read_bytes() for label, p in ((la, a), (lb, b)) if present[label]}
    parsed = {label: _contact_rows(raw, row_type) for label, raw in data.items()}

    def side(index: int, count: Callable[[Any], int] = lambda v: v) -> dict[str, Any]:
        return {label: count(parsed[label][index]) if label in parsed else None for label in labels}

    pairs = {label: {pair for _, pair, _, _ in parsed[label][1]} for label in parsed}
    block: dict[str, Any] = {
        "present": present,
        "sha256": _sha256s(data, labels),
        "lines": side(0),
        "unparsed_lines": side(2),
        "contact_rows": side(1, len),
        "pairs": {label: len(pairs[label]) if label in pairs else None for label in labels},
    }
    keys = ("byte_identical", "pair_set_equal", f"pairs_only_in_{la}", f"pairs_only_in_{lb}",
            "first_contact_order_equal", "first_divergence", "first_contact_time_pairs_compared",
            "first_contact_time_max_abs_diff", "first_contact_time_max_abs_diff_pair")  # fmt: skip
    block.update(dict.fromkeys(keys))
    if len(parsed) < 2:
        return block
    first_a, first_b = first_contacts(parsed[la][1]), first_contacts(parsed[lb][1])
    order_a, order_b = first_contact_order(first_a), first_contact_order(first_b)
    divergence = next(
        (i for i in range(max(len(order_a), len(order_b))) if order_a[i : i + 1] != order_b[i : i + 1]), None
    )

    def at(order: list[str], first: Mapping[str, Decimal | None], i: int) -> dict[str, Any] | None:
        if i >= len(order):
            return None
        t = first[order[i]]
        return {"pair": order[i], "t": None if t is None else float(t)}

    timed = [p for p in order_a if first_a[p] is not None and first_b.get(p) is not None]
    largest: Decimal | None = None
    largest_pair = None
    for pair in timed:  # a tie keeps the earlier pair in side a's order
        delta = abs(first_a[pair] - first_b[pair])  # type: ignore[operator]
        if largest is None or delta > largest:
            largest, largest_pair = delta, pair
    block.update({
        "byte_identical": data[la] == data[lb],
        "pair_set_equal": pairs[la] == pairs[lb],
        f"pairs_only_in_{la}": sorted(pairs[la] - pairs[lb]),
        f"pairs_only_in_{lb}": sorted(pairs[lb] - pairs[la]),
        "first_contact_order_equal": order_a == order_b,
        "first_divergence": None if divergence is None else {
            "position": divergence, la: at(order_a, first_a, divergence), lb: at(order_b, first_b, divergence),
        },
        "first_contact_time_pairs_compared": len(timed),
        "first_contact_time_max_abs_diff": None if largest is None else float(largest),
        "first_contact_time_max_abs_diff_pair": largest_pair if largest else None,
    })  # fmt: skip
    return block


def compare_evidence(a: Path, b: Path, labels: tuple[str, str] = ("a", "b")) -> dict[str, Any]:
    """The four files of the replay check, evidence directory ``a`` against ``b`` (read only)."""
    a, b = Path(a), Path(b)
    files = {name: compare_csv(a / name, b / name, labels) for name in TELEMETRY_FILES}
    for name, row_type in CONTACT_FILES.items():
        files[name] = compare_contacts(a / name, b / name, row_type, labels)
    return files


# --- brightness ----------------------------------------------------------------------------------------
def _means(path: Path) -> dict[str, float]:
    import numpy as np
    from PIL import Image

    with Image.open(path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.float64)
    r, g, b = (float(v) for v in rgb.reshape(-1, 3).mean(axis=0))
    luma = float((rgb @ np.asarray(REC709)).mean())
    return {"mean_r": r, "mean_g": g, "mean_b": b, "mean_luma_rec709": luma}


def brightness(run_dir: Path, attempt: str | None = None) -> dict[str, Any]:
    """Mean R, G, B and Rec. 709 luma of top frames 0 and 1 and the follow frame of the accepted
    attempt (or ``attempt``), the frame-0 / frame-1 ratios; written to ``<run_dir>/brightness.json``."""
    run_dir = Path(run_dir)
    if attempt is None:
        accepted = (read_state(run_dir) or {}).get("accepted")
        if not accepted:
            raise Refused(f"{run_dir}: no accepted attempt in attempts.json")
        attempt = f"a{accepted}"
    frames = run_dir / attempt / "frames" / EPISODE
    follow = sorted(p for p in (frames / FOLLOW).glob("frame_*.png") if FRAME_FILE.fullmatch(p.name))
    if len(follow) != 1:
        raise Refused(f"{frames / FOLLOW}: {len(follow)} follow frames, not 1")
    k = int(FRAME_FILE.fullmatch(follow[0].name).group(1))  # type: ignore[union-attr]
    report = {}
    for name, camera, index in (("top_0", TOP, 0), ("top_1", TOP, 1), ("follow_tstar", FOLLOW, k)):
        path = frames / camera / f"frame_{index:06d}.png"
        if not path.is_file():
            raise Refused(f"{path} is missing")
        report[name] = {"path": str(path), "camera": camera, "capture_index": index, **_means(path)}
    ratio = {
        key.removeprefix("mean_"): (report["top_0"][key] / report["top_1"][key] if report["top_1"][key] else None)
        for key in ("mean_r", "mean_g", "mean_b", "mean_luma_rec709")
    }
    doc = {
        "schema_version": BRIGHTNESS_SCHEMA,
        "run_id": run_dir.name,
        "attempt": attempt,
        "luma": "Rec. 709 luma Y' = 0.2126 R + 0.7152 G + 0.0722 B of the 8-bit encoded values, mean over all pixels",
        "frames": report,
        "ratio_frame0_to_frame1": ratio,
    }
    write_json(run_dir / "brightness.json", doc)
    return doc


# --- command line ------------------------------------------------------------------------------------
def _log_to(path: Path) -> Callable[[str], None]:
    def log(message: str) -> None:
        line = f"{now().isoformat(timespec='seconds')} wp10_render: {message}"
        print(line, flush=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    return log


def _redress(args: argparse.Namespace) -> bool:
    return bool(getattr(args, "redress", False))


def _raw_root(redress: bool = False) -> Path:
    root = Path(REDRESS_RAW_ROOT if redress else RAW_ROOT)
    try:
        require_under_raw(root)
    except ValueError as exc:
        raise Refused(str(exc)) from None
    return root


def _deliver_root(redress: bool = False) -> Path:
    return Path(REDRESS_DELIVER_ROOT if redress else DELIVER_ROOT)


def _plan(args: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The plan (``plan`` and ``run``) and, in redress mode (``--redress``), its summary (``redress_summary``, also in
    plan.json): refused unless every capture worktree of the mode is clean at its pin."""
    doc = read_request(args.request, args.request_sha256)
    redress = _redress(args)
    if not redress:
        pins = check_capture_pins((str(source.worktree), source.pin) for source in SOURCES)
        plan, summary = build_plan(doc, args.top_first_index, SOURCES), None
    else:
        layers = list(args.redress_layers or REDRESS_LAYERS_DEFAULT)
        pins = check_capture_pins((str(source.worktree), source.pin) for source in REDRESS_SOURCES)
        result = plan_redress(doc, args.top_first_index, layers, REDRESS_SOURCES, SOURCES)
        plan, summary = result["entries"], redress_summary(result, layers)
    write_json(
        _raw_root(redress) / "plan.json",
        plan_document(plan, args.request, args.request_sha256.lower(), args.top_first_index, pins, summary),
    )
    return plan, summary


def print_redress_summary(summary: Mapping[str, Any]) -> None:
    """The redress plan's neutral report: the layers, per base (source) and kind the runs, and the runs without a base."""
    print(f"redress layers: {','.join(summary['layers'])}")
    for name, base in summary["bases"].items():
        template = base["template"] or {}
        print(f"redress base {name}: {base['worktree']} (tip {base['base']}), apply record {base['record']}, redress template "
              f"{template.get('sha256')} ({template.get('origin')})")  # fmt: skip
        for kind, run_ids in base["kinds"].items():
            print(f"  {kind}: {len(run_ids)}" + (": " + ", ".join(run_ids) if run_ids else ""))
    none = summary["no_redress_base"]
    print(f"{NO_REDRESS_BASE}: {len(none)} (not planned in this mode)" + (": " if none else ""))
    for row in none:
        kinds = ",".join(row["kinds"]) if row["kinds"] is not None else "unreadable"
        print(f"  {row['run_id']}: {row['source']}, {kinds}")
    print(f"not a redress run (no humanoid, no pedestrian): {summary['not_redress']['count']}")


def cmd_plan(args: argparse.Namespace) -> int:
    plan, redress = _plan(args)
    for e in plan:
        clip = f"{e['clip_indices'][0]}..{e['clip_indices'][-1]}" if e["clip_indices"] else "-"
        flags = f"; flagged: {', '.join(e['flags'])}" if e["flags"] else ""
        if any(flag in e["flags"] for flag in RENDER_FLAGS):
            flags += f" ({_neutral(e['playback_samples_problem'])})"
        box = e["top_bounds"]["argument"] if e["top_bounds"] else "-"
        water = ", water " + ", ".join(s["hazard_id"] for s in e["water_surfaces"]) if e["water_surfaces"] else ""
        kinds = ", " + "+".join(e["redress_kinds"]) if redress is not None and e["redress_kinds"] else ""
        print(f"{e['run_id']}: {e['source']}{kinds}, k* {e['tstar_index']}, top_first {e['top_first_index']}, clip {clip}, "
              f"box {box}{flags}{water}")  # fmt: skip
    flagged = [e["run_id"] for e in plan if e["flags"]]
    wet = water_run_ids(plan)  # Lane D addendum 4: the runs that get a water surface
    print(f"water: {len(wet)} entries with water" + (": " + ", ".join(wet) if wet else ""))
    if redress is not None:
        print_redress_summary(redress)
    print(f"plan: {len(plan)} entries, {len(flagged)} flagged, {len(wet)} with water: {_raw_root(_redress(args)) / 'plan.json'}")
    return EXIT_INCOMPLETE if flagged else 0


@contextmanager
def _driver_lock(raw_root: Path) -> Iterator[None]:
    """One driver at a time (``run`` and ``finalize-failed``): a non-blocking flock under RAW_ROOT."""
    raw_root.mkdir(parents=True, exist_ok=True)
    with (raw_root / LOCK_NAME).open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(f"another wp10_render run holds {raw_root / LOCK_NAME}") from None
        yield


def cmd_finalize_failed(args: argparse.Namespace) -> int:
    if not RUN_ID.fullmatch(args.run_id):
        raise Refused(f"run id {args.run_id!r} does not match {RUN_ID.pattern}")
    raw_root = _raw_root(_redress(args))
    with _driver_lock(raw_root):
        path = finalize_failed(raw_root, _deliver_root(_redress(args)), args.run_id, args.reason)
    print(f"finalize-failed: {path}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    raw_root = _raw_root(_redress(args))
    uv = shutil.which("uv")
    if uv is None:
        raise Refused("uv is not on PATH")
    with _driver_lock(raw_root):
        plan, _redress_summary = _plan(args)
        ctx = Context(
            raw_root=raw_root, deliver_root=_deliver_root(_redress(args)), launcher=launch, uv=uv, size=FRAME_SIZE,
            baseline=args.baseline, log=_log_to(raw_root / LOG_NAME),
        )  # fmt: skip

        def stop(signum: int, frame: Any) -> None:
            raise Stopped(signum)

        previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
        try:
            return run_plan(plan, ctx, args.only)
        except Stopped as exc:
            ctx.log(f"stopped by signal {exc.signum}; the attempt in progress counts as interrupted")
            return 128 + exc.signum
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def cmd_compare(args: argparse.Namespace) -> int:
    raw_root, out = _raw_root(), Path(os.path.abspath(args.out))
    if os.path.commonpath([os.path.realpath(raw_root), os.path.realpath(out)]) != os.path.realpath(raw_root):
        raise Refused(f"--out {out} is not below {raw_root}")
    for directory in (args.a, args.b):
        if not Path(directory).is_dir():
            raise Refused(f"{directory} is not a directory")
    doc = {
        "schema_version": COMPARE_SCHEMA,
        "a": str(args.a),
        "b": str(args.b),
        "files": compare_evidence(args.a, args.b),
    }
    write_json(out, doc)
    print(f"compare: {out}")
    return 0


def cmd_brightness(args: argparse.Namespace) -> int:
    if not RUN_ID.fullmatch(args.run_id):
        raise Refused(f"run id {args.run_id!r} does not match {RUN_ID.pattern}")
    if args.attempt is not None and not ATTEMPT_DIR.fullmatch(args.attempt):
        raise Refused(f"--attempt {args.attempt!r} is not a<n>")
    doc = brightness(_raw_root(_redress(args)) / args.run_id, args.attempt)
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Exit codes: 0 done; 4 plan: an entry flagged, run: an entry without its deliverable "
        "(refused, still incomplete, exhausted, FAILED.txt, flagged, error); 5 run: the batch stopped early "
        "(three refusals in a row, two entries in a row exhausted, with a render defect or with a Defect of the accepted "
        "attempt's frames, or lockrun exit 97); 2 refused (also finalize-failed's refusals); 128 + N stopped by signal N.",
    )  # fmt: skip
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("plan", "write RAW_ROOT/plan.json (with --redress: REDRESS_RAW_ROOT/plan.json)"), ("run", "replay and deliver"),
    ):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("--request", type=Path, default=REQUEST_PATH, help="Lane D's wp10_render_request.json")
        command.add_argument("--request-sha256", required=True, help="the request's sha256 (refused otherwise)")
        command.add_argument(
            "--top-first-index", type=int, choices=(0, 1), required=True,
            help="the top camera's capture index for top_first.png: 0 (Lane D addendum 2 section 1, after "
            "the trial measured frame 0 lit; 1 is still accepted, and the rule text then says it differs)",
        )  # fmt: skip
        command.add_argument(
            "--redress", action="store_true",
            help="redress mode (Round 7, PM R295, R299): only the runs whose telemetry has a humanoid or a pedestrian, "
            "replayed on the redress worktrees (REDRESS_SOURCES: Lane C's redress tip plus the capture commits, the WP1 "
            "parents on the v4 redress) with --redress-record and --redress-layers; a run on a base without any redress "
            f"source would be listed as '{NO_REDRESS_BASE}' and not planned (none with the real sources). Raw output under "
            "REDRESS_RAW_ROOT, deliverables under REDRESS_DELIVER_ROOT",
        )
        command.add_argument(
            "--redress-layers", type=parse_redress_layers, default=None, metavar="NAME[,NAME...]",
            help="with --redress: the layers kept (default " + ",".join(REDRESS_LAYERS_DEFAULT) + "; names from the same list)",
        )
        if name == "run":
            command.add_argument("--only", nargs="+", metavar="RUN_ID", help="only these entries")
            command.add_argument(
                "--baseline", action="store_true",
                help="trial only: also one --wp10 --no-frames replay per entry in its frozen worktree",
            )  # fmt: skip
    compare = sub.add_parser("compare", help="compare two evidence directories")
    compare.add_argument("a", type=Path)
    compare.add_argument("b", type=Path)
    compare.add_argument("--out", type=Path, required=True, help="a JSON path below RAW_ROOT")
    finalize_text = (
        "write FAILED.txt, after the controller has looked, for a render defect, a plan-flagged telemetry defect "
        "(telemetry_sample_missing, telemetry_duplicate_row) or an exhausted run (five launches, each an infrastructure "
        "failure)"
    )
    final = sub.add_parser("finalize-failed", help=finalize_text, description=finalize_text)
    final.add_argument("run_id")
    final.add_argument("--redress", action="store_true", help="the redress mode's roots (see plan --redress)")
    final.add_argument(
        "--reason", required=True, help="one neutral line (no sealed word), appended after the recorded cause"
    )
    bright = sub.add_parser("brightness", help="frame 0 / frame 1 brightness of the accepted attempt")
    bright.add_argument("run_id")
    bright.add_argument("--attempt", default=None, help="a<n> instead of the accepted attempt")
    bright.add_argument("--redress", action="store_true", help="the redress mode's roots (see plan --redress)")
    return parser


COMMANDS: Final = {
    "plan": cmd_plan, "run": cmd_run, "finalize-failed": cmd_finalize_failed, "compare": cmd_compare,
    "brightness": cmd_brightness,
}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if getattr(args, "redress_layers", None) is not None and not args.redress:
        parser.error("--redress-layers needs --redress")
    try:
        return COMMANDS[args.command](args)
    except Refused as exc:
        print(f"wp10_render: refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    raise SystemExit(main())
