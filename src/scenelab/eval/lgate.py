"""L-gate v1: the binary prompt-leakage constant scan (stage 3 S3-B02; plan 03 §10.3, 06 §8.3).

Every text a model role reads that is not the run's own data is a *surface*: the role prompts under
``prompts/``, the few-shot blocks inside them (and any few-shot files), motif defaults, exemplars and the
tool descriptions the gateway appends to every system message (the output format and the role's JSON
schema), plus the planner's static catalogues. Each surface is scanned against per-family lists of
*defect constants* (a seeded defect's value, the canonical value it replaces and its target) and
*threshold constants* (the family's hard-gate targets and tolerances and the frozen V's thresholds).
A constant may reach a role only through the GoalSpec, which travels in ``payload["input"]`` and is
never a surface, so any constant found on a surface is a hit.

A hit is a numeric literal equal to a constant (signs ignored, ``cm`` and ``mm`` read as metres), or a
narrow numeric range that contains one (narrower than the constant's own magnitude, so "about 180-190"
around 185 is a hit and a 1-5 rating scale around 4 is not). The values 0 and 1 carry
no information as literals and are listed as unscannable; the differential canary (S3-B17) covers them.

A hit passes only under a reviewed exemption in ``config/lgate_v1.json``. A ``match`` exemption names the
surface, the family and the exact text around the hit (an unrelated quantity such as "2-8 salient
terms"). A ``surface`` exemption covers a whole surface and is allowed only for a stage 2 family on a
surface that ``benchmarks/heldout_v1.lock.json`` pins, so it can never cover a stage 3 prompt. An
exemption that matches nothing is stale and fails the gate.

S3-B02's second check: every role prompt that the ``engineering-v1-df-r2`` ledger header records still
hashes to the value recorded there, which is the post-A3-003 (DEC-9) evolution prompt and its eight
siblings.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

from scenelab.paths import repo_root

LGATE_VERSION: Final = "lgate_v1"
CONFIG_PATH: Final = Path("config") / "lgate_v1.json"
REPORT_PATH: Final = Path("reports") / "lgate_v1.json"
DF_R2_LEDGER: Final = Path("artifacts") / "engineering-v1-df-r2" / "ledger.jsonl"
HELDOUT_LOCK: Final = Path("benchmarks") / "heldout_v1.lock.json"

SURFACE_KINDS: Final = (
    "role_prompt",
    "few_shot",
    "motif_default",
    "exemplar",
    "tool_description",
)

# A literal: optional sign, digits (with thousands separators) and an optional fraction. It must not
# continue an identifier ("t20", "manifest8", "UTF-8", "v1") or a dotted version.
_NUMBER = re.compile(
    r"(?P<sign>[+\-\u2212])?(?P<int>\d{1,3}(?:,\d{3})+|\d+)(?P<frac>\.\d+)?(?:\s*(?P<unit>cm|mm)\b)?"
)
_RANGE_SEP = re.compile(r"\s*(?:-|\u2013|\u2014|to)\s*")
_FENCE = re.compile(r"```[^\n]*\n(?P<body>.*?)```", re.DOTALL)
_INLINE_EXAMPLE = re.compile(r"^\s*(?P<body>\{\".*\})\s*$", re.MULTILINE)


@dataclass(frozen=True)
class Constant:
    """One value a family keeps from its roles."""

    family: str
    kind: str  # "defect" or "threshold"
    name: str
    value: float
    source: str

    @property
    def scannable(self) -> bool:
        return not (math.isclose(abs(self.value), 0.0) or math.isclose(abs(self.value), 1.0))


@dataclass(frozen=True)
class Surface:
    """One text a model role reads that is not the run's own data."""

    kind: str
    source: str  # repository path, path#fragment, or gateway:<what>
    roles: tuple[str, ...]
    text: str
    family: str | None = None  # a family's own file is scanned against that family's list only

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Literal:
    value: float
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Hit:
    surface: str
    family: str
    constant: str
    constant_value: float
    how: str  # "literal" or "range"
    matched: str
    context: str
    start: int = 0
    end: int = 0
    exemption: str | None = None


