from __future__ import annotations

import re

from scenelab.paths import repo_root

_MONOBEHAVIOUR = re.compile(r"public sealed class (\w+)\s*:\s*MonoBehaviour")


def test_every_runtime_monobehaviour_is_serializable_from_a_matching_script_file() -> None:
    runtime = repo_root() / "UnityProjectV3" / "Assets" / "SceneLabV3" / "Runtime"
    failures: list[str] = []
    for path in runtime.rglob("*.cs"):
        for class_name in _MONOBEHAVIOUR.findall(path.read_text(encoding="utf-8")):
            if path.stem != class_name:
                failures.append(f"{path.relative_to(runtime)} declares {class_name}")
    assert not failures, failures


def test_every_v3_script_has_importable_unity_metadata() -> None:
    root = repo_root() / "UnityProjectV3" / "Assets" / "SceneLabV3"
    failures: list[str] = []
    for path in root.rglob("*.cs"):
        meta = path.with_name(path.name + ".meta")
        if not meta.is_file():
            failures.append(f"{path.relative_to(root)} has no .meta")
            continue
        text = meta.read_text(encoding="utf-8")
        if not re.search(r"^guid: [0-9a-f]{32}$", text, re.MULTILINE):
            failures.append(f"{path.relative_to(root)}.meta has no GUID")
        if not re.search(r"^MonoImporter:$", text, re.MULTILINE):
            failures.append(f"{path.relative_to(root)}.meta has no MonoImporter")
    assert not failures, failures
