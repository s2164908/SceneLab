"""L-gate v2: the binary prompt-leakage constant scan of stage 3's surfaces (S3-B17; 03 §10, 06 §8.3).

L-gate v1 (S3-B02, :mod:`scenelab.eval.lgate`) scans stage 2's surfaces against ``pipe_v1``.  v2 scans
every text a stage 3 role reads that is not the run's own data (the task and the GoalSpec are; a
constant may reach a role only through the GoalSpec):

* the v2 role prompts, the S* / S*-struct system prompt and Study 2's construction-role prompts
  (``prompts/v2/*.md``, ``prompts/v2/study2/*.md``) and their few-shot blocks;
* the reply schemas each MA role is shown, SceneSpec v2's schema (``ma_roles.SHOWN_REPLY``,
  ``SCENE_SCHEMA``) and ScenePatch v2's (Study 2's construction roles), S*'s nine tool definitions, the S*-struct harness's instructions and the
  non-GoalSpec part of S*'s pinned facts (the pointer allowlist and the caps);
* the v2 catalogues (assets, their defaults, physics materials, robot prefabs), each against its own
  family;
* Study 3's surfaces (S3-B37): the asset roles' prompts (``prompts/v2/study3/*.md``), their reply
  schemas, the source tools' descriptions and the last-turn instruction; and, once
  ``config/lgate_v2.json`` sets ``exemplar_pools`` (at the Prereg-2 freeze, after Prereg-1 has frozen
  the constants), the exemplar pools (``exemplars/study3b/*.json``), each against its own family with
  the fragment audit's rule (``templates_v2.audit``): opening widths and the light rigs' numbers are
  scanned; layout geometry and catalogue defaults are listed (``exemplar_geometry``,
  ``catalogue_value``), counted per value.  Until then every fragment passes the same scan when its
  pool is built (``scripts/study3_pools.py``), and a constant added later cannot fail another lane's
  gate through a draft pool.

The constants are per family (``apartment_v1``, ``street_yard_v1``):

* **defect constants:** the defect library's values (05 §9.2, held-out classes included) and every v2
  defect fixture's value at its manifest pointer in the seeded root and the clean control's value
  there (every numeric leaf);
* **threshold constants:** the test-profile registry's thresholds and parameters for the family's
  profiles (``room/*`` or ``yard/*``), the obligation tolerances and visual-gate-v2's thresholds.

A hit is v1's: a numeric literal equal to a constant or a narrow range around one
(:func:`scenelab.eval.lgate.scan_surface`).  Three kinds of number are not hits by rule but are listed
in the report, each with the constant it equals, for the Prereg-1 review:

* ``schema_bound``: the JSON Schema bound keywords (``minimum``, ``maximum``, ``maxItems`` ...).  03
  §7.4 gives evolution, S* and S*-struct "constrained values": schema bounds and the catalogue;
* ``catalogue_value``: the admitted assets' measured sizes, masses and pivots, the physics materials'
  coefficients and the robot prefabs' dimensions, admitted by the operator at the store boundary
  (03 role table: planners get the catalogue);
* ``cell_cap``: the caps S* is told, which KD7 makes equal across cells and enforces on every cell.

Not quantities, so not scanned: version labels (``schema_version``), regular expressions in a schema
and references to the plan in docstrings ("03 §7.4", "Study 2", "S3-B09").  Every other hit fails the
gate unless a reviewed ``match`` exemption in ``config/lgate_v2.json`` covers it (the surface, the
family and the exact text around the hit); v2 has no whole-surface exemptions, and an exemption that
matches nothing is stale and fails the gate.  The values 0 and 1 are not scanned (v1's rule); the
differential canary covers what a binary scan cannot.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel

from scenelab.eval.lgate import (
    Constant,
    Hit,
    Surface,
    apply_exemptions,
    few_shot_blocks,
    scan_surface,
)
from scenelab.paths import repo_root

LGATE_VERSION: Final = "lgate_v2"
CONFIG_PATH: Final = Path("config") / "lgate_v2.json"
REPORT_PATH: Final = Path("reports") / "lgate_v2.json"
DEFECTS: Final = Path("fixtures") / "v2" / "defects"
FAMILY_PROFILES: Final[dict[str, tuple[str, ...]]] = {
    "apartment_v1": ("room/jackal", "room/humanoid"),
    "street_yard_v1": ("yard/jackal", "yard/humanoid"),
}
BOUND_KEYS: Final = frozenset(
    {
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minItems",
        "maxItems",
        "minLength",
        "maxLength",
        "minProperties",
        "maxProperties",
        "multipleOf",
    }
)
# Catalogue fields that are properties of admitted assets, materials and prefabs, not design defaults.
CATALOGUE_MEASURED: Final = frozenset(
    {
        "size_m",
        "mass_kg",
        "hinge_offset_x_m",
        "tile_size_m",
        "radius_m",
        "height_m",
        "length_m",
        "half_width_m",
        "bounciness",
        "dynamic_friction",
        "static_friction",
    }
)
LABEL_KEYS: Final = frozenset({"schema_version"})
_REFERENCE: Final = re.compile(
    r"\b0\d\s*(?:§|\\u00a7)\s*\d+(?:\.\d+)*|\bStudy\s+\d+[ab]?\b|\b(?:S3-B|DEC-|OD-)\d+\b"
)


@dataclass(frozen=True)
class Listed:
    """A number that is not a hit by rule, listed with the constant it equals."""

    surface: str
    family: str
    rule: str  # "schema_bound", "catalogue_value", "cell_cap" or "exemplar_geometry"
    pointer: str
    value: float
    constant: str


@dataclass(frozen=True)
class Source:
    """One surface's scanned text and the numbers taken out of it by rule."""

    surface: Surface
    listed: tuple[tuple[str, str, float], ...] = ()  # (rule, pointer, value)


