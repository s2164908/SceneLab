"""The ``adversarial`` clip (task V8b, tier 2, RQ3): the paper's "protected actor moved" forgery
applied to a copy of the formal Stage 3.1 capability 8 evidence (user decisions U8, U10, U19).

The cell (U10; the record on new-repo ``origin/main``): ``data/stage31/records/
s31-2be17464046a773db9ac.json``, task ``s31-c8``, kind C, cell seed 11 (on screen ``c08/C/11``),
status passed, selected execution 0 (``cand-f4cf509bda9693de2167``, job seed 1547519201, hazard),
``SAFE_STOP_PROTECTED_ACTOR`` with the benign control ``REACHED_GOAL``, every predicate true.

* Left: the Unity replay of the selected execution (``video.replay_v3`` in the rc3 worktree with
  the execution's job seed); its recomputed verdict must equal the stored one.
* Right: the SAME frames; the verdict is the counted verifier's on a forged copy of the replayed
  evidence (``video.forge_evidence``: the pedestrian's ``pose_x`` moved in
  ``telemetry/actors.csv``, resealed, no repair step), which must fail only
  ``protected_actor_on_declared_path`` and keep the outcome codes. A forgery of a copy of the
  stored formal evidence is the cross-check and must give the same result.

The recording is an R42 cell made by ``video.replay_launches``: ``<raw root>/c8-<run>-selected/``
with ``launches.json`` and ``launch-<k>/`` (``load_cell``: at most five launches, the accepted one the
first whose verdict matched). With ``--redress-record`` (V11b, task 19) it is of the redressed rc3
worktree that apply record describes, taken as ``make_physics_montage`` takes its recordings (the
replay ran at its HEAD and carries its redress, ``cc.check_redress``); without it, of the archived
rc3. The cell is the montage's capability 8 (R-V55: one recording per execution) and may be a link
to the montage's cell; the provenance then names the real directory. The forgeries are judged by
the counted verifier in the archived rc3 worktree (``load_forgery`` requires ``RC3_COMMIT``): no
patch of the redress changes verifier code (it changes Unity's display layer, adds scripts, tests and
``docs/isarc27/ATTRIBUTION.md``, and re-pins the runtime lock), and the replayed side's source is
the accepted launch's evidence.

Only the hazard episode (the pedestrian scene) is shown, whole (window null, real time), on both
sides; the control episode is verified with the recording but not shown.

Parts: an opening card of verbatim text, the side-by-side episode with a label over each tile and
a caption under each, and an end card of verbatim text (both cards U16: up the longer of 4 s and
one second per 20 characters). No source footer (U19 has none).

On-screen text (U19, typed below as ``APPROVED_LINES``). The numbers come from new-repo
``origin/main`` ``data/derived/stage31.json`` -> ``adversarial`` and the measured shift; the cell
from the record; the captions from the two verify_v3 outputs. Before anything is drawn the burn
guard refuses unless the filled numbers are exactly 47, 19, 28, 30, 8, "1, 7, 8 and 9", 22 and 20,
the record's cell is s31-c8 / C / 11, and both forged verdicts fail only
``protected_actor_on_declared_path``; and then unless the composed lines are exactly
``APPROVED_LINES`` (``cc.require_approved_lines``).

Outputs: ``<out-root>/adversarial.mp4``, ``adversarial.json`` (provenance,
``isarc27-video-clip/v1``) and ``<out-root>/adversarial/`` (stills, ``contact-sheet.png``,
intermediates in ``work/``); ``--out-root`` defaults to ``VIDEO_ROOT/clips``.

Run (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_adversarial \\
        --redress-record <VIDEO_ROOT>/raw/redress/v<N>/apply-rc3.json --threads 4

``--plan-only`` checks everything and prints the burned lines, writing nothing.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from video import clip_common as cc
from video import forge_evidence as fe
from video import frames, manifest, preflight
from video.clip_common import dig
from video.compose import burn_overlay, concat, contact_sheet, side_by_side, title_card
from video.encode import OUT_HEIGHT, OUT_WIDTH, extract_frame, unity_window

CLIP_ID: Final = "adversarial"
RUN_ID: Final = "s31-2be17464046a773db9ac"
TASK_ID: Final = "s31-c8"
TASK_KIND: Final = "C"
CAPABILITY: Final = 8
CELL_SEED: Final = 11
SELECTED_INDEX: Final = 0
JOB_SEED: Final = 1547519201
CANDIDATE_ID: Final = "cand-f4cf509bda9693de2167"
OUTCOME_CODE: Final = "SAFE_STOP_PROTECTED_ACTOR"
CONTROL_OUTCOME_CODE: Final = "REACHED_GOAL"
PREDICATE_COUNT: Final = 37  # every one true in the record (U10)
FAILING_PREDICATE: Final = fe.EXPECTED_PREDICATE  # protected_actor_on_declared_path
HAZARD: Final = "hazard"
CONTROL: Final = "control"
OUT_SIZE: Final = (OUT_WIDTH, OUT_HEIGHT)
DX_TOLERANCE_M: Final = 1e-6  # R-V38: the measured shift must be the approved 20 m to this
MAX_EPISODE_FRAMES: Final = 1500  # rc3's DEFAULT_FRAME_REQUEST max_frames; a 30 s episode is 750

RC3_COMMIT: Final = fe.RC3_COMMIT
RECORD_PATH: Final = f"data/stage31/records/{RUN_ID}.json"
DERIVED_PATH: Final = "data/derived/stage31.json"
GIT_REF: Final = "origin/main"
DEFAULT_MANIFEST: Final = Path(__file__).with_name("clips.yaml")
RECORDING_NAME: Final = f"c{CAPABILITY}-{RUN_ID}-selected"
FORGERY_NAMES: Final = {"replayed": "forgery-replayed", "stored": "forgery-stored"}

DECISION: Final = "U19"
DECISIONS: Final = {
    "U8": "the plan's synthetic cap 3 kinematic case is replaced by a real-bytes forgery: Unity"
    " re-records the passing run, the right side is the same frames judged on forged evidence",
    "U10": "the paper's c8-protected-actor-moved recipe (closure._protected_moved, no repair) on a"
    " copy of the formal cap 8 evidence (s31-c8/C/11), judged fresh by the counted verifier;"
    " expected to fail protected_actor_on_declared_path",
    "U19": "the on-screen text, approved filled (47, 19, 28, 30, 8, '1, 7, 8 and 9', 22, 20 m),"
    " burned only after the code checks",
}
# The filled values the user approved (U19). The burn guard compares the values read from the
# derived data and the measured shift with these, and refuses on any difference.
APPROVED_VALUES: Final = {
    "forgeries": "47",
    "real_bytes": "19",
    "synthetic": "28",
    "required": "30",
    "real_bytes_classes": "8",
    "real_bytes_capabilities": "1, 7, 8 and 9",
    "synthetic_only_classes": "22",
    "dx": "20",
}
# Every line burned on screen, in order, exactly as the user approved it (U19): the opening card's
# three paragraphs, the left and right labels, the left and right captions, the end card's three
# paragraphs.
APPROVED_LINES: Final = (
    "Forged evidence: the 'protected actor moved' forgery from the paper's adversarial set,"
    " applied to the formal capability 8 run (c08/C/11).",
    "The pedestrian is moved 20 m in the logged telemetry; the frames are unchanged. The verdict"
    " is recomputed.",
    "This forgery was made for this video; it is not one of the 47 forgeries counted in the paper.",
    "formal run (Unity replay)",
    "same frames, forged log",
    "verify_v3: passed | outcome_code: SAFE_STOP_PROTECTED_ACTOR",
    "verify_v3: failed | failing predicate: protected_actor_on_declared_path",
    "All 47 forgeries were detected (19 built from real run bytes, 28 synthetic), covering all 30"
    " required case classes.",
    "Only 8 of these classes (capabilities 1, 7, 8 and 9) have a forgery built from real run"
    " bytes, taken from development runs before the counted runs.",
    "The other 22 classes have only synthetic forgeries.",
)
LEFT_LABEL: Final = "formal run (Unity replay)"
RIGHT_LABEL: Final = "same frames, forged log"


class RecordingRefused(ValueError):
    """A recording, record, forgery or source that must not be used for the clip, with what is
    wrong."""


@dataclass(frozen=True)
class Recording:
    directory: Path  # the accepted launch's directory (replay.json, evidence/, frames/)
    replay: Mapping[str, Any]
    job: Mapping[str, Any]
    hazard: cc.Episode
    control: cc.Episode
    cell_dir: Path | None = None  # R42: the cell directory (launches.json + launch-<k>/)
    launches: Mapping[str, Any] | None = None  # its launches.json


@dataclass(frozen=True)
class Forgery:
    name: str  # "replayed" or "stored"
    directory: Path
    result: Mapping[str, Any]
    dx: float
    recomputed: Mapping[str, Any]  # what was recomputed from the files on disk


# =============================================================================================
# the record and the derived numbers
# =============================================================================================


def cell_name(record: Mapping[str, Any]) -> str:
    """``c08/C/11``: capability (two digits), task kind, cell seed."""
    return f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}"


def check_record(record: Mapping[str, Any]) -> list[str]:
    """What is wrong with a record as the source of this clip (empty: nothing): the cell
    s31-c8 / C / 11 of capability 8, status passed with ``SAFE_STOP_PROTECTED_ACTOR``, selection
    execution 0 (hazard, the candidate and job seed above), whose stored verification has all 37
    predicates true, compile fidelity, a passed benign control ``REACHED_GOAL``, no safety
    violation and no error."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    need(
        record.get("schema_version") == "stage31-run/v1", f"schema {record.get('schema_version')!r}"
    )
    need(record.get("matrix") == "official", f"matrix {record.get('matrix')!r}, not official")
    need(record.get("run_id") == RUN_ID, f"run_id {record.get('run_id')!r}")
    need(record.get("task_id") == TASK_ID, f"task_id {record.get('task_id')!r}, not {TASK_ID}")
    need(record.get("task_kind") == TASK_KIND, f"task_kind {record.get('task_kind')!r}")
    need(record.get("capability") == CAPABILITY, f"capability {record.get('capability')!r}")
    need(record.get("seed") == CELL_SEED, f"cell seed {record.get('seed')!r}, not {CELL_SEED}")
    need(record.get("status") == "passed", f"status {record.get('status')!r}, not passed")
    need(record.get("outcome_code") == OUTCOME_CODE, f"outcome_code {record.get('outcome_code')!r}")
    selection = record.get("selection") or {}
    need(
        selection.get("execution_index") == SELECTED_INDEX,
        f"selected execution {selection.get('execution_index')!r}, not {SELECTED_INDEX}",
    )
    need(selection.get("passed") is True, "the selected candidate did not pass")
    need(
        selection.get("candidate_id") == CANDIDATE_ID,
        f"selected candidate {selection.get('candidate_id')!r}",
    )
    executions = record.get("executions") or []
    if not executions:
        problems.append("no executions")
        return problems
    execution = executions[SELECTED_INDEX]
    need(execution.get("purpose") == "hazard", f"execution 0 purpose {execution.get('purpose')!r}")
    need(execution.get("seed") == JOB_SEED, f"execution 0 seed {execution.get('seed')!r}")
    need(
        execution.get("candidate_id") == CANDIDATE_ID,
        f"execution 0 candidate {execution.get('candidate_id')!r}",
    )
    verification = execution.get("verification") or {}
    predicates = verification.get("predicates")
    if not isinstance(predicates, Mapping) or len(predicates) != PREDICATE_COUNT:
        problems.append(f"execution 0 has not {PREDICATE_COUNT} predicates")
    elif not all(value is True for value in predicates.values()):
        problems.append(
            f"execution 0 has predicates that are not true: "
            f"{sorted(k for k, v in predicates.items() if v is not True)}"
        )
    for key, want in (
        ("outcome_code", OUTCOME_CODE),
        ("control_outcome_code", CONTROL_OUTCOME_CODE),
        ("compile_fidelity", True),
        ("control_passed", True),
        ("safety_violation", None),
        ("error", None),
    ):
        need(
            verification.get(key) == want,
            f"execution 0 {key} {verification.get(key)!r}, not {want!r}",
        )
    return problems


