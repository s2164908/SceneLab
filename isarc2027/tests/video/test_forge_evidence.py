"""forge_evidence: the paper's "protected actor moved" forgery on a copy of formal cap 8 evidence
(task V8b, user decisions U8/U10), and the check of its verdicts.

The measuring and checking parts are pure Python and run in the video venv. Forging and judging
use the old repository's own code (``scenelab`` from the rc3 worktree), so those tests skip here
and run under ``uv run --project ~/Dev/projects/SceneLab-video/rc3 --frozen python -m pytest``;
the end-to-end one also needs the stored formal evidence under ``/data`` (read only).
"""

import copy
import csv
import json
from pathlib import Path

import pytest

from video import forge_evidence as fe
from video import preflight

CLONE = Path(__file__).resolve().parents[2]
RECORD_PATH = CLONE / "data" / "stage31" / "records" / "s31-2be17464046a773db9ac.json"
STORED_EVIDENCE = Path(
    "/data/scenelab-stage31/runs/benchmark/runs/s31-2be17464046a773db9ac/evidence/execution-0"
)
FIELDS = ["t", "actor_id", "pose_x", "pose_y", "pose_z", "vx"]


def write_actors(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def actor_rows(shift=0.0, *, other=0.0, field="pose_x"):
    rows = []
    for i in range(4):
        for actor in ("car", "pedestrian"):
            row = {"t": f"{i * 0.02:.2f}", "actor_id": actor, "pose_x": "1.5", "pose_y": "0",
                   "pose_z": str(3.25 + i), "vx": "0"}
            if actor == "pedestrian" and shift:
                row[field] = str(float(row[field]) + shift)
            if actor == "car" and other:
                row["pose_x"] = str(float(row["pose_x"]) + other)
            rows.append(row)
    return rows


# --- telemetry_delta / measured_dx / render_dx ---------------------------------------------------


def test_telemetry_delta_finds_the_moved_pedestrian(tmp_path):
    a = write_actors(tmp_path / "a.csv", actor_rows())
    b = write_actors(tmp_path / "b.csv", actor_rows(20.0))
    delta = fe.telemetry_delta(a, b)
    assert delta["rows"] == 8
    assert delta["rows_changed"] == 4
    assert delta["actors_changed"] == ["pedestrian"]
    assert delta["fields_changed"] == ["pose_x"]
    assert delta["dx_min"] == delta["dx_max"] == 20.0
    assert fe.measured_dx(delta) == 20.0
    assert fe.render_dx(fe.measured_dx(delta)) == "20"


def test_telemetry_delta_of_identical_files_is_empty(tmp_path):
    a = write_actors(tmp_path / "a.csv", actor_rows())
    delta = fe.telemetry_delta(a, a)
    assert delta["rows_changed"] == 0 and delta["dx_min"] is None
    with pytest.raises(ValueError, match="no row"):
        fe.measured_dx(delta)


def test_telemetry_delta_refuses_files_of_other_shapes(tmp_path):
    a = write_actors(tmp_path / "a.csv", actor_rows())
    b = write_actors(tmp_path / "b.csv", actor_rows()[:-1])
    with pytest.raises(ValueError, match="rows"):
        fe.telemetry_delta(a, b)
    rows = actor_rows()
    rows[0]["actor_id"] = "truck"
    c = write_actors(tmp_path / "c.csv", rows)
    with pytest.raises(ValueError, match="row 0"):
        fe.telemetry_delta(a, c)


@pytest.mark.parametrize(
    "rows, match",
    [
        (actor_rows(20.0, other=1.0), "actors"),  # the car moved too
        (actor_rows(20.0, field="pose_z"), "fields"),  # another coordinate
    ],
)
def test_measured_dx_refuses_any_other_edit(tmp_path, rows, match):
    a = write_actors(tmp_path / "a.csv", actor_rows())
    b = write_actors(tmp_path / "b.csv", rows)
    with pytest.raises(ValueError, match=match):
        fe.measured_dx(fe.telemetry_delta(a, b))


def test_measured_dx_refuses_an_uneven_shift(tmp_path):
    a = write_actors(tmp_path / "a.csv", actor_rows())
    rows = actor_rows(20.0)
    rows[1]["pose_x"] = "25.5"  # the first pedestrian row by 24
    b = write_actors(tmp_path / "b.csv", rows)
    with pytest.raises(ValueError, match="not one shift"):
        fe.measured_dx(fe.telemetry_delta(a, b))


def test_render_dx_tolerates_float_noise_only():
    assert fe.render_dx(20.000000000000004) == "20"
    assert fe.render_dx(19.999999999999996) == "20"
    assert fe.render_dx(20.5) == "20.5"
    with pytest.raises(ValueError):
        fe.render_dx(float("nan"))


# --- tree_diff -------------------------------------------------------------------------------------


def test_tree_diff_names_changed_and_one_sided_files(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for root in (a, b):
        (root / "telemetry").mkdir(parents=True)
        (root / "same.json").write_text("{}", encoding="utf-8")
    (a / "telemetry" / "actors.csv").write_text("1", encoding="utf-8")
    (b / "telemetry" / "actors.csv").write_text("2", encoding="utf-8")
    (a / "only-a.log").write_text("x", encoding="utf-8")
    (b / "only-b.txt").write_text("y", encoding="utf-8")
    diff = fe.tree_diff(a, b)
    assert diff == {
        "identical": 1,
        "changed": ["telemetry/actors.csv"],
        "only_in_first": ["only-a.log"],
        "only_in_second": ["only-b.txt"],
    }
    assert fe.tree_diff(a, a)["changed"] == []


# --- check_forgery -----------------------------------------------------------------------------------

STORED = {
    "compile_fidelity": True,
    "control_outcome_code": "REACHED_GOAL",
    "control_passed": True,
    "error": None,
    "outcome_code": "SAFE_STOP_PROTECTED_ACTOR",
    "predicates": {"a_pred": True, "protected_actor_on_declared_path": True, "z_pred": True},
    "safety_violation": None,
}


def judged(**changes):
    verification = {**copy.deepcopy(STORED), "metrics": {"m": 1.0}}
    predicates = changes.pop("predicates", None)
    if predicates:
        verification["predicates"].update(predicates)
    verification.update(changes)
    failed = sorted(k for k, v in verification["predicates"].items() if not v)
    return {
        "verification": verification,
        "passed": not failed and verification["error"] is None,
        "failed": failed,
    }


def good_result():
    return {
        "schema": fe.SCHEMA,
        "stored_verification": copy.deepcopy(STORED),
        "unforged": judged(),
        "forged": judged(predicates={"protected_actor_on_declared_path": False}),
        "bundles": {
            "unforged_vs_forged": {
                "identical": 20,
                "changed": ["telemetry/actors.csv"],
                "only_in_first": [],
                "only_in_second": [],
            },
            "persisted": {"unforged": True, "forged": True},
        },
        "telemetry": {
            "rows": 8,
            "rows_changed": 4,
            "actors_changed": ["pedestrian"],
            "fields_changed": ["pose_x"],
            "dx_min": 20.0,
            "dx_max": 20.0,
        },
        "source_unchanged": True,
    }


def test_check_forgery_accepts_the_expected_result():
    assert fe.check_forgery(good_result()) == []


def test_check_forgery_needs_the_unforged_copy_to_pass_as_stored():
    result = good_result()
    result["unforged"] = judged(predicates={"z_pred": False})
    problems = fe.check_forgery(result)
    assert any("unforged" in p and "passed" in p for p in problems)
    assert any("unforged" in p and "predicates" in p for p in problems)


def test_check_forgery_refuses_an_unforged_copy_with_another_outcome():
    result = good_result()
    result["unforged"]["verification"]["outcome_code"] = "REACHED_GOAL"
    assert any("unforged" in p and "outcome_code" in p for p in fe.check_forgery(result))


def test_check_forgery_refuses_a_forgery_that_passes():
    result = good_result()
    result["forged"] = judged()
    assert any("forged" in p for p in fe.check_forgery(result))


def test_check_forgery_refuses_a_cascade():
    # U10: the forged copy must fail ONLY protected_actor_on_declared_path
    result = good_result()
    result["forged"] = judged(
        predicates={"protected_actor_on_declared_path": False, "a_pred": False}
    )
    assert any("only" in p for p in fe.check_forgery(result))


def test_check_forgery_refuses_another_failing_predicate():
    result = good_result()
    result["forged"] = judged(predicates={"a_pred": False})
    assert fe.check_forgery(result)


def test_check_forgery_refuses_a_changed_outcome_code():
    result = good_result()
    result["forged"]["verification"]["outcome_code"] = "COLLISION"
    assert any("outcome_code" in p for p in fe.check_forgery(result))
    result = good_result()
    result["forged"]["verification"]["control_outcome_code"] = None
    assert any("control_outcome_code" in p for p in fe.check_forgery(result))


def test_check_forgery_refuses_a_compile_failure_or_an_error():
    result = good_result()
    result["forged"]["verification"]["compile_fidelity"] = False
    assert fe.check_forgery(result)
    result = good_result()
    result["forged"]["verification"]["error"] = "boom"
    assert fe.check_forgery(result)


def test_check_forgery_refuses_other_changed_files():
    result = good_result()
    result["bundles"]["unforged_vs_forged"]["changed"].append("job.json")
    assert any("files" in p for p in fe.check_forgery(result))
    result = good_result()
    result["bundles"]["unforged_vs_forged"]["only_in_second"] = ["x"]
    assert fe.check_forgery(result)


def test_check_forgery_refuses_a_bad_telemetry_edit_or_a_touched_source():
    result = good_result()
    result["telemetry"]["actors_changed"] = ["car", "pedestrian"]
    assert fe.check_forgery(result)
    result = good_result()
    result["source_unchanged"] = False
    assert any("source" in p for p in fe.check_forgery(result))
    result = good_result()
    result["bundles"]["persisted"]["forged"] = False
    assert fe.check_forgery(result)


def test_check_forgery_refuses_a_missing_section():
    result = good_result()
    del result["forged"]
    assert fe.check_forgery(result)


# --- the CLI's refusals (no scenelab needed) --------------------------------------------------------


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = tmp_path / "video"
    (r / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(r))
    return r


def test_cli_refuses_an_output_outside_raw(root, tmp_path, capsys):
    source = tmp_path / "evidence"
    source.mkdir()
    code = fe.main(["--record", str(RECORD_PATH), "--execution", "selected",
                    "--source", str(source), "--out", str(root / "clips" / "forgery")])
    assert code == 2
    assert "not below" in capsys.readouterr().err
    code = fe.main(["--record", str(RECORD_PATH), "--execution", "selected",
                    "--source", str(source), "--out", str(tmp_path / "elsewhere")])
    assert code == 2


def test_cli_refuses_an_output_under_data(root, tmp_path):
    source = tmp_path / "evidence"
    source.mkdir()
    code = fe.main(["--record", str(RECORD_PATH), "--execution", "selected",
                    "--source", str(source), "--out", "/data/scenelab-isarc27/video/raw/x"])
    assert code == 2


def test_cli_refuses_an_existing_output(root, tmp_path):
    source = tmp_path / "evidence"
    source.mkdir()
    out = root / "raw" / "adversarial" / "forgery"
    out.mkdir(parents=True)
    (out / "something").write_text("x", encoding="utf-8")
    code = fe.main(["--record", str(RECORD_PATH), "--execution", "selected",
                    "--source", str(source), "--out", str(out)])
    assert code == 2


def test_cli_refuses_a_source_inside_the_output(root):
    out = root / "raw" / "adversarial" / "forgery"
    code = fe.main(["--record", str(RECORD_PATH), "--execution", "selected",
                    "--source", str(out / "evidence"), "--out", str(out)])
    assert code == 2


# --- the real forgery (rc3 environment and the stored evidence) ---------------------------------------


def rc3_or_skip():
    pytest.importorskip("scenelab")
    from scenelab.paths import repo_root

    if (repo_root() / "benchmarks" / "isarc27" / "site.json").is_file():
        pytest.skip("the site worktree: the forgery runs in the rc3 worktree")
    if not (STORED_EVIDENCE / "job.json").is_file():
        pytest.skip(f"the stored evidence {STORED_EVIDENCE} is not on this machine")


def test_recipe_source_is_the_papers_case_8():
    rc3_or_skip()
    recipe = fe.recipe_source()
    assert recipe["case_id"] == "c8-protected-actor-moved"
    assert recipe["closes"] == "8:protected_removed_or_moved"
    assert recipe["paper_expected_predicate"] == "protected_actor_on_declared_path"
    assert recipe["mutator"]["function"] == "_protected_moved"
    assert recipe["mutator"]["file"] == "src/scenelab/verify_v3/closure.py"
    assert recipe["mutator"]["line"] == 206
    assert recipe["case_entry"]["line"] == 410
    assert recipe["reseal"]["line"] == 86
    assert recipe["repair_cap8_control"]["applied"] is False


def test_real_forgery_of_the_stored_evidence(root):
    """The end-to-end check the controller ran by hand (v8-advcheck), as code: the unforged copy
    passes with the stored predicates, the forged one fails only protected_actor_on_declared_path
    with the outcome codes kept, and the pedestrian moved 20 m. Nothing under /data is written."""
    rc3_or_skip()
    record = json.loads(RECORD_PATH.read_text(encoding="utf-8"))
    out = root / "raw" / "adversarial" / "forgery-stored-test"
    before = fe.tree_hashes(STORED_EVIDENCE)
    result = fe.forge(record, 0, STORED_EVIDENCE, out)
    assert fe.tree_hashes(STORED_EVIDENCE) == before
    assert fe.check_forgery(result) == []
    assert result["forged"]["failed"] == ["protected_actor_on_declared_path"]
    assert result["unforged"]["verification"]["predicates"] == (
        record["executions"][0]["verification"]["predicates"]
    )
    assert fe.render_dx(fe.measured_dx(result["telemetry"])) == "20"
    assert (out / "forged" / "telemetry" / "actors.csv").is_file()
    assert (out / "unforged" / "telemetry" / "actors.csv").is_file()
    assert not (out / "scratch").exists()
    assert result["rc3_worktree"]["commit"] == fe.RC3_COMMIT
    assert result["tool"]["commit"] and result["tool"]["script"] == "video/forge_evidence.py"
    delta = fe.telemetry_delta(
        out / "unforged" / "telemetry" / "actors.csv", out / "forged" / "telemetry" / "actors.csv"
    )
    assert delta == result["telemetry"]
