"""``scripts/check_track_g_constants.py`` (E2's constant check of the Track G draft, S3-B39): the close-pass window is
computed only from a number, so a record that leaves the limit to E1 ("set by E1", RA's revision dbe0821) is listed,
not a crash; with the operator's convention limit set, every record's window comes from it."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]


def _script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "check_track_g_constants", REPO / "scripts" / "check_track_g_constants.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _record(rid: str, robot: str, limit: Any) -> dict[str, Any]:
    return {
        "id": rid,
        "family": "apartment_v1",
        "robot": robot,
        "prompt": "The Jackal drives past the armchair and the floor lamp.",
        "motion_task": {"payload_required": False},
        "objects": [{"id": "armchair_01", "asset": "armchair_01"}],
        "lights": [],
        "movers": [],
        "features": [],
        "route_proximity": {"subjects": ["armchair_01"], "min_count": 2, "max_distance_m": limit},
    }


def test_a_limit_left_to_e1_is_listed_and_a_number_gives_its_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    script = _script()
    # DEC-58 (26 Oct) set the limit from the relation convention table; without it a record's own number is used
    assert script.CLOSE_PASS_LIMIT_M == {"jackal": 0.68, "humanoid": 0.675}
    monkeypatch.setattr(script, "CLOSE_PASS_LIMIT_M", None)
    records = [_record("G-AJ-01", "jackal", "set by E1"), _record("G-AH-01", "humanoid", 0.5)]
    lists = script.feasibility(records, script.constants())
    assert lists["close_pass_limit_unset"] == ["G-AJ-01"]
    assert lists["ob_prox_window_m"] == {"G-AH-01": 0.075}  # 0.5 - (0.45 - 0.025)
    path = tmp_path / "records.json"
    path.write_text(json.dumps({"records": records}), encoding="utf-8")
    assert (
        script.main(["--records", str(path)]) == 0
    )  # the whole check runs on the revision's shape
    capsys.readouterr()
    monkeypatch.setattr(script, "CLOSE_PASS_LIMIT_M", {"jackal": 0.68, "humanoid": 0.675})
    lists = script.feasibility(records, script.constants())
    assert lists["ob_prox_window_m"] == {"G-AJ-01": 0.25, "G-AH-01": 0.25}
    assert lists["close_pass_limit_unset"] == []
