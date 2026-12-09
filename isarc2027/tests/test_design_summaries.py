import copy
import json
from pathlib import Path

import pytest

from analysis.site_design import SiteDesignError, drop_conventions, site_design_summary
from analysis.study_design import (
    StudyDesignError,
    count_item_rows,
    study_design_summary,
    study_design_summary_from_code,
)

REPO = Path(__file__).resolve().parent.parent


def _read(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


@pytest.fixture
def parts():
    return (
        _read("data/site/design.json"),
        _read("data/site/matrix.json"),
        _read("data/site/verifier_thresholds.json"),
    )


def test_site_design_summary_values(parts):
    assert site_design_summary(*parts) == {
        "n_tasks": 3,
        "n_phrasings": 3,
        "n_seeds": 3,
        "n_runs": 27,
        "params": {
            "object_mass_kg": 0.4,
            "slab_drop_m": 3.5,
            "slab_drop_tol_m": 0.25,
            "slab_stop_m": 1.0,
            "vehicle_speed_mps": 10.0,
            "worker_clearance_m": 1.5,
        },
    }


def _mutated(parts, which, mutate):
    docs = copy.deepcopy(parts)
    mutate(docs[which])
    return docs


@pytest.mark.parametrize(
    ("which", "mutate", "match"),
    [
        (1, lambda m: m["constants"].update(SITE_CAPABILITIES=[2, 5]), "capabilities"),
        (1, lambda m: m["constants"].update(SITE_TASKS=["W1", "W2"]), "task kinds"),
        (0, lambda d: d["tasks"].pop(), "tasks"),
        (0, lambda d: d["tasks"][1].update(task_kind="W1"), "tasks"),
        (0, lambda d: d["capabilities"]["2"]["parameters"].pop("box_mass"), "box_mass"),
        (0, lambda d: d["capabilities"]["5"]["parameters"].pop("slab_drop"), "slab_drop"),
        (2, lambda t: t["stop_gap_min_m"].pop("8"), "8"),
        (1, lambda m: m["constants"].update(STAGE31_SEEDS=[]), "STAGE31_SEEDS"),
    ],
)
def test_site_design_summary_rejects_inconsistent_inputs(parts, which, mutate, match):
    with pytest.raises(SiteDesignError, match=match):
        site_design_summary(*_mutated(parts, which, mutate))


ITEMS = 'item_id,image,prompt,image_sha256\nS01,S01.jpg,"a, b\nc ""q""",abc\nS02,S02.jpg,plain,def\n'


def test_count_item_rows_handles_quoted_newlines_and_commas(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text(ITEMS, encoding="utf-8")
    assert count_item_rows(path) == 2


def test_study_design_summary(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text(ITEMS, encoding="utf-8")
    assert study_design_summary(path, per_stratum=1, strata=("fail", "abstain"), scale=range(1, 6)) == {
        "items_per_stratum": 1,
        "n_strata": 2,
        "n_items": 2,
        "rating_scale": [1, 5],
    }


def test_study_design_summary_rejects_row_mismatch(tmp_path):
    path = tmp_path / "items.csv"
    path.write_text(ITEMS, encoding="utf-8")
    with pytest.raises(StudyDesignError, match="2 .* 3"):
        study_design_summary(path, per_stratum=1, strata=("a", "b", "c"), scale=range(1, 6))


@pytest.mark.parametrize("scale", [range(0), range(1, 6, 2), range(5, 1, -1)])
def test_study_design_summary_rejects_odd_scale(tmp_path, scale):
    path = tmp_path / "items.csv"
    path.write_text(ITEMS, encoding="utf-8")
    with pytest.raises(StudyDesignError, match="scale"):
        study_design_summary(path, per_stratum=1, strata=("a", "b"), scale=scale)


def test_study_design_from_committed_code_and_items():
    assert study_design_summary_from_code(REPO / "study/out/items.csv") == {
        "items_per_stratum": 10,
        "n_strata": 3,
        "n_items": 30,
        "rating_scale": [1, 5],
    }


def test_drop_conventions_from_the_exported_files():
    reference, guide = _read("data/stage31/reference_cliff.json"), _read("data/site/guide_conventions.json")
    assert drop_conventions(reference, guide) == {
        "stage31_reference_drop_m": 15.0,
        "guide_default_drop_m": 11.0,
    }


@pytest.mark.parametrize(
    "reference, guide, match",
    [
        ({"reference": {"capability": 8, "drop_m": 15.0}}, {"guide": {"cliff_drop_m": 11.0}}, "capability 8"),
        ({"reference": {"capability": 5, "drop_m": "15"}}, {"guide": {"cliff_drop_m": 11.0}}, "expected a number"),
        ({"reference": {"capability": 5, "drop_m": 15.0}}, {}, "lacks"),
    ],
)
def test_drop_conventions_reject(reference, guide, match):
    with pytest.raises(SiteDesignError, match=match):
        drop_conventions(reference, guide)
