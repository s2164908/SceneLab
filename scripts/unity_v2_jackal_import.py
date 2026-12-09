"""Import the Clearpath Jackal into a disposable copy of the v2 template and bake its prefab (S3-B25, T1 to T3).

The URDF-Importer (v0.5.2, commit ``90f353e``) must never reach the run template or its hash, so the whole
import happens in a disposable workspace: a copy of ``UnityProjectV2/`` plus an overlay of

* the importer's ``Runtime/`` (the batch import needs no menu items; its ``Editor/`` and ``Tests/`` are left out, and
  ``package.json``'s dependency on ``com.unity.editorcoroutines``, which only the left-out ``Editor/`` uses, is removed),
  taken from the tarball under ``/data/scenelab-assets/tools/urdf-importer-v0.5.2/``, whose sha256 is checked;
* ``tools/jackal_import/`` (the expanded ``jackal.urdf`` and the Editor script ``JackalImport.cs``);
* A01's three STL meshes, whose sha256 are checked against ``docs/stage3/assets/catalogue_manifest_draft.json``.

Two launches under the pinned editor of ``config/runtime.lock.json``: ``JackalImport.Probe`` (T1: everything compiled
and loaded) and ``JackalImport.ImportAndBake`` (T2: counts, mass, materials, footprint; T3: strip, bake, bake again,
compare). The editor logs are scanned for ``error CS`` (T1 passes with none), the CS0618 warnings (logged) and
``Invalid AABB`` (T2). The baked prefab, meshes and materials are copied to ``<out>/collected/`` with their relative
paths, to be reviewed and committed into ``UnityProjectV2/``. Run it under the worker lock (runbook rule 3).

    DISPLAY=:2 uv run --frozen python scripts/unity_v2_jackal_import.py --out var/unity-v2/jackal-import-001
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unity_v2_normalise_assets import normalise_tree

IMPORTER_ROOT = Path("/data/scenelab-assets/tools/urdf-importer-v0.5.2")
IMPORTER_TARBALL = "URDF-Importer-90f353e.tar.gz"
IMPORTER_TARBALL_SHA256 = "68383875c24df9c011707963f0b227cbc678abc5aafed3c8ff5626091fc34720"
IMPORTER_COMMIT = "90f353e4352aae4df52fa2c05e49b804631d2a63"
A01_MANIFEST = Path("docs/stage3/assets/catalogue_manifest_draft.json")
A01_ROOT = Path("/data/scenelab-assets/admitted")
IMPORT_ASSETS = "Assets/JackalImport"
BAKED = "Assets/SceneLabV2/Catalogue/A01"
URDF_SOURCE = (
    "UnityProjectV2/" + BAKED + "/source/jackal.urdf"
)  # A01's repo_prefix: derived from an admitted file
MESHES = ("jackal-base.stl", "jackal-fender.stl", "jackal-wheel.stl")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_a01(manifest_path: Path, root: Path) -> dict[str, Any]:
    """The admitted bytes of A01 that the import reads, checked against the package's sha256 list."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(a for a in manifest["assets"] if a["id"] == "A01")
    base = root / entry["files_root"]
    verified: dict[str, str] = {}
    for record in entry["files"]:
        wanted = record["import"] or record["role"] == "licence_statement"
        if not wanted:
            continue
        path = base / record["path"]
        observed = sha256_file(path)
        if observed != record["sha256"]:
            raise ValueError(f"{path}: sha256 {observed}, the A01 package lists {record['sha256']}")
        verified[record["path"]] = observed
    return {
        "asset": "A01",
        "commit": entry["source"]["commit"],
        "files": verified,
        "root": str(base),
    }


def locate_meshes(root: Path, entry_files: dict[str, str]) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for name in MESHES:
        matches = [p for p in entry_files if p.endswith("/meshes/" + name)]
        if len(matches) != 1:
            raise ValueError(f"A01 lists {len(matches)} files named {name}")
        found[name] = root / matches[0]
    return found


def prepare_importer(importer_root: Path, workdir: Path) -> Path:
    """Verify the importer tarball and extract only its package; return the package directory."""
    tarball = importer_root / IMPORTER_TARBALL
    observed = sha256_file(tarball)
    if observed != IMPORTER_TARBALL_SHA256:
        raise ValueError(f"{tarball}: sha256 {observed}, expected {IMPORTER_TARBALL_SHA256}")
    import tarfile

    target = workdir / "importer"
    with tarfile.open(tarball) as archive:
        members = [
            m for m in archive.getmembers() if "/com.unity.robotics.urdf-importer/" in "/" + m.name
        ]
        for member in members:
            parts = Path(member.name).parts
            if member.name.startswith("/") or ".." in parts:
                raise ValueError(f"unsafe path in the importer tarball: {member.name}")
        archive.extractall(target, members=members, filter="data")
    packages = list(target.glob("*/com.unity.robotics.urdf-importer"))
    if len(packages) != 1:
        raise ValueError("the importer tarball has no com.unity.robotics.urdf-importer package")
    if not packages[0].parent.name.endswith("90f353e"):
        raise ValueError(f"unexpected importer revision {packages[0].parent.name}")
    return packages[0]


