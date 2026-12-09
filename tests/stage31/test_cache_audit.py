from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

from scenelab.paths import repo_root

_spec = importlib.util.spec_from_file_location(
    "stage31_cache_audit", repo_root() / "scripts" / "stage31_cache_audit.py"
)
assert _spec is not None and _spec.loader is not None
cache_audit = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cache_audit
_spec.loader.exec_module(cache_audit)


def _bundle(path: Path, record: object) -> None:
    path.mkdir(parents=True)
    summary: dict[str, object] = {"task_id": path.name}
    if record is not None:
        summary["library_cache"] = record
    (path / "summary.json").write_text(json.dumps(summary), encoding="utf-8")


def test_dict_summary_is_one_bundle(tmp_path: Path, capsys) -> None:
    _bundle(tmp_path / "one", {"mode": "off", "hit": False})
    assert cache_audit.audit([tmp_path / "one"]) == 0
    assert capsys.readouterr().out == "one: ok (mode off, hit false)\n"


def test_folder_of_bundles(tmp_path: Path, capsys) -> None:
    _bundle(tmp_path / "a", {"mode": "off", "hit": False})
    _bundle(tmp_path / "b", {"mode": "on", "hit": True})
    assert cache_audit.audit([tmp_path]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "a: ok (mode off, hit false)",
        "b: HIT: not counted",
    ]


def test_runner_list_summary_audits_each_entry(tmp_path: Path, capsys) -> None:
    """The reference runner's top-level summary.json is a list of per-task entries."""
    _bundle(tmp_path / "s31-c8-s11", {"mode": "off", "hit": False})
    _bundle(tmp_path / "s31-c8-s22", {"mode": "on", "hit": True})
    (tmp_path / "summary.json").write_text(
        json.dumps(
            [
                # absolute path from another host's tree: found beside the list by name
                {"task_id": "s31-c8", "seed": 11, "evidence": "/elsewhere/s31-c8-s11"},
                {"task_id": "s31-c8", "seed": 22, "evidence": str(tmp_path / "s31-c8-s22")},
            ]
        ),
        encoding="utf-8",
    )
    assert cache_audit.audit([tmp_path]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "s31-c8-s11: ok (mode off, hit false)",
        "s31-c8-s22: HIT: not counted",
    ]


def test_list_entry_without_bundle_is_not_recorded(tmp_path: Path, capsys) -> None:
    (tmp_path / "summary.json").write_text(
        json.dumps([{"task_id": "s31-c1", "seed": 33, "evidence": None}, "junk"]), encoding="utf-8"
    )
    assert cache_audit.audit([tmp_path]) == 0
    assert capsys.readouterr().out == "s31-c1-s33: NOT RECORDED\n"
