#!/usr/bin/env python3
"""Write the Stage 3.1 clean-replay report (``stage31-clean-replay/v1``) for ``verify-stage31 --clean-replay-report``.

Run it inside the fresh clone of the release candidate, after ``verify-stage31`` has been replayed there. It records the
commit under test, the clone's ``git status`` after ``uv sync``, the ``uv sync`` result, the SHA-256 of the
``verify-stage31`` output it replays and who replayed (an agent, labelled as such). ``ok`` is true only when every one of
those holds. ``verify-stage31`` reads only ``ok`` from this file, so the operator reads the document itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from scenelab.contracts.common import hash_json, loads_strict

SCHEMA = "stage31-clean-replay/v1"
DEFAULT_UV_SYNC = ("uv", "sync", "--frozen")
FULL_SHA = re.compile(r"[0-9a-f]{40}")
# an abbreviation as `git log --abbrev-commit` writes it (the RC1 lock pins 8 characters)
SHORT_SHA = re.compile(r"[0-9a-f]{7,39}")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
    )


def _lock_code_commit(lock: Path) -> str | None:
    try:
        document = loads_strict(lock.read_bytes())
    except (OSError, ValueError):
        return None
    value = document.get("code_commit") if isinstance(document, dict) else None
    return value if isinstance(value, str) else None


def _resolve_commit(repo: Path, pinned: str | None) -> str | None:
    """The full sha of the commit a pin names: a full sha as it is, an unambiguous abbreviation of
    7 to 39 lowercase hex characters through ``git rev-parse --verify <pin>^{commit}``.  Anything
    else (a ref name, an ambiguous or unknown prefix, a blob or tree) resolves to None."""
    if pinned is None:
        return None
    if not (FULL_SHA.fullmatch(pinned) or SHORT_SHA.fullmatch(pinned)):
        return None
    done = _git(repo, "rev-parse", "--verify", "--quiet", f"{pinned}^{{commit}}")
    full = done.stdout.strip()
    if done.returncode != 0 or not FULL_SHA.fullmatch(full) or not full.startswith(pinned):
        return None
    return full


def _relation(repo: Path, pinned: str | None, head: str) -> tuple[str, list[str]]:
    """How the clone's commit relates to the lock's ``code_commit``, and the paths changed since it."""
    resolved = _resolve_commit(repo, pinned)
    if resolved is None:
        return "unknown", []
    if resolved == head:
        return "equal", []
    if _git(repo, "merge-base", "--is-ancestor", resolved, head).returncode != 0:
        return "unrelated", []
    changed = _git(repo, "diff", "--name-only", resolved, head).stdout.split("\n")
    return "descendant", sorted(path for path in changed if path)


def _uv_sync(repo: Path, command: Sequence[str]) -> dict[str, Any]:
    try:
        returncode: int | None = subprocess.run(
            list(command), cwd=repo, capture_output=True, check=False
        ).returncode
    except OSError:
        returncode = None
    return {"command": list(command), "returncode": returncode}


def _verify_output(path: Path) -> dict[str, Any]:
    """The replayed output, pinned by its bytes; ``gate_sha256`` is None unless it parses as a gate output."""
    recorded: dict[str, Any] = {
        "name": path.name,
        "sha256": None,
        "gate_sha256": None,
        "complete": None,
    }
    try:
        data = path.read_bytes()
    except OSError:
        return recorded
    recorded["sha256"] = hashlib.sha256(data).hexdigest()
    try:
        document = loads_strict(data)
    except ValueError:
        return recorded
    if isinstance(document, dict) and isinstance(document.get("gate_sha256"), str):
        recorded["gate_sha256"] = document["gate_sha256"]
        complete = document.get("complete")
        recorded["complete"] = complete if isinstance(complete, bool) else None
    return recorded


def build_report(
    repo: Path,
    *,
    lock: Path,
    verify_output: Path,
    agent_label: str,
    uv_sync_command: Sequence[str] = DEFAULT_UV_SYNC,
) -> dict[str, Any]:
    if not agent_label.strip():
        raise ValueError("the agent label is required: the replay is an agent's, labelled as such")
    repo = repo.resolve()
    uv_sync = _uv_sync(
        repo, uv_sync_command
    )  # before `git status`, so anything uv leaves behind shows up
    head = _git(repo, "rev-parse", "HEAD").stdout.strip()
    pinned = _lock_code_commit(lock)
    relation, changed = _relation(repo, pinned, head)
    status = [
        line
        for line in _git(repo, "status", "--porcelain=v1", "--untracked-files=all").stdout.split(
            "\n"
        )
        if line
    ]
    verify = _verify_output(verify_output)
    conditions = {
        "commit_in_the_lock_commit_line": relation in {"equal", "descendant"},
        "git_status_empty": not status,
        "uv_sync_succeeded": uv_sync["returncode"] == 0,
        "verify_output_read": verify["gate_sha256"] is not None,
        "replayed_by_labelled": True,
    }
    report: dict[str, Any] = {
        "schema_version": SCHEMA,
        "replayed_by": {"kind": "agent", "label": agent_label.strip()},
        "commit": head,
        "lock_code_commit": pinned,
        "lock_code_commit_resolved": _resolve_commit(repo, pinned),
        "commit_relation": relation,
        "changed_since_lock_commit": changed,
        "git_status": status,
        "uv_sync": uv_sync,
        "verify_output": verify,
        "conditions": conditions,
        "ok": all(conditions.values()),
    }
    report["sha256"] = hash_json(report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="the fresh clone (default: the current directory)",
    )
    parser.add_argument(
        "--lock", type=Path, default=None, help="default: <repo>/config/stage31.lock.json"
    )
    parser.add_argument(
        "--verify-output", type=Path, required=True, help="the saved verify-stage31 output replayed"
    )
    parser.add_argument(
        "--agent-label",
        required=True,
        help="who replayed, e.g. the model id and 'an AI agent's replay'",
    )
    parser.add_argument(
        "--uv-sync-command",
        default=" ".join(DEFAULT_UV_SYNC),
        help="the command run in the clone (tests replace it)",
    )
    parser.add_argument(
        "--write",
        type=Path,
        default=None,
        help="write the document once; an existing path is refused",
    )
    args = parser.parse_args(argv)
    repo = args.repo.resolve()
    try:
        report = build_report(
            repo,
            lock=args.lock or repo / "config" / "stage31.lock.json",
            verify_output=args.verify_output,
            agent_label=args.agent_label,
            uv_sync_command=shlex.split(args.uv_sync_command),
        )
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        try:
            with args.write.open("x", encoding="utf-8") as handle:
                handle.write(text)
        except FileExistsError:
            print(
                json.dumps(
                    {"ok": False, "error": f"{args.write}: exists; the report is written once"}
                )
            )
            return 2
    print(text, end="")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