@dataclass
class ScanResult:
    surfaces: list[Surface]
    constants: list[Constant]
    hits: list[Hit]
    stale_exemptions: list[str]
    invalid_exemptions: list[str]
    unscannable: list[Constant] = field(default_factory=list)

    def violations(self, surface: str | None = None) -> list[Hit]:
        return [
            h
            for h in self.hits
            if h.exemption is None and (surface is None or h.surface == surface)
        ]

    @property
    def passed(self) -> bool:
        return not self.violations() and not self.stale_exemptions and not self.invalid_exemptions


# --- configuration ------------------------------------------------------------------------------ #
def load_config(root: Path | None = None) -> dict[str, Any]:
    base = root or repo_root()
    data: dict[str, Any] = json.loads((base / CONFIG_PATH).read_text(encoding="utf-8"))
    if data.get("version") != LGATE_VERSION:
        raise ValueError(f"{CONFIG_PATH}: version must be {LGATE_VERSION!r}")
    return data


def _fmt(value: float) -> str:
    return f"{value:g}"


# --- constants ---------------------------------------------------------------------------------- #
def _pointer_get(document: Any, pointer: str) -> Any:
    node = document
    for raw in pointer.lstrip("/").split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        node = node[int(token)] if isinstance(node, list) else node[token]
    return node


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def family_constants(family: str, spec: Mapping[str, Any], root: Path) -> list[Constant]:
    """The constants of one family, derived from its defect fixtures, gate registry and frozen V."""
    out: list[Constant] = []

    def add(kind: str, name: str, value: Any, source: str) -> None:
        number = _number(value)
        if number is not None and math.isfinite(number):
            out.append(Constant(family, kind, name, number, source))

    scenes: dict[str, Any] = {}
    for pattern in spec.get("defect_fixtures", []):
        for path in sorted(root.glob(pattern)):
            rel = path.relative_to(root).as_posix()
            defect = json.loads(path.read_text(encoding="utf-8"))
            if not defect.get("hidden_from_agents", False):
                continue
            did = defect["defect_id"]
            base = defect.get("base_fixture")
            if base and base not in scenes:
                scene_path = root / spec["scene_fixture_dir"] / f"{base}.json"
                scenes[base] = json.loads(scene_path.read_text(encoding="utf-8"))
            for field_name in ("baseline_value", "defect_value", "target_value"):
                add("defect", f"{did}.{field_name}", defect.get(field_name), rel)
            for patch in defect.get("patches", []):
                pointer = patch["json_pointer"]
                add("defect", f"{did}{pointer}=defect", patch.get("value"), rel)
                if base:
                    try:
                        canonical = _pointer_get(scenes[base], pointer)
                    except (KeyError, IndexError, ValueError):
                        canonical = None
                    scene_rel = (Path(spec["scene_fixture_dir"]) / f"{base}.json").as_posix()
                    add("defect", f"{did}{pointer}=canonical", canonical, scene_rel)
    if spec.get("gate_registry") == "scenelab.contracts.goals.HARD_GATES":
        from scenelab.contracts.goals import HARD_GATES

        for metric, gate in sorted(HARD_GATES.items(), key=lambda kv: str(kv[0])):
            add("threshold", f"gate.{metric}.target", gate.target, "contracts/goals.py")
            add("threshold", f"gate.{metric}.tolerance", gate.tolerance, "contracts/goals.py")
    for rel, pointers in spec.get("visual_gate", {}).items():
        rule = json.loads((root / rel).read_text(encoding="utf-8"))
        for pointer in pointers:
            add("threshold", f"V{pointer}", _pointer_get(rule, pointer), rel)
    # One entry per (family, kind, value, name); the same value under several names stays visible.
    unique = {(c.family, c.kind, c.name, c.value): c for c in out}
    return sorted(unique.values(), key=lambda c: (c.kind, c.name))


