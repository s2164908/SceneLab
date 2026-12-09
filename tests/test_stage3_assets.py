"""The stage 3 asset manifest draft passes its licence audit and its package pages are current (WS-F).

The audit is the acceptance check of the "Asset admissions and catalogue freeze" deliverable
(docs/stage3/07 section 3.5): no Tier 3 bytes, licence texts that match their hashes, data-only
files, polycount and texture gates, needs covered, and no admission without the operator.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]


def _module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "stage3_assets", REPO / "scripts" / "stage3_assets.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while the class is built
    spec.loader.exec_module(module)
    return module


assets = _module()


@pytest.fixture
def manifest() -> dict[str, Any]:
    return copy.deepcopy(assets.load_manifest())


def _errors(manifest: dict[str, Any], **kwargs: Any) -> list[str]:
    return list(assets.audit(manifest, **kwargs).errors)


def _undecided(manifest: dict[str, Any], aid: str) -> dict[str, Any]:
    """Reset one asset to a prepared package with no operator decision."""
    asset = next(a for a in manifest["assets"] if a["id"] == aid)
    asset["status"] = "prepared"
    asset["admission"] = {"decision": None, "operator": None, "date": None, "note": None}
    return asset


def test_the_committed_manifest_passes_the_licence_audit(manifest):
    report = assets.audit(manifest)
    assert report.errors == []
    # Only a deferred asset may break a gate, and then only as a warning.
    deferred = {a["id"] for a in manifest["assets"] if a["status"] == "deferred"}
    waived = {a["id"] for a in manifest["assets"] if any(f.get("waiver") for f in a["files"])}
    assert all(w.split(":")[0] in deferred | waived for w in report.warnings)


def test_the_rendered_package_pages_are_current(manifest):
    for path, text in assets.rendered_pages(manifest).items():
        assert path.is_file(), f"{path} is missing: run python scripts/stage3_assets.py render"
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run render"


def test_every_need_has_a_package_or_a_stated_gap(manifest):
    ids = {a["id"] for a in manifest["assets"]}
    for need in manifest["needs"]:
        assert need["filled_by"] or need["gap"], need["id"]
        assert set(need["filled_by"]) <= ids


def test_every_decision_is_signed_and_the_tier_2_asset_stays_out_of_git(manifest):
    for a in manifest["assets"]:
        adm = a["admission"]
        if adm["decision"] is not None:
            assert adm["operator"] and adm["date"] and a["status"] == adm["decision"], a["id"]
        else:
            assert a["status"] in ("prepared", "operator_step", "deferred"), a["id"]
    # Starter Assets: the lane holds no bytes, and the operator kept Tier 2 bytes outside git.
    # Once admitted (A02, 2026-10-19) it lists its files (hashes only: the bytes are never in the repository).
    store = [a for a in manifest["assets"] if a["source"]["kind"] == "operator_only"]
    assert store and all(a["archive"] is None and a["files_root"] is None for a in store)
    assert all(a["status"] in ("operator_step", "admitted") for a in store)
    assert all(a["files"] == [] for a in store if a["status"] == "operator_step")
    assert not any(a.get("repo_prefix") for a in store)
    assert not any(a.get("repo_prefix") and a["licence"]["tier"] == 2 for a in manifest["assets"])


def test_a_tier_3_asset_fails(manifest):
    manifest["assets"][0]["licence"].update(tier=3, spdx="LicenseRef-Unity-Asset-Store-EULA")
    assert any("not admissible" in e for e in _errors(manifest))


def test_a_non_permissive_spdx_fails_in_tier_1(manifest):
    manifest["assets"][0]["licence"]["spdx"] = "CC-BY-NC-4.0"
    assert any("not a Tier 1 licence" in e for e in _errors(manifest))


def test_an_ai_input_restriction_fails(manifest):
    manifest["assets"][0]["licence"]["ai_input_restriction"] = True
    assert any("AI-input restriction" in e for e in _errors(manifest))


def test_a_licence_text_that_changed_fails(manifest, tmp_path):
    for lic in manifest["licences"].values():
        target = tmp_path / lic["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((assets.ASSETS_DIR / lic["file"]).read_bytes())
    first = next(iter(manifest["licences"].values()))
    (tmp_path / first["file"]).write_bytes(b"edited\n")
    assert any("hashes to" in e for e in _errors(manifest, assets_dir=tmp_path))


def test_a_script_in_a_package_fails(manifest):
    manifest["assets"][0]["files"].append(
        {
            "path": "scripts/env_run",
            "bytes": 1,
            "sha256": "0" * 64,
            "role": "metadata",
            "import": False,
        }
    )
    manifest["assets"][0]["files"].append(
        {
            "path": "Editor/Importer.cs",
            "bytes": 1,
            "sha256": "0" * 64,
            "role": "mesh",
            "import": True,
        }
    )
    errors = _errors(manifest)
    assert any("env_run is not a data file" in e for e in errors)
    assert any("Importer.cs is not a data file" in e for e in errors)


def test_an_over_cap_mesh_fails_unless_the_asset_is_deferred(manifest):
    asset = _undecided(manifest, "A05")
    mesh = next(f for f in asset["files"] if f["import"])
    mesh["tris"] = 50_000
    assert any("triangles (cap" in e for e in _errors(manifest))
    asset["status"] = "deferred"
    report = assets.audit(manifest)
    assert not any("triangles (cap" in e for e in report.errors)
    assert any(w.startswith(f"{asset['id']}:") for w in report.warnings)


def test_an_operator_waiver_turns_a_gate_error_into_a_warning(manifest):
    asset = next(a for a in manifest["assets"] if a["id"] == "A02")
    mesh = next(f for f in asset["files"] if f.get("tris"))
    assert mesh["tris"] > manifest["policy"]["gates"]["tris_max"] and mesh["waiver"]
    report = assets.audit(manifest)
    assert not any("triangles (cap" in e for e in report.errors)
    assert any(w.startswith("A02:") and "triangles (cap" in w for w in report.warnings)
    del mesh["waiver"]
    assert any("triangles (cap" in e for e in _errors(manifest))


def test_an_oversized_texture_fails(manifest):
    asset = next(a for a in manifest["assets"] if a["slug"] == "kenney-car-kit")
    tex = next(f for f in asset["files"] if f["role"] == "texture")
    tex["texture_px"] = [2048, 2048]
    assert any("px (cap 1024)" in e for e in _errors(manifest))


def test_an_uncovered_need_fails(manifest):
    manifest["needs"][0].update(filled_by=[], gap=None)
    assert any("no package and no stated gap" in e for e in _errors(manifest))


def test_an_admission_needs_the_operator_and_a_date(manifest):
    asset = _undecided(manifest, "A01")
    asset["status"] = "admitted"
    asset["admission"]["decision"] = "admitted"
    assert any("operator's name and the date" in e for e in _errors(manifest))
    asset["admission"].update(operator="OP", date="2026-10-20")
    assert not any(e.startswith(f"{asset['id']}:") for e in _errors(manifest))


def test_an_admitted_status_without_a_decision_fails(manifest):
    _undecided(manifest, "A01")["status"] = "admitted"
    assert any("without an operator decision" in e for e in _errors(manifest))


def test_unlisted_asset_bytes_in_the_repository_fail(manifest, tmp_path):
    (tmp_path / "UnityProjectV2").mkdir()
    (tmp_path / "UnityProjectV2" / "chair.fbx").write_bytes(b"x")
    (tmp_path / "notes.md").write_text("fine\n", encoding="utf-8")
    errors = _errors(manifest, repo=tmp_path)
    assert any("UnityProjectV2/chair.fbx" in e for e in errors)
    manifest["repository_scan"]["allowed_paths"] = ["UnityProjectV2/chair.fbx"]
    assert not any("chair.fbx" in e for e in _errors(manifest, repo=tmp_path))


def test_an_assets_repository_copy_counts_only_once_admitted(manifest, tmp_path):
    folder = tmp_path / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Catalogue" / "A05"
    folder.mkdir(parents=True)
    (folder / "chair.fbx").write_bytes(b"x")
    asset = _undecided(manifest, "A05")
    asset["repo_prefix"] = "UnityProjectV2/Assets/SceneLabV2/Catalogue/A05"
    assert any("Catalogue/A05/chair.fbx" in e for e in _errors(manifest, repo=tmp_path))
    asset["status"] = "admitted"
    asset["admission"].update(decision="admitted", operator="OP", date="2026-10-20")
    assert _errors(manifest, repo=tmp_path) == []


def test_v3_template_assets_may_only_mirror_v2_bytes(manifest, tmp_path):
    source = tmp_path / "UnityProjectV2" / "Assets" / "SceneLabV2" / "Catalogue" / "A05"
    mirror = tmp_path / "UnityProjectV3" / "Assets" / "SceneLabV2" / "Catalogue" / "A05"
    source.mkdir(parents=True)
    mirror.mkdir(parents=True)
    (source / "chair.fbx").write_bytes(b"admitted v2 bytes")
    (mirror / "chair.fbx").write_bytes(b"admitted v2 bytes")
    asset = next(a for a in manifest["assets"] if a["id"] == "A05")
    asset["repo_prefix"] = "UnityProjectV2/Assets/SceneLabV2/Catalogue/A05"
    asset["status"] = "admitted"
    asset["admission"].update(decision="admitted", operator="OP", date="2026-10-20")
    assert not any("chair.fbx" in e for e in _errors(manifest, repo=tmp_path))

    (mirror / "chair.fbx").write_bytes(b"edited v3 bytes")
    errors = _errors(manifest, repo=tmp_path)
    assert any("differs from its frozen V2 source" in e for e in errors)


def _incoming_errors(manifest: dict[str, Any], root: Path) -> list[str]:
    """Audit errors of a reduced manifest, without the repository scan: the repository holds the
    admitted assets' catalogue copies (UnityProjectV2/.../Catalogue/<id>/), which a one-asset
    manifest no longer covers."""
    return [e for e in _errors(manifest, incoming=root) if not e.startswith("repository file ")]


def _incoming_copy(manifest: dict[str, Any], tmp_path: Path) -> tuple[dict[str, Any], Path]:
    """A one-asset manifest whose files exist in a temporary incoming area."""
    asset = next(a for a in manifest["assets"] if a["slug"] == "kenney-nature-kit")
    small = copy.deepcopy(asset)
    small["archive"] = None
    small["files"] = small["files"][:2]
    root = tmp_path / "incoming"
    for f in small["files"]:
        data = f"bytes of {f['path']}".encode()
        target = root / small["files_root"] / f["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        f.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (root / "_licences").mkdir()
    manifest["assets"] = [small]
    manifest["needs"] = []
    return manifest, root


def test_incoming_bytes_are_verified(manifest, tmp_path):
    small, root = _incoming_copy(manifest, tmp_path)
    assert _incoming_errors(small, root) == []
    first = small["assets"][0]
    (root / first["files_root"] / first["files"][0]["path"]).write_bytes(b"tampered")
    assert any("does not match its recorded size" in e for e in _incoming_errors(small, root))


def test_unpackaged_bytes_in_the_incoming_area_fail(manifest, tmp_path):
    small, root = _incoming_copy(manifest, tmp_path)
    (root / "asset-store-pack").mkdir()
    assert any("asset-store-pack belongs to no package" in e for e in _incoming_errors(small, root))


def test_the_cli_audits_and_checks_rendering(capsys):
    assert assets.main(["audit"]) == 0
    assert "0 errors" in capsys.readouterr().out
    assert assets.main(["render", "--check"]) == 0


def test_the_manifest_is_valid_json_with_lf_endings():
    raw = assets.MANIFEST.read_bytes()
    assert b"\r\n" not in raw
    json.loads(raw)