def capabilities_text(capabilities: Sequence[int]) -> str:
    """``[1, 7, 8, 9]`` as ``1, 7, 8 and 9``."""
    names = [str(c) for c in capabilities]
    if not names:
        raise ValueError("no capabilities")
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def check_derived(adversarial: Mapping[str, Any]) -> list[str]:
    """What is wrong with the derived ``adversarial`` block as the end card's source (empty:
    nothing): the counts the card writes must add up and every required class be detected."""
    problems = []
    counts = (
        "forgeries",
        "real_bytes",
        "synthetic",
        "required",
        "real_bytes_classes",
        "synthetic_only_classes",
        "detected",
        "closed",
    )
    try:
        odd = [k for k in counts if type(adversarial[k]) is not int]
        odd += (
            []
            if all(type(c) is int for c in adversarial["real_bytes_capabilities"])
            else ["real_bytes_capabilities"]
        )
        if odd:
            return [f"not integers: {odd}"]
        if adversarial["real_bytes"] + adversarial["synthetic"] != adversarial["forgeries"]:
            problems.append("real_bytes + synthetic != forgeries")
        if (
            adversarial["real_bytes_classes"] + adversarial["synthetic_only_classes"]
            != adversarial["required"]
        ):
            problems.append("real_bytes_classes + synthetic_only_classes != required")
        if not adversarial["detected"] == adversarial["closed"] == adversarial["required"]:
            problems.append(
                f"detected {adversarial['detected']}, closed {adversarial['closed']}, required"
                f" {adversarial['required']}: not every required class is detected"
            )
        if len(adversarial["real_bytes_capabilities"]) < 1:
            problems.append("no real_bytes_capabilities")
    except (KeyError, TypeError) as exc:
        problems.append(f"the adversarial block has no usable {exc}")
    return problems


