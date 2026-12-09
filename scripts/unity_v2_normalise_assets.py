"""Make baked Unity text assets deterministic: stable GUIDs and file IDs (S3-B25, T3 "hash stable over 2 builds").

Unity gives every new asset a random GUID and every object inside a new prefab (and every hidden sub-object of a
URP material) a random 64-bit file ID, so two bakes of one input differ byte for byte although the content is the
same (the first run, ``artifacts/jackal-import-r1/``, showed it: meshes identical, materials and prefab not). This
script rewrites them to values derived from names, and only from names:

* GUID of an asset = md5 of ``scenelab.bake:<asset path>`` (the ``.meta`` files and every ``guid:`` that refers to
  one of the baked assets; built-in and package GUIDs are left alone);
* file ID of an object in a prefab = a hash of its place in the hierarchy (child indices and names from the root, the
  component's position in ``m_Component`` and its class), so renaming nothing and reordering nothing gives the same
  IDs; documents are written as Unity writes them, GameObjects by ascending ID, each followed by its components;
* file ID of a random-ID object in a material or other asset = a hash of the asset's path, the object's class and its
  position.

The result loads in Unity as the original did (IDs are only identifiers) and is a fixed point: normalising a
relabelled copy of a normalised tree gives the same bytes (``tests/unity_v2/test_normalise_assets.py``).

    uv run --frozen python scripts/unity_v2_normalise_assets.py <dir> --asset-prefix Assets/SceneLabV2/Catalogue/A01
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

_HEADER = re.compile(r"^--- !u!(\d+) &(-?\d+)( stripped)?\s*$")
_FILE_ID = re.compile(r"fileID: (-?\d+)")
_GUID = re.compile(r"guid: ([0-9a-f]{32})")
_RANDOM_THRESHOLD = (
    10**12
)  # file IDs of generated objects are 64-bit; Unity's fixed ones (2100000, 4300000) are small
_TEXT = {".prefab", ".mat", ".asset", ".meta"}


def _hash_id(key: str) -> int:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:15], 16) + _RANDOM_THRESHOLD


class Document:
    def __init__(self, class_id: int, file_id: int, stripped: str, lines: list[str]) -> None:
        self.class_id = class_id
        self.file_id = file_id
        self.stripped = stripped
        self.lines = lines

    def text(self) -> str:
        return "\n".join(self.lines)

    def scalar(self, key: str) -> str | None:
        prefix = f"  {key}: "
        for line in self.lines:
            if line.startswith(prefix):
                return line[len(prefix) :]
        return None

    def reference(self, key: str) -> int | None:
        value = self.scalar(key)
        if value is None:
            return None
        match = _FILE_ID.search(value)
        return int(match.group(1)) if match else None

    def list_references(self, key: str) -> list[int]:
        out: list[int] = []
        inside = False
        for line in self.lines:
            if line.startswith(f"  {key}:"):
                inside = True
                continue
            if inside:
                if line.startswith("  - "):
                    match = _FILE_ID.search(line)
                    if match:
                        out.append(int(match.group(1)))
                elif not line.startswith("    "):
                    break
        return out


def parse_documents(text: str) -> tuple[list[str], list[Document]]:
    """The two-line YAML preamble and the documents of a Unity text asset."""
    lines = text.split("\n")
    preamble: list[str] = []
    documents: list[Document] = []
    current: Document | None = None
    for line in lines:
        match = _HEADER.match(line)
        if match:
            current = Document(
                int(match.group(1)), int(match.group(2)), match.group(3) or "", [line]
            )
            documents.append(current)
        elif current is None:
            preamble.append(line)
        else:
            current.lines.append(line)
    if documents and documents[-1].lines and documents[-1].lines[-1] == "":
        documents[-1].lines.pop()  # the file's final newline
    return preamble, documents


def render(preamble: list[str], documents: list[Document]) -> str:
    return "\n".join(preamble + [d.text() for d in documents]) + "\n"


def prefab_id_map(documents: list[Document]) -> tuple[dict[int, int], list[Document]]:
    """New file IDs from hierarchy position, and the documents in Unity's order."""
    by_id = {d.file_id: d for d in documents}
    transforms = {d.file_id: d for d in documents if d.class_id == 4}
    roots = [t for t in transforms.values() if t.reference("m_Father") == 0]
    if len(roots) != 1:
        raise ValueError(f"a prefab needs exactly one root transform, found {len(roots)}")
    mapping: dict[int, int] = {}
    order: list[Document] = []

    def visit(transform: Document, key: str) -> None:
        go = by_id[transform.reference("m_GameObject") or 0]
        name = go.scalar("m_Name") or ""
        go_key = f"{key}:{name}"
        mapping[go.file_id] = _hash_id(go_key + "|GameObject")
        order.append(go)
        for position, component_id in enumerate(go.list_references("m_Component")):
            component = by_id[component_id]
            mapping[component_id] = _hash_id(f"{go_key}|{position}|{component.class_id}")
            order.append(component)
        for index, child_id in enumerate(transform.list_references("m_Children")):
            visit(transforms[child_id], f"{go_key}/{index}")

    visit(roots[0], "root")
    unreached = [d for d in documents if d.file_id not in mapping]
    if unreached:
        raise ValueError(
            f"{len(unreached)} prefab objects are not under the root: {[d.class_id for d in unreached][:5]}"
        )
    # Unity writes GameObjects by ascending ID, each with its components after it.
    groups: list[list[Document]] = []
    for document in order:
        if document.class_id == 1:
            groups.append([document])
        else:
            groups[-1].append(document)
    groups.sort(key=lambda group: mapping[group[0].file_id])
    return mapping, [d for group in groups for d in group]


