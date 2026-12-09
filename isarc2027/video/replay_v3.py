"""Replay one archived Stage 3.1 / site-task execution in Unity with frame capture on.

    uv run --project <old-repo worktree> --frozen python video/replay_v3.py \\
        --record <record.json> --execution <n|selected> --seed <job seed> \\
        --out <VIDEO_ROOT>/raw/<clip>/<name> [--dry-run]

    ... --mev <task_id> --arm memory_off|memory_on --round <n> --seed <job seed> --out ...

    ... --wp10 --capture-patch-base <commit> --camera top=top_down_fit:all \
        --camera follow=follow:<k> --capture-episodes hazard \
        (--record <record.json> --execution <n> | --evidence-job <dir> --run-id <id>) --seed ... --out ...

``--mev`` (instead of ``--record``) replays one execution of the Stage 3.1 memory evaluation, located
in the new repository's ``data/stage31/mev_comparison.json`` at ``origin/main`` (``video/replay_mev.py``).

Run from this clone's root. The script runs in the OLD repository's environment (the rc3 worktree for
3.1, the site worktree for site tasks): the job, the suite command, the worker lock and the verifier
are that repository's own code, imported lazily so the pure parts (``verdicts_match``, the preflight
refusals) also import in the video venv.

What a replay is (R5, R6):

* the job is the counted execution's stored ``job.json``, with only ``demo_frames`` added
  (1280x720 at 25 fps, or the ``--frames-fps`` rate, through rc3's ``demo_frames_request`` /
  ``demo_frames_block``) and the output path ``summary_path`` moved under ``--out``; ``capture`` and
  every other key are byte-identical;
* the suite command is the counted executor's (``UnityV3Executor.execute`` as ``build_pipeline``
  configures it: shader cache off, library cache off, the episode PlayMode filter, no EditMode, the
  infra policy's watchdog), with the job and suite timeouts scaled by the executor's own capture factor;
* the verdict is recomputed from the replay's evidence by the counted run's verifier
  (``scenelab.stage31.verifier.make_verifier``) and compared with the record's stored verdict.

Layout under ``--out`` (the deliverables): ``evidence/`` (the suite's output: job.json,
summary.json, ...), ``frames/`` (``<episode>/frame_*.png`` and ``frames.json``), ``frames.sha256``,
``suite.stdout.log``, ``suite.stderr.log`` and ``replay.json``.

Frames (U6): Unity writes them to a run-specific staging directory on the NVMe system disk,
``<worktree>/var/frames/<run_id>-<time>/`` (git-ignored; writing them straight to the ``/mnt/cold``
HDD made the cap 7 test overrun its 180 s timeout). After the run they are copied to
``--out/frames``, every file's sha256 is compared with its staged copy, and only then is the staging
directory removed. ``--frames-size WxH`` (default 1280x720) sets the capture size; any other
size needs ``--frames-size-reason``, which replay.json records together with the size to upscale to.

Capture rate (V3a): ``--frames-fps {5,10,25,50}`` (default 25) is the rate Unity captures at; each
divides the 50 Hz episode frame (20 ms), so a 30 s episode yields 1500 / (50 / fps) frames: 150, 300,
750 or 1500. Everything that assumed 25 follows the rate: the job's ``demo_frames.fps``, the
``fps`` every episode's ``frames.json`` must say (``frames_report``), the exit-0 rule "every episode
has its frames", and replay.json ``frames_capture.fps``. Another rate than the default also
requires the whole-episode frame count (``expected_frame_count``) of every episode; the default
keeps the check it always had (``frames.json`` count = the files on disk, 750 in all 39 recorded
episodes). No clip accepts a recording that is not 25 fps (``clip_common.check_replay_run``).
Review cut v3 is recorded at 25 fps; the blind-review frames of Lane D at 10 fps.

``--no-frames`` is a DIAGNOSTIC mode (V9b): the job is the stored job as counted (no ``demo_frames``;
only ``summary_path`` differs), the suite budget is the counted one (no capture factor), nothing is
captured, and the same verdict comparison runs. replay.json then says ``capture: none`` and
``purpose: diagnostic``, and ``clip_common.check_replay_run`` refuses it, so no clip can use it.

Telemetry (U5, R42: recorded, never an acceptance condition): replay.json ``telemetry`` compares
every ``telemetry/*.csv`` / ``telemetry.csv`` of the stored execution's evidence (the record's
``evidence_dir``, read only, or the ``--stored-evidence`` copy) with the replay's, ``frame_ms``
removed: ``status`` identical / differs / no_telemetry / unavailable (with the error),
``identical`` (= ``identical_without_frame_ms``), per file sha256 and the first difference. It is
filled for every replay, formal runs included; ``video/telemetry_compare.py`` computes the same
offline for a replay made before it existed.

Redress (task 19 §3): ``--redress-record`` names the apply record of Lane C's appearance layer in
this worktree (``video.redress``, Lane C's FORMAT.md v1). The preflight then runs
``video.redress.check_worktree``: the base's template (git objects) is the archived run's, the
commits since the base are the manifest's patches (each patch file's sha256 = manifest = SHA256SUMS =
apply record, each commit's tree = the patch's ``result_tree``, HEAD's tree = ``final_tree``), the
untracked and ignored template files are exactly the A02 install set with their sha256; and the
worktree's template (scenelab's ``template_sha256``) must equal the manifest's
``template_sha256.redress`` instead of the archived template. replay.json ``redress`` records the
FORMAT version, the MANIFEST sha256, base tag and commit, every patch's sha256 and result tree,
HEAD, the final tree and both templates (None for the archived build).

WP10 expert-review frames (PM R194, R199; plan ``2026-11-12-wp10-frames``):

* ``--capture-patch-base <commit>`` (with ``--redress-record`` only under ``--wp10``: see Round 7 below): the worktree is ``<commit>`` plus
  plain commits that only modify ``CAPTURE_PATCH_PATHS`` (Task 1's two-camera
  ``DemoFrameCaptureV3`` and its tests, Task 4's ``[Timeout]`` in ``ManualEpisodeTests.cs`` and Task 7's
  playback branch in ``EpisodeRunnerV3.cs`` with a guard test's allowlist entry in
  ``HumanoidGateCoverageV3Tests.cs``: no other path, no added or removed file, no ``.meta``, no merge);
  ``<commit>`` is an ancestor of HEAD; its template (git objects, ``video.redress.template_sha256_at``)
  is the archived ``summary.json`` template; the tracked tree is clean and the worktree's template is
  the template at HEAD. ``compare_setup`` then takes HEAD's template for the archived one. replay.json
  ``capture_patch`` (also in ``setup_checks``): base, HEAD, every commit's paths, each changed file
  (blob ids, mode, sha256 at base and HEAD), the templates and the failures.
* ``--camera NAME=FRAMING[:FRAMES]`` (repeatable; FRAMING ``top_down_fit`` or ``follow``; FRAMES
  ``all``, the default, or ascending capture indices ``3,7``), ``--camera-bounds
  NAME=cx,cy,cz,sx,sy,sz`` (the box a top_down_fit camera fits: Task 4's ``bounds``, the numbers taken
  as C# floats) and ``--capture-episodes NAME[,NAME]`` add ``cameras`` (with ``bounds``) / ``episodes``
  to the job's ``demo_frames`` (after ``demo_frames_block``; the rules of the C# parser,
  ``video.frames.check_cameras``). Cameras need ``--capture-patch-base`` and a
  ``DemoFrameCaptureV3.cs`` that differs between the base and HEAD (the frozen code ignores
  ``cameras``); capture episodes need cameras and must be episodes of the job. ``frames/`` is then
  ``<episode>/<camera>/frame_<k:06d>.png`` + ``frames.json``, checked by
  ``video.frames.camera_frames_report`` instead of ``frames_report`` (a top camera's frames.json must
  name the box's source, an orientation, and with ``--camera-bounds`` the requested box to float32
  rounding); replay.json ``frames_capture`` adds ``cameras`` and ``episodes``.
* ``--expect-evidence-dir DIR`` (with ``--record``): refused unless the execution's recorded
  ``evidence_dir`` resolves to DIR (the archive a caller compares the replay with).
* ``--playback`` (PM R222, Lane D addendum 3; needs ``--wp10``, ``--camera``, ``--capture-patch-base`` and
  ``--capture-episodes hazard``): kinematic playback of the ARCHIVED telemetry instead of a re-simulation.
  The job's ``demo_frames.playback`` is ``{"actors", "rotations"}``, the absolute paths of the stored
  execution's ``telemetry/actors.csv`` and ``telemetry/rotations.csv`` (the record's ``evidence_dir``, its
  ``--stored-evidence`` copy or ``--evidence-job DIR``; read only; refused when one is missing); the
  capture code (Task 7: ``EpisodeRunnerV3.cs``, one more ``CAPTURE_PATCH_PATHS`` file) then places every
  part at its archived pose each frame, with no physics, and writes ``frames/hazard/playback.json``.
  ``video.frames.camera_frames_report`` requires that file: ``schema_version`` ``video-wp10-playback/v1``
  and, for each of the two files, the sha256 the capture read equal to the stored file's (a problem makes
  the launch incomplete). replay.json ``frames_capture.playback`` records the two paths.
* Redress plus the capture patch (Round 7, PM R295; ``--wp10 --redress-record R --capture-patch-base <redress tip>``):
  the worktree is Lane C's redress tip (``<commit>``, the apply record's HEAD) plus the capture commits. The redress
  preflight (``video.redress.check_worktree(tip=<commit>)``) runs against that commit instead of HEAD (the worktree need
  only belong to the apply record's repository, not be its worktree), and the template on disk is not the manifest's:
  the redress tip's template from git objects plus the A02 install set must be, and ``check_capture_patch`` checks that
  only ``CAPTURE_PATCH_PATHS`` changed between the tip and HEAD (plain commits) and that the worktree's template is the
  template at HEAD, with the A02 install set added to the git objects (``compare_setup`` takes that one as the observed
  template's expectation). replay.json records both results (``setup_checks.redress`` and ``capture_patch``; ``redress``
  is the apply record's provenance as always). Any other combination of the two options is refused as before.
* ``--redress-layers NAME[,NAME...]`` (needs ``--redress-record`` and ``--camera``; names from
  ``video.frames.REDRESS_LAYER_NAMES``: humanoid, pedestrian, gear_humanoid, gear_pedestrian): the layers of the redress
  kept at capture time, every other one undone. Distinct names, and the C# dependency rules (``gear_humanoid`` needs
  ``humanoid``, ``gear_pedestrian`` needs ``pedestrian`` or ``humanoid``) are refused before any launch
  (``video.frames.check_redress_layers``). The job's ``demo_frames.redress_layers`` is the list in the CANONICAL order
  (the order of ``REDRESS_LAYER_NAMES``, whatever order was given: Task 18's capture writes ``kept`` in it), and
  ``video.frames.camera_frames_report`` requires every camera's frames.json ``redress_layers`` (``kept`` = that list, the six
  counts ``deactivated_objects``, ``reenabled_renderers``, ``humanoid_avatars``, ``pedestrian_avatars``, ``gear_humanoid``,
  ``gear_pedestrian``); without the option the key must be absent. replay.json ``frames_capture.redress_layers`` records
  the list (None without the option).
* ``--water-surfaces`` (Round 4, PM R236 (b), Lane D addendum 4; needs ``--wp10``, ``--camera`` and ``--playback``):
  the archived scenes draw water as a pit only, so the capture also draws one flat opaque surface for every hazard of
  ``kind == "water"`` in the as_built of the scene the captured episode builds. The job's
  ``demo_frames.water_surfaces`` is ``[{hazard_id, source, polygon, y}]`` (possibly ``[]``; ``y`` = surface_y_m - 0.005,
  0.005 m BELOW the declared surface: Lane D addendum 5), ``video.frames.water_surfaces`` applied to the STORED
  execution's ``build_manifest.json`` (the same evidence directory ``--playback`` reads; that file only): the hazard
  episode is the job's main scene, so ``as_built``; any other captured episode is refused. ``video.frames.camera_frames_report`` then requires every camera's frames.json
  ``visual_overlays`` to be exactly those surfaces (hazard id, source, polygon and y to float32, the fixed material,
  shader and colour, no collider, not in the telemetry; a difference makes the launch incomplete). replay.json
  ``frames_capture.water_surfaces`` records the request (None without the option).
* Held lock: when ``SCENELAB_WORKER_LOCK_HELD`` is set (by the lock's holder, the WP10 lockrun), the
  worker turn is the old repository's ``held_worker_lock(LANE, purpose)`` instead of
  ``fair_worker_lock`` (refused, exit 2, when nobody holds the lock), and the suite gets the
  holder's variable unchanged, so it takes its held path too. replay.json ``suite.lock_mode`` /
  ``lock_holder`` then say so.
* ``--evidence-job <dir> --run-id <id>`` (instead of ``--record``/``--mev``; needs ``--wp10``; the id
  at most 63 characters, so the lock purpose fits the lock's 80-character token): a run without a
  record (a WP1 parent). Its stored job is ``<dir>/job.json`` (``--seed`` must be its
  seed), the setup checks read ``<dir>/summary.json`` and ``episode_receipt.json``, the telemetry is
  compared with ``<dir>``; no task set is read and no verdict is recomputed or compared. replay.json
  ``record`` is None, ``evidence_job`` names the directory, the job and the id, and
  ``verification`` is ``{"status": "not_computed", "reason": "no run record (WP1 parent)"}``.
* ``--wp10``: cameras and ``--capture-patch-base`` are required unless ``--no-frames`` (the
  frozen-worktree baseline); ``--mev`` is not taken. No WP10 replay is picked, refused or retried by
  a verdict (R199, registration section 4): a stored verification that cannot be compared
  (``stored_verdict_problem``) is recorded in replay.json and the comparison skipped, not refused
  (ruling A). Complete or not is decided from what the launch produced, never from the suite's
  functional exit code (final review I1, ``wp10_problems``): exit 4 (incomplete) when the suite
  timed out or was killed by a signal, its summary is missing, unreadable or reports an
  infrastructure stop (``suite_summary``), a file of ``evidence_presence`` (evidence and telemetry
  the stored run has) is missing or could not be checked, the replayed telemetry ends before the
  stored run's (``telemetry_extent``: last episode time ``t``) or could not be checked, or the frames
  fail their report; otherwise 0, whatever the comparison says. A functional suite exit with
  complete artefacts, a verifier that raised (``infra_error``) or a step after the launch that
  failed (``post_run_problems``) is recorded in replay.json (``wp10.notes``) and decides nothing.
  Refusals are 2 as always. replay.json keeps the comparison and adds ``acceptance:
  "wp10_r199_first_complete"`` and ``wp10`` (complete, problems, notes, evidence, telemetry_extent).
  Nothing printed to stdout/stderr names a verdict or the comparison (Global Constraint 1): every
  launch ends with exactly one status line on stderr, ``replay_v3: wp10 complete: <path>`` (exit 0)
  or ``replay_v3: wp10 incomplete: <path>`` (exit 4), ``<path>`` the absolute ``replay.json`` or,
  after an unexpected error or an interrupt, the traceback file ``--out/replay_v3.traceback.txt``
  (named even if it could not be written). The launch begins when ``evidence/job.json`` is written
  (the driver's launch marker); such an error before that is a refusal line instead (exit 2).

The disposable Unity workspace (R13) is where the counted runs had it: the suite's default
``<worktree>/var/ws/stage31-<token>-*`` (git-ignored, on the NVMe system disk; never ``/data``, and
not the ``/mnt/cold`` HDD, whose cold project import outran the load watchdog). After the run only
the workspace this run created is removed (``--keep-workspace`` keeps it); nothing else under
``var/`` is touched. Unity's temporary files and sockets stay in the system ``/tmp``, as in the
counted runs.

Exit codes:
  0  match: the replay's verdicts equal the record's and every episode has its frames
     (1280x720, at the --frames-fps rate, 25 by default)
  3  mismatch: the verdicts differ; stop, the clip cannot be used
  2  refused before any launch: output path, reserved calendar window, running Stage 3.1 unit,
     or the record, job and worktree disagree
  4  incomplete: no verdict (an infrastructure failure, as the counted executor classifies it), or
     the verdicts match but frames are missing or of the wrong size or rate
  With --wp10 the exit code never encodes the verdict comparison or the suite's functional exit
     (R199): 4 only when the suite timed out or was killed, its summary is missing, unreadable or
     reports an infrastructure stop, a stored evidence or telemetry file is missing from the replay
     or the evidence check could not run, the replayed telemetry ends early, or the frames fail
     their report (or an unexpected error after the launch); 0 otherwise; 2 refused, as above (or
     an unexpected error before the launch). A launch ends with one stderr line:
     "replay_v3: wp10 complete: <path>" (0) or "replay_v3: wp10 incomplete: <path>" (4)

No model is called: nothing here loads an API key, and model credentials are dropped from the suite's
environment.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Final

_CLONE_ROOT = Path(__file__).resolve().parents[1]
if str(_CLONE_ROOT) not in sys.path:  # run as a script from the old repository's environment
    sys.path.insert(0, str(_CLONE_ROOT))

from video import preflight, replay_mev
from video.frames import (  # noqa: F401 (re-exported: the tests and V5/V7 use these names here)
    CAMERA_FRAMES_SCHEMA,
    CAMERA_NAME,
    FRAME_FPS,
    FRAME_FPS_CHOICES,
    FRAME_SIZE,
    PLAYBACK_EPISODE,
    PLAYBACK_TELEMETRY,
    REDRESS_LAYER_NAMES,
    REDRESS_LAYERS_KEY,
    TOP_ORIENTATIONS,
    WATER_AS_BUILT,
    WATER_KEY,
    camera_frames_report,
    camera_indices,
    check_bounds,
    check_cameras,
    check_capture_episodes,
    check_frame_fps,
    check_redress_layers,
    check_water_surfaces,
    expected_frame_count,
    frame_fps,
    frames_report,
    frames_staging_dir,
    manifest_water_surfaces,
    move_frames,
    parse_size,
    png_size,
    top_orientation,
    water_job,
)
from video.frames import file_sha256 as _file_sha256  # noqa: F401
from video.frames import sha256_text as _sha256_text  # noqa: F401
from video.replay_common import (
    EXIT_INCOMPLETE,
    EXIT_MATCH,
    EXIT_MISMATCH,
    EXIT_REFUSED,
    LANE,
    POST_RUN_MARGIN_S,
    Incomplete,
    Refused,
    calendar_check,
    lookahead_seconds,
    require_outside_data,
    scrubbed_environment,
)
from video.replay_common import attempt as _attempt
from video.replay_common import entries as _entries
from video.replay_common import git_head as _git_head
from video.replay_common import require_under_raw as _require_under_raw
from video.replay_common import running_s31_units as _running_s31_units
from video.replay_common import write_json as _write_json

CALENDAR_PATH = preflight.CALENDAR_PATH  # read at call time (tests)
# The executor's verdict for a suite that failed before any episode verdict (execute.py): a stored
# execution with it has no physics verdict a replay could reproduce.
SUITE_FAILURE_PREDICATES: Final = frozenset({"build_and_episode"})
FRAMES_KEY: Final = "demo_frames"
OUTPUT_PATH_KEYS: Final = ("summary_path",)
SCHEMA: Final = "isarc27-video-replay/v1"

# The task set each record's task_kind was counted from (relative paths: the worktree's repo root).
# The 3.1 official run read the sealed O1/O2 sets from /data (scenelab-s31-official.service).
TASK_SET_FILES: Final[dict[str, str]] = {
    "C": "benchmarks/stage31/C.json",
    "O1": "/data/scenelab-stage31/sealed/O1.json",
    "O2": "/data/scenelab-stage31/sealed/O2.json",
    "W1": "benchmarks/isarc27/site.json",
    "W2": "benchmarks/isarc27/site.json",
    "W3": "benchmarks/isarc27/site.json",
    "WD": "benchmarks/isarc27/site-dev.json",
    # the MEV run's task set (its ledger's task_set_sha256 is that of this file at rc3)
    "MEV": "benchmarks/stage31/MEV.json",
}
# Episode directory names the Unity side writes frames under (ManualEpisodeTests: DemoRequest).
EPISODES: Final = (
    ("hazard", None),
    ("control", "control_scene"),
    ("forced_entry", "forced_entry_scene"),
)
# WP10 (Task 2a): the only files a capture-patched worktree changes since its base (old repo root).
CAPTURE_PATCH_PATHS: Final = (
    "UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/DemoFrameCaptureV3.cs",  # must change (--camera)
    "UnityProjectV3/Assets/SceneLabV3/Tests/EditMode/DemoFrameCaptureV3Tests.cs",
    "UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/DemoFrameCapturePlayModeV3Tests.cs",
    # Task 4: [Timeout(1800000)] on the episode tests (Unity's 180 s default cut heavy scenes)
    "UnityProjectV3/Assets/SceneLabV3/Tests/PlayMode/ManualEpisodeTests.cs",
    # Task 7 (PM R222): the playback branch of the episode runner (kinematic playback of the telemetry)
    "UnityProjectV3/Assets/SceneLabV3/Runtime/Episode/EpisodeRunnerV3.cs",
    # Task 7: a guard test's allowlist entry for the playback runner (EditMode; nothing else in that file)
    "UnityProjectV3/Assets/SceneLabV3/Tests/EditMode/HumanoidGateCoverageV3Tests.cs",
)
# Set by the worker lock's holder (scenelab.contracts.v2.campaign.LOCK_HELD_ENV in the old repo).
LOCK_HELD_ENV: Final = "SCENELAB_WORKER_LOCK_HELD"
WP10_ACCEPTANCE: Final = "wp10_r199_first_complete"
# --run-id of a run without a record: a path component and part of the lock purpose, at most 63
# characters so "video-diagnostic-<run id>" fits the worker lock's 80-character token.
RUN_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
# The worker lock's lane/purpose token (scenelab.ops.worker_lock._TOKEN in the old repo).
LOCK_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+-]{0,79}")
PARENT_VERIFICATION: Final = {"status": "not_computed", "reason": "no run record (WP1 parent)"}
# What a completed WP10 suite leaves that the stored run has (Global Constraint 1's readable files;
# only their presence is checked here) besides telemetry/*.csv and telemetry.csv.
WP10_EVIDENCE_FILES: Final = (
    "summary.json",
    "episode_receipt.json",
    "build_manifest.json",
    "contacts.jsonl",
    "preroll_contacts.jsonl",
)
TRACEBACK_NAME: Final = "replay_v3.traceback.txt"
_INDEX: Final = re.compile(r"0|[1-9][0-9]*")

# --- pure helpers ---------------------------------------------------------------------------


def _canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def diff_keys(original: Mapping[str, Any], replayed: Mapping[str, Any]) -> list[str]:
    """Top-level job keys whose canonical JSON differs (or that only one side has)."""
    keys = set(original) | set(replayed)
    return sorted(
        key
        for key in keys
        if key not in original
        or key not in replayed
        or _canonical(original[key]) != _canonical(replayed[key])
    )


def verdict(verification: Mapping[str, Any]) -> dict[str, Any]:
    """The verdict fields of a stored or replayed verification (never its metrics).

    Every PASS/FAIL flag the verification carries: each predicate (hazard, ``control_*`` and cap 7's
    ``forced_entry_*`` episode), compile fidelity, the benign control's pass flag; every outcome code
    (hazard and control); the safety violation; and whether an error was raised (its text holds paths,
    so only its presence counts). ``passed`` is ``Verification.passed`` recomputed from those fields.
    Predicates that are not a mapping (a malformed stored record) count as none: this never raises on
    a verdict-shaped input, so such an input never decides an exit code.
    """
    raw = verification.get("predicates")
    predicates = {str(k): bool(v) for k, v in raw.items()} if isinstance(raw, Mapping) else {}
    compile_fidelity = bool(verification.get("compile_fidelity"))
    control_passed = verification.get("control_passed")
    safety_violation = verification.get("safety_violation")
    error_present = verification.get("error") is not None
    failed = (not compile_fidelity) or control_passed is False or not all(predicates.values())
    return {
        "passed": bool(predicates)
        and safety_violation is None
        and not failed
        and not error_present,
        "predicates": predicates,
        "compile_fidelity": compile_fidelity,
        "control_passed": control_passed,
        "outcome_code": verification.get("outcome_code"),
        "control_outcome_code": verification.get("control_outcome_code"),
        "safety_violation": safety_violation,
        "error_present": error_present,
    }


def is_suite_failure(verification: Mapping[str, Any]) -> bool:
    """The executor's suite-failure verdict (``{"build_and_episode": False}``), not an episode's."""
    predicates = verification.get("predicates")
    return isinstance(predicates, Mapping) and set(predicates) <= SUITE_FAILURE_PREDICATES


def stored_verdict_problem(verification: Any) -> str | None:
    """Why a stored execution cannot be replayed for a verdict comparison, or None.

    Its verification must exist, carry predicates, and not be the suite-failure verdict: any
    failed replay produces that same verdict, so it would "match" whatever went wrong.
    """
    if not isinstance(verification, Mapping):
        return "the stored execution has no verification"
    predicates = verification.get("predicates")
    if not isinstance(predicates, Mapping) or not predicates:
        return "the stored verification has no predicates"
    if is_suite_failure(verification):
        return (
            "the stored verification is the executor's suite-failure verdict "
            f"({dict(predicates)}, error {verification.get('error')!r}): no episode verdict to replay"
        )
    return None


def verdicts_match(stored: Mapping[str, Any], replayed: Mapping[str, Any]) -> bool:
    """True when the replay keeps every verdict of the stored execution (Review Focus 1).

    A suite-failure verdict on either side never matches (its error is only compared by presence).
    """
    if is_suite_failure(stored) or is_suite_failure(replayed):
        return False
    return verdict(stored) == verdict(replayed)


def resolve_execution(record: Mapping[str, Any], execution: str) -> int:
    """``selected`` = ``record.selection.execution_index``; otherwise an index into ``record.executions``."""
    executions = record.get("executions") or []
    if execution == "selected":
        selection = record.get("selection")
        if not isinstance(selection, Mapping) or not isinstance(
            selection.get("execution_index"), int
        ):
            raise Refused(f"record {record.get('run_id')} has no selection.execution_index")
        index = int(selection["execution_index"])
    else:
        try:
            index = int(execution)
        except ValueError:
            raise Refused(
                f"--execution must be an index or 'selected', not {execution!r}"
            ) from None
    if not 0 <= index < len(executions):
        raise Refused(
            f"record {record.get('run_id')} has no execution {index} ({len(executions)} stored)"
        )
    return index


def _execution(record: Mapping[str, Any], index: int) -> Mapping[str, Any]:
    executions = record.get("executions") or []
    if not 0 <= index < len(executions):
        raise ValueError(f"record {record.get('run_id')} has no execution {index}")
    return executions[index]


def expected_episodes(job: Mapping[str, Any]) -> list[str]:
    """The episodes a job runs, by the scenes it carries."""
    return [name for name, key in EPISODES if key is None or job.get(key) is not None]


def default_lookahead_s(settings: Mapping[str, Any]) -> float:
    """The run's worst case: the suite's whole-job budget for a capturing job, plus the frame copy.

    ``--job-timeout-s`` (the infra policy's job timeout x the executor's capture factor) bounds the
    build and every episode of the one launch; without one, the process timeout.
    """
    job = settings.get("job_timeout_s")
    if job is None:
        return float(settings["process_timeout_s"]) + POST_RUN_MARGIN_S
    return float(job) * float(settings["slowdown"]) + POST_RUN_MARGIN_S


# --- the job (R5) ---------------------------------------------------------------------------


def load_stored_job(record: Mapping[str, Any], execution: int) -> dict[str, Any]:
    """The execution's stored ``job.json`` (the job the counted run executed), parsed strictly."""
    from scenelab.contracts.common import loads_strict

    path = Path(str(_execution(record, execution)["evidence_dir"])) / "job.json"
    job = loads_strict(path.read_bytes())
    if not isinstance(job, dict):
        raise ValueError(f"{path} is not a JSON object")  # noqa: TRY004 (callers catch ValueError)
    return job


