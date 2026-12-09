"""The suite's keyed shader-cache store (S3-B32's shader-complete half), with the Unity launches replaced by fakes.

The first passing job of a key publishes the cache its launches compiled; the next job of the key is seeded with it before
its first launch; another catalogue is another key; a broken entry, a refused store or ``--library-seed`` leaves the job
unseeded and never fails it; ``--shader-cache off`` neither reads nor writes the store. Nothing here starts an editor.
"""

from __future__ import annotations

import json
import os
import runpy
from pathlib import Path
from typing import Any

import pytest

from tests.unity_v2.test_suite_staging import REPO, SUITE, _template

APARTMENT_CAT = REPO / "fixtures" / "v2" / "catalogues" / "apartment_dev.json"
YARD_CAT = REPO / "fixtures" / "v2" / "catalogues" / "street_yard_dev.json"


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    *extra: str,
    catalogue: Path = APARTMENT_CAT,
    passes: bool = True,
) -> tuple[int, dict[str, Any], list[dict[str, Any]]]:
    main = runpy.run_path(str(SUITE))["main"]
    suite_globals = main.__globals__
    template = tmp_path / "template"
    if template.exists():
        lock_path = tmp_path / "runtime.lock.json"
    else:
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
            }
        )
        # the editor compiles what it renders with and caches it in the workspace's Library
        variant = library / "ShaderCache" / "shader" / f"{stage}0000" / "00" / "v.bin"
        variant.parent.mkdir(parents=True, exist_ok=True)
        variant.write_bytes(stage.encode())
        (library / "ShaderCache.db").write_bytes(b"db after " + stage.encode())
        if stage == "build":
            (workspace.out / "build_receipt.json").write_text(
                json.dumps({"success": True}), encoding="utf-8"
            )
            (workspace.out / "dto_roundtrip.json").write_bytes(workspace.spec_path.read_bytes())

        class Result:
            exit_code = 0

        return Result()

    monkeypatch.setitem(suite_globals, "verify_runtime", lambda lock: Verified())
    monkeypatch.setitem(suite_globals, "var_dir", lambda: tmp_path / "var")
    monkeypatch.setitem(
        suite_globals,
        "check_suite",
        lambda xml, required: {"passed": passes, "executed": 1, "failed": [], "missing": []},
    )
    monkeypatch.setattr(suite_globals["unity_cli"], "run_stage", fake_run_stage)
    out = tmp_path / "out" / name
    code = main(
        [
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"),
            "--catalogue", str(catalogue), "--out", str(out), "--template", str(template),
            "--runtime-lock", str(lock_path), *extra,
        ]
    )  # fmt: skip
    return code, json.loads((out / "summary.json").read_text(encoding="utf-8")), launches


def test_the_first_job_of_a_key_publishes_and_the_next_is_seeded_before_its_first_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, first, launches = _run(tmp_path, monkeypatch, "first")
    assert code == 0
    cache = first["shader_cache"]
    assert (cache["mode"], cache["seeded"], cache["reason"]) == (
        "auto",
        False,
        "no entry for the key",
    )
    assert cache["published"] is True and cache["files"] == 3  # two variants and the db
    assert launches[0]["library"] == []  # nothing to seed from yet
    code, second, launches = _run(tmp_path, monkeypatch, "second")
    assert code == 0
    cache2 = second["shader_cache"]
    assert cache2["seeded"] is True and cache2["reason"] == "hit"
    assert cache2["key_id"] == cache["key_id"] and cache2["cache_sha256"] == cache["cache_sha256"]
    assert "published" not in cache2  # an entry is built once
    # the build launch already finds the first job's variants
    assert "ShaderCache/shader/build0000/00/v.bin" in launches[0]["library"]


def test_another_catalogue_is_another_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "apartment")
    _, other, launches = _run(tmp_path, monkeypatch, "yard", catalogue=YARD_CAT)
    assert other["shader_cache"]["key_id"] != first["shader_cache"]["key_id"]
    assert other["shader_cache"]["seeded"] is False and launches[0]["library"] == []


