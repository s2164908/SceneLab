"""``scenelab runtime-lock``: generate ``config/runtime.lock.json`` from observed facts (T00 W5).

Two phases, exactly as the plan requires: one probe launch writes ``runtime.json`` from observed
values without consulting any lock, then this command pins the editor/template/package/GPU facts
and refuses to write a lock that ``verify_runtime`` cannot prove.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from scenelab.cli import EXIT_FAILURE, EXIT_INVALID, EXIT_OK, Command, emit, register


def _configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--template", type=Path, required=True, help="baked Unity template root")
    parser.add_argument("--editor", type=Path, required=True, help="pinned Unity editor executable")
    parser.add_argument(
        "--graphics-api",
        choices=["Vulkan", "OpenGLCore", "Direct3D11", "Direct3D12", "Metal"],
        default=None,
        help="force and pin this graphics device (the Linux worker pins Vulkan); default: the "
        "editor's own default device, unpinned",
    )
    parser.add_argument("--out", type=Path, required=True, help="runtime lock to write")
    parser.add_argument(
        "--licence-mode",
        choices=["personal", "pro", "enterprise", "build_server"],
        default="personal",
    )
    parser.add_argument("--report", type=Path, default=None, help="raw probe report path")
    parser.add_argument("--timeout-s", type=float, default=300.0)
    parser.add_argument("--force", action="store_true", help="overwrite an existing lock")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _project_version(template: Path) -> str:
    text = (template / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8")
    versions = re.findall(r"^m_EditorVersion:\s*(\S+)\s*$", text, re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("ProjectVersion.txt must contain exactly one m_EditorVersion line")
    return versions[0]


def _direct_package(packages: dict[str, Any], name: str) -> str:
    entry = packages.get(name)
    if not isinstance(entry, dict):
        raise ValueError(f"packages-lock.json is missing {name}")
    version = str(entry.get("version", ""))
    if entry.get("source") not in {"registry", "builtin"} or entry.get("depth") != 0:
        raise ValueError(f"{name} must be a direct registry/editor-builtin package")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"{name} requires an exact version, got {version!r}")
    return version


def _run(args: argparse.Namespace) -> int:
    from scenelab.paths import var_dir
    from scenelab.workers import gpu as gpu_module
    from scenelab.workers.runtime import (
        RuntimeLock,
        probe_gpu_capture,
        template_sha256,
        verify_runtime,
    )

    template = args.template.resolve()
    editor = args.editor.resolve()
    out = args.out.resolve()
    if not editor.is_file():
        emit({"error": f"editor executable not found: {editor}"})
        return EXIT_INVALID
    packages_lock_path = template / "Packages" / "packages-lock.json"
    if not packages_lock_path.is_file():
        emit({"error": f"template is not baked: missing {packages_lock_path}"})
        return EXIT_INVALID
    try:
        editor_version = _project_version(template)
        packages = json.loads(packages_lock_path.read_text(encoding="utf-8"))["dependencies"]
        urp_version = _direct_package(packages, "com.unity.render-pipelines.universal")
        test_framework_version = _direct_package(packages, "com.unity.test-framework")
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        emit({"error": str(exc)})
        return EXIT_INVALID
    if out.exists() and not args.force:
        emit({"error": f"{out} exists; pass --force to regenerate the lock"})
        return EXIT_INVALID

    observation = gpu_module.observe_gpu()
    if observation.source == "unavailable":
        emit({"error": "no observed GPU/driver available; a lock is never generated from guesses"})
        return EXIT_FAILURE

    probe_root = var_dir() / "ws"
    probe_root.mkdir(parents=True, exist_ok=True)
    probe_dir = Path(tempfile.mkdtemp(prefix="rtl-", dir=probe_root))
    capture = None
    probe_error: str | None = None
    try:
        capture = probe_gpu_capture(
            template=template,
            output_dir=probe_dir / "probe",
            editor_path=editor,
            timeout_s=args.timeout_s,
            graphics_api=args.graphics_api,
        )
    except (OSError, ValueError) as exc:
        probe_error = str(exc)
    finally:
        # The probe workspace is disposable (its Library is large); remove exactly the directory
        # this command created, and only after resolving that containment holds.
        if probe_dir.parent == probe_root and probe_dir.name.startswith("rtl-"):
            shutil.rmtree(probe_dir, ignore_errors=True)
    report_payload: dict[str, Any] = {
        "schema_version": "1.0",
        "observation": observation.model_dump(mode="json"),
        "probe_dir": str(probe_dir),
    }
    if capture is None:
        emit({"error": f"probe launch failed: {probe_error}"})
        return EXIT_FAILURE

    checks = {
        "editor_version": capture.editor_version == editor_version,
        "gpu_name": capture.gpu_name == observation.gpu_name,
        "gpu_driver_version": capture.gpu_driver_version == observation.driver_version,
        "host_os": capture.host_os == platform.system(),
        "render_mode": capture.render_mode == "gpu",
        "render_pipeline": capture.render_pipeline == "UniversalRenderPipeline",
        "linear_color_space": capture.linear_color_space,
    }
    if args.graphics_api is not None:
        checks["graphics_api"] = capture.graphics_device_type == args.graphics_api
    if not all(checks.values()):
        report_payload["capture"] = capture.model_dump(mode="json")
        if args.report is not None:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(report_payload, indent=2, sort_keys=True) + "\n", newline="\n"
            )
        emit({"error": "probe observations disagree with the pinned facts", "checks": checks})
        return EXIT_FAILURE

    lock = RuntimeLock(
        editor_version=editor_version,
        editor_path=editor,
        editor_sha256=_sha256_file(editor),
        host_os=capture.host_os,
        gpu_name=capture.gpu_name,
        gpu_driver_version=capture.gpu_driver_version,
        urp_version=urp_version,
        test_framework_version=test_framework_version,
        packages_lock_sha256=_sha256_file(packages_lock_path),
        template_path=template,
        template_sha256=template_sha256(template),
        render_mode="gpu",
        licence_mode=args.licence_mode,
        concurrent_worker_allowance=1,
        graphics_api=args.graphics_api,
    )
    verification = verify_runtime(lock)
    report_payload["capture"] = capture.model_dump(mode="json")
    report_payload["runtime_lock_sha256"] = lock.sha256()
    report_payload["verification"] = verification.model_dump(mode="json")
    if not verification.valid:
        if args.report is not None:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(report_payload, indent=2, sort_keys=True) + "\n", newline="\n"
            )
        emit({"error": "generated lock failed verification", "checks": checks})
        return EXIT_FAILURE
    payload = lock.to_lock_json()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", newline="\n")
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report_payload, indent=2, sort_keys=True) + "\n", newline="\n"
        )
    emit(
        {
            "runtime_lock": str(out),
            "runtime_lock_sha256": lock.sha256(),
            "gpu_name": capture.gpu_name,
            "gpu_driver_version": capture.gpu_driver_version,
            "graphics_api": capture.graphics_device_type,
            "urp_version": urp_version,
            "test_framework_version": test_framework_version,
        }
    )
    return EXIT_OK


register(
    Command(
        "runtime-lock",
        "Probe the worker and write an exact, verified runtime lock (T00 W5).",
        _configure,
        _run,
    )
)
