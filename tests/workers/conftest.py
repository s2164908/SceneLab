"""Shared fixtures for the T00 launcher tests."""

from __future__ import annotations

import hashlib
import json
import platform

import numpy as np
import OpenEXR
import pytest
from PIL import Image

from tests.workers import support


@pytest.fixture(autouse=True)
def _remove_junctions_after_test(tmp_path):
    """Remove NTFS junctions a test made before pytest deletes the tree.

    A junction whose target is deleted first becomes dangling, and `shutil.rmtree` then fails on
    it with WinError 2, which leaves `garbage-*` directories behind. Removing a junction with
    `os.unlink` deletes only the link, never its target.
    """
    yield
    if support.IS_WINDOWS:
        support.remove_junctions(tmp_path)


@pytest.fixture
def pinned_fixture(tmp_path):
    """Saved fixture template and controlled executable; no installed Unity is accessed."""
    template = tmp_path / "test-template"
    files = {
        "ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.3.999f1\n",
        "Packages/manifest.json": json.dumps(
            {
                "dependencies": {
                    "com.unity.render-pipelines.universal": "99.8.7",
                    "com.unity.test-framework": "99.8.6",
                }
            }
        ),
        "Packages/packages-lock.json": json.dumps(
            {
                "dependencies": {
                    "com.unity.render-pipelines.universal": {
                        "version": "99.8.7",
                        "source": "registry",
                        "depth": 0,
                        "dependencies": {},
                    },
                    "com.unity.test-framework": {
                        "version": "99.8.6",
                        "source": "registry",
                        "depth": 0,
                        "dependencies": {},
                    },
                }
            }
        ),
        "Assets/SceneLab/Editor/RuntimeSmoke.cs": "// Saved TEST fixture source; no Unity is executed.\n",
        "Assets/SceneLab/Tests/EditMode/RuntimeSmokeTests.cs": "// Saved TEST fixture source.\n",
        "Assets/SceneLab/Tests/PlayMode/RuntimeSmokeTests.cs": "// Saved TEST fixture source.\n",
    }
    for name, value in files.items():
        path = template / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
    artifacts = tmp_path / "saved-test-evidence"
    artifacts.mkdir()
    Image.new("RGB", (1280, 720), (20, 60, 100)).save(artifacts / "rgb.png")
    channels = {color: np.full((720, 1280), 0.125, dtype=np.float32) for color in ("R", "G", "B")}
    OpenEXR.File(
        {"type": OpenEXR.scanlineimage, "compression": OpenEXR.ZIP_COMPRESSION}, channels
    ).write(str(artifacts / "linear.exr"))
    (artifacts / "runtime.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "editor_version": "6000.3.999f1",
                "host_os": platform.system(),
                "gpu_name": "TEST FIXTURE GPU",
                "gpu_driver_version": "TEST FIXTURE DRIVER",
                "render_mode": "gpu",
                "graphics_device_type": "Metal",
                "render_pipeline": "UniversalRenderPipeline",
                "linear_color_space": True,
            }
        )
    )
    for suite in ("EditMode", "PlayMode"):
        (artifacts / f"{suite.lower()}.xml").write_text(
            '<test-run total="1" passed="1" failed="0" skipped="0" result="Passed">'
            f'<test-case fullname="SceneLab.{suite}Tests.RuntimeSmokeTests.RuntimeIsReady" result="Passed" />'
            "</test-run>"
        )
    calls = tmp_path / "test-invocations.jsonl"
    # A shebang script on POSIX; on Windows a .cmd/Python polyglot (see tests/workers/support.py).
    executable = support.write_fake_editor(
        tmp_path,
        f'''"""Controlled TEST executable, never an installed Unity editor."""
import json, pathlib, shutil, sys
args = sys.argv[1:]
with open({str(calls)!r}, "a") as record:
    record.write(json.dumps(args) + "\\n")
# A pinned graphics device arrives as a leading -force-* switch, as on a real editor.
while args and args[0].startswith("-force-"):
    args = args[1:]
if args == ["-version"]:
    print("6000.3.999f1")
    sys.exit(0)
def value(flag):
    return args[args.index(flag) + 1]
pathlib.Path(value("-logFile")).write_text("TEST fixture execution only\\n")
source = pathlib.Path({str(artifacts)!r})
if "-runTests" in args:
    suite = value("-testPlatform")
    shutil.copyfile(source / (suite.lower() + ".xml"), value("-testResults"))
elif "-executeMethod" in args:
    for name in ("runtime.json", "rgb.png", "linear.exr"):
        shutil.copyfile(source / name, pathlib.Path(value("-sceneLabOut")) / name)
else:
    sys.exit(7)
''',
    )
    data = {
        "schema_version": "1.0",
        "editor_version": "6000.3.999f1",
        "editor_path": str(executable),
        "editor_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "host_os": platform.system(),
        "gpu_name": "TEST FIXTURE GPU",
        "gpu_driver_version": "TEST FIXTURE DRIVER",
        "urp_version": "99.8.7",
        "test_framework_version": "99.8.6",
        "packages_lock_sha256": hashlib.sha256(
            (template / "Packages/packages-lock.json").read_bytes()
        ).hexdigest(),
        "template_path": str(template),
        "template_sha256": support.source_hash(template),
        "render_mode": "gpu",
        "licence_mode": "personal",
        "concurrent_worker_allowance": 1,
    }
    return data, artifacts, calls
