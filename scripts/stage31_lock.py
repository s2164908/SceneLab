"""Write or check ``config/stage31.lock.json``.

    uv run --frozen python scripts/stage31_lock.py --write --tasks tasks/C.json --tasks tasks/D.json
    uv run --frozen python scripts/stage31_lock.py --check --tasks tasks/C.json --tasks tasks/D.json

The initial document is a DRAFT. RC1 fills tau, the stabiliser bound, a_cal, task/truth hashes,
the memory freeze and the runtime lock; only then may it use ``--status frozen_rc1``.

A FROZEN committed lock is never repinned, so ``--check`` verifies it against the tree that froze it, not against
HEAD: the latest commit in this checkout's history that gave the lock its frozen status (or ``--at <ref>``).  That
commit's own ``stage31_lock.py --check`` runs on its own lock inputs, and the lock checked must be the one committed
there.  How the current files differ from the lock is reported under ``drift``, for information only (post-release,
1 Nov: a fix to a pinned file after the release does not fail the check; an edit to the lock still does).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.paths import repo_root
from scenelab.stage31.lock import (
    FROZEN_STATUSES,
    LOCK_PATH,
    check_lock_report,
    lock_document,
    public_task_set_paths,
    sealed_task_set_paths,
    write_lock,
)


def _task_sets(
    repo: Path,
    explicit: list[Path],
    sealed_directory: Path | None,
) -> list[Path]:
    """Return explicit task sets, or the public sets pinned by the standing check."""
    sets = explicit or public_task_set_paths(repo)
    if sealed_directory is None:
        return sets
    sealed = sealed_task_set_paths(sealed_directory.resolve())
    overlap = {path.name for path in sets} & {path.name for path in sealed}
    if overlap:
        raise ValueError(
            f"task sets supplied both openly and through --sealed-directory: {sorted(overlap)}"
        )
    return [*sets, *sealed]


def _committed_stabiliser_bound_nm(path: Path) -> float | None:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = document.get("stabiliser_bound_nm") if isinstance(document, dict) else None
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _committed_status(path: Path) -> str | None:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    status = document.get("status") if isinstance(document, dict) else None
    return status if isinstance(status, str) else None


# What the lock is built from at a frozen commit: its code, its config, the public sets and the template's hashed
# directories (a slim ``git archive``; the whole tree is ~1.8 GB).
FROZEN_TREE_INPUTS = (
    "src",
    "scripts",
    "config",
    "benchmarks/stage31",
    "UnityProjectV3/Assets",
    "UnityProjectV3/Packages",
    "UnityProjectV3/ProjectSettings",
)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def freezing_commit(repo: Path, status: str) -> str | None:
    """The latest commit in HEAD's history that changed whether the committed lock says ``status``: the freeze.

    An edit that keeps the status does not count, so a lock changed after its freeze is compared with the frozen one.
    None when no such commit is reachable (an uncommitted status, or a shallow clone)."""
    result = _git(
        repo,
        "log",
        "-1",
        "--format=%H",
        f'-S"status": "{status}"',
        "HEAD",
        "--",
        LOCK_PATH.as_posix(),
    )
    commit = result.stdout.decode("utf-8").strip()
    return commit if result.returncode == 0 and commit else None


def _check_at_commit(
    repo: Path, commit: str, lock: Path, inner_args: list[str]
) -> tuple[list[str], list[str] | None]:
    """``(problems, unverified)`` from ``commit``'s own ``stage31_lock.py --check`` on ``commit``'s lock inputs."""
    committed = _git(repo, "show", f"{commit}:{LOCK_PATH.as_posix()}")
    try:
        frozen = loads_strict(committed.stdout) if committed.returncode == 0 else None
        checked = loads_strict(lock.read_bytes())
    except (OSError, ValueError) as exc:
        return [f"{lock}: unreadable: {exc}"], None
    if frozen is None or frozen != checked:
        return [
            f"{lock} differs from the lock frozen at {commit} (a frozen lock is never edited)"
        ], None
    paths = [
        p
        for p in FROZEN_TREE_INPUTS
        if _git(repo, "cat-file", "-e", f"{commit}:{p}").returncode == 0
    ]
    with tempfile.TemporaryDirectory(prefix="stage31-lock-") as directory:
        tree = Path(directory)
        archive = subprocess.Popen(
            ["git", "archive", "--format=tar", commit, "--", *paths],
            cwd=repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        assert archive.stdout is not None
        with tarfile.open(fileobj=archive.stdout, mode="r|") as stream:
            stream.extractall(tree, filter="data")
        if archive.wait() != 0:
            return [f"git archive {commit} failed"], None
        # the frozen commit's code and inputs alone: its src first on the path, its tree as the repository root
        env = {**os.environ, "SCENELAB_HOME": str(tree), "PYTHONPATH": str(tree / "src")}
        result = subprocess.run(
            [sys.executable, str(tree / "scripts" / "stage31_lock.py"), "--check", *inner_args],
            cwd=tree,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    try:
        report = json.loads(result.stdout)
        problems = [str(problem) for problem in report["problems"]]
    except (ValueError, KeyError, TypeError):
        last = (result.stderr.strip().splitlines() or ["no output"])[-1]
        return [f"the check at {commit} did not complete: {last}"], None
    unverified = report.get("unverified")
    return problems, [str(name) for name in unverified] if isinstance(unverified, list) else None


def load_tau(path: Path) -> dict[str, float]:
    """The flat per-metric tau map the lock freezes, from ``--tau``.

    ``stage31_tau.py merge --write`` writes a ``stage31-tau/v1`` DOCUMENT (the map under ``tau``, plus provenance,
    ``problems`` and, when an episode was left out of the spread, ``exclusions``); the lock holds the map alone, never the
    document.  A document with problems, or whose ``tau_sha256`` is not the hash of its map, is refused; a flat map is accepted as before.  Every value must be a finite,
    non-negative number."""
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("the tau file is not an object")
    if document.get("schema") == "stage31-tau/v1":
        if document.get("problems"):
            raise ValueError(f"the tau file lists problems: {document['problems']}")
        claimed = document.get("tau_sha256")
        document = document.get("tau")
        if not isinstance(document, dict):
            raise ValueError("the tau document has no tau map")
        # the document's own hash of its map (``stage31_tau.py merge`` writes ``hash_json`` of the sorted map): a
        # hand-edited map, or a file whose hash is missing, is not what the merge produced
        if claimed != hash_json(dict(sorted(document.items()))):
            raise ValueError("the tau document's tau_sha256 does not match its tau map")
    cleaned: dict[str, float] = {}
    for name, value in document.items():
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"tau {name!r} is not a number")
        number = float(value)
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"tau {name!r} is not a finite non-negative number")
        cleaned[str(name)] = number
    return cleaned


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--tasks", type=Path, action="append", default=[])
    parser.add_argument(
        "--sealed-directory",
        type=Path,
        default=None,
        help="validated R1/R2/O1/O2 directory; only normal-set hashes are pinned",
    )
    parser.add_argument("--memory-freeze", type=Path, default=None)
    parser.add_argument("--tau", type=Path, default=None)
    parser.add_argument("--a-cal", type=Path, default=None)
    parser.add_argument("--stabiliser-bound-nm", type=float, default=None)
    parser.add_argument(
        "--status",
        choices=("draft_k0", "draft_k2", "frozen_rc1", "frozen_rc2"),
        default="draft_k0",
    )
    parser.add_argument("--code-commit", default=None)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        help=(
            "--check only (DEC-111): a committed sealed set or memory freeze whose input is not supplied is "
            "listed under 'unverified' instead of failing; the integration gate cannot see them"
        ),
    )
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument(
        "--at",
        default=None,
        metavar="REF",
        help=(
            "--check only: verify the lock at this commit (its code and its inputs) instead of at the commit that "
            "froze it; the current files are reported as drift"
        ),
    )
    args = parser.parse_args(argv)
    if args.allow_unverified and not args.check:
        parser.error("--allow-unverified applies to --check only")
    if args.at is not None and not args.check:
        parser.error("--at applies to --check only")
    repo = repo_root()
    path = args.out or repo / LOCK_PATH
    try:
        tasks = _task_sets(repo, args.tasks, args.sealed_directory)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": type(exc).__name__}))
        return 1
    status = _committed_status(path)
    committed_lock = path.resolve() == (repo / LOCK_PATH).resolve()
    if args.check and (args.at is not None or (committed_lock and status in FROZEN_STATUSES)):
        if args.at is not None:
            resolved = _git(repo, "rev-parse", "--verify", "--quiet", f"{args.at}^{{commit}}")
            commit = resolved.stdout.decode("utf-8").strip() if resolved.returncode == 0 else None
            no_commit = f"--at {args.at}: not a commit in this checkout"
        else:
            commit = freezing_commit(repo, str(status))
            no_commit = (
                f"no commit in this checkout's history gave {LOCK_PATH.as_posix()} the status {status} "
                "(an uncommitted lock, or a shallow clone: fetch the history or pass --at)"
            )
        inner = ["--out", str(path.resolve())]
        if args.allow_unverified:
            inner.append("--allow-unverified")
        for task_set in args.tasks:
            inner += ["--tasks", str(task_set.resolve())]
        if args.sealed_directory is not None:
            inner += ["--sealed-directory", str(args.sealed_directory.resolve())]
        if args.memory_freeze is not None:
            inner += ["--memory-freeze", str(args.memory_freeze.resolve())]
        problems, unverified = (
            _check_at_commit(repo, commit, path, inner) if commit else ([no_commit], None)
        )
        # informational: the current files against the lock (never fails; the firewalled inputs stay unverified)
        try:
            drift, _ = check_lock_report(
                path,
                repo=repo,
                task_sets=tasks,
                memory_freeze=args.memory_freeze,
                allow_unverified=True,
            )
        except (OSError, ValueError) as exc:
            drift = [f"not computed: {exc}"]
        frozen_report: dict[str, object] = {
            "lock": str(path),
            "ok": not problems,
            "problems": problems,
            "verified_at": commit,
            "drift": drift,
            "note": (
                "a frozen lock is verified against the tree that froze it (verified_at); drift lists where the "
                "current files differ from it, for information only"
            ),
        }
        if args.allow_unverified:
            frozen_report["unverified"] = unverified if unverified is not None else []
        print(json.dumps(frozen_report, indent=2))
        return 0 if not problems else 1
    if args.check:
        problems, unverified = check_lock_report(
            path,
            repo=repo,
            task_sets=tasks,
            memory_freeze=args.memory_freeze,
            allow_unverified=args.allow_unverified,
        )
        report: dict[str, object] = {"lock": str(path), "ok": not problems, "problems": problems}
        if args.allow_unverified:
            report["unverified"] = unverified
        print(json.dumps(report, indent=2))
        return 0 if not problems else 1
    # DEC-111: a committed FROZEN lock is only ever replaced by RV's full write (the status stated, and tau, the memory
    # freeze and the sealed directory supplied).  The gate's plain repin would rebuild it as a draft: refuse, untouched.
    if status in FROZEN_STATUSES:
        missing = [
            name
            for name, given in (
                ("--status frozen_rc1|frozen_rc2", args.status in FROZEN_STATUSES),
                ("--tau", args.tau is not None),
                ("--memory-freeze", args.memory_freeze is not None),
                ("--sealed-directory", args.sealed_directory is not None),
            )
            if not given
        ]
        if missing:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error": f"{path} is a frozen lock; --write needs {', '.join(missing)}",
                    }
                )
            )
            return 1
    try:
        tau = load_tau(args.tau) if args.tau else {}
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": f"--tau: {exc}"}))
        return 1
    a_cal = json.loads(args.a_cal.read_text()) if args.a_cal else {}
    # The DEC-61 stabiliser bound is a committed decision, not derived from files: a plain repin (the gate's
    # ``--write --replace``) keeps the committed value unless ``--stabiliser-bound-nm`` is given.
    stabiliser_bound_nm = args.stabiliser_bound_nm
    if stabiliser_bound_nm is None:
        stabiliser_bound_nm = _committed_stabiliser_bound_nm(repo / LOCK_PATH)
    document = lock_document(
        repo=repo,
        task_sets=tasks,
        memory_freeze=args.memory_freeze,
        tau=tau,
        stabiliser_bound_nm=stabiliser_bound_nm,
        a_cal=a_cal,
        status=args.status,
        code_commit=args.code_commit,
    )
    write_lock(path, document, replace=args.replace)
    print(
        json.dumps(
            {
                "lock": str(path),
                "status": document["status"],
                "pending": document["pending"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
