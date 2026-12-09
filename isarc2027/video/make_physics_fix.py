"""The ``physics_fix`` clip (task V8a, tier 2, RQ2): one Stage 3.1 formal-run cell, c04/C/11, shown as
its execution 0 (which failed the verifier) next to execution 3 (the first to pass, selected), each a
real Unity recording made by ``video.replay_v3`` in the rc3 worktree with the execution's OWN job seed
(R6, U7: "same seed" on screen means the cell seed 11, never the job seed).

The cell (user decision U7; the record on new-repo ``origin/main``):
``data/stage31/records/s31-4daea7a580b2b69bb719.json``, capability 4 "Humanoid shelf-to-table
placement", task ``s31-c4``, kind C, cell seed 11, status passed, selected execution 3
(``cand-3274b2333fdc3b571bf0``, ``PLACED``). Execution 0 is ``cand-d87f2abedc6d7235c8f5``, job seed
1547519201; execution 3 has job seed 2028604391. A stored verification has no ``passed`` key: failed
or passed is derived from the predicates (any false: failed; Q24).

Each side is an R42 cell made by ``video.replay_launches``: ``<raw root>/c4-<run>-exec<k>/``
with ``launches.json`` and ``launch-<k>/`` (at most five launches, the accepted one the first whose
verdict matched; ``load_cell``). With ``--redress-record`` (V11b, task 19) the recordings are of
the redressed rc3 worktree that apply record describes, as ``make_physics_montage`` takes them:
every replay ran at its HEAD and carries its redress (``cc.check_redress``: base, patches and
result trees, HEAD, final tree, templates); without it, of the archived rc3. Execution 3 is the
montage's capability 4 (R-V55: one recording per execution): its cell may be a link to the
montage's cell, and the provenance then names the real directory.

A recording is refused unless its ``replay.json`` says exit 0, verdicts matched, no infrastructure
error, no post-run problem, the expected worktree commit and redress, the right execution and job
seed, and a stored and a replayed verdict equal to the record's (every predicate, outcome code,
failed or passed), and its frames on disk are exactly the frames its ``frames.sha256`` lists.
Before anything is rendered the record is checked: executions 0 to 2 each have a false predicate,
execution 3 has none, the selection is execution 3, and the cell is s31-c4 / C / seed 11.

Parts: an opening card of verbatim text (U16: up the longer of 4 s and one second per 20 characters),
then the whole hazard episode of both executions side by side (window null, real time, 1:1 with
output frames; a shorter episode would hold its last frame, ``compose.side_by_side``).

On-screen text (Q24, approved unchanged by the user as decision U20; the provenance records it as
``decision``). Every line is listed in the provenance:

* card: ``Passed after evolution: Capability 4 - Humanoid shelf-to-table placement (c04/C/11)``,
  ``Executions 0 to 2 failed the verifier. With telemetry-fed evolution between executions, execution
  3 was the first to pass and was selected.``, ``Shown: execution 0 and execution 3, same cell, seed
  11.`` (wrapped at spaces only; the capability title is the demo report's, the numbers the record's);
* labels ``execution 0`` and ``execution 3 (selected)`` over the tiles; under the left tile
  ``verify_v3: failed | failed predicates:`` and the false predicates of execution 0, under the right
  one ``verify_v3: passed | outcome_code: PLACED``; and, as a line of its own centred across both
  tiles at the very bottom, ``source: Stage 3.1 formal run (c04/C/11)``.

Outputs: ``<out-root>/physics_fix.mp4``, ``physics_fix.json`` (provenance, ``isarc27-video-clip/v1``)
and ``<out-root>/physics_fix/`` (stills, ``contact-sheet.png``, intermediates in ``work/``);
``--out-root`` defaults to ``VIDEO_ROOT/clips``.

Run (heavy: inside the lane's memory limit)::

    systemd-run --user --collect --wait --pipe -p MemoryMax=1500M -p Nice=15 \\
        -p WorkingDirectory=$PWD -- video/.venv/bin/python -m video.make_physics_fix \\
        --redress-record <VIDEO_ROOT>/raw/redress/v<N>/apply-rc3.json --threads 4

``--plan-only`` checks the record and the recordings and prints the burned lines, writing nothing.
Both it and a render refuse (``cc.UnapprovedText``) when the composed lines are not exactly
``APPROVED_LINES``, the U20 text typed in this file (the burn guard).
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
from video import frames, manifest, preflight, replay_common
from video.clip_common import dig
from video.compose import burn_overlay, concat, contact_sheet, side_by_side, title_card
from video.encode import OUT_HEIGHT, OUT_WIDTH, extract_frame, unity_window

CLIP_ID: Final = "physics_fix"
RUN_ID: Final = "s31-4daea7a580b2b69bb719"
TASK_ID: Final = "s31-c4"
TASK_KIND: Final = "C"
CAPABILITY: Final = 4
CELL_SEED: Final = 11
SELECTED_INDEX: Final = 3
FAILED_INDICES: Final = (0, 1, 2)
OUT_SIZE: Final = (OUT_WIDTH, OUT_HEIGHT)
HAZARD: Final = "hazard"
MAX_EPISODE_FRAMES: Final = (
    1500  # rc3's DEFAULT_FRAME_REQUEST max_frames: a whole 30 s episode is 750
)

RC3_COMMIT: Final = "aacb7a9636bc293e814bcfeaf690f107b11ea83c"
RC3_TAG: Final = "stage31-rc3"
RECORD_PATH: Final = f"data/stage31/records/{RUN_ID}.json"
RECORD_REF: Final = "origin/main"
DEMO_REPORT: Final = "artifacts/stage31-demo-r1/demo-report.json"  # in the rc3 worktree
RC3_WORKTREE: Path = cc.WORKTREES_ROOT / "rc3"
DEFAULT_MANIFEST: Final = Path(__file__).with_name("clips.yaml")

DECISION: Final = "U20"
DECISION_NOTE: Final = (
    "Q24 (PM-revised draft) was approved unchanged by the user (decision U20, 11/03 ~22:55, passed on"
    " by the controller): the text burned is exactly the approved text"
)


@dataclass(frozen=True)
class Side:
    index: int  # the execution index in the record
    job_seed: int
    candidate_id: str
    label: str
    verdict: str  # "failed" or "passed", derived from the stored predicates (Q24)


LEFT = Side(0, 1547519201, "cand-d87f2abedc6d7235c8f5", "execution 0", "failed")
RIGHT = Side(
    SELECTED_INDEX, 2028604391, "cand-3274b2333fdc3b571bf0", "execution 3 (selected)", "passed"
)
SIDES: Final = (LEFT, RIGHT)
# the five predicates execution 0 fails (user decision U7); the caption takes them from the record
# and this list is only what the record is checked against
LEFT_FAILED_PREDICATES: Final = (
    "derived_outcome_available",
    "final_pose",
    "no_unintended_contact",
    "stable_after_release",
    "task_expected_outcome",
)
RIGHT_OUTCOME_CODE: Final = "PLACED"
CAPABILITY_TITLE: Final = "Humanoid shelf-to-table placement"  # demo-report item 4's title
# px; the left caption (a verdict line and five wrapped predicate ids) needs more lines than the 30 px
# default leaves room for under the tiles: at 22 px its box starts below the tiles (y 540)
CAPTION_PX: Final = 22
SOURCE_LINE: Final = f"source: Stage 3.1 formal run (c{CAPABILITY:02d}/{TASK_KIND}/{CELL_SEED})"
# Every line burned on screen, in order, exactly as the user approved it (Q24, decision U20). The
# lines are composed from the record and checked values; ``plan_text`` refuses (burn guard,
# ``cc.require_approved_lines``) when what was composed is not this text.
APPROVED_LINES: Final = (
    "Passed after evolution: Capability 4 - Humanoid shelf-to-table placement (c04/C/11)",
    "Executions 0 to 2 failed the verifier. With telemetry-fed evolution between executions,"
    " execution 3 was the first to pass and was selected.",
    "Shown: execution 0 and execution 3, same cell, seed 11.",
    "execution 0",
    "execution 3 (selected)",
    "verify_v3: failed | failed predicates:",
    "derived_outcome_available, final_pose, no_unintended_contact, stable_after_release,"
    " task_expected_outcome",
    "verify_v3: passed | outcome_code: PLACED",
    "source: Stage 3.1 formal run (c04/C/11)",
)


class RecordingRefused(ValueError):
    """A recording, record or source that must not be used for the clip, with what is wrong."""


@dataclass(frozen=True)
class Recording:
    side: Side
    directory: Path  # the accepted launch's directory (replay.json, evidence/, frames/)
    replay: Mapping[str, Any]
    job: Mapping[str, Any]
    episode: cc.Episode
    cell_dir: Path | None = None  # R42: the cell directory (launches.json + launch-<k>/)
    launches: Mapping[str, Any] | None = None  # its launches.json


# =============================================================================================
# the record
# =============================================================================================


def stored_verification(record: Mapping[str, Any], index: int) -> Mapping[str, Any]:
    return record["executions"][index]["verification"]


def false_predicates(verification: Mapping[str, Any]) -> list[str]:
    """The predicate ids that are false, in the record's order. Every value must be a boolean and
    there must be at least one predicate (ValueError otherwise): a verdict is only derived from a
    complete predicate map."""
    predicates = verification.get("predicates")
    if not isinstance(predicates, Mapping) or not predicates:
        raise ValueError(f"no predicates: {predicates!r}")
    if not all(isinstance(v, bool) for v in predicates.values()):
        raise ValueError("a predicate that is not true or false")
    return [name for name, value in predicates.items() if value is False]


def derived_verdict(verification: Mapping[str, Any]) -> str:
    """``failed`` if any stored predicate is false, else ``passed`` (a stored verification has no
    ``passed`` or ``status`` key: Q24)."""
    return "failed" if false_predicates(verification) else "passed"


def check_record(record: Mapping[str, Any]) -> list[str]:
    """What is wrong with a record as the source of this clip (empty: nothing): it must be the
    cell s31-c4 / C / seed 11 of capability 4, status passed, whose selection is execution 3
    (the candidate and seed of ``RIGHT``), whose executions 0 to 2 are hazard executions that each
    have a false predicate, with execution 0 as ``LEFT`` and failing exactly
    ``LEFT_FAILED_PREDICATES``, and whose execution 3 has no false predicate and ``PLACED``."""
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
    need(
        record.get("outcome_code") == RIGHT_OUTCOME_CODE,
        f"outcome_code {record.get('outcome_code')!r}",
    )
    selection = record.get("selection") or {}
    need(
        selection.get("execution_index") == SELECTED_INDEX,
        f"selected execution {selection.get('execution_index')!r}, not {SELECTED_INDEX}",
    )
    need(selection.get("passed") is True, "the selected candidate did not pass")
    need(
        selection.get("candidate_id") == RIGHT.candidate_id,
        f"selected candidate {selection.get('candidate_id')!r}",
    )
    executions = record.get("executions") or []
    if len(executions) <= SELECTED_INDEX:
        problems.append(f"only {len(executions)} executions")
        return problems
    for index in (*FAILED_INDICES, SELECTED_INDEX):
        execution = executions[index]
        need(
            execution.get("purpose") == "hazard",
            f"execution {index} purpose {execution.get('purpose')!r}",
        )
        try:
            false = false_predicates(execution.get("verification") or {})
        except ValueError as exc:
            problems.append(f"execution {index}: {exc}")
            continue
        if index in FAILED_INDICES:
            need(bool(false), f"execution {index} has no false predicate (it should have failed)")
        else:
            need(not false, f"execution {index} has false predicates {false}")
    for side in SIDES:
        execution = executions[side.index]
        need(
            execution.get("seed") == side.job_seed,
            f"execution {side.index} seed {execution.get('seed')!r}, not {side.job_seed}",
        )
        need(
            execution.get("candidate_id") == side.candidate_id,
            f"execution {side.index} candidate {execution.get('candidate_id')!r}",
        )
    try:
        left_false = false_predicates(executions[LEFT.index].get("verification") or {})
        need(
            left_false == list(LEFT_FAILED_PREDICATES),
            f"execution 0 fails {left_false}, not {list(LEFT_FAILED_PREDICATES)}",
        )
    except ValueError:
        pass  # already reported above
    right = executions[RIGHT.index].get("verification") or {}
    need(
        right.get("outcome_code") == RIGHT_OUTCOME_CODE,
        f"execution 3 outcome_code {right.get('outcome_code')!r}",
    )
    return problems


# =============================================================================================
# the recordings
# =============================================================================================


def check_replay(
    replay: Mapping[str, Any],
    side: Side,
    record: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]],
    *,
    wanted_size: tuple[int, int] = cc.CAPTURE_SIZE,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> list[str]:
    """What is wrong with a recording's ``replay.json`` for use in the clip (empty: nothing):
    ``cc.check_replay_run`` (a clean, matching run in the worktree at ``worktree_commit``, by
    default the archived rc3; a capture smaller than ``wanted_size`` only after exactly one
    timed-out earlier attempt, R25), ``cc.check_redress`` (the replay ran with the ``redress`` an
    apply record expects, or with none when none is expected: the archived build) and, for this
    side, the execution, job seed, record and verdicts: the stored and the replayed verdict must
    both carry the record's predicates, outcome code, no control outcome, and be failed (left) or
    passed (right)."""
    problems: list[str] = []

    def need(ok: bool, text: str) -> None:
        if not ok:
            problems.append(text)

    stored = stored_verification(record, side.index)
    need(
        replay.get("execution_index") == side.index,
        f"execution_index {replay.get('execution_index')!r}, not {side.index}",
    )
    need(
        replay.get("execution_purpose") == "hazard", f"purpose {replay.get('execution_purpose')!r}"
    )
    need(
        replay.get("seed") == side.job_seed,
        f"seed {replay.get('seed')!r}, not {side.job_seed} (each side has its own job seed)",
    )
    need(dig(replay, "record", "run_id") == RUN_ID, f"run {dig(replay, 'record', 'run_id')!r}")
    need(dig(replay, "record", "task_id") == TASK_ID, "the replay is of another task")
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
        need(
            verdict.get("predicates") == stored.get("predicates"),
            f"{name}.predicates differ from the record's",
        )
        for key in ("outcome_code", "control_outcome_code"):
            need(
                verdict.get(key) == stored.get(key),
                f"{name}.{key} {verdict.get(key)!r}, the record's {stored.get(key)!r}",
            )
        need(
            verdict.get("passed") is (side.verdict == "passed"),
            f"{name}.passed {verdict.get('passed')!r}, the side is {side.verdict}",
        )
        need(verdict.get("error_present") is False, f"{name} carries an error")
    problems += cc.check_replay_run(
        replay,
        worktree_commit=RC3_COMMIT if worktree_commit is None else worktree_commit,
        attempts=attempts,
        wanted_size=wanted_size,
        out_size=OUT_SIZE,
    )
    problems += cc.check_redress(replay, redress)
    return problems


def load_recording(
    side: Side,
    directory: Path,
    record: Mapping[str, Any],
    *,
    wanted_size: tuple[int, int] | None,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
    attempts: Sequence[Mapping[str, Any]] | None = None,
) -> Recording:
    """Read and verify one recording (``check_replay``, its frames, its job). The cell has one
    hazard episode and no control scene. ``attempts`` are the earlier launches (R42,
    ``cc.recording_attempts``); by default the ``<name>.attempt*`` directories beside ``directory``."""
    directory = Path(directory)
    wanted = cc.CAPTURE_SIZE if wanted_size is None else wanted_size
    try:
        replay = json.loads((directory / "replay.json").read_text(encoding="utf-8"))
        job = json.loads((directory / "evidence" / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordingRefused(f"{side.label}: cannot read {directory}: {exc}") from exc
    if not isinstance(replay, dict) or not isinstance(job, dict):
        raise RecordingRefused(f"{side.label}: replay.json and job.json must be JSON objects")
    problems = check_replay(
        replay,
        side,
        record,
        cc.earlier_attempts(directory) if attempts is None else attempts,
        wanted_size=wanted,
        worktree_commit=worktree_commit,
        redress=redress,
    )
    if job.get("task_id") != TASK_ID or job.get("seed") != side.job_seed:
        problems.append(f"the job is task {job.get('task_id')!r} at seed {job.get('seed')!r}")
    if job.get("control_scene") is not None or job.get("forced_entry_scene") is not None:
        problems.append("the job has a control or forced-entry scene (capability 4 has none)")
    if problems:
        raise RecordingRefused(f"{side.label}: {directory / 'replay.json'}: " + "; ".join(problems))
    size = tuple(replay["frames_capture"]["size"])
    try:
        listed = frames.parse_sha256sum((directory / "frames.sha256").read_text(encoding="utf-8"))
        folder = directory / "frames" / HAZARD
        meta = json.loads((folder / "frames.json").read_text(encoding="utf-8"))
        count = meta.get("count")
        if (
            not isinstance(count, int)
            or isinstance(count, bool)
            or not 1 <= count <= MAX_EPISODE_FRAMES
        ):
            raise ValueError(f"frames.json count {count!r}")
        episode, keys = cc.load_episode(
            HAZARD,
            folder,
            listed,
            count=count,
            size=size,
            capability=CAPABILITY,  # type: ignore[arg-type]
        )
        cc.check_listed_exactly(listed, keys)
    except (OSError, ValueError) as exc:
        raise RecordingRefused(
            f"{side.label}: the frames of {directory} do not check out: {exc}"
        ) from exc
    return Recording(side, directory, replay, job, episode)


def load_cell(
    side: Side,
    cell_dir: Path,
    record: Mapping[str, Any],
    *,
    wanted_size: tuple[int, int] | None,
    worktree_commit: str | None = None,
    redress: Mapping[str, Any] | None = None,
) -> Recording:
    """One side's R42 cell, as ``make_physics_montage.load_recording`` reads a capability's:
    ``launches.json`` (at most five launches, the accepted one the first match, every row equal to
    its ``launch-<k>/replay.json``: ``cc.read_launches``), then the accepted launch verified by
    ``load_recording`` with the launches before it as the earlier attempts. ``cell_dir`` may be a
    link to another clip's cell of the same execution (R-V55: one recording per execution)."""
    cell_dir = Path(cell_dir)
    try:
        launches, launch_dir = cc.read_launches(cell_dir)
    except ValueError as exc:
        raise RecordingRefused(f"{side.label}: {exc}") from exc
    rec = load_recording(
        side,
        launch_dir,
        record,
        wanted_size=wanted_size,
        worktree_commit=worktree_commit,
        redress=redress,
        attempts=cc.recording_attempts(launch_dir, cell_dir, launches),
    )
    return dataclasses.replace(rec, cell_dir=cell_dir, launches=launches)


