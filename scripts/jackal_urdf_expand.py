"""Expand the Clearpath Jackal xacro into the URDF the offline importer reads (S3-B25, T1 to T3).

Asset A01 (``jackal_description`` 0.8.10, BSD-3-Clause, admitted bytes under
``/data/scenelab-assets/admitted/clearpath-jackal/``) ships ``urdf/jackal.urdf.xacro``. ROS's ``xacro`` evaluates
``${...}`` as Python, so it is not run here: this expander handles exactly the constructs the file uses (properties,
one macro with a block parameter, ``xacro:if`` / ``xacro:unless`` on ``$(optenv ...)`` with its default,
arithmetic) with an ``ast``-whitelisted evaluator, and nothing else. It then applies the plan's reductions
(05 §5.1), each recorded in the output's header comment:

* ``xacro:include`` (Gazebo plugins, accessories, OutdoorNav, extras), ``gazebo`` and ``transmission`` blocks are dropped;
* the sensor and mount frames (``imu_link``, ``navsat_link``, ``mid_mount``, ``rear_mount``, ``front_mount``) are
  dropped (05 §5.1 excludes sensor meshes; the massless frames would each get Unity's default 1 kg ArticulationBody);
* the two visual-only fender links are merged into ``chassis_link`` as visuals (they have no mass, no collision and
  a fixed joint at the chassis origin), which leaves six links and five joints: ``base_link``, ``chassis_link``,
  four wheel links; ``base_link_joint`` (fixed) and four continuous wheel joints.

The result is deterministic: same xacro bytes, same URDF bytes. ``--check`` compares a regenerated file with the
committed one.

    uv run --frozen python scripts/jackal_urdf_expand.py \\
        --xacro /data/scenelab-assets/admitted/clearpath-jackal/extracted/jackal-<sha>/jackal_description/urdf/jackal.urdf.xacro \\
        --out UnityProjectV2/Assets/SceneLabV2/Catalogue/A01/source/jackal.urdf [--check]
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import operator
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

XACRO_NS = "http://www.ros.org/wiki/xacro"
_NS = "{" + XACRO_NS + "}"
_EXPR = re.compile(r"\$\{([^}]*)\}")
_OPTENV = re.compile(r"^\$\(optenv\s+(\S+)(?:\s+(.*))?\)$")
_ARG = re.compile(r"^\$\(arg\s+(\S+)\)$")

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos}

DROPPED_LINKS = ("imu_link", "navsat_link", "mid_mount", "rear_mount", "front_mount")
MERGED_FENDERS = ("front_fender_link", "rear_fender_link")


class XacroError(ValueError):
    pass


def evaluate(expression: str, properties: dict[str, float]) -> float:
    """Arithmetic over numbers and property names only; anything else is an error."""

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in properties:
                raise XacroError(f"unknown property {node.id}")
            return properties[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _BINARY[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](walk(node.operand))
        raise XacroError(f"unsupported expression element {type(node).__name__} in {expression!r}")

    return walk(ast.parse(expression.strip(), mode="eval"))


def number(value: float) -> str:
    """An integer-valued number without its decimal point, any other as Python's shortest repr."""
    if value == 0:
        return "0"
    if value == int(value):
        return str(int(value))
    return repr(value)


