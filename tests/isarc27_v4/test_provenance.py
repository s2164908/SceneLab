"""Shared provenance (``scenelab.isarc27_v4.provenance``): git fields, dirty flag, repo root; git mocked."""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.isarc27_v4 import provenance as prov


class FakeGit:
    """Replaces ``prov._run``: answers by the git sub-command; records the calls."""

    def __init__(self, status: str | None = "", fail: set[str] | None = None) -> None:
        self.status = status
        self.fail = fail or set()
        self.calls: list[tuple[str, tuple[str, ...]]] = []

    def __call__(self, root: Path, *args: str) -> str | None:
        self.calls.append((str(root), args))
        key = args[-1] if args[0] == "rev-parse" else args[0]
        if key in self.fail:
            return None
        if args[0] == "status":
            return self.status
        if args[:2] == ("rev-parse", "--show-toplevel"):
            return "/top"
        return {
            "HEAD": "1" * 40,
            "HEAD:src/scenelab/verify_v3": "2" * 40,
            "HEAD:src/scenelab": "3" * 40,
            "HEAD:config": "4" * 40,
        }[args[-1]]


def test_records_head_trees_repo_root_and_clean_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    git = FakeGit(status="")
    monkeypatch.setattr(prov, "_run", git)
    got = prov.provenance(__file__)
    assert got["git_head"] == "1" * 40
    assert got["verify_v3_tree"] == "2" * 40
    assert got["scenelab_tree"] == "3" * 40
    assert got["config_tree"] == "4" * 40
    assert got["dirty"] is False
    assert got["repo_root"] == str(prov.repo_root().resolve())
    status_calls = [args for _, args in git.calls if args[0] == "status"]
    assert status_calls and all(
        a == ("status", "--porcelain", "--", "src", "scripts", "config", "UnityProjectV3")
        for a in status_calls
    )


def test_non_empty_porcelain_is_dirty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prov, "_run", FakeGit(status=" M src/scenelab/stage31/execute.py"))
    assert prov.provenance(__file__)["dirty"] is True
    monkeypatch.setattr(prov, "_run", FakeGit(status="?? scripts/scratch.py"))
    assert prov.provenance(__file__)["dirty"] is True


@pytest.mark.parametrize("failing", ["HEAD", "HEAD:src/scenelab", "HEAD:config", "status"])
def test_git_failures_become_none(monkeypatch: pytest.MonkeyPatch, failing: str) -> None:
    monkeypatch.setattr(prov, "_run", FakeGit(fail={failing}))
    got = prov.provenance(__file__)
    field = {
        "HEAD": "git_head",
        "HEAD:src/scenelab": "scenelab_tree",
        "HEAD:config": "config_tree",
        "status": "dirty",
    }[failing]
    assert got[field] is None
    assert [k for k in ("git_head", "scenelab_tree", "config_tree", "dirty") if got[k] is None] == [
        field
    ]


def test_everything_none_when_git_is_unusable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(prov, "_run", lambda root, *args: None)
    got = prov.provenance(__file__)
    assert all(
        got[k] is None
        for k in ("git_head", "verify_v3_tree", "scenelab_tree", "config_tree", "dirty")
    )


def test_repo_root_is_recorded_from_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prov, "repo_root", lambda: tmp_path)  # the real one is cached
    monkeypatch.setattr(prov, "_run", FakeGit())
    assert prov.provenance(__file__)["repo_root"] == str(tmp_path.resolve())


def test_dirty_in_either_checkout_counts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prov, "repo_root", lambda: tmp_path)

    def run(root: Path, *args: str) -> str | None:
        if args[:2] == ("rev-parse", "--show-toplevel"):
            return str(root)
        if args[0] == "status":
            return " M x" if root == tmp_path.resolve() else ""
        return "5" * 40

    monkeypatch.setattr(prov, "_run", run)
    assert prov.provenance(__file__)["dirty"] is True


def test_real_git_returns_the_expected_shapes() -> None:
    got = prov.provenance(__file__)
    assert set(got) == {
        "scenelab_file",
        "script",
        "repo_root",
        "git_head",
        "verify_v3_tree",
        "scenelab_tree",
        "config_tree",
        "dirty",
    }
    assert got["dirty"] in (True, False)
