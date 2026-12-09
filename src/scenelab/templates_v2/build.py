"""From extractions to an audited pool, and the check of a committed pool (S3-B37).

:func:`admit` takes one :class:`~scenelab.templates_v2.extractor.Extraction`: the sanitiser removes a
light whose numbers equal a family constant (the carrier is validated again without it), the leakage
audit runs, and an admitted fragment gets its :class:`TemplateRecord` (provenance, licence, extractor,
fragment and audit hashes, the catalogue it was mapped onto, what was dropped, the carrier's robot spot).

:func:`check_pool` re-derives what a committed pool claims without its sources.  Its default checks
depend on the pool alone (so CI runs them on every pull request): each record's fragment hash and the
audit's structure and canary rules.  ``strict=True`` adds what depends on the current tree: the audit
against today's family constants (same hash), the carrier through the shared validator at the recorded
spot, and the catalogue hash.  The pools are drafts until G3b: the catalogue freezes at G2a and the
constants at Prereg-1, and a change to either before then means re-extracting the pools (on the worker,
where the sources are), not failing other lanes' pull requests; the strict check is the freeze check.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from scenelab.contracts.common import hash_json
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.common import Vec2
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.contracts.v2.study3 import (
    ExemplarFragment,
    ExtractorRef,
    TemplateLicence,
    TemplateRecord,
    TemplateSource,
)
from scenelab.eval.lgate import Constant, Surface, scan_surface
from scenelab.templates_v2.audit import (
    AUDIT_VERSION,
    audit,
    audit_sha256,
    canary_hits,
    sanitise_lights,
    shown_view,
    structure_problems,
)
from scenelab.templates_v2.extractor import Extraction, validate_carrier
from scenelab.templates_v2.pool import Pool, fragment_sha256


def admit(
    ex: Extraction,
    *,
    source: TemplateSource,
    licence: TemplateLicence,
    extractor: ExtractorRef,
    catalogue: Catalogue,
    reference: SceneSpec,
    constants: Sequence[Constant],
) -> tuple[ExemplarFragment, TemplateRecord] | str:
    """The admitted fragment and its record, or the reason it is refused."""
    if ex.fragment is None or ex.spot is None:
        return ex.reason or "not_extracted"
    frag, removed = sanitise_lights(ex.fragment, constants)
    dropped = dict(ex.dropped)
    if removed:
        dropped["light_constant"] = removed
        spec, reason = validate_carrier(frag.model_dump(mode="json"), reference, catalogue, ex.spot)
        if spec is None:
            return reason or "validator"
    result = audit(frag, constants)
    if result["hits"]:
        return "leakage_hit"
    if result["structure"]:
        return "leakage_structure"
    if result["canary"]:
        return "leakage_canary"
    record = TemplateRecord(
        exemplar_id=frag.exemplar_id,
        kind="layout",
        family=frag.family,
        source=source,
        licence=licence,
        extractor=extractor,
        fragment_sha256=fragment_sha256(frag),
        mapped_coverage=ex.mapped_coverage,
        leakage_audit_sha256=audit_sha256(result),
        catalogue_sha256=catalogue.sha256(),
        dropped=dropped,
        carrier_spot=Vec2(x=ex.spot[0], z=ex.spot[1]),
    )
    return frag, record


def check_pool(
    path: Path,
    *,
    catalogue: Catalogue,
    reference: SceneSpec,
    constants: Sequence[Constant],
    strict: bool = False,
) -> list[str]:
    """Every problem with a committed pool (empty when it holds)."""
    problems: list[str] = []
    try:
        pool = Pool.load(path)  # also checks each record's fragment hash
    except ValueError as exc:
        return [str(exc)]
    for eid in sorted(pool.fragments):
        frag, rec = pool.fragments[eid], pool.records[eid]
        found = structure_problems(frag) + canary_hits(json.dumps(shown_view(frag), sort_keys=True))
        problems.extend(f"{eid}: {p}" for p in found)
        if not strict:
            continue
        if rec.catalogue_sha256 != catalogue.sha256():
            problems.append(f"{eid}: mapped onto another catalogue")
        result = audit(frag, constants)
        if not result["passed"]:
            problems.append(f"{eid}: fails the leakage audit")
        elif audit_sha256(result) != rec.leakage_audit_sha256:
            problems.append(f"{eid}: the audit's hash changed (constants or rules moved)")
        if rec.carrier_spot is None:
            problems.append(f"{eid}: a layout record without its carrier spot")
            continue
        spot = (rec.carrier_spot.x, rec.carrier_spot.z)
        spec, reason = validate_carrier(frag.model_dump(mode="json"), reference, catalogue, spot)
        if spec is None:
            problems.append(f"{eid}: the carrier fails the validator ({reason})")
    return problems


def admit_light_rig(
    lights: Sequence[dict[str, object]],
    *,
    exemplar_id: str,
    family: str,
    dropped: dict[str, int],
    source: TemplateSource,
    licence: TemplateLicence,
    extractor: ExtractorRef,
    catalogue: Catalogue,
    constants: Sequence[Constant],
) -> tuple[list[dict[str, object]], TemplateRecord]:
    """A light rig (``kind: light_rig``) through the same rule as a fragment's lights: a light whose
    range or spot angle equals a family constant is removed; no name survives (the ids are letters)."""
    kept: list[dict[str, object]] = []
    removed = 0
    for light in lights:
        text = "\n".join(
            f"{k}: {light[k]!r}" for k in ("range_m", "spot_angle_deg") if light.get(k) is not None
        )
        surface = Surface("exemplar", f"{exemplar_id}#{light['id']}", ("planner",), text, family)
        if scan_surface(surface, constants):
            removed += 1
        else:
            kept.append(dict(light))
    result = {
        "version": AUDIT_VERSION,
        "exemplar_id": exemplar_id,
        "family": family,
        "constants_sha256": hash_json(sorted((c.name, c.value) for c in constants)),
        "passed": not canary_hits(json.dumps(kept, sort_keys=True)),
        "removed": removed,
    }
    total = len(lights) + sum(dropped.values())
    record = TemplateRecord(
        exemplar_id=exemplar_id,
        kind="light_rig",
        family=family,
        source=source,
        licence=licence,
        extractor=extractor,
        fragment_sha256=hash_json(kept),
        mapped_coverage=round(len(kept) / total, 4) if total else 0.0,
        leakage_audit_sha256=audit_sha256(result),
        catalogue_sha256=catalogue.sha256(),
        dropped={**dropped, **({"light_constant": removed} if removed else {})},
    )
    return kept, record
