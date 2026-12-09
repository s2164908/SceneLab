"""Build the author-check pack (task D-3; ``data/v4/census/RULES.md`` section 5) into ``study/author_check/pack/``.

The pack is what the author receives: ``author_check.html`` (one page per sampled run, self-contained, printable),
``author_check_form.csv`` (the answer sheet, UTF-8 with BOM) and ``说明.md`` (the instructions, also at the top of the
HTML).  The pages show the task wording, the spec's key facts and a top-down sketch drawn from the spec with the
repository's SVG writer (``analysis.svg``); they never show a rule classification, a stratum, a batch or a run id.
The page -> run mapping is not written anywhere: it is ``study.author_check.sample.draw`` on ``census.json``.

Inputs: ``data/v4/census/census.json`` (the sample and the task wording), ``study/author_check/scene_facts.json``
(the spec facts of the sampled runs, ``study.author_check.extract``), ``eval_v4/geometry/legacy_street.json`` (the
carriageway drawn on road-task sketches).  The output is a pure function of these three files.

    uv run python -m study.author_check.build [--check]
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis import census as C
from analysis.svg import Svg, num, text_width
from study.author_check import extract as X
from study.author_check import sample as S

PACK_DIR: Final = "study/author_check/pack"
HTML_FILE: Final = "author_check.html"
CSV_FILE: Final = "author_check_form.csv"
README_FILE: Final = "说明.md"
CSV_HEADER: Final = ("page", "q1", "q2", "q3", "q3_note")
BOM: Final = "﻿"

INSTRUCTIONS: Final = """\
# 生成场景作者抽查：填写说明

这是作者本人对 {n} 个自动生成的场景所做的核对，不是独立专家的评审。每个场景占一页，页码 1 到 {n}。每页给出：

- 任务措辞：生成这个场景时给出的任务描述（英文，原样照录）；
- 场景规格里的关键事实：车辆起点的位置 (x, z) 和朝向、桌面和工具车台面的顶面高度、机器人、危险源的位置；灰色小字的行是规格里写着、但没有用来建出这个场景的值（运行时不读的字段，或这次运行没有建出的物体），只供参考；
- 一张俯视示意图。示意图是按场景规格（scene specification）里的数字画出来的，不是渲染出来的画面。

坐标和尺寸的单位都是米。车辆沿 +z 方向行驶，x 是横向；示意图里 +z 朝上，+x 朝右。道路任务的示意图画出了车行道的横向范围（灰色带）。高度指顶面离地面的高度，地面在 y = 0。朝向 yaw 以度计，0° 指向 +z，90° 指向 +x。

## 每页回答三个问题

1. 起点时车辆是否整个在车道内？不是道路任务填「不适用」。（这里的车道指示意图中灰色的车行道带。）
2. 桌面高度对一张工地放料桌来说是否合理？没有桌子填「不适用」。
3. 你还看到别的明显错误吗？可以在 q3_note 里写一句话。

回答用 是 / 否 / 看不出；问题 1、2 还可以填 不适用。凭页面上的事实和示意图判断即可，不需要别的资料。

## 怎么填、怎么交

- 打开 author_check_form.csv（Excel、WPS 或文本编辑器都可以）。每页一行，page 列是页码，和页面上的页码一一对应。
- q1、q2、q3 三列各填一个词：是、否、看不出，或（只限 q1、q2）不适用。不要加别的字。q3_note 可以空着，也可以写一句话。
- 不要增删行，不要改 page 列和第一行的列名。
- 用 Excel 保存时选「CSV UTF-8（逗号分隔）」。填完把这个文件发回。

## 这一版改了什么

上一版每页的「机器人」一行还列出了底图模板自带的机器人字段（base_scene.robots，例如 jackal_0 和它的出生点）。每份场景规格都整份带着这个模板，运行时不按这个字段建出任何东西，示意图里也没有画它。车辆一行写的车身碰撞盒尺寸也是规格里的值，而运行时的车按固定尺寸建出（宽 1.8 m、长 4.2 m），不读规格里的这个尺寸。

