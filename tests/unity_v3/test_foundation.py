from __future__ import annotations

import json
from pathlib import Path

from scenelab.paths import repo_root

ROOT = repo_root()
V2 = ROOT / "UnityProjectV2"
V3 = ROOT / "UnityProjectV3"


def test_every_v2_file_is_byte_identical_in_the_v3_sibling() -> None:
    v2_files = sorted(path.relative_to(V2) for path in V2.rglob("*") if path.is_file())
    assert len(v2_files) == 465
    for relative in v2_files:
        assert (V3 / relative).is_file(), relative
        assert (V3 / relative).read_bytes() == (V2 / relative).read_bytes(), relative


def test_v3_only_code_lives_under_its_own_assembly_root() -> None:
    ignored_roots = {
        ".vscode",
        "Library",
        "Logs",
        "Temp",
        "UserSettings",
    }
    additions = {
        path.relative_to(V3)
        for path in V3.rglob("*")
        if path.is_file()
        and path.relative_to(V3).parts[0] not in ignored_roots
        and path.suffix not in {".csproj", ".slnx"}
        and not (V2 / path.relative_to(V3)).exists()
    }
    assert additions
    assert all(
        str(path).startswith("Assets/SceneLabV3/") or path == Path("Assets/SceneLabV3.meta")
        for path in additions
    )


def test_v3_assemblies_reference_v2_without_modifying_it() -> None:
    runtime = json.loads((V3 / "Assets/SceneLabV3/Runtime/SceneLab.V3.Runtime.asmdef").read_text())
    editor = json.loads((V3 / "Assets/SceneLabV3/Editor/SceneLab.V3.Editor.asmdef").read_text())
    assert "SceneLab.V2.Runtime" in runtime["references"]
    assert "SceneLab.V3.Runtime" in editor["references"]
    assert editor["includePlatforms"] == ["Editor"]


def test_manual_step_is_exactly_four_five_millisecond_simulations() -> None:
    source = (V3 / "Assets/SceneLabV3/Runtime/Step/ManualStepClock.cs").read_text(encoding="utf-8")
    assert "FrameSeconds = 0.02f" in source
    assert "PhysicsStepSeconds = 0.005f" in source
    assert "StepsPerFrame = 4" in source
    assert "Physics.Simulate(PhysicsStepSeconds)" in source


def test_v3_gitignore_has_the_same_runtime_private_entries() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for path in (
        "Library/",
        "Temp/",
        "Logs/",
        "UserSettings/",
        "MemoryCaptures/",
        "Recordings/",
        "*.csproj",
        "*.sln",
        "*.suo",
        "*.user",
    ):
        assert f"UnityProjectV3/{path}" in ignored


def test_materials_are_applied_per_part_and_pairs_are_logged_in_the_manifest() -> None:
    builder = (V3 / "Assets/SceneLabV3/Editor/Build/SceneBuilderV3.cs").read_text(encoding="utf-8")
    entry = (V3 / "Assets/SceneLabV3/Editor/BuildEntryV3.cs").read_text(encoding="utf-8")
    pair_modifier = (V3 / "Assets/SceneLabV3/Runtime/Materials/ContactPairModifierV3.cs").read_text(
        encoding="utf-8"
    )
    assert "PhysicsMaterialLibraryV3.FromScene" in builder
    assert "ContactPairModifierV3" in builder
    assert "ContactPartV3" in builder
    assert '.Set("materials", build.MaterialManifest)' in entry
    assert "Physics.ContactModifyEventCCD" in pair_modifier
    assert "hasModifiableContacts = true" in pair_modifier


def test_the_s_reb_evidence_records_ten_in_band_drops() -> None:
    summary = json.loads(
        (ROOT / "artifacts/stage31-s-reb-r1/summary.json").read_text(encoding="utf-8")
    )
    values = summary["restitution"]
    assert summary["solver"] == "PGS"
    assert len(values) == summary["trials"] == 10
    assert all(0.53 <= value <= 0.57 for value in values)
    assert summary["suites"]["editmode"]["failed"] == 0
    assert summary["suites"]["playmode"]["failed"] == 0
