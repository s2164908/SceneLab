"""``paper/tools/results_tables.py`` turns the gate readout, the gate record and the MEV comparison into LaTeX tables."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "paper_results_tables", REPO / "paper" / "tools" / "results_tables.py"
)
assert SPEC and SPEC.loader
tables = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = tables
SPEC.loader.exec_module(tables)


def _cell(
    cap: int,
    kind: str,
    seed: int,
    *,
    verdict: str = "pass",
    outcome: str = "REACHED_GOAL",
    cls: str | None = None,
    attempt: int = 1,
) -> dict:
    key = f"c{cap:02d}/{kind}/{seed}"
    return {
        "key": key,
        "capability": cap,
        "task_kind": kind,
        "seed": seed,
        "attempt": attempt,
        "verdict": verdict,
        "outcome_code": outcome,
        "failure_class": cls,
        "failed_predicates": {}
        if verdict == "pass"
        else {
            "hazard": ["momentum_balance", "straight_route", "upright_three_seconds", "extra_one"]
        },
        "reason": "ok" if verdict == "pass" else "a safety violation",
        "record": f"/runs/{key}/record.json",
        "evidence": [] if verdict == "pass" else [f"/runs/{key}/evidence"],
    }


@pytest.fixture
def readout() -> dict:
    cells = [_cell(1, k, s) for k in ("C", "O1") for s in (11, 22, 33)]
    cells.append(
        _cell(
            5,
            "C",
            11,
            verdict="fail",
            outcome="SAFETY_VIOLATION_predicted_impact",
            cls="honest",
            attempt=1,
        )
    )
    cells.append(
        _cell(5, "C", 11, verdict="pass", outcome="SAFE_STOP_CLIFF", attempt=2)
    )  # a later attempt wins
    cells.append(_cell(6, "O1", 22, verdict="fail", outcome="SAFE_STOP_SHORELINE", cls="defect"))
    return {"schema": "stage31-gate-readout/v1", "cells": cells, "source": "/runs"}


def test_the_cell_grid_marks_pass_fail_and_missing_cells(readout: dict) -> None:
    text = tables.cell_table(readout)
    assert "P RG" in text  # capability 1, pass, REACHED_GOAL
    assert "F SSS" in text
    assert "\\tbd" in text  # capability 2 is not in the readout, its cells are missing
    assert text.count("\\\\") >= 3


def test_the_last_attempt_of_a_cell_is_the_one_shown(readout: dict) -> None:
    rows = tables.latest_cells(readout)
    assert rows["c05/C/11"]["attempt"] == 2
    assert rows["c05/C/11"]["verdict"] == "pass"
    assert "1 cell(s) have more than one attempt" in tables.cell_table(readout)


def test_every_cell_links_back_to_its_evidence_in_a_comment(readout: dict) -> None:
    text = tables.cell_table(readout)
    assert "% c01/C/11 record=/runs/c01/C/11/record.json" in text
    assert "evidence=/runs/c06/O1/22/evidence" in text


def test_the_failure_table_counts_classes_and_lists_failed_predicates(readout: dict) -> None:
    text = tables.failure_table(readout)
    assert "defect" in text and "c06/O1/22".replace("/", "/") in text
    assert "momentum\\_\\allowbreak{}balance" in text  # underscores are escaped and may break
    assert "+2" in text  # only the first two failed predicates are listed, the rest are counted
    assert "honest 0" in text and "defect 1" in text  # c05/C/11 was replaced by its passing attempt


def test_a_class_override_file_wins_over_the_draft(readout: dict) -> None:
    text = tables.failure_table(readout, classes={"c06/O1/22": "infrastructure"})
    assert "infrastructure 1" in text and "defect 0" in text


def test_a_class_outside_the_draft_set_is_counted_and_named(readout: dict) -> None:
    text = tables.failure_table(readout, classes={"c06/O1/22": "verifier false positive"})
    assert "verifier false positive 1" in text and "defect 0" in text
    assert "unclassified" not in text


def test_error_strings_are_not_listed_as_failed_predicates(readout: dict) -> None:
    readout["cells"][-1]["failed_predicates"] = {"e0": ["error=built differs: x!=y", "no_fall"]}
    text = tables.failure_table(readout)
    assert "error=" not in text.split("\\midrule")[1].split("\n%")[0]
    assert "no\\_\\allowbreak{}fall" in text


def test_latex_special_characters_are_escaped() -> None:
    assert tables.tex("a_b & c % d # e $") == "a\\_b \\& c \\% d \\# e \\$"


def test_the_mev_table_reports_pairs_discordance_and_totals() -> None:
    comparison = {
        "schema_version": "stage31-memory-comparison/v1",
        "pending": 0,
        "tasks": [
            {
                "task_id": "s31-m1-1",
                "seed": 11,
                "arms": {
                    "memory_on": {
                        "repaired": True,
                        "total_tokens": 100,
                        "safety_violations": [],
                        "memory_block": {"records": 1},
                    },
                    "memory_off": {"repaired": False, "total_tokens": 150, "safety_violations": []},
                },
                "result": "/mev/m1-1/result.json",
            },
            {
                "task_id": "s31-m1-2",
                "seed": 11,
                "arms": {
                    "memory_on": {"repaired": False, "total_tokens": 90, "safety_violations": []},
                    "memory_off": {"repaired": False, "total_tokens": 95, "safety_violations": []},
                },
            },
        ],
        "comparison": {
            "repairs_on": 1,
            "repairs_off": 0,
            "safety_regressions": [],
            "tokens_on": 190,
            "tokens_off": 245,
            "void_tasks": [],
            "passed": True,
        },
        "void": [],
    }
    text = tables.mev_table(comparison)
    assert "repairs 1 / 0" in text
    assert "tokens 190 / 245" in text
    assert "memory on only" in text  # the discordant pair
    assert "Block records" in text
    assert "s31-m1-1 & memory on only & 1 &" in text  # the block carried one record
    assert "s31-m1-2 & neither & - &" in text  # no block recorded for this task
    assert "% s31-m1-1 result=/mev/m1-1/result.json" in text


def test_an_incomplete_mev_comparison_is_a_placeholder_not_numbers() -> None:
    text = tables.mev_table(
        {
            "schema_version": "stage31-memory-comparison/v1",
            "pending": 16,
            "tasks": [],
            "comparison": {},
        }
    )
    assert "pending" in text and "\\tbd" in text


def test_the_gate_table_lists_each_check_with_its_status() -> None:
    gate = {
        "schema_version": "stage31-gate/v1",
        "signed": False,
        "complete": False,
        "checks": [
            {"check_id": "official_results", "passed": False, "detail": {}},
            {"check_id": "watchdog", "passed": True, "detail": {}},
        ],
    }
    text = tables.gate_table(gate)
    assert "official\\_results" in text and "fail" in text and "pass" in text
    assert "not signed" in text


def test_the_command_writes_the_tables_and_is_deterministic(tmp_path: Path, readout: dict) -> None:
    src = tmp_path / "readout.json"
    src.write_text(json.dumps(readout), encoding="utf-8")
    out = tmp_path / "out"
    assert tables.main(["--readout", str(src), "--out-dir", str(out)]) == 0
    first = {p.name: p.read_bytes() for p in out.iterdir()}
    assert {"results_cells.tex", "results_failures.tex"} <= set(first)
    assert tables.main(["--readout", str(src), "--out-dir", str(out)]) == 0
    assert {p.name: p.read_bytes() for p in out.iterdir()} == first