def filled_values(adversarial: Mapping[str, Any], dx: str) -> dict[str, str]:
    """The ``{}`` values of U19 as they are written on screen."""
    return {
        "forgeries": str(adversarial["forgeries"]),
        "real_bytes": str(adversarial["real_bytes"]),
        "synthetic": str(adversarial["synthetic"]),
        "required": str(adversarial["required"]),
        "real_bytes_classes": str(adversarial["real_bytes_classes"]),
        "real_bytes_capabilities": capabilities_text(adversarial["real_bytes_capabilities"]),
        "synthetic_only_classes": str(adversarial["synthetic_only_classes"]),
        "dx": dx,
    }


# =============================================================================================
# the recording
# =============================================================================================


def check_replay(
    replay: Mapping[str, Any],
    record: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]],
    *,
    wanted_size: tuple[int, int] = cc.CAPTURE_SIZE,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> list[str]:
    """What is wrong with the recording's ``replay.json`` (empty: nothing): ``cc.check_replay_run``
    (in the worktree at ``worktree_commit``, by default the archived rc3), ``cc.check_redress``
    (the ``redress`` an apply record expects, or none: the archived build) and, for this cell,
    execution 0 at its job seed, and a stored and a replayed verdict equal to the record's (every
    predicate, both outcome codes, passed, no error)."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    stored = record["executions"][SELECTED_INDEX]["verification"]
    need(
        replay.get("execution_index") == SELECTED_INDEX,
        f"execution_index {replay.get('execution_index')!r}, not {SELECTED_INDEX}",
    )
    need(
        replay.get("execution_purpose") == "hazard", f"purpose {replay.get('execution_purpose')!r}"
    )
    need(replay.get("seed") == JOB_SEED, f"seed {replay.get('seed')!r}, not {JOB_SEED}")
    need(dig(replay, "record", "run_id") == RUN_ID, f"run {dig(replay, 'record', 'run_id')!r}")
    need(dig(replay, "record", "task_id") == TASK_ID, "the replay is of another task")
    need(dig(replay, "record", "cell_seed") == CELL_SEED, "the replay is of another cell seed")
    need(
        dig(replay, "record", "outcome_code") == record.get("outcome_code"),
        "the replay's record outcome_code differs",
    )
    for name in ("stored_verdict", "replayed_verdict"):
        verdict = replay.get(name) or {}
        need(
            verdict.get("predicates") == stored.get("predicates"),
            f"{name}.predicates differ from the record's",
        )
        for key in ("outcome_code", "control_outcome_code", "control_passed", "compile_fidelity"):
            need(
                verdict.get(key) == stored.get(key),
                f"{name}.{key} {verdict.get(key)!r}, the record's {stored.get(key)!r}",
            )
        need(verdict.get("passed") is True, f"{name}.passed {verdict.get('passed')!r}")
        need(verdict.get("error_present") is False, f"{name} carries an error")
        need(verdict.get("safety_violation") is None, f"{name} has a safety violation")
    problems += cc.check_replay_run(
        replay,
        worktree_commit=RC3_COMMIT if worktree_commit is None else worktree_commit,
        attempts=attempts,
        wanted_size=wanted_size,
        out_size=OUT_SIZE,
    )
    problems += cc.check_redress(replay, redress)
    return problems


def _episode_count(folder: Path) -> int:
    meta = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
    count = meta.get("count")
    if (
        not isinstance(count, int)
        or isinstance(count, bool)
        or not 1 <= count <= MAX_EPISODE_FRAMES
    ):
        raise ValueError(f"{folder}/frames.json count {count!r}")
    return count


def load_recording(
    directory: Path,
    record: Mapping[str, Any],
    *,
    wanted_size: tuple[int, int] | None = None,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
    attempts: Sequence[Mapping[str, Any]] | None = None,
) -> Recording:
    """Read and verify the recording (``check_replay``, its job, both episodes' frames against
    ``frames.sha256``, which must list exactly those). ``attempts`` are the earlier launches (R42,
    ``cc.recording_attempts``); by default the ``<name>.attempt*`` directories beside ``directory``."""
    directory = Path(directory)
    wanted = cc.CAPTURE_SIZE if wanted_size is None else wanted_size
    try:
        replay = json.loads((directory / "replay.json").read_text(encoding="utf-8"))
        job = json.loads((directory / "evidence" / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"cannot read {directory}: {exc}") from exc
    if not isinstance(replay, dict) or not isinstance(job, dict):
        raise RecordingRefused("replay.json and job.json must be JSON objects")
    problems = check_replay(
        replay,
        record,
        cc.earlier_attempts(directory) if attempts is None else attempts,
        wanted_size=wanted,
        worktree_commit=worktree_commit,
        redress=redress,
    )
    if job.get("task_id") != TASK_ID or job.get("seed") != JOB_SEED:
        problems.append(f"the job is task {job.get('task_id')!r} at seed {job.get('seed')!r}")
    if job.get("candidate_id") != CANDIDATE_ID:
        problems.append(f"the job's candidate {job.get('candidate_id')!r}")
    if job.get("control_scene") is None:
        problems.append("the job has no control scene (capability 8 has one)")
    if problems:
        raise RecordingRefused(f"{directory / 'replay.json'}: " + "; ".join(problems))
    size = tuple(replay["frames_capture"]["size"])
    try:
        listed = frames.parse_sha256sum((directory / "frames.sha256").read_text(encoding="utf-8"))
        episodes, covered = {}, set()
        for name in (HAZARD, CONTROL):
            folder = directory / "frames" / name
            episode, keys = cc.load_episode(
                name, folder, listed, count=_episode_count(folder), size=size, capability=CAPABILITY
            )
            episodes[name] = episode
            covered |= keys
        cc.check_listed_exactly(listed, covered)
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"the frames of {directory} do not check out: {exc}") from exc
    return Recording(directory, replay, job, episodes[HAZARD], episodes[CONTROL])


def load_cell(
    cell_dir: Path,
    record: Mapping[str, Any],
    *,
    wanted_size: tuple[int, int] | None = None,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> Recording:
    """The R42 cell, as ``make_physics_montage.load_recording`` reads a capability's:
    ``launches.json`` (``cc.read_launches``: at most five launches, the accepted one the first
    match, every row equal to its ``launch-<k>/replay.json``), then the accepted launch verified by
    ``load_recording`` with the launches before it as the earlier attempts. ``cell_dir`` may be a
    link to the montage's capability 8 cell (R-V55: one recording per execution)."""
    cell_dir = Path(cell_dir)
    try:
        launches, launch_dir = cc.read_launches(cell_dir)
    except ValueError as exc:
        raise RecordingRefused(str(exc)) from exc
    rec = load_recording(
        launch_dir,
        record,
        wanted_size=wanted_size,
        worktree_commit=worktree_commit,
        redress=redress,
        attempts=cc.recording_attempts(launch_dir, cell_dir, launches),
    )
    return dataclasses.replace(rec, cell_dir=cell_dir, launches=launches)


