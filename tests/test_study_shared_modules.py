"""S3-B21: the shared modules' byte-identity lock (validator, verifier, DiffEngine, gates)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from scripts import study_shared_modules as ssm

REPO = Path(__file__).resolve().parents[1]


def test_every_shared_module_exists_and_is_hashed() -> None:
    d = ssm.digests()
    assert set(d) == set(ssm.SHARED) and all(len(v) == 64 for v in d.values())
    for name in ("validate.py", "diffengine.py", "verifier.py", "registry.py", "obligations.py"):
        assert any(rel.endswith(name) for rel in ssm.SHARED), name


def test_before_the_freeze_the_check_passes_and_says_nothing_is_frozen(tmp_path: Path) -> None:
    report = ssm.check(lock=tmp_path / "absent.json")
    assert report == {
        "ok": True,
        "frozen": False,
        "note": "no Study 1 lock yet (it is written at G3)",
    }


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for rel in ssm.SHARED:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, root / rel)
    (root / "config").mkdir()
    for args in (
        ["init", "-q"],
        ["config", "user.email", "ci@example.invalid"],
        ["config", "user.name", "ci"],
        ["add", "-A"],
        ["commit", "-q", "-m", "study 1"],
        ["tag", "study1-build"],
    ):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    return root


def test_after_the_freeze_any_byte_change_fails_and_names_the_file(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    lock = root / "config" / "study_shared_modules.lock.json"
    body = ssm.write("study1-build", lock=lock, root=root)
    assert body["tag"] == "study1-build" and set(body["files"]) == set(ssm.SHARED)
    assert ssm.check(lock=lock, root=root)["ok"] is True
    target = root / "src/scenelab/verify_v2/registry.py"
    target.write_bytes(target.read_bytes() + b"\n# a tweak\n")
    report = ssm.check(lock=lock, root=root)
    assert report["ok"] is False and report["changed"] == ["src/scenelab/verify_v2/registry.py"]
    # Line endings alone are not a change (a Windows checkout of the tagged commit).
    target.write_bytes(
        (REPO / "src/scenelab/verify_v2/registry.py").read_bytes().replace(b"\n", b"\r\n")
    )
    assert ssm.check(lock=lock, root=root)["ok"] is True
    assert json.loads(lock.read_text())["revision"]


def test_the_lock_is_written_only_at_the_tagged_head(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "extra.txt").write_text("x")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "later"], cwd=root, check=True)
    try:
        ssm.write("study1-build", lock=root / "config" / "l.json", root=root)
    except SystemExit as exc:
        assert "not HEAD" in str(exc)
    else:
        raise AssertionError("a lock was written away from the tag")
