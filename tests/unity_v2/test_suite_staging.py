"""S3-B26: the suite's ``--stage`` and ``--stage-hashes`` options, with the Unity launches replaced by fakes.

Tier 2 bytes (A02) are copied into the disposable workspace against the operator's hash record, the editor imports them once in a launch of its own, and the spec the build receives pins the hash of that staged workspace
(not the template's), so that the build's template check passes while the template itself stays untouched. A hash record the staged bytes do not match stops the run before any launch. Nothing here starts an editor.
"""

from __future__ import annotations

import hashlib
import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from scenelab.workers.runtime import template_sha256

REPO = Path(__file__).resolve().parents[2]
SUITE = REPO / "scripts" / "unity_v2_suite.py"


def _template(tmp_path: Path) -> tuple[Path, Path]:
    template = tmp_path / "template"
    (template / "Assets").mkdir(parents=True)
    (template / "Assets" / "a.txt").write_text("a", encoding="utf-8")
    (template / "ProjectSettings").mkdir()
    (template / "ProjectSettings" / "p.asset").write_text("p", encoding="utf-8")
    (template / "Packages").mkdir()
    lock_file = template / "Packages" / "packages-lock.json"
    lock_file.write_text("{}", encoding="utf-8")
    lock = json.loads((REPO / "config" / "runtime.lock.json").read_text(encoding="utf-8"))
    lock["packages_lock_sha256"] = hashlib.sha256(lock_file.read_bytes()).hexdigest()
    lock_path = tmp_path / "runtime.lock.json"
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    return template, lock_path


def _package(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "package"
    (source / "Models").mkdir(parents=True)
    (source / "Models" / "Armature.fbx").write_bytes(b"fbx bytes")
    (source / "Models" / "Armature.fbx.meta").write_text("meta", encoding="utf-8")
    record = {
        "Models/Armature.fbx": hashlib.sha256(b"fbx bytes").hexdigest(),
        "Models/Armature.fbx.meta": hashlib.sha256(b"meta").hexdigest(),
    }
    record_path = tmp_path / "package.hashes.json"
    record_path.write_text(json.dumps(record), encoding="utf-8")
    return source, record_path


def _run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str
) -> tuple[int, Path, list[dict[str, Any]]]:
    main = runpy.run_path(str(SUITE))["main"]
    suite_globals = main.__globals__
    template, lock_path = _template(tmp_path)
    launches: list[dict[str, Any]] = []

    class Verified:
        valid = True
        runtime_lock_sha256 = "f" * 64
        checks: list[Any] = []

    def fake_run_stage(
        lock: Any,
        workspace: Any,
        stage: str,
        args: list[str],
        timeout_s: float = 0.0,
        cancel_check: Any = None,  # the real run_stage's; the suite passes the load watchdog
    ) -> Any:
        spec = json.loads(workspace.spec_path.read_text(encoding="utf-8"))
        launches.append(
            {
                "stage": stage,
                "pinned": spec["template_ref"]["template_sha256"],
                "workspace_hash": template_sha256(workspace.root),
                "staged_present": (
                    workspace.root / "Assets" / "Catalogue" / "A02" / "Models" / "Armature.fbx"
                ).is_file(),
            }
        )
        if (
            stage == "import"
        ):  # the editor adds a library file the template hash does not cover, and rewrites a meta file
            (workspace.root / "Library").mkdir(exist_ok=True)
            meta = workspace.root / "Assets" / "Catalogue" / "A02" / "Models" / "Armature.fbx.meta"
            meta.write_text("meta rewritten by the editor", encoding="utf-8")
        if stage == "build":
            (workspace.out / "build_receipt.json").write_text(
                json.dumps({"success": True}), encoding="utf-8"
            )

        class Result:
            exit_code = 0

        return Result()

    monkeypatch.setitem(suite_globals, "verify_runtime", lambda lock: Verified())
    monkeypatch.setitem(suite_globals, "var_dir", lambda: tmp_path / "var")
    monkeypatch.setattr(suite_globals["unity_cli"], "run_stage", fake_run_stage)
    spec = REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"
    catalogue = REPO / "fixtures" / "v2" / "catalogues" / "apartment_dev.json"
    out = tmp_path / "out"
    code = main(
        [
            "--spec", str(spec), "--catalogue", str(catalogue), "--out", str(out),
            "--template", str(template), "--runtime-lock", str(lock_path), *extra,
        ]
    )  # fmt: skip
    return code, out, launches


def test_staged_bytes_are_imported_once_and_the_spec_pins_the_staged_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    source, record = _package(tmp_path)
    _, out, launches = _run(
        tmp_path,
        monkeypatch,
        "--stage",
        f"{source}=Assets/Catalogue/A02",
        "--stage-hashes",
        str(record),
    )
    capsys.readouterr()
    assert [launch["stage"] for launch in launches[:3]] == ["import", "build", "editmode"]
    assert all(launch["staged_present"] for launch in launches)
    build = launches[1]
    # the build's spec pins the workspace as the editor left it after importing, which is not the template's hash
    assert build["pinned"] == build["workspace_hash"]
    assert build["pinned"] != template_sha256(tmp_path / "template")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["staged"]["Assets/Catalogue/A02"]["files"] == 2
    assert summary["staged"]["Assets/Catalogue/A02"]["hash_record_checked"] is True
    assert summary["template_sha256"] == build["pinned"]
    # nothing reached the template
    assert not (tmp_path / "template" / "Assets" / "Catalogue").exists()


def test_a_wrong_hash_record_stops_the_run_before_any_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    source, record = _package(tmp_path)
    broken = json.loads(record.read_text(encoding="utf-8"))
    broken["Models/Armature.fbx"] = "0" * 64
    record.write_text(json.dumps(broken), encoding="utf-8")
    code, _, launches = _run(
        tmp_path,
        monkeypatch,
        "--stage",
        f"{source}=Assets/Catalogue/A02",
        "--stage-hashes",
        str(record),
    )
    assert code == 2 and launches == []
    assert "differs from the hash record" in capsys.readouterr().out


def test_without_staging_there_is_no_import_launch_and_the_template_hash_is_the_templates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    _, out, launches = _run(tmp_path, monkeypatch)
    capsys.readouterr()
    assert [launch["stage"] for launch in launches] == ["build", "editmode"]
    assert launches[0]["pinned"] == template_sha256(tmp_path / "template")
    assert json.loads((out / "summary.json").read_text(encoding="utf-8"))["staged"] == {}