def check_pair(recordings: Sequence[Recording]) -> list[str]:
    """What the two recordings must share: the same capture size, and the same cell."""
    left, right = recordings
    problems = []
    if left.episode.size != right.episode.size:
        problems.append(f"capture sizes differ: {left.episode.size} and {right.episode.size}")
    if left.job.get("task_id") != right.job.get("task_id"):
        problems.append("the two jobs are of different tasks")
    return problems


# =============================================================================================
# the rc3 worktree and the demo report (the capability title)
# =============================================================================================


def rc3_worktree_info(worktree: Path, recordings: Sequence[Recording]) -> dict[str, Any]:
    """The old repository's archived rc3 worktree (the capability title; the replays ran in it,
    or, redressed, in the worktree their redress names, ``replay_commits``): remote, commit (which
    must be ``RC3_COMMIT``, the tag ``stage31-rc3``), detached or not, clean or not."""
    identity = cc.git_identity(Path(worktree))
    if identity["commit"] != RC3_COMMIT:
        raise RecordingRefused(f"{worktree} is at {identity['commit']}, not {RC3_COMMIT}")
    if identity["dirty"]:
        raise RecordingRefused(f"{worktree} has uncommitted changes")
    try:
        tag_commit = replay_common.run_git(
            worktree, "rev-parse", "--verify", f"refs/tags/{RC3_TAG}^{{commit}}"
        )
    except replay_common.GitError:
        tag_commit = None
    if tag_commit != RC3_COMMIT:
        raise RecordingRefused(f"tag {RC3_TAG} is at {tag_commit}, not {RC3_COMMIT}")
    return {
        "repo": identity["remote_url"],
        "path": identity["repo"],
        "branch": None if identity["branch"] == "HEAD" else identity["branch"],
        "detached": identity["branch"] == "HEAD",
        "commit": identity["commit"],
        "describe": identity["describe"],
        "dirty": identity["dirty"],
        "tag": {"name": RC3_TAG, "peels_to": tag_commit},
        "replay_commits": {r.side.label: dig(r.replay, "worktree", "commit") for r in recordings},
    }