def _cross_check(
    record: Mapping[str, Any], execution: int, seed: int, job: Mapping[str, Any]
) -> None:
    """Where the record and the stored job overlap they must agree (repo helpers recompute the hashes)."""
    from scenelab.stage31.controls import derive_control_scene, derive_forced_entry_scene
    from scenelab.stage31.core import document_sha256
    from scenelab.stage31.execute import purpose_token

    stored = _execution(record, execution)
    candidates = {row["candidate_id"]: row for row in record.get("candidates") or []}
    unrecorded = set(record.get("unrecorded") or ())  # what this source cannot cross-check (MEV)
    failures = []

    def same(name: str, a: Any, b: Any, *, key: str = "") -> None:
        if a != b and key not in unrecorded:
            failures.append(f"{name}: {a!r} != {b!r}")

    same("seed (--seed vs executions[i].seed)", seed, stored.get("seed"))
    same("seed (--seed vs job.seed)", seed, job.get("seed"))
    same("candidate_id", job.get("candidate_id"), stored.get("candidate_id"))
    same("purpose", job.get("purpose"), stored.get("purpose"))
    same("task_id", job.get("task_id"), record.get("task_id"))
    same("capability", job.get("capability"), record.get("capability"), key="capability")
    scene = job.get("scene")
    same("scene_sha256 (recomputed)", document_sha256(scene), job.get("scene_sha256"))
    candidate = candidates.get(str(job.get("candidate_id")))
    same(
        "scene_sha256 (record candidate)",
        (candidate or {}).get("scene_sha256"),
        job.get("scene_sha256"),
        key="candidate_scene_sha256",
    )
    same("goal_sha256", document_sha256(job.get("goal")), record.get("goal_sha256"), key="goal_sha256")
    token = purpose_token(
        f"stage31-{job.get('task_id')}-{str(job.get('candidate_id'))[-12:]}-{job.get('purpose')}"
    )
    same("purpose_token", token, job.get("purpose_token"))
    capability = int(job.get("capability") or 0)
    if capability >= 5:
        same(
            "control_scene (derived)",
            derive_control_scene(scene, capability),
            job.get("control_scene"),
        )
    if capability == 7:
        same(
            "forced_entry_scene (derived)",
            derive_forced_entry_scene(scene),
            job.get("forced_entry_scene"),
        )
    if failures:
        raise ValueError("record and stored job disagree: " + "; ".join(failures))


