"""``scripts/analysis_dryrun.py`` (the end-to-end dry run on a real campaign's raw directory):
recompute-equality reported per record and no section crashing, on a partial synthetic campaign laid out as the
campaign writes it."""

from __future__ import annotations

import json
import runpy
from pathlib import Path
from typing import Any

from scenelab.runs_v2.record import RunRecordV2, write_record
from tests.eval_v2.test_analyze import G, R, campaign

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "analysis_dryrun.py"


def layout(tmp_path: Path, runs: list[RunRecordV2]) -> Path:
    raw = tmp_path / "raw"
    for r in runs:
        block = f"G{G.index(r.task_id):02d}" if r.task_id in G else f"R{R.index(r.task_id):02d}"
        d = raw / "runs" / str(r.run_id)
        d.mkdir(parents=True)
        write_record(d / "run_record.json", r)
        (d / "slot.json").write_text(json.dumps({"slot": f"S1/{block}-x/{r.cell}", "attempt": 1}))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"fixtures": {b: {"lint_class": "EMERGENT"} for b in R}}))
    return raw


def dry(tmp_path: Path, runs: list[RunRecordV2]) -> dict[str, Any]:
    raw = layout(tmp_path, runs)
    module = runpy.run_path(str(SCRIPT))
    return module["dry_run"](raw, tmp_path / "manifest.json", "S-full")  # type: ignore[no-any-return]


def test_a_partial_campaign_is_refused_and_reported_and_no_section_crashes(tmp_path: Path) -> None:
    partial = [r for r in campaign() if r.cell in ("MA", "S*")]  # no MA-static, no S*-struct
    out = dry(tmp_path, partial)
    # the synthetic records are edited copies of one MA run, so recompute-equality refuses them: the dry run reports
    # that per record and still runs every section on its own
    assert out["full_analysis"]["status"] == "refused"
    assert "fail recompute-equality" in out["full_analysis"]["reason"]
    assert all(v != "equal" for v in out["recompute_equality"].values())
    statuses = {s["section"]: s["status"] for s in out["sections"]}
    assert "crashed" not in statuses.values()
    assert statuses["confirmatory"] == "refused" and statuses["table1"] == "not run"
    assert statuses["prevalence_arm"] == "not run" and statuses["pc_r"] == "computed"
    assert out["slots_with_slot_json"] == len(partial)
