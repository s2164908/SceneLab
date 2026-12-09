"""The suite's ``--library-seed`` (lane C, 23 Oct: a trial of S3-B32's warm snapshot), with the Unity launches replaced by fakes.

A seeded directory or file is in the fresh workspace's ``Library`` before the first launch, the template and the hash the spec pins
are untouched (``Library`` is outside the template hash), the summary lists what was seeded, and a seed that does not exist or points
outside ``Library`` stops the run before any launch. Nothing here starts an editor.
"""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from scenelab.workers.runtime import template_sha256
from tests.unity_v2.test_suite_staging import REPO, SUITE, _template


def _run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extra: str
) -> tuple[int, Path, Path, list[dict[str, Any]]]:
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
        library = workspace.root / "Library"
        launches.append(
            {
                "stage": stage,
                "library": sorted(
                    str(p.relative_to(library)) for p in library.rglob("*") if p.is_file()
                )
                if library.is_dir()
                else [],
                "pinned": json.loads(workspace.spec_path.read_text(encoding="utf-8"))[
                    "template_ref"
                ]["template_sha256"],
                "workspace_hash": template_sha256(workspace.root),
            }
        )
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
    out = tmp_path / "out"
    code = main(
        [
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"),
            "--catalogue", str(REPO / "fixtures" / "v2" / "catalogues" / "apartment_dev.json"),
            "--out", str(out), "--template", str(template), "--runtime-lock", str(lock_path), *extra,
        ]
    )  # fmt: skip
    return code, out, template, launches


def test_a_seeded_shader_cache_is_in_the_library_before_the_first_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "seed" / "ShaderCache"
    (cache / "shader" / "Lit9335" / "00").mkdir(parents=True)
    (cache / "shader" / "Lit9335" / "00" / "e909.bin").write_bytes(b"compiled variant")
    db = tmp_path / "seed" / "ShaderCache.db"
    db.write_bytes(b"db")
    code, out, template, launches = _run(
        tmp_path,
        monkeypatch,
        "--library-seed", f"{cache}=ShaderCache",
        "--library-seed", f"{db}=ShaderCache.db",
    )  # fmt: skip
    # the fakes write no test results, so the suite does not pass (exit 1); it ran every launch past the seed check
    assert code == 1 and [launch["stage"] for launch in launches] == ["build", "editmode"]
    first = launches[0]
    assert first["library"] == ["ShaderCache.db", "ShaderCache/shader/Lit9335/00/e909.bin"]
    assert first["workspace_hash"] == template_sha256(template) == first["pinned"]
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["library_seeded"] == ["Library/ShaderCache", "Library/ShaderCache.db"]
    assert not (template / "Library").exists()  # the template is untouched


@pytest.mark.parametrize("seed", ["{missing}=ShaderCache", "{present}=../Assets/x", "{present}="])
def test_a_bad_seed_stops_the_run_before_any_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seed: str
) -> None:
    present = tmp_path / "present"
    present.mkdir()
    value = seed.format(missing=tmp_path / "missing", present=present)
    code, _, _, launches = _run(tmp_path, monkeypatch, "--library-seed", value)
    assert code == 2 and launches == []
