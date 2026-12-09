"""The replay contract shared by ``replay_v3`` (3.1 / site tasks) and ``replay_pipe`` (the pilot's pipe).

Both tools refuse before any Unity launch on the same grounds and record what they did the same way:

* exit codes: 0 match, 3 mismatch, 2 refused before any launch, 4 incomplete (no verdict, or bad
  frames, or a step after the launch failed);
* outputs below ``VIDEO_ROOT/raw`` (``require_under_raw``), nothing of a replay under ``/data``
  (``require_outside_data``);
* the worker calendar (``calendar_check``): no non-video window overlapping ``[now, now +
  look-ahead)``, and a current video-lane row; ``lookahead_seconds`` is the argparse type of
  ``--lookahead-s`` (finite and not negative, R15);
* no Stage 3.1 unit running (``running_s31_units``);
* the environment a Unity child gets (``scrubbed_environment``, R17), a denylist: every variable
  whose name contains KEY, TOKEN, SECRET, PASSWORD, PASSWD or CREDENTIAL (any case), starts with
  ANTHROPIC_, OPENAI_, DEEPSEEK_, POSTGRES_ or PG, or is DATABASE_URL; every variable whose value
  holds a URL with userinfo (``scheme://user[:password]@host``); and TMPDIR, TMP, TEMP,
  SCENELAB_HOME and SCENELAB_VAR_DIR are dropped. DISPLAY is ``:2`` and XAUTHORITY
  ``~/.Xauthority``; everything else (PATH, HOME, ...) is kept;
* after a launch every step records its failure instead of raising (``attempt``), so ``replay.json``
  (``write_json``) is always written;
* which execution of a record a hazard ordinal names (``hazard_record_index``, V3a): Lane D's
  ``hazard_execution_index`` is the k-th execution whose ``purpose`` is ``hazard``; replay_v3 takes the
  index into ``record["executions"]`` (``--execution``), so this maps the one to the other.

Standard library only (and ``video.preflight``).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final

from video import preflight

LANE: Final = "isarc27-video"  # the worker-lock lane token (R8)
# The calendar look-ahead adds this to the job's own time budget (copying and checking the frames).
POST_RUN_MARGIN_S: Final = 120.0

EXIT_MATCH: Final = 0
EXIT_REFUSED: Final = 2
EXIT_MISMATCH: Final = 3
EXIT_INCOMPLETE: Final = 4

# R17: what a Unity child never gets (see the module docstring).
CREDENTIAL_WORDS: Final = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL")
CREDENTIAL_PREFIXES: Final = ("ANTHROPIC_", "OPENAI_", "DEEPSEEK_", "POSTGRES_", "PG")
CREDENTIAL_NAMES: Final = ("DATABASE_URL",)
# Temp and var overrides: Unity keeps its sockets in the system /tmp and the suite its default var/.
SCRATCH_NAMES: Final = ("TMPDIR", "TMP", "TEMP", "SCENELAB_HOME", "SCENELAB_VAR_DIR")
_USERINFO_URL: Final = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^/\s?#@]+@")


class Refused(Exception):
    """Refused before any Unity launch (exit 2)."""


class Incomplete(Exception):
    """The replay produced no verdict (exit 4)."""


HAZARD_PURPOSE: Final = "hazard"


def require_hazard_execution(record: Mapping[str, Any], index: int) -> int:
    """``index`` if ``record["executions"][index]`` exists and its ``purpose`` is ``hazard``; otherwise
    ``Refused``. The check for an index that arrives by itself (a replay.json's ``execution_index``)."""
    executions = record.get("executions") or []
    run = record.get("run_id")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(executions):
        raise Refused(f"record {run} has no execution {index!r} ({len(executions)} stored)")
    purpose = executions[index].get("purpose") if isinstance(executions[index], Mapping) else None
    if purpose != HAZARD_PURPOSE:
        raise Refused(
            f"record {run}: execution {index} has purpose {purpose!r}, not {HAZARD_PURPOSE!r}"
        )
    return index


def hazard_record_index(record: Mapping[str, Any], k: int) -> int:
    """The index in ``record["executions"]`` of the ``k``-th (0-based) execution whose ``purpose`` is
    ``hazard``, in record order: Lane D's ``hazard_execution_index`` (the blind-review request), which
    is not the record index when anything but a hazard comes first. ``replay_v3 --execution`` takes
    the record index this returns.

    ``Refused`` when ``k`` is not a non-negative int, when the record has no such execution (fewer
    than ``k + 1`` hazards: a ``replay`` execution after the hazards is not one), or when the
    execution at the index found is not a hazard (``require_hazard_execution``).
    """
    run = record.get("run_id")
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        raise Refused(f"hazard ordinal {k!r} is not a non-negative integer")
    executions = record.get("executions") or []
    hazards = [
        i
        for i, execution in enumerate(executions)
        if isinstance(execution, Mapping) and execution.get("purpose") == HAZARD_PURPOSE
    ]
    if k >= len(hazards):
        purposes = [e.get("purpose") if isinstance(e, Mapping) else None for e in executions]
        raise Refused(
            f"record {run} has {len(hazards)} hazard execution(s) among {purposes}: no hazard "
            f"ordinal {k}"
        )
    return require_hazard_execution(record, hazards[k])


def require_under_raw(path: str | os.PathLike[str]) -> None:
    """``check_output_path`` (R10) and, for raw frames, below ``VIDEO_ROOT/raw``."""
    preflight.check_output_path(path)
    raw = os.path.realpath(os.path.join(os.fspath(preflight.VIDEO_ROOT), "raw"))
    if os.path.commonpath([raw, os.path.realpath(os.fspath(path))]) != raw:
        raise ValueError(f"replay output {os.fspath(path)!r} is not below {raw!r}")


def require_outside_data(path: str | os.PathLike[str]) -> None:
    """R12: no file of a replay, workspace included, may land under ``/data``. Refused when the path
    as written (made absolute and normalised) or the path it resolves to is under ``/data``: a link
    out of ``/data`` (a directory moved to another disk) still names a place under it."""
    written = os.path.abspath(path)
    resolved = os.path.realpath(path)
    if os.path.commonpath(["/data", written]) == "/data":
        raise ValueError(f"{path} is under /data as written (it resolves to {resolved})")
    if os.path.commonpath(["/data", resolved]) == "/data":
        raise ValueError(f"{path} resolves to {resolved}, under /data")


def lookahead_seconds(text: str) -> float:
    """``--lookahead-s``: a finite, non-negative number of seconds (R15: anything else is exit 2)."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--lookahead-s must be a number, not {text!r}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(
            f"--lookahead-s must be a finite number of seconds >= 0, not {text!r}"
        )
    return value


def calendar_check(calendar_path: str, lookahead_s: float) -> tuple[str | None, dict[str, Any]]:
    """Why recording may not start now, or None; and what was checked.

    Refused (fail closed): an unreadable calendar; any non-video window overlapping
    ``[now, now + lookahead_s)`` (a PM row that starts during the run counts); no current video-lane
    row (the batch must be registered, ``preflight.insert_video_row``).
    """
    now = datetime.now().astimezone()
    until = now + timedelta(seconds=lookahead_s)
    info: dict[str, Any] = {
        "path": calendar_path,
        "checked_at": now.isoformat(timespec="seconds"),
        "lookahead_s": lookahead_s,
        "checked_until": until.isoformat(timespec="seconds"),
        "video_row": None,
    }
    try:
        text = Path(calendar_path).read_text(encoding="utf-8")
        windows = preflight.reserved_windows(text)
        info["video_row"] = preflight.current_video_row(text, now)
    except (OSError, ValueError) as exc:
        return f"worker calendar {calendar_path} is unreadable: {exc}", info
    if not preflight.can_record_during(now, until, windows, lock_held=False):
        overlapping = [
            f"{s.isoformat(timespec='minutes')}..{e.isoformat(timespec='minutes')}"
            for s, e in windows
            if not preflight.can_record_during(now, until, [(s, e)], lock_held=False)
        ]
        reason = (
            f"a reserved window of {calendar_path} overlaps {info['checked_at']} .. "
            f"{info['checked_until']} (look-ahead {lookahead_s:.0f} s): {overlapping}"
        )
        return reason, info
    if info["video_row"] is None:
        reason = (
            f"no current video-lane row in {calendar_path}: register the batch first "
            "(python -m video.preflight insert-row --task ... --minutes ...)"
        )
        return reason, info
    return None, info


def running_s31_units() -> list[str]:
    """Running Stage 3.1 user units (a counted run in progress). A failed query counts as one (fail closed)."""
    running = []
    for pattern in ("s31*", "scenelab-s31*"):
        done = subprocess.run(
            [
                "systemctl",
                "--user",
                "list-units",
                pattern,
                "--state=running",
                "--no-legend",
                "--plain",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            return [f"systemctl --user list-units {pattern} failed: {done.stderr.strip()}"]
        running.extend(line.split()[0] for line in done.stdout.splitlines() if line.strip())
    return running


def is_credential(name: str, value: str | None = None) -> bool:
    """Whether a variable is never passed to a Unity child (R17, the module docstring's denylist).

    ``value`` is only matched against the userinfo-URL pattern; it is never printed or returned.
    """
    upper = name.upper()
    return (
        any(word in upper for word in CREDENTIAL_WORDS)
        or upper.startswith(CREDENTIAL_PREFIXES)
        or upper in CREDENTIAL_NAMES
        or (value is not None and _USERINFO_URL.search(value) is not None)
    )


def scrubbed_environment(env: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    """``(child environment, dropped names)``: ``env`` without credentials (``is_credential``) and
    the scratch overrides (``SCRATCH_NAMES``), on the worker's display (``DISPLAY=:2``,
    ``XAUTHORITY=~/.Xauthority``). ``env`` is not changed; only names are returned, never values."""
    dropped = sorted(
        name for name, value in env.items() if is_credential(name, value) or name in SCRATCH_NAMES
    )
    gone = set(dropped)
    child = {name: value for name, value in env.items() if name not in gone}
    child["DISPLAY"] = ":2"
    child["XAUTHORITY"] = str(Path.home() / ".Xauthority")
    return child, dropped


def entries(root: Path) -> set[str]:
    """The names in directory ``root`` (none when it does not exist): a workspace root before a launch."""
    return set(os.listdir(root)) if Path(root).is_dir() else set()


def attempt(label: str, step: Any, default: Any, problems: list[str]) -> Any:
    """``step()``, or ``default`` with the failure recorded in ``problems`` (after the launch)."""
    try:
        return step()
    except Exception as exc:  # noqa: BLE001 (R14: after a launch, record the failure; never raise)
        problems.append(f"{label}: {type(exc).__name__}: {str(exc)[:500]}")
        return default


def write_json(path: Path, value: Any) -> None:
    """``value`` as indented JSON (keys sorted) at ``path`` (below ``VIDEO_ROOT``; missing parent
    directories are made), via a temporary file."""
    preflight.check_output_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


class GitError(RuntimeError):
    """A git command failed; the message carries git's own words (stderr)."""


def git_environment() -> dict[str, str]:
    """The environment git runs in: a few harmless variables (never credentials) and
    ``GIT_OPTIONAL_LOCKS=0``, so reading a read-only worktree does not even take an index lock."""
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "USER")
    return {**{k: os.environ[k] for k in keep if k in os.environ}, "GIT_OPTIONAL_LOCKS": "0"}