def capability_title(worktree: Path) -> tuple[str, dict[str, Any]]:
    """The capability's name from the demo report (item for capability 4) in the rc3 worktree, and
    the file: the card's title is the report's, which must equal ``CAPABILITY_TITLE``."""
    path = Path(worktree) / DEMO_REPORT
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        items = [i for i in report["items"] if i.get("capability") == CAPABILITY]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RecordingRefused(f"cannot read the capability title from {path}: {exc}") from exc
    if len(items) != 1 or items[0].get("title") != CAPABILITY_TITLE:
        raise RecordingRefused(
            f"{path}: capability {CAPABILITY}'s title is {[i.get('title') for i in items]},"
            f" not {CAPABILITY_TITLE!r}"
        )
    return items[0]["title"], cc.file_record(path)


# =============================================================================================
# what is burned on screen (Q24)
# =============================================================================================


def card_paragraphs(title: str, record: Mapping[str, Any]) -> list[str]:
    """The three verbatim paragraphs of the opening card (Q24), the numbers from the record (the
    checks of ``check_record`` make ``0 to 2`` and ``3`` true)."""
    first, last = FAILED_INDICES[0], FAILED_INDICES[-1]
    selected = record["selection"]["execution_index"]
    cell = f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}"
    return [
        f"Passed after evolution: Capability {record['capability']} - {title} ({cell})",
        f"Executions {first} to {last} failed the verifier. With telemetry-fed evolution between"
        f" executions, execution {selected} was the first to pass and was selected.",
        f"Shown: execution {first} and execution {selected}, same cell, seed {record['seed']}.",
    ]