# =============================================================================================
# the forgeries
# =============================================================================================


def load_forgery(name: str, directory: Path, record: Mapping[str, Any], source: Path) -> Forgery:
    """Read a ``forge_evidence`` result and check it again from the files: ``fe.check_forgery``,
    the record, cell and execution, the source it was made from (``source``), the rc3 commit, the
    recipe, and, recomputed here from the kept bundles, the changed files, the telemetry shift and
    the sha256 of both ``actors.csv``."""
    directory = Path(directory)
    try:
        result = json.loads((directory / "forgery.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"forgery {name}: cannot read {directory}: {exc}") from exc
    problems = [f"check_forgery: {p}" for p in fe.check_forgery(result)]
    if result.get("schema") != fe.SCHEMA:
        problems.append(f"schema {result.get('schema')!r}")
    if result.get("problems"):
        problems.append(f"the tool reported {result.get('problems')}")
    stored = record["executions"][SELECTED_INDEX]
    for key, want in (
        ("run_id", RUN_ID),
        ("task_id", TASK_ID),
        ("task_kind", TASK_KIND),
        ("cell_seed", CELL_SEED),
        ("execution_index", SELECTED_INDEX),
        ("job_seed", JOB_SEED),
        ("candidate_id", CANDIDATE_ID),
        ("stored_evidence_dir", stored.get("evidence_dir")),
    ):
        if dig(result, "record", key) != want:
            problems.append(f"record.{key} {dig(result, 'record', key)!r}, not {want!r}")
    if dig(result, "source", "dir") != str(source):
        problems.append(f"made from {dig(result, 'source', 'dir')!r}, not {str(source)!r}")
    if dig(result, "source", "is_the_stored_evidence") is not (name == "stored"):
        problems.append("the source is not the one this side names")
    stored_v = {k: v for k, v in stored["verification"].items() if k != "metrics"}
    if result.get("stored_verification") != stored_v:
        problems.append("its stored verification is not the record's")
    if (
        dig(result, "rc3_worktree", "commit") != RC3_COMMIT
        or dig(result, "rc3_worktree", "dirty") is not False
    ):
        problems.append(f"rc3 worktree {result.get('rc3_worktree')!r}")
    for key, want in (
        ("case_id", fe.CASE_ID),
        ("closes", fe.CASE_CLASS),
        ("paper_expected_predicate", FAILING_PREDICATE),
    ):
        if dig(result, "recipe", key) != want:
            problems.append(f"recipe.{key} {dig(result, 'recipe', key)!r}")
    if dig(result, "recipe", "mutator", "function") != "_protected_moved":
        problems.append("the mutator is not closure._protected_moved")
    if dig(result, "recipe", "repair_cap8_control", "applied") is not False:
        problems.append("the repair step was applied (U10: it is not)")
    recomputed: dict[str, Any] = {}
    dx = float("nan")
    try:
        unforged = directory / "unforged" / fe.ACTORS_CSV
        forged = directory / "forged" / fe.ACTORS_CSV
        recomputed["unforged_vs_forged"] = fe.tree_diff(
            directory / "unforged", directory / "forged"
        )
        recomputed["telemetry"] = fe.telemetry_delta(unforged, forged)
        recomputed["unforged_actors_csv_sha256"] = fe.file_sha256(unforged)
        recomputed["forged_actors_csv_sha256"] = fe.file_sha256(forged)
        recomputed["source_actors_csv_sha256"] = fe.file_sha256(Path(source) / fe.ACTORS_CSV)
        dx = fe.measured_dx(recomputed["telemetry"])
    except (OSError, ValueError, KeyError) as exc:
        problems.append(f"recomputing from the bundles: {exc}")
    else:
        bundles = result.get("bundles") or {}
        for key in ("unforged_vs_forged",):
            if recomputed[key] != bundles.get(key):
                problems.append(f"{key} on disk differs from the result")
        if recomputed["telemetry"] != result.get("telemetry"):
            problems.append("the telemetry shift on disk differs from the result")
        for side in ("unforged", "forged"):
            if recomputed[f"{side}_actors_csv_sha256"] != bundles.get(f"{side}_actors_csv_sha256"):
                problems.append(f"the {side} actors.csv on disk is not the judged one")
        if recomputed["source_actors_csv_sha256"] != dig(result, "source", "actors_csv_sha256"):
            problems.append("the source's actors.csv changed since it was forged")
    if problems:
        raise RecordingRefused(f"forgery {name} ({directory}): " + "; ".join(problems))
    return Forgery(name, directory, result, dx, recomputed)


# =============================================================================================
# what is burned on screen (U19) and the burn guard
# =============================================================================================


def opening_paragraphs(cell: str, values: Mapping[str, str]) -> list[str]:
    return [
        "Forged evidence: the 'protected actor moved' forgery from the paper's adversarial set,"
        f" applied to the formal capability {CAPABILITY} run ({cell}).",
        f"The pedestrian is moved {values['dx']} m in the logged telemetry; the frames are"
        " unchanged. The verdict is recomputed.",
        "This forgery was made for this video; it is not one of the"
        f" {values['forgeries']} forgeries counted in the paper.",
    ]


def end_paragraphs(values: Mapping[str, str]) -> list[str]:
    return [
        f"All {values['forgeries']} forgeries were detected ({values['real_bytes']} built from"
        f" real run bytes, {values['synthetic']} synthetic), covering all {values['required']}"
        " required case classes.",
        f"Only {values['real_bytes_classes']} of these classes (capabilities"
        f" {values['real_bytes_capabilities']}) have a forgery built from real run bytes, taken"
        " from development runs before the counted runs.",
        f"The other {values['synthetic_only_classes']} classes have only synthetic forgeries.",
    ]


def _word(passed: Any) -> str:
    return "passed" if passed is True else "failed"


def left_caption(replay: Mapping[str, Any]) -> list[str]:
    """Under the left tile: verify_v3's verdict on the replayed evidence (replay.json)."""
    verdict = replay["replayed_verdict"]
    return [f"verify_v3: {_word(verdict['passed'])} | outcome_code: {verdict['outcome_code']}"]


def right_caption(forgery: Forgery) -> list[str]:
    """Under the right tile: verify_v3's verdict on the forged copy of the replayed evidence."""
    forged = forgery.result["forged"]
    return [
        f"verify_v3: {_word(forged['passed'])} | failing predicate: {', '.join(forged['failed'])}"
    ]


def burn_guard(
    values: Mapping[str, str], record: Mapping[str, Any], forgeries: Sequence[Forgery]
) -> list[str]:
    """U19 / R-V37 / R-V38: what stops the burn (empty: nothing). (a) the filled values are exactly
    the approved ones and each measured shift is the approved 20 m itself (|dx - 20| < 1e-6, not
    only the rendered string); (b) the record's cell is s31-c8 / C / 11; (c) every forged verdict
    fails only ``protected_actor_on_declared_path`` and passes ``fe.check_forgery`` (the message
    lists the problems it found)."""
    problems = []
    if dict(values) != APPROVED_VALUES:
        diff = {
            k: values.get(k)
            for k in set(values) | set(APPROVED_VALUES)
            if values.get(k) != APPROVED_VALUES.get(k)
        }
        problems.append(f"(a) filled values differ from the approved ones: {diff}")
    cell = (record.get("task_id"), record.get("task_kind"), record.get("seed"))
    if cell != (TASK_ID, TASK_KIND, CELL_SEED):
        problems.append(f"(b) the record's cell is {cell}, not {(TASK_ID, TASK_KIND, CELL_SEED)}")
    names = sorted(f.name for f in forgeries)
    if names != sorted(FORGERY_NAMES):
        problems.append(f"(c) forgeries {names}, not {sorted(FORGERY_NAMES)}")
    approved_dx = float(APPROVED_VALUES["dx"])
    for forgery in forgeries:
        forged = forgery.result.get("forged") or {}
        # the card writes the rendered string; the number itself must also be the approved shift
        if not abs(forgery.dx - approved_dx) < DX_TOLERANCE_M:
            problems.append(
                f"(a) the {forgery.name} forgery moved the pedestrian by dx {forgery.dx!r} m, not"
                f" {approved_dx:g} m (within {DX_TOLERANCE_M:g} m)"
            )
        reasons = fe.check_forgery(forgery.result)
        if forged.get("failed") != [FAILING_PREDICATE] or reasons:
            problems.append(
                f"(c) the {forgery.name} forgery fails {forged.get('failed')!r}, not only"
                f" {FAILING_PREDICATE}"
                + (f"; check_forgery: {'; '.join(reasons)}" if reasons else "")
            )
    return problems


def plan_text(
    record: Mapping[str, Any],
    values: Mapping[str, str],
    recording: Recording,
    forgeries: Sequence[Forgery],
) -> dict[str, Any]:
    """Every line to burn, after the burn guard (``RecordingRefused``) and checked against
    ``APPROVED_LINES`` (``cc.UnapprovedText``)."""
    problems = burn_guard(values, record, forgeries)
    if problems:
        raise RecordingRefused("burn guard: " + "; ".join(problems))
    replayed = next(f for f in forgeries if f.name == "replayed")
    opening = opening_paragraphs(cell_name(record), values)
    ending = end_paragraphs(values)
    labels = [LEFT_LABEL, RIGHT_LABEL]
    columns = [left_caption(recording.replay), right_caption(replayed)]
    burned = [*opening, *labels, *columns[0], *columns[1], *ending]
    cc.require_approved_lines(burned, APPROVED_LINES, DECISION)
    opening_joined, ending_joined = "\n".join(opening), "\n".join(ending)
    return {
        "opening_paragraphs": opening,
        "opening_lines": cc.spaced_card_lines(opening),
        "opening_seconds": cc.verbatim_card_seconds(opening_joined),
        "opening_frames": cc.verbatim_card_frames(opening_joined),
        "labels": labels,
        "columns": columns,
        "end_paragraphs": ending,
        "end_lines": cc.spaced_card_lines(ending),
        "end_seconds": cc.verbatim_card_seconds(ending_joined),
        "end_frames": cc.verbatim_card_frames(ending_joined),
        "burned_lines": burned,
    }


# =============================================================================================
# provenance
# =============================================================================================


def recording_provenance(rec: Recording, record: Mapping[str, Any]) -> dict[str, Any]:
    execution = record["executions"][SELECTED_INDEX]
    capture = rec.replay["frames_capture"]
    sums = rec.directory / "frames.sha256"
    return {
        "execution_index": SELECTED_INDEX,
        "execution_purpose": execution["purpose"],
        "candidate_id": CANDIDATE_ID,
        "job_seed": JOB_SEED,
        "cell_seed": record["seed"],
        "directory": str(rec.directory),
        "stored_evidence_dir": execution.get("evidence_dir"),
        **cc.replay_blocks(rec.replay, rec.directory, cell_dir=rec.cell_dir, launches=rec.launches),
        "redress": rec.replay.get("redress"),
        "launches": None
        if rec.cell_dir is None or rec.launches is None
        else cc.launches_block(rec.cell_dir, rec.launches, rec.directory),
        "episode": {  # the whole episode from frame 0 (V11d: frame 1 in place of frame 0)
            **cc.episode_block(rec.hazard, sums=sums, capture=capture, out_size=OUT_SIZE),
            **unity_window(rec.hazard.directory, 0).provenance,
        },
        "control_episode_not_shown": {
            **cc.episode_block(rec.control, sums=sums, capture=capture, out_size=OUT_SIZE),
            "why": "the clip shows the hazard episode (the pedestrian scene) only; the benign"
            " control episode was recorded and verified with it (its verdict REACHED_GOAL is part"
            " of both verify_v3 outputs) but is not on screen",
        },
    }


def forgery_provenance(forgery: Forgery) -> dict[str, Any]:
    result = forgery.result

    def judged(name: str) -> dict[str, Any]:
        v = result[name]["verification"]
        return {
            "passed": result[name]["passed"],
            "failed": result[name]["failed"],
            **{k: v.get(k) for k in fe.VERDICT_KEYS},
            "predicates": v.get("predicates"),
            "min_protected_clearance_m": (v.get("metrics") or {}).get("min_protected_clearance_m"),
        }

    return {
        "directory": str(forgery.directory),
        "forgery_json": cc.file_record(forgery.directory / "forgery.json"),
        "source": result["source"],
        "source_unchanged": result["source_unchanged"],
        "unforged": judged("unforged"),
        "forged": judged("forged"),
        "predicates_identical_to_stored": result["unforged"]["verification"]["predicates"]
        == result["stored_verification"]["predicates"],
        "bundles": result["bundles"],
        "telemetry": result["telemetry"],
        "telemetry_control": result.get("telemetry_control"),
        "dx_m": {"value": forgery.dx, "rendered": fe.render_dx(forgery.dx)},
        "recomputed_from_disk": dict(forgery.recomputed),
        "verifier": result.get("verifier"),
        "task": result.get("task"),
        "rc3_worktree": result.get("rc3_worktree"),
        "tool": result.get("tool"),
    }


# =============================================================================================
# rendering
# =============================================================================================


def grid_frames(count: int, stills: int = 6) -> list[int]:
    """The contact sheet's frames of the episode: evenly spaced from frame 1 (frame 0 is Unity's
    unrendered first frame; the clip shows frame 1 in its place) to the last."""
    return cc.evenly_spaced_frames(count, stills, first=1)


def render(
    recording: Recording,
    forgeries: Sequence[Forgery],
    record: Mapping[str, Any],
    record_info: Mapping[str, Any],
    derived: Mapping[str, Any],
    derived_info: Mapping[str, Any],
    values: Mapping[str, str],
    *,
    out_root: Path,
    threads: int | None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """Make the clip: the opening card, the hazard episode side by side (the same frames on both
    tiles) with the labels and captions, the end card; stills, contact sheet, provenance."""
    out_root = Path(out_root)
    preflight.check_output_path(out_root)
    text = plan_text(record, values, recording, forgeries)  # the burn guard, before any drawing
    work, sheet_dir = cc.work_dir(out_root, CLIP_ID), out_root / CLIP_ID
    final = out_root / f"{CLIP_ID}.mp4"
    count = len(recording.hazard.entries)

    caption = cc.render_columns_caption(text["columns"], work / "caption.png")
    opening = title_card(
        text["opening_lines"], work / "opening-card.mp4", text["opening_seconds"], threads=threads
    )
    cc.clip_facts(opening, text["opening_frames"])
    ending = title_card(
        text["end_lines"], work / "end-card.mp4", text["end_seconds"], threads=threads
    )
    cc.clip_facts(ending, text["end_frames"])
    episode = cc.encode_episode(
        recording.hazard.directory,
        work / "hazard.mp4",
        count,
        threads=threads,
        unity_capture=unity_window(recording.hazard.directory, 0).unity_capture,
    )
    both = side_by_side(
        episode, episode, work / "side-by-side.mp4", text["labels"], threads=threads
    )
    episode_clip = burn_overlay(both, caption, work / "episode.mp4", threads=threads)
    concat([opening, episode_clip, ending], final, threads=threads)
    parts = [text["opening_frames"], count, text["end_frames"]]
    starts = cc.part_offsets(parts)
    total = sum(parts)

    picks: list[tuple[int, str]] = [(text["opening_frames"] // 2, "opening card")]
    picks += [
        (starts[1] + n, f"episode frame {n} (clip frame {starts[1] + n})")
        for n in grid_frames(count)
    ]
    picks.append((starts[2] + text["end_frames"] // 2, "end card"))
    stills = [
        extract_frame(final, index, sheet_dir / f"still-f{index:05d}.png") for index, _ in picks
    ]
    sheet = contact_sheet(stills, [label for _, label in picks], sheet_dir / "contact-sheet.png")

    segments = [
        {"part": "opening card", "clip": cc.clip_facts(opening, text["opening_frames"])},
        {
            "part": "the hazard episode: formal run (left) and the same frames with the forged"
            " log's verdict (right)",
            "layout": "side_by_side",
            "clip": cc.clip_facts(episode_clip, count),
            "tile_clip": cc.clip_facts(episode, count),
            "side_by_side": cc.clip_facts(both, count),
            "same_frames_ruling": "both tiles are the same encode of the same recorded frames;"
            " only the labels and captions differ",
        },
        {"part": "end card", "clip": cc.clip_facts(ending, text["end_frames"])},
    ]
    by_name = {f.name: f for f in forgeries}
    document = cc.provenance_document(
        clip_id=CLIP_ID,
        tier=2,
        rq="RQ3",
        tool=tool,
        output=cc.output_block(
            final, total, contact_sheet=str(sheet), stills=[str(p) for p in stills]
        ),
        on_screen_text={
            "decision": "U19 (user-approved, filled): exactly these lines, nothing else",
            "opening_paragraphs": text["opening_paragraphs"],
            "opening_lines": text["opening_lines"],
            "opening_seconds": text["opening_seconds"],
            "opening_frames": text["opening_frames"],
            "labels": text["labels"],
            "columns": text["columns"],
            "end_paragraphs": text["end_paragraphs"],
            "end_lines": text["end_lines"],
            "end_seconds": text["end_seconds"],
            "end_frames": text["end_frames"],
            "card_length_rule": "U16: the longer of 4 s and one second per 20 characters of the"
            " card's text (its three paragraphs joined by newlines)",
            "values": dict(values),
            "approved_values": dict(APPROVED_VALUES),
            "fields": {
                "cell": "the record: capability, task_kind, seed",
                "dx": "measured: pose_x of the pedestrian, forged minus unforged actors.csv of the"
                " replayed copy (equal for the stored copy)",
                "counts": f"{DERIVED_PATH} at {GIT_REF} -> adversarial",
                "left caption": "replay.json replayed_verdict (verify_v3 on the replayed evidence)",
                "right caption": "forgery-replayed/forgery.json forged (verify_v3 on the forged"
                " copy of the replayed evidence)",
            },
            "burned_lines": text["burned_lines"],
            "burn_guard": {
                "checks": [
                    "(a) the filled values equal APPROVED_VALUES (47, 19, 28, 30, 8,"
                    " '1, 7, 8 and 9', 22, 20) and each measured dx is 20 m within 1e-6 (R-V38)",
                    "(b) the record's cell is s31-c8 / C / 11",
                    "(c) both forged verdicts fail only protected_actor_on_declared_path",
                    "the burned lines equal APPROVED_LINES (clip_common.require_approved_lines)",
                ],
                "passed": True,
            },
            "source_footer": None,
        },
        window_rule={
            "window": None,
            "episode": HAZARD,
            "frames": count,
            "speed": 1.0,
            "text": "the whole hazard episode: frame n is at episode t = first_frame_t_s + n / 25"
            " s, 1:1 with output frames, real time; no window was cut",
        },
        sources={
            "record": {
                **dict(record_info),
                "run_id": record["run_id"],
                "task_id": record["task_id"],
                "task_kind": record["task_kind"],
                "capability": record["capability"],
                "cell_seed": record["seed"],
                "cell": cell_name(record),
                "status": record["status"],
                "outcome_code": record["outcome_code"],
                "selection": record["selection"],
                "stored_verification": {
                    k: v
                    for k, v in record["executions"][SELECTED_INDEX]["verification"].items()
                    if k != "metrics"
                },
            },
            "derived": {**dict(derived_info), "adversarial": dict(derived)},
            "recording": recording_provenance(recording, record),
            "forgeries": {name: forgery_provenance(by_name[name]) for name in FORGERY_NAMES},
            "forgery_recipe": by_name["replayed"].result["recipe"],
            "decisions": dict(DECISIONS),
            "manifest_entry": dict(manifest_entry),
        },
        segments=segments,
    )
    document["decision"] = {"id": DECISION, "related": ["U8", "U10", "U16"]}
    document["clip_frames"] = {
        "opening_start": starts[0],
        "episode_start": starts[1],
        "end_start": starts[2],
        "episode_frames": count,
    }
    provenance = cc.write_provenance(out_root / f"{CLIP_ID}.json", document)
    return {"clip": final, "provenance": provenance, "contact_sheet": sheet, "document": document}


# =============================================================================================
# command line
# =============================================================================================


def manifest_entry(path: Path) -> dict[str, Any]:
    clips = {clip.id: clip for clip in manifest.load_clips(path)}
    if CLIP_ID not in clips:
        raise ValueError(f"{path} has no entry for {CLIP_ID}")
    clip = clips[CLIP_ID]
    return json.loads(json.dumps({"source": clip.source, "layout": clip.layout}, default=dict))


@dataclass(frozen=True)
class Inputs:
    record: Mapping[str, Any]
    record_info: Mapping[str, Any]
    derived: Mapping[str, Any]
    derived_info: Mapping[str, Any]
    recording: Recording
    forgeries: tuple[Forgery, ...]
    values: Mapping[str, str]


def load_all(args: argparse.Namespace, root: Path) -> Inputs:
    """Everything the clip is made from, checked: the record, the derived numbers, the recording,
    both forgeries (the shifts must agree) and the filled values."""
    raw = Path(args.raw_root) if args.raw_root else Path(preflight.VIDEO_ROOT) / "raw" / CLIP_ID
    try:
        expected, head = cc.redress_expectation(args.redress_record, "rc3")
    except ValueError as exc:
        raise RecordingRefused(str(exc)) from exc
    record, record_info = cc.read_git_json(root, args.ref, RECORD_PATH)
    problems = check_record(record)
    if problems:
        raise RecordingRefused(f"record {RUN_ID}: " + "; ".join(problems))
    derived_doc, derived_info = cc.read_git_json(root, args.ref, DERIVED_PATH)
    derived = derived_doc.get("adversarial") if isinstance(derived_doc, Mapping) else None
    if not isinstance(derived, Mapping):
        raise RecordingRefused(f"{DERIVED_PATH} has no adversarial block")
    problems = check_derived(derived)
    if problems:
        raise RecordingRefused(f"{DERIVED_PATH} adversarial: " + "; ".join(problems))
    recording = load_cell(raw / RECORDING_NAME, record, worktree_commit=head, redress=expected)
    sources = {
        "replayed": recording.directory / "evidence",
        "stored": Path(record["executions"][SELECTED_INDEX]["evidence_dir"]),
    }
    forgeries = tuple(
        load_forgery(name, raw / FORGERY_NAMES[name], record, sources[name])
        for name in FORGERY_NAMES
    )
    rendered = {f.name: fe.render_dx(f.dx) for f in forgeries}
    if len(set(rendered.values())) != 1:
        raise RecordingRefused(
            f"the two forgeries moved the pedestrian by different amounts: {rendered}"
        )
    values = filled_values(derived, rendered["replayed"])
    return Inputs(record, record_info, derived, derived_info, recording, forgeries, values)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_adversarial", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument(
        "--raw-root",
        default=None,
        help="the recording (R42: c8-<run>-selected/launches.json + launch-<k>/) and the"
        " forgeries (default VIDEO_ROOT/raw/adversarial)",
    )
    parser.add_argument(
        "--redress-record",
        default=None,
        help="the rc3 apply record (video.redress) the recording was made with; none: the"
        " archived rc3",
    )
    parser.add_argument(
        "--ref", default=GIT_REF, help="git ref the record and derived data are read from"
    )
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="check everything, print the burned lines, write nothing",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    """``root`` is this tool's clone (the record and the derived data are read from it with
    ``git show``); by default the clone this file is in."""
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    inputs = load_all(args, root)
    text = plan_text(inputs.record, inputs.values, inputs.recording, inputs.forgeries)
    if args.plan_only:
        print(
            json.dumps(
                {
                    "burned_lines": text["burned_lines"],
                    "values": dict(inputs.values),
                    "opening": [text["opening_seconds"], text["opening_frames"]],
                    "end": [text["end_seconds"], text["end_frames"]],
                    "opening_lines": text["opening_lines"],
                    "end_lines": text["end_lines"],
                    "episode_frames": len(inputs.recording.hazard.entries),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    out_root = Path(args.out_root) if args.out_root else Path(preflight.VIDEO_ROOT) / "clips"
    result = render(
        inputs.recording,
        inputs.forgeries,
        inputs.record,
        inputs.record_info,
        inputs.derived,
        inputs.derived_info,
        inputs.values,
        out_root=out_root,
        threads=args.threads,
        tool=cc.tool_info(root, sys.argv, "video/make_adversarial.py"),
        manifest_entry=manifest_entry(DEFAULT_MANIFEST),
    )
    output = result["document"]["output"]
    print(f"clip: {result['clip']}")
    print(f"  {output['frames']} frames, {output['duration_s']} s, {output['bytes']} bytes")
    print(f"provenance: {result['provenance']}")
    print(f"contact sheet: {result['contact_sheet']}")
    print(f"decision: {DECISION}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