def run_git(
    root: Path,
    *args: str,
    binary: bool = False,
    stdin: bytes | None = None,
    env: dict[str, str] | None = None,
) -> Any:
    """Run ``git -C root args`` and return stdout (stripped text, or bytes with ``binary``).

    ``stdin`` (bytes) is fed to git; ``env`` adds variables to ``git_environment()`` (a fixed
    committer, say). Raises ``GitError`` with git's stderr when it fails (a missing ref or path says
    so)."""
    if stdin is not None:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            input=stdin,
            env={**git_environment(), **(env or {})},
            check=False,
        )
        if done.returncode == 0 and not binary:
            return done.stdout.decode("utf-8", "replace").strip()
    else:
        done = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=not binary,
            errors=None if binary else "replace",
            stdin=subprocess.DEVNULL,
            env={**git_environment(), **(env or {})},
            check=False,
        )
    if done.returncode != 0:
        stderr = done.stderr
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        raise GitError(
            f"git {' '.join(args)} failed in {root} (exit {done.returncode}): "
            f"{stderr.strip() or 'no message'}"
        )
    return done.stdout if binary else done.stdout.strip()


def git_head(root: Path, *, detail: bool = False, untracked: bool = False) -> dict[str, Any]:
    """Where a worktree is: ``repo`` (its path), ``commit``, ``describe``, ``dirty`` (tracked files
    changed; with ``untracked`` also files git does not know). ``detail`` adds ``branch`` and
    ``remote_url``. A failing git gives empty strings, never an error."""

    def git(*args: str) -> str:
        try:
            return str(run_git(root, *args))
        except GitError:
            return ""

    status = ["status", "--porcelain"] + ([] if untracked else ["--untracked-files=no"])
    head: dict[str, Any] = {
        "repo": str(root),
        "commit": git("rev-parse", "HEAD"),
        "describe": git("describe", "--tags", "--always"),
        "dirty": bool(git(*status)),
    }
    if detail:
        head["branch"] = git("rev-parse", "--abbrev-ref", "HEAD")
        head["remote_url"] = git("config", "--get", "remote.origin.url")
    return head
