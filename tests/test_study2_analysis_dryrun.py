"""The Study 2 analysis dry run (scripts/study2_analysis_dryrun.py): its committed report regenerates byte for byte from
the committed dev run records (artifacts/study2-analysis-dryrun-r1/)."""

from __future__ import annotations

from pathlib import Path

from scripts import study2_analysis_dryrun as dry

REPORT = Path("artifacts/study2-analysis-dryrun-r1/report.json")


def test_the_committed_report_regenerates_byte_for_byte() -> None:
    assert dry.main(["--out", str(REPORT), "--check"]) == 0


def test_every_dev_record_recomputes_and_oc1_and_oc4_compute() -> None:
    out = dry.report()
    assert out["records"] == out["recompute_equal"] == 18
    sc = [v for v in out["runs"].values() if v["cell"] == "Q2-SC"]
    assert sc and all("not_applicable" in v["oc1"]["dynamic"] for v in sc)
    hy = [v for v in out["runs"].values() if v["cell"] == "Q2-Hy"]
    assert hy and all(isinstance(v["oc4_proxies"]["MAST-2.5"], int) for v in hy)