def substitute(text: str, properties: dict[str, float], strings: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        body = match.group(1).strip()
        if body in strings:
            return strings[body]
        return number(evaluate(body, properties))

    return _EXPR.sub(replace, text)


def condition(value: str, args: dict[str, str] | None = None) -> bool:
    """The truth of an ``xacro:if`` value: ``$(optenv NAME default)`` and ``$(arg name)`` take their defaults."""
    match = _OPTENV.match(value.strip())
    default = value.strip()
    if match:
        default = (match.group(2) or "").strip()
    elif _ARG.match(value.strip()):
        name = _ARG.match(value.strip()).group(1)  # type: ignore[union-attr]
        if args is None or name not in args:
            raise XacroError(f"unknown xacro argument {name}")
        return condition(args[name], args)
    if default in ("", "0", "false", "False"):
        return False
    if default in ("1", "true", "True"):
        return True
    raise XacroError(f"cannot decide the condition {value!r}")


class Expander:
    def __init__(self) -> None:
        self.properties: dict[str, float] = {}
        self.macros: dict[str, tuple[list[str], list[str], ET.Element]] = {}
        self.args: dict[str, str] = {}

    def expand(self, source: ET.Element) -> ET.Element:
        robot = ET.Element("robot", {"name": source.get("name", "robot")})
        self._children(source, robot, {})
        return robot

    def _children(self, parent: ET.Element, out: ET.Element, strings: dict[str, str]) -> None:
        for child in list(parent):
            self._node(child, out, strings)

    def _node(self, node: ET.Element, out: ET.Element, strings: dict[str, str]) -> None:
        tag = node.tag
        if not isinstance(tag, str):
            return
        if tag in ("gazebo", "transmission"):
            return
        if tag.startswith(_NS):
            name = tag[len(_NS) :]
            if name == "property":
                self.properties[node.attrib["name"]] = evaluate(
                    substitute(node.attrib["value"], self.properties, strings), self.properties
                )
            elif name == "macro":
                params = node.attrib.get("params", "").split()
                plain = [p for p in params if not p.startswith("*")]
                blocks = [p[1:] for p in params if p.startswith("*")]
                self.macros[node.attrib["name"]] = (plain, blocks, node)
            elif name == "arg":
                self.args[node.attrib["name"]] = node.attrib.get("default", "")
            elif name == "include":
                return  # dropped: the plan removes the Gazebo, accessory, OutdoorNav and extras includes
            elif name in ("if", "unless"):
                holds = condition(node.attrib["value"], self.args)
                if holds == (name == "if"):
                    self._children(node, out, strings)
            elif name == "insert_block":
                block = self._blocks[node.attrib["name"]]
                for item in block:
                    self._node(item, out, strings)
            elif name in self.macros:
                plain, blocks, macro = self.macros[name]
                local = dict(strings)
                for p in plain:
                    local[p] = node.attrib[p]
                saved = getattr(self, "_blocks", {})
                self._blocks = {b: list(node)[i : i + 1] for i, b in enumerate(blocks)}
                self._children(macro, out, local)
                self._blocks = saved
            else:
                raise XacroError(f"unsupported xacro element {name}")
            return
        element = ET.SubElement(out, tag)
        for key, value in node.attrib.items():
            element.set(key, " ".join(substitute(value, self.properties, strings).split()))
        if node.text and node.text.strip():
            element.text = substitute(node.text.strip(), self.properties, strings)
        self._children(node, element, strings)


def reduce_robot(robot: ET.Element) -> ET.Element:
    """The plan's reductions: drop sensors and mount frames, merge the visual-only fenders into the chassis."""
    links = {link.get("name"): link for link in robot.findall("link")}
    joints = {joint.get("name"): joint for joint in robot.findall("joint")}
    chassis = links["chassis_link"]
    for fender in MERGED_FENDERS:
        link = links[fender]
        joint = next(j for j in joints.values() if j.find("child").get("link") == fender)  # type: ignore[union-attr]
        if link.find("collision") is not None or link.find("inertial") is not None:
            raise XacroError(f"{fender} is not visual-only")
        origin = joint.find("origin")
        for visual in link.findall("visual"):
            merged = copy.deepcopy(visual)
            if origin is not None and (
                origin.get("xyz") != "0 0 0" or origin.get("rpy") != "0 0 0"
            ):
                inner = merged.find("origin")
                if inner is not None and (
                    inner.get("xyz", "0 0 0") != "0 0 0" or inner.get("rpy", "0 0 0") != "0 0 0"
                ):
                    raise XacroError(f"{fender}: both the joint and its visual have an origin")
                if inner is None:
                    inner = ET.Element("origin")
                    merged.insert(0, inner)
                inner.set("xyz", origin.get("xyz", "0 0 0"))
                inner.set("rpy", origin.get("rpy", "0 0 0"))
            chassis.insert(list(chassis).index(chassis.find("collision")), merged)  # type: ignore[arg-type]
        robot.remove(link)
        robot.remove(joint)
        del links[fender]
        del joints[joint.get("name")]
    robot[:] = _ordered(robot)
    for name in DROPPED_LINKS:
        link = links.pop(name)
        robot.remove(link)
        for joint in [
            j
            for j in joints.values()
            if name in (j.find("child").get("link"), j.find("parent").get("link"))
        ]:  # type: ignore[union-attr]
            robot.remove(joint)
            del joints[joint.get("name")]
    return robot


def _ordered(robot: ET.Element) -> list[ET.Element]:
    """Materials first, then the chassis chain, then the wheels in a fixed order: a stable layout for diffs."""
    names = ["base_link", "base_link_joint", "chassis_link"]
    for wheel in ("front_left", "front_right", "rear_left", "rear_right"):
        names += [wheel + "_wheel_link", wheel + "_wheel"]
    by_name = {e.get("name"): e for e in robot if e.tag in ("link", "joint")}
    ordered = [e for e in robot if e.tag == "material"]
    ordered += [by_name.pop(n) for n in names if n in by_name]
    ordered += list(by_name.values())
    return ordered


def render(robot: ET.Element, source_sha256: str) -> str:
    ET.indent(robot, space="  ")
    body = ET.tostring(robot, encoding="unicode")
    header = (
        '<?xml version="1.0"?>\n'
        "<!-- Clearpath Jackal, expanded for the offline URDF import (S3-B25, T1 to T3).\n"
        "     Source: jackal_description 0.8.10, jackal/jackal commit 4ddf9b578bb7abce1115c8dc59d8b7f86aa9268c,\n"
        f"     urdf/jackal.urdf.xacro sha256 {source_sha256}.\n"
        "     Copyright 2021 Clearpath Robotics Inc., BSD-3-Clause (docs/stage3/assets/LICENSES/).\n"
        "     Generated by scripts/jackal_urdf_expand.py; do not edit by hand. Reductions: includes, gazebo and\n"
        "     transmission blocks dropped; imu, navsat and mount frames dropped (sensors are out of scope and the\n"
        "     massless frames would each become a 1 kg ArticulationBody); the two visual-only fender links merged\n"
        "     into chassis_link. Links: base_link, chassis_link, four wheels. Joints: base_link_joint (fixed), four\n"
        "     continuous wheel joints. package:// paths are kept: the importer resolves them against this file. -->\n"
    )
    return header + body + "\n"


def expand_file(xacro: Path) -> str:
    data = xacro.read_bytes()
    text = data.decode("utf-8")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise XacroError("the xacro declares entities")
    source = ET.fromstring(text)
    robot = Expander().expand(source)
    return render(reduce_robot(robot), hashlib.sha256(data).hexdigest())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--xacro", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--check", action="store_true", help="fail if --out differs from the expansion"
    )
    args = parser.parse_args(argv)
    urdf = expand_file(args.xacro)
    if args.check:
        if not args.out.is_file() or args.out.read_text(encoding="utf-8") != urdf:
            print(f"{args.out} differs from the expansion of {args.xacro}", file=sys.stderr)
            return 1
        print("up to date")
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(urdf, encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