def asset_id_map(documents: list[Document], asset_path: str) -> dict[int, int]:
    """New IDs for the random-ID documents of a non-prefab asset, from the asset's path and the document's class only."""
    mapping: dict[int, int] = {}
    seen: dict[int, int] = {}
    for document in documents:
        if abs(document.file_id) >= _RANDOM_THRESHOLD:
            if document.class_id in seen:
                raise ValueError(
                    f"{asset_path}: two random-ID documents of class {document.class_id}; their order is not stable"
                )
            seen[document.class_id] = document.file_id
            mapping[document.file_id] = _hash_id(f"{asset_path}|{document.class_id}")
    return mapping


def remap_file_ids(text_lines: list[str], mapping: dict[int, int]) -> list[str]:
    def replace(match: re.Match[str]) -> str:
        value = int(match.group(1))
        return f"fileID: {mapping.get(value, value)}"

    return [_FILE_ID.sub(replace, line) for line in text_lines]


def normalise_file(path: Path, asset_path: str, guids: dict[str, str]) -> bool:
    """Rewrite one text asset in place; True when its bytes changed."""
    original = path.read_text(encoding="utf-8")
    text = _GUID.sub(lambda m: "guid: " + guids.get(m.group(1), m.group(1)), original)
    if path.suffix != ".meta":
        preamble, documents = parse_documents(text)
        if path.suffix == ".prefab":
            mapping, documents = prefab_id_map(documents)
        else:
            mapping = asset_id_map(documents, asset_path)
        if path.suffix != ".prefab":
            # Unity writes documents by ascending ID, so a random negative ID puts a hidden sub-object (a URP material's
            # AssetVersion) before the main object and a random positive one after it: fix the order by the new IDs.
            documents = sorted(documents, key=lambda d: mapping.get(d.file_id, d.file_id))
        for document in documents:
            document.lines = remap_file_ids(document.lines, mapping)
            document.file_id = mapping.get(document.file_id, document.file_id)
            document.lines[0] = f"--- !u!{document.class_id} &{document.file_id}{document.stripped}"
        text = render(preamble, documents)
    if text != original:
        path.write_text(text, encoding="utf-8", newline="\n")
        return True
    return False


def normalise_tree(root: Path, asset_prefix: str) -> dict[str, str]:
    """Normalise every text asset under ``root`` (which is ``asset_prefix`` on disk); returns old GUID to new."""
    metas = sorted(root.rglob("*.meta"))
    guids: dict[str, str] = {}
    for meta in metas:
        relative = meta.relative_to(root).as_posix()[: -len(".meta")]
        match = _GUID.search(meta.read_text(encoding="utf-8"))
        if match:
            guids[match.group(1)] = hashlib.md5(
                f"scenelab.bake:{asset_prefix}/{relative}".encode()
            ).hexdigest()
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.suffix in _TEXT:
            relative = path.relative_to(root).as_posix()
            if path.suffix == ".meta":
                relative = relative[: -len(".meta")]
            normalise_file(path, f"{asset_prefix}/{relative}", guids)
    return guids


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--asset-prefix", required=True, help="the directory's path inside the Unity project"
    )
    args = parser.parse_args(argv)
    guids = normalise_tree(args.directory, args.asset_prefix.rstrip("/"))
    print(f"normalised {len(guids)} asset GUIDs under {args.directory}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