def build_replay_job(
    record: Mapping[str, Any],
    execution: int,
    seed: int,
    frames: Path | None,
    *,
    evidence_dir: Path,
    size: tuple[int, int] = FRAME_SIZE,
    stored: Mapping[str, Any] | None = None,
    capture: bool = True,
    fps: int = FRAME_FPS,
    cameras: list[Mapping[str, Any]] | None = None,
    capture_episodes: list[str] | None = None,
    playback: Mapping[str, str] | None = None,
    water_surfaces: list[Mapping[str, Any]] | None = None,
    redress_layers: list[str] | None = None,
) -> dict[str, Any]:
    """The stored job with ``demo_frames`` added and ``summary_path`` under ``evidence_dir``; nothing else.

    With ``capture=False`` (the diagnostic ``--no-frames`` replay) no ``demo_frames`` is added and
    ``frames`` is not used: only ``summary_path`` differs from the stored job, except that a stored
    demo job's own ``demo_frames`` block (Stage 3.1 demo-r1 jobs carry one, pointing below ``/data``)
    is dropped, so nothing is captured and nothing is written to ``/data``.

    ``frames`` is where Unity writes ``<episode>/frame_*.png`` (the NVMe staging directory, U6; it
    must not be under ``/data``); ``evidence_dir`` must be below ``VIDEO_ROOT/raw``. ``size`` is the
    capture size (``demo_frames_block`` refuses one the harness cannot honour) and ``fps`` the capture
    rate (one of ``FRAME_FPS_CHOICES``; the default 25 is the old repository's own
    ``DEFAULT_FRAME_REQUEST``, so a default job is what it always was). Raises ValueError when the seed
    is not the execution's job seed or the record and the stored job disagree.

    WP10: ``cameras`` and ``capture_episodes`` become ``demo_frames.cameras`` / ``.episodes`` (the
    capture-patched ``DemoFrameCaptureV3``), checked by ``video.frames.check_cameras`` /
    ``check_capture_episodes``; a capture episode must be one the job runs (``expected_episodes``).
    Both need ``capture``. ``playback`` (Task 8, PM R222) becomes ``demo_frames.playback``: exactly the keys
    ``actors`` and ``rotations``, each an absolute path (``check_playback``); it needs ``cameras`` and
    ``capture_episodes`` of ``[PLAYBACK_EPISODE]`` (the telemetry is the hazard episode's). ``water_surfaces`` (Round 4)
    becomes ``demo_frames.water_surfaces`` (``check_water_surfaces``: a list, possibly empty, of objects with exactly
    the keys hazard_id, source, polygon, y); it needs ``cameras`` and capture episodes that all have a known as_built
    (``WATER_AS_BUILT``: the hazard episode), never the default of every episode. ``redress_layers`` (Round 7, Task 18's C#
    contract) becomes ``demo_frames.redress_layers`` (``check_redress_layers``: distinct names of ``REDRESS_LAYER_NAMES`` with the C#
    dependency rules, stored in the canonical order); it needs ``cameras``.
    """
    evidence_dir = Path(evidence_dir)
    check_frame_fps(fps)
    if capture:
        if frames is None:
            raise ValueError("a job with capture needs a frames directory")
        frames = Path(frames)
        if not frames.is_absolute():
            raise ValueError(f"the frames directory {frames} must be absolute")
        require_outside_data(frames)
    _require_under_raw(evidence_dir)
    original = dict(stored) if stored is not None else load_stored_job(record, execution)
    _cross_check(record, execution, seed, original)
    if FRAMES_KEY in original and capture:
        raise ValueError("the stored job already asks for frames: it is not a counted job")
    job = json.loads(_canonical(original))  # a detached copy
    job.pop(FRAMES_KEY, None)  # only reached for a stored demo job replayed without capture
    if capture:
        from scenelab.stage31.demo_media import demo_frames_request
        from scenelab.stage31.execute import demo_frames_block

        width, height = size
        request = {**demo_frames_request(frames), "width": width, "height": height}
        if request["fps"] != FRAME_FPS:  # the old repository's default, which the default job keeps
            raise ValueError(f"demo_frames_request fps {request['fps']} is not {FRAME_FPS}")
        request["fps"] = fps
        job[FRAMES_KEY] = demo_frames_block(request)
        if cameras is not None:
            job[FRAMES_KEY]["cameras"] = check_cameras(list(cameras), fps)
        if capture_episodes is not None:
            episodes = check_capture_episodes(list(capture_episodes))
            unknown = [name for name in episodes if name not in expected_episodes(job)]
            if unknown:
                raise ValueError(
                    f"capture episodes {unknown}: not an episode of this job {expected_episodes(job)}"
                )
            job[FRAMES_KEY]["episodes"] = episodes
        if playback is not None:
            if cameras is None or capture_episodes != [PLAYBACK_EPISODE]:
                raise ValueError(f"playback needs cameras and capture episodes [{PLAYBACK_EPISODE!r}]")
            job[FRAMES_KEY]["playback"] = check_playback(playback)
        if water_surfaces is not None:
            if cameras is None or not capture_episodes or any(name not in WATER_AS_BUILT for name in capture_episodes):
                raise ValueError(f"{WATER_KEY} needs cameras and capture episodes among {sorted(WATER_AS_BUILT)}")
            job[FRAMES_KEY][WATER_KEY] = check_water_surfaces(list(water_surfaces))
        if redress_layers is not None:
            if cameras is None:
                raise ValueError(f"{REDRESS_LAYERS_KEY} needs cameras")
            job[FRAMES_KEY][REDRESS_LAYERS_KEY] = check_redress_layers(redress_layers)
    elif (
        cameras is not None
        or capture_episodes is not None
        or playback is not None
        or water_surfaces is not None
        or redress_layers is not None
    ):
        raise ValueError("cameras, capture episodes, playback, water surfaces and redress layers need a capturing job")
    job["summary_path"] = str(evidence_dir / "summary.json")
    return job


def check_playback(playback: object) -> dict[str, str]:
    """``demo_frames.playback`` (Task 7's parser): an object with exactly ``actors`` and ``rotations``,
    each an absolute path (a string); ValueError otherwise (an explicit null too)."""
    if not isinstance(playback, Mapping) or set(playback) != set(PLAYBACK_TELEMETRY):
        raise ValueError(f"playback must be an object with exactly the keys {sorted(PLAYBACK_TELEMETRY)}")
    for key, value in playback.items():
        if not isinstance(value, str) or not os.path.isabs(value):
            raise ValueError(f"playback.{key} must be an absolute path, not {value!r}")
    return {key: str(playback[key]) for key in PLAYBACK_TELEMETRY}


def playback_files(evidence_dir: Path) -> dict[str, Path]:
    """The stored execution's telemetry files the kinematic playback reads (``telemetry/actors.csv``,
    ``telemetry/rotations.csv`` of its evidence directory, nothing else of it); ValueError when one is
    missing."""
    base = Path(os.path.abspath(evidence_dir))
    files = {key: base / name for key, name in PLAYBACK_TELEMETRY.items()}
    absent = [str(path) for path in files.values() if not path.is_file()]
    if absent:
        raise ValueError(f"--playback: the stored telemetry {absent} is not on disk")
    return files


def stored_water_surfaces(evidence_dir: Path, episodes: list[str]) -> list[dict[str, Any]]:
    """The water surfaces to draw (``video.frames.water_surfaces``) for the scene the captured episode builds, from
    the STORED execution's ``build_manifest.json`` (``evidence_dir``; read only, nothing else of it): the hazard
    episode is the job's main scene, so its ``as_built``. One playback is one episode, so exactly one captured
    episode is accepted, and one that has no known as_built is refused; ValueError for these and for a manifest that
    is missing, unreadable or breaks the rule."""
    if len(episodes) != 1:
        raise ValueError(f"--water-surfaces: needs exactly one captured episode, not {episodes}")
    try:
        return manifest_water_surfaces(evidence_dir, episodes[0])
    except (OSError, ValueError) as exc:  # UnicodeDecodeError and JSONDecodeError are ValueErrors
        reason = f"cannot be read ({type(exc).__name__})" if isinstance(exc, OSError) else str(exc)
        raise ValueError(f"--water-surfaces: the stored build_manifest.json {reason}") from None


# --- restoring the counted run's inputs and command -----------------------------------------


def restore_task(
    record: Mapping[str, Any], job: Mapping[str, Any], task_files: list[Path] | None
) -> Any:
    """The frozen Task the counted run used, from its task set; its hashes must equal the job's."""
    from scenelab.paths import repo_root
    from scenelab.stage31.task_sets import load_task_set

    if task_files is None:
        kind = str(record.get("task_kind"))
        if kind not in TASK_SET_FILES:
            raise ValueError(f"no task set known for task_kind {kind!r}; pass --tasks")
        task_files = [repo_root() / TASK_SET_FILES[kind]]
    found = []
    for path in task_files:
        for spec in load_task_set(Path(path), validate_truth=True).tasks:
            if spec.task_id == record.get("task_id"):
                found.append(spec.to_task())
    if len(found) != 1:
        raise ValueError(
            f"{len(found)} tasks with id {record.get('task_id')!r} in {[str(p) for p in task_files]}"
        )
    task = found[0]
    failures = [
        f"{name}: task {a!r} != job {b!r}"
        for name, a, b in (
            ("prompt_sha256", task.prompt_sha256, job.get("prompt_sha256")),
            ("truth_sha256", task.truth_sha256, job.get("truth_sha256")),
            ("capability", task.capability, job.get("capability")),
            ("task_kind", task.task_kind, record.get("task_kind")),
        )
        if a != b
    ]
    if failures:
        raise ValueError("task set and stored job disagree: " + "; ".join(failures))
    return task


def suite_settings() -> dict[str, Any]:
    """The counted executor's settings (``factory.build_pipeline``, profile ``episode``), read from the repo."""
    from scenelab.paths import repo_root
    from scenelab.stage31.execute import (
        DEMO_CAPTURE_TIMEOUT_FACTOR,
        SUITE_SCRIPT,
        V3_PROJECT,
        UnityV3Executor,
    )
    from scenelab.stage31.factory import EPISODE_PLAYMODE_FILTER
    from scenelab.stage31.infra_policy import InfraPolicy
    from scenelab.stage31.runtime_lock_v3 import LOCK_PATH as RUNTIME_V3_LOCK_PATH

    root = repo_root()
    watchdog = InfraPolicy.load().watchdog
    runtime_lock = root / RUNTIME_V3_LOCK_PATH
    defaults = {field.name: field.default for field in dataclasses.fields(UnityV3Executor)}
    return {
        "root": root,
        "python": sys.executable,
        "script": root / SUITE_SCRIPT,
        "project": root / V3_PROJECT,
        "runtime_v3_lock": runtime_lock if runtime_lock.is_file() else None,
        "shader_cache": "off",  # DEC-104: counted and demo runs keep it off (build_pipeline)
        "library_cache": "off",  # build_pipeline's default, as the counted runs used
        "load_watchdog_s": watchdog.effective_load_s,
        "job_timeout_s": watchdog.effective_job_timeout_s,
        "suite_timeout_s": watchdog.effective_suite_timeout_s,
        "playmode_filter": EPISODE_PLAYMODE_FILTER,
        "skip_editmode": True,
        # The executor scales the job and suite timeouts (not the load watchdog) for a capturing job.
        "slowdown": DEMO_CAPTURE_TIMEOUT_FACTOR,
        "demo_capture_factor": DEMO_CAPTURE_TIMEOUT_FACTOR,  # kept: --no-frames resets "slowdown"
        "process_timeout_s": float(defaults["timeout_s"]) * DEMO_CAPTURE_TIMEOUT_FACTOR,
        # R13: the suite's default workspace root, as the counted runs had it (SCENELAB_VAR_DIR unset)
        "workspace_root": root / "var" / "ws",
        # U6: Unity writes frames to NVMe first; they are moved to --out/frames after the run
        "frames_staging_root": root / "var" / "frames",
        "keep_workspace": False,
    }


def suite_command(settings: Mapping[str, Any], job_path: Path, out: Path, token: str) -> list[str]:
    """``UnityV3Executor.execute``'s argv for this job, as the capturing executor builds it."""
    command = [
        str(settings["python"]),
        str(settings["script"]),
        "--job",
        str(job_path),
        "--project",
        str(settings["project"]),
        "--out",
        str(out),
        "--purpose",
        token,
    ]
    if settings["runtime_v3_lock"] is not None:
        command.extend(["--runtime-v3-lock", str(settings["runtime_v3_lock"])])
    command.extend(["--shader-cache", settings["shader_cache"]])
    slowdown = settings["slowdown"]
    if settings["load_watchdog_s"] is not None:
        command.extend(["--load-watchdog-s", str(settings["load_watchdog_s"])])
    if settings["job_timeout_s"] is not None:
        command.extend(["--job-timeout-s", str(settings["job_timeout_s"] * slowdown)])
    if settings["suite_timeout_s"] is not None:
        command.extend(["--timeout-s", str(settings["suite_timeout_s"] * slowdown)])
    if settings["playmode_filter"] is not None:
        command.extend(["--playmode-filter", settings["playmode_filter"]])
    if settings["skip_editmode"]:
        command.append("--skip-editmode")
    if settings["library_cache"] != "off":
        command.extend(["--library-cache", settings["library_cache"]])
    if settings["keep_workspace"]:  # debugging only: not in the counted argv
        command.append("--keep-workspace")
    return command