def all_constants(config: Mapping[str, Any], root: Path) -> list[Constant]:
    constants: list[Constant] = []
    for family, spec in sorted(config["families"].items()):
        constants.extend(family_constants(family, spec, root))
    return constants


# --- surfaces ----------------------------------------------------------------------------------- #
def _role_of_prompt(path: Path, prompts: Path) -> str:
    return path.relative_to(prompts).with_suffix("").as_posix()


def few_shot_blocks(text: str) -> list[tuple[str, str]]:
    """The example blocks inside a prompt: fenced blocks and one-line JSON examples."""
    fences = list(_FENCE.finditer(text))
    blocks = [(f"fence-{i + 1}", m.group("body")) for i, m in enumerate(fences)]
    inline = [
        m
        for m in _INLINE_EXAMPLE.finditer(text)
        if not any(f.start() <= m.start() < f.end() for f in fences)
    ]
    blocks += [(f"example-{i + 1}", m.group("body")) for i, m in enumerate(inline)]
    return blocks


def _glob_surfaces(root: Path, patterns: Iterable[str], kind: str) -> list[Surface]:
    found: list[Surface] = []
    for pattern in patterns:
        for path in sorted(root.glob(pattern)):
            if path.is_file():
                rel = path.relative_to(root).as_posix()
                text = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
                found.append(Surface(kind, rel, ("*",), text, _declared_family(path, text)))
    return found


def _declared_family(path: Path, text: str) -> str | None:
    """The ``family`` a JSON surface declares at its top level (a catalogue names its family)."""
    if path.suffix != ".json":
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    family = data.get("family") if isinstance(data, dict) else None
    return family if isinstance(family, str) else None


def gateway_surfaces() -> list[Surface]:
    """What the gateway appends to every role's system text, and the planner's static catalogues."""
    from scenelab.agents.planner import (
        CAMERA_IDS,
        GROUND_MATERIAL_IDS,
        MATERIAL_IDS,
        OWNED_ASSET_IDS,
    )
    from scenelab.contracts.agents import AGENT_OUTPUT_MODELS

    # The exact text the gateway appends (``ModelGateway`` builds each system message from these).
    from scenelab.models.gateway import OUTPUT_INSTRUCTIONS, _schema_text

    surfaces = [
        Surface(
            "tool_description",
            f"gateway:output_schema:{role}",
            (str(role),),
            f"{OUTPUT_INSTRUCTIONS}\n{_schema_text(role)}",
        )
        for role in sorted(AGENT_OUTPUT_MODELS, key=str)
    ]
    catalogues = {
        "material_ids": list(MATERIAL_IDS),
        "ground_material_ids": list(GROUND_MATERIAL_IDS),
        "owned_asset_ids": list(OWNED_ASSET_IDS),
        "camera_ids": list(CAMERA_IDS),
    }
    surfaces.append(
        Surface(
            "tool_description",
            "gateway:planner_catalogues",
            ("planner",),
            json.dumps(catalogues, sort_keys=True),
        )
    )
    return surfaces


