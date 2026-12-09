"""``scripts/editor_hang_scan.py``: a log is a hang only when it stalled at start-up (the suite's build rule) and, for a
test launch, never loaded; a launch that exited on its own is not; copies count once; rates come per window."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
STARTUP = "[MODES] Loading mode Default (0)\nUnloading 55 Unused Serialized files (Serialized files now loaded: 0)\n"
KILLED = "Microsoft.Hosting.Lifetime[0]\n      Application is shutting down...\nIPCStream (Upm-1): failed\n"


def _script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "editor_hang_scan", REPO / "scripts" / "editor_hang_scan.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _log(root: Path, job: str, name: str, text: str, when: datetime) -> None:
    path = root / job / name
    path.parent.mkdir(parents=True, exist_ok=True)
    # each job's log starts with its own line, so only a copy ("e-copy") has the same bytes as another
    path.write_text(f"job {job.split('-')[0]}\n" + text, encoding="utf-8")
    os.utime(path, (when.timestamp(), when.timestamp()))


def test_the_scan_counts_start_up_stalls_by_type_and_window(tmp_path: Path, capsys: Any) -> None:
    before, after = datetime(2026, 10, 20, 10), datetime(2026, 10, 23, 10)
    _log(tmp_path, "a", "editor.log", STARTUP + "built\nChecking for leaked weakptr\n", before)
    _log(tmp_path, "b", "editmode.log", STARTUP + KILLED, before)  # an EditMode hang
    _log(tmp_path, "c", "playmode.log", STARTUP + "[Project] Loading completed\n" + KILLED, after)
    _log(
        tmp_path, "d", "playmode.log", STARTUP + "Scripts have compiler errors.\n", after
    )  # exited
    _log(tmp_path, "e", "editor.log", STARTUP + KILLED, after)  # a build hang
    _log(tmp_path, "e-copy", "editor.log", STARTUP + KILLED, after)  # the same bytes: counted once
    out = tmp_path / "out" / "summary.json"
    _script().main(
        [
            "--root",
            str(tmp_path),
            "--since",
            "2026-10-16",
            "--onset",
            "2026-10-22T12:00",
            "--out",
            str(out),
        ]
    )
    capsys.readouterr()
    summary = json.loads(out.read_text(encoding="utf-8"))
    assert summary["unique_logs"] == 5
    assert [(h["type"], h["mtime"][:10]) for h in summary["hangs"]] == [
        ("editmode", "2026-10-20"),
        ("build", "2026-10-23"),
    ]
    rates = summary["hang_rates"]
    assert (rates["before"]["all"]["k"], rates["before"]["all"]["n"]) == (1, 2)
    assert (rates["after"]["all"]["k"], rates["after"]["all"]["n"]) == (1, 3)
    assert rates["after"]["playmode"]["k"] == 0  # loaded, then killed: not a start-up hang
    assert summary["by_type"]["playmode"] == {"abnormal_other": 2}
    low, high = rates["after"]["all"]["exact95"]
    assert 0 < low < 1 / 3 < high < 1
