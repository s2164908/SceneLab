"""The ``site_tasks`` clip (task V7, tier 1, RQ2): three construction-site tasks from the site
formal run, each a real Unity recording made by ``video.replay_v3`` in the site worktree, in the
order s2, s5, s8, then an end card.

Cells (user decisions U4, U14: the formal run's selected candidate of the first passed cell of each
task, seed 11, execution 0): ``i27-s2-w2`` (Jackal placement, laydown yard), ``i27-s5-w1``
(humanoid stop at the slab edge), ``i27-s8-w1`` (truck stops for a pedestrian, haul road). Each
is an R42 cell made by ``video.replay_launches``: ``<raw root>/<task_id>-s11/`` with
``launches.json`` and ``launch-<k>/`` (``replay.json``, ``frames/<episode>/``, ``frames.sha256``,
``evidence/``); ``load_cell`` reads it as ``make_physics_fix`` reads its cells (``cc.read_launches``:
at most five launches, the accepted one the first whose verdict matched; the launches before it are
its attempts for R25/U6). With ``--redress-record`` (V11b-2, task 19: Lane C's redress of the site
branch) every accepted launch must have run at that apply record's HEAD and carry its redress
(``cc.check_redress``: base, patches with sha256 and result trees, HEAD, final tree, templates);
without it, the archived site worktree (``SITE_COMMIT``) and no redress are expected. A recording
is refused unless its ``replay.json`` says exit 0, verdicts matched, no infrastructure error, no
post-run problem, that worktree commit, the stored job's seed, and a stored and replayed verdict
equal to the record's (status, outcome code, control outcome code), and its frames on disk are
exactly the frames its ``frames.sha256`` lists. The provenance lists every launch's verdict (R42)
and the replay's redress block (base tag, patch sha256s).

Parts, each task: a card with the task's prompt verbatim (U14, U16: up the longer of 4 s and one
second per 20 characters of the prompt), then the whole 30 s hazard episode (frames 0 to 749, real
time, 1:1 with output frames; no window is cut): s5 and s8 side by side with their control
episode, s2 full width (it has no control scene, U13). After the three tasks, the end card.

On-screen text (controller notes V7; every burned line is listed in the provenance):

* card: ``Site task <task_id>, seed <cell seed>`` and the prompt in quotes, wrapped at spaces
  only (every word kept); the prompt is the task set's (``benchmarks/isarc27/site.json`` of the
  site worktree, the file the formal run used: its sha256 is checked against ``run_info.json``,
  and the prompt's sha256 against the job's ``prompt_sha256`` and the task's truth);
* side by side: ``hazard scene`` and ``control scene`` over the tiles; under the left tile
  ``status: <record status> | outcome_code: <outcome code>``; under the right tile
  ``control_outcome_code: <control outcome code>``; and, as a line of its own centred across both
  tiles at the very bottom, ``source: site formal run``;
* s2: ``task scene`` at the top left; at the bottom left ``status: <status> | outcome_code:
  <outcome code>``; and the same centred bottom line ``source: site formal run``;
* end card: ``Background machinery is static and visual only.`` and ``Physics is the same as in
  Stage 3.1.``

The background machinery check (is it visible in each task's captured view?) is a person's look at
the frames: ``--machinery-check`` names the JSON file that records it (task id -> a list of
observations: ``visible``, ``episode``, ``frame``, ``what``), which goes into the provenance with
a still of that frame.

Outputs: ``<out-root>/site_tasks.mp4``, ``site_tasks.json`` (provenance, ``isarc27-video-clip/v1``)
and ``<out-root>/site_tasks/`` (stills, ``contact-sheet.png``, intermediates in ``work/``);
``--out-root`` defaults to ``VIDEO_ROOT/clips``.

Run (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_site_clip \\
        --raw-root <raw>/site_tasks --redress-record <VIDEO_ROOT>/raw/redress/v<N>/apply-site.json \\
        --machinery-check <file> --threads 4

``--plan-only`` checks the recordings and prints the burned lines, writing nothing.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from video import clip_common as cc
from video import frames, manifest, preflight, replay_common
from video.clip_common import dig
from video.compose import (
    CARD_PX,
    burn_overlay,
    concat,
    contact_sheet,
    side_by_side,
    title_card,
)
from video.encode import OUT_HEIGHT, OUT_WIDTH, extract_frame, unity_window
from video.overlay import overlay_lines, wrap_text

CLIP_ID: Final = "site_tasks"
CELL_SEED: Final = 11
JOB_SEED: Final = 1547519201  # every cell's execution-0 job seed
EPISODE_FRAMES: Final = 750  # 30 s at 25 fps: the whole episode, frames 0..749
# the wanted capture size; a smaller one needs a recorded reason and an earlier timeout (R25)
CAPTURE_SIZE: Final = (1280, 720)
OUT_SIZE: Final = (OUT_WIDTH, OUT_HEIGHT)
REPLAY_SCHEMA: Final = cc.REPLAY_SCHEMA
HAZARD, CONTROL = "hazard", "control"

SITE_COMMIT: Final = "002a0e581220112ee14cf29c18e9beaf13871b2d"  # the site worktree (detached)
FORMAL_COMMIT: Final = "561a38b2e6e88e78ff89760fc8b65bdbc491189f"  # the formal run's git_head
ARCHIVE_TAG: Final = "archive/isarc27/site-tasks"
# Seen with `git ls-remote --tags origin 'archive/isarc27/*'` on 2026-11-03 (the lane's clone has
# no such tag and was not fetched into): recorded as observed, not re-checked by this script.
ARCHIVE_TAG_OBSERVED: Final = {
    "command": "git ls-remote --tags origin 'archive/isarc27/*'",
    "observed_on": "2026-11-03",
    "tag_object": "6a622f0d8eea8cde598d8cb67d745bab35c624f8",
    "peels_to": SITE_COMMIT,
}
# 561a38b2..002a0e58 may add only these (controller notes V7): no Unity project, verifier or
# task change.
ALLOWED_DIFF: Final = frozenset(
    {"scripts/isarc27_fidelity_recompute.py", "tests/stage31/test_isarc27_fidelity_recompute.py"}
)
DIFF_NOTE: Final = (
    "561a38b2..002a0e58 only adds scripts/isarc27_fidelity_recompute.py and its test"
    " (tests/stage31/test_isarc27_fidelity_recompute.py): no Unity project, verifier or task"
    " change, so a replay at 002a0e58 runs what the formal run ran at 561a38b2"
)
TASKS_FILE: Final = "benchmarks/isarc27/site.json"
RUN_INFO: Final = "data/site/run_info.json"
RECORD_PATH: Final = "data/site/records/{run_id}.json"
RECORD_REF: Final = "origin/main"

SOURCE_LINE: Final = "source: site formal run"
HAZARD_LABEL, CONTROL_LABEL, TASK_LABEL = "hazard scene", "control scene", "task scene"
END_LINES: Final = [
    "Background machinery is static and visual only.",
    "Physics is the same as in Stage 3.1.",
]
CARD_TEXT_WIDTH: Final = 1080  # px; the wrapped prompt, narrower than the 1252 px a card allows
GRID_STILLS: Final = 4  # the contact sheet shows this many evenly spaced frames of each episode
SITE_WORKTREE: Path = cc.WORKTREES_ROOT / "site"
DEFAULT_MANIFEST: Final = Path(__file__).with_name("clips.yaml")


class RecordingRefused(ValueError):
    """A recording, record or source that must not be used for the clip, with what is wrong."""


@dataclass(frozen=True)
class CellSpec:
    task_id: str
    run_id: str  # the record's name in data/site/records/


# U14: the first passed cell per task in task order W1 -> W3, seed 11 (the table is checked
# against each record, never trusted)
CELLS: tuple[CellSpec, ...] = (
    CellSpec("i27-s2-w2", "s31-dd3342be14b3e544e59d"),
    CellSpec("i27-s5-w1", "s31-ed187ed7d8937960e5ae"),
    CellSpec("i27-s8-w1", "s31-ffc2fa80a8de93ec6add"),
)


Episode = cc.Episode  # frames verified against the recording's sha256 list


@dataclass(frozen=True)
class Recording:
    spec: CellSpec
    directory: Path  # the accepted launch's directory (replay.json, evidence/, frames/)
    record: Mapping[str, Any]
    record_info: Mapping[str, Any]
    replay: Mapping[str, Any]
    job: Mapping[str, Any]
    episodes: Mapping[str, Episode]
    cell_dir: Path | None = None  # R42: the cell directory (launches.json + launch-<k>/)
    launches: Mapping[str, Any] | None = None  # its launches.json

    @property
    def has_control(self) -> bool:
        return CONTROL in self.episodes


# =============================================================================================
# the record and the recording
# =============================================================================================


def stored_verification(record: Mapping[str, Any]) -> Mapping[str, Any]:
    """The verification of the record's execution 0 (the selected one)."""
    return record["executions"][0]["verification"]


