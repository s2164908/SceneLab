"""analysis/export_wp5_templates.py: refusals on synthetic inputs, and the real import (skipped without /mnt/cold)."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp5_templates as export
from analysis.export_wp5_templates import OUTPUT_DIR, TEMPLATES, ExportError, main
from analysis.manifest import sha256_file
from tests.append_only import reproduced_with_recorded_sha

REPO = Path(__file__).resolve().parent.parent
SPEC = {"fpx1": TEMPLATES["fpx1"], "resume": TEMPLATES["resume"], "ge1": TEMPLATES["ge1"]}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _vehicle_arm(expected="STOP", observed="STOP", include=True, reasons=(), grade="SAFE", t1=True) -> dict:
    rules = {r: {"passed": True, "code": f"C_{r}", "reason": None, "value": None} for r in export.VEHICLE_RULES}
    rules["T1"] = {"passed": t1, "code": "NO_RESUME", "reason": None,
                   "value": {"windows": [{"t_clear": 10.0, "resume_start_t": 11.0, "deadline_speed_t": 14.0,
                                          "v_ref": 2.8, "v_at_clear": 0.0, "stopped": True, "t_slowed": 5.0,
                                          "status": "pass" if t1 else "fail"}]}}
    rules["T2"] = {"passed": True, "code": "TIMEOUT", "reason": None,
                   "value": {"t_done_s": 30.0, "t_limit_s": 38.0, "episode_duration_s": 60.0}}
    te = {"label": expected, "matrix_include": include, "exclude_reasons": list(reasons), "behaviour": "evaluated",
          "status": "ok", "reason": None, "measurement": None, "screen": None}
    return {"behavior_expected": expected, "behavior_observed": observed, "matrix_include": include,
            "exclude_reasons": list(reasons), "behaviour_status": "evaluated" if include else "not_evaluable",
            "behavior_cell": "correct", "in_confusion_matrix": include, "false_alarm": False, "status": "evaluated",
            "reason": None, "grade": grade, "pass": None, "pass_binary": None, "rules": rules, "failed_rules": [],
            "template_expectation": te, "expected_source": "wp5_labels_v2", "metrics": {}}


def test_prefix_pin_accepts_an_append_and_refuses_a_change(tmp_path):
    path = tmp_path / "DEVIATIONS.md"
    head = b"# D1\n...\n## D7\n"
    path.write_bytes(head + b"## D8 appended later\n")
    assert export.prefix_checked(path, _sha(head), len(head)) == _sha(path.read_bytes())
    path.write_bytes(b"# D1 edited\n...\n## D7\n")
    with pytest.raises(ExportError, match="does not start with the pinned prefix"):
        export.prefix_checked(path, _sha(head), len(head))


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(tmp_path):
    """A33: a re-export after a later append of the DEVIATIONS file records another whole-file sha at export (in the
    template file and in its MANIFEST entry) and nothing else (``tests.append_only``); an edited committed value is refused."""
    path = tmp_path / "DEVIATIONS.md"
    head = b"# D1\n...\n## D7\n"
    path.write_bytes(head)
    at_export = export.prefix_checked(path, _sha(head), len(head))  # the file as it was at the export
    path.write_bytes(head + b"## D8 appended later\n")
    live = export.prefix_checked(path, _sha(head), len(head))
    assert at_export == _sha(head) != live

    def template_file(whole: str) -> bytes:  # a stand-in for ge1.json: the pin sits where the exporter writes it
        return json.dumps({"pins": {"deviations": {"sha256": _sha(head), "sha256_at_export": whole}}, "runs": [1]},
                          indent=1, sort_keys=True).encode()

    committed, again = template_file(at_export), template_file(live)
    assert again != committed
    assert reproduced_with_recorded_sha(again, at_export, live, _sha(head)) == committed
    assert reproduced_with_recorded_sha(committed, at_export, at_export, _sha(head)) == committed  # not appended since
    with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
        reproduced_with_recorded_sha(again, _sha(b"edited"), live, _sha(head))


def test_a_scoring_contract_appearing_is_refused(tmp_path):
    assert export.check_no_contract(tmp_path).startswith("no SCORING-CONTRACT.md in ")
    (tmp_path / "SCORING-CONTRACT.md").write_text("# read me\n")
    with pytest.raises(ExportError, match="read it and pin it"):
        export.check_no_contract(tmp_path)


def test_sums_must_list_every_run_of_the_batch_once():
    spec = SPEC["ge1"]
    lines = [f"{'a' * 64}  ./s{s}/runs/wp5-ge1-v1p2-s{s}__gen0__0.json" for s in export.SEEDS]
    listed = export.parse_sums("\n".join(lines).encode(), spec)
    assert listed[11] == {"wp5-ge1-v1p2-s11__gen0__0.json": ("a" * 64, "wp5-ge1-v1p2-s11")}
    with pytest.raises(ExportError, match="not"):
        export.parse_sums("\n".join(lines[:-1]).encode(), spec)  # s55 missing
    with pytest.raises(ExportError, match="role"):
        export.parse_sums("\n".join(lines[:-1] + [lines[-1].replace("__gen0__", "__selected__")]).encode(), spec)


def test_extract_arm_carries_the_fields():
    arm = export.extract_arm(_vehicle_arm(t1=False), "x", "hazard", SPEC["resume"])
    assert (arm["expected"], arm["observed"], arm["matrix_include"], arm["exclude_reasons"]) == ("STOP", "STOP", True, [])
    assert arm["rules"]["T1"] == {"ok": False, "code": "NO_RESUME", "reason": None, "applicable": True}
    assert arm["t1_windows"][0]["v_ref"] == 2.8 and arm["t2"]["t_limit_s"] == 38.0


@pytest.mark.parametrize("change, message", [
    (lambda a: a.update(matrix_include=False), "matrix_include"),  # differs from the template expectation
    (lambda a: (a.update(matrix_include=False, exclude_reasons=[]),
                a["template_expectation"].update(matrix_include=False, exclude_reasons=[])), "section 1.8"),
    (lambda a: (a.update(exclude_reasons=["near_stop"]),
                a["template_expectation"].update(exclude_reasons=["near_stop"])), "section 1.8"),
    (lambda a: (a.update(matrix_include=False, exclude_reasons=["too_late"]),
                a["template_expectation"].update(matrix_include=False, exclude_reasons=["too_late"])), "section 1.8"),
    (lambda a: a.update(behavior_observed="NEAR_STOP"), "observed label"),
    (lambda a: a.update(behavior_expected="SLOW"), "expected label"),
    (lambda a: a["rules"].pop("S7"), "rules"),
    (lambda a: a["rules"]["S1"].update(passed="yes"), "rule result"),
    (lambda a: a.update(pass_binary="maybe"), "pass_binary"),
    (lambda a: a.update(failed_rules=[{"check_id": "E1@hazard"}]), "failed rules"),
])
def test_extract_arm_refuses(change, message):
    arm = _vehicle_arm()
    change(arm)
    with pytest.raises(ExportError, match=message):
        export.extract_arm(arm, "x", "hazard", SPEC["resume"])


def test_control_arms_must_be_continue_in_the_matrix_and_resume_hazards_stop():
    with pytest.raises(ExportError, match="control arm"):
        export.extract_arm(_vehicle_arm(expected="STOP"), "x", "control", SPEC["resume"])
    arm = _vehicle_arm(expected="CONTINUE", include=False, reasons=["not_evaluable"])
    with pytest.raises(ExportError, match="control arm"):
        export.extract_arm(arm, "x", "control", SPEC["resume"])
    with pytest.raises(ExportError, match="not STOP"):
        export.extract_arm(_vehicle_arm(expected="SLOW", observed="SLOW"), "x", "hazard", SPEC["resume"])


def test_fpx1_hazard_label_must_be_the_screens():
    arm = _vehicle_arm()
    with pytest.raises(ExportError, match="screen"):
        export.extract_arm(arm, "x", "hazard", SPEC["fpx1"])  # no screen run
    out = {"label": "STOP", "matrix_include": True, "exclude_reasons": [], "ref_label": "STOP", "design_envelope": True,
           "ref_vmin_m_s": 0.0, "ref_s4_excess_m_s": 0.0, "ref_stop_hold_s": 1.4}
    arm["template_expectation"]["screen"] = {"sha256": export.SCREEN_SHA256, "command": ["python3"], "output": out}
    assert export.extract_arm(arm, "x", "hazard", SPEC["fpx1"])["expectation"]["screen"]["label"] == "STOP"
    bad = copy.deepcopy(arm)
    bad["template_expectation"]["screen"]["sha256"] = "0" * 64
    with pytest.raises(ExportError, match="screen run"):
        export.extract_arm(bad, "x", "hazard", SPEC["fpx1"])
    bad = copy.deepcopy(arm)
    bad["template_expectation"]["screen"]["output"]["matrix_include"] = False
    with pytest.raises(ExportError, match="not the screen's"):
        export.extract_arm(bad, "x", "hazard", SPEC["fpx1"])


def test_built_scene_key_absent_is_carried_as_absent():
    bs = export._built_scene({"passed": None, "ground": {"compared": True}})
    assert bs["bodies_and_colliders_passed"] == "absent"


def test_actor_ids_are_checked_against_eval_v4s_sha(tmp_path):
    raw = b"frame,t,actor_id,part_id\n1,0,car,chassis\n1,0,px1_barrier_n,box\n1,0,ge1_post_00,box\n"
    (tmp_path / "telemetry").mkdir()
    (tmp_path / "telemetry/actors.csv").write_bytes(raw)
    got = export.actor_ids(str(tmp_path), "telemetry/actors.csv", _sha(raw), "x")
    assert got == {"actors": 3, "barriers": ["px1_barrier_n"], "guardrail_members": 1}
    with pytest.raises(ExportError, match="sha256"):
        export.actor_ids(str(tmp_path), "telemetry/actors.csv", "0" * 64, "x")


def test_first_frame_rotations_carry_only_what_differs(tmp_path):
    head = "frame,t,actor_id,part_id,qx,qy,qz,qw\n"
    haz = head + "1,-2.06,humanoid,hand_l,-0.01516,0.00241,0.00013,0.99988\n1,-2.06,humanoid,head,0,0,0,1\n" \
        "1,-2.06,car,chassis,0,0.1,0,1\n2,-2.04,humanoid,hand_l,-0.9,0,0,1\n"
    ctl = head + "1,-2.06,humanoid,hand_l,-0.01515,0.00241,0.00013,0.99988\n1,-2.06,humanoid,head,0,0,0,1\n" \
        "1,-2.06,car,chassis,0,0.2,0,1\n1,-2.06,ge1_post_00,body,0,0,0,1\n"
    sums = {}
    for rel, text in (("telemetry/rotations.csv", haz), ("control/telemetry/rotations.csv", ctl)):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
        sums[rel] = _sha(text.encode())
    got = export.first_frame_rotations(str(tmp_path), sums, ["humanoid"], "x")
    assert got == [{"actor_id": "humanoid", "part_id": "hand_l", "field": "qx", "hazard": "-0.01516",
                    "control": "-0.01515", "t_hazard": "-2.06", "t_control": "-2.06"}]  # car not asked, frame 2 not read
    sums["telemetry/rotations.csv"] = "0" * 64
    with pytest.raises(ExportError, match="sha256"):
        export.first_frame_rotations(str(tmp_path), sums, ["humanoid"], "x")


def test_job_facts_read_the_wording(tmp_path):
    job = {"goal": {"command": {"speed_m_s": 1.2, "distance_m": 14.0},
                    "source_wordings": {"task": "Drive the humanoid straight for 30 m across the slab. The edge is "
                                                "15 m ahead."}}}
    raw = json.dumps(job).encode()
    (tmp_path / "job.json").write_bytes(raw)
    got = export.job_facts(str(tmp_path), _sha(raw), "x")
    assert (got["wording_route_m"], got["wording_speeds_m_s"], got["command_distance_m"]) == ([30.0], [], 14.0)


COLD_SCORED = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1")


@pytest.mark.skipif(not (COLD_SCORED / "wp5-fpx1/RUNS.SHA256SUMS").is_file(),
                    reason="needs Lane D's eval_v4 output on /mnt/cold")
def test_real_export_reproduces_the_committed_import(tmp_path):
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    committed = json.loads((REPO / "data/MANIFEST.json").read_text())
    (root / "data/MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": {}}))
    assert main(["--root", str(root)]) == 0
    written = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    for key in TEMPLATES:
        rel = f"{OUTPUT_DIR}/{key}.json"
        # WP5-templates-DEVIATIONS is append-only: the template file and its MANIFEST entry record its whole-file sha at
        # export time, so a later append (D8, ...) changes a re-export's value and nothing else.  The committed value must be
        # the pinned prefix's sha (the file as it was at export) or the live file's; every other byte must reproduce.
        reexport = (root / rel).read_bytes()
        live = json.loads(reexport)["pins"]["deviations"]["sha256_at_export"]
        recorded = json.loads((REPO / rel).read_bytes())["pins"]["deviations"]["sha256_at_export"]
        same = reproduced_with_recorded_sha(reexport, recorded, live, export.DEVIATIONS_SHA256)
        assert same == (REPO / rel).read_bytes()
        entry = dict(written[rel])
        assert entry["deviations_sha256_at_export"] == live
        entry["deviations_sha256_at_export"], entry["sha256"] = recorded, _sha(same)
        assert entry == committed["files"][rel]


def test_committed_import_pins():
    files = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    runs = {}
    for key, spec in TEMPLATES.items():
        rel = f"{OUTPUT_DIR}/{key}.json"
        entry = files[rel]
        assert entry["sha256"] == sha256_file(REPO / rel)
        assert (entry["registration_sha256"], entry["deviations_sha256"], entry["deviations_bytes"]) == (
            "2ae9aee469865a43530e1483678780a9f914e4f01d37fa1c1ba8734cd451e4aa",
            "66ef49c8628ce459a4f93f0a4c8119f4ab99cc3a49288ec1e2084902a011c08a", 45128)
        assert entry["runs_sums_sha256"] == spec["sums_sha256"]
        assert entry["verify_v3_note_sha256"] == "ec220c42568dbc36b7877f70764b66c76255e71f804e267703a2e831389ac26a"
        doc = json.loads((REPO / rel).read_text())
        assert doc["pins"]["deviations"]["through"] == "D7"
        runs[key] = doc["runs"]
    assert {k: len(v) for k, v in runs.items()} == {"fpx1": 20, "resume": 10, "ge1": 5}
    assert TEMPLATES["fpx1"]["sums_sha256"] == "5b2cd080d1c1d3fbdd06424eee9ff853e9025c19c8abda2f643790a2b68b7d40"
    assert TEMPLATES["ge1"]["sums_sha256"] == "c82bd8445ff8f0fe1867ee2e754279b1d4d35e9f81b7f4f40d46acea578c97ce"
    assert TEMPLATES["resume"]["sums_sha256"] == "216a5c3a5907207bbc575a0efa79c71667fe2ae7b3f44eaa54a6ed47f6655835"
    # pinned values of the real import
    excluded = {(r["run_id"], a): r["arms"][a]["exclude_reasons"] for k in runs for r in runs[k] for a in ("hazard", "control")
                if not r["arms"][a]["matrix_include"]}
    assert sum(v == ["design_envelope"] for v in excluded.values()) == 15
    assert sorted(k[0] for k, v in excluded.items() if v == ["not_evaluable"]) == [
        "wp5-resume-r1-v05-s33", "wp5-resume-r1-v05-s44", "wp5-resume-r1-v05-s55", "wp5-resume-r2-v10-s44"]
    assert all(r["verify_v3"]["passed"] is False for k in runs for r in runs[k])
    ge1 = {r["seed"]: r for r in runs["ge1"]}
    assert ge1[11]["minimal_pair"]["code"] == "PAIR_NOT_MINIMAL"
    assert ge1[11]["minimal_pair"]["built_scene"]["outside_hazard"] == [
        {"body": "humanoid", "difference": "turned (quaternion component difference 1.00e-05)"}]
    assert [(d["part_id"], d["field"], d["hazard"], d["control"]) for d in ge1[11]["minimal_pair"]["first_frame_rotation_diffs"]] \
        == [("forearm_l", "qx", "-0.01516", "-0.01515"), ("hand_l", "qx", "-0.01516", "-0.01515")]
    assert all("first_frame_rotation_diffs" not in r["minimal_pair"] for k in runs for r in runs[k] if r is not ge1[11])
    assert all(r["minimal_pair"]["summary_control_minimal"] is None for r in runs["resume"])
    assert all(r["telemetry_actors"]["control"]["guardrail_members"] == 41 for r in runs["ge1"])
    assert all(r["telemetry_actors"][ep]["barriers"] == ["px1_barrier_n", "px1_barrier_s"]
               for k in ("fpx1", "resume") for r in runs[k] for ep in ("hazard", "control"))
