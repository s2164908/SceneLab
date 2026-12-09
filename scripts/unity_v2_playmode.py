"""Run one PlayMode test assembly of the v2 Unity template in a disposable workspace (stage 3 spikes).

The v2 counterpart of ``scripts/unity_v2_suite.py --playmode`` for assemblies that are not part of the
standing suite, such as ``SceneLab.V2.DiagnosticTests`` (the doorway sweep of S3-B26). One launch under
the pinned editor of ``config/runtime.lock.json``, ``-testPlatform PlayMode -assemblyNames <assembly>``,
with ``-sceneLabOut <workspace>/out``; every file the tests write there is copied to ``--out`` together
with the test results and the log. It passes when the launch exits 0 and the results file holds only
passed tests. Run it under the worker lock (runbook rule 3).

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_playmode.py \\
        --assembly SceneLab.V2.DiagnosticTests --out var/unity-v2/doorway-sweep-001

``--stage SRC=DEST`` copies the tree SRC into the workspace at DEST (a path under ``Assets/``) before the launch, for bytes that stay outside git
(Tier 2 assets such as Unity Starter Assets, A02: ``/data/scenelab-assets/admitted/unity-starter-assets-thirdperson/``); ``--stage-hashes FILE``
is a JSON object ``{path relative to SRC: sha256}`` that every staged file must match (the operator's T8 record) and that no staged file may
lack. The summary records each staged tree's file count, bytes and tree hash. The workspace is disposable, so nothing staged reaches the repository:

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_playmode.py --assembly SceneLab.V2.DiagnosticTests --test-filter A02TurnTests \\
        --stage /data/scenelab-assets/admitted/unity-starter-assets-thirdperson=Assets/SceneLabV2/Catalogue/A02 --out var/unity-v2/a02-turns-001
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from scenelab.cli import emit
from scenelab.contracts.common import canonical_json_bytes
from scenelab.paths import repo_root, var_dir
from scenelab.workers import unity_cli
from scenelab.workers.runtime import load_runtime_lock, template_sha256, verify_runtime


def results_summary(xml_path: Path) -> dict[str, Any]:
    """Totals and the names of failed tests of an NUnit results file."""
    try:
        root = ElementTree.fromstring(xml_path.read_bytes())
    except (OSError, ElementTree.ParseError) as exc:
        return {"passed": False, "error": f"unreadable {xml_path.name}: {exc}"}
    cases = list(root.iter("test-case"))
    failed = [case.get("fullname") for case in cases if case.get("result") != "Passed"]
    return {
        "passed": root.tag == "test-run" and bool(cases) and not failed,
        "executed": len(cases),
        "failed": failed,
        "names": sorted(case.get("fullname", "") for case in cases),
    }


def stage_assets(
    workspace: Path, stages: list[str], hashes: dict[str, str] | None = None
) -> dict[str, Any]:
    """Copy each ``SRC=DEST`` tree into ``workspace``/DEST (DEST under ``Assets/``), check it against ``hashes`` and describe it.

    Raises ``ValueError`` for a destination outside ``Assets/``, a missing source, a staged file whose sha256 differs from ``hashes`` or that
    ``hashes`` does not list, and a listed file that is missing. The copy is writable (a read-only source would make the disposable workspace
    hard to remove). The description holds counts and hashes only, never content.
    """
    staged: dict[str, Any] = {}
    for spec in stages:
        source_text, separator, dest_text = spec.partition("=")
        if not separator or not source_text or not dest_text:
            raise ValueError(f"--stage wants SRC=DEST, got {spec!r}")
        source = Path(source_text).resolve()
        dest = Path(dest_text)
        if (
            dest.is_absolute()
            or ".." in dest.parts
            or dest.parts[:1] != ("Assets",)
            or len(dest.parts) < 2
        ):
            raise ValueError(
                f"--stage destination {dest_text!r} must be a relative path under Assets/"
            )
        if not source.is_dir():
            raise ValueError(f"--stage source {source} is not a directory")
        target = workspace / dest
        if target.exists():
            raise ValueError(f"--stage destination {dest_text!r} already exists in the workspace")
        records: list[dict[str, Any]] = []
        for path in sorted(source.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"--stage source holds a link: {path.relative_to(source)}")
            if path.is_file():
                data = path.read_bytes()
                records.append(
                    {
                        "path": path.relative_to(source).as_posix(),
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "bytes": len(data),
                    }
                )
        if hashes is not None:
            listed = dict(hashes)
            for record in records:
                expected = listed.pop(record["path"], None)
                if expected is None:
                    raise ValueError(f"staged file {record['path']} is not in the hash record")
                if expected != record["sha256"]:
                    raise ValueError(f"staged file {record['path']} differs from the hash record")
            if listed:
                raise ValueError(
                    f"the hash record lists files that are not staged: {sorted(listed)[:5]}"
                )
        shutil.copytree(source, target)
        for root, dirs, files in os.walk(target):
            for name in [*dirs, *files]:
                full = Path(root) / name
                full.chmod(full.stat().st_mode | 0o200 | (0o100 if full.is_dir() else 0))
        target.chmod(target.stat().st_mode | 0o700)
        staged[dest.as_posix()] = {
            "source": str(source),
            "files": len(records),
            "bytes": sum(r["bytes"] for r in records),
            "tree_sha256": hashlib.sha256(canonical_json_bytes(records)).hexdigest(),
            "hash_record_checked": hashes is not None,
        }
    return staged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--assembly", required=True, help="the test assembly, e.g. SceneLab.V2.DiagnosticTests"
    )
    parser.add_argument("--test-filter", default=None, help="optional NUnit full-name filter")
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument(
        "--stage",
        action="append",
        default=[],
        metavar="SRC=DEST",
        help="copy the tree SRC into the workspace at DEST (under Assets/); for bytes that stay outside git",
    )
    parser.add_argument(
        "--stage-hashes",
        type=Path,
        default=None,
        help="JSON {path relative to SRC: sha256} that the staged files must match exactly",
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=1800.0)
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
    staged: dict[str, Any] = {}
    if args.stage:
        hashes = (
            json.loads(args.stage_hashes.read_text(encoding="utf-8")) if args.stage_hashes else None
        )
        try:
            staged = stage_assets(workspace.root, args.stage, hashes)
        except ValueError as exc:
            shutil.rmtree(workspace.root, ignore_errors=True)
            emit({"error": str(exc)})
            return 2
    command = [
        "-batchmode",
        "-runTests",
        "-projectPath",
        str(workspace.root),
        "-testPlatform",
        "PlayMode",
        "-assemblyNames",
        args.assembly,
        "-testResults",
        str(workspace.out / "playmode.xml"),
        "-sceneLabOut",
        str(workspace.out),
        "-logFile",
        str(workspace.out / "playmode.log"),
    ]
    if args.test_filter:
        command += ["-testFilter", args.test_filter]
    started = time.monotonic()
    result = unity_cli.run_stage(lock, workspace, "playmode", command, timeout_s=args.timeout_s)
    seconds = round(time.monotonic() - started, 1)
    results = results_summary(workspace.out / "playmode.xml")
    for source in sorted(workspace.out.iterdir()):
        if source.is_file() and not source.name.endswith(".process.log"):
            shutil.copy2(source, out / source.name)
    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "assembly": args.assembly,
        "template": template.name,
        "template_sha256": template_sha256(template),
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "workspace": str(workspace.root),
        "staged": staged,
        "exit_code": result.exit_code,
        "seconds": seconds,
        "results": results,
        "passed": result.exit_code == 0 and results["passed"],
    }
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
    emit(summary)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