def check_record(spec: CellSpec, record: Mapping[str, Any]) -> list[str]:
    """What is wrong with a record as the source of a cell (empty: nothing). It must be this task's
    passed site cell at seed 11 whose selected execution is execution 0 (a first-time pass), with
    the job seed and a stored verification that agrees with the record's own status and outcome."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    need(
        record.get("schema_version") == "stage31-run/v1", f"schema {record.get('schema_version')!r}"
    )
    need(record.get("matrix") == "site", f"matrix {record.get('matrix')!r}, not site")
    need(record.get("run_id") == spec.run_id, f"run_id {record.get('run_id')!r}")
    need(record.get("task_id") == spec.task_id, f"task_id {record.get('task_id')!r}")
    need(record.get("seed") == CELL_SEED, f"cell seed {record.get('seed')!r}, not {CELL_SEED}")
    need(record.get("status") == "passed", f"status {record.get('status')!r}, not passed")
    selection = record.get("selection") or {}
    need(
        selection.get("execution_index") == 0,
        f"selected execution {selection.get('execution_index')!r}",
    )
    need(selection.get("passed") is True, "the selected candidate did not pass")
    executions = record.get("executions") or []
    execution = executions[0] if executions else {}
    need(execution.get("purpose") == "hazard", f"execution 0 purpose {execution.get('purpose')!r}")
    need(execution.get("seed") == JOB_SEED, f"execution 0 seed {execution.get('seed')!r}")
    need(
        execution.get("candidate_id") == selection.get("candidate_id"),
        "execution 0 is not the selected candidate's",
    )
    verification = execution.get("verification") or {}
    need(
        isinstance(record.get("outcome_code"), str) and bool(record.get("outcome_code")),
        "the record has no outcome_code",
    )
    need(
        verification.get("outcome_code") == record.get("outcome_code"),
        f"stored outcome_code {verification.get('outcome_code')!r} differs from the record's"
        f" {record.get('outcome_code')!r}",
    )
    return problems


def check_replay(
    replay: Mapping[str, Any],
    spec: CellSpec,
    record: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]],
    *,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> list[str]:
    """What is wrong with a recording's ``replay.json`` for use in the clip (empty: nothing).
    ``attempts`` are the earlier launches (R42, ``cc.recording_attempts``): a capture smaller than
    ``CAPTURE_SIZE`` (R25) is only allowed after exactly one earlier attempt at that size whose
    PlayMode failures are all Unity Test Framework timeouts. The replay must have run at
    ``worktree_commit`` (by default the archived site worktree) with the ``redress`` an apply record
    expects, or with none when none is expected (``cc.check_redress``)."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    verification = stored_verification(record)
    need(replay.get("execution_index") == 0, f"execution_index {replay.get('execution_index')!r}")
    need(
        replay.get("execution_purpose") == "hazard", f"purpose {replay.get('execution_purpose')!r}"
    )
    need(replay.get("seed") == JOB_SEED, f"seed {replay.get('seed')!r}, not {JOB_SEED}")
    need(dig(replay, "record", "run_id") == spec.run_id, f"run {dig(replay, 'record', 'run_id')!r}")
    need(dig(replay, "record", "task_id") == spec.task_id, "the replay is of another task")
    need(dig(replay, "record", "cell_seed") == CELL_SEED, "the replay is of another cell seed")
    need(
        dig(replay, "record", "status") == record.get("status"),
        "the replay's record status differs",
    )
    need(
        dig(replay, "record", "outcome_code") == record.get("outcome_code"),
        "the replay's record outcome_code differs",
    )
    for name in ("stored_verdict", "replayed_verdict"):
        verdict = replay.get(name) or {}
        for key in ("outcome_code", "control_outcome_code"):
            need(
                verdict.get(key) == verification.get(key),
                f"{name}.{key} {verdict.get(key)!r}, the record's {verification.get(key)!r}",
            )
        need(verdict.get("passed") is True, f"{name}.passed {verdict.get('passed')!r}")
    problems += cc.check_replay_run(
        replay,
        worktree_commit=SITE_COMMIT if worktree_commit is None else worktree_commit,
        attempts=attempts,
        wanted_size=CAPTURE_SIZE,
        out_size=OUT_SIZE,
    )
    problems += cc.check_redress(replay, redress)
    return problems


