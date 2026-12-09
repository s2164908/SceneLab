from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
from pathlib import Path

import pytest
from scripts.unity_v3_suite import (
    RuntimeSelection,
    _cache_key,
    _clear_shader_cache_target,
    _project_loaded,
    _publish_shader_cache,
    _run_stage,
    _seed_shader_cache,
)

from scenelab.contracts.common import hash_json
from scenelab.stage31.runtime_lock_v3 import SHADER_CATALOGUE_ID
from scenelab.workers.runtime import RuntimeLock, template_sha256


@pytest.fixture(autouse=True)
def _leave_the_tmp_path_deletable(tmp_path: Path):  # type: ignore[no-untyped-def]
    """The suite publishes read-only cache directories; pytest cannot remove those later and they
    pile up under /tmp/pytest-of-<user> (a full /tmp broke integration 2's full suite)."""
    yield
    for directory, _dirs, _files in os.walk(tmp_path):
        os.chmod(directory, 0o755)


def _project(path: Path) -> Path:
    for relative in (
        "Assets/SceneLabV3/placeholder.txt",
        "Packages/packages-lock.json",
        "ProjectSettings/ProjectVersion.txt",
    ):
        target = path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{relative}\n", encoding="utf-8")
    return path


def _runtime(project: Path) -> RuntimeLock:
    return RuntimeLock(
        editor_version="6000.3.25f1",
        editor_path="/opt/Unity/Editor/Unity",
        editor_sha256="a" * 64,
        host_os="Linux",
        gpu_name="Test GPU",
        gpu_driver_version="1.0",
        urp_version="17.3.0",
        test_framework_version="1.6.0",
        packages_lock_sha256="b" * 64,
        template_path=project,
        template_sha256=template_sha256(project),
        render_mode="gpu",
        licence_mode="personal",
        concurrent_worker_allowance=1,
        graphics_api="Vulkan",
    )


def _selection(project: Path) -> RuntimeSelection:
    lock = _runtime(project)
    return RuntimeSelection(
        lock=lock,
        unity=Path(lock.editor_path),
        v3_lock=None,
        verification=None,
        template_sha256=lock.template_sha256,
        packages_lock_sha256=hashlib.sha256(
            (project / "Packages/packages-lock.json").read_bytes()
        ).hexdigest(),
    )


def _args(**updates: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "shader_cache": "auto",
        "shader_cache_store": None,
        "runtime_v3_lock": None,
    }
    values.update(updates)
    return argparse.Namespace(**values)


def test_auto_mode_publishes_then_seeds_the_same_v3_cache(tmp_path: Path) -> None:
    source = _project(tmp_path / "UnityProjectV3")
    selection = _selection(source)
    store = tmp_path / "shader-store"
    (source / "Library" / "ShaderCache").mkdir(parents=True)
    (source / "Library" / "ShaderCache" / "shader.bin").write_bytes(b"compiled")
    (source / "Library" / "ShaderCache.db").write_bytes(b"database")

    published = _publish_shader_cache(
        _args(shader_cache_store=store),
        selection,
        source,
        "test",
    )
    assert published["published"] is True

    destination = _project(tmp_path / "copy" / "UnityProjectV3")
    seeded = _seed_shader_cache(
        _args(shader_cache_store=store),
        selection,
        destination,
    )
    assert seeded["seeded"] is True
    assert (destination / "Library" / "ShaderCache" / "shader.bin").read_bytes() == b"compiled"


def test_auto_mode_missing_cache_is_a_non_failing_compile(tmp_path: Path) -> None:
    project = _project(tmp_path / "UnityProjectV3")
    result = _seed_shader_cache(
        _args(shader_cache_store=tmp_path / "missing"),
        _selection(project),
        project,
    )

    assert result["mode"] == "auto"
    assert result["seeded"] is False
    assert "no entry" in result["reason"]


def test_a_copied_warm_cache_is_cleared_before_the_keyed_seed(tmp_path: Path) -> None:
    project = _project(tmp_path / "copy" / "UnityProjectV3")
    stale = project / "Library" / "ShaderCache" / "stale.bin"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"stale")
    database = project / "Library" / "ShaderCache.db"
    database.write_bytes(b"stale database")

    assert _clear_shader_cache_target(project) == [
        "Library/ShaderCache",
        "Library/ShaderCache.db",
    ]
    assert not stale.exists()
    assert not database.exists()


def test_off_mode_never_reads_or_writes_the_store(tmp_path: Path) -> None:
    project = _project(tmp_path / "UnityProjectV3")

    assert _seed_shader_cache(_args(shader_cache="off"), _selection(project), project) == {
        "mode": "off",
        "seeded": False,
    }
    assert _publish_shader_cache(
        _args(shader_cache="off"), _selection(project), project, "test"
    ) == {"mode": "off", "published": False}