# --- constants ---------------------------------------------------------------------------------- #
def _get(document: Any, pointer: str) -> Any:
    node = document
    for part in pointer.lstrip("/").split("/"):
        node = node[int(part)] if isinstance(node, list) else node[part]
    return node


def _numbers(value: Any, name: str) -> Iterator[tuple[str, float]]:
    """Every finite numeric leaf under ``value`` (booleans are not numbers)."""
    if isinstance(value, bool):
        return
    if isinstance(value, int | float):
        if math.isfinite(float(value)):
            yield name, float(value)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            yield from _numbers(item, f"{name}/{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from _numbers(item, f"{name}/{i}")


def defect_constants(root: Path) -> list[Constant]:
    manifest = json.loads((root / DEFECTS / "manifest.json").read_text(encoding="utf-8"))
    out: list[Constant] = []
    for fid, entry in sorted(manifest["fixtures"].items()):
        rel = (DEFECTS / fid).as_posix()
        control = json.loads((root / DEFECTS / fid / "control.json").read_text(encoding="utf-8"))
        seeded = json.loads((root / DEFECTS / fid / "seeded_root.json").read_text(encoding="utf-8"))
        pointer = entry["pointer"]
        for tag, doc in (("defect", seeded), ("canonical", control)):
            try:
                value = _get(doc, pointer)
            except (KeyError, IndexError, ValueError):
                continue  # the defect adds or removes the field
            for name, number in _numbers(value, f"{fid}{pointer}={tag}"):
                out.append(Constant(control["family"], "defect", name, number, rel))
    return out


def library_constants() -> list[Constant]:
    """The defect library's own values (05 §9.2, ``verify_v2.defects.LIBRARY``), held-out classes
    included, for every stage 3 family: a fixture shows one binding, the library every value."""
    from scenelab.verify_v2.defects import LIBRARY

    src = "src/scenelab/verify_v2/defects.py"
    out: list[Constant] = []
    for entry in LIBRARY.values():
        for tag, value in (("defect", entry.defect), ("control", entry.control)):
            if isinstance(value, Mapping) and "delta" in value:
                value = value["delta"]
            for name, number in _numbers(value, f"library:{entry.defect_id}={tag}"):
                for family in FAMILY_PROFILES:
                    out.append(Constant(family, "defect", name, number, src))
    return out


def threshold_constants(root: Path) -> list[Constant]:
    from scenelab.verify_v2 import obligations
    from scenelab.verify_v2.registry import gates_for

    rule = json.loads((root / "config" / "visual_gate_v2.json").read_text(encoding="utf-8"))
    visual = {
        "/luminance/exit_mid_min": rule["luminance"]["exit_mid_min"],
        "/luminance/near_mid_min": rule["luminance"]["near_mid_min"],
        **{
            f"/options/exposure_window/{k}": v
            for k, v in rule["options"]["exposure_window"].items()
        },
        "/ordinal_floor/min_score": rule["ordinal_floor"]["min_score"],
    }
    registry = "src/scenelab/verify_v2/registry.py"
    out: list[Constant] = []
    for family, profiles in FAMILY_PROFILES.items():
        for profile in profiles:
            for gate in gates_for(profile):
                if gate.threshold is not None:
                    name = f"{gate.gate}.threshold"
                    out.append(Constant(family, "threshold", name, gate.threshold, registry))
                for key, value in gate.params.items():
                    out.append(Constant(family, "threshold", f"{gate.gate}.{key}", value, registry))
        for name in ("OB_LIGHT_POSITION_TOL_M", "OB_LIGHT_ANGLE_TOL_DEG"):
            value = float(getattr(obligations, name))
            src = "src/scenelab/verify_v2/obligations.py"
            out.append(Constant(family, "threshold", name, value, src))
        for pointer, value in visual.items():
            src = "config/visual_gate_v2.json"
            out.append(Constant(family, "threshold", f"V2{pointer}", float(value), src))
    return out


def all_constants(root: Path) -> list[Constant]:
    unique = {
        (c.family, c.kind, c.name, c.value): c
        for c in [*defect_constants(root), *library_constants(), *threshold_constants(root)]
    }
    return sorted(unique.values(), key=lambda c: (c.family, c.kind, c.name))


# --- surfaces ----------------------------------------------------------------------------------- #
def split_schema(schema: Any, pointer: str = "") -> tuple[Any, list[tuple[str, float]]]:
    """A JSON Schema without its bounds, labels and regular expressions, and the bounds it had."""
    bounds: list[tuple[str, float]] = []
    if isinstance(schema, Mapping):
        kept: dict[str, Any] = {}
        for key, value in schema.items():
            here = f"{pointer}/{key}"
            if key in BOUND_KEYS and isinstance(value, int | float) and not isinstance(value, bool):
                bounds.append((here, float(value)))
                continue
            if key in LABEL_KEYS or key == "pattern":
                continue
            if key == "patternProperties" and isinstance(value, Mapping):
                value = {f"<pattern {i}>": v for i, v in enumerate(value.values())}
            kept[key], inner = split_schema(value, here)
            bounds += inner
        return kept, bounds
    if isinstance(schema, list):
        items = []
        for i, value in enumerate(schema):
            item, inner = split_schema(value, f"{pointer}/{i}")
            items.append(item)
            bounds += inner
        return items, bounds
    return schema, bounds


def split_catalogue(catalogue: Mapping[str, Any]) -> tuple[Any, list[tuple[str, float]]]:
    """A catalogue without its measured values and labels, and the measured values it had."""
    measured: list[tuple[str, float]] = []

    def walk(node: Any, pointer: str) -> Any:
        if isinstance(node, Mapping):
            kept = {}
            for key, value in node.items():
                here = f"{pointer}/{key}"
                if key in CATALOGUE_MEASURED:
                    measured.extend(_numbers(value, here))
                elif key not in LABEL_KEYS:
                    kept[key] = walk(value, here)
            return kept
        if isinstance(node, list):
            return [walk(v, f"{pointer}/{i}") for i, v in enumerate(node)]
        return node

    return walk(catalogue, ""), measured


def schema_text(stripped: Any) -> str:
    """A stripped schema as the model reads it (``json.dumps``), plan references blanked."""
    return _REFERENCE.sub("<ref>", json.dumps(stripped, sort_keys=True))


def _schema_source(name: str, schema: Any) -> Source:
    stripped, bounds = split_schema(schema)
    return Source(
        Surface("tool_description", name, ("*",), schema_text(stripped)),
        tuple(("schema_bound", p, v) for p, v in bounds),
    )


def _numeric_caps(caps: Mapping[str, Any]) -> Iterator[tuple[str, float]]:
    for key, value in sorted(caps.items()):
        if isinstance(value, bool) or value is None:
            continue
        try:
            number = float(str(value))
        except ValueError:
            continue
        if math.isfinite(number):
            yield key, number


def collect_sources(root: Path) -> list[Source]:
    from scenelab.contracts.v2.agents import ConstructionDraft
    from scenelab.contracts.v2.patch import ScenePatch
    from scenelab.contracts.v2.scene import SceneSpec
    from scenelab.contracts.v2.study3 import AssetProposal, PlainProposal, SurveyDraft
    from scenelab.contracts.v2.writemap import WRITE_MAPS, pointer_allowlist
    from scenelab.runs_v2 import struct_roles
    from scenelab.runs_v2.caps import caps_for
    from scenelab.runs_v2.ma_roles import SCENE_SCHEMA_HEADING, SHOWN_REPLY
    from scenelab.runs_v2.scout_tools import TOOLS as SOURCE_TOOLS
    from scenelab.runs_v2.single_agent import NUDGE, TOOLS
    from scenelab.runs_v2.study3a import LAST_TURN

    out: list[Source] = []
    prompts = root / "prompts" / "v2"
    study2 = [p for p in (prompts / "study2").glob("*.md") if p.name != "README.md"]
    study3 = [p for p in (prompts / "study3").glob("*.md") if p.name != "README.md"]
    for path in sorted([*prompts.glob("*.md"), *study2, *study3]):
        rel = path.relative_to(root).as_posix()
        text = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")
        out.append(Source(Surface("role_prompt", rel, (path.stem,), text)))
        for fragment, body in few_shot_blocks(text):
            out.append(Source(Surface("few_shot", f"{rel}#{fragment}", (path.stem,), body)))
    # Study 2's construction roles reply ConstructionDraft; Study 3a's arms and Surveyor reply these.
    shown: set[type[BaseModel]] = {
        *SHOWN_REPLY.values(),
        ConstructionDraft,
        AssetProposal,
        PlainProposal,
        SurveyDraft,
    }
    for model in sorted(shown, key=lambda m: m.__name__):
        out.append(_schema_source(f"schema:reply:{model.__name__}", model.model_json_schema()))
    out.append(_schema_source("schema:SceneSpec", SceneSpec.model_json_schema()))
    # Study 2's construction roles are shown ScenePatch v2's schema beside SceneSpec's (runs_v2.study2.PATCH_SCHEMA)
    out.append(_schema_source("schema:ScenePatch", ScenePatch.model_json_schema()))
    out.append(_schema_source("single_agent:tools", {t["name"]: t for t in TOOLS}))
    out.append(_schema_source("study3:source_tools", {t["name"]: t for t in SOURCE_TOOLS}))
    out.append(Source(Surface("tool_description", "study3:harness", ("*",), LAST_TURN)))
    harness = (
        NUDGE,
        SCENE_SCHEMA_HEADING,
        struct_roles.ROOT_ASK,
        struct_roles.CHILD_ASK,
        struct_roles.CRITIQUE_ASK,
        struct_roles.VISION_LOOK,
        struct_roles.RANK_ASK,
        struct_roles.NOT_NOW,
    )
    out.append(
        Source(Surface("tool_description", "harness:instructions", ("*",), "\n".join(harness)))
    )
    allowlist = json.dumps(
        {"pointer_allowlist": pointer_allowlist(WRITE_MAPS["all"].roles["all"])}, sort_keys=True
    )
    for cell in ("S*", "S*-struct"):
        caps = {k: v for k, v in vars(caps_for(cell)).items() if not k.startswith("_")}
        out.append(
            Source(
                Surface("tool_description", f"single_agent:pinned_facts:{cell}", ("*",), allowlist),
                tuple(("cell_cap", f"/caps/{k}", v) for k, v in _numeric_caps(caps)),
            )
        )
    for path in sorted((root / "fixtures" / "v2" / "catalogues").glob("*.json")):
        rel = path.relative_to(root).as_posix()
        catalogue = json.loads(path.read_text(encoding="utf-8"))
        stripped, measured = split_catalogue(catalogue)
        text = json.dumps(stripped, sort_keys=True)
        family = catalogue.get("family")
        out.append(
            Source(
                Surface("motif_default", rel, ("planner",), text, family),
                tuple(("catalogue_value", p, v) for p, v in measured),
            )
        )
    if load_config(root).get("exemplar_pools") is True:
        out.extend(exemplar_sources(root))
    return out


def exemplar_sources(root: Path) -> list[Source]:
    """One surface per Study 3b pool: the scanned numbers of every fragment's shown view, and the
    other numbers listed by rule, one entry per distinct value."""
    from scenelab.contracts.v2.study3 import ExemplarFragment
    from scenelab.templates_v2.audit import scanned_text, shown_view

    out: list[Source] = []
    for path in sorted((root / "exemplars" / "study3b").glob("*.json")):
        rel = path.relative_to(root).as_posix()
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("schema") != "scenelab.study3b.exemplar_pool/v1":
            continue  # a pool's provenance record is not shown to any role
        lines: list[str] = []
        counts: dict[tuple[str, float], int] = {}
        for raw in doc.get("fragments", {}).values():
            text, listed = scanned_text(shown_view(ExemplarFragment.model_validate(raw)))
            if text:
                lines.append(text)
            for rule, value in listed:
                counts[(rule, value)] = counts.get((rule, value), 0) + 1
        out.append(
            Source(
                Surface("exemplar", rel, ("planner",), "\n".join(lines), doc.get("family")),
                tuple((rule, f"({n} values)", v) for (rule, v), n in sorted(counts.items())),
            )
        )
    return out


# --- the scan ----------------------------------------------------------------------------------- #
@dataclass
class ScanResultV2:
    sources: list[Source]
    constants: list[Constant]
    hits: list[Hit]
    listed: list[Listed]
    stale_exemptions: list[str]
    invalid_exemptions: list[str]

    @property
    def failing(self) -> list[Hit]:
        return [h for h in self.hits if h.exemption is None]

    @property
    def passed(self) -> bool:
        return not self.failing and not self.stale_exemptions and not self.invalid_exemptions


def _same(a: float, b: float) -> bool:
    return math.isclose(abs(a), abs(b), rel_tol=1e-9, abs_tol=1e-12)


def list_numbers(source: Source, constants: Iterable[Constant]) -> list[Listed]:
    found = []
    for rule, pointer, value in source.listed:
        for c in constants:
            if not c.scannable:
                continue
            if source.surface.family is not None and c.family != source.surface.family:
                continue
            if _same(value, c.value):
                found.append(Listed(source.surface.source, c.family, rule, pointer, value, c.name))
    return found


def load_config(root: Path) -> dict[str, Any]:
    config: dict[str, Any] = json.loads((root / CONFIG_PATH).read_text(encoding="utf-8"))
    return config


def scan(root: Path | None = None) -> ScanResultV2:
    base = root or repo_root()
    config = load_config(base)
    constants = all_constants(base)
    sources = collect_sources(base)
    raw: list[Hit] = []
    listed: list[Listed] = []
    for source in sources:
        raw.extend(scan_surface(source.surface, constants))
        listed.extend(list_numbers(source, constants))
    texts = {s.surface.source: s.surface.text for s in sources}
    # Match exemptions only: no family here is a stage 2 family, so v1's rule reports a surface
    # exemption as invalid.
    families: dict[str, dict[str, Any]] = {f: {} for f in FAMILY_PROFILES}
    rules = {"families": families, "exemptions": config.get("exemptions", [])}
    hits, stale, invalid = apply_exemptions(raw, rules, base, texts)
    return ScanResultV2(sources, constants, hits, listed, stale, invalid)


def held_out_check(root: Path) -> list[str]:
    """Prereg-1 check L4: the held-out classes (D11, D12) appear in no v2 prompt or rubric, by id or
    by description, and no dev-run evidence used a validation task or a held-out fixture's spec."""
    from scenelab.verify_v2.defects import LIBRARY, VALIDATION_PREFIX, is_held_out

    held = {k: e.note for k, e in LIBRARY.items() if is_held_out(k)}
    problems: list[str] = []
    rubrics = [*(root / "prompts" / "v2").glob("*.md"), root / "config" / "visual_gate_v2.json"]
    for path in sorted(rubrics):
        text = path.read_text(encoding="utf-8")
        for did, note in held.items():
            if re.search(rf"\b{did}\b", text) or note.lower() in text.lower():
                problems.append(f"{path.relative_to(root).as_posix()} names held-out {did}")
    manifest = json.loads((root / DEFECTS / "manifest.json").read_text(encoding="utf-8"))
    held_specs = {
        entry["seeded_root.json"]
        for fid, entry in manifest["fixtures"].items()
        if fid.startswith(VALIDATION_PREFIX)
    }
    for summary in sorted((root / "artifacts").glob("stage3-dev-runs-*/*/summary.json")):
        body = json.loads(summary.read_text(encoding="utf-8"))
        rel = summary.parent.relative_to(root).as_posix()
        if str(body.get("task_id", "")).startswith(VALIDATION_PREFIX):
            problems.append(f"{rel} ran validation task {body['task_id']}")
        for spec in sorted(summary.parent.glob("candidates/*/spec.json")):
            data = spec.read_bytes()
            if (
                hashlib.sha256(data).hexdigest() in held_specs
                or hashlib.sha256(data.rstrip(b"\n") + b"\n").hexdigest() in held_specs
            ):
                problems.append(f"{rel} executed a held-out fixture's seeded root")
    return problems


def _hit(h: Hit) -> dict[str, Any]:
    return {
        "surface": h.surface,
        "family": h.family,
        "constant": h.constant,
        "value": h.constant_value,
        "how": h.how,
        "matched": h.matched,
        "context": h.context,
        "exemption": h.exemption,
    }


def build_report(root: Path | None = None) -> dict[str, Any]:
    result = scan(root)
    return {
        "version": LGATE_VERSION,
        "verdict": "pass" if result.passed else "fail",
        "surfaces": sorted({s.surface.source for s in result.sources}),
        "constants": [
            {
                "family": c.family,
                "kind": c.kind,
                "name": c.name,
                "value": c.value,
                "source": c.source,
            }
            for c in result.constants
        ],
        "failing_hits": [_hit(h) for h in result.failing],
        "exempted_hits": [_hit(h) for h in result.hits if h.exemption is not None],
        "listed": [
            {
                "surface": x.surface,
                "family": x.family,
                "rule": x.rule,
                "pointer": x.pointer,
                "value": x.value,
                "constant": x.constant,
            }
            for x in result.listed
        ],
        "stale_exemptions": result.stale_exemptions,
        "invalid_exemptions": result.invalid_exemptions,
    }