def load_episode(
    name: str, directory: Path, listed: Mapping[str, str], *, capability: int, size: tuple[int, int]
) -> tuple[Episode, set[str]]:
    """One episode's frames, verified against the recording's ``frames.sha256``
    (``cc.load_episode``) and as large as the replay says; with the list keys it covers."""
    return cc.load_episode(
        name, directory, listed, count=EPISODE_FRAMES, size=size, capability=capability
    )


def load_recording(
    spec: CellSpec,
    directory: Path,
    record: Mapping[str, Any],
    record_info: Mapping[str, Any],
    *,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
    attempts: Sequence[Mapping[str, Any]] | None = None,
) -> Recording:
    """Read and verify one recording (``check_record``, ``check_replay``, its frames, its job).
    ``attempts`` are the earlier launches (R42, ``cc.recording_attempts``); by default the
    ``<name>.attempt*`` directories beside ``directory``."""
    directory = Path(directory)
    problems = check_record(spec, record)
    if problems:
        raise RecordingRefused(f"{spec.task_id}: record {spec.run_id}: " + "; ".join(problems))
    try:
        replay = json.loads((directory / "replay.json").read_text(encoding="utf-8"))
        job = json.loads((directory / "evidence" / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"{spec.task_id}: cannot read {directory}: {exc}") from exc
    if not isinstance(replay, dict) or not isinstance(job, dict):
        raise RecordingRefused(f"{spec.task_id}: replay.json and job.json must be JSON objects")
    problems = check_replay(
        replay,
        spec,
        record,
        earlier_attempts(directory) if attempts is None else attempts,
        worktree_commit=worktree_commit,
        redress=redress,
    )
    if job.get("task_id") != spec.task_id or job.get("seed") != JOB_SEED:
        problems.append(f"the job is task {job.get('task_id')!r} at seed {job.get('seed')!r}")
    expect_control = stored_verification(record).get("control_outcome_code") is not None
    if (job.get("control_scene") is not None) != expect_control:
        problems.append("the job's control scene and the record's control outcome disagree")
    if problems:
        raise RecordingRefused(
            f"{spec.task_id}: {directory / 'replay.json'}: " + "; ".join(problems)
        )

    size = tuple(replay["frames_capture"]["size"])
    names = [HAZARD, *([CONTROL] if expect_control else [])]
    try:
        listed = frames.parse_sha256sum((directory / "frames.sha256").read_text(encoding="utf-8"))
        loaded = {
            name: load_episode(
                name,
                directory / "frames" / name,
                listed,
                capability=int(record["capability"]),
                size=size,  # type: ignore[arg-type]
            )
            for name in names
        }
        cc.check_listed_exactly(listed, set().union(*(keys for _ep, keys in loaded.values())))
        episodes = {name: episode for name, (episode, _keys) in loaded.items()}
    except (OSError, ValueError) as exc:
        raise RecordingRefused(
            f"{spec.task_id}: the frames of {directory} do not check out: {exc}"
        ) from exc
    return Recording(spec, directory, record, record_info, replay, job, episodes)


def load_cell(
    spec: CellSpec,
    cell_dir: Path,
    record: Mapping[str, Any],
    record_info: Mapping[str, Any],
    *,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> Recording:
    """One task's R42 cell, as ``make_physics_fix.load_cell`` reads a side's: ``launches.json``
    (``cc.read_launches``: at most five launches, the accepted one the first match, every row equal
    to its ``launch-<k>/replay.json``), then the accepted launch verified by ``load_recording`` with
    the launches before it as the earlier attempts (R25/U6)."""
    cell_dir = Path(cell_dir)
    try:
        launches, launch_dir = cc.read_launches(cell_dir)
    except ValueError as exc:
        raise RecordingRefused(f"{spec.task_id}: {exc}") from exc
    rec = load_recording(
        spec,
        launch_dir,
        record,
        record_info,
        worktree_commit=worktree_commit,
        redress=redress,
        attempts=cc.recording_attempts(launch_dir, cell_dir, launches),
    )
    return dataclasses.replace(rec, cell_dir=cell_dir, launches=launches)


# =============================================================================================
# the task set (the prompt) and the worktree
# =============================================================================================


def task_prompt(
    worktree: Path, rec: Recording, *, clone: Path, ref: str
) -> tuple[str, dict[str, Any]]:
    """The task's prompt from the site worktree's task set, and what was checked: the task set is
    the file the formal run used (``data/site/run_info.json`` at the record ref: its
    ``tasks_file_sha256``), and the prompt's sha256 is the job's ``prompt_sha256`` and the task's
    ``truth.prompt_sha256`` (the repository's own ``prompt_sha256`` is
    ``sha256(prompt.encode('utf-8'))``)."""
    path = Path(worktree) / TASKS_FILE
    file = cc.file_record(path)
    run_info, run_info_source = cc.read_git_json(Path(clone), ref, RUN_INFO)
    if file["sha256"] != run_info.get("tasks_file_sha256"):
        raise RecordingRefused(
            f"{path} (sha256 {file['sha256']}) is not the task set the formal run used"
            f" ({run_info.get('tasks_file_sha256')})"
        )
    tasks = [
        t
        for t in json.loads(path.read_text(encoding="utf-8"))["tasks"]
        if t.get("task_id") == rec.spec.task_id
    ]
    if len(tasks) != 1:
        raise RecordingRefused(f"{len(tasks)} tasks named {rec.spec.task_id} in {path}")
    prompt = tasks[0]["prompt"]
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    wanted = {
        "job.prompt_sha256": rec.job.get("prompt_sha256"),
        "task.truth.prompt_sha256": dig(tasks[0], "truth", "prompt_sha256"),
    }
    wrong = {k: v for k, v in wanted.items() if v != digest}
    if wrong:
        raise RecordingRefused(f"{rec.spec.task_id}: sha256 of the prompt is {digest}, not {wrong}")
    return prompt, {
        "task_set": file,
        "run_info": run_info_source,
        "task_set_sha256_equals_run_info": True,
        "prompt_sha256": digest,
        "matches": sorted(wanted),
        "method": "sha256 of the prompt's UTF-8 bytes (scenelab.stage31.core.prompt_sha256) equals"
        " the job's prompt_sha256 and the task truth's prompt_sha256; the replay itself also"
        " refused to run unless the repository's Task (from the same file) hashed to the job's",
    }


def site_worktree_info(worktree: Path, recordings: Sequence[Recording]) -> dict[str, Any]:
    """The old repository's archived site worktree (the task set; the replays ran in it, or,
    redressed, in the worktree their redress names, ``replay_commits``): its remote and commit
    (which must be ``SITE_COMMIT``), detached or not, clean or not, the archive tag, and the diff to
    the formal run's commit (which may only add ``ALLOWED_DIFF``)."""
    identity = cc.git_identity(Path(worktree))
    if identity["commit"] != SITE_COMMIT:
        raise RecordingRefused(f"{worktree} is at {identity['commit']}, not {SITE_COMMIT}")
    try:
        tag_commit = replay_common.run_git(
            worktree, "rev-parse", "--verify", f"refs/tags/{ARCHIVE_TAG}^{{commit}}"
        )
    except replay_common.GitError:
        tag_commit = None
    if tag_commit not in (None, SITE_COMMIT):
        raise RecordingRefused(f"tag {ARCHIVE_TAG} is at {tag_commit}, not {SITE_COMMIT}")
    status = replay_common.run_git(
        worktree, "diff", "--name-status", f"{FORMAL_COMMIT}..{SITE_COMMIT}"
    )
    changes = [line.split("\t") for line in status.splitlines() if line.strip()]
    names = sorted(name for _kind, name in changes)
    if set(names) - ALLOWED_DIFF or any(kind != "A" for kind, _name in changes):
        raise RecordingRefused(
            f"{FORMAL_COMMIT[:8]}..{SITE_COMMIT[:8]} changes more than the two added files:"
            f" {changes}"
        )
    return {
        "repo": identity["remote_url"],
        "path": identity["repo"],
        "branch": None if identity["branch"] == "HEAD" else identity["branch"],
        "detached": identity["branch"] == "HEAD",
        "commit": identity["commit"],
        "describe": identity["describe"],
        "dirty": identity["dirty"],
        "archive_tag": {
            "name": ARCHIVE_TAG,
            "peels_to_in_the_lanes_clone": tag_commit,
            "observed_on_the_remote": ARCHIVE_TAG_OBSERVED,
        },
        "formal_run_commit": FORMAL_COMMIT,
        "diff_formal_run_to_worktree": {"names": names, "changes": changes, "note": DIFF_NOTE},
        "replay_commits": {
            rec.spec.task_id: dig(rec.replay, "worktree", "commit") for rec in recordings
        },
    }


# =============================================================================================
# what is burned on screen
# =============================================================================================


def card_lines(task_id: str, seed: int, prompt: str) -> list[str]:
    """The prompt card: ``Site task <id>, seed <cell seed>`` (the record's seed) and the quoted
    prompt, wrapped at spaces only (every word kept)."""
    quoted = f'"{prompt}"'
    wrapped = wrap_text(quoted, CARD_TEXT_WIDTH, CARD_PX)
    if " ".join(wrapped) != quoted:
        raise RecordingRefused("the wrapped prompt is not the prompt word for word")
    return [f"Site task {task_id}, seed {seed}", *wrapped]


def status_line(record: Mapping[str, Any]) -> str:
    (status,) = overlay_lines(record, [("", "status")])
    (code,) = overlay_lines(record, [("", "outcome_code")])
    return f"status: {status} | outcome_code: {code}"


def control_line(record: Mapping[str, Any]) -> str:
    (code,) = overlay_lines(stored_verification(record), [("", "control_outcome_code")])
    return f"control_outcome_code: {code}"


def cell_text(rec: Recording, prompt: str) -> dict[str, Any]:
    """Everything burned into one task's parts: the card and, by layout, the labels and captions."""
    lines = card_lines(rec.spec.task_id, rec.record["seed"], prompt)
    text: dict[str, Any] = {
        "card_lines": lines,
        "card_seconds": cc.verbatim_card_seconds(prompt),
        "card_frames": cc.verbatim_card_frames(prompt),
        "prompt": prompt,
        "footer": SOURCE_LINE,  # its own line, centred at the very bottom, under both tiles
    }
    status = status_line(rec.record)
    if rec.has_control:
        text["layout"] = "side_by_side"
        text["labels"] = [HAZARD_LABEL, CONTROL_LABEL]
        text["columns"] = [[status], [control_line(rec.record)]]
        text["burned_lines"] = [
            *lines,
            *text["labels"],
            *text["columns"][0],
            *text["columns"][1],
            SOURCE_LINE,
        ]
    else:
        text["layout"] = "full_width"
        text["label"] = TASK_LABEL
        text["caption"] = [status]
        text["burned_lines"] = [*lines, TASK_LABEL, status, SOURCE_LINE]
    return text


def end_text() -> dict[str, Any]:
    joined = "\n".join(END_LINES)
    return {
        "lines": list(END_LINES),
        "seconds": cc.verbatim_card_seconds(joined),
        "frames": cc.verbatim_card_frames(joined),
    }


def plan_text(recordings: Sequence[Recording], prompts: Mapping[str, str]) -> dict[str, Any]:
    cells = {rec.spec.task_id: cell_text(rec, prompts[rec.spec.task_id]) for rec in recordings}
    end = end_text()
    return {
        "cells": cells,
        "end": end,
        "burned_lines": [*[ln for c in cells.values() for ln in c["burned_lines"]], *END_LINES],
    }


# =============================================================================================
# the background machinery check (a person's look; recorded, not computed)
# =============================================================================================


def load_machinery_check(
    path: Path, recordings: Sequence[Recording]
) -> dict[str, list[dict[str, Any]]]:
    """``{task_id: [observation, ...]}`` from the JSON file the operator wrote after looking at the
    frames; an observation is ``{visible, episode, frame, what}``. Every task needs at least one,
    each naming a real frame of one of its episodes."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"cannot read the machinery check {path}: {exc}") from exc
    problems = []
    checked: dict[str, list[dict[str, Any]]] = {}
    for rec in recordings:
        task = rec.spec.task_id
        entries = data.get(task) if isinstance(data, dict) else None
        if not isinstance(entries, list) or not entries:
            problems.append(f"{task}: no entry (a list of observations)")
            continue
        for entry in entries:
            frame = entry.get("frame") if isinstance(entry, dict) else None
            if (
                not isinstance(entry, dict)
                or not isinstance(entry.get("visible"), bool)
                or entry.get("episode") not in rec.episodes
                or isinstance(frame, bool)
                or not isinstance(frame, int)
                or not 0 <= frame < EPISODE_FRAMES
                or not str(entry.get("what") or "").strip()
            ):
                problems.append(f"{task}: needs visible (bool), episode, frame and what: {entry!r}")
                break
        else:
            checked[task] = [
                {k: entry[k] for k in ("visible", "episode", "frame", "what")} for entry in entries
            ]
    if problems:
        raise RecordingRefused("the machinery check is incomplete: " + "; ".join(problems))
    return checked


# =============================================================================================
# provenance of one recording
# =============================================================================================


def episode_provenance(rec: Recording, ep: Episode) -> dict[str, Any]:
    """An episode's frames as the clip shows them: the whole episode from frame 0, with frame 1
    in place of Unity's unrendered frame 0 (``unity_window``, the statement the encode uses; V11d)."""
    return {
        **cc.episode_block(
            ep,
            sums=rec.directory / "frames.sha256",
            capture=rec.replay["frames_capture"],
            out_size=OUT_SIZE,
        ),
        **unity_window(ep.directory, 0).provenance,
    }


playmode_failures = cc.playmode_failures
earlier_attempts = cc.earlier_attempts


def recording_provenance(
    rec: Recording, prompt: str, prompt_check: Mapping[str, Any]
) -> dict[str, Any]:
    r = rec.replay
    record = rec.record
    selection = record["selection"]
    shared = cc.replay_blocks(r, rec.directory, cell_dir=rec.cell_dir, launches=rec.launches)
    return {
        "task_id": rec.spec.task_id,
        "task_kind": record["task_kind"],
        "capability": record["capability"],
        "directory": str(rec.directory),
        "record": {
            **dict(rec.record_info),
            "run_id": record["run_id"],
            "status": record["status"],
            "outcome_code": record["outcome_code"],
        },
        "run_id": record["run_id"],
        "cell_seed": record["seed"],
        "job_seed": r["seed"],
        "candidate_id": selection["candidate_id"],
        "execution_index": r["execution_index"],
        "has_control_scene": rec.has_control,
        "no_control_scene_note": None
        if rec.has_control
        else (
            "this task's job has no control scene (control_scene is null; the record's"
            " control_outcome_code is null): the single episode is shown full width as 'task scene'"
            " (U13)"
        ),
        "prompt": prompt,
        "prompt_check": dict(prompt_check),
        **shared,
        "verdict_comparison": {
            **shared["verdict_comparison"],
            "record_status": record["status"],
            "record_outcome_code": record["outcome_code"],
            "record_control_outcome_code": stored_verification(record).get("control_outcome_code"),
        },
        "redress": r.get("redress"),
        "launches": None
        if rec.cell_dir is None or rec.launches is None
        else cc.launches_block(rec.cell_dir, rec.launches, rec.directory),
        "episodes": {name: episode_provenance(rec, ep) for name, ep in rec.episodes.items()},
    }


# =============================================================================================
# rendering
# =============================================================================================


def grid_frames(count: int | None = None, stills: int = GRID_STILLS) -> list[int]:
    """The contact sheet's frames of an episode: evenly spaced from frame 1 (frame 0 is Unity's
    unrendered first frame; the clip shows frame 1 in its place) to the last."""
    return cc.evenly_spaced_frames(EPISODE_FRAMES if count is None else count, stills, first=1)


def render(
    recordings: Sequence[Recording],
    prompts: Mapping[str, str],
    prompt_checks: Mapping[str, Mapping[str, Any]],
    machinery: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    worktree_info: Mapping[str, Any],
    out_root: Path,
    threads: int | None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """Make the clip: cards, episodes (side by side or full width), the end card, stills, the
    contact sheet and the provenance."""
    out_root = Path(out_root)
    preflight.check_output_path(out_root)
    text = plan_text(recordings, prompts)
    work, sheet_dir = cc.work_dir(out_root, CLIP_ID), out_root / CLIP_ID
    final = out_root / f"{CLIP_ID}.mp4"

    captions = {}  # drawn first: text that does not fit stops the build before any encode
    for rec in recordings:
        cell = text["cells"][rec.spec.task_id]
        path = work / f"{rec.spec.task_id}-caption.png"
        captions[rec.spec.task_id] = (
            cc.render_columns_caption(cell["columns"], path, footer=cell["footer"])
            if rec.has_control
            else cc.render_labelled_caption(
                cell["label"], cell["caption"], path, footer=cell["footer"]
            )
        )

    parts: list[Path] = []
    part_frames: list[int] = []
    segments: list[dict[str, Any]] = []
    for rec in recordings:
        task = rec.spec.task_id
        cell = text["cells"][task]
        card = title_card(
            cell["card_lines"], work / f"{task}-card.mp4", cell["card_seconds"], threads=threads
        )
        cc.clip_facts(card, cell["card_frames"])  # the card has the frames its length rule says
        hazard = cc.encode_episode(
            rec.episodes[HAZARD].directory,
            work / f"{task}-hazard.mp4",
            EPISODE_FRAMES,
            threads=threads,
            unity_capture=unity_window(rec.episodes[HAZARD].directory, 0).unity_capture,
        )
        if rec.has_control:
            control = cc.encode_episode(
                rec.episodes[CONTROL].directory,
                work / f"{task}-control.mp4",
                EPISODE_FRAMES,
                threads=threads,
                unity_capture=unity_window(rec.episodes[CONTROL].directory, 0).unity_capture,
            )
            both = side_by_side(
                hazard, control, work / f"{task}-side-by-side.mp4", cell["labels"], threads=threads
            )
            episode_clip = burn_overlay(
                both, captions[task], work / f"{task}-episode.mp4", threads=threads
            )
            sources = {
                "hazard_clip": cc.clip_facts(hazard, EPISODE_FRAMES),
                "control_clip": cc.clip_facts(control, EPISODE_FRAMES),
                "side_by_side": cc.clip_facts(both, EPISODE_FRAMES),
            }
        else:
            episode_clip = burn_overlay(
                hazard, captions[task], work / f"{task}-episode.mp4", threads=threads
            )
            sources = {"hazard_clip": cc.clip_facts(hazard, EPISODE_FRAMES)}
        parts += [card, episode_clip]
        part_frames += [cell["card_frames"], EPISODE_FRAMES]
        segments.append(
            {"part": f"{task} prompt card", "clip": cc.clip_facts(card, cell["card_frames"])}
        )
        segments.append(
            {
                "part": f"{task} episode",
                "layout": cell["layout"],
                "clip": cc.clip_facts(episode_clip, EPISODE_FRAMES),
                **sources,
            }
        )
    end = title_card(END_LINES, work / "end-card.mp4", text["end"]["seconds"], threads=threads)
    cc.clip_facts(end, text["end"]["frames"])
    parts.append(end)
    part_frames.append(text["end"]["frames"])
    segments.append({"part": "end card", "clip": cc.clip_facts(end, text["end"]["frames"])})
    concat(parts, final, threads=threads)
    total = sum(part_frames)

    offsets = cc.part_offsets(part_frames)
    picks: list[tuple[int, str]] = []
    for i, rec in enumerate(recordings):
        card_at, episode_at = offsets[2 * i], offsets[2 * i + 1]
        picks.append((card_at + part_frames[2 * i] // 2, f"{rec.spec.task_id}: prompt card"))
        shown = sorted({*grid_frames(), *(o["frame"] for o in machinery[rec.spec.task_id])})
        picks += [
            (episode_at + n, f"{rec.spec.task_id}: episode frame {n} (clip frame {episode_at + n})")
            for n in shown
        ]
    picks.append((offsets[-1] + part_frames[-1] // 2, "end card"))
    stills = [
        extract_frame(final, index, sheet_dir / f"still-f{index:05d}.png") for index, _ in picks
    ]
    sheet = contact_sheet(stills, [label for _, label in picks], sheet_dir / "contact-sheet.png")

    cells = {
        rec.spec.task_id: {
            **recording_provenance(rec, prompts[rec.spec.task_id], prompt_checks[rec.spec.task_id]),
            "clip_frames": {
                "card_start": offsets[2 * i],
                "episode_start": offsets[2 * i + 1],
                "episode_frames": EPISODE_FRAMES,
            },
        }
        for i, rec in enumerate(recordings)
    }
    document = cc.provenance_document(
        clip_id=CLIP_ID,
        tier=1,
        rq="RQ2",
        tool=tool,
        output=cc.output_block(
            final, total, contact_sheet=str(sheet), stills=[str(p) for p in stills]
        ),
        on_screen_text={
            "decision": "controller notes V7 (U4, U13, U14, U16): exactly these lines, nothing"
            " else",
            "cells": {
                task: {
                    "card_lines": c["card_lines"],
                    "card_seconds": c["card_seconds"],
                    "card_frames": c["card_frames"],
                    "card_length_rule": "U16: the longer of 4 s and one second per 20 characters"
                    " of the prompt",
                    "layout": c["layout"],
                    "footer": c["footer"],
                    **(
                        {"labels": c["labels"], "columns": c["columns"]}
                        if c["layout"] == "side_by_side"
                        else {"label": c["label"], "caption": c["caption"]}
                    ),
                }
                for task, c in text["cells"].items()
            },
            "end_card": text["end"],
            "fields": {
                "status / outcome_code": "the formal run's record"
                " (data/site/records/<run>.json): status, outcome_code",
                "control_outcome_code": "the record's"
                " executions[0].verification.control_outcome_code",
                "prompt": "benchmarks/isarc27/site.json of the site worktree, checked by sha256",
                "seed": "the record's cell seed",
            },
            "burned_lines": text["burned_lines"],
        },
        window_rule={
            "window": None,
            "frames_per_episode": EPISODE_FRAMES,
            "speed": 1.0,
            "text": "each task shows the whole 30 s episode(s): frames 0 to 749 (frame n is at"
            " episode t = first_frame_t_s + n / 25 s), 1:1 with output frames, real time; no"
            " window was cut",
        },
        sources={
            "site_worktree": dict(worktree_info),
            "tasks_file": {"path": TASKS_FILE},
            "cells": cells,
            "machinery_check": {
                "what": "is the task's background machinery visible in its captured view? (a"
                " person's look at the frames, recorded here; no camera or scene was changed)",
                "by_task": {k: [dict(o) for o in v] for k, v in machinery.items()},
            },
            "manifest_entry": dict(manifest_entry),
        },
        segments=segments,
    )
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


def recording_dir(raw: Path, spec: CellSpec) -> Path:
    """A task's R42 cell directory (``launches.json`` + ``launch-<k>/``) below the raw root."""
    return Path(raw) / f"{spec.task_id}-s{CELL_SEED}"


def load_all(
    args: argparse.Namespace, root: Path
) -> tuple[list[Recording], dict[str, str], dict[str, Any]]:
    """The three tasks' accepted recordings (``load_cell``), made in the archived site worktree or,
    with ``--redress-record``, in the redressed site worktree that apply record describes (every
    replay at its HEAD, with its redress), and their prompts from the archived worktree's task
    set."""
    raw = Path(args.raw_root) if args.raw_root else Path(preflight.VIDEO_ROOT) / "raw" / CLIP_ID
    try:
        expected, head = cc.redress_expectation(args.redress_record, "site")
    except ValueError as exc:
        raise RecordingRefused(str(exc)) from exc
    recordings = []
    for spec in CELLS:
        record, info = cc.read_git_json(
            root, args.record_ref, RECORD_PATH.format(run_id=spec.run_id)
        )
        recordings.append(
            load_cell(
                spec, recording_dir(raw, spec), record, info, worktree_commit=head, redress=expected
            )
        )
    prompts, checks = {}, {}
    for rec in recordings:
        prompts[rec.spec.task_id], checks[rec.spec.task_id] = task_prompt(
            Path(args.worktree), rec, clone=root, ref=args.record_ref
        )
    return recordings, prompts, checks


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_site_clip", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument(
        "--raw-root",
        default=None,
        help="the recordings' folder: <task_id>-s11/launches.json + launch-<k>/ (R42; default"
        " VIDEO_ROOT/raw/site_tasks)",
    )
    parser.add_argument(
        "--redress-record",
        default=None,
        help="the site apply record (video.redress) the recordings were made with; none: the"
        " archived site worktree",
    )
    parser.add_argument(
        "--worktree",
        default=str(SITE_WORKTREE),
        help="the archived site worktree (the task set the prompts are read from)",
    )
    parser.add_argument(
        "--record-ref", default=RECORD_REF, help="git ref the records are read from"
    )
    parser.add_argument(
        "--machinery-check", default=None, help="JSON of the background machinery check"
    )
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="check the recordings, print the burned lines, write nothing",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    """``root`` is this tool's clone (the records are read from it with ``git show``); by default
    the clone this file is in."""
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    recordings, prompts, checks = load_all(args, root)
    info = site_worktree_info(Path(args.worktree), recordings)
    text = plan_text(recordings, prompts)
    if args.plan_only:
        print(
            json.dumps(
                {
                    "burned_lines": text["burned_lines"],
                    "cards": {
                        k: [c["card_seconds"], c["card_frames"]] for k, c in text["cells"].items()
                    },
                    "end": text["end"],
                    "recordings": {
                        rec.spec.task_id: {
                            "launch_dir": str(rec.directory),
                            "launches_used": (rec.launches or {}).get("launches_used"),
                            "capture_size": rec.replay["frames_capture"]["size"],
                            "episode_frames": {n: len(e.entries) for n, e in rec.episodes.items()},
                        }
                        for rec in recordings
                    },
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    if not args.machinery_check:
        raise SystemExit("--machinery-check is required (or --plan-only)")
    machinery = load_machinery_check(Path(args.machinery_check), recordings)
    out_root = Path(args.out_root) if args.out_root else Path(preflight.VIDEO_ROOT) / "clips"
    result = render(
        recordings,
        prompts,
        checks,
        machinery,
        worktree_info=info,
        out_root=out_root,
        threads=args.threads,
        tool=cc.tool_info(root, sys.argv, "video/make_site_clip.py"),
        manifest_entry=manifest_entry(DEFAULT_MANIFEST),
    )
    output = result["document"]["output"]
    print(f"clip: {result['clip']}")
    print(f"  {output['frames']} frames, {output['duration_s']} s, {output['bytes']} bytes")
    print(f"provenance: {result['provenance']}")
    print(f"contact sheet: {result['contact_sheet']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
