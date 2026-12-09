"""Construction-site experiment design: the counts and official parameters (derived ``site.json``).

Everything comes from the three exported design files (``data/site/design.json``, ``matrix.json``
and ``verifier_thresholds.json``); nothing is typed here. The site results (``site_summary``) will
join the same derived file later, so the design lives under its own keys.
"""

from __future__ import annotations

from collections.abc import Mapping
from itertools import product
from typing import Final


class SiteDesignError(ValueError):
    """The exported site design files are inconsistent or incomplete; no derived file is written."""


# derived param -> (capability, parameter element, field) in design.json.
_PARAMETERS: Final = {
    "object_mass_kg": ("2", "box_mass", "value"),
    "slab_drop_m": ("5", "slab_drop", "value"),
    "slab_drop_tol_m": ("5", "slab_drop", "tolerance"),
    "vehicle_speed_mps": ("8", "car_speed", "value"),
}
# derived param -> capability in verifier_thresholds.json
_THRESHOLDS: Final = {"slab_stop_m": "5", "worker_clearance_m": "8"}


def _number(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SiteDesignError(f"{what}: expected a number, got {value!r}")
    return value


def _constant(matrix: Mapping, name: str) -> list:
    value = matrix.get("constants", {}).get(name)
    if not isinstance(value, list) or not value or len(set(map(repr, value))) != len(value):
        raise SiteDesignError(f"matrix.json: {name} must be a non-empty list without repeats, got {value!r}")
    return value


def site_design_summary(design: Mapping, matrix: Mapping, thresholds: Mapping) -> dict:
    """Task, phrasing, seed and run counts plus the official parameters of the site experiment."""
    capabilities = _constant(matrix, "SITE_CAPABILITIES")
    kinds = _constant(matrix, "SITE_TASKS")
    seeds = _constant(matrix, "STAGE31_SEEDS")
    tasks = design["tasks"]
    design_caps = sorted({t["capability"] for t in tasks})
    if design_caps != sorted(capabilities):
        raise SiteDesignError(
            f"design.json capabilities {design_caps} differ from SITE_CAPABILITIES {sorted(capabilities)}"
        )
    design_kinds = sorted({t["task_kind"] for t in tasks})
    if design_kinds != sorted(kinds):
        raise SiteDesignError(f"design.json task kinds {design_kinds} differ from SITE_TASKS {sorted(kinds)}")
    pairs = sorted((t["capability"], t["task_kind"]) for t in tasks)
    if pairs != sorted(product(capabilities, kinds)):
        raise SiteDesignError(
            f"design.json has {len(tasks)} tasks, not exactly one per capability and task kind "
            f"({len(capabilities)} x {len(kinds)})"
        )
    params: dict[str, float] = {}
    for name, (capability, element, field) in _PARAMETERS.items():
        try:
            raw = design["capabilities"][capability]["parameters"][element][field]
        except (KeyError, TypeError):
            raise SiteDesignError(
                f"design.json: no {element} {field} for capability {capability}"
            ) from None
        params[name] = _number(raw, f"design.json {element} {field}")
    for name, capability in _THRESHOLDS.items():
        try:
            raw = thresholds["stop_gap_min_m"][capability]
        except (KeyError, TypeError):
            raise SiteDesignError(f"verifier_thresholds.json: no stop gap for capability {capability}") from None
        params[name] = _number(raw, f"verifier_thresholds.json capability {capability}")
    return {
        "n_tasks": len(capabilities),
        "n_phrasings": len(kinds),
        "n_seeds": len(seeds),
        "n_runs": len(capabilities) * len(kinds) * len(seeds),
        "params": dict(sorted(params.items())),
    }


def drop_conventions(reference_cliff: Mapping, guide: Mapping) -> dict:
    """``drops`` of the derived site.json: the cliff drop of the Stage 3.1 capability-5 reference scene
    (``data/stage31/reference_cliff.json``) and the drop the site compile guide assumes when a request
    states none (``data/site/guide_conventions.json``)."""
    try:
        reference = reference_cliff["reference"]
        capability, reference_drop = reference["capability"], reference["drop_m"]
        guide_drop = guide["guide"]["cliff_drop_m"]
    except (KeyError, TypeError) as error:
        raise SiteDesignError(f"reference_cliff.json or guide_conventions.json lacks {error}") from None
    if capability != 5:
        raise SiteDesignError(f"reference_cliff.json: capability {capability}, expected 5")
    return {
        "stage31_reference_drop_m": _number(reference_drop, "reference_cliff.json drop_m"),
        "guide_default_drop_m": _number(guide_drop, "guide_conventions.json cliff_drop_m"),
    }