def card_lines(paragraphs: Sequence[str]) -> list[str]:
    """The card's lines (``cc.spaced_card_lines``: each paragraph wrapped at spaces, a blank line
    between paragraphs)."""
    return cc.spaced_card_lines(paragraphs)


def left_caption(record: Mapping[str, Any]) -> list[str]:
    """Under the left tile: the derived verdict and the false predicates, from the record."""
    verification = stored_verification(record, LEFT.index)
    return [
        f"verify_v3: {derived_verdict(verification)} | failed predicates:",
        ", ".join(false_predicates(verification)),
    ]


def right_caption(record: Mapping[str, Any]) -> list[str]:
    verification = stored_verification(record, RIGHT.index)
    return [
        f"verify_v3: {derived_verdict(verification)} | outcome_code: {verification['outcome_code']}"
    ]


def plan_text(title: str, record: Mapping[str, Any]) -> dict[str, Any]:
    """Every line to burn, composed from the record; ``cc.UnapprovedText`` unless they are exactly
    ``APPROVED_LINES`` (U20), so nothing else can reach the screen."""
    paragraphs = card_paragraphs(title, record)
    joined = "\n".join(paragraphs)
    columns = [left_caption(record), right_caption(record)]
    labels = [LEFT.label, RIGHT.label]
    cc.require_approved_lines(
        [*paragraphs, *labels, *columns[0], *columns[1], SOURCE_LINE], APPROVED_LINES, DECISION
    )
    return {
        "card_paragraphs": paragraphs,
        "card_lines": card_lines(paragraphs),
        "card_seconds": cc.verbatim_card_seconds(joined),
        "card_frames": cc.verbatim_card_frames(joined),
        "labels": labels,
        "columns": columns,
        "footer": SOURCE_LINE,
        "burned_lines": [*paragraphs, *labels, *columns[0], *columns[1], SOURCE_LINE],
    }


