"""Run the catalogue bake's editor half in a disposable copy of the v2 template (S3-B28).

The admitted models are already copied into ``UnityProjectV2/Assets/SceneLabV2/Catalogue/<source>/`` by
``scripts/stage3_catalogue_bake.py copy``. Two launches under the pinned editor of ``config/runtime.lock.json``, in a workspace that is
a copy of the template: ``CatalogueBake.ConfigureFromCommandLine`` (import settings, Unity writes the ``.meta`` files) and, in a fresh
editor that reads them, ``CatalogueBake.ProbeFromCommandLine`` (measured bounds, ``probe.json``). Every file under
``Assets/SceneLabV2/Catalogue/`` that Unity wrote or changed is copied to ``<out>/collected/`` with its relative path, to be reviewed and
committed into ``UnityProjectV2/``; ``probe.json`` goes to ``scripts/stage3_catalogue_bake.py catalogue --probe``. Run it under the
worker lock (runbook rule 3).

    DISPLAY=:2 XAUTHORITY=$HOME/.Xauthority uv run --frozen python scripts/unity_v2_catalogue_bake.py --out var/unity-v2/catalogue-bake-001
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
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

DEFS = Path("catalogue/apartment_v1/defs.json")
CATALOGUE_DIR = "Assets/SceneLabV2/Catalogue"
METHODS = (
    "SceneLab.V2.Editor.Catalogue.CatalogueBake.ConfigureFromCommandLine",
    "SceneLab.V2.Editor.Catalogue.CatalogueBake.ProbeFromCommandLine",
)


def scan_log(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return {
        "compile_error_count": len(re.findall(r"error CS\d+", text)),
        "exceptions": len(re.findall(r"Exception", text)),
        "import_lines": len(re.findall(r"\[CatalogueBake\]", text)),
    }


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=1200.0, help="per launch")
    parser.add_argument("--keep-workspace", action="store_true")
    parser.add_argument(
        "--family",
        default="apartment_v1",
        choices=("apartment_v1", "street_yard_v1"),
        help="whose catalogue/<family>/defs.json the editor configures and probes (S3-B34: the yard)",
    )
    args = parser.parse_args(argv)

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        emit({"error": f"{out} is not empty"})
        return 2
    out.mkdir(parents=True, exist_ok=True)
    root = repo_root()
    template = (root / "UnityProjectV2").resolve()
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
    defs = (root / Path(f"catalogue/{args.family}/defs.json")).resolve()
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "item": "S3-B28",
        "step": "catalogue bake (editor half)",
        "template_sha256": template_sha256(template),
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "defs_sha256": sha256_file(defs),
        "launches": [],
    }
    ok = True
    for index, method in enumerate(METHODS):
        stage = f"bake{index}"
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
                "-sceneLabDefs",
                str(defs),
                "-sceneLabOut",
                str(out),
                "-logFile",
                str(out / f"{stage}.log"),
            ],
            timeout_s=args.timeout_s,
        )
        scan = scan_log(out / f"{stage}.log")
        summary["launches"].append(
            {
                "method": method,
                "exit_code": result.exit_code,
                "seconds": round(time.monotonic() - started, 1),
                "log": scan,
            }
        )
        if result.exit_code != 0 or scan["compile_error_count"]:
            ok = False
            break
    collected: list[str] = []
    source = workspace.root / CATALOGUE_DIR
    template_catalogue = template / CATALOGUE_DIR
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        committed = template_catalogue / relative
        if committed.is_file() and committed.read_bytes() == path.read_bytes():
            continue
        target = out / "collected" / CATALOGUE_DIR / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        collected.append(f"{CATALOGUE_DIR}/{relative.as_posix()}")
    summary["collected"] = collected
    summary["probe"] = (out / "probe.json").is_file()
    summary["passed"] = ok and summary["probe"]
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