def overlay_importer(package: Path, workspace_root: Path) -> None:
    destination = workspace_root / "Packages" / "com.unity.robotics.urdf-importer"
    destination.mkdir(parents=True)
    shutil.copytree(package / "Runtime", destination / "Runtime")
    shutil.copy2(package / "Runtime.meta", destination / "Runtime.meta")
    manifest = json.loads((package / "package.json").read_text(encoding="utf-8"))
    manifest.pop("dependencies", None)  # only the left-out Editor/ needs com.unity.editorcoroutines
    (destination / "package.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    for name in ("LICENSE", "CHANGELOG.md", "package.json.meta"):
        source = package / name
        if not source.is_file():
            source = package.parent / name
        if source.is_file():
            shutil.copy2(source, destination / name)


def scan_log(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    errors = sorted(set(re.findall(r"^.*error CS\d+.*$", text, flags=re.MULTILINE)))
    warnings = re.findall(r"warning (CS\d+)", text)
    counts: dict[str, int] = {}
    for code in warnings:
        counts[code] = counts.get(code, 0) + 1
    return {
        "compile_errors": errors[:20],
        "compile_error_count": len(errors),
        "warning_counts": dict(sorted(counts.items())),
        "invalid_aabb": text.count("Invalid AABB"),
        "exceptions": text.count("Exception:"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--out", type=Path, required=True, help="new or empty directory, under var/"
    )
    parser.add_argument("--runtime-lock", type=Path, default=Path("config/runtime.lock.json"))
    parser.add_argument("--timeout-s", type=float, default=1200.0, help="per launch")
    parser.add_argument("--keep-workspace", action="store_true")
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

    provenance = verify_a01(root / A01_MANIFEST, A01_ROOT)
    meshes = locate_meshes(Path(provenance["root"]), provenance["files"])
    workspace = unity_cli.prepare_workspace(
        template,
        spec_bytes=canonical_json_bytes({}),
        episode_bytes=canonical_json_bytes({}),
        var_root=var_dir(),
    )
    package = prepare_importer(
        IMPORTER_ROOT, workspace.root.parent / (workspace.root.name + "-importer")
    )
    overlay_importer(package, workspace.root)
    jackal = workspace.root / IMPORT_ASSETS
    (jackal / "Editor").mkdir(parents=True)
    for source in sorted((root / "tools" / "jackal_import" / "Editor").iterdir()):
        shutil.copy2(source, jackal / "Editor" / source.name)
    shutil.copy2(root / URDF_SOURCE, jackal / "jackal.urdf")
    mesh_dir = jackal / "jackal_description" / "meshes"
    mesh_dir.mkdir(parents=True)
    for name, source in meshes.items():
        shutil.copy2(source, mesh_dir / name)

    summary: dict[str, Any] = {
        "schema_version": "1.0",
        "item": "S3-B25",
        "tests": "T1, T2, T3",
        "template_sha256": template_sha256(template),
        "runtime_lock_sha256": verification.runtime_lock_sha256,
        "editor_version": lock.editor_version,
        "gpu_name": lock.gpu_name,
        "graphics_api": lock.graphics_api,
        "importer": {
            "tarball": IMPORTER_TARBALL,
            "tarball_sha256": IMPORTER_TARBALL_SHA256,
            "commit": IMPORTER_COMMIT,
            "used": "Runtime/ only; package.json dependencies removed",
        },
        "a01": provenance,
        "urdf_sha256": sha256_file(root / URDF_SOURCE),
        "launches": [],
    }
    methods = ("SceneLab.Import.JackalImport.Probe", "SceneLab.Import.JackalImport.ImportAndBake")
    ok = True
    for index, method in enumerate(methods):
        stage = f"import{index}"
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
    baked = workspace.root / BAKED
    if baked.is_dir():
        for path in sorted(baked.rglob("*")):
            if (
                path.is_file()
                and "source" not in path.relative_to(baked).parts[:1]
                and path.name != "source.meta"
            ):
                relative = path.relative_to(workspace.root).as_posix()
                target = out / "collected" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)
                collected.append(relative)
    summary["collected"] = collected
    # Unity's random GUIDs and file IDs make two bakes differ byte for byte; name-derived ones do not (T3).
    summary["t3_normalised"] = {"identical_after_normalisation": False}
    bake_a = out / "bake_a" / BAKED
    collected_root = out / "collected" / BAKED
    if bake_a.is_dir() and collected_root.is_dir():
        normalise_tree(bake_a, BAKED)
        normalise_tree(collected_root, BAKED)
        files_a = sorted(
            p.relative_to(bake_a).as_posix()
            for p in bake_a.rglob("*")
            if p.is_file()
            and p.relative_to(bake_a).parts[0] != "source"
            and p.name != "source.meta"
        )
        files_b = sorted(
            p.relative_to(collected_root).as_posix()
            for p in collected_root.rglob("*")
            if p.is_file()
        )
        differing = [
            name
            for name in files_a
            if name in files_b
            and (bake_a / name).read_bytes() != (collected_root / name).read_bytes()
        ]
        committed = root / "UnityProjectV2" / BAKED
        committed_files = (
            sorted(
                p.relative_to(committed).as_posix()
                for p in committed.rglob("*")
                if p.is_file()
                and p.relative_to(committed).parts[0] != "source"
                and p.name != "source.meta"
            )
            if committed.is_dir()
            else []
        )
        not_committed = [
            name
            for name in files_b
            if name not in committed_files
            or (collected_root / name).read_bytes() != (committed / name).read_bytes()
        ]
        summary["t3_normalised"] = {
            "identical_after_normalisation": files_a == files_b and not differing,
            "files": len(files_b),
            "differing": differing,
            "prefab_sha256": sha256_file(collected_root / "jackal_ab_v1.prefab"),
            "equals_the_committed_assets": bool(committed_files)
            and files_b == committed_files
            and not not_committed,
            "differing_from_committed": not_committed if committed_files else None,
        }
    summary["passed"] = (
        ok
        and (out / "jackal_import.json").is_file()
        and summary["t3_normalised"]["identical_after_normalisation"]
    )
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if not args.keep_workspace:
        shutil.rmtree(workspace.root, ignore_errors=True)
        shutil.rmtree(
            workspace.root.parent / (workspace.root.name + "-importer"), ignore_errors=True
        )
    emit(summary)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