# =============================================================================================
# provenance of one recording
# =============================================================================================


def recording_provenance(rec: Recording, record: Mapping[str, Any]) -> dict[str, Any]:
    side = rec.side
    stored = stored_verification(record, side.index)
    execution = record["executions"][side.index]
    return {
        "label": side.label,
        "execution_index": side.index,
        "execution_purpose": execution["purpose"],
        "candidate_id": side.candidate_id,
        "job_seed": side.job_seed,
        "cell_seed": record["seed"],
        "directory": str(rec.directory),
        "stored_evidence_dir": execution.get("evidence_dir"),
        "stored_verdict": {
            "derived": derived_verdict(stored),
            "derivation": "any false predicate: failed; none: passed (the stored verification has"
            " no passed or status key; Q24)",
            "false_predicates": false_predicates(stored),
            "outcome_code": stored.get("outcome_code"),
            "predicates": stored["predicates"],
        },
        **cc.replay_blocks(rec.replay, rec.directory, cell_dir=rec.cell_dir, launches=rec.launches),
        "redress": rec.replay.get("redress"),
        "launches": launches_block(rec),
        "episode": {
            **cc.episode_block(
                rec.episode,
                sums=rec.directory / "frames.sha256",
                capture=rec.replay["frames_capture"],
                out_size=OUT_SIZE,
            ),
            **unity_window(rec.episode.directory, 0).provenance,  # the whole episode from frame 0 (V11d)
        },
    }


