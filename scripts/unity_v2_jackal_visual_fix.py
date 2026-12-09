"""Set the Jackal prefab's visual origins from its URDF (S3-B30 r3; the import defect noted in HANDOFF §6 item 13 (d)).

URDF-Importer v0.5.2 (``scripts/unity_v2_jackal_import.py``) misassigned the chassis visuals' origins. The base kept its
translation but lost its rotation (rpy pi/2, 0, pi/2), so it stood on end, half below the floor. The two fenders
received quarter-turn rotations that belong to no URDF visual, so they rendered as slanted plates. The wheels got
+90 degrees about y where rpy (pi/2, 0, 0) is -90 degrees about z, so they lay flat. Colliders, masses and joints were
not affected.

The importer converts a ROS vector (x forward, y left, z up) to Unity as (-y, z, x), for the STL vertices and the link
frames alike, so a visual whose URDF origin is (R, t) maps a mesh vertex v to C R C^-1 v + C t in its link's frame. This
script writes that rotation and translation into each visual's ``<link>/Visuals/unnamed`` transform, taking the
visuals in the URDF's order, which is the order of ``Visuals``' children. The children below ``unnamed`` keep their
identity transforms. It edits the committed prefab in place, and ``--check`` only reports
(``tests/unity_v2/test_jackal_visuals.py`` runs it), so a re-import with the same importer cannot bring the defect back
unnoticed.

    uv run --frozen python scripts/unity_v2_jackal_visual_fix.py [--check]
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path

from scenelab.cli import emit
from scenelab.paths import repo_root

A01 = Path("UnityProjectV2/Assets/SceneLabV2/Catalogue/A01")
PREFAB = A01 / "jackal_ab_v1.prefab"
URDF = A01 / "source/jackal.urdf"
TOLERANCE = 1e-5

Matrix = list[list[float]]
# ROS (x forward, y left, z up) to Unity (x right, y up, z forward): the importer's conversion of vertices and frames.
ROS_TO_UNITY: Matrix = [[0.0, -1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]


def _mul(a: Matrix, b: Matrix) -> Matrix:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _t(a: Matrix) -> Matrix:
    return [[a[j][i] for j in range(3)] for i in range(3)]


def _rpy(roll: float, pitch: float, yaw: float) -> Matrix:
    cr, sr, cp, sp, cy, sy = (
        math.cos(roll),
        math.sin(roll),
        math.cos(pitch),
        math.sin(pitch),
        math.cos(yaw),
        math.sin(yaw),
    )
    rx = [[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]]
    ry = [[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]]
    rz = [[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]]
    return _mul(rz, _mul(ry, rx))


def _quaternion(m: Matrix) -> tuple[float, float, float, float]:
    """(x, y, z, w) of a rotation matrix, w >= 0 (Shepperd's method)."""
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0:
        s = 2.0 * math.sqrt(1.0 + trace)
        q = ((m[2][1] - m[1][2]) / s, (m[0][2] - m[2][0]) / s, (m[1][0] - m[0][1]) / s, s / 4)
    else:
        i = max(range(3), key=lambda k: m[k][k])
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2.0 * math.sqrt(1.0 + m[i][i] - m[j][j] - m[k][k])
        v = [0.0, 0.0, 0.0]
        v[i] = s / 4
        v[j] = (m[j][i] + m[i][j]) / s
        v[k] = (m[k][i] + m[i][k]) / s
        q = (v[0], v[1], v[2], (m[k][j] - m[j][k]) / s)
    if q[3] < 0:
        q = (-q[0], -q[1], -q[2], -q[3])
    return tuple(0.0 if abs(c) < 1e-12 else round(c, 7) for c in q)  # type: ignore[return-value]


@dataclass(frozen=True)
class Visual:
    link: str
    mesh: str
    rotation: tuple[float, float, float, float]
    position: tuple[float, float, float]


def urdf_visuals(urdf: Path) -> list[Visual]:
    """Every link's visuals in the URDF's order, with the Unity rotation and position their ``unnamed`` node needs."""
    out: list[Visual] = []
    for link in ElementTree.parse(urdf).getroot().iter("link"):
        for visual in link.findall("visual"):
            origin = visual.find("origin")
            xyz = [
                float(v)
                for v in (origin.get("xyz", "0 0 0") if origin is not None else "0 0 0").split()
            ]
            rpy = [
                float(v)
                for v in (origin.get("rpy", "0 0 0") if origin is not None else "0 0 0").split()
            ]
            mesh = visual.find("geometry/mesh")
            name = Path(mesh.get("filename", "")).stem if mesh is not None else ""
            rot = _mul(ROS_TO_UNITY, _mul(_rpy(*rpy), _t(ROS_TO_UNITY)))
            pos = [sum(ROS_TO_UNITY[i][k] * xyz[k] for k in range(3)) for i in range(3)]
            out.append(
                Visual(
                    str(link.get("name")),
                    name,
                    _quaternion(rot),
                    (round(pos[0], 7) + 0.0, round(pos[1], 7) + 0.0, round(pos[2], 7) + 0.0),
                )
            )
    return out


_DOC = re.compile(r"^--- !u!(\d+) &(\d+)[^\n]*\n", re.M)


def _documents(text: str) -> dict[str, tuple[int, int, int]]:
    """fileID -> (class id, start, end) of each YAML document of the prefab."""
    heads = list(_DOC.finditer(text))
    return {
        m.group(2): (
            int(m.group(1)),
            m.start(),
            heads[i + 1].start() if i + 1 < len(heads) else len(text),
        )
        for i, m in enumerate(heads)
    }


def _field(body: str, name: str) -> str | None:
    m = re.search(rf"^  {name}: (.*)$", body, re.M)
    return m.group(1) if m else None


def _vector(value: str) -> tuple[float, ...]:
    return tuple(float(v) for v in re.findall(r"[-+0-9.eE]+(?=[,}])", value))


@dataclass(frozen=True)
class Node:
    transform: str
    link: str
    mesh: str
    rotation: tuple[float, ...]
    position: tuple[float, ...]


def visual_nodes(text: str) -> list[Node]:
    """Each ``<link>/Visuals/unnamed`` transform, in the order of ``Visuals``' children, with the mesh below it."""
    docs = _documents(text)
    body = {fid: text[s:e] for fid, (_, s, e) in docs.items()}
    names = {fid: _field(b, "m_Name") for fid, b in body.items() if docs[fid][0] == 1}
    transforms = {fid: b for fid, b in body.items() if docs[fid][0] == 4}

    def go_name(transform: str) -> str:
        m = re.search(r"m_GameObject: \{fileID: (\d+)\}", transforms[transform])
        return names.get(m.group(1), "") if m else ""

    def children(transform: str) -> list[str]:
        block = re.search(r"m_Children:\n((?:  - \{fileID: \d+\}\n)*)", transforms[transform])
        return re.findall(r"fileID: (\d+)", block.group(1)) if block else []

    def father(transform: str) -> str:
        m = re.search(r"m_Father: \{fileID: (\d+)\}", transforms[transform])
        return m.group(1) if m else "0"

    out: list[Node] = []
    for fid in transforms:
        if go_name(fid) != "Visuals" or father(fid) not in transforms:
            continue
        link = go_name(father(fid))
        for unnamed in children(fid):
            meshes = [go_name(c) for c in children(unnamed)]
            out.append(
                Node(
                    unnamed,
                    link,
                    meshes[0] if meshes else "",
                    _vector(_field(transforms[unnamed], "m_LocalRotation") or ""),
                    _vector(_field(transforms[unnamed], "m_LocalPosition") or ""),
                )
            )
    return out


def plan(text: str, visuals: list[Visual]) -> tuple[list[tuple[Node, Visual]], list[str]]:
    """Pairs each prefab node with its URDF visual (per link, in order); problems when the two do not line up."""
    problems: list[str] = []
    pairs: list[tuple[Node, Visual]] = []
    nodes = visual_nodes(text)
    for link in sorted({v.link for v in visuals} | {n.link for n in nodes}):
        want = [v for v in visuals if v.link == link]
        have = [n for n in nodes if n.link == link]
        if len(want) != len(have):
            problems.append(f"{link}: the URDF has {len(want)} visuals, the prefab {len(have)}")
            continue
        for node, visual in zip(have, want, strict=True):
            if node.mesh != visual.mesh:
                problems.append(
                    f"{link}: the prefab's visual {node.mesh} stands where the URDF has {visual.mesh}"
                )
                continue
            pairs.append((node, visual))
    return pairs, problems


def _same(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    if len(a) != len(b):
        return False
    if len(a) == 4 and sum(x * y for x, y in zip(a, b, strict=True)) < 0:
        b = tuple(-x for x in b)  # q and -q are one rotation
    return all(abs(x - y) <= TOLERANCE for x, y in zip(a, b, strict=True))


def mismatches(text: str, visuals: list[Visual]) -> list[str]:
    pairs, problems = plan(text, visuals)
    for node, visual in pairs:
        if not _same(node.rotation, visual.rotation) or not _same(node.position, visual.position):
            problems.append(
                f"{node.link}/{node.mesh}: rotation {node.rotation} position {node.position}, "
                f"the URDF gives {visual.rotation} {visual.position}"
            )
    return problems


def _euler_hint(q: tuple[float, float, float, float]) -> tuple[float, float, float]:
    """Unity's ZXY Euler angles in degrees (what the inspector shows; editor-only)."""
    x, y, z, w = q
    sx = 2 * (w * x - y * z)
    ex = math.degrees(math.asin(max(-1.0, min(1.0, sx))))
    ey = math.degrees(math.atan2(2 * (w * y + x * z), 1 - 2 * (x * x + y * y)))
    ez = math.degrees(math.atan2(2 * (w * z + x * y), 1 - 2 * (x * x + z * z)))
    return tuple(0.0 if abs(a) < 1e-9 else round(a, 4) for a in (ex, ey, ez))  # type: ignore[return-value]


def _yaml(v: tuple[float, ...], keys: str) -> str:
    return (
        "{"
        + ", ".join(
            f"{k}: {repr(float(c)) if c % 1 else int(c)}" for k, c in zip(keys, v, strict=True)
        )
        + "}"
    )


def fix(text: str, visuals: list[Visual]) -> tuple[str, list[str]]:
    pairs, problems = plan(text, visuals)
    if problems:
        return text, problems
    docs = _documents(text)
    edits: list[tuple[int, int, str]] = []
    for node, visual in pairs:
        _, start, end = docs[node.transform]
        body = text[start:end]
        body = re.sub(
            r"^  m_LocalRotation: .*$",
            "  m_LocalRotation: " + _yaml(visual.rotation, "xyzw"),
            body,
            flags=re.M,
        )
        body = re.sub(
            r"^  m_LocalPosition: .*$",
            "  m_LocalPosition: " + _yaml(visual.position, "xyz"),
            body,
            flags=re.M,
        )
        body = re.sub(
            r"^  m_LocalEulerAnglesHint: .*$",
            "  m_LocalEulerAnglesHint: " + _yaml(_euler_hint(visual.rotation), "xyz"),
            body,
            flags=re.M,
        )
        edits.append((start, end, body))
    for start, end, body in sorted(edits, reverse=True):
        text = text[:start] + body + text[end:]
    return text, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--check", action="store_true", help="report the differences, change nothing"
    )
    args = parser.parse_args(argv)
    root = repo_root()
    text = (root / PREFAB).read_text(encoding="utf-8")
    visuals = urdf_visuals(root / URDF)
    before = mismatches(text, visuals)
    if args.check:
        emit({"prefab": str(PREFAB), "mismatches": before})
        return 1 if before else 0
    fixed, problems = fix(text, visuals)
    if problems:
        emit({"error": "the prefab's visuals do not line up with the URDF's", "problems": problems})
        return 1
    if fixed != text:
        (root / PREFAB).write_bytes(fixed.encode("utf-8"))
    emit({"prefab": str(PREFAB), "fixed": before, "remaining": mismatches(fixed, visuals)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