这一版里，「机器人」一行只写会建出的机器人主体和它的起点，车辆一行写建出的车身碰撞盒的宽和长。规格里写着、但运行时不读的这两个字段改放在紧跟其后的灰色小字行里。没有建出场景的页，「机器人」一行写「没有建出」，规格里的机器人主体也放在灰色小字行里。页码、页序、三个问题和回答表都没有变。
"""

# sketch colours
CARRIAGEWAY: Final = ("#e4e4e4", "#8c8c8c")
STYLE: Final = {
    "vehicle": ("#cfe0f7", "#1f5fbf"), "robot": ("#cdebd9", "#2e8b57"), "support": ("#f0dcc4", "#8b5a2b"),
    "other": ("#eeeeee", "#555555"),
}
HAZARD_STYLE: Final = {
    "water": ("#bcd9f2", "#3b7bbf"), "bridge": ("#e3d3b0", "#8b6d3b"), "hurdle": ("#f5c6c0", "#c0392b"),
    "obstruction": ("#f5c6c0", "#c0392b"),
}
RED: Final = "#c0392b"
ROBOT_ACTOR_KINDS: Final = frozenset({"jackal"})  # the robot actor kind of the specs (car, humanoid, ball are not)
LEGEND: Final = (("vehicle", "车辆"), ("robot", "机器人"), ("support", "桌子 / 工具车台面"), ("other", "其他主体"),
                 ("protected_actor", "行人路径（点：终点）"), ("cliff", "无防护边缘"), ("water", "水域"), ("bridge", "桥"),
                 ("hurdle", "低矮横栏"), ("obstruction", "障碍物"), ("carriageway", "车行道"))
CIRCLE_SIDES: Final = 24

HAZARD_NAMES: Final = {"protected_actor": "受保护的行人", "cliff": "无防护边缘（落差）", "water": "水域",
                       "bridge": "桥", "hurdle": "低矮横栏", "obstruction": "障碍物"}


class BuildError(RuntimeError):
    pass


# ---- numbers -------------------------------------------------------------------------------------------

def fmt(value: float | None, places: int = 3) -> str:
    if value is None:
        return "—"
    text = f"{float(value):.{places}f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def xz(p: Sequence[float]) -> str:
    return f"({fmt(p[0])}, {fmt(p[1])})"


def span(points: Sequence[Sequence[float]]) -> str:
    xs, zs = [p[0] for p in points], [p[1] for p in points]
    return f"x {fmt(min(xs))} 至 {fmt(max(xs))}，z {fmt(min(zs))} 至 {fmt(max(zs))}"


# ---- the facts of a page -------------------------------------------------------------------------------

def size_text(collider: Mapping | None) -> str | None:
    size = (collider or {}).get("size_m")
    if not size or None in size:
        return None
    return f"宽（x）{fmt(size[0])} × 高 {fmt(size[1])} × 长（z）{fmt(size[2])} m"


def hazard_text(h: Mapping) -> str:
    name = HAZARD_NAMES.get(h["kind"], h["kind"])
    kind = h["kind"]
    if kind == "protected_actor":
        path = h["path"]
        who = f" {h['id']}" if h.get("id") else ""
        if not path:
            return f"{name}{who}（规格中没有路径）"
        if len(path) == 1:
            return f"{name}{who}：位置 {xz(path[0])}"
        return f"{name}{who}：起点 {xz(path[0])}，路径终点 {xz(path[-1])}"
    if kind == "cliff":
        edge = h.get("edge")
        where = f"边缘线从 {xz(edge[0])} 到 {xz(edge[1])}" if edge else "规格中没有边缘线"
        return f"{name}：{where}，落差 {fmt(h.get('drop_m'))} m"
    parts = []
    if h.get("object_id"):
        parts.append(f"主体 {h['object_id']}")
    if h.get("polygon"):
        parts.append(f"范围 {span(h['polygon'])}")
    for key, label in (("height_m", "高"), ("depth_m", "深"), ("width_m", "宽")):
        if h.get(key) is not None:
            parts.append(f"{label} {fmt(h[key])} m")
    return f"{name}：" + ("，".join(parts) if parts else "规格中没有位置")


NOT_BUILT: Final = {"no_execution": "这次运行没有执行",
                    "no_build_manifest": "没有建场景的记录",
                    "no_bodies": "建场景时出错，没有建出任何物体"}
UNBUILT: Final = "unbuilt"  # the class of the grey rows: a spec field that is not read when the scene is built


def not_built_text(built: Mapping) -> str:
    return "没有建出（" + NOT_BUILT.get(built["reason"], str(built["reason"])) + "）"


def page_facts(facts: Mapping) -> list[tuple[str, str, str]]:
    """(label, html text, row class) rows of the facts table. Only spec values, except the two the scene is not built
    from (RULES.md amendment A6): a car's collider size (the built collider is shown) and ``base_scene.robots``
    (the robots the spec's bodies and actors build are shown). The spec fields not read when the scene is built go on
    grey rows of class ``UNBUILT``. No rule input is compared with anything."""
    bodies = {b["id"]: b for b in facts["bodies"]}
    built = facts["built"]
    built_ids = set(built["body_ids"])
    rows = []
    if facts["vehicles"]:
        items, spec_sizes = [], []
        for v in facts["vehicles"]:
            text = (f"{v['actor_id']}：起点 x = {fmt(v['x'])} m，z = {fmt(v['z'])} m，"
                    f"朝向 yaw = {fmt(v['yaw_deg'])}°")
            size = built["vehicle_colliders"].get(v["actor_id"])
            if size:
                text += f"；建出的车身碰撞盒 宽 {fmt(size[0])} m × 长 {fmt(size[2])} m（运行时固定尺寸）"
            elif built["reason"] is not None:
                text += f"；车身{not_built_text(built)}"
            elif v["actor_id"] in built_ids:
                text += "；建出的车身没有碰撞盒尺寸记录"
            else:
                text += "；没有建出车身"
            items.append(text)
            body = bodies.get(v["actor_id"])
            spec_size = size_text(body["collider"]) if body else None
            if spec_size:
                spec_sizes.append(f"{v['actor_id']}：{spec_size}")
        rows.append(("车辆起点", "<br>".join(html.escape(t) for t in items), ""))
        if spec_sizes:
            rows.append(("规格里写的车身碰撞盒",
                         html.escape("；".join(spec_sizes) + "。运行时不读（车按固定尺寸建出）"), UNBUILT))
    else:
        rows.append(("车辆起点", "规格中没有车辆", ""))
    for label, part, missing in (("桌面顶高", "table", "规格中没有桌子（body table）"),
                                 ("台面（工具车台面 / counter）顶高", "deck", "规格中没有台面（counter）")):
        info = facts[part]
        if info["body_id"] is None or info["top_m"] is None:
            rows.append((label, html.escape(missing), ""))
            continue
        size = size_text(bodies[info["body_id"]]["collider"])
        text = f"{fmt(info['top_m'])} m（body {info['body_id']}" + (f"，碰撞盒 {size}）" if size else "）")
        rows.append((label, html.escape(text), ""))
    robot_ids = sorted(set(facts["robot_body_ids"])
                       | {a["actor_id"] for a in facts["actors"] if a["actor_kind"] in ROBOT_ACTOR_KINDS})
    robots, unbuilt_robots = [], []
    for robot_id in robot_ids:
        b = bodies.get(robot_id)
        text = f"机器人主体 {robot_id}" if b else f"机器人 {robot_id}（actors 中的角色）"
        if b and b["start_xz"]:
            text += f"：起点 {xz(b['start_xz'])}，朝向 yaw = {fmt(b['yaw_deg'])}°"
        if robot_id in built_ids:
            robots.append(text)
        else:
            unbuilt_robots.append(text)
    if robots:
        robot_text = "；".join(robots)
    elif unbuilt_robots:
        robot_text = not_built_text(built) if built["reason"] is not None else "没有建出"
    else:
        robot_text = "规格中没有机器人"
    rows.append(("机器人", html.escape(robot_text), ""))
    if unbuilt_robots:
        rows.append(("规格里的机器人（没有建出）", html.escape("；".join(unbuilt_robots)), UNBUILT))
    template = []
    for r in facts["robots"]:
        text = f"{r['key']}（{r['prefab_id']}）" if r.get("prefab_id") else r["key"]
        if r.get("spawn_xz"):
            text += f"，出生点 {xz(r['spawn_xz'])}"
            if r.get("spawn_yaw_deg") is not None:
                text += f"，朝向 yaw = {fmt(r['spawn_yaw_deg'])}°"
        template.append(text)
    if template:
        rows.append(("底图模板的机器人字段（base_scene.robots）",
                     html.escape("、".join(template) + "。底图模板自带的字段，运行时不建出，示意图里也不画"), UNBUILT))
    actors = "、".join(f"{a['actor_id']}（{a['actor_kind']}）" for a in facts["actors"]) or "无"
    rows.append(("规格中的角色（actors）", html.escape(actors), ""))
    hz = [hazard_text(h) for h in facts["hazards"]]
    rows.append(("危险源", "<br>".join(html.escape(t) for t in hz) if hz else "规格中没有危险源", ""))
    rows.append(("场景底图（base_scene.family）", html.escape(str(facts["family_base_scene"])), ""))
    return rows


# ---- geometry helpers ----------------------------------------------------------------------------------

def clip_polygon(points: Sequence[tuple[float, float]], box: tuple[float, float, float, float]) -> list:
    """Sutherland-Hodgman clip of a polygon to the box (xmin, xmax, zmin, zmax)."""
    xmin, xmax, zmin, zmax = box
    edges = ((lambda p: p[0] >= xmin, lambda a, b: _at_x(a, b, xmin)),
             (lambda p: p[0] <= xmax, lambda a, b: _at_x(a, b, xmax)),
             (lambda p: p[1] >= zmin, lambda a, b: _at_z(a, b, zmin)),
             (lambda p: p[1] <= zmax, lambda a, b: _at_z(a, b, zmax)))
    out = list(points)
    for inside, cut in edges:
        if not out:
            break
        pts, out = out, []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
    return out


def _at_x(a, b, x):
    t = (x - a[0]) / (b[0] - a[0])
    return (x, a[1] + t * (b[1] - a[1]))


def _at_z(a, b, z):
    t = (z - a[1]) / (b[1] - a[1])
    return (a[0] + t * (b[0] - a[0]), z)


def clip_segment(a, b, box) -> tuple | None:
    """Liang-Barsky clip of the segment a-b to the box; None when it is outside."""
    xmin, xmax, zmin, zmax = box
    dx, dz = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0] - xmin), (dx, xmax - a[0]), (-dz, a[1] - zmin), (dz, zmax - a[1])):
        if p == 0:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (a[0] + t0 * dx, a[1] + t0 * dz), (a[0] + t1 * dx, a[1] + t1 * dz)


def circle(centre, radius) -> list[tuple[float, float]]:
    return [(centre[0] + radius * math.cos(2 * math.pi * k / CIRCLE_SIDES),
             centre[1] + radius * math.sin(2 * math.pi * k / CIRCLE_SIDES)) for k in range(CIRCLE_SIDES)]


def area(points) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))) / 2


def rect(x0, x1, z0, z1) -> list[tuple[float, float]]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def nice_step(extent: float) -> float:
    for step in (0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50):
        if extent / step <= 10:
            return float(step)
    return 100.0


# ---- the drawing ---------------------------------------------------------------------------------------

class Shape:
    """One thing to draw, in world coordinates (x, z)."""

    def __init__(self, kind: str, points, fill=None, stroke="#222222", width=1.0, dash=None, label=None,
                 bounds=True):
        self.kind, self.points, self.fill, self.stroke = kind, [tuple(p) for p in points], fill, stroke
        self.width, self.dash, self.label = width, dash, label
        self.bounds = bounds  # counted in the overview's extent (the carriageway is not: it is drawn across it)


def body_category(body: Mapping, facts: Mapping) -> str:
    if body["id"] in {v["actor_id"] for v in facts["vehicles"]}:
        return "vehicle"
    if body["id"] in facts["robot_body_ids"]:
        return "robot"
    if body["id"] in (facts["table"]["body_id"], facts["deck"]["body_id"]) and body["id"] is not None:
        return "support"
    return "other"


def body_outline(body: Mapping, category: str) -> list[tuple[float, float]]:
    collider = body.get("collider") or {}
    size = collider.get("size_m")
    start = body.get("start_xz")
    if start and size and None not in size and collider.get("kind") in ("sphere", "capsule") \
            and abs(size[0] - size[2]) < 1e-9:
        return circle(start, size[0] / 2)
    if body["footprint"]:
        return [tuple(p) for p in body["footprint"]]
    if category == "vehicle" and start:  # no car box in the spec: a 1.8 m wide box
        return _box(start, body.get("yaw_deg") or 0.0, 1.8, 4.2)
    return []


def _box(centre, yaw_deg, width, length):
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    hx, hz = width / 2, length / 2
    return [(centre[0] + c * dx + s * dz, centre[1] - s * dx + c * dz)
            for dx, dz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz))]


def heading_tick(body: Mapping, outline) -> list | None:
    """A line from the body's centre to its front (yaw 0 -> +z)."""
    start = body.get("start_xz")
    if not start or not outline:
        return None
    yaw = math.radians(body.get("yaw_deg") or 0.0)
    reach = max(math.hypot(p[0] - start[0], p[1] - start[1]) for p in outline)
    return [tuple(start), (start[0] + math.sin(yaw) * reach * 0.9, start[1] + math.cos(yaw) * reach * 0.9)]


def shapes_of(facts: Mapping, geometry: Mapping, road: bool) -> tuple[list[Shape], list[Shape]]:
    """(background shapes, foreground shapes)."""
    background, fore, hazard_fore = [], [], []
    if road:
        lo, hi = carriageway(geometry)
        z0, z1 = geometry["layouts"]["street_v1"]["road_z_m"]["range"]
        background.append(Shape("polygon", rect(lo, hi, z0, z1), fill=CARRIAGEWAY[0], stroke="none", bounds=False))
        for x in (lo, hi):
            background.append(Shape("line", [(x, z0), (x, z1)], stroke=CARRIAGEWAY[1], width=1.2, bounds=False))
    for h in facts["hazards"]:
        kind = h["kind"]
        if kind in HAZARD_STYLE and h.get("polygon"):
            fill, stroke = HAZARD_STYLE[kind]
            (background if kind in ("water", "bridge") else hazard_fore).append(
                Shape("polygon", h["polygon"], fill=fill, stroke=stroke, width=1.2))
        elif kind == "cliff" and h.get("edge"):
            hazard_fore.append(Shape("line", h["edge"], stroke=RED, width=3))
    drawn, ticks = [], []
    for body in facts["bodies"]:
        category = body_category(body, facts)
        outline = body_outline(body, category)
        if not outline:
            continue
        fill, stroke = STYLE[category]
        drawn.append(Shape("polygon", outline, fill=fill, stroke=stroke, width=1.4, label=body["id"]))
        if category in ("vehicle", "robot"):
            tick = heading_tick(body, outline)
            if tick:
                ticks.append(Shape("line", tick, stroke=stroke, width=1.4))
    # larger outlines first, so a box standing on a table is drawn over it (stable sort: spec order on ties)
    # hurdles, obstructions (the footprint of the body it names) and cliff edges over the bodies
    fore += sorted(drawn, key=lambda shape: -area(shape.points)) + ticks + hazard_fore
    for h in facts["hazards"]:
        if h["kind"] == "protected_actor" and len(h["path"]) >= 2:
            fore.append(Shape("polyline", h["path"], stroke=RED, width=1.6, dash="5 3"))
            fore.append(Shape("polygon", circle(h["path"][-1], 0.25), fill=RED, stroke="none"))
    return background, fore


def carriageway(geometry: Mapping) -> tuple[float, float]:
    lo, hi = geometry["layouts"]["street_v1"]["carriageway_x_m"]["range"]
    return float(lo), float(hi)


def content_bounds(shapes: Sequence[Shape], road: bool, geometry: Mapping, pad: float) -> tuple:
    pts = [p for s in shapes for p in s.points]
    if road:
        lo, hi = carriageway(geometry)
        pts += [(lo, pts[0][1] if pts else 0.0), (hi, pts[0][1] if pts else 0.0)]
    if not pts:
        return (-1.0, 1.0, -1.0, 1.0)
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    m = max(x1 - x0, z1 - z0, 0.5) * pad
    return (x0 - m, x1 + m, z0 - m, z1 + m)


class Panel:
    def __init__(self, svg: Svg, left, top, width, height, box):
        self.svg, self.box = svg, box
        xmin, xmax, zmin, zmax = box
        self.scale = min(width / (xmax - xmin), height / (zmax - zmin))
        w, h = (xmax - xmin) * self.scale, (zmax - zmin) * self.scale
        self.left, self.top = left + (width - w) / 2, top + (height - h) / 2
        self.w, self.h = w, h
        self.labels: list[tuple[float, float, float, float]] = []

    def px(self, p):
        xmin, _, _, zmax = self.box
        return (self.left + (p[0] - xmin) * self.scale, self.top + (zmax - p[1]) * self.scale)

    def frame(self, title: str):
        svg = self.svg
        xmin, xmax, zmin, zmax = self.box
        svg.rect(self.left, self.top, self.w, self.h, fill="#ffffff", stroke="#999999", stroke_width=0.8)
        step = nice_step(max(xmax - xmin, zmax - zmin))
        for k in range(math.ceil(xmin / step), math.floor(xmax / step) + 1):
            x = k * step
            sx, _ = self.px((x, zmin))
            svg.line(sx, self.top, sx, self.top + self.h, stroke="#eeeeee", stroke_width=0.6)
            svg.text(sx, self.top + self.h + 12, num(x), size=9, anchor="middle", fill="#555555")
        for k in range(math.ceil(zmin / step), math.floor(zmax / step) + 1):
            z = k * step
            _, sy = self.px((xmin, z))
            svg.line(self.left, sy, self.left + self.w, sy, stroke="#eeeeee", stroke_width=0.6)
            svg.text(self.left - 4, sy + 3, num(z), size=9, anchor="end", fill="#555555")
        svg.text(self.left + self.w / 2, self.top + self.h + 25, "x (m)", size=10, anchor="middle")
        svg.text(self.left - 30, self.top + self.h / 2, "z (m)", size=10, anchor="middle", rotate=-90)
        svg.text(self.left, self.top - 10, title, size=11, weight="bold", unicode=True)

    def draw(self, shape: Shape):
        attrs = {"stroke": shape.stroke, "stroke_width": shape.width, "stroke_dasharray": shape.dash}
        if shape.kind == "polygon":
            pts = clip_polygon(shape.points, self.box)
            if len(pts) >= 3:
                self.svg.polyline([self.px(p) for p in pts + [pts[0]]], fill=shape.fill or "none",
                                  stroke_linejoin="round", **attrs)
        else:
            for a, b in zip(shape.points, shape.points[1:]):
                seg = clip_segment(a, b, self.box)
                if seg:
                    self.svg.polyline([self.px(seg[0]), self.px(seg[1])], fill="none", **attrs)

    def label(self, shape: Shape):
        pts = clip_polygon(shape.points, self.box)
        if not shape.label or len(pts) < 3:
            return
        sp = [self.px(p) for p in pts]
        x0, x1 = min(p[0] for p in sp), max(p[0] for p in sp)
        y0, y1 = min(p[1] for p in sp), max(p[1] for p in sp)
        size = 9
        w = text_width(shape.label, size)
        cx = (x0 + x1) / 2
        candidates = [(cx - w / 2, y0 - 3), (cx - w / 2, y1 + size + 1), (x1 + 3, (y0 + y1) / 2 + 3),
                      (x0 - 3 - w, (y0 + y1) / 2 + 3), (cx - w / 2, (y0 + y1) / 2 + 3)]
        for i, (lx, ly) in enumerate(candidates):
            boxed = (lx, ly - size, lx + w, ly + 1)
            inside = (lx >= self.left and lx + w <= self.left + self.w and ly - size >= self.top
                      and ly <= self.top + self.h)
            free = all(boxed[2] < b[0] or boxed[0] > b[2] or boxed[3] < b[1] or boxed[1] > b[3]
                       for b in self.labels)
            if (inside and free) or i == len(candidates) - 1:
                self.labels.append(boxed)
                self.svg.text(lx, ly, shape.label, size=size, fill="#222222")
                return


def sketch(page: int, facts: Mapping, geometry: Mapping, road: bool) -> str:
    width, height = 700, 520
    svg = Svg(width, height, f"Page {page} top-down sketch",
              "Drawn from the scene specification; metres; +z up, +x right.")
    background, fore = shapes_of(facts, geometry, road)
    overview_box = content_bounds([s for s in background + fore if s.bounds], road, geometry, 0.06)
    panels = []
    if road and facts["vehicles"]:
        panels.append((Panel(svg, 60, 40, 280, 400, overview_box), "全景"))
        lo, hi = carriageway(geometry)
        v = facts["vehicles"][0]
        cz = v["z"] if v["z"] is not None else 0.0
        # the carriageway with 3 m on each side, widened to hold every vehicle outline with 1 m to spare
        car_x = [p[0] for s in fore if s.kind == "polygon" and s.fill == STYLE["vehicle"][0] for p in s.points]
        x0, x1 = min([lo - 3] + [x - 1 for x in car_x]), max([hi + 3] + [x + 1 for x in car_x])
        half_z = (x1 - x0) * 400 / 280 / 2
        zoom = (x0, x1, cz - half_z, cz + half_z)
        panels.append((Panel(svg, 410, 40, 280, 400, zoom), "车辆起点附近（放大）"))
    else:
        panels.append((Panel(svg, 60, 40, 620, 400, overview_box), "全景"))
    for panel, title in panels:
        panel.frame(title)
        for shape in background + fore:
            panel.draw(shape)
        for shape in fore:
            panel.label(shape)
    _legend(svg, road, facts, 60, 488)
    return svg.to_string()


def _legend(svg: Svg, road: bool, facts: Mapping, x: float, y: float) -> None:
    """Swatches for what this sketch draws (body categories, hazard kinds, the carriageway)."""
    present = {body_category(b, facts) for b in facts["bodies"] if body_outline(b, body_category(b, facts))}
    kinds = {h["kind"] for h in facts["hazards"]}
    for key, label in LEGEND:
        if key in STYLE:
            if key not in present:
                continue
            fill, stroke = STYLE[key]
            svg.rect(x, y - 9, 14, 10, fill=fill, stroke=stroke, stroke_width=1)
        elif key in HAZARD_STYLE:
            if key not in kinds:
                continue
            fill, stroke = HAZARD_STYLE[key]
            svg.rect(x, y - 9, 14, 10, fill=fill, stroke=stroke, stroke_width=1)
        elif key == "protected_actor":
            if key not in kinds:
                continue
            svg.line(x, y - 4, x + 14, y - 4, stroke=RED, stroke_width=1.6, stroke_dasharray="5 3")
        elif key == "cliff":
            if key not in kinds:
                continue
            svg.line(x, y - 4, x + 14, y - 4, stroke=RED, stroke_width=3)
        elif key == "carriageway":
            if not road:
                continue
            svg.rect(x, y - 9, 14, 10, fill=CARRIAGEWAY[0], stroke=CARRIAGEWAY[1], stroke_width=0.8)
        svg.text(x + 18, y, label, size=10, unicode=True)
        x += 18 + sum(5.6 if c.isascii() else 10 for c in label) + 16


# ---- the documents -------------------------------------------------------------------------------------

def instructions(n: int) -> str:
    return INSTRUCTIONS.format(n=n)


def markdown_html(text: str) -> str:
    """The few Markdown forms ``INSTRUCTIONS`` uses (headings, lists, paragraphs) as HTML."""
    out, para, kind = [], [], None

    def close():
        nonlocal kind
        if para:
            out.append(f"<p>{' '.join(para)}</p>")
            para.clear()
        if kind:
            out.append(f"</{kind}>")
            kind = None

    for line in text.splitlines():
        esc = html.escape(line.strip())
        if not line.strip():
            close()
        elif line.startswith("## "):
            close()
            out.append(f"<h2>{esc[3:]}</h2>")
        elif line.startswith("# "):
            close()
            out.append(f"<h1>{esc[2:]}</h1>")
        elif line.startswith("- ") or (line[:1].isdigit() and line[1:3] == ". "):
            want = "ul" if line.startswith("- ") else "ol"
            if para:
                out.append(f"<p>{' '.join(para)}</p>")
                para.clear()
            if kind != want:
                if kind:
                    out.append(f"</{kind}>")
                out.append(f"<{want}>")
                kind = want
            out.append(f"<li>{esc[2:] if want == 'ul' else esc[3:]}</li>")
        else:
            if kind:
                out.append(f"</{kind}>")
                kind = None
            para.append(esc)
    close()
    return "\n".join(out)


CSS: Final = """\
body { font-family: "Noto Sans CJK SC", "Microsoft YaHei", "PingFang SC", sans-serif; color: #222; background: #fff;
  margin: 0 auto; max-width: 780px; padding: 16px; line-height: 1.55; }
h1 { font-size: 1.4em; } h2 { font-size: 1.15em; margin-top: 1.2em; }
section.page { border-top: 2px solid #444; margin-top: 28px; padding-top: 8px; break-inside: avoid; }
section.page h2 { margin: 0 0 8px 0; font-size: 1.3em; }
section.page h3 { font-size: 1em; margin: 10px 0 4px 0; }
blockquote { margin: 0; padding: 6px 10px; background: #f4f4f4; border-left: 3px solid #999; }
table.facts { border-collapse: collapse; width: 100%; font-size: 0.93em; }
table.facts th { text-align: left; vertical-align: top; white-space: nowrap; padding: 3px 10px 3px 0; width: 9em; }
table.facts td { padding: 3px 0; vertical-align: top; }
table.facts tr { border-bottom: 1px solid #e5e5e5; }
figure { margin: 8px 0 0 0; } figure svg { max-width: 100%; height: auto; }
figcaption { font-size: 0.85em; color: #555; }
.answers { font-size: 0.9em; color: #444; margin-top: 6px; }
table.facts tr.unbuilt th, table.facts tr.unbuilt td { color: #888; font-size: 0.85em; font-weight: normal; }
@media print { body { max-width: none; padding: 0; } section.page { break-before: page; border-top: none;
  margin-top: 0; } section.intro { break-after: page; } }
"""


def page_html(page: int, n: int, row: Mapping, facts: Mapping, geometry: Mapping) -> str:
    road = row["family"] == C.ROAD
    prompt = row.get("task_prompt")
    prompt_html = (f'<blockquote lang="en">{html.escape(prompt)}</blockquote>' if isinstance(prompt, str)
                   else "<blockquote>（规格中没有任务措辞）</blockquote>")
    table = "\n".join(f"<tr{f' class={chr(34)}{cls}{chr(34)}' if cls else ''}><th>{html.escape(label)}</th><td>{text}</td></tr>"
                      for label, text, cls in page_facts(facts))
    return (f'<section class="page" id="page-{page:02d}">\n<h2>第 {page} 页（共 {n} 页）</h2>\n'
            f"<h3>任务措辞</h3>\n{prompt_html}\n<h3>场景规格中的关键事实</h3>\n"
            f'<table class="facts">\n{table}\n</table>\n<h3>俯视示意图</h3>\n<figure>\n'
            f"{sketch(page, facts, geometry, road)}"
            "<figcaption>按场景规格中的数字画出，不是渲染画面。单位：米；+z 朝上，+x 朝右；"
            "车辆和机器人内的短线指向其朝向。</figcaption>\n</figure>\n"
            f'<p class="answers">请在 author_check_form.csv 的 page = {page} 一行填写 q1、q2、q3（和 q3_note）。</p>\n'
            "</section>")


def build_html(pages: Sequence[S.Page], scene_facts: Mapping, geometry: Mapping) -> str:
    n = len(pages)
    body = [f'<section class="intro">\n{markdown_html(instructions(n))}\n</section>']
    for p in pages:
        body.append(page_html(p.page, n, p.row, scene_facts[f"{p.row['batch']}/{p.row['run_id']}"], geometry))
    return ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>生成场景作者抽查</title>\n<style>\n" + CSS + "</style>\n</head>\n<body>\n"
            + "\n".join(body) + "\n</body>\n</html>\n")