def collect_surfaces(
    config: Mapping[str, Any], root: Path, *, gateway: bool = True
) -> list[Surface]:
    globs = config["surfaces"]
    surfaces: list[Surface] = []
    prompts = root / "prompts"
    for pattern in globs["role_prompt"]:
        for path in sorted(root.glob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            text = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
            role = _role_of_prompt(path, prompts)
            surfaces.append(Surface("role_prompt", rel, (role,), text))
            for fragment, body in few_shot_blocks(text):
                surfaces.append(Surface("few_shot", f"{rel}#{fragment}", (role,), body))
    surfaces += _glob_surfaces(root, globs.get("few_shot", []), "few_shot")
    surfaces += _glob_surfaces(root, globs.get("motif_default", []), "motif_default")
    surfaces += _glob_surfaces(root, globs.get("exemplar", []), "exemplar")
    surfaces += _glob_surfaces(root, globs.get("tool_description", []), "tool_description")
    if gateway:
        surfaces += gateway_surfaces()
    return surfaces


# --- scanning ----------------------------------------------------------------------------------- #
def literals(text: str) -> list[Literal]:
    found: list[Literal] = []
    for m in _NUMBER.finditer(text):
        start = m.start()
        before = text[start - 1] if start > 0 else ""
        sign = m.group("sign")
        if sign and before.isdigit():
            # "180-190": the hyphen joins a range, so this literal is unsigned.
            start += 1
            sign = None
            before = "-"
        elif sign and before and (before.isalpha() or before == "_"):
            continue  # "UTF-8", "x-8": a hyphen inside an identifier, not a minus sign
        if not sign and before and (before.isalnum() or before in "_."):
            continue  # "t20", "manifest8", "v1", the "5" of "1.5"
        after = text[m.end() : m.end() + 2]
        if after[:1] in ("_",) or (after[:1] == "." and after[1:2].isdigit()):
            continue
        digits = m.group("int").replace(",", "") + (m.group("frac") or "")
        value = float(digits)
        unit = m.group("unit")
        if unit == "cm":
            value /= 100.0
        elif unit == "mm":
            value /= 1000.0
        found.append(Literal(value, start, m.end(), text[start : m.end()]))
        if "," in m.group("int"):
            # "10,000" in prose, but "[0,100,200]" in compact JSON: keep each part as well, so a
            # grouping can only add hits, never hide one.
            offset = m.start("int")
            for part in re.finditer(r"\d+", m.group("int")):
                found.append(
                    Literal(
                        float(part.group(0)),
                        offset + part.start(),
                        offset + part.end(),
                        part.group(0),
                    )
                )
    return found


def ranges(text: str, found: list[Literal]) -> list[tuple[Literal, Literal]]:
    """Pairs of adjacent literals joined by a range separator ("180-190", "0.3 to 0.6")."""
    pairs = []
    ordered = sorted(found, key=lambda lit: (lit.start, lit.end))
    for a, b in pairwise(ordered):
        between = text[a.end : b.start]
        if _RANGE_SEP.fullmatch(between) and a.value <= b.value:
            pairs.append((a, b))
    return pairs


def _same(a: float, b: float) -> bool:
    return math.isclose(abs(a), abs(b), rel_tol=1e-9, abs_tol=1e-12)


def _context(text: str, start: int, end: int, width: int = 40) -> str:
    return " ".join(text[max(0, start - width) : min(len(text), end + width)].split())


def scan_surface(surface: Surface, constants: Iterable[Constant]) -> list[Hit]:
    found = literals(surface.text)
    spans = ranges(surface.text, found)
    hits: list[Hit] = []
    for constant in constants:
        if not constant.scannable:
            continue
        if surface.family is not None and constant.family != surface.family:
            continue
        for lit in found:
            if _same(lit.value, constant.value):
                hits.append(
                    Hit(
                        surface.source,
                        constant.family,
                        constant.name,
                        constant.value,
                        "literal",
                        lit.text,
                        _context(surface.text, lit.start, lit.end),
                        lit.start,
                        lit.end,
                    )
                )
        for a, b in spans:
            magnitude = abs(constant.value)
            inside = a.value < magnitude < b.value
            if inside and (b.value - a.value) < magnitude:
                hits.append(
                    Hit(
                        surface.source,
                        constant.family,
                        constant.name,
                        constant.value,
                        "range",
                        surface.text[a.start : b.end],
                        _context(surface.text, a.start, b.end),
                        a.start,
                        b.end,
                    )
                )
    return hits


def _pinned_prompt_paths(root: Path) -> set[str]:
    lock = json.loads((root / HELDOUT_LOCK).read_text(encoding="utf-8"))
    pinned = lock["frozen_inputs"]["prompt_templates_sha256"]
    out = set()
    for name, digest in pinned.items():
        path = root / "prompts" / f"{name}.md"
        if path.is_file():
            data = path.read_bytes().replace(b"\r\n", b"\n")
            if hashlib.sha256(data).hexdigest() == digest:
                out.add(f"prompts/{name}.md")
    return out


def _inside(hit: Hit, text: str, match: str) -> bool:
    """Whether the hit lies wholly inside one occurrence of ``match`` in the surface text."""
    at = text.find(match)
    while at >= 0:
        if at <= hit.start and hit.end <= at + len(match):
            return True
        at = text.find(match, at + 1)
    return False


def apply_exemptions(
    hits: list[Hit], config: Mapping[str, Any], root: Path, texts: Mapping[str, str]
) -> tuple[list[Hit], list[str], list[str]]:
    """Attach each hit's exemption; return the hits, stale exemptions and invalid exemptions."""
    families = config["families"]
    pinned = _pinned_prompt_paths(root)
    used: set[str] = set()
    invalid: list[str] = []
    rules = config.get("exemptions", [])
    for rule in rules:
        rid = rule["id"]
        family = families.get(rule["family"], {})
        if rule["scope"] == "surface":
            if not family.get("stage2_family", False):
                invalid.append(f"{rid}: a surface exemption is only allowed for a stage 2 family")
            if rule["surface"] not in pinned:
                invalid.append(
                    f"{rid}: {rule['surface']} is not a prompt pinned by {HELDOUT_LOCK.as_posix()}"
                )
        elif rule["scope"] != "match":
            invalid.append(f"{rid}: unknown scope {rule['scope']!r}")
        if not rule.get("reason"):
            invalid.append(f"{rid}: no reason")
    out: list[Hit] = []
    for hit in hits:
        chosen = None
        for rule in rules:
            if rule["surface"] != hit.surface or rule["family"] != hit.family:
                continue
            if rule["scope"] == "surface" or (
                rule["scope"] == "match" and _inside(hit, texts[hit.surface], rule["match"])
            ):
                chosen = rule["id"]
                break
        if chosen is not None:
            used.add(chosen)
        out.append(
            Hit(
                hit.surface,
                hit.family,
                hit.constant,
                hit.constant_value,
                hit.how,
                hit.matched,
                hit.context,
                hit.start,
                hit.end,
                chosen,
            )
        )
    stale = [rule["id"] for rule in rules if rule["id"] not in used]
    return out, stale, invalid


def scan(root: Path | None = None, *, gateway: bool = True) -> ScanResult:
    base = root or repo_root()
    config = load_config(base)
    constants = all_constants(config, base)
    surfaces = collect_surfaces(config, base, gateway=gateway)
    raw: list[Hit] = []
    for surface in surfaces:
        raw.extend(scan_surface(surface, constants))
    texts = {surface.source: surface.text for surface in surfaces}
    hits, stale, invalid = apply_exemptions(raw, config, base, texts)
    return ScanResult(
        surfaces=surfaces,
        constants=constants,
        hits=hits,
        stale_exemptions=stale,
        invalid_exemptions=invalid,
        unscannable=[c for c in constants if not c.scannable],
    )


# --- the DEC-9 prompt-hash check ----------------------------------------------------------------- #
def df_r2_prompt_hashes(root: Path | None = None) -> dict[str, str]:
    base = root or repo_root()
    with (base / DF_R2_LEDGER).open(encoding="utf-8") as handle:
        header = json.loads(handle.readline())
    if header.get("type") != "header":
        raise ValueError(f"{DF_R2_LEDGER}: the first record is not a header")
    return dict(header["frozen"]["prompt_templates_sha256"])


def prompt_hash_check(root: Path | None = None) -> dict[str, Any]:
    """Each df-r2 header prompt against its current hash; extra prompts are listed as new."""
    from scenelab.agents.prompts import load_prompt_template

    base = root or repo_root()
    recorded = df_r2_prompt_hashes(base)
    rows = []
    for name, digest in sorted(recorded.items()):
        path = base / "prompts" / f"{name}.md"
        current = (
            hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            if path.is_file()
            else None
        )
        if root is None and current is not None:
            current = load_prompt_template(name).sha256
        rows.append(
            {"template": name, "df_r2": digest, "current": current, "equal": current == digest}
        )
    present = {p.stem for p in (base / "prompts").glob("*.md")}
    return {
        "ledger": DF_R2_LEDGER.as_posix(),
        "templates": rows,
        "all_equal": all(r["equal"] for r in rows),
        "not_in_df_r2_header": sorted(present - set(recorded)),
    }


# --- report ------------------------------------------------------------------------------------- #
def build_report(root: Path | None = None) -> dict[str, Any]:
    """``reports/lgate_v1.json``: deterministic, so a committed copy can be checked for staleness."""
    base = root or repo_root()
    config = load_config(base)
    result = scan(base)
    hashes = prompt_hash_check(base)
    dec9 = config["dec9"]
    evolution_now = next(
        (r["current"] for r in hashes["templates"] if r["template"] == "evolution"), None
    )
    by_surface: dict[str, dict[str, Any]] = {}
    for surface in result.surfaces:
        hits = [h for h in result.hits if h.surface == surface.source]
        by_surface[surface.source] = {
            "kind": surface.kind,
            "family": surface.family,
            "roles": list(surface.roles),
            "sha256": surface.sha256,
            "hits": len(hits),
            "exempted": sum(1 for h in hits if h.exemption),
            "violations": sum(1 for h in hits if not h.exemption),
            "verdict": "pass" if all(h.exemption for h in hits) else "fail",
        }
    counts = {kind: sum(1 for s in result.surfaces if s.kind == kind) for kind in SURFACE_KINDS}
    return {
        "schema_version": "1.0",
        "gate": LGATE_VERSION,
        "backlog_item": "S3-B02",
        "verdict": "pass" if result.passed and hashes["all_equal"] else "fail",
        "rule": (
            "A family's defect and threshold constants may reach a role only through the GoalSpec; "
            "any literal equal to one, or narrow range containing one, on a surface is a hit, and "
            "each hit passes only under a reviewed exemption (config/lgate_v1.json)."
        ),
        "dec9_removal": {
            "a3_003_commit": dec9["a3_003_commit"],
            "evolution_sha256_before_a3_003": dec9["evolution_sha256_before_a3_003"],
            "evolution_sha256_now": evolution_now,
            "removed": evolution_now is not None
            and evolution_now != dec9["evolution_sha256_before_a3_003"],
        },
        "prompt_hashes": hashes,
        "surface_counts": counts,
        "unregistered_families": sorted(
            {s.family for s in result.surfaces if s.family} - set(config["families"])
        ),
        "surfaces": by_surface,
        "constants": [
            {
                "family": c.family,
                "kind": c.kind,
                "name": c.name,
                "value": c.value,
                "source": c.source,
                "scanned": c.scannable,
            }
            for c in result.constants
        ],
        "hits": [
            {
                "surface": h.surface,
                "family": h.family,
                "constant": h.constant,
                "value": h.constant_value,
                "how": h.how,
                "matched": h.matched,
                "context": h.context,
                "exemption": h.exemption,
            }
            for h in sorted(
                result.hits, key=lambda h: (h.surface, h.constant, h.how, h.matched, h.context)
            )
        ],
        "exemptions": [
            {k: rule[k] for k in ("id", "surface", "family", "scope", "category", "reason")}
            for rule in config.get("exemptions", [])
        ],
        "stale_exemptions": result.stale_exemptions,
        "invalid_exemptions": result.invalid_exemptions,
        "unscannable_constants": sorted(
            {f"{c.family}:{c.name}={_fmt(c.value)}" for c in result.unscannable}
        ),
        "notes": config.get("notes", []),
    }


def write_report(path: Path, report: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
