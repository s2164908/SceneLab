"""``scripts/burnin_dry_run.py`` (S3-B18's dry run): from six dev Track G records in RA's uneven 2/1/1/2 split, the
harness's burn-in order keeps every prompt once (the campaign's rule would keep one super-block of four), and the
schedule has 06 §8.4's cells: 24 Track G runs, 6 Track R runs, 14 derived arms and 2 precomputes; the projection is
written."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]


def _script() -> Any:
    spec = importlib.util.spec_from_file_location(
        "burnin_dry_run", REPO / "scripts" / "burnin_dry_run.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_dry_run_keeps_every_dev_prompt_and_06s_cells(tmp_path: Path, capsys: Any) -> None:
    split = [
        ("DEV-AJ-1", "apartment_v1", "jackal"),
        ("DEV-AJ-2", "apartment_v1", "jackal"),
        ("DEV-AH-1", "apartment_v1", "humanoid"),
        ("DEV-YJ-1", "street_yard_v1", "jackal"),
        ("DEV-YH-1", "street_yard_v1", "humanoid"),
        ("DEV-YH-2", "street_yard_v1", "humanoid"),
    ]
    records = [{"id": i, "family": f, "robot": r} for i, f, r in split]
    records.append(
        {"id": "G-AJ-01", "family": "apartment_v1", "robot": "jackal"}
    )  # not a dev prompt
    path = tmp_path / "records.json"
    path.write_text(json.dumps({"records": records}), encoding="utf-8")
    out = tmp_path / "dry"
    _script().main(["--records", str(path), "--out", str(out)])
    capsys.readouterr()
    order = json.loads((out / "order.json").read_text(encoding="utf-8"))
    g = [b["task_id"] for b in order["blocks"] if b["track"] == "G"]
    assert sorted(g) == sorted(i for i, _, _ in split)
    assert all(
        sorted(b["cells"]) == sorted(("MA", "MA-static", "S*-struct", "S*"))
        for b in order["blocks"]
        if b["track"] == "G"
    )
    assert sorted(b["task_id"] for b in order["blocks"] if b["track"] == "R") == [
        "dev-d10b-apartment",
        "dev-d6-apartment",
    ]
    task_set = json.loads((out / "task_set.json").read_text(encoding="utf-8"))
    for task in (t for t in task_set["tasks"] if t["track"] == "R"):
        assert (REPO / task["goal"]).is_file()  # E2's compiled draft
        assert Path(task["prompt"]).read_text(encoding="utf-8").startswith("The Jackal")
    projection = json.loads((out / "projection.json").read_text(encoding="utf-8"))
    assert projection["slots_by_kind"] == {"precompute": 2, "run": 30, "derived": 14}
    assert (
        projection["typical"]["jobs"]
        < projection["cap_bound"]["jobs"]
        == projection["harness_projected_jobs"]
    )