def test_a_job_that_did_not_pass_publishes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, summary, _ = _run(tmp_path, monkeypatch, "failing", passes=False)
    cache = summary["shader_cache"]
    assert cache["published"] is False and cache["publish_reason"] == "the job did not pass"
    assert not any(Path(cache["store"]).iterdir())


def test_a_broken_entry_leaves_the_job_unseeded_and_never_fails_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "first")
    entry = Path(first["shader_cache"]["store"]) / first["shader_cache"]["key_id"]
    db = entry / "ShaderCache.db"
    os.chmod(entry, 0o755)
    os.chmod(db, 0o644)
    db.write_bytes(b"truncated")
    code, summary, launches = _run(tmp_path, monkeypatch, "after-damage")
    assert code == 0 and launches[0]["library"] == []
    cache = summary["shader_cache"]
    assert cache["seeded"] is False and "do not match its manifest" in cache["reason"]
    assert "published" not in cache  # the damaged entry is left for a person, not replaced


def test_a_store_that_cannot_be_written_never_fails_the_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("a file where the store should be", encoding="utf-8")
    code, summary, _ = _run(tmp_path, monkeypatch, "blocked", "--shader-cache-store", str(blocked))
    assert code == 0
    cache = summary["shader_cache"]
    assert cache["seeded"] is False and cache["published"] is False


def test_off_and_library_seed_leave_the_store_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, off, _ = _run(tmp_path, monkeypatch, "off", "--shader-cache", "off")
    assert off["shader_cache"] == {"mode": "off", "seeded": False}
    seed = tmp_path / "seed" / "ShaderCache"
    seed.mkdir(parents=True)
    (seed / "x.bin").write_bytes(b"x")
    _, trial, _ = _run(tmp_path, monkeypatch, "trial", "--library-seed", f"{seed}=ShaderCache")
    assert trial["shader_cache"]["reason"] == "--library-seed given: the store is not used"
    store = Path(os.environ["SCENELAB_SHADER_CACHE_STORE"])
    assert not any(store.iterdir())  # neither run published


# --- --shader-cache locked: the campaign mode (the stage 3 runtime lock pins the cache) ----------------------------
def _write_lock_v2(tmp_path: Path, pins: list[dict[str, Any]]) -> Path:
    """A stage 3 runtime lock built from the test's stage 2 lock (worker facts) with the given pins."""
    v1 = json.loads((tmp_path / "runtime.lock.json").read_text(encoding="utf-8"))
    facts = {
        k: v1[k]
        for k in (
            "editor_version", "editor_path", "editor_sha256", "host_os", "gpu_name", "gpu_driver_version",
            "graphics_api", "urp_version", "test_framework_version", "packages_lock_sha256", "render_mode",
            "licence_mode", "concurrent_worker_allowance",
        )
    }  # fmt: skip
    lock = {**facts, "template_sha256": "a" * 64, "gate": "G3", "shader_caches": pins}
    path = tmp_path / "runtime.v2.lock.json"
    path.write_text(json.dumps(lock), encoding="utf-8")
    return path


def _pin_of(summary: dict[str, Any]) -> dict[str, Any]:
    cache = summary["shader_cache"]
    return {"key_id": cache["key_id"], "key": cache["key"], "cache_sha256": cache["cache_sha256"]}


def _locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, lock: Path, *extra: str
) -> Any:
    return _run(
        tmp_path,
        monkeypatch,
        name,
        "--shader-cache",
        "locked",
        "--runtime-v2-lock",
        str(lock),
        *extra,
    )


def test_a_locked_job_is_seeded_from_its_pinned_cache_and_publishes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "build-the-cache")  # auto: publishes the key's entry
    lock = _write_lock_v2(tmp_path, [_pin_of(first)])
    store = Path(first["shader_cache"]["store"])
    before = sorted(p.name for p in store.iterdir())
    code, summary, launches = _locked(tmp_path, monkeypatch, "campaign-job", lock)
    assert code == 0
    cache = summary["shader_cache"]
    assert (cache["mode"], cache["seeded"], cache["reason"]) == ("locked", True, "pinned hit")
    assert (
        cache["cache_sha256"]
        == cache["pinned_cache_sha256"]
        == first["shader_cache"]["cache_sha256"]
    )
    assert "published" not in cache and sorted(p.name for p in store.iterdir()) == before
    assert "ShaderCache/shader/build0000/00/v.bin" in launches[0]["library"]


