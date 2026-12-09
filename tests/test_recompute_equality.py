"""Recompute-equality of the analysis (scripts/recompute_equality.py; 06 §14): regenerating the whole analysis from a
campaign's raw records, in fresh processes under different hash seeds, gives byte-identical output.  The fixture is a
small complete campaign written as a raw directory, with MA-1shot's derived records beside their parents."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from scripts import recompute_equality as req

from scenelab.runs_v2.derived import derived_path, write_derived
from scenelab.runs_v2.record import write_record
from tests.eval_v2.test_analyze import LINT, G, campaign


def _raw(tmp: Path) -> tuple[Path, Path]:
    from tests.runs_v2.test_derived import one_shot

    raw = tmp / "raw"
    runs = campaign()
    for r in runs:
        run_dir = raw / "runs" / str(r.run_id)
        write_record(run_dir / "run_record.json", r)
        if r.cell == "MA" and r.task_id in G[:3]:
            write_derived(derived_path(run_dir, "MA-1shot"), one_shot(r))
    manifest = tmp / "manifest.json"
    manifest.write_text(json.dumps({"fixtures": {b: {"lint_class": c} for b, c in LINT.items()}}))
    return raw, manifest


@pytest.mark.slow  # two fresh processes, about 5 s
def test_regenerating_a_campaigns_analysis_in_fresh_processes_is_byte_identical(
    tmp_path: Path,
) -> None:
    raw, manifest = _raw(tmp_path)
    out = req.check_case(raw, manifest, "S-full", None)
    assert out["identical"] and out["first_difference"] is None and len(set(out["sha256"])) == 1
    assert out["records"] == len(campaign()) and out["derived"] == 3
    assert out["sections"]["table1 derived rows"] == "computed"
    assert (
        out["sections"]["table1"] == "computed"
    )  # the confirmatory result computes on this campaign


def test_the_first_difference_names_the_json_path() -> None:
    a = {"sections": [{"output": {"k": 1, "n": 2}}], "records": 3}
    assert req.first_difference(a, a) is None
    assert (
        req.first_difference(a, {**a, "sections": [{"output": {"k": 2, "n": 2}}]})
        == "$.sections[0].output.k"
    )
    assert req.first_difference(a, {**a, "extra": 1}) == "$.extra"
    assert req.first_difference([1, 2], [1]) == "$[1]"


def test_a_case_names_its_raw_directory_and_optional_thresholds() -> None:
    assert req._case("s1=/r") == ("s1", Path("/r"), None)
    assert req._case("s2=/r,t.json") == ("s2", Path("/r"), Path("t.json"))
    with pytest.raises(Exception, match="NAME=RAW"):
        req._case("/r")
