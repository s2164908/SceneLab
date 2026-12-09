"""The small set of the pilot's evidence, copied to two disks (S3-B11, F1).

Every test works on made-up directories. The sentinel in ``test_a_record_never_carries_what_a_file_says``
stands for a held-out outcome: the pilot is blind, so no record, manifest, hash list or log may ever
carry what a file says.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import pytest

from scenelab.cli import main as cli_main
from scenelab.ops import smallset as s

SENTINEL = "SENTINEL-OUTCOME-9f3a41"


def _tree(root: Path, files: Mapping[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _evidence(root: Path) -> Path:
    _tree(
        root,
        {
            "ledger.jsonl": f'{{"row": 1, "note": "{SENTINEL}"}}\n',
            "runs.csv": "a,b\n1,2\n",
            "summary.json": "{}",
            "summary.md": "# summary\n",
            "benchmark.log": "log\n",
            "notes.txt": "not part of the small set",
            "store/cas/ab/abcdef": "the content-addressed store is not copied",
            "workspaces/run-1/job-a1/gate_report.json": f'{{"verdict": "{SENTINEL}"}}',
            "workspaces/run-1/job-a1/telemetry.csv": "t,x\n0,1\n",
            "workspaces/run-1/job-a1/editmode.xml": "<r/>",
            "workspaces/run-1/job-a1/editor.log": "x" * 5000,
            "workspaces/run-1/job-a1/frames/frames.json": "[]",
            "workspaces/run-1/job-a1/frames/chase_t0.png": "png-bytes",
            "workspaces/run-1/job-a1/frames/chase_t0.exr": "exr-bytes",
        },
    )
    return root


def _options(tmp_path: Path, root: Path, **extra: object) -> s.SmallSetOptions:
    return s.SmallSetOptions(
        dest=tmp_path / "mirror",
        system_dest=tmp_path / "system",
        roots={"pilot": root},
        require_other_device=False,  # one temporary directory is one device
        **extra,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "bad", ["noequals", "=p", "a/b=p", "..=p", "postgres=/x", "small-sets=/x", "x="]
)
def test_a_small_set_name_cannot_escape_the_copies(bad: str) -> None:
    with pytest.raises(ValueError):
        s.parse_small_sets([bad])
    with pytest.raises(ValueError, match="twice"):
        s.parse_small_sets(["a=/x", "a=/y"])


def test_the_small_set_is_chosen_by_name_and_suffix_alone(tmp_path: Path) -> None:
    root = _evidence(tmp_path / "raw")
    _tree(root, {"workspaces/run-1/job-a1/UPPER.JSON": "{}"})
    assert s.small_files(root) == [
        "benchmark.log",
        "ledger.jsonl",
        "runs.csv",
        "summary.json",
        "summary.md",
        "workspaces/run-1/job-a1/UPPER.JSON",
        "workspaces/run-1/job-a1/editmode.xml",
        "workspaces/run-1/job-a1/frames/frames.json",
        "workspaces/run-1/job-a1/gate_report.json",
        "workspaces/run-1/job-a1/telemetry.csv",
    ]
    assert s.small_files(tmp_path / "missing") == []


def test_unchanged_files_keep_their_hash_and_are_not_read_again(tmp_path: Path) -> None:
    root = _evidence(tmp_path / "raw")
    read: list[str] = []

    def counting(path: Path) -> str:
        read.append(path.name)
        return s.sha256_file(path)

    first, stats = s.hash_workspaces(root, {}, hasher=counting)
    assert stats["files"] == stats["hashed"] == len(first) == 7 and stats["reused"] == 0
    read.clear()
    again, stats = s.hash_workspaces(root, first, hasher=counting)
    assert read == [] and stats["reused"] == 7 and again == first
    (root / "workspaces/run-1/job-a1/telemetry.csv").write_text(
        "t,x\n0,2\n99,99\n", encoding="utf-8"
    )
    third, stats = s.hash_workspaces(root, again, hasher=counting)
    assert read == ["telemetry.csv"] and stats["hashed"] == 1
    assert (
        third["workspaces/run-1/job-a1/telemetry.csv"]["sha256"]
        != again["workspaces/run-1/job-a1/telemetry.csv"]["sha256"]
    )


def test_a_run_copies_the_small_set_to_both_places_and_lists_every_workspace_file(
    tmp_path: Path,
) -> None:
    root = _evidence(tmp_path / "raw")
    options = _options(tmp_path, root)
    record = s.small_set_run(options)

    assert record["ok"] is True
    one = record["sets"]["pilot"]
    assert one["small_files"] == 9 and one["hash_list"]["listed"] == 7
    assert one["hash_list"]["hashed"] == 7 and one["hash_list"]["changes"] == 0
    for where in ("mirror", "system"):
        copy = s.copy_dirs(options, "pilot")[where]
        assert (copy / "ledger.jsonl").read_bytes() == (root / "ledger.jsonl").read_bytes()
        assert (copy / "workspaces/run-1/job-a1/gate_report.json").is_file()
        assert not (copy / "workspaces/run-1/job-a1/editor.log").exists()
        assert not (copy / "workspaces/run-1/job-a1/frames/chase_t0.png").exists()
        assert not (copy / "notes.txt").exists() and not (copy / "store").exists()
        listed = s.read_hash_list(copy / s.HASH_LIST)
        assert "workspaces/run-1/job-a1/editor.log" in listed  # every file is listed, copied or not
        assert one["copies"][where]["copied"] == 9
    manifests = [
        json.loads((d / s.MANIFEST).read_text())["files"]
        for d in s.copy_dirs(options, "pilot").values()
    ]
    assert manifests[0] == manifests[1]
    for directory in (options.dest, options.system_dest):  # a log line in both places
        assert (
            json.loads((directory / "mirror-log.jsonl").read_text().splitlines()[-1])["event"]
            == "small_set_run"
        )


def test_the_next_night_copies_only_what_changed_and_never_deletes(tmp_path: Path) -> None:
    root = _evidence(tmp_path / "raw")
    options = _options(tmp_path, root)
    s.small_set_run(options)
    quiet = s.small_set_run(options)["sets"]["pilot"]
    assert all(c["copied"] == 0 and c["skipped"] == 9 for c in quiet["copies"].values())
    assert quiet["hash_list"]["hashed"] == 0 and quiet["hash_list"]["reused"] == 7

    (root / "ledger.jsonl").write_text("longer ledger now\n" * 3, encoding="utf-8")  # appended to
    _tree(root, {"workspaces/run-2/job-a1/gate_report.json": "{}"})
    (root / "workspaces/run-1/job-a1/telemetry.csv").unlink()  # lost from the source
    (root / "workspaces/run-1/job-a1/editor.log").write_text(
        "rewritten", encoding="utf-8"
    )  # changed
    night = s.small_set_run(options)["sets"]["pilot"]

    assert night["hash_list"]["changes"] == 2  # one missing, one changed; the new file is no event
    for where, copy in s.copy_dirs(options, "pilot").items():
        assert (copy / "ledger.jsonl").read_text() == "longer ledger now\n" * 3
        assert (copy / "workspaces/run-2/job-a1/gate_report.json").is_file()
        assert (copy / "workspaces/run-1/job-a1/telemetry.csv").is_file()  # still there
        events = [json.loads(x) for x in (copy / s.CHANGES).read_text().splitlines()]
        assert sorted((e["event"], e["path"].rsplit("/", 1)[1]) for e in events) == [
            ("changed", "editor.log"),
            ("missing", "telemetry.csv"),
        ]
        assert night["copies"][where]["copied"] == 2  # the ledger and the new record
        listed = s.read_hash_list(copy / s.HASH_LIST)
        assert listed["workspaces/run-1/job-a1/telemetry.csv"]["missing"] is True
    again = s.small_set_run(options)["sets"]["pilot"]
    assert again["hash_list"]["changes"] == 0  # a lost file is reported once


def test_the_system_copy_must_be_on_another_device_than_the_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _evidence(tmp_path / "raw")
    options = _options(tmp_path, root)
    options.require_other_device = True
    monkeypatch.setattr(s, "device_of", lambda path: 7)  # everything on one device
    record = s.small_set_run(options)
    assert record["ok"] is False and "same device" in record["sets"]["pilot"]["error"]
    assert (
        not (tmp_path / "system" / "pilot").exists()
        and not (tmp_path / "mirror").joinpath("small-sets").exists()
    )

    monkeypatch.setattr(s, "device_of", lambda path: 7 if "raw" in path.parts else 9)
    assert s.small_set_run(options)["ok"] is True


def test_a_missing_source_is_recorded_and_the_others_still_copy(tmp_path: Path) -> None:
    options = _options(tmp_path, _evidence(tmp_path / "raw"))
    options.roots["gone"] = tmp_path / "nope"
    record = s.small_set_run(options)
    assert record["ok"] is False and record["sets"]["gone"]["error"] == "source missing"
    assert record["sets"]["pilot"]["ok"] is True


def test_a_record_never_carries_what_a_file_says(tmp_path: Path) -> None:
    root = _evidence(tmp_path / "raw")
    options = _options(tmp_path, root)
    run = s.small_set_run(options)
    restore = s.restore_test(options, "pilot", tmp_path / "restore")
    assert run["ok"] and restore["ok"]
    assert SENTINEL not in json.dumps(run) and SENTINEL not in json.dumps(restore)
    for directory in (options.dest, options.system_dest):
        for meta in ("mirror-log.jsonl",):
            assert SENTINEL not in (directory / meta).read_text()
    for copy in s.copy_dirs(options, "pilot").values():
        for meta in (s.MANIFEST, s.HASH_LIST):
            assert SENTINEL not in (copy / meta).read_text()
        # The evidence files themselves are copied as they are, which is the point.
        assert SENTINEL in (copy / "ledger.jsonl").read_text()


def test_the_restore_test_passes_by_hash_and_catches_a_damaged_copy(tmp_path: Path) -> None:
    root = _evidence(tmp_path / "raw")
    options = _options(tmp_path, root)
    s.small_set_run(options)

    good = s.restore_test(options, "pilot", tmp_path / "restore")
    assert good["ok"] is True and good["copies_agree"] is True
    for result in good["copies"].values():
        assert result["byte_identical"] and result["manifest_mismatches"] == []
        assert result["hash_list_mismatches"] == [] and result["manifest_files"] == 9
        assert Path(result["restored_to"]).is_relative_to(tmp_path / "restore")

    damaged = s.copy_dirs(options, "pilot")["system"] / "workspaces/run-1/job-a1/gate_report.json"
    damaged.write_bytes(b"flipped")
    bad = s.restore_test(options, "pilot", tmp_path / "restore2")
    assert bad["ok"] is False
    assert bad["copies"]["mirror"]["ok"] is True
    system = bad["copies"]["system"]
    assert system["ok"] is False
    assert system["manifest_mismatches"] == ["workspaces/run-1/job-a1/gate_report.json"]
    assert system["hash_list_mismatches"] == ["workspaces/run-1/job-a1/gate_report.json"]

    empty = s.restore_test(options, "unknown", tmp_path / "restore3")
    assert empty["ok"] is False and all(
        "no manifest" in c["error"] for c in empty["copies"].values()
    )


def test_a_file_that_changes_while_it_is_read_is_copied_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = tmp_path / "ledger.jsonl", tmp_path / "copy" / "ledger.jsonl"
    source.write_text("one\n", encoding="utf-8")
    real = s.hashlib.sha256
    calls = {"n": 0}

    def appending(*args: object, **kwargs: object):
        calls["n"] += 1
        if calls["n"] == 1:  # the pilot appends a row during the first copy
            with source.open("a", encoding="utf-8") as handle:
                handle.write("two\n")
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(s.hashlib, "sha256", appending)
    size, _mtime, digest, stable = s.copy_by_path(source, target)
    assert stable is True and calls["n"] == 2
    assert target.read_text() == "one\ntwo\n" and size == len("one\ntwo\n")
    assert digest == real(b"one\ntwo\n").hexdigest()
    assert not list(target.parent.glob(".part-*"))


def test_the_command_copies_small_sets_without_a_mirror_source_and_restores_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _evidence(tmp_path / "raw")
    monkeypatch.setattr(s, "device_of", lambda path: 7 if "raw" in path.parts else 9)
    common = ["--dest", str(tmp_path / "mirror"), "--system-dest", str(tmp_path / "system")]
    code = cli_main(["mirror", "run", *common, "--small-set", f"pilot={root}"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["small_sets"]["pilot"]["ok"] is True and out["ok"] is True

    code = cli_main(["mirror", "small-set-restore-test", *common, "--name", "pilot"])
    restored = json.loads(capsys.readouterr().out)
    assert code == 0 and restored["ok"] is True
    assert cli_main(["mirror", "small-set-restore-test", *common]) != 0  # a name is needed
    capsys.readouterr()
    assert cli_main(["mirror", "run", *common]) != 0  # and a source or a small set