def test_a_locked_job_with_no_entry_for_its_pin_raises_attention_before_any_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "build-the-cache")
    lock = _write_lock_v2(tmp_path, [_pin_of(first)])
    other_store = tmp_path / "empty-store"  # the pinned entry is not where the job looks
    code, summary, launches = _locked(
        tmp_path, monkeypatch, "campaign-job", lock, "--shader-cache-store", str(other_store)
    )
    assert code == 3 and launches == []
    assert "is not usable: no entry for the key" in summary["attention"]
    assert summary["passed"] is False and not other_store.exists()  # and nothing was published


def test_a_locked_job_whose_pinned_entry_is_damaged_raises_attention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "build-the-cache")
    lock = _write_lock_v2(tmp_path, [_pin_of(first)])
    entry = Path(first["shader_cache"]["store"]) / first["shader_cache"]["key_id"]
    os.chmod(entry, 0o755)
    os.chmod(entry / "ShaderCache.db", 0o644)
    (entry / "ShaderCache.db").write_bytes(b"truncated")
    code, summary, launches = _locked(tmp_path, monkeypatch, "campaign-job", lock)
    assert code == 3 and launches == []
    assert "do not match its manifest" in summary["attention"]


def test_a_locked_job_whose_key_has_no_pin_raises_attention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, first, _ = _run(tmp_path, monkeypatch, "build-the-cache")  # an apartment entry and pin
    lock = _write_lock_v2(tmp_path, [_pin_of(first)])
    code, summary, launches = _run(
        tmp_path, monkeypatch, "yard-job", "--shader-cache", "locked", "--runtime-v2-lock", str(lock),
        catalogue=YARD_CAT,
    )  # fmt: skip
    assert code == 3 and launches == []
    assert "pins no shader cache for key" in summary["attention"]


def test_a_locked_job_without_a_usable_lock_or_a_matching_worker_raises_attention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(tmp_path, monkeypatch, "set-up")  # writes the template and the stage 2 lock
    code, summary, launches = _locked(tmp_path, monkeypatch, "no-lock", tmp_path / "missing.json")
    assert code == 3 and launches == [] and "no usable stage 3 runtime lock" in summary["attention"]
    lock = _write_lock_v2(tmp_path, [])
    main = runpy.run_path(str(SUITE))["main"]

    class Mismatch:
        valid = False
        runtime_lock_sha256 = "f" * 64
        checks = [type("Check", (), {"name": "editor_sha256", "passed": False})()]

    out = tmp_path / "out" / "mismatch"
    monkeypatch.setitem(main.__globals__, "verify_runtime", lambda lock: Mismatch())
    monkeypatch.setitem(main.__globals__, "var_dir", lambda: tmp_path / "var")
    code = main(
        [
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"),
            "--catalogue", str(APARTMENT_CAT), "--out", str(out), "--template", str(tmp_path / "template"),
            "--runtime-lock", str(tmp_path / "runtime.lock.json"),
            "--shader-cache", "locked", "--runtime-v2-lock", str(lock),
        ]
    )  # fmt: skip
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert code == 3 and "does not match the stage 3 runtime lock" in summary["attention"]
    assert "editor_sha256" in summary["attention"]


def test_library_seed_is_refused_in_a_locked_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(tmp_path, monkeypatch, "set-up")
    lock = _write_lock_v2(tmp_path, [])
    main = runpy.run_path(str(SUITE))["main"]
    seed = tmp_path / "seed"
    seed.mkdir()
    code = main(
        [
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"),
            "--catalogue", str(APARTMENT_CAT), "--out", str(tmp_path / "out" / "trial"),
            "--template", str(tmp_path / "template"), "--runtime-lock", str(tmp_path / "runtime.lock.json"),
            "--shader-cache", "locked", "--runtime-v2-lock", str(lock), "--library-seed", f"{seed}=ShaderCache",
        ]
    )  # fmt: skip
    assert code == 2
