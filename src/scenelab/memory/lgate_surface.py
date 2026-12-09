"""The memory block as a leakage surface (DEC-66), separate from the frozen v2 L-gate.

A rendered experience block may carry typed repairs, never the numbers that decide a gate nor
anything that identifies a task of C, R, O or MEV.  The forbidden list is one hashed file,
``config/stage31_memory_forbidden.json``; a hit passes only through a reviewed exemption that
names the key path and the value, so an exemption cannot widen silently.  ``eval/lgate_v2.py``
and its ``--check`` are untouched.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import hash_json, loads_strict
from scenelab.memory.leakage import ngram_overlap
from scenelab.paths import repo_root

FORBIDDEN_PATH: Final = Path("config") / "stage31_memory_forbidden.json"
SCHEMA: Final = "stage31-memory-forbidden/v1"
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")


@dataclass(frozen=True)
class Forbidden:
    numbers: tuple[tuple[str, float], ...]
    patterns: tuple[re.Pattern[str], ...]
    exemptions: tuple[tuple[str, float], ...]
    sha256: str
    pointer_exemptions: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class SurfaceFinding:
    kind: str
    detail: str
    key_path: str


def load_forbidden(path: Path | None = None) -> Forbidden:
    target = path or repo_root() / FORBIDDEN_PATH
    document = loads_strict(target.read_bytes())
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA:
        raise ValueError(f"{target}: not a {SCHEMA} document")
    numbers = tuple((str(row["name"]), float(row["value"])) for row in document["numbers"])
    patterns = tuple(re.compile(pattern, re.IGNORECASE) for pattern in document["patterns"])
    rows = list(document.get("exemptions") or ())
    # A reviewed exemption names either the leaf's key path in the block (``key_path``: positional) or the repair
    # operation's own JSON Pointer (``pointer``: it holds wherever the record lands in the block), and the value.
    for row in rows:
        if ("key_path" in row) == ("pointer" in row):
            raise ValueError(f"{target}: an exemption names exactly one of key_path or pointer")
    exemptions = tuple(
        (str(row["key_path"]), float(row["value"])) for row in rows if "key_path" in row
    )
    pointer_exemptions = tuple(
        (str(row["pointer"]), float(row["value"])) for row in rows if "pointer" in row
    )
    return Forbidden(numbers, patterns, exemptions, hash_json(document), pointer_exemptions)


def _walk(
    value: Any, path: str = "", parent: Mapping[str, Any] | None = None
) -> Iterable[tuple[str, Any, Mapping[str, Any] | None]]:
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield from _walk(child, f"{path}/{key}", value)
    elif isinstance(value, (list, tuple)):
        for index, child in enumerate(value):
            yield from _walk(child, f"{path}/{index}", parent)
    else:
        yield path, value, parent


def _exempt(
    path: str, threshold: float, forbidden: Forbidden, parent: Mapping[str, Any] | None
) -> bool:
    if (path, threshold) in forbidden.exemptions:
        return True
    pointer = parent.get("pointer") if isinstance(parent, Mapping) else None
    return (
        path.endswith("/value")
        and isinstance(pointer, str)
        and (pointer, threshold) in forbidden.pointer_exemptions
    )


def _numeric_hits(
    path: str, value: Any, forbidden: Forbidden, parent: Mapping[str, Any] | None = None
) -> list[SurfaceFinding]:
    numbers: list[float] = []
    if isinstance(value, bool):
        return []
    if path.endswith("/pointer"):
        # a JSON Pointer names where a repair applies; its array indices (``/actors/1/x``) are not values
        return []
    if isinstance(value, (int, float)):
        numbers = [float(value)]
    elif isinstance(value, str):
        numbers = [float(token) for token in NUMBER.findall(value)]
    findings = []
    for number in numbers:
        if not math.isfinite(number):
            continue
        for name, threshold in forbidden.numbers:
            if abs(number - threshold) <= 1e-9 and not _exempt(path, threshold, forbidden, parent):
                findings.append(SurfaceFinding("threshold_number", f"{name}={threshold}", path))
    return findings


def scan_rendered_block(
    block: str,
    *,
    forbidden: Forbidden,
    public_prompts: Sequence[str] = (),
) -> list[SurfaceFinding]:
    """Scan the rendered block: JSON leaves for thresholds, the whole text for identifiers."""
    findings: list[SurfaceFinding] = []
    body = block.split("\n", 1)[1] if "\n" in block else ""
    try:
        document = json.loads(body) if body.strip() else []
    except ValueError:
        return [SurfaceFinding("unparseable", "the typed list is not JSON", "")]
    for path, leaf, parent in _walk(document):
        findings.extend(_numeric_hits(path, leaf, forbidden, parent))
    for pattern in forbidden.patterns:
        for match in pattern.finditer(block):
            findings.append(SurfaceFinding("identifier", match.group(0), ""))
    for overlap in ngram_overlap(block, public_prompts):
        findings.append(SurfaceFinding("prompt_ngram", overlap, ""))
    return sorted(findings, key=lambda f: (f.kind, f.key_path, f.detail))


def audit_surface(
    blocks: Sequence[str],
    *,
    forbidden: Forbidden | None = None,
    public_prompts: Sequence[str] = (),
) -> dict[str, object]:
    active = forbidden or load_forbidden()
    findings = [
        {"block": index, **finding.__dict__}
        for index, block in enumerate(blocks)
        for finding in scan_rendered_block(block, forbidden=active, public_prompts=public_prompts)
    ]
    return {
        "forbidden_sha256": active.sha256,
        "blocks": len(blocks),
        "findings": findings,
        "pass": not findings,
    }


__all__ = [
    "FORBIDDEN_PATH",
    "Forbidden",
    "SurfaceFinding",
    "audit_surface",
    "load_forbidden",
    "scan_rendered_block",
]
