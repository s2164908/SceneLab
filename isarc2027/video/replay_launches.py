"""Replay one execution with up to N launches (PM ruling R42), one ``replay_v3`` run per launch.

    python -m video.replay_launches --cell-out <VIDEO_ROOT>/raw/<clip>/<cell> [--max-launches 5] \\
        -- uv run --project <rc3 worktree> --frozen python video/replay_v3.py --record ... --no-frames

A single launch of a build does not reproduce its verdict reliably, so an execution gets at most
``--max-launches`` launches (default 5). The first launch whose verdict equals the stored one
(``replay_v3`` exit 0, ``match`` true) is accepted and no more are started. Every launch keeps its own
``<cell-out>/launch-<k>/replay.json``; ``<cell-out>/launches.json`` lists each launch's exit, verdict,
differing predicates, telemetry comparison and ``started_at`` / ``ended_at`` (ISO 8601, local time
with offset, taken as the launch starts and ends; rows of older cells have neither), the accepted
launch (or null) and ``launches_used``. Telemetry byte-identity is recorded, not an acceptance
condition. ``--max-launches`` is 1..5 (R42).

Capture rate (V3a): ``--frames-fps {5,10,25,50}`` is passed through to ``replay_v3`` (a ``--frames-fps``
already in the command is read the same way; two that differ are refused; neither means 25 and the
command is not touched). A launch whose replay.json records another capture rate than the cell's is
not accepted: the cell stops with exit 4 and the row says why. ``--resume`` keeps the rate of the
launches it continues. Not with ``--no-frames`` (replay_v3 would refuse every launch and the cell
would wait for the worker for hours).

Every launch writes to a fresh ``launch-<k>/`` directory, and acceptance reads that launch's own exit
code and the replay.json it just wrote (a refusal that still wrote one is an error, not a launch). A
cell directory that already holds launches is refused, unless ``--resume`` continues their numbering
(its launches.json must list exactly its launch directories, none accepted, and the total stays
within ``--max-launches``). launches.json is written after every launch and only ever grows: a write
that would change or drop a recorded row is refused.

A refusal before any launch (exit 2: a reserved calendar window or a running Stage 3.1 unit, with no
replay.json) is not a launch: the same launch number is tried again after ``--wait-s`` seconds
(default 600), up to ``--max-waits`` times. Exit code of this module: 0 accepted, 3 all launches
mismatched (stop: the controller decides), 4 the launches ended without an accepted verdict for
another reason, 2 refused for ``--max-waits`` waits in a row.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from video.frames import FRAME_FPS, FRAME_FPS_CHOICES, check_frame_fps, frame_fps
from video.replay_common import EXIT_INCOMPLETE, EXIT_MATCH, EXIT_MISMATCH, EXIT_REFUSED, write_json

SCHEMA: Final = "isarc27-video-launches/v1"
MAX_LAUNCHES: Final = 5  # R42: up to five launches per execution
DEFAULT_MAX_LAUNCHES: Final = MAX_LAUNCHES
DEFAULT_WAIT_S: Final = 600.0
DEFAULT_MAX_WAITS: Final = 72  # 12 hours at 600 s
EXIT_CODES_HELP: Final = """Exit codes:
  0  accepted: a launch's verdict equalled the stored one (the first such launch is used)
  3  every launch mismatched (stop: the controller decides)
  4  the launches ended without an accepted verdict for another reason: an incomplete launch
     (replay_v3 exit 4), a refusal that still wrote a replay.json, or a launch whose capture
     rate is not the cell's --frames-fps
  2  refused: --max-waits waits in a row for the worker, or the cell/arguments (a cell that
     already holds launches without --resume, a rate that conflicts with the command's)"""


class LaunchesRefused(ValueError):
    """A cell directory that already holds launches (without ``--resume``), or a launches.json
    that would lose a row."""


def launch_dir(cell_out: Path, k: int) -> Path:
    return Path(cell_out) / f"launch-{k}"


def now() -> datetime:
    """The local time with its offset (a launch's ``started_at`` / ``ended_at``)."""
    return datetime.now().astimezone()


def command_frames_fps(command: Sequence[str]) -> int | None:
    """The ``--frames-fps`` a replay_v3 command carries (``--frames-fps N`` or ``--frames-fps=N``), None
    when it has none. LaunchesRefused for a rate that is not 5/10/25/50, a missing value, or two flags."""
    found: list[str] = []
    for i, arg in enumerate(command):
        if arg == "--frames-fps":
            if i + 1 >= len(command):
                raise LaunchesRefused("--frames-fps in the command has no value")
            found.append(command[i + 1])
        elif arg.startswith("--frames-fps="):
            found.append(arg.partition("=")[2])
    if len(found) > 1:
        raise LaunchesRefused(f"--frames-fps is given {len(found)} times in the command: {found}")
    if not found:
        return None
    try:
        return check_frame_fps(int(found[0]))
    except ValueError:
        raise LaunchesRefused(
            f"--frames-fps {found[0]!r} in the command is not one of {list(FRAME_FPS_CHOICES)}"
        ) from None


def cell_frames_fps(command: Sequence[str], frames_fps: int | None) -> tuple[list[str], int]:
    """``(command, rate)`` of a cell: ``frames_fps`` (the ``--frames-fps`` of this module) appended to the
    replay_v3 command unless it already carries the same; the rate is the cell's (25 when neither
    says). LaunchesRefused when the two differ, or for a rate with ``--no-frames``."""
    command = list(command)
    in_command = command_frames_fps(command)
    if frames_fps is not None:
        check_frame_fps(frames_fps)
    if in_command is not None and frames_fps is not None and in_command != frames_fps:
        raise LaunchesRefused(
            f"--frames-fps {frames_fps} and the command's --frames-fps {in_command} disagree"
        )
    if "--no-frames" in command and (in_command is not None or frames_fps is not None):
        raise LaunchesRefused(
            "--frames-fps is for a capturing replay: replay_v3 refuses it with --no-frames"
        )
    if in_command is None and frames_fps is not None:
        command += ["--frames-fps", str(frames_fps)]
    return command, in_command or frames_fps or FRAME_FPS


def capture_rate_problem(replay: dict[str, Any] | None, frames_fps: int) -> str | None:
    """Why a replay.json is not a capture at the cell's rate, or None. A replay that states no capture
    rate (``--no-frames`` records ``fps: null``; older replays predate nothing: they all say 25) has no
    rate to contradict."""
    recorded = ((replay or {}).get("frames_capture") or {}).get("fps")
    if recorded is None or recorded == frames_fps:
        return None
    return f"replay.json records a capture at {recorded} fps, the cell's rate is {frames_fps}"


def accepted(rc: int, replay: dict[str, Any] | None, frames_fps: int = FRAME_FPS) -> bool:
    """A launch is accepted when THIS launch's replay_v3 exited 0 and the replay.json it wrote in
    its own fresh directory says exit 0 and matching verdicts, captured at the cell's rate
    (``frames_fps``, 25 unless the cell was made with ``--frames-fps``)."""
    return (
        rc == EXIT_MATCH
        and replay is not None
        and replay.get("exit_code") == EXIT_MATCH
        and replay.get("match") is True
        and capture_rate_problem(replay, frames_fps) is None
    )


def launch_summary(
    k: int,
    rc: int,
    replay: dict[str, Any] | None,
    wall_s: float,
    *,
    started_at: str | None = None,
    ended_at: str | None = None,
) -> dict[str, Any]:
    """One launch's row: exit, verdicts, differing predicates, telemetry and timing. ``started_at``
    and ``ended_at`` (ISO 8601 with offset) are added when given; a row without them is an older
    cell's and every reader accepts it."""
    replay = replay or {}
    stored, replayed = replay.get("stored_verdict"), replay.get("replayed_verdict")

    def view(v: dict[str, Any] | None) -> dict[str, Any] | None:
        return None if v is None else {"passed": v.get("passed"), "outcome_code": v.get("outcome_code"),
                                       "control_outcome_code": v.get("control_outcome_code")}

    telemetry = replay.get("telemetry") or {}
    return {
        "launch": k,
        "exit": rc,
        "match": replay.get("match"),
        "replay_exit_code": replay.get("exit_code"),
        "stored_verdict": view(stored),
        "replayed_verdict": view(replayed),
        "predicates_differing": replay.get("predicates_differing"),
        "telemetry_identical": telemetry.get("identical_without_frame_ms"),
        "telemetry_sha256": {
            name: [(f.get("stored") or {}).get("sha256"), (f.get("replayed") or {}).get("sha256")]
            for name, f in (telemetry.get("files") or {}).items()
        },
        "metrics_differing": None
        if replay.get("metrics_differing") is None
        else len(replay["metrics_differing"]),
        "suite_seconds": (replay.get("suite") or {}).get("seconds"),
        "wall_s": round(wall_s, 1),
        "replay_json": str(replay.get("_path")) if replay.get("_path") else None,
        **({} if started_at is None else {"started_at": started_at}),
        **({} if ended_at is None else {"ended_at": ended_at}),
    }


def write_summary(cell_out: Path, summary: dict[str, Any]) -> None:
    """Write launches.json; the rows already on disk must be a prefix of the new ones (rows are
    only ever appended, never rewritten or dropped)."""
    path = Path(cell_out) / "launches.json"
    if path.is_file():
        old = json.loads(path.read_text(encoding="utf-8")).get("launches") or []
        if summary["launches"][: len(old)] != old:
            raise LaunchesRefused(f"{path}: writing would change or drop recorded launches")
    write_json(path, summary)


def existing_launches(cell_out: Path) -> tuple[dict[str, Any] | None, list[int]]:
    """The cell's launches.json (None if absent) and the numbers of its launch-<k> directories."""
    cell_out = Path(cell_out)
    path = cell_out / "launches.json"
    summary = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    numbers = sorted(
        int(p.name.split("-", 1)[1])
        for p in cell_out.glob("launch-*")
        if p.name.split("-", 1)[1].isdigit()
    )
    return summary, numbers


def run_cell(
    command: Sequence[str],
    cell_out: Path,
    *,
    max_launches: int = DEFAULT_MAX_LAUNCHES,
    resume: bool = False,
    wait_s: float = DEFAULT_WAIT_S,
    max_waits: int = DEFAULT_MAX_WAITS,
    run: Callable[..., Any] = subprocess.run,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    frames_fps: int | None = None,
    wall_clock: Callable[[], datetime] = now,
) -> tuple[int, dict[str, Any]]:
    """Run ``command`` (replay_v3 without ``--out``) in fresh ``launch-<k>`` directories, up to
    ``max_launches`` (at most ``MAX_LAUNCHES``) in all; returns (exit, summary).

    A cell that already holds launches is refused (``LaunchesRefused``) unless ``resume``: then its
    launches.json must list exactly its launch directories, none accepted, and the numbering goes
    on. launches.json is written after every launch, rows only appended. ``frames_fps`` is passed to
    replay_v3 as ``--frames-fps`` and is the rate acceptance follows (``cell_frames_fps``); each row
    carries ``started_at`` / ``ended_at`` from ``wall_clock``."""
    if not 1 <= max_launches <= MAX_LAUNCHES:
        raise LaunchesRefused(f"max_launches {max_launches}: R42 allows 1..{MAX_LAUNCHES}")
    command, rate = cell_frames_fps(command, frames_fps)
    cell_out = Path(cell_out)
    cell_out.mkdir(parents=True, exist_ok=True)
    previous, numbers = existing_launches(cell_out)
    launches: list[dict[str, Any]] = []
    waits = 0
    if previous is not None or numbers:
        if not resume:
            raise LaunchesRefused(f"{cell_out} already holds launches {numbers}: give --resume to continue them")
        rows = (previous or {}).get("launches") or []
        if previous is None or previous.get("schema") != SCHEMA or [r.get("launch") for r in rows] != numbers:
            raise LaunchesRefused(f"{cell_out}: launches.json does not list exactly the launch directories {numbers}")
        if previous.get("accepted_launch") is not None:
            raise LaunchesRefused(f"{cell_out}: launch {previous['accepted_launch']} was accepted already")
        before = command_frames_fps(previous.get("command") or []) or FRAME_FPS
        if before != rate:
            raise LaunchesRefused(
                f"{cell_out}: its launches were captured at {before} fps, not {rate}: one rate per cell"
            )
        launches, waits = list(rows), int(previous.get("waits_for_the_worker") or 0)
    accepted_launch: int | None = None
    refused_exit = broken = False
    k = len(launches) + 1
    waits_in_a_row = 0

    def summary(code: int | None) -> dict[str, Any]:
        return {
            "schema": SCHEMA,
            "command": list(command),
            "max_launches": max_launches,
            "launches_used": len(launches),
            "accepted_launch": accepted_launch,
            "waits_for_the_worker": waits,
            "resumed_after": len(rows) if previous is not None else 0,
            "launches": launches,
            "complete": code is not None,
            "exit_code": code,
        }

    rows = (previous or {}).get("launches") or []
    while k <= max_launches:
        out = launch_dir(cell_out, k)
        if out.exists():
            raise LaunchesRefused(f"{out} exists: every launch gets a fresh directory")
        started = clock()
        started_at = wall_clock().isoformat(timespec="seconds")
        process = run([*command, "--out", str(out)], check=False)
        ended_at = wall_clock().isoformat(timespec="seconds")
        rc = int(process.returncode)
        replay_path = out / "replay.json"
        if rc == EXIT_REFUSED and not replay_path.is_file():  # nothing launched: wait, same number
            if out.exists() and not any(out.iterdir()):
                out.rmdir()  # replay_v3 may leave the empty --out it was given; it is not a launch
            if waits_in_a_row >= max_waits:
                refused_exit = True
                break
            waits += 1
            waits_in_a_row += 1
            sleep(wait_s)
            continue
        waits_in_a_row = 0
        replay = json.loads(replay_path.read_text(encoding="utf-8")) if replay_path.is_file() else None
        if replay is not None:
            replay["_path"] = replay_path
        row = launch_summary(k, rc, replay, clock() - started, started_at=started_at, ended_at=ended_at)
        if rc == EXIT_REFUSED:  # a refusal that still wrote a replay.json: not a launch to trust
            row["error"] = "replay_v3 refused (exit 2) but wrote a replay.json"
            broken = True
        elif (problem := capture_rate_problem(replay, rate)) is not None:
            row["error"] = problem  # the command and the cell disagree: another launch cannot fix it
            broken = True
        launches.append(row)
        write_summary(cell_out, summary(None))
        if broken:
            break
        if accepted(rc, replay, rate):
            accepted_launch = k
            break
        k += 1
    if accepted_launch is not None:
        code = EXIT_MATCH
    elif refused_exit:
        code = EXIT_REFUSED
    elif not broken and launches and all(row["exit"] == EXIT_MISMATCH for row in launches):
        code = EXIT_MISMATCH
    else:
        code = EXIT_INCOMPLETE
    final = summary(code)
    write_summary(cell_out, final)
    return code, final


def main(argv: list[str] | None = None) -> int:
    doc = __doc__ or ""
    parser = argparse.ArgumentParser(
        description=doc.splitlines()[0],
        epilog=EXIT_CODES_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--cell-out", type=Path, required=True)
    parser.add_argument("--max-launches", type=int, default=DEFAULT_MAX_LAUNCHES)
    parser.add_argument("--wait-s", type=float, default=DEFAULT_WAIT_S)
    parser.add_argument("--max-waits", type=int, default=DEFAULT_MAX_WAITS)
    parser.add_argument(
        "--resume", action="store_true",
        help="continue the launches of a cell that has some (none accepted); the numbering goes on",
    )
    parser.add_argument(
        "--frames-fps",
        type=frame_fps,
        default=None,
        metavar="{" + ",".join(map(str, FRAME_FPS_CHOICES)) + "}",
        help="the capture rate, passed to replay_v3 as --frames-fps (default: the command's own, else "
        "25); a launch that records another rate is not accepted (exit 4)",
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="after `--`: the replay_v3 command")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command or any(a == "--out" or a.startswith("--out=") for a in command):
        parser.error("give the replay_v3 command after `--`, without --out")
    if not 1 <= args.max_launches <= MAX_LAUNCHES:
        parser.error(f"--max-launches must be 1..{MAX_LAUNCHES} (R42)")
    try:
        code, summary = run_cell(
            command, args.cell_out, max_launches=args.max_launches, resume=args.resume,
            wait_s=args.wait_s, max_waits=args.max_waits, frames_fps=args.frames_fps,
        )
    except LaunchesRefused as exc:
        print(f"replay_launches: refused: {exc}", file=sys.stderr)
        return EXIT_REFUSED
    print(
        f"replay_launches: exit {code}: launches_used {summary['launches_used']}, "
        f"accepted {summary['accepted_launch']}: {args.cell_out / 'launches.json'}",
        file=sys.stderr,
    )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