def launches_block(rec: Recording) -> dict[str, Any] | None:
    """R42 (every launch's verdict, the accepted one) and R-V55 (where the cell really is) of a
    recording read with ``load_cell``; None for one read without launches."""
    if rec.cell_dir is None or rec.launches is None:
        return None
    return cc.launches_block(rec.cell_dir, rec.launches, rec.directory)


# =============================================================================================
# rendering
# =============================================================================================


def grid_frames(count: int, stills: int = 6) -> list[int]:
    """The contact sheet's frames of an episode: evenly spaced from frame 1 (frame 0 is Unity's
    unrendered first frame; the clip shows frame 1 in its place) to the last."""
    return cc.evenly_spaced_frames(count, stills, first=1)


def render(
    recordings: Sequence[Recording],
    record: Mapping[str, Any],
    record_info: Mapping[str, Any],
    title: str,
    title_source: Mapping[str, Any],
    *,
    worktree_info: Mapping[str, Any],
    out_root: Path,
    threads: int | None,
    tool: Mapping[str, Any],
    manifest_entry: Mapping[str, Any],
) -> dict[str, Any]:
    """Make the clip: the card, both episodes side by side with the captions and the footer, the
    stills, the contact sheet and the provenance."""
    out_root = Path(out_root)
    preflight.check_output_path(out_root)
    text = plan_text(title, record)
    work, sheet_dir = cc.work_dir(out_root, CLIP_ID), out_root / CLIP_ID
    final = out_root / f"{CLIP_ID}.mp4"
    counts = [len(r.episode.entries) for r in recordings]
    episode_frames = max(counts)

    # drawn first: text that does not fit stops the build before any encode
    caption = cc.render_columns_caption(
        text["columns"], work / "caption.png", footer=text["footer"], px=CAPTION_PX
    )
    card = title_card(text["card_lines"], work / "card.mp4", text["card_seconds"], threads=threads)
    cc.clip_facts(card, text["card_frames"])  # the card has the frames its length rule says
    sides = [
        cc.encode_episode(
            r.episode.directory,
            work / f"execution-{r.side.index}.mp4",
            n,
            threads=threads,
            unity_capture=unity_window(r.episode.directory, 0).unity_capture,
        )
        for r, n in zip(recordings, counts, strict=True)
    ]
    both = side_by_side(
        sides[0], sides[1], work / "side-by-side.mp4", text["labels"], threads=threads
    )
    episode_clip = burn_overlay(both, caption, work / "episode.mp4", threads=threads)
    concat([card, episode_clip], final, threads=threads)
    total = text["card_frames"] + episode_frames

    episode_at = text["card_frames"]
    picks: list[tuple[int, str]] = [(text["card_frames"] // 2, "opening card")]
    picks += [
        (episode_at + n, f"episode frame {n} (clip frame {episode_at + n})")
        for n in grid_frames(episode_frames)
    ]
    stills = [
        extract_frame(final, index, sheet_dir / f"still-f{index:05d}.png") for index, _ in picks
    ]
    sheet = contact_sheet(stills, [label for _, label in picks], sheet_dir / "contact-sheet.png")

    segments = [
        {"part": "opening card", "clip": cc.clip_facts(card, text["card_frames"])},
        {
            "part": "execution 0 and execution 3 side by side",
            "layout": "side_by_side",
            "clip": cc.clip_facts(episode_clip, episode_frames),
            "left_clip": cc.clip_facts(sides[0], counts[0]),
            "right_clip": cc.clip_facts(sides[1], counts[1]),
            "side_by_side": cc.clip_facts(both, episode_frames),
            "length_ruling": (
                "both episodes have the same number of frames: nothing is held"
                if counts[0] == counts[1]
                else "the episodes differ in length: the shorter side holds its last frame"
                " (compose.side_by_side, tpad clone) until the longer ends"
            ),
        },
    ]
    document = cc.provenance_document(
        clip_id=CLIP_ID,
        tier=2,
        rq="RQ2",
        tool=tool,
        output=cc.output_block(
            final, total, contact_sheet=str(sheet), stills=[str(p) for p in stills]
        ),
        on_screen_text={
            "decision": "U20 (the user approved Q24 unchanged): exactly these lines, nothing else",
            "card_paragraphs": text["card_paragraphs"],
            "card_lines": text["card_lines"],
            "card_seconds": text["card_seconds"],
            "card_frames": text["card_frames"],
            "card_length_rule": "U16: the longer of 4 s and one second per 20 characters of the"
            " card's text (its three paragraphs joined by newlines)",
            "labels": text["labels"],
            "columns": text["columns"],
            "footer": text["footer"],
            "fields": {
                "card numbers": "the record: capability, task_kind, seed, selection.execution_index",
                "capability title": "the demo report's item for capability 4 (rc3 worktree)",
                "failed / passed": "derived from the stored predicates (any false: failed)",
                "failed predicates": "the false predicates of executions[0].verification",
                "outcome_code": "executions[3].verification.outcome_code",
            },
            "burned_lines": text["burned_lines"],
            "burn_guard": "clip_common.require_approved_lines: the burned lines equal"
            " APPROVED_LINES (the U20 text typed in make_physics_fix.py) or nothing is rendered",
        },
        window_rule={
            "window": None,
            "frames_per_episode": counts,
            "speed": 1.0,
            "text": "the whole hazard episode of each execution: frame n is at episode t ="
            " first_frame_t_s + n / 25 s, 1:1 with output frames, real time; no window was cut",
        },
        sources={
            "record": {
                **dict(record_info),
                "run_id": record["run_id"],
                "task_id": record["task_id"],
                "task_kind": record["task_kind"],
                "capability": record["capability"],
                "cell_seed": record["seed"],
                "status": record["status"],
                "outcome_code": record["outcome_code"],
                "selection": record["selection"],
                "executions_failed_before_the_selected": {
                    str(i): false_predicates(stored_verification(record, i)) for i in FAILED_INDICES
                },
            },
            "capability_title": {"title": title, **dict(title_source)},
            "rc3_worktree": dict(worktree_info),
            "recordings": {r.side.label: recording_provenance(r, record) for r in recordings},
            "same_seed_note": "on screen 'same cell, seed 11' means the cell seed 11; each side was"
            " replayed with its own job seed (R6, U7)",
            "manifest_entry": dict(manifest_entry),
        },
        segments=segments,
    )
    document["decision"] = {"id": DECISION, "note": DECISION_NOTE}
    document["clip_frames"] = {
        "card_start": 0,
        "episode_start": episode_at,
        "episode_frames": episode_frames,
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


def recording_dir(raw: Path, side: Side) -> Path:
    """A side's R42 cell directory (``launches.json`` + ``launch-<k>/``) below the raw root."""
    return raw / f"c{CAPABILITY}-{RUN_ID}-exec{side.index}"


def load_all(
    args: argparse.Namespace, root: Path
) -> tuple[list[Recording], Mapping[str, Any], dict[str, Any]]:
    """The record (checked) and both sides' accepted recordings (``load_cell``), made in the
    archived rc3 worktree or, with ``--redress-record``, in the redressed rc3 worktree that apply
    record describes (every replay at its HEAD, with its redress: ``cc.check_redress``)."""
    raw = Path(args.raw_root) if args.raw_root else Path(preflight.VIDEO_ROOT) / "raw" / CLIP_ID
    try:
        expected, head = cc.redress_expectation(args.redress_record, "rc3")
    except ValueError as exc:
        raise RecordingRefused(str(exc)) from exc
    record, info = cc.read_git_json(root, args.record_ref, RECORD_PATH)
    problems = check_record(record)
    if problems:
        raise RecordingRefused(f"record {RUN_ID}: " + "; ".join(problems))
    recordings = []
    for side in SIDES:
        directory = recording_dir(raw, side)
        recordings.append(
            load_cell(
                side, directory, record, wanted_size=None, worktree_commit=head, redress=expected
            )
        )
    problems = check_pair(recordings)
    if problems:
        raise RecordingRefused("; ".join(problems))
    return recordings, record, info


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="video.make_physics_fix", description=(__doc__ or "").split("\n")[0]
    )
    parser.add_argument(
        "--raw-root",
        default=None,
        help="the recordings' folder: c4-<run>-exec<k>/launches.json + launch-<k>/ (R42; default"
        " VIDEO_ROOT/raw/physics_fix)",
    )
    parser.add_argument(
        "--redress-record",
        default=None,
        help="the rc3 apply record (video.redress) the recordings were made with; none: the"
        " archived rc3",
    )
    parser.add_argument(
        "--worktree",
        default=str(RC3_WORKTREE),
        help="the archived rc3 worktree (the capability title)",
    )
    parser.add_argument("--record-ref", default=RECORD_REF, help="git ref the record is read from")
    parser.add_argument("--out-root", default=None, help="default VIDEO_ROOT/clips")
    parser.add_argument("--threads", type=int, default=None, help="cap ffmpeg's threads")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="check the record and the recordings, print the burned lines, write nothing",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, root: Path | None = None) -> int:
    """``root`` is this tool's clone (the record is read from it with ``git show``); by default
    the clone this file is in."""
    args = parse_args(argv)
    root = Path(__file__).resolve().parents[1] if root is None else Path(root)
    recordings, record, record_info = load_all(args, root)
    info = rc3_worktree_info(Path(args.worktree), recordings)
    title, title_source = capability_title(Path(args.worktree))
    text = plan_text(title, record)
    if args.plan_only:
        print(
            json.dumps(
                {
                    "burned_lines": text["burned_lines"],
                    "card": [text["card_seconds"], text["card_frames"]],
                    "card_lines": text["card_lines"],
                    "episode_frames": [len(r.episode.entries) for r in recordings],
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0
    out_root = Path(args.out_root) if args.out_root else Path(preflight.VIDEO_ROOT) / "clips"
    result = render(
        recordings,
        record,
        record_info,
        title,
        title_source,
        worktree_info=info,
        out_root=out_root,
        threads=args.threads,
        tool=cc.tool_info(root, sys.argv, "video/make_physics_fix.py"),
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
