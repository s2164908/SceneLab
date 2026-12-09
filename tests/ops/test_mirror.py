"""The evidence mirror and its restore test (S3-B11)."""

from __future__ import annotations

import json
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from scenelab.ops import mirror as m

needs_rsync = pytest.mark.skipif(
    shutil.which("rsync") is None or shutil.which("ionice") is None or sys.platform == "win32",
    reason="the mirror uses rsync and ionice (the Linux worker)",
)


def _tree(root: Path, files: Mapping[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("bad", ["noequals", "=path", "a/b=path", "..=path", "postgres=/x", "x="])
def test_a_source_name_cannot_escape_the_mirror(bad: str) -> None:
    with pytest.raises(ValueError):
        m.parse_sources([bad])
    with pytest.raises(ValueError, match="twice"):
        m.parse_sources(["a=/x", "a=/y"])


def test_rsync_copies_contents_at_idle_priority_and_never_deletes() -> None:
    command = m.rsync_command(Path("/src"), Path("/data/m/src"))
    assert command[:5] == ["ionice", "-c3", "nice", "-n", "19"]
    assert "--delete" not in " ".join(command)
    assert command[-2:] == ["/src/", "/data/m/src/"]
    assert "--exclude=.venv/" in command and "--exclude=Library/" in command


@needs_rsync
def test_a_mirror_run_keeps_what_the_source_later_loses(tmp_path: Path) -> None:
    source, dest = tmp_path / "artifacts", tmp_path / "mirror"
    _tree(
        source,
        {
            "run-01/store/cas/ab": "evidence",
            "run-01/summary.json": "{}",
            ".venv/lib/x.py": "rebuildable",
            "UnityProject/Library/cache": "rebuildable",
        },
    )
    options = m.MirrorOptions(dest=dest, sources={"artifacts": source, "gone": tmp_path / "nope"})
    first = m.mirror_run(options)
    assert first["sources"]["artifacts"]["rc"] == 0
    assert first["sources"]["gone"]["error"] == "source missing" and first["ok"] is False
    assert (dest / "artifacts" / "run-01" / "store" / "cas" / "ab").read_text() == "evidence"
    assert not (dest / "artifacts" / ".venv").exists()
    assert not (dest / "artifacts" / "UnityProject" / "Library").exists()
    shutil.rmtree(source / "run-01" / "store")  # retention, a mistake or a failing disk
    m.mirror_run(m.MirrorOptions(dest=dest, sources={"artifacts": source}))
    assert (dest / "artifacts" / "run-01" / "store" / "cas" / "ab").is_file()
    log = [json.loads(x) for x in (dest / m.LOG_NAME).read_text().splitlines()]
    assert [r["event"] for r in log] == ["mirror_run", "mirror_run"] and log[1]["ok"] is True


def test_the_database_password_reaches_pg_dump_through_its_environment_only(tmp_path: Path) -> None:
    seen: list[tuple[list[str], dict[str, str]]] = []

    def fake(argv: Sequence[str], env: Mapping[str, str] | None) -> tuple[int, str]:
        assert env is not None
        seen.append((list(argv), dict(env)))
        Path(argv[argv.index("--file") + 1]).write_bytes(b"PGDMP")
        return 0, ""

    secret = "s3cret-value"
    options = m.MirrorOptions(
        dest=tmp_path,
        sources={},
        postgres_url=f"postgresql+psycopg://scenelab:{secret}@127.0.0.1:5432/scenelab",
        keep_dumps=2,
        run=fake,
    )
    for _ in range(3):
        result = m.dump_postgres(options)
        assert result["rc"] == 0 and result["bytes"] == 5
    argv, env = seen[0]
    assert secret not in " ".join(argv) and env["PGPASSWORD"] == secret
    assert argv[argv.index("--dbname") + 1] == "scenelab" and "--format=custom" in argv
    assert len(list((tmp_path / "postgres").glob("*.dump"))) <= 2
    assert not list((tmp_path / "postgres").glob("*.partial"))


def test_a_failed_dump_leaves_no_partial_file(tmp_path: Path) -> None:
    def fail(argv: Sequence[str], env: Mapping[str, str] | None) -> tuple[int, str]:
        Path(argv[argv.index("--file") + 1]).write_bytes(b"half")
        return 1, "pg_dump: error: connection refused"

    options = m.MirrorOptions(
        dest=tmp_path, sources={}, postgres_url="postgresql+psycopg://u:p@h:1/d", run=fail
    )
    result = m.dump_postgres(options)
    assert result["rc"] == 1 and "connection refused" in result["error"]
    assert list((tmp_path / "postgres").iterdir()) == []


def test_the_restore_test_restores_byte_for_byte_and_verifies_the_copy(tmp_path: Path) -> None:
    dest = tmp_path / "mirror"
    bundle = dest / "artifacts" / "x2" / "bundles" / "run-1"
    _tree(
        bundle, {"bundle.json": '{"run_id": "run-1"}', "manifests/a.json": "{}", "evidence/f": "x"}
    )
    assert m.find_bundles(dest) == [bundle]
    checked: list[Path] = []

    def verify(path: Path) -> tuple[int, dict[str, Any]]:
        checked.append(path)
        return 0, {"ok": True, "problems": []}

    record = m.restore_test(dest, bundle, tmp_path / "restore", verify)
    assert record["ok"] and record["byte_identical"] and record["files"] == 3
    assert checked and checked[0].is_relative_to(tmp_path / "restore")
    assert record["bundle"] == "artifacts/x2/bundles/run-1"
    with pytest.raises(ValueError, match="not inside the mirror"):
        m.restore_test(dest, tmp_path / "elsewhere", tmp_path / "restore", verify)
    failed = m.restore_test(dest, bundle, tmp_path / "restore2", lambda p: (1, {"ok": False}))
    assert failed["ok"] is False
