"""A frozen Stage 3.1 lock is verified against the tree that froze it, not against HEAD (post-release, 1 Nov).

The signed RC1 lock is never repinned, so a post-gate change to a file it pins (lane B's SceneBuilderV3 fix moves
``template_sha256``) must not fail the standing check; an edit to the lock itself still must.  Each test builds a small
git repository from this checkout's tracked lock inputs, freezes a lock in it through the CLI, then changes it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from scripts import stage31_lock

from scenelab.paths import repo_root
from scenelab.stage31.lock import LOCK_PATH

REPO = repo_root()
# What lock_document reads: the code, config, the public sets and the template's hashed directories.
INPUTS = (
    "src",
    "scripts",
    "config",
    "benchmarks/stage31",
    "UnityProjectV3/Assets",
    "UnityProjectV3/Packages",
    "UnityProjectV3/ProjectSettings",
)
GIT = (
    "git",
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        [*GIT, *args], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def _commit(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture(scope="module")
def frozen_origin(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """A repository whose second commit freezes a frozen_rc1 lock written from its own tree."""
    from tests.stage31.test_lock import _write_sealed_directory

    base = tmp_path_factory.mktemp("frozen")
    origin = base / "origin"
    origin.mkdir()
    tracked = subprocess.run(
        ["git", "ls-files", "-z", "--", *INPUTS],
        cwd=REPO,
        check=True,
        capture_output=True,
    ).stdout.split(b"\0")
    for name in filter(None, tracked):
        relative = name.decode("utf-8")
        if relative == LOCK_PATH.as_posix():
            continue  # the second commit introduces the frozen status
        target = origin / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / relative, target)
    _git(origin, "init", "-q", "-b", "main")
    _commit(origin, "the lock inputs")
    sealed = base / "sealed"
    _write_sealed_directory(sealed)
    freeze = base / "memory_freeze.json"
    freeze.write_text('{"fixture": "memory freeze manifest"}\n', encoding="utf-8")
    tau = base / "tau.json"
    tau.write_text('{"max_tilt_deg": 0.5}\n', encoding="utf-8")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("SCENELAB_HOME", str(origin))
        repo_root.cache_clear()
        try:
            written = stage31_lock.main(
                [
                    "--write",
                    "--replace",
                    "--status",
                    "frozen_rc1",
                    "--code-commit",
                    "0" * 8,
                    "--stabiliser-bound-nm",
                    "100",
                    "--tau",
                    str(tau),
                    "--memory-freeze",
                    str(freeze),
                    "--sealed-directory",
                    str(sealed),
                ]
            )
        finally:
            repo_root.cache_clear()
    assert written == 0
    anchor = _commit(origin, "the frozen lock")
    yield {"origin": origin, "anchor": anchor, "sealed": sealed}


@pytest.fixture
def checkout(
    frozen_origin: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    """A clone of the frozen repository that the CLI treats as this checkout."""
    clone = tmp_path / "clone"
    subprocess.run(
        ["git", "clone", "-q", str(frozen_origin["origin"]), str(clone)],
        check=True,
        capture_output=True,
    )
    monkeypatch.setenv("SCENELAB_HOME", str(clone))
    repo_root.cache_clear()
    yield clone
    repo_root.cache_clear()


def _check(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = stage31_lock.main(["--check", "--allow-unverified", *args])
    return code, json.loads(capsys.readouterr().out)


def _change_a_template_file(clone: Path) -> None:
    # as lane B's 69f14696 does to SceneBuilderV3.cs: a file the lock pins through template_sha256
    target = next(path for path in sorted((clone / "UnityProjectV3" / "Assets").rglob("*.cs")))
    target.write_bytes(target.read_bytes() + b"\n// a post-release fix\n")


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_the_frozen_lock_passes_at_the_commit_that_froze_it(
    checkout: Path, frozen_origin: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    code, report = _check(capsys)
    assert code == 0, report
    assert report["ok"] is True and report["problems"] == []
    assert report["verified_at"] == frozen_origin["anchor"]
    assert report["drift"] == []
    assert set(report["unverified"]) == {
        "memory_freeze_sha256",
        *(f"task_sets.{name}" for name in ("O1", "O2", "R1", "R2")),
    }


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_a_later_change_to_a_pinned_file_is_drift_not_a_failure(
    checkout: Path, frozen_origin: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    _change_a_template_file(checkout)
    _commit(checkout, "a post-release fix to the template")
    code, report = _check(capsys)
    assert code == 0, report
    assert report["ok"] is True and report["problems"] == []
    assert report["verified_at"] == frozen_origin["anchor"]
    assert report["drift"] == ["template_sha256: committed value differs from the current files"]
    # the same holds for an uncommitted change (a lane's working tree)
    (checkout / "config" / "stage31_perturbations.json").write_text("{}\n", encoding="utf-8")
    code, report = _check(capsys)
    assert code == 0 and report["ok"] is True
    assert "locks: committed value differs from the current files" in report["drift"]


def test_an_edit_to_the_frozen_lock_fails_even_when_it_matches_the_current_files(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _change_a_template_file(checkout)
    from scenelab.workers.runtime import template_sha256

    lock = checkout / LOCK_PATH
    document = json.loads(lock.read_text(encoding="utf-8"))
    document["template_sha256"] = template_sha256(
        checkout / "UnityProjectV3"
    )  # a "repin" of the frozen lock
    lock.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _commit(checkout, "repin the frozen lock")
    code, report = _check(capsys)
    assert code == 1
    assert report["ok"] is False
    assert any("differs from the lock frozen at" in problem for problem in report["problems"])


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_at_names_the_tree_explicitly(
    checkout: Path, frozen_origin: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    anchor = str(frozen_origin["anchor"])
    _change_a_template_file(checkout)
    _commit(checkout, "a post-release fix to the template")
    code, report = _check(capsys, "--at", anchor[:12])
    assert code == 0 and report["ok"] is True
    assert report["verified_at"] == anchor
    # the tree before the freeze carries another lock: not the tree this lock froze
    code, report = _check(capsys, "--at", f"{anchor}~1")
    assert code == 1
    assert any("differs from the lock frozen at" in problem for problem in report["problems"])
    code, report = _check(capsys, "--at", "no-such-ref")
    assert code == 1
    assert any("no-such-ref" in problem for problem in report["problems"])


def test_a_frozen_status_no_commit_introduced_is_a_problem(
    checkout: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock = checkout / LOCK_PATH
    document = json.loads(lock.read_text(encoding="utf-8"))
    document["status"] = "frozen_rc2"  # in the working tree only: no commit froze it
    lock.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    code, report = _check(capsys)
    assert code == 1
    assert any("no commit in this checkout's history" in p for p in report["problems"])


@pytest.mark.xfail(
    strict=True,
    reason="isarc27/site-tasks widens the grammar with the site shells by design (user decision Q4, 2026-11-02); config/stage31.lock.json stays frozen",
)
def test_the_check_at_the_frozen_commit_still_compares_every_key(
    checkout: Path, frozen_origin: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    # supplying the sealed sets verifies them at the frozen commit too, so only the memory freeze stays unverified
    code, report = _check(capsys, "--sealed-directory", str(frozen_origin["sealed"]))
    assert code == 0, report
    assert report["unverified"] == ["memory_freeze_sha256"]
    # without --allow-unverified the frozen lock cannot be rebuilt (DEC-111): a problem, not a crash
    capsys.readouterr()
    assert stage31_lock.main(["--check"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert any("cannot have pending" in problem for problem in report["problems"])