def test_cache_key_is_the_declared_procedural_catalogue(tmp_path: Path) -> None:
    project = _project(tmp_path / "UnityProjectV3")
    key = _cache_key(_selection(project))

    assert key.catalogue_sha256 == hash_json({"catalogue": SHADER_CATALOGUE_ID})
    assert key.template_sha256 == template_sha256(project)


def test_job_deadline_stops_only_its_owned_process_tree(tmp_path: Path) -> None:
    from scripts.unity_v3_suite import LOAD_MARKER

    unity = tmp_path / "job.log"
    script = (
        f"import time; open({str(unity)!r}, 'w').write({LOAD_MARKER!r} + '\\n'); time.sleep(10)"
    )
    result = _run_stage(
        [sys.executable, "-c", script, "-logFile", str(unity)],
        cwd=tmp_path,
        env={},
        log=tmp_path / "job.stdout.log",
        timeout_s=5,
        job_deadline=time.monotonic() + 1.5,
        load_timeout_s=None,
    )

    assert result["stopped"] == "job_timeout"
    assert result["timed_out"] is True
    assert result["seconds"] < 4


def test_a_job_deadline_that_arrives_before_the_project_loaded_is_an_editor_hang(
    tmp_path: Path,
) -> None:
    # The deadline counts from the start of the suite (the build included), so it can arrive before
    # the load watchdog of a slow launch does.  An editor that never loaded the project ran nothing
    # of the candidate: it is the retryable hang, not a functional timeout (s31-d2-3 seed 33).
    result = _run_stage(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        cwd=tmp_path,
        env={},
        log=tmp_path / "job.log",
        timeout_s=5,
        job_deadline=time.monotonic() + 0.4,
        load_timeout_s=60,
    )

    assert result["stopped"] == "editor_hang"
    assert result["seconds"] < 3


def test_load_watchdog_distinguishes_an_editor_hang(tmp_path: Path) -> None:
    log = tmp_path / "launch.log"
    result = _run_stage(
        [sys.executable, "-c", "import time; time.sleep(10)", "-executeMethod", "Build"],
        cwd=tmp_path,
        env={},
        log=log,
        timeout_s=5,
        job_deadline=None,
        load_timeout_s=0.4,
    )

    assert result["stopped"] == "editor_hang"
    assert result["seconds"] < 3


def test_load_marker_is_required_for_test_launches(tmp_path: Path) -> None:
    log = tmp_path / "editmode.log"
    log.write_text("Asset import started\n", encoding="utf-8")
    command = ["Unity", "-runTests", "-testPlatform", "EditMode"]
    assert _project_loaded(log, command) is False
    log.write_text("[Project] Loading completed in 4 seconds\n", encoding="utf-8")
    assert _project_loaded(log, command) is True


def test_load_is_detected_in_unitys_own_log_not_the_empty_stdout_file(tmp_path: Path) -> None:
    from scripts.unity_v3_suite import LOAD_MARKER, _unity_log

    stdout = tmp_path / "playmode.stdout.log"
    stdout.write_text("")
    unity = tmp_path / "playmode.log"
    command = ["unity", "-runTests", "-logFile", str(unity)]
    assert _unity_log(command, stdout) == unity
    assert _project_loaded(stdout, command) is False
    unity.write_text("starting\n")
    assert _project_loaded(stdout, command) is False
    unity.write_text(f"starting\n{LOAD_MARKER}\n")
    assert _project_loaded(stdout, command) is True
    # a command without -logFile falls back to the file it was given
    assert _unity_log(["unity"], stdout) == stdout


def test_run_stage_records_the_time_to_load(tmp_path: Path) -> None:
    from scripts.unity_v3_suite import LOAD_MARKER

    unity = tmp_path / "t.log"
    script = (
        "import sys,time\n"
        f"open({str(unity)!r},'w').write('x\\n')\n"
        "time.sleep(0.8)\n"
        f"open({str(unity)!r},'a').write({LOAD_MARKER!r}+'\\n')\n"
        "time.sleep(0.8)\n"
    )
    result = _run_stage(
        [sys.executable, "-c", script, "-logFile", str(unity)],
        cwd=tmp_path,
        env=dict(__import__("os").environ),
        log=tmp_path / "t.stdout.log",
        timeout_s=30,
        job_deadline=None,
        load_timeout_s=None,
    )
    assert result["exit_code"] == 0
    assert result["load_s"] is not None and 0.5 <= result["load_s"] <= 1.6


def test_a_unity_internal_build_error_is_infrastructure(tmp_path: Path) -> None:
    from scripts.unity_v3_suite import _infra_signature

    log = tmp_path / "build.log"
    log.write_text(
        "compiling\nInternal build system error. Request cancelled while reading the binlog.\n"
    )
    assert _infra_signature(log) == "internal build system error"
    log.write_text("error CS0103: The name 'x' does not exist in the current context\n")
    assert _infra_signature(log) is None
    assert _infra_signature(tmp_path / "missing.log") is None