def setup_checks(
    record: Mapping[str, Any],
    execution: int,
    settings: Mapping[str, Any],
    *,
    stored_demo: bool = False,
    redress_record: Mapping[str, Any] | None = None,
    capture_patch_base: str | None = None,
    require_capture_change: bool = False,
) -> dict[str, Any]:
    """Would this worktree run the job as the counted run did? Compared with the stored evidence.

    ``stored_demo``: the stored job was a capturing demo job replayed without capture. The executor
    ran it with its job timeout scaled by the capture factor, so the stored ``job_timeout_s`` is
    expected to be this worktree's counted one times that factor (recorded as ``stored_demo_factor``).

    ``redress_record`` (Lane C's appearance layer applied by ``video.redress apply``, task 19 §3):
    the redressed template differs from the archived one by design, so it is compared with the
    manifest's ``template_sha256.redress`` instead, and the worktree must pass
    ``video.redress.check_worktree`` (base template = the archived ``template_sha256``, patches by
    sha256 and result tree, final tree, HEAD = the apply record's, the A02 install set exactly);
    see ``compare_setup``.

    ``capture_patch_base`` (WP10, Task 1's two-camera ``DemoFrameCaptureV3``): the worktree must pass
    ``check_capture_patch`` against that base, and its template is compared with the template at
    HEAD instead of the archived one; the result is the returned ``capture_patch``.
    ``require_capture_change`` (``--camera``) is passed on to it.

    Both (Round 7, PM R295: the worktree is a redress tip plus the capture commits): ``capture_patch_base`` is the
    redress tip. ``video.redress.check_worktree`` then runs against that commit instead of HEAD (``tip=``), and
    ``check_capture_patch`` checks the commits between it and HEAD, with the redress tip's template (git objects plus the
    A02 install set) in place of the archived one for the base and, computed the same way, the template at HEAD for
    the worktree. ``redress`` and ``capture_patch`` are both returned.
    """
    from scenelab.contracts.common import loads_strict
    from scenelab.workers.runtime import load_runtime_lock, template_sha256

    evidence = Path(str(_execution(record, execution)["evidence_dir"]))
    summary = loads_strict((evidence / "summary.json").read_bytes())
    receipt_path = evidence / "episode_receipt.json"
    receipt = loads_strict(receipt_path.read_bytes()) if receipt_path.is_file() else {}
    root = Path(settings["root"])
    profile = root / "config" / "stage31_perturbations.json"
    observed = {
        "template_sha256": template_sha256(Path(settings["project"])),
        "unity": str(Path(load_runtime_lock(root / "config" / "runtime.lock.json").editor_path)),
        "perturbation_profile_sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
        "load_watchdog_s": settings["load_watchdog_s"],
        "job_timeout_s": settings["job_timeout_s"],
        "shader_cache": settings["shader_cache"],
        "library_cache": settings["library_cache"],
        "stages": ["build", "playmode"]
        if settings["skip_editmode"]
        else ["build", "editmode", "playmode"],
    }
    stored = {
        "template_sha256": summary.get("template_sha256"),
        "unity": summary.get("unity"),
        "perturbation_profile_sha256": receipt.get("perturbation_profile_sha256"),
        "load_watchdog_s": summary.get("load_watchdog_s"),
        "job_timeout_s": summary.get("job_timeout_s"),
        "shader_cache": (summary.get("shader_cache") or {}).get("mode"),
        "library_cache": (summary.get("library_cache") or {}).get("mode"),
        "stages": [stage.get("stage") for stage in summary.get("stages") or []],
    }
    factor = float(settings["demo_capture_factor"]) if stored_demo else None
    redress_result = None
    if redress_record is not None:
        from video import redress

        redress_result = redress.check_worktree(
            root, redress_record, stored_template_sha256=stored["template_sha256"], tip=capture_patch_base
        )
    capture_patch_result = None
    if capture_patch_base is not None:
        extra: dict[str, Any] = {}
        if redress_result is not None:  # the A02 install set is in the template on disk, not in git; not in replay.json
            extra = {
                "template_extra": redress_result.pop("template_extra_files", None) or {},
                "expected_base_template_sha256": redress_result.get("redress_template_sha256"),
            }
        capture_patch_result = check_capture_patch(
            root,
            capture_patch_base,
            stored_template_sha256=stored["template_sha256"],
            observed_template_sha256=observed["template_sha256"],
            require_capture_change=require_capture_change,
            **extra,
        )
    failures = compare_setup(
        observed,
        stored,
        demo_factor=factor,
        redress_result=redress_result,
        capture_patch_result=capture_patch_result,
    )
    worktree = _git_head(root)
    if worktree["dirty"]:
        failures.append(f"the worktree {root} has uncommitted changes to tracked files")
    checks = {
        "worktree": worktree,
        "stored": stored,
        "observed": observed,
        "stored_workspace": summary.get("workspace"),
        "stored_demo_factor": factor,
        "redress": redress_result,
        "failures": failures,
    }
    if capture_patch_result is not None:
        checks["capture_patch"] = capture_patch_result
    return checks


def compare_setup(
    observed: Mapping[str, Any],
    stored: Mapping[str, Any],
    *,
    demo_factor: float | None = None,
    redress_result: Mapping[str, Any] | None = None,
    capture_patch_result: Mapping[str, Any] | None = None,
) -> list[str]:
    """The setup differences that refuse a replay. Every observed key must equal the stored one
    (``job_timeout_s`` times ``demo_factor`` for a stored demo job, to a relative 1e-9). With a
    redress check result, the observed ``template_sha256`` must instead be the manifest's redressed
    template (``redress_template_sha256``: Lane C's template with A02 installed), and the redress
    preflight's own failures (base template = archived, patches, trees, HEAD, files) are added.
    With a capture-patch result (``check_capture_patch``, WP10) the observed template must be the
    template at HEAD (``head_template_sha256``) and the check's failures are added. With both (Round 7: a redress
    tip plus the capture commits) the template at HEAD is the one that counts (``check_capture_patch`` computes it with
    the A02 install set, and the redress result, run against the tip, no longer compares the template on disk), and
    the failures of both checks are added."""
    expected: dict[str, Any] = dict(observed)
    if demo_factor is not None and observed.get("job_timeout_s") is not None:
        expected["job_timeout_s"] = float(observed["job_timeout_s"]) * demo_factor
    failures = []
    for key in observed:
        if redress_result is not None and capture_patch_result is None and key == "template_sha256":
            want = redress_result.get("redress_template_sha256")
            if observed[key] != want:
                failures.append(f"template_sha256: the redressed template {want!r}, this worktree {observed[key]!r}")
            continue
        if capture_patch_result is not None and key == "template_sha256":
            want = capture_patch_result.get("head_template_sha256")
            if observed[key] != want:
                failures.append(
                    f"template_sha256: the capture-patched template (HEAD) {want!r}, this worktree {observed[key]!r}"
                )
            continue
        have, want = expected[key], stored.get(key)
        if key == "job_timeout_s" and isinstance(have, float) and isinstance(want, (int, float)):
            if math.isclose(have, float(want), rel_tol=1e-9):
                continue
        if have != want:
            failures.append(f"{key}: stored {want!r}, this worktree {have!r}")
    if redress_result is not None:
        failures += [f"redress: {f}" for f in redress_result.get("failures") or []]
    if capture_patch_result is not None:
        failures += [f"capture_patch: {f}" for f in capture_patch_result.get("failures") or []]
    return failures


def _name_status(git: Any, old: str, new: str) -> list[tuple[str, str]]:
    """``(status, path)`` of every path that differs between two commits (no rename detection)."""
    raw = git("diff", "--name-status", "--no-renames", "-z", old, new, binary=True)
    fields = [field.decode("utf-8", "replace") for field in raw.split(b"\0") if field]
    return list(zip(fields[0::2], fields[1::2], strict=True))


def _tree_entries(git: Any, rev: str, paths: list[str]) -> dict[str, tuple[str, str]]:
    """``{path: (mode, blob id)}`` of ``paths`` at ``rev`` (a path not there is left out)."""
    if not paths:
        return {}
    raw = git("ls-tree", "-z", "--full-tree", rev, "--", *paths, binary=True)
    entries = {}
    for item in filter(None, raw.split(b"\0")):
        meta, path = item.decode("utf-8", "replace").split("\t", 1)
        mode, _kind, blob = meta.split()
        entries[path] = (mode, blob)
    return entries


def check_capture_patch(
    root: Path,
    base: str,
    *,
    stored_template_sha256: str | None,
    observed_template_sha256: str | None,
    require_capture_change: bool = False,
    template_extra: Mapping[str, str] | None = None,
    expected_base_template_sha256: str | None = None,
) -> dict[str, Any]:
    """The preflight of a capture-patched worktree (WP10, Task 2a; see the module docstring).

    ``base`` resolves to a commit that is an ancestor of HEAD; every commit since it is a plain
    commit (one parent) that only modifies ``CAPTURE_PATCH_PATHS`` (status M: nothing added,
    removed or renamed, no other path); the tracked tree is clean; the base's template (git
    objects, ``video.redress.template_sha256_at``) is the archived run's ``stored_template_sha256``;
    the worktree's template ``observed_template_sha256`` is the template at HEAD (so nothing
    untracked or ignored sits in it). Returns what was checked: base and HEAD, every commit's paths,
    each file changed since the base (status, mode, blob ids and sha256 at base and HEAD), both
    templates and ``failures``. Never raises for a failed check (git errors are failures).

    ``require_capture_change`` (a replay with ``--camera``): ``DemoFrameCaptureV3.cs`` must differ
    between the base and HEAD; the frozen code ignores ``cameras`` and writes the single-camera
    layout, so a tree without the patch could never pass the camera frames report.

    A redress tip as the base (Round 7: ``replay_v3 --redress-record``): ``template_extra`` is the A02 install set
    (``video.redress.check_worktree(tip=...)``: ``{path below the project: sha256}``, files in the template on disk
    that git does not have), hashed with the git objects at the base and at HEAD, and
    ``expected_base_template_sha256`` is the template the base must have instead of the archived run's
    ``stored_template_sha256``: the redress tip's template (git objects plus the A02 install set) as ``video.redress.check_worktree``
    found it, which is Lane C's manifest value for a v1 / v2 record and, for a v4 record (``apply-wp1.json``), the one the video lane
    computed (Lane C's manifest has none)."""
    from video import redress

    root = Path(root)
    failures: list[str] = []
    info: dict[str, Any] = {
        "base_ref": base,
        "base": None,
        "head": None,
        "allowed_paths": list(CAPTURE_PATCH_PATHS),
        "commits": [],
        "changed": [],
        "stored_template_sha256": stored_template_sha256,
        "observed_template_sha256": observed_template_sha256,
        "base_template_sha256": None,
        "head_template_sha256": None,
        "failures": failures,
    }
    extra = dict(template_extra or {})
    if template_extra is not None:  # a redressed worktree: the base is the redress tip, not the archived commit
        info["template_extra_files"] = len(extra)
        info["expected_base_template_sha256"] = expected_base_template_sha256
        base_is = "the redress tip's template (git objects plus the A02 install set)"
    else:
        expected_base_template_sha256 = stored_template_sha256
        base_is = "the archived run's"

    def git(*args: str, binary: bool = False) -> Any:
        return redress._git(root, *args, binary=binary)  # GIT_NO_LAZY_FETCH: the lane clone is blobless

    try:
        if str(base).startswith("-"):
            raise redress.RedressRefused("it looks like an option")
        info["base"] = base_commit = git("rev-parse", "--verify", f"{base}^{{commit}}")
    except redress.RedressRefused as exc:
        failures.append(f"--capture-patch-base {base!r} is not a commit of {root}: {exc}")
        return info
    try:
        info["head"] = head = git("rev-parse", "--verify", "HEAD^{commit}")
        if git("status", "--porcelain", "--untracked-files=no"):
            failures.append("the worktree has uncommitted changes to tracked files")
        try:
            git("merge-base", "--is-ancestor", base_commit, head)
            ancestor = True
        except redress.RedressRefused:
            ancestor = False
            failures.append(f"{base_commit} is not an ancestor of HEAD {head}")
        if ancestor:
            for line in git("rev-list", "--reverse", "--parents", f"{base_commit}..{head}").splitlines():
                commit, *parents = line.split()
                if len(parents) != 1:
                    failures.append(f"commit {commit[:12]} is a merge: the capture patch is plain commits")
                    continue
                changes = _name_status(git, parents[0], commit)
                info["commits"].append({"commit": commit, "paths": sorted(path for _, path in changes)})
                for status, path in changes:
                    if path not in CAPTURE_PATCH_PATHS:
                        failures.append(f"commit {commit[:12]} changes {path}, not a capture-patch path")
                    elif status != "M":
                        failures.append(
                            f"commit {commit[:12]}: {path} is {status}, not M (a capture patch adds and removes nothing)"
                        )
            changed = _name_status(git, base_commit, head)
            paths = [path for _, path in changed]
            at_base, at_head = _tree_entries(git, base_commit, paths), _tree_entries(git, head, paths)
            for status, path in changed:
                base_mode, base_blob = at_base.get(path, (None, None))
                head_mode, head_blob = at_head.get(path, (None, None))
                if base_mode is not None and head_mode is not None and base_mode != head_mode:
                    failures.append(f"{path}: mode {base_mode} at the base, {head_mode} at HEAD")
                info["changed"].append({
                    "path": path,
                    "status": status,
                    "mode": head_mode,
                    "base_blob": base_blob,
                    "head_blob": head_blob,
                    "base_sha256": redress.file_at(root, base_commit, path) if base_blob else None,
                    "head_sha256": redress.file_at(root, head, path) if head_blob else None,
                })  # fmt: skip
            if require_capture_change and CAPTURE_PATCH_PATHS[0] not in paths:
                failures.append(
                    f"{CAPTURE_PATCH_PATHS[0]} is the same at the base and HEAD: --camera needs the capture "
                    "patch (the frozen code ignores demo_frames.cameras)"
                )
        info["base_template_sha256"] = redress.template_sha256_at(root, base_commit, extra=extra)
        if info["base_template_sha256"] != expected_base_template_sha256:
            failures.append(
                f"the base's template {info['base_template_sha256']} (git objects"
                f"{' plus the A02 install set' if template_extra is not None else ''}) is not {base_is} "
                f"{expected_base_template_sha256}"
            )
        info["head_template_sha256"] = redress.template_sha256_at(root, head, extra=extra)
        if observed_template_sha256 != info["head_template_sha256"]:
            failures.append(
                f"the worktree's template {observed_template_sha256} is not the template at HEAD "
                f"{info['head_template_sha256']} (git objects): a file under it is changed, untracked or ignored"
            )
    except (redress.RedressRefused, OSError, ValueError) as exc:
        failures.append(f"{type(exc).__name__}: {exc}")
    return info


# --- the worker (monkeypatched in tests) ----------------------------------------------------


@contextmanager
def _worker_lock(purpose: str) -> Iterator[Any]:
    """The fair worker turn (queueing allowed), as the counted executor takes it; or, when the lock's
    holder says so in ``LOCK_HELD_ENV`` (the WP10 lockrun), the old repository's
    ``held_worker_lock`` (Task 2c), which takes nothing and refuses (``Refused``) when nobody holds
    the lock."""
    if os.environ.get(LOCK_HELD_ENV):  # as unity_v3_suite reads it: an empty value is not a holder
        from scenelab.ops.worker_lock import WorkerLockNotHeld, held_worker_lock

        try:
            with held_worker_lock(LANE, purpose) as hold:
                yield hold
        except WorkerLockNotHeld as exc:  # raised before the block runs: nothing was launched
            raise Refused(f"held worker lock: {exc}") from exc
        return
    from scenelab.ops.worker_lock import fair_worker_lock

    with fair_worker_lock(LANE, purpose) as hold:
        yield hold


def _run_suite(
    command: list[str], *, cwd: Path, env: Mapping[str, str], timeout_s: float
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=dict(env),
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )


def suite_environment() -> dict[str, str]:
    """The executor's child environment (held-lock token) on the counted service's display.

    ``SCENELAB_VAR_DIR`` is removed, so the suite puts its workspace in its default
    ``<worktree>/var/ws`` (R13; the first ``--out/var`` choice put it on the ``/mnt/cold`` HDD and
    the cold import outran the load watchdog). TMPDIR/TMP/TEMP are removed, so Unity uses the system
    ``/tmp`` as the counted service did: Unity's Bee and ILPP put their domain sockets there, and a
    socket path over 108 characters (TMPDIR under ``--out``, the first real run) fails the script
    compilation. Every credential in R17's denylist is dropped (``replay_common.scrubbed_environment``:
    names containing KEY/TOKEN/SECRET/PASSWORD/PASSWD/CREDENTIAL, the ANTHROPIC_/OPENAI_/DEEPSEEK_/
    POSTGRES_/PG prefixes, DATABASE_URL, any value holding a URL with userinfo); the suite calls no
    model.

    The held-lock token (``LOCK_HELD_ENV``) is this process's (``stage31:<pid>``, the executor's
    ``_child_environment``) while it holds the fair turn itself; when the lock's holder set it
    (Task 2c, the WP10 lockrun), the holder's value is passed on unchanged. Either way the suite
    takes its ``held_worker_lock`` path.
    """
    env, _dropped = scrubbed_environment(os.environ)
    if env.get(LOCK_HELD_ENV):
        return env
    from scenelab.stage31.execute import _child_environment

    return _child_environment(env, lock_held=True)


def workspace_prefix(token: str) -> str:
    """The name prefix of the suite's per-job workspace (``tempfile.mkdtemp`` in unity_v3_suite.run)."""
    return f"stage31-{token[:24]}-"


def cleanup_workspaces(root: Path, before: set[str], prefix: str, *, keep: bool) -> dict[str, Any]:
    """Remove the workspace(s) this run created under ``root`` and nothing else.

    A workspace is this run's when its name has the suite's prefix for this job and was not in
    ``root`` before the launch. The suite removes its own workspace when it finishes; this catches
    one it left (a killed suite). ``keep`` leaves them for debugging.
    """
    left = sorted(
        name
        for name in _entries(root) - before
        if name.startswith(prefix) and (root / name).is_dir()
    )
    removed, errors = [], []
    if not keep:
        for name in left:
            try:
                shutil.rmtree(root / name)
                removed.append(name)
            except OSError as exc:
                errors.append(f"{name}: {exc}")
    return {"left_by_suite": left, "removed": removed, "kept": keep, "errors": errors}


# --- the replayed verdict (mirrors UnityV3Executor.execute after the suite) -----------------


def suite_summary(process: subprocess.CompletedProcess[str], evidence: Path) -> dict[str, Any]:
    """What ``UnityV3Executor.execute`` checks of a finished suite before its verifier runs: a
    ``summary.json`` that parses, is an object and asks no attention, no infrastructure exit (3),
    sound ``worker_seconds``. Raises ``Incomplete`` (classified as the executor does); returns the
    summary. A run without a record (``--evidence-job``) stops here: nothing computes a verdict."""
    from scenelab.contracts.common import loads_strict
    from scenelab.stage31.execute import classify_suite_failure
    from scenelab.stage31.infra_policy import RETRYABLE_REASONS

    summary_path = evidence / "summary.json"
    if not summary_path.is_file():
        reason = classify_suite_failure(process.returncode, process.stderr, process.stdout)
        raise Incomplete(f"{reason}: no summary.json; {process.stderr[-800:]}")
    try:
        summary = loads_strict(summary_path.read_bytes())
    except Exception as exc:
        raise Incomplete(f"unity_crash: malformed summary ({exc})") from exc
    if not isinstance(summary, dict):
        raise Incomplete("unity_crash: summary is not an object")
    if summary.get("attention"):
        raise Incomplete(f"harness_defect: {summary.get('attention')}")
    if process.returncode == 3:
        reason = summary.get("infra_reason")
        # As the executor classifies it: editor_hang is a retryable unity_crash; other reasons are
        # retryable when the frozen policy lists them, else a harness defect.
        if reason == "editor_hang":
            kind = "unity_crash (editor_hang, retryable)"
        elif isinstance(reason, str) and reason in RETRYABLE_REASONS:
            kind = f"{reason} (retryable)"
        else:
            kind = f"harness_defect (infrastructure exit without a retryable reason: {reason!r})"
        raise Incomplete(f"{kind}: {summary.get('error')}")
    worker_seconds = summary.get("worker_seconds", summary.get("wall_s", 0.0))
    if (
        isinstance(worker_seconds, bool)
        or not isinstance(worker_seconds, (int, float))
        or worker_seconds < 0
    ):
        raise Incomplete("harness_defect: summary worker_seconds is invalid")
    return summary


def replayed_verification(
    process: subprocess.CompletedProcess[str],
    *,
    task: Any,
    candidate: Any,
    purpose: str,
    evidence: Path,
    goal: Any,
) -> dict[str, Any]:
    from scenelab.stage31.core import Verification, jsonable
    from scenelab.stage31.verifier import make_verifier

    summary = suite_summary(process, evidence)
    if process.returncode != 0:
        error = str(summary.get("error") or f"suite exited {process.returncode}")
        verification = Verification(
            predicates={"build_and_episode": False},
            compile_fidelity=False,
            safety_violation=None,
            control_passed=False,
            error=error[:1000],
        )
    else:
        verifier = make_verifier()
        arguments: dict[str, Any] = {
            "task": task,
            "candidate": candidate,
            "purpose": purpose,
            "evidence_dir": evidence,
            "summary": summary,
        }
        if "goal" in inspect.signature(verifier).parameters:
            arguments["goal"] = goal
        try:
            verification = verifier(**arguments)
        except Exception as exc:
            raise Incomplete(
                f"harness_defect: verifier raised {type(exc).__name__}: {str(exc)[:1000]}"
            ) from exc
    return jsonable(dataclasses.asdict(verification))


def _metrics_differing(stored: Mapping[str, Any], replayed: Mapping[str, Any]) -> list[str]:
    a, b = dict(stored.get("metrics") or {}), dict(replayed.get("metrics") or {})
    return sorted(key for key in set(a) | set(b) if a.get(key) != b.get(key))


def _telemetry_file(data: bytes) -> dict[str, Any]:
    """One telemetry CSV: its raw sha256, and the sha256 of its text without a ``frame_ms`` column (U5).

    A file with no ``frame_ms`` column (the demo-r1 ``actors.csv`` / ``rotations.csv``) is its own
    stripped form, so both hashes agree. ``text`` is the stripped text (dropped before reporting).
    """
    text = data.decode("utf-8")
    lines = text.split("\n")
    header = lines[0].split(",") if lines[0] else []
    if "frame_ms" in header:
        drop = header.index("frame_ms")
        text = "\n".join(
            ",".join(cell for i, cell in enumerate(line.split(",")) if i != drop) if line else line
            for line in lines
        )
    return {
        "bytes": len(data),
        "rows": max(len([line for line in lines if line]) - 1, 0),
        "sha256": hashlib.sha256(data).hexdigest(),
        "sha256_without_frame_ms": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "text": text,
    }


def _first_difference(stored: str, replayed: str) -> dict[str, Any] | None:
    """The first differing line (1-based, 1 is the header) and column of two CSV texts."""
    a, b = stored.split("\n"), replayed.split("\n")
    header = a[0].split(",")
    for number in range(max(len(a), len(b))):
        left = a[number] if number < len(a) else None
        right = b[number] if number < len(b) else None
        if left == right:
            continue
        x, y = (left or "").split(","), (right or "").split(",")
        column = next(
            (
                i
                for i in range(max(len(x), len(y)))
                if (x[i] if i < len(x) else None) != (y[i] if i < len(y) else None)
            ),
            None,
        )
        return {
            "line": number + 1,
            "column": column,
            "column_name": header[column] if column is not None and column < len(header) else None,
            "stored": left,
            "replayed": right,
        }
    return None


