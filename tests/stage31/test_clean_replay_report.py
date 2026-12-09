"""``scripts/stage31_clean_replay_report.py`` writes the clean-clone replay document honestly (31 Oct, manager)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scenelab.contracts.common import hash_json, loads_strict

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_clean_replay_report.py"
spec = importlib.util.spec_from_file_location("stage31_clean_replay_script", SCRIPT)
assert spec and spec.loader
script = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = script
spec.loader.exec_module(script)

LABEL = "claude-sonnet-5-5, an AI agent's replay"


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(repo: Path, name: str) -> str:
    (repo / name).write_text(name, encoding="utf-8")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", name)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def clone(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "clone"
    repo.mkdir()
    _git(repo, "init", "-q")
    return repo, _commit(repo, "a.txt")


def _lock(tmp_path: Path, commit: object) -> Path:
    path = tmp_path / "lock.json"
    path.write_text(json.dumps({"code_commit": commit}), encoding="utf-8")
    return path


def _verify_output(tmp_path: Path, document: object | None = None) -> Path:
    path = tmp_path / "verify.out"
    path.write_text(
        json.dumps(
            document if document is not None else {"gate_sha256": "ab" * 32, "complete": True}
        ),
        encoding="utf-8",
    )
    return path


def _build(
    repo: Path,
    tmp_path: Path,
    *,
    lock: Path,
    verify: Path | None = None,
    sync: tuple[str, ...] = ("true",),
    label: str = LABEL,
) -> dict[str, object]:
    return script.build_report(
        repo,
        lock=lock,
        verify_output=verify or _verify_output(tmp_path),
        agent_label=label,
        uv_sync_command=sync,
    )


def test_every_field_holding_gives_ok(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit))
    assert report["ok"] is True
    assert report["schema_version"] == "stage31-clean-replay/v1"
    assert report["commit"] == commit
    assert report["lock_code_commit"] == commit
    assert report["commit_relation"] == "equal"
    assert report["git_status"] == []
    assert report["uv_sync"] == {"command": ["true"], "returncode": 0}
    assert report["replayed_by"] == {"kind": "agent", "label": LABEL}
    payload = {key: value for key, value in report.items() if key != "sha256"}
    assert report["sha256"] == hash_json(payload)


def test_the_verify_output_is_pinned_by_its_bytes(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    verify = _verify_output(tmp_path, {"gate_sha256": "cd" * 32, "complete": False})
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit), verify=verify)
    import hashlib

    recorded = report["verify_output"]
    assert isinstance(recorded, dict)
    assert recorded["sha256"] == hashlib.sha256(verify.read_bytes()).hexdigest()
    assert recorded["gate_sha256"] == "cd" * 32
    assert recorded["complete"] is False
    assert report["ok"] is True


def test_an_untracked_file_in_the_clone_is_not_ok(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    (repo / "stray.txt").write_text("x", encoding="utf-8")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit))
    assert report["ok"] is False
    assert report["git_status"] == ["?? stray.txt"]


def test_a_modified_tracked_file_is_not_ok(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    (repo / "a.txt").write_text("changed", encoding="utf-8")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit))
    assert report["ok"] is False
    assert report["git_status"] == [" M a.txt"]


def test_a_failed_uv_sync_is_not_ok(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit), sync=("false",))
    assert report["ok"] is False
    assert report["uv_sync"] == {"command": ["false"], "returncode": 1}


def test_a_missing_uv_is_not_ok(clone: tuple[Path, str], tmp_path: Path) -> None:
    repo, commit = clone
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit), sync=("no-such-uv-binary",))
    assert report["ok"] is False
    uv = report["uv_sync"]
    assert isinstance(uv, dict) and uv["returncode"] is None


def test_a_descendant_of_the_lock_commit_is_ok_and_lists_what_changed(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, pinned = clone
    _commit(repo, "b.txt")
    head = _git(repo, "rev-parse", "HEAD")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, pinned))
    assert report["ok"] is True
    assert report["commit"] == head
    assert report["commit_relation"] == "descendant"
    assert report["changed_since_lock_commit"] == ["b.txt"]


def test_a_short_pinned_commit_is_resolved_by_git(clone: tuple[Path, str], tmp_path: Path) -> None:
    """The RC1 lock pins the 8-character abbreviation its plan wrote (``14c18b42``)."""
    repo, pinned = clone
    _commit(repo, "b.txt")
    head = _git(repo, "rev-parse", "HEAD")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, pinned[:8]))
    assert report["ok"] is True
    assert report["lock_code_commit"] == pinned[:8]
    assert report["lock_code_commit_resolved"] == pinned
    assert report["commit"] == head
    assert report["commit_relation"] == "descendant"
    assert report["changed_since_lock_commit"] == ["b.txt"]


def test_a_short_pinned_commit_that_is_the_clones_own_commit_is_equal(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, commit = clone
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit[:8]))
    assert report["ok"] is True
    assert report["commit_relation"] == "equal"


@pytest.mark.parametrize("pinned", ["deadbeef", "abc", "ABCDEF12", "main", "HEAD", "zzzzzzzz"])
def test_a_short_pin_git_cannot_resolve_to_a_commit_is_unknown(
    clone: tuple[Path, str], tmp_path: Path, pinned: str
) -> None:
    repo, _ = clone
    report = _build(repo, tmp_path, lock=_lock(tmp_path, pinned))
    assert report["ok"] is False
    assert report["commit_relation"] == "unknown"
    assert report["lock_code_commit_resolved"] is None


def test_a_short_pin_that_names_a_blob_is_not_a_commit(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, _ = clone
    blob = _git(repo, "rev-parse", "HEAD:a.txt")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, blob[:8]))
    assert report["ok"] is False
    assert report["commit_relation"] == "unknown"


def test_an_unfrozen_or_unknown_lock_commit_is_not_ok(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, _ = clone
    for pinned in (None, "0" * 40, "not a sha"):
        report = _build(repo, tmp_path, lock=_lock(tmp_path, pinned))
        assert report["ok"] is False, pinned
        assert report["commit_relation"] == "unknown"


def test_a_lock_commit_that_is_not_an_ancestor_is_not_ok(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, first = clone
    _git(repo, "checkout", "-q", "-b", "side")
    side = _commit(repo, "side.txt")
    _git(repo, "checkout", "-q", "--detach", first)
    _commit(repo, "main.txt")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, side))
    assert report["ok"] is False
    assert report["commit_relation"] == "unrelated"


@pytest.mark.parametrize(
    "content",
    [None, "not json", "[1, 2]", json.dumps({"complete": True}), json.dumps({"gate_sha256": 5})],
)
def test_an_unreadable_verify_output_is_not_ok(
    clone: tuple[Path, str], tmp_path: Path, content: str | None
) -> None:
    repo, commit = clone
    verify = tmp_path / "verify.out"
    if content is not None:
        verify.write_text(content, encoding="utf-8")
    report = _build(repo, tmp_path, lock=_lock(tmp_path, commit), verify=verify)
    assert report["ok"] is False


@pytest.mark.parametrize("label", ["", "   "])
def test_the_agent_label_is_required(clone: tuple[Path, str], tmp_path: Path, label: str) -> None:
    repo, commit = clone
    with pytest.raises(ValueError, match="label"):
        _build(repo, tmp_path, lock=_lock(tmp_path, commit), label=label)


def test_the_command_writes_once_and_exits_by_ok(
    clone: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, commit = clone
    out = tmp_path / "report.json"
    argv = [
        "--repo", str(repo),
        "--lock", str(_lock(tmp_path, commit)),
        "--verify-output", str(_verify_output(tmp_path)),
        "--agent-label", LABEL,
        "--uv-sync-command", "true",
        "--write", str(out),
    ]  # fmt: skip
    assert script.main(argv) == 0
    written = loads_strict(out.read_bytes())
    # verify-stage31 reads exactly this: a strict-JSON object with ok is True
    assert isinstance(written, dict) and written.get("ok") is True
    assert script.main(argv) == 2, "a second write to the same path is refused"
    assert loads_strict(out.read_bytes()) == written
    capsys.readouterr()


def test_a_failing_report_exits_1_and_is_still_written(
    clone: tuple[Path, str], tmp_path: Path
) -> None:
    repo, commit = clone
    (repo / "stray.txt").write_text("x", encoding="utf-8")
    out = tmp_path / "report.json"
    code = script.main(
        [
            "--repo", str(repo),
            "--lock", str(_lock(tmp_path, commit)),
            "--verify-output", str(_verify_output(tmp_path)),
            "--agent-label", LABEL,
            "--uv-sync-command", "true",
            "--write", str(out),
        ]
    )  # fmt: skip
    assert code == 1
    assert loads_strict(out.read_bytes())["ok"] is False
