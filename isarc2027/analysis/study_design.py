"""Human-study design constants (derived ``study_design.json``), read from the study's own code.

``PER_STRATUM`` (the value ``study.build_items`` passes to ``sample_bundles``), ``STRATUM_ORDER``
(``study.sample``) and ``SCALE`` (``analysis.human``) are imported read-only; the committed
``study/out/items.csv`` must hold exactly ``PER_STRATUM x len(STRATUM_ORDER)`` items. The key, the
form responses and anything under the cold-storage human directory are never read here.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path


class StudyDesignError(ValueError):
    """The study's code constants and its committed item list disagree; no derived file is written."""


def count_item_rows(items_csv: Path) -> int:
    """Item rows of ``items.csv`` (header excluded; prompts contain newlines and commas)."""
    with open(items_csv, newline="", encoding="utf-8") as handle:
        return sum(1 for _ in csv.DictReader(handle))


def study_design_summary(
    items_csv: Path, *, per_stratum: int, strata: Sequence[str], scale: range
) -> dict:
    """Items per stratum, number of strata and items, and the rating scale ``[min, max]``."""
    if scale.step != 1 or len(scale) < 2:
        raise StudyDesignError(f"rating scale must be an ascending unit-step range, got {scale!r}")
    expected = per_stratum * len(strata)
    found = count_item_rows(items_csv)
    if found != expected:
        raise StudyDesignError(
            f"{items_csv.name} has {found} items, expected {expected} "
            f"({per_stratum} per stratum x {len(strata)} strata)"
        )
    return {
        "items_per_stratum": per_stratum,
        "n_strata": len(strata),
        "n_items": expected,
        "rating_scale": [scale[0], scale[-1]],
    }


def study_design_summary_from_code(items_csv: Path) -> dict:
    """``study_design_summary`` with the constants of the study modules."""
    from analysis.human import SCALE
    from study.build_items import PER_STRATUM
    from study.sample import STRATUM_ORDER

    return study_design_summary(items_csv, per_stratum=PER_STRATUM, strata=STRATUM_ORDER, scale=SCALE)