def compare_telemetry(stored_evidence: Path, replayed_evidence: Path) -> dict[str, Any]:
    """Every telemetry CSV of the stored and the replayed evidence, compared byte for byte (U5).

    The files are ``telemetry/*.csv`` and ``telemetry.csv`` below each evidence directory, keyed by
    their path relative to it. ``frame_ms`` (wall-clock time per step), where a file has it, is
    removed before comparing. ``identical_without_frame_ms`` is True only when both sides have the
    same files and every file matches, None when neither side has a telemetry file. A mismatch
    reports the first differing line and column.
    """

    def collect(root: Path) -> dict[str, dict[str, Any]]:
        paths = sorted([*root.glob("telemetry/*.csv"), *root.glob("telemetry.csv")])
        return {str(path.relative_to(root)): _telemetry_file(path.read_bytes()) for path in paths}

    def view(side: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if side is None else {k: v for k, v in side.items() if k != "text"}

    stored, replayed = collect(Path(stored_evidence)), collect(Path(replayed_evidence))
    files: dict[str, Any] = {}
    for name in sorted(set(stored) | set(replayed)):
        a, b = stored.get(name), replayed.get(name)
        identical = (
            a is not None
            and b is not None
            and a["sha256_without_frame_ms"] == b["sha256_without_frame_ms"]
        )
        files[name] = {
            "stored": view(a),
            "replayed": view(b),
            "identical_without_frame_ms": identical,
            "first_difference": None
            if identical or a is None or b is None
            else _first_difference(a["text"], b["text"]),
        }
    identical = None if not files else all(f["identical_without_frame_ms"] for f in files.values())
    return {
        "stored_dir": str(stored_evidence),
        "replayed_dir": str(replayed_evidence),
        "status": "no_telemetry" if identical is None else "identical" if identical else "differs",
        "files": files,
        "identical_without_frame_ms": identical,
        "identical": identical,  # the same value under the short name (U5: frame_ms removed)
    }


def telemetry_block(stored_evidence: Path, replayed_evidence: Path) -> dict[str, Any]:
    """``compare_telemetry`` for replay.json, never None and never a post-run problem (R42:
    telemetry identity is recorded, not an acceptance condition): a comparison that cannot run
    (the stored evidence unreadable, say) is ``status: unavailable`` with the error."""
    try:
        return compare_telemetry(stored_evidence, replayed_evidence)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {
            "stored_dir": str(stored_evidence),
            "replayed_dir": str(replayed_evidence),
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "files": {},
            "identical_without_frame_ms": None,
            "identical": None,
        }


def evidence_presence(stored_evidence: Path, replayed_evidence: Path) -> dict[str, Any]:
    """WP10's "the suite completed with its evidence": every file of ``WP10_EVIDENCE_FILES`` and every
    telemetry CSV (``telemetry/*.csv``, ``telemetry.csv``) the stored evidence has must be in the
    replay's. Only names are looked up in the stored directory, never read (Global Constraint 1)."""
    stored, replayed = Path(stored_evidence), Path(replayed_evidence)
    names = [name for name in WP10_EVIDENCE_FILES if (stored / name).is_file()]
    names += [
        path.relative_to(stored).as_posix()
        for path in [*stored.glob("telemetry/*.csv"), *stored.glob("telemetry.csv")]
        if path.is_file()
    ]
    checked = sorted(names)
    return {
        "stored_dir": str(stored),
        "replayed_dir": str(replayed),
        "checked": checked,
        "missing": [name for name in checked if not (replayed / name).is_file()],
    }


def _last_episode_time(path: Path) -> float | None:
    """The largest ``t`` (episode time) of a telemetry CSV; None without a ``t`` column or a row whose
    ``t`` parses (a last line cut mid-row counts when its ``t`` does). OSError/UnicodeDecodeError
    propagate."""
    with path.open(encoding="utf-8", newline="") as handle:
        rows = csv.reader(handle)
        header = next(rows, [])
        if "t" not in header:
            return None
        column = header.index("t")
        last = None
        for row in rows:
            try:
                value = float(row[column])
            except (IndexError, ValueError):
                continue
            if math.isfinite(value):
                last = value if last is None else max(last, value)
        return last


def telemetry_extent(stored_evidence: Path, replayed_evidence: Path) -> dict[str, Any]:
    """Whether the replay's hazard episode ran as long as the stored one (final review I1): for every
    telemetry CSV the stored evidence has (``telemetry/*.csv``, ``telemetry.csv``) with a ``t``
    column, the last episode time of both sides. ``cut_short``: replayed files that end earlier;
    ``unreadable``: replayed files with no episode time (or that cannot be read); ``unchecked``:
    stored files without one. A replayed file that is missing is ``evidence_presence``'s to report."""
    stored, replayed = Path(stored_evidence), Path(replayed_evidence)
    extent: dict[str, Any] = {"files": {}, "cut_short": [], "unreadable": [], "unchecked": []}
    paths = sorted([*stored.glob("telemetry/*.csv"), *stored.glob("telemetry.csv")])
    for path in paths:
        name = path.relative_to(stored).as_posix()
        try:
            stored_last = _last_episode_time(path)
        except (OSError, UnicodeDecodeError):
            stored_last = None
        if stored_last is None:
            extent["unchecked"].append(name)
            continue
        if not (replayed / name).is_file():
            continue
        try:
            replayed_last = _last_episode_time(replayed / name)
        except (OSError, UnicodeDecodeError):
            replayed_last = None
        extent["files"][name] = {"stored_last_t": stored_last, "replayed_last_t": replayed_last}
        if replayed_last is None:
            extent["unreadable"].append(name)
        elif replayed_last < stored_last:
            extent["cut_short"].append(name)
    return extent


def wp10_problems(
    *,
    timed_out: bool,
    timeout_s: float,
    returncode: int,
    summary_problem: str | None,
    presence: Mapping[str, Any],
    extent: Mapping[str, Any] | None,
    frames_info: Mapping[str, Any],
) -> list[str]:
    """Why a ``--wp10`` launch is incomplete (exit 4), decided from what it produced, never from the
    suite's functional exit code or a verdict (final review I1, R199): the suite timed out or was
    killed by a signal; its summary is missing, unreadable or reports an infrastructure stop
    (``suite_summary``); an evidence file the stored run has is missing (or the check could not
    run); the replayed telemetry ends before the stored one (or has no episode time, or the check
    could not run); the frames fail their report. Empty: complete."""
    problems = []
    if timed_out:
        problems.append(f"suite_timeout: no result within {timeout_s} s")
    elif returncode < 0:
        problems.append(f"the suite was killed by signal {-returncode}")
    if summary_problem is not None:
        problems.append(f"summary: {summary_problem}")
    if presence.get("missing") is None:
        problems.append("evidence: the check did not complete")
    elif presence["missing"]:
        problems.append(f"evidence: missing {presence['missing']}")
    if extent is None:
        problems.append("telemetry: the check did not complete")
    else:
        for name in extent["cut_short"]:
            times = extent["files"][name]
            problems.append(
                f"telemetry: {name} ends at t={times['replayed_last_t']}, the stored run at t={times['stored_last_t']}"
            )
        problems += [f"telemetry: {name} has no episode time" for name in extent["unreadable"]]
    if not frames_info["ok"]:
        count = len(frames_info["problems"])
        problems.append(f"frames: {count} problem(s)" if count else "frames: the check did not complete")
    return problems


def evidence_job_record(directory: Path, run_id: str) -> dict[str, Any]:
    """The record-shaped view ``main`` reads for a run without a record (``--evidence-job``, a WP1
    parent): one execution at index 0 whose evidence is ``directory``, its seed, candidate and
    purpose from ``directory/job.json``, and no verification. ``unrecorded`` names what
    ``_cross_check`` has no independent source for (no record, no task set): the capability, the
    candidate's scene hash and the goal hash; the seed, the recomputed scene hash, the purpose token
    and the derived control scenes are still checked. ValueError (or OSError) when the job is
    missing or unreadable."""
    directory = Path(directory)
    job_path = directory / "job.json"
    if not job_path.is_file() or not (directory / "summary.json").is_file():
        raise ValueError(f"--evidence-job {directory} has no job.json and summary.json")
    job = json.loads(job_path.read_text(encoding="utf-8"))
    if not isinstance(job, dict):
        raise ValueError(f"{job_path} is not a JSON object")  # noqa: TRY004 (callers catch ValueError)
    seed = job.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError(f"{job_path}: seed {seed!r} is not an integer")
    for key in ("task_id", "candidate_id", "purpose"):
        if not isinstance(job.get(key), str) or not job.get(key):
            raise ValueError(f"{job_path}: {key} {job.get(key)!r} is not a non-empty string")
    return {
        "run_id": run_id,
        "matrix": None,
        "task_id": job["task_id"],
        "task_kind": None,
        "capability": job.get("capability"),
        "seed": None,
        "status": None,
        "outcome_code": None,
        "goal_sha256": None,
        "unrecorded": ["capability", "candidate_scene_sha256", "goal_sha256"],
        "candidates": [
            {"candidate_id": job["candidate_id"], "parent_id": None, "round": 0, "scene_sha256": None}
        ],
        "executions": [
            {
                "candidate_id": job["candidate_id"],
                "purpose": job["purpose"],
                "seed": seed,
                "evidence_dir": str(directory),
                "verification": None,
            }
        ],
    }


def redress_view(record: Mapping[str, Any] | None, path: Path | None) -> dict[str, Any] | None:
    """replay.json's ``redress``: None for the archived build; otherwise ``video.redress.provenance_block``:
    FORMAT version, MANIFEST sha256, base tag and commit, every patch's sha256 and result tree,
    HEAD, final tree, both templates and the apply record. ``video.redress.RedressRefused`` for an
    apply record with a malformed field (``provenance_block``'s guard), never a traceback."""
    if record is None or path is None:
        return None
    from video import redress

    return redress.provenance_block(record, Path(os.path.abspath(path)))


def predicates_differing(stored: Mapping[str, Any], replayed: Mapping[str, Any]) -> list[str]:
    """The verdict fields whose value differs between two ``verdict()`` views; predicates as ``predicates.<name>``."""
    a, b = dict(stored.get("predicates") or {}), dict(replayed.get("predicates") or {})
    names = [f"predicates.{k}" for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    others = sorted((set(stored) | set(replayed)) - {"predicates"})
    return names + [k for k in others if stored.get(k) != replayed.get(k)]


def _suite_workspace(evidence: Path) -> str | None:
    """The workspace path the suite reports in its summary."""
    path = evidence / "summary.json"
    if not path.is_file():
        return None
    value = json.loads(path.read_text(encoding="utf-8")).get("workspace")
    return value if isinstance(value, str) else None


def _exists(path: str | None) -> bool:
    return path is not None and Path(path).exists()


def _receipt_perturbation(evidence: Path) -> Any:
    path = evidence / "episode_receipt.json"
    return (
        json.loads(path.read_text(encoding="utf-8")).get("perturbation") if path.is_file() else None
    )


# --- the CLI --------------------------------------------------------------------------------


def parse_camera(text: str) -> dict[str, Any]:
    """``--camera NAME=FRAMING[:FRAMES]``: FRAMES is ``all`` (the default) or ascending capture indices
    ``3,7``; one camera of ``demo_frames.cameras`` (``check_cameras``; the index bound of the capture
    rate is checked once the rate is known, ``parse_args``)."""
    name, sep, rest = text.partition("=")
    framing, colon, wanted = rest.partition(":")
    try:
        if not sep:
            raise ValueError("no '='")
        if colon and wanted != "all":
            parts = wanted.split(",")
            if not all(_INDEX.fullmatch(part) for part in parts):
                raise ValueError(f"frames {wanted!r} are not 'all' or comma-separated capture indices")
            frames_value: Any = [int(part) for part in parts]
        else:
            frames_value = "all"
        (camera,) = check_cameras(
            [{"name": name, "framing": framing, "frames": frames_value}], max(FRAME_FPS_CHOICES)
        )
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--camera NAME=FRAMING[:FRAMES], not {text!r}: {exc}") from None
    return camera


def parse_camera_bounds(text: str) -> tuple[str, dict[str, list[Any]]]:
    """``--camera-bounds NAME=cx,cy,cz,sx,sy,sz``: the explicit box of the top_down_fit camera NAME
    (Task 4's ``bounds``: ``video.frames.check_bounds``, the numbers taken as C# floats)."""
    name, sep, numbers = text.partition("=")
    try:
        if not sep:
            raise ValueError("no '='")
        if not CAMERA_NAME.fullmatch(name):
            raise ValueError(f"name {name!r} does not match {CAMERA_NAME.pattern}")
        parts = numbers.split(",")
        if len(parts) != 6:
            raise ValueError(f"{len(parts)} numbers, not six")
        values = [float(part) for part in parts]
        box = check_bounds({"center": values[:3], "size": values[3:]}, f"camera {name!r}: bounds")
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--camera-bounds NAME=cx,cy,cz,sx,sy,sz, not {text!r}: {exc}") from None
    return name, box


def parse_capture_episodes(text: str) -> list[str]:
    """``--capture-episodes NAME[,NAME...]``: ``demo_frames.episodes`` (``check_capture_episodes``)."""
    try:
        return check_capture_episodes(text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--capture-episodes NAME[,NAME...], not {text!r}: {exc}") from None


def parse_redress_layers(text: str) -> list[str]:
    """``--redress-layers NAME[,NAME...]``: ``demo_frames.redress_layers`` (``check_redress_layers``), in the canonical order."""
    try:
        return check_redress_layers(text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"--redress-layers NAME[,NAME...], not {text!r}: {exc}") from None


def _parser() -> argparse.ArgumentParser:
    doc = __doc__ or ""
    parser = argparse.ArgumentParser(
        description=doc.splitlines()[0],
        epilog=doc[doc.index("Exit codes:") :].split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--record",
        type=Path,
        help="a stage31-run/v1 record (data/stage31 or data/site); needs --execution",
    )
    source.add_argument(
        "--mev",
        metavar="TASK_ID",
        help="an execution of the memory evaluation (data/stage31/mev_comparison.json at "
        "origin/main); needs --arm and --round",
    )
    source.add_argument(
        "--evidence-job",
        type=Path,
        default=None,
        metavar="DIR",
        help="a run without a record (a WP1 parent): its evidence directory, read only; DIR/job.json "
        "is the stored job, DIR/summary.json and episode_receipt.json the setup checks' stored side, "
        "DIR the telemetry's; no verdict is recomputed. Needs --run-id and --wp10",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="with --evidence-job: the run's id (the WP10 list's run_id; at most 63 characters), in "
        "the lock purpose, the frames staging directory and replay.json",
    )
    parser.add_argument(
        "--stored-evidence",
        type=Path,
        default=None,
        metavar="DIR",
        help="with --record: a copy of the stored execution's evidence directory (job.json, "
        "summary.json, telemetry/, ...), read instead of record.executions[i].evidence_dir "
        "(R-V46: the original tree is read-only); replay.json records both paths",
    )
    parser.add_argument(
        "--execution", default=None, help="with --record: index into record.executions, or 'selected'"
    )
    parser.add_argument(
        "--expect-evidence-dir",
        type=Path,
        default=None,
        metavar="DIR",
        help="with --record: refuse unless the execution's recorded evidence_dir resolves to DIR (the "
        "directory a caller compares the replay with)",
    )
    parser.add_argument(
        "--redress-record",
        type=Path,
        default=None,
        metavar="JSON",
        help="the apply record of Lane C's redress in this worktree (video.redress apply, "
        "VIDEO_ROOT/raw/redress/v<N>/apply-<target>.json): the preflight checks base template, "
        "patches and result trees, HEAD, the A02 install set, and the template against the "
        "manifest's redressed one (a v4 record: the one video.redress computed); replay.json records FORMAT, MANIFEST sha256, "
        "base tag and patch sha256. "
        "With --wp10 it may go with --capture-patch-base <the redress tip> (a redress tip plus the capture "
        "commits): the redress checks then run against that commit instead of HEAD",
    )
    parser.add_argument(
        "--capture-patch-base",
        default=None,
        metavar="COMMIT",
        help="WP10: this worktree is COMMIT plus commits that only modify the capture-patch files "
        "(Task 1's DemoFrameCaptureV3 and its two test files); COMMIT's template (git objects) must "
        "be the archived run's and the worktree's the one at HEAD, which the setup check then takes "
        "for the archived template; replay.json records capture_patch. With --redress-record (--wp10 only) "
        "COMMIT is the redress tip, whose template (git objects plus the A02 install set) is the redress check's: the "
        "manifest's redressed one, or for a v4 record the one video.redress computed",
    )
    parser.add_argument(
        "--camera",
        type=parse_camera,
        action="append",
        default=None,
        metavar="NAME=FRAMING[:FRAMES]",
        help="a capture camera (repeatable, 1 to 4, in this order): NAME [a-z][a-z0-9_]{0,15}, FRAMING "
        "top_down_fit or follow, FRAMES all (the default) or ascending capture indices (3,7), each "
        "below the whole episode's frame count; needs --capture-patch-base and a DemoFrameCaptureV3.cs "
        "changed since that base",
    )
    parser.add_argument(
        "--camera-bounds",
        type=parse_camera_bounds,
        action="append",
        default=None,
        metavar="NAME=cx,cy,cz,sx,sy,sz",
        help="the box (centre and size, metres) the top_down_fit camera NAME fits instead of the scene's "
        "non-shell entities (Task 4's demo_frames.cameras[].bounds); six numbers finite as float32, size x "
        "and z > 0, size y >= 0; at most once per camera; needs that --camera",
    )
    parser.add_argument(
        "--playback",
        action="store_true",
        help="WP10 (PM R222, Lane D addendum 3): render the archived telemetry instead of re-simulating: "
        "demo_frames.playback = the stored execution's telemetry/actors.csv and rotations.csv (its recorded "
        "evidence directory, or --evidence-job DIR; read only); every part is placed at its archived pose "
        "each frame, no physics. Needs --wp10, --camera, --capture-patch-base and --capture-episodes "
        "hazard; the camera frames report then requires hazard/playback.json (its telemetry files' sha256 "
        "must be the stored ones)",
    )
    parser.add_argument(
        "--water-surfaces",
        action="store_true",
        help="WP10 (Round 4, PM R236 (b), Lane D addendum 4): also draw a flat opaque water surface for every "
        "hazard of kind water in the as_built of the captured episode's scene: demo_frames.water_surfaces = "
        "[{hazard_id, source, polygon, y}] from the stored execution's build_manifest.json (read only; as_built "
        "for the hazard episode), y = surface_y_m - 0.005 (0.005 m below the surface; Lane D addendum 5); the "
        "camera frames report then requires every camera's visual_overlays to be exactly those surfaces. Needs "
        "--wp10, --camera and --playback",
    )
    parser.add_argument(
        "--redress-layers",
        type=parse_redress_layers,
        default=None,
        metavar="NAME[,NAME...]",
        help="WP10 (Round 7, PM R295/R299): keep these layers of Lane C's redress at capture time, every other one is undone "
        f"(names from {','.join(REDRESS_LAYER_NAMES)}; gear_humanoid needs humanoid, gear_pedestrian needs pedestrian or "
        "humanoid): demo_frames.redress_layers = the list in that canonical order; the "
        "camera frames report then requires every camera's frames.json redress_layers.kept to be that list. Needs "
        "--redress-record and --camera",
    )
    parser.add_argument(
        "--capture-episodes",
        type=parse_capture_episodes,
        default=None,
        metavar="NAME[,NAME...]",
        help="with --camera: capture only these episodes of the job (hazard, control, forced_entry); "
        "default every episode",
    )
    parser.add_argument(
        "--wp10",
        action="store_true",
        help="WP10 expert-review frames (R199): --camera and --capture-patch-base unless --no-frames; "
        "no verdict and no functional suite exit refuses or decides anything: the exit code is 4 only "
        "for a suite that timed out or was killed, a missing, unreadable or infrastructure-stopped "
        "summary, missing evidence or telemetry (or an evidence check that could not run), telemetry "
        "that ends early, or failed frames, else 0 (the comparison is kept in replay.json, never "
        "printed); one status line 'replay_v3: wp10 complete|incomplete: <path>' ends each launch",
    )
    parser.add_argument(
        "--arm", choices=replay_mev.ARMS, default=None, help="with --mev: the arm"
    )
    parser.add_argument(
        "--round",
        type=int,
        default=None,
        metavar="N",
        help="with --mev: the round (the evidence directory round-<n>)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        required=True,
        help="the execution's job seed (record.executions[i].seed)",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="a new directory below VIDEO_ROOT/raw"
    )
    parser.add_argument(
        "--tasks",
        type=Path,
        action="append",
        default=None,
        help="task-set JSON (default: by task_kind)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print the job and the suite argv; no lock, no Unity"
    )
    parser.add_argument(
        "--no-frames",
        action="store_true",
        help="DIAGNOSTIC: replay the stored job exactly as counted, without frame capture (only "
        "summary_path differs); replay.json says capture none, purpose diagnostic, and no clip "
        "script accepts such a recording",
    )
    parser.add_argument(
        "--frames-size",
        type=parse_size,
        default=None,
        metavar="WxH",
        help="capture size (default 1280x720)",
    )
    parser.add_argument(
        "--frames-fps",
        type=frame_fps,
        default=None,
        metavar="{" + ",".join(map(str, FRAME_FPS_CHOICES)) + "}",
        help="capture rate in frames per second (default 25); each divides the 50 Hz episode frame, so "
        "a 30 s episode has 150, 300, 750 or 1500 frames. Every check that assumed 25 follows it "
        "(demo_frames.fps, frames.json fps, replay.json frames_capture.fps, exit 0 needs every "
        "episode's frames); a recording that is not 25 fps is no clip's source",
    )
    parser.add_argument(
        "--frames-size-reason",
        default=None,
        help="required with any size other than 1280x720: why, recorded in replay.json (the frames are "
        "upscaled to 1280x720 at encode time, with a provenance note)",
    )
    parser.add_argument(
        "--lookahead-s",
        type=lookahead_seconds,
        default=None,
        help="refuse when a non-video calendar window starts within this many seconds (default: "
        "the suite's job budget for a capturing job + 120 s; recorded in replay.json)",
    )
    parser.add_argument(
        "--keep-workspace",
        action="store_true",
        help="debugging: keep this run's Unity workspace under <worktree>/var/ws (adds the suite's "
        "--keep-workspace)",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """The arguments; the options that belong to one input are refused with the other."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.record is not None:
        if args.execution is None:
            parser.error("--record needs --execution")
        if args.arm is not None or args.round is not None:
            parser.error("--arm and --round belong to --mev")
    elif args.mev is not None:
        if args.arm is None or args.round is None:
            parser.error("--mev needs --arm and --round")
        if args.execution is not None:
            parser.error("--execution belongs to --record")
        if args.stored_evidence is not None:
            parser.error("--stored-evidence belongs to --record")
        if args.wp10:
            parser.error("--wp10 does not take --mev (WP10 replays Stage 3.1, site and WP1 parent runs)")
    else:  # --evidence-job
        if args.run_id is None:
            parser.error("--evidence-job needs --run-id")
        if not args.wp10:
            parser.error("--evidence-job needs --wp10 (a run without a record has no verdict to compare)")
        if args.execution is not None:
            parser.error("--execution belongs to --record")
        if args.stored_evidence is not None:
            parser.error("--stored-evidence belongs to --record")
        if args.arm is not None or args.round is not None:
            parser.error("--arm and --round belong to --mev")
        if args.tasks is not None:
            parser.error("--tasks does not go with --evidence-job (no verdict is recomputed)")
        if not RUN_ID.fullmatch(args.run_id):
            parser.error(f"--run-id {args.run_id!r} must match {RUN_ID.pattern}")
    if args.evidence_job is None and args.run_id is not None:
        parser.error("--run-id belongs to --evidence-job")
    if args.expect_evidence_dir is not None and args.record is None:
        parser.error("--expect-evidence-dir belongs to --record")
    if args.camera_bounds is not None and args.camera is None:
        parser.error("--camera-bounds needs --camera")
    if args.capture_patch_base is not None and args.redress_record is not None and not args.wp10:
        parser.error("--capture-patch-base and --redress-record exclude each other (only --wp10 takes both)")
    if args.redress_layers is not None and (args.redress_record is None or args.camera is None):
        parser.error("--redress-layers needs --redress-record and --camera")
    if args.no_frames and (args.camera is not None or args.capture_episodes is not None):
        parser.error("--no-frames takes no capture: not with --camera or --capture-episodes")
    if args.camera is not None and args.capture_patch_base is None:
        parser.error("--camera needs --capture-patch-base (only the capture-patched DemoFrameCaptureV3 has cameras)")
    if args.capture_episodes is not None and args.camera is None:
        parser.error("--capture-episodes needs --camera")
    if args.wp10 and not args.no_frames and args.camera is None:
        parser.error("--wp10 needs --camera (and --capture-patch-base) unless --no-frames")
    if args.playback:
        if not args.wp10 or args.camera is None or args.capture_patch_base is None:
            parser.error("--playback needs --wp10, --camera and --capture-patch-base")
        if args.capture_episodes != [PLAYBACK_EPISODE]:
            parser.error(f"--playback needs --capture-episodes {PLAYBACK_EPISODE} (the stored telemetry is that episode's)")
    if args.water_surfaces and not (args.wp10 and args.camera is not None and args.playback):
        parser.error("--water-surfaces needs --wp10, --camera and --playback (the hazard episode's scene)")
    if args.no_frames and (
        args.frames_size is not None
        or args.frames_size_reason is not None
        or args.frames_fps is not None
    ):
        parser.error(
            "--no-frames takes no capture: not with --frames-size, --frames-size-reason or --frames-fps"
        )
    if args.frames_size is None:
        args.frames_size = FRAME_SIZE
    if args.frames_fps is None:
        args.frames_fps = FRAME_FPS
    if args.camera_bounds is not None:  # each box into its camera; check_cameras then checks the camera
        named = {camera["name"]: camera for camera in args.camera}
        seen: set[str] = set()
        for name, box in args.camera_bounds:
            if name in seen:
                parser.error(f"--camera-bounds names {name} twice")
            if name not in named:
                parser.error(f"--camera-bounds {name}: no such --camera ({sorted(named)})")
            seen.add(name)
            named[name]["bounds"] = box
    if args.camera is not None:
        try:  # the whole list, at the rate asked for: unique names, 1 to 4, indices in the episode
            args.camera = check_cameras(args.camera, args.frames_fps)
        except ValueError as exc:
            parser.error(str(exc))
    return args


def _write_logs(out: Path, process: subprocess.CompletedProcess[str]) -> None:
    (out / "suite.stdout.log").write_text(process.stdout or "", encoding="utf-8")
    (out / "suite.stderr.log").write_text(process.stderr or "", encoding="utf-8")


def _refuse(message: str) -> int:
    print(f"replay_v3: refused: {message}", file=sys.stderr)
    return EXIT_REFUSED


def _wp10_status(complete: bool, path: Path) -> None:
    """The one line a ``--wp10`` launch ends with, on stderr (the driver parses it; Global Constraint 1:
    nothing else about the launch is printed): ``replay_v3: wp10 complete: <path>`` or
    ``replay_v3: wp10 incomplete: <path>``, ``<path>`` absolute (``replay.json``, or
    ``<out>/replay_v3.traceback.txt`` after an unexpected error once ``evidence/job.json`` is written).
    Exit 0 goes with complete, 4 with incomplete."""
    print(f"replay_v3: wp10 {'complete' if complete else 'incomplete'}: {path}", file=sys.stderr)


def _sealed_error(args: argparse.Namespace, exc: BaseException, *, launched: bool) -> int:
    """``--wp10``: an unexpected error or an interrupt prints only its type (its message or a
    traceback could name a verdict field, Global Constraint 1); the traceback goes to
    ``--out/TRACEBACK_NAME``. Before the suite was launched: a refusal line, exit 2 (not retried).
    After: the launch's status line (``wp10 incomplete: <out>/TRACEBACK_NAME``), exit 4; that path is
    printed even when the file could not be written, so the line always names the one file the
    driver expects (Task 5 review m3)."""
    out = Path(str(args.out))
    written = False
    try:
        out = Path(os.path.abspath(args.out))  # needs the cwd for a relative --out (review m2)
        _require_under_raw(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / TRACEBACK_NAME).write_text("".join(traceback.format_exception(exc)), encoding="utf-8")
        written = True
    except (OSError, ValueError):
        pass
    path = out / TRACEBACK_NAME
    if not launched:
        print(
            f"replay_v3: refused: internal error before any launch ({type(exc).__name__}); "
            f"traceback in {path if written else 'none (it could not be written)'}",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    _wp10_status(False, path)
    return EXIT_INCOMPLETE


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.wp10:
        return _replay(args)
    launch = {"launched": False}  # set once evidence/job.json (the driver's launch marker) is written
    try:
        return _replay(args, launch)
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 (sealed: never a traceback on the driver's stderr)
        return _sealed_error(args, exc, launched=launch["launched"])


def _replay(args: argparse.Namespace, launch: dict[str, bool] | None = None) -> int:
    out = Path(os.path.abspath(args.out))
    # 1. Preflight that needs nothing from the old repository.
    try:
        _require_under_raw(out)
    except ValueError as exc:
        return _refuse(str(exc))
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        return _refuse(f"{out} exists and is not an empty directory")
    mev: replay_mev.MevExecution | None = None
    mev_info: dict[str, Any] = {}
    parent = args.evidence_job is not None  # a run without a record (WP1 parent): no verdict
    try:
        if args.mev is not None:
            document, mev_info = replay_mev.read_comparison(_CLONE_ROOT)
            mev = replay_mev.find_execution(document, args.mev, args.arm, args.round)
            record, index = replay_mev.build_record(mev), 0
        elif parent:
            record = evidence_job_record(Path(os.path.abspath(args.evidence_job)), args.run_id)
            index = 0
        else:
            record = json.loads(args.record.read_text(encoding="utf-8"))
            index = resolve_execution(record, args.execution)
    except (OSError, ValueError, Refused) as exc:
        return _refuse(str(exc))
    redress_record: dict[str, Any] | None = None
    redress_block: dict[str, Any] | None = None
    if args.redress_record is not None:
        from video import redress

        try:  # read whole before any launch: a malformed record is a refusal, not a late traceback
            redress_record = redress.load_record(args.redress_record)
            redress_block = redress_view(redress_record, args.redress_record)
        except redress.RedressRefused as exc:
            return _refuse(str(exc))
    recorded_evidence_dir = str(record["executions"][index].get("evidence_dir"))
    if args.expect_evidence_dir is not None and os.path.realpath(recorded_evidence_dir) != os.path.realpath(
        args.expect_evidence_dir
    ):
        return _refuse(
            f"--expect-evidence-dir {args.expect_evidence_dir}: execution {index} of {record.get('run_id')} has "
            f"evidence_dir {recorded_evidence_dir} (resolving to {os.path.realpath(recorded_evidence_dir)})"
        )
    if args.stored_evidence is not None:
        copy_dir = Path(os.path.abspath(args.stored_evidence))
        if not (copy_dir / "job.json").is_file() or not (copy_dir / "summary.json").is_file():
            return _refuse(f"--stored-evidence {copy_dir} has no job.json and summary.json")
        record["executions"][index] = {**record["executions"][index], "evidence_dir": str(copy_dir)}
    capture = not args.no_frames
    size = tuple(args.frames_size)
    fps = int(args.frames_fps)
    if capture and size != FRAME_SIZE and not (args.frames_size_reason or "").strip():
        return _refuse(
            f"--frames-size {size[0]}x{size[1]} is not {FRAME_SIZE[0]}x{FRAME_SIZE[1]}: "
            "give --frames-size-reason (recorded in replay.json)"
        )
    stored_execution = record["executions"][index]
    if parent and args.seed != stored_execution.get("seed"):
        job_file = Path(str(stored_execution["evidence_dir"])) / "job.json"
        return _refuse(f"--seed {args.seed} is not the job seed {stored_execution.get('seed')} of {job_file}")
    if args.seed != stored_execution.get("seed"):
        return _refuse(
            f"--seed {args.seed} is not execution {index}'s job seed {stored_execution.get('seed')}"
        )
    stored_problem = None if parent else stored_verdict_problem(stored_execution.get("verification"))
    # Ruling A (R199, registration section 4): no WP10 replay is picked or refused by a verdict, so
    # in --wp10 a stored verdict that cannot be compared is only recorded (replay.json) and the
    # comparison is skipped; outside --wp10 it refuses, as always.
    if stored_problem is not None and not args.wp10:
        return _refuse(f"execution {index} of {record.get('run_id')}: {stored_problem}")
    purpose = f"video-{'replay' if capture else 'diagnostic'}-{record['run_id']}"
    if not LOCK_TOKEN.fullmatch(purpose):  # the lock would raise on it: refuse before anything runs
        return _refuse(
            f"the worker-lock purpose {purpose!r} is not a lock token ({LOCK_TOKEN.pattern}): the run id is too long"
        )
    if not args.dry_run:  # fail fast; the look-ahead is checked again once the budget is known
        reason, _ = calendar_check(CALENDAR_PATH, args.lookahead_s or 0.0)
        if reason is not None:
            return _refuse(reason)

    # 2. The job, the task and the command, from the old repository's own code.
    try:
        import scenelab  # noqa: F401
    except ImportError:
        return _refuse(
            "scenelab is not importable: run under `uv run --project <old-repo worktree>`"
        )
    from scenelab.contracts.common import hash_json
    from scenelab.stage31.core import Candidate
    from scenelab.stage31.execute import _write_job
    from scenelab.verify_v3.strictness import require_strict

    evidence, frames = out / "evidence", out / "frames"
    try:
        settings = {**suite_settings(), "keep_workspace": args.keep_workspace}
        if not capture:  # the counted budget: the capture factor is not applied
            settings["process_timeout_s"] = settings["process_timeout_s"] / settings["slowdown"]
            settings["slowdown"] = 1.0
        require_outside_data(settings["workspace_root"])
        staging = None
        if capture:
            staging = frames_staging_dir(
                settings["frames_staging_root"], str(record["run_id"]), datetime.now().astimezone()
            )
            if staging.exists():
                raise ValueError(f"the frames staging directory {staging} already exists")
        stored_job = load_stored_job(record, index)
        if mev is not None:
            record["goal_sha256"] = replay_mev.baseline_goal_sha256(mev)
        # PM R222: the stored execution's own telemetry (read only), which Unity places every part from
        playback = playback_files(Path(str(stored_execution["evidence_dir"]))) if args.playback else None
        # Round 4: the water to draw, from the same stored evidence (its build_manifest.json only)
        water = (
            water_job(stored_water_surfaces(Path(str(stored_execution["evidence_dir"])), args.capture_episodes))
            if args.water_surfaces
            else None
        )
        job = build_replay_job(
            record,
            index,
            args.seed,
            staging,
            evidence_dir=evidence,
            size=size,
            stored=stored_job,
            capture=capture,
            fps=fps,
            cameras=args.camera,
            capture_episodes=args.capture_episodes,
            playback=None if playback is None else {key: str(path) for key, path in playback.items()},
            water_surfaces=water,
            redress_layers=args.redress_layers,
        )
        if mev is not None:
            replay_mev.check_job(mev, stored_job)
            record["capability"] = stored_job.get("capability")  # the task set checks it (restore_task)
        # no record, no task kind: a run without a record has no task set and no verifier to feed
        task = None if parent else restore_task(record, stored_job, args.tasks)
        require_strict("a video replay")  # the counted runs refused a lenient verifier
        checks = setup_checks(
            record,
            index,
            settings,
            stored_demo=FRAMES_KEY in stored_job and not capture,
            redress_record=redress_record,
            capture_patch_base=args.capture_patch_base,
            require_capture_change=args.camera is not None,
        )
    except (OSError, ValueError, KeyError, Refused) as exc:
        return _refuse(f"{type(exc).__name__}: {exc}")
    if checks["failures"]:
        return _refuse(
            "this worktree would not run the job as the counted run did: "
            + "; ".join(checks["failures"])
        )
    job_path = evidence / "job.json"
    command = suite_command(settings, job_path, evidence, str(job["purpose_token"]))
    changed = diff_keys(stored_job, job)
    lookahead_s = (
        args.lookahead_s if args.lookahead_s is not None else default_lookahead_s(settings)
    )
    if not args.dry_run:
        reason, _ = calendar_check(CALENDAR_PATH, lookahead_s)
        if reason is not None:
            return _refuse(reason)
    if args.dry_run:
        stored_view = (
            {}
            if mev is None
            else {
                "source": replay_mev.provenance(mev, mev_info),
                "stored_verdict": replay_mev.mev_verdict(stored_execution["verification"]),
            }
        )
        shown_job = job
        if args.wp10:  # sealed: the goal names the task's expected (control) outcome; only its hash
            shown_job = {**job, "goal": {"withheld_in_wp10_mode": True, "sha256": hash_json(job.get("goal"))}}
        print(
            json.dumps(
                {
                    **stored_view,
                    "job": shown_job,
                    "suite_argv": command,
                    "diff_keys": changed,
                    "checks": checks,
                    "workspace_root": str(settings["workspace_root"]),
                    "frames_staging_dir": None if staging is None else str(staging),
                    "frames_dir": str(frames) if capture else None,
                    "lookahead_s": lookahead_s,
                },
                indent=2,
                sort_keys=True,
                default=str,
            )
        )
        return EXIT_MATCH

    # 3. The worker: no counted unit running, the fair turn, the calendar again, one launch.
    units = _running_s31_units()
    if units:
        return _refuse(f"Stage 3.1 units are running: {units}")
    candidate = None
    if not parent:  # the verifier's input; a run without a record computes no verdict
        candidate_row = next(
            row for row in record["candidates"] if row["candidate_id"] == job["candidate_id"]
        )
        candidate = Candidate(
            candidate_id=str(job["candidate_id"]),
            scene=job["scene"],
            parent_id=candidate_row.get("parent_id"),
            round=int(candidate_row.get("round") or 0),
        )
    lock_holder = os.environ.get(LOCK_HELD_ENV) or None  # Task 2c: the holder (WP10 lockrun) said so
    started_wall = datetime.now().astimezone()
    started = time.monotonic()
    try:
        with _worker_lock(purpose) as hold:
            acquired = datetime.now().astimezone()
            reason, calendar_info = calendar_check(CALENDAR_PATH, lookahead_s)
            units = [] if reason is not None else _running_s31_units()
            if reason is not None or units:
                hold.rc = EXIT_REFUSED
                return _refuse(reason or f"Stage 3.1 units are running: {units}")
            evidence.mkdir(parents=True, exist_ok=True)
            if staging is not None:
                staging.mkdir(parents=True)  # run-specific: never an existing directory
            _write_job(job_path, job)  # atomic: evidence/job.json, the driver's launch marker, exists now
            if launch is not None:  # so from here an error ends with the status line, never a refusal
                launch["launched"] = True
            workspace_root = Path(settings["workspace_root"])
            before = _entries(workspace_root)
            launched = time.monotonic()
            timed_out = False
            try:
                process = _run_suite(
                    command,
                    cwd=settings["root"],
                    env=suite_environment(),
                    timeout_s=settings["process_timeout_s"],
                )
            except (
                subprocess.TimeoutExpired
            ) as exc:  # the executor's InfraExecutionError("suite_timeout")
                timed_out = True
                process = subprocess.CompletedProcess(
                    command, -1, stdout=str(exc.stdout or ""), stderr=f"suite timeout: {exc}"
                )
            suite_seconds = time.monotonic() - launched
            hold.rc = process.returncode
            post_problems: list[str] = []
            workspace = _attempt(
                "workspace cleanup",
                lambda: cleanup_workspaces(
                    workspace_root,
                    before,
                    workspace_prefix(str(job["purpose_token"])),
                    keep=args.keep_workspace,
                ),
                {"left_by_suite": None, "removed": [], "kept": args.keep_workspace, "errors": []},
                post_problems,
            )
    except Refused as exc:  # only the lock's entry raises it (a held lock nobody holds): no launch
        return _refuse(str(exc))
    ended = datetime.now().astimezone()

    # 4. After Unity: every step records its failure instead of raising, so replay.json is always
    # written (exit 4 when a step failed and the verdicts did not differ).
    moved = (
        _attempt(
            "moving the frames",
            lambda: move_frames(staging, frames, out / "frames.sha256"),
            {"staging_dir": str(staging), "verified": False, "staging_removed": False},
            post_problems,
        )
        if capture
        else None
    )
    _attempt(
        "writing the suite logs",
        lambda: _write_logs(out, process),
        None,
        post_problems,
    )
    stored_verification = stored_execution.get("verification")  # checked before the launch
    # nothing to compare with: a run without a record, or (--wp10 only) an unusable stored verdict
    comparable = not parent and stored_problem is None
    replayed: dict[str, Any] | None = None
    infra_error = None
    summary_problem = None  # --wp10: the summary missing, unreadable or reporting an infrastructure stop
    if args.wp10:
        try:
            suite_summary(process, evidence)
        except Incomplete as exc:
            summary_problem = str(exc)
        except Exception as exc:  # noqa: BLE001 (an unreadable summary of any kind is one)
            summary_problem = f"harness_defect: {type(exc).__name__}: {str(exc)[:1000]}"
    try:
        if timed_out:
            raise Incomplete(f"suite_timeout: no result within {settings['process_timeout_s']} s")
        if parent:  # the executor's checks of the finished suite, and no verifier
            suite_summary(process, evidence)
        else:
            replayed = replayed_verification(
                process,
                task=task,
                candidate=candidate,
                purpose=str(job["purpose"]),
                evidence=evidence,
                goal=job.get("goal"),
            )
    except Incomplete as exc:
        infra_error = str(exc)
    except Exception as exc:  # noqa: BLE001 (never lose replay.json to an unexpected failure)
        infra_error = f"harness_defect: {type(exc).__name__}: {str(exc)[:1000]}"
    matcher = verdicts_match if mev is None else replay_mev.mev_verdicts_match
    match = None if not comparable else replayed is not None and matcher(stored_verification, replayed)
    if not capture:
        frames_info = {"dir": None, "episodes": {}, "problems": [], "ok": True}  # nothing to check
    elif args.camera is not None:
        frames_info = _attempt(
            "checking the frames",
            lambda: camera_frames_report(
                frames,
                expected_episodes(job),
                job[FRAMES_KEY].get("episodes") or expected_episodes(job),
                job[FRAMES_KEY]["cameras"],
                size,
                fps,
                playback,
                water,
                args.redress_layers,
            ),
            {"dir": str(frames), "layout": "cameras", "episodes": {}, "problems": [], "ok": False},
            post_problems,
        )
    else:
        frames_info = _attempt(
            "checking the frames",
            lambda: frames_report(
                frames,
                expected_episodes(job),
                size,
                fps,
                # the default keeps its check (frames.json count = the files); another rate also wants the whole episode
                None if fps == FRAME_FPS else expected_frame_count(fps),
            ),
            {"dir": str(frames), "episodes": {}, "problems": [], "ok": False},
            post_problems,
        )
    if capture and not moved.get("verified"):
        frames_info["problems"].append("the frames did not arrive intact; the staging copy is kept")
        frames_info["ok"] = False
    metrics_differing = (
        None
        if replayed is None or mev is not None or not comparable  # an MEV execution stores no metrics
        else _attempt(
            "comparing metrics",
            lambda: _metrics_differing(stored_verification, replayed),
            None,
            post_problems,
        )
    )
    predicates_differing_view = (
        None
        if replayed is None or not comparable
        else _attempt(
            "comparing predicates",
            lambda: predicates_differing(verdict(stored_verification), verdict(replayed)),
            None,
            post_problems,
        )
    )
    telemetry = telemetry_block(Path(str(stored_execution["evidence_dir"])), evidence)
    perturbation_identical = _attempt(
        "comparing the perturbation",
        lambda: (
            _receipt_perturbation(Path(str(stored_execution["evidence_dir"])))
            == _receipt_perturbation(evidence)
        ),
        None,
        post_problems,
    )
    suite_workspace = _attempt(
        "reading the suite's workspace", lambda: _suite_workspace(evidence), None, post_problems
    )
    wp10: dict[str, Any] | None = None
    if args.wp10:  # R199: the first complete launch is accepted, whatever the comparison says
        presence = _attempt(
            "checking the evidence",
            lambda: evidence_presence(Path(str(stored_execution["evidence_dir"])), evidence),
            {"checked": [], "missing": None},
            post_problems,
        )
        extent = _attempt(
            "checking the telemetry's extent",
            lambda: telemetry_extent(Path(str(stored_execution["evidence_dir"])), evidence),
            None,
            post_problems,
        )
        # Final review I1 (R199: only infrastructure failures are retried; registration section 4:
        # nothing follows a verdict): complete or not is decided from what the launch produced
        # (wp10_problems), never from the suite's functional exit code. A functional exit, a verifier
        # that raised or a comparison that failed is recorded (wp10.notes) and decides nothing.
        wp10_problems_found = wp10_problems(
            timed_out=timed_out,
            timeout_s=settings["process_timeout_s"],
            returncode=process.returncode,
            summary_problem=summary_problem,
            presence=presence,
            extent=extent,
            frames_info=frames_info,
        )
        notes = []
        if not timed_out and process.returncode > 0:
            notes.append(
                f"the suite exited {process.returncode}"
                + ("" if wp10_problems_found else " (its artefacts are complete)")
            )
        if infra_error is not None and not timed_out and infra_error != summary_problem:
            notes.append(infra_error)
        notes += post_problems
        wp10 = {
            "complete": not wp10_problems_found,
            "problems": wp10_problems_found,
            "notes": notes,
            "evidence": presence,
            "telemetry_extent": extent,
        }
        code = EXIT_MATCH if not wp10_problems_found else EXIT_INCOMPLETE
    elif replayed is not None and not match:
        code = EXIT_MISMATCH
    elif replayed is None or not frames_info["ok"] or post_problems:
        code = EXIT_INCOMPLETE
    else:
        code = EXIT_MATCH
    if parent:  # no record: nothing stored to compare, nothing recomputed
        verdict_view: dict[str, Any] = {
            "verification": dict(PARENT_VERIFICATION),
            "stored_verdict": None,
            "replayed_verdict": None,
        }
    elif mev is None:
        verdict_view = {
            "stored_verdict": verdict(stored_verification) if isinstance(stored_verification, Mapping) else None,
            "replayed_verdict": None if replayed is None else verdict(replayed),
        }
    else:  # only the fields the MEV execution stores are compared (video/replay_mev.py)
        stored_view = replay_mev.mev_verdict(stored_verification)
        verdict_view = {
            "source": replay_mev.provenance(mev, mev_info),
            "stored_verdict": stored_view,
            "replayed_verdict": None
            if replayed is None
            else replay_mev.mev_verdict(replayed, frozenset(stored_view)),
            "replayed_verdict_full": None if replayed is None else verdict(replayed),
            "verdict_fields": sorted(stored_view),
        }
    if parent:
        record_block = None
    else:
        record_path = str(args.record.resolve()) if mev is None else f"{mev_info['ref']}:{mev_info['path']}"
        record_sha256 = _file_sha256(args.record.resolve()) if mev is None else mev_info.get("sha256")
        record_block = {
            "path": record_path,
            "sha256": record_sha256,
            "run_id": record.get("run_id"),
            "matrix": record.get("matrix"),
            "task_id": record.get("task_id"),
            "task_kind": record.get("task_kind"),
            "capability": record.get("capability"),
            "cell_seed": record.get("seed"),
            "status": record.get("status"),
            "outcome_code": record.get("outcome_code"),
        }
    replay = {
        "schema": SCHEMA,
        "record": record_block,
        "execution_index": None if parent else index,
        "execution_purpose": stored_execution.get("purpose"),
        "seed": args.seed,
        "worktree": checks["worktree"],
        "redress": redress_block,
        "tool": {**_git_head(_CLONE_ROOT), "script": str(Path(__file__).resolve())},
        "jobs": {
            "original": {
                "path": str(Path(str(stored_execution["evidence_dir"])) / "job.json"),
                "sha256": hash_json(stored_job),
            },
            "replayed": {"path": str(job_path), "sha256": hash_json(job)},
            "diff_keys": changed,
        },
        "setup_checks": checks,
        "suite": {
            "argv": command,
            "returncode": process.returncode,
            "seconds": round(suite_seconds, 3),
            "lock_lane": LANE,
            "lock_purpose": purpose,
            "lock_waited_s": round(float(getattr(hold, "waited_s", 0.0)), 3),
            "queued_at": started_wall.isoformat(timespec="seconds"),
            "acquired_at": acquired.isoformat(timespec="seconds"),
            "ended_at": ended.isoformat(timespec="seconds"),
            "total_s": round(time.monotonic() - started, 3),
        },
        **verdict_view,
        "match": match,
        "infra_error": infra_error,
        "metrics_differing": metrics_differing,
        "telemetry": telemetry,
        "predicates_differing": predicates_differing_view,
        "stored_evidence": {
            "dir": str(stored_execution["evidence_dir"]),
            "record_evidence_dir": recorded_evidence_dir,
            "is_copy": args.stored_evidence is not None,
            **({} if args.expect_evidence_dir is None else {"expected_dir": str(args.expect_evidence_dir)}),
        },
        "perturbation_identical": perturbation_identical,
        "post_run_problems": post_problems,
        "calendar": calendar_info,
        "frames": frames_info,
        "frames_capture": {
            "size": list(size) if capture else None,
            "fps": fps if capture else None,
            "video_size": list(FRAME_SIZE),
            "size_reason": args.frames_size_reason if capture and size != FRAME_SIZE else None,
            # A smaller capture is upscaled to the video size at encode time, with a provenance note.
            "upscale_to": list(FRAME_SIZE) if capture and size != FRAME_SIZE else None,
            "staging": moved,
        },
        "workspace": {
            "root": str(workspace_root),
            "realpath": os.path.realpath(workspace_root),
            "suite_reported": suite_workspace,
            "exists_after": _exists(suite_workspace),
            **workspace,
        },
        "exit_code": code,
    }
    if not capture:  # a diagnostic recording: no clip script accepts it (clip_common.check_replay_run)
        replay["capture"] = "none"
        replay["purpose"] = "diagnostic"
    if lock_holder is not None:
        replay["suite"]["lock_mode"] = "held"
        replay["suite"]["lock_holder"] = lock_holder
    if args.camera is not None:
        replay["frames_capture"]["cameras"] = job[FRAMES_KEY]["cameras"]
        replay["frames_capture"]["episodes"] = job[FRAMES_KEY].get("episodes")
        replay["frames_capture"]["playback"] = job[FRAMES_KEY].get("playback")
        replay["frames_capture"][WATER_KEY] = job[FRAMES_KEY].get(WATER_KEY)
        replay["frames_capture"][REDRESS_LAYERS_KEY] = job[FRAMES_KEY].get(REDRESS_LAYERS_KEY)
    if "capture_patch" in checks:
        replay["capture_patch"] = checks["capture_patch"]
    if parent:
        job_file = Path(str(stored_execution["evidence_dir"])) / "job.json"
        replay["evidence_job"] = {
            "dir": str(stored_execution["evidence_dir"]),
            "run_id": record["run_id"],
            "job": {"path": str(job_file), "sha256": _file_sha256(job_file)},
        }
    if wp10 is not None:
        replay["acceptance"] = WP10_ACCEPTANCE
        replay["wp10"] = wp10
        if stored_problem is not None:  # Ruling A: recorded here only; the comparison was skipped
            replay["stored_verdict_problem"] = stored_problem
    _write_json(out / "replay.json", replay)
    if args.wp10:  # sealed (Global Constraint 1): complete or not, never the comparison
        _wp10_status(code == EXIT_MATCH, out / "replay.json")
        return code
    status = {EXIT_MATCH: "match", EXIT_MISMATCH: "MISMATCH", EXIT_INCOMPLETE: "INCOMPLETE"}[code]
    print(f"replay_v3: {status}: {out / 'replay.json'}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