def build_csv(n: int) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for page in range(1, n + 1):
        writer.writerow([page, "", "", "", ""])
    return BOM + buf.getvalue()


def load_inputs(root: Path) -> tuple[list[S.Page], dict, dict]:
    census_raw = (root / S.CENSUS).read_bytes()
    pages = S.draw(json.loads(census_raw)["rows"])
    doc = json.loads((root / X.OUTPUT).read_text(encoding="utf-8"))
    want = {f"{p.row['batch']}/{p.row['run_id']}" for p in pages}
    if doc.get("seed") != S.SEED or set(doc["runs"]) != want:
        raise BuildError(f"{X.OUTPUT} does not hold exactly the sampled runs; run python -m study.author_check.extract")
    for p in pages:  # the facts drawn must be the values the census rows hold (raises X.ExtractError otherwise)
        X.check_against_census(p.row, doc["runs"][f"{p.row['batch']}/{p.row['run_id']}"])
    geometry = json.loads((root / C.GEOMETRY_FILE).read_text(encoding="utf-8"))
    return pages, doc["runs"], geometry


def build(root: Path = S.REPO_ROOT) -> dict[str, bytes]:
    pages, scene_facts, geometry = load_inputs(root)
    n = len(pages)
    return {HTML_FILE: build_html(pages, scene_facts, geometry).encode("utf-8"),
            CSV_FILE: build_csv(n).encode("utf-8"),
            README_FILE: instructions(n).encode("utf-8")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=S.REPO_ROOT)
    parser.add_argument("--check", action="store_true", help="rebuild in memory and compare with the committed pack")
    args = parser.parse_args(argv)
    try:
        files = build(args.root)
    except (BuildError, X.ExtractError, OSError, ValueError, KeyError) as error:
        print(f"build: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    pack = args.root / PACK_DIR
    if args.check:
        present = sorted(p.name for p in pack.iterdir()) if pack.is_dir() else []
        diff = [name for name, raw in files.items() if not (pack / name).is_file() or (pack / name).read_bytes() != raw]
        extra = [name for name in present if name not in files]
        if diff or extra:
            print(f"build: --check: differs: {diff}; not built by this script: {extra}", file=sys.stderr)
            return 1
        print(f"build: --check: 0 differences ({len(files)} files)")
        return 0
    pack.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        (pack / name).write_bytes(raw)
    print(f"build: {len(files)} files -> {PACK_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
