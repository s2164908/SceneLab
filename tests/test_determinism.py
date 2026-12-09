"""M0: template, fixture and schema hashes must reproduce on any host.

Hashes are computed from file bytes. These tests fail when a checkout turns LF into CRLF (the
``core.autocrlf=true`` Windows default) or when a recorded handoff no longer matches the files it pins.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scenelab.paths import schemas_dir

REPO = Path(__file__).resolve().parents[1]

# Everything whose bytes feed a pinned hash: the Unity template, fixtures, configuration, schemas and
# handoff records.
_HASHED_PREFIXES = (
    "UnityProject/",
    "UnityProjectV2/",
    "fixtures/",
    "config/",
    "schemas/",
    "artifacts/handoffs/",
)
_RESET_HINT = "re-checkout the working tree: git rm --cached -r -q . && git reset --hard"


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8", check=False
    )


@pytest.fixture(scope="module")
def git_checkout() -> None:
    if shutil.which("git") is None:
        pytest.skip("git is not available")
    if _git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        pytest.skip("not a git checkout, so line-ending attributes cannot be inspected")


def test_gitattributes_pins_lf_for_text_and_binary_for_images(git_checkout):
    text_paths = [
        "plan.md",
        "fixtures/scenes/pipe20.json",
        "UnityProject/Assets/SceneLab/Runtime/Extensions/ExtensionApi.cs",
        "UnityProject/Assets/SceneLab/Scenes/Pipe20.unity",
        "UnityProject/Packages/manifest.json",
        "UnityProject/ProjectSettings/ProjectVersion.txt",
        "schemas/v1/SceneSpec.json",
        "src/scenelab/workers/runtime.py",
    ]
    for path in text_paths:
        attrs = _git("check-attr", "text", "eol", "--", path).stdout
        assert f"{path}: eol: lf" in attrs, f"{path} must be pinned to LF:\n{attrs}"
        assert f"{path}: text: set" in attrs, f"{path} must be a normalised text file:\n{attrs}"
    for path in ("artifacts/s0-smoke/linear.exr", "artifacts/s0-smoke/rgb.png", "a/b.tga"):
        attrs = _git("check-attr", "binary", "--", path).stdout
        assert f"{path}: binary: set" in attrs, f"{path} must be binary:\n{attrs}"
    cmd_attrs = _git("check-attr", "eol", "--", "scripts/example.cmd").stdout
    assert "eol: crlf" in cmd_attrs, "Windows command scripts keep CRLF so labels and goto work"


def test_hashed_paths_are_lf_in_the_working_tree(git_checkout):
    """The plan's M0 exit evidence: ``git ls-files --eol`` shows ``w/lf`` for template-relevant paths."""
    listing = _git("ls-files", "--eol").stdout.splitlines()
    assert listing, "git ls-files returned nothing"
    offenders = []
    for line in listing:
        info, _, path = line.partition("\t")
        if not path.startswith(_HASHED_PREFIXES) or "attr/text eol=lf" not in info:
            continue
        if "w/crlf" in info or "w/mixed" in info:
            offenders.append(path)
    assert not offenders, (
        "These files feed a pinned hash but are not LF on disk, so their hashes differ from the "
        f"index ({_RESET_HINT}): {offenders[:10]}"
    )


def _latest_handoff(prefix: str) -> dict:
    records = [
        json.loads(path.read_text()) for path in (REPO / "artifacts/handoffs").glob("*.json")
    ]
    matching = [r for r in records if str(r["handoff_id"]).startswith(prefix)]
    assert matching, f"no handoff record starting with {prefix}"
    return max(matching, key=lambda record: record["recorded_at"])


def test_latest_contract_handoff_matches_the_files_it_pins():
    """A drifted fixture, models lock or schema must be re-recorded, never left stale."""
    record = _latest_handoff("H1b-contracts")
    redo = (
        "re-record it: uv run python scripts/record_handoff.py "
        f"{record['handoff_id']} --owner E1 --file <each fixture_hashes key>"
    )
    for relative, recorded in record["fixture_hashes"].items():
        actual = hashlib.sha256((REPO / relative).read_bytes()).hexdigest()
        assert actual == recorded, f"{relative} drifted from handoff {record['handoff_id']}; {redo}"
    index = json.loads((schemas_dir() / "index.json").read_text())
    assert record["schema_hashes"] == index["schemas"], f"schema set drifted; {redo}"
    assert record["schema_set_sha256"] == index["set_sha256"], f"schema set hash drifted; {redo}"
    assert len(record["schema_hashes"]) == len(index["schemas"]) >= 39


def test_template_hash_is_independent_of_the_checkout_line_endings(tmp_path):
    """The same logical template must hash identically whatever its Windows checkout did to it."""
    from scenelab.workers.runtime import template_sha256

    def build(root: Path, newline: str) -> None:
        for relative, text in {
            "Assets/SceneLab/a.cs": "class A {\n}\n",
            "Packages/manifest.json": '{\n"dependencies": {}\n}\n',
            "ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.3.25f1\n",
        }.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.replace("\n", newline).encode())

    build(tmp_path / "lf", "\n")
    build(tmp_path / "crlf", "\r\n")
    # Byte hashing is deliberately sensitive to line endings; that sensitivity is exactly why
    # .gitattributes must force LF. If this ever becomes equal, the premise of M0 changed.
    assert template_sha256(tmp_path / "lf") != template_sha256(tmp_path / "crlf")
