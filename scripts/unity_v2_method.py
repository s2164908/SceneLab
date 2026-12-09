"""Run editor methods of the v2 Unity template in a disposable workspace (stage 3 spikes and setup).

Each ``--method`` is one ``-batchmode -quit -executeMethod`` launch under the pinned editor of
``config/runtime.lock.json``, in order, in the same workspace copy of ``UnityProjectV2/`` and with
``-sceneLabOut <out>``. ``--collect`` names project-relative files the methods generate (for example
template assets an editor script creates); they are copied to ``<out>/collected/`` with the same
relative paths, to be reviewed and committed into the template. Run it under the worker lock.

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_method.py --out var/unity-v2/s-probe-001 \\
        --method SceneLab.V2.Editor.Probe.ProbeRendererSetup.EnsureFromCommandLine \\
        --method SceneLab.V2.Editor.Probe.SProbeSpike.Run \\
        --collect Assets/SceneLabV2/Probe/ProbeRenderer.asset --collect Assets/Settings/PC_RPAsset.asset
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from scenelab.cli import emit
from scenelab.contracts.common import canonical_json_bytes
from scenelab.paths import repo_root, var_dir
from scenelab.workers import unity_cli
from scenelab.workers.runtime import load_runtime_lock, template_sha256, verify_runtime


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--method", action="append", required=True, help="Class.Method, repeatable")
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--collect", action="append", default=[], help="project-relative path")
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=900.0, help="per launch")
    parser.add_argument("--keep-workspace", action="store_true")
    args = parser.parse_args(argv)

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        emit({"error": f"{out} is not empty"})
        return 2
    out.mkdir(parents=True, exist_ok=True)
    template = (repo_root() / "UnityProjectV2").resolve()
    lock = load_runtime_lock(args.runtime_lock)
    verification = verify_runtime(lock)
    if not verification.valid:
        emit({"error": "runtime verification failed"})
        return 1
    workspace = unity_cli.prepare_workspace(
        template,
        spec_bytes=canonical_json_bytes({}),
        episode_bytes=canonical_json_bytes({}),
        var_root=var_dir(),
    )
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "template_sha256": template_sha256(template),
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "workspace": str(workspace.root),
        "launches": [],
    }
    ok = True
    for index, method in enumerate(args.method):
        stage = f"method{index}"
        started = time.monotonic()
        result = unity_cli.run_stage(
            lock,
            workspace,
            stage,
            [
                "-batchmode",
                "-quit",
                "-projectPath",
                str(workspace.root),
                "-executeMethod",
                method,
                "-sceneLabOut",
                str(out),
                "-logFile",
                str(out / f"{stage}.log"),
            ],
            timeout_s=args.timeout_s,
        )
        summary["launches"].append(
            {
                "method": method,
                "exit_code": result.exit_code,
                "seconds": round(time.monotonic() - started, 1),
            }
        )
        if result.exit_code != 0:
            ok = False
            break
    collected = []
    for relative in args.collect:
        for suffix in ("", ".meta"):
            source = workspace.root / (relative + suffix)
            if source.is_file():
                target = out / "collected" / (relative + suffix)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                collected.append(relative + suffix)
    summary["collected"] = collected
    summary["passed"] = ok
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
