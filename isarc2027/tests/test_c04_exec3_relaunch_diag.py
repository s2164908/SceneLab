"""The facts behind the paper's half sentence that an after-evolution pass failed on a re-run (U39, PM R43).

``data/stage31/c04_exec3_relaunch_diag.json`` is Lane C's Task 19 summary, copied byte for byte: two
relaunches of execution 3 of run s31-4daea7a580b2b69bb719 (cell c04/C/11) from the archived template,
on the stage31-rc3 Unity project without the appearance-layer patch.
"""

import json
from pathlib import Path

import pytest

from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
DIAG = "data/stage31/c04_exec3_relaunch_diag.json"
RUN_ID = "s31-4daea7a580b2b69bb719"
RECORD = f"data/stage31/records/{RUN_ID}.json"


def _read(rel):
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def diag():
    return _read(DIAG)


def test_schema_and_sha256_match_the_manifest(diag):
    assert diag["schema"] == "isarc27-c04-exec3-relaunch-diag/v1"
    assert sha256_file(REPO / DIAG) == _read("data/MANIFEST.json")["files"][DIAG]["sha256"]


def test_two_launches_one_placed_one_failed(diag):
    launches = diag["launches"]
    assert len(launches) == 2
    assert diag["summary"] == {"launches": 2, "passed": 1, "failed": 1}
    placed = [x for x in launches if x["passed"]]
    failed = [x for x in launches if not x["passed"]]
    assert len(placed) == len(failed) == 1
    assert (placed[0]["outcome_code"], placed[0]["false_predicates"]) == ("PLACED", [])
    assert placed[0]["verdict_equals_archive"] is True
    assert failed[0]["outcome_code"] is None and len(failed[0]["false_predicates"]) == 5
    assert failed[0]["verdict_equals_archive"] is False


def test_both_launches_use_the_archived_template_and_seed(diag):
    for launch in diag["launches"]:
        assert launch["template_sha256"] == diag["archive"]["template_sha256"], launch["label"]
        assert launch["seed"] == diag["execution_seed"], launch["label"]


def test_unity_project_is_not_patched(diag):
    code = diag["code"]
    assert code["unity_project_patched"] is False
    assert code["unity_project_commit"] == code["unity_project_tag_commit"]
    assert code["unity_project_tag"] == "stage31-rc3"


def test_execution_3_of_the_run_and_its_archived_record(diag):
    assert (diag["run_id"], diag["execution_index"], diag["archive"]["selection"]["execution_index"]) == (RUN_ID, 3, 3)
    archive, record = diag["archive"], _read(RECORD)
    assert archive["record_sha256"] == sha256_file(REPO / RECORD)
    assert (record["run_id"], record["task_id"]) == (RUN_ID, diag["task_id"])
    assert record["selection"] == archive["selection"]
    assert record["executions"][3]["seed"] == diag["execution_seed"]
    assert record["executions"][3]["candidate_id"] == diag["candidate_id"]
    assert archive["outcome_code"] == "PLACED" and archive["selection"]["passed"] is True


def test_manifest_names_the_generator_and_the_code(diag):
    entry = _read("data/MANIFEST.json")["files"][DIAG]
    assert entry["generator"] == {"path": diag["generator"]["script"], "sha256": diag["generator"]["script_sha256"]}
    assert diag["code"]["harness_commit"] in entry["ref"]
    assert diag["code"]["unity_project_commit"] in entry["ref"]
