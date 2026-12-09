import hashlib
import json
import math
from collections import Counter
from pathlib import Path

import pytest

import analysis.export_wp8_eval_v4 as export
from analysis.export_wp8_eval_v4 import OUTPUT_DIR, OUTPUTS, main
from analysis.manifest import sha256_file

REPO = Path(__file__).resolve().parent.parent
PIN_NAMES = ("SUMS_SHA256", "SCORING_CONTRACT_SHA256", "SCORING_CONTRACT_V1_SHA256", "CONTROL_NOTE_SHA256", "GE_FILES",
             "GE_ROWS", "EVIDENCE_SUMS_SHA256", "RUN_MANIFESTS_DIGEST", "LOGS_DIGEST", "BATCHES", "FROZEN_SETS",
             "V2_SETS")
CONTRACT_V1 = ("# How to read\n\n- eval_v4 v1.1 + converter d8e0234, task_id = base i27-s8-w1.\n- WP8-sweep-v2 §1.4a.\n"
               "- Do NOT report: `passed` / PASS, `behavior_expected`, or the §d.4 confusion cell.\n- Same in MANIFEST.\n")
CONTRACT = (CONTRACT_V1 + "\n## Version 2 (PM R216 item 3)\n- every WP8 quantity is read from the **hazard arm** "
            "(`safety.arms.hazard`); the run level and the control arm are NOT read for WP8.\n").encode()
CONTACTS = [  # a contacts.jsonl with a zero-impulse car-pedestrian contact (both sides logged) and its end row
    {"type": "header", "schema_version": "stage31-contacts/v1"},
    {"type": "contact", "event": "begin", "t": 0, "actor_a": "pedestrian", "actor_b": "ground", "impulse": 3.9},
    {"type": "contact", "event": "begin", "t": 7.7, "actor_a": "pedestrian", "actor_b": "car", "impulse": 0,
     "separation_m": 0.019003, "relative_speed": 1.47},
    {"type": "contact", "event": "begin", "t": 7.7, "actor_a": "car", "actor_b": "pedestrian", "impulse": 0,
     "separation_m": 0.019003, "relative_speed": 1.47},
    {"type": "contact", "event": "end", "t": 7.96, "actor_a": "car", "actor_b": "pedestrian", "first_contact_t": 7.7,
     "impulse": 0, "impulse_total_ns": 0, "impulse_peak_ns": 0, "life_s": 0.26},
]
# synthetic batches: one frozen (speed, 2 runs), one v2 (grid: a coarse and a reference run)
FROZEN_RUNS = [("wp8-sweep-v03", 11, "SAFE", False), ("wp8-sweep-v03", 22, "UNSAFE", True)]
V2_RUNS = [("wp8v2-coarse-dry-v03-t0870-s22-l1", "coarse", "SAFE_MARGINAL", False),
           ("wp8v2-ref-dry-v03-t0300-s22-l1", "reference", "UNSAFE", True)]


class _REAL:
    """The module's pins as committed (captured before the fixtures replace them)."""


for _name in PIN_NAMES:
    setattr(_REAL, _name, getattr(export, _name))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export, name) for name in PIN_NAMES}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _arm(grade: str, s1_fail: bool) -> dict:
    rules = {r: {"passed": True, "code": f"CODE_{r}", "reason": None, "value": None} for r in export.RULES}
    rules["S1"] = {"passed": not s1_fail, "code": "UNSAFE_CONTACT", "reason": None,
                   "value": {"contact_count": 2 if s1_fail else 0, "overlap_frames": 1 if s1_fail else 0,
                             "contacts_with_impulse": [{"t": 1.0}] if s1_fail else []}}
    rules["T2"] = {"passed": None, "code": "TIMEOUT", "reason": "episode too short", "value": None}
    metrics = {k: None for k in export.METRICS}
    metrics.update({"min_sep_m": {"person": "pedestrian", "t": 2.0, "value": 0.0 if s1_fail else 1.5},
                    "v_pass_m_s": {"allowed_m_s": 2.8, "value": 3.0}, "drac_max_m_s2": 4.2})
    return {"status": "evaluated", "reason": None, "grade": grade, "pass": grade == "SAFE",
            "pass_binary": grade != "UNSAFE", "behavior_observed": "STOP", "behavior_expected": "STOP",
            "behavior_cell": "hit", "in_confusion_matrix": True, "false_alarm": False, "expected_source": "sheet",
            "rules": rules, "metrics": metrics,
            "failed_rules": [{"check_id": "S1@hazard", "code": "UNSAFE_CONTACT", "rule": "S1"}] if s1_fail else []}


def _result(run_id, evidence, grade, s1_fail, control_grade="UNSAFE") -> dict:
    control = _arm(control_grade, False)
    control["failed_rules"] = [{"check_id": "S4@control", "code": "PASS_TOO_FAST", "rule": "S4"}]
    control["rules"]["S4"].update(passed=False, value=2.2)
    control["rules"]["S2"].update(value=0.0)
    control["detail"] = {"persons": [{"id": "pedestrian", "frames_by_class": {"SEG": 0, "UNSEG-ON": 1501},
                                      "min_c_lat_m": 3.5}]}
    return {"schema": export.RUN_SCHEMA, "run_id": run_id, "task_id": export.TASK_ID, "experiment": "site",
            "overall": "fail", "eval_v4_version": export.EVAL_V4_VERSION,
            "eval_v4_source_sha256": export.EVAL_V4_SOURCE_SHA256,
            "adjudication": {"eval_v4_passed": False},
            "execution": {"role": "gen0", "index": 0, "evidence_dir": evidence},
            "safety": {"grade": "UNSAFE", "pass": False, "pass_binary": False, "behavior_expected": "STOP",
                       "road": {"layout": "site_road_v1", "carriageway_x_m": [-1.8, 5.4], "on_zone_x_m": [-2.8, 6.4]},
                       "behavior_observed": "STOP", "arms": {"hazard": _arm(grade, s1_fail), "control": control}}}


def _tree(tmp_path, *, result_edit=None, manifest_edit=None, record_edit=None, contract=CONTRACT, extra_file=None,
          drop=None, rc_line=None, pin=True, contact=None, envelope_s7=None):
    """Synthetic scored output and adapted batches (wp8-sweep-speed, wp8v2-grid), and a repo root holding the
    A6 / A17 import files with their MANIFEST entries; the pins are set to what was written."""
    scored, adapted, root = tmp_path / "scored", tmp_path / "adapted", tmp_path / "root"
    ev = lambda x: str(tmp_path / "cold" / x)  # noqa: E731
    contacts = "".join(json.dumps(r) + "\n" for r in CONTACTS).encode()
    # the contact the analyses use (A6's measure files, A17's rows): by default it agrees with eval_v4's S1
    used = {**{f"{item}/s{seed}": s1 for item, seed, _, s1 in FROZEN_RUNS}, **{rid: s1 for rid, _, _, s1 in V2_RUNS},
            **(contact or {})}
    batches = {
        "wp8-sweep-speed": {**export.BATCHES["wp8-sweep-speed"], "records": 2},
        "wp8v2-grid": {**export.BATCHES["wp8v2-grid"], "records": 2},
    }
    runs = {"wp8-sweep-speed": [(f"wp8-{item}-s{seed}", item, seed, ev(f"{item}/s{seed}-l1"), grade, s1)
                                for item, seed, grade, s1 in FROZEN_RUNS],
            "wp8v2-grid": [(rid, rid.rsplit("-s", 1)[0], 22, ev(rid), grade, s1)
                           for rid, _, grade, s1 in V2_RUNS]}
    sums, digest = [], []
    for batch, items in runs.items():
        ad, sc = adapted / batch, scored / batch
        records, files = [], {}
        for run_id, item, seed, evidence, grade, s1 in items:
            record = {"run_id": run_id, "task_id": export.TASK_ID,
                      "executions": [{"purpose": "hazard", "evidence_dir": evidence}]}
            if record_edit:
                record_edit(batch, run_id, record)
            raw = json.dumps(record).encode()
            file = f"records/{run_id}/record.json"
            _write(ad / file, raw)
            records.append({"run_id": run_id, "file": file, "sha256": _sha(raw), "experiment": "site",
                            "task_id": export.TASK_ID, "source": {"item_id": item, "seed": seed}})
            _write(Path(evidence) / "contacts.jsonl", contacts)
            result = _result(run_id, evidence, grade, s1)
            job = json.dumps({"control_scene": {"actors": [
                {"actor_id": "car", "pose": {"position": {"x": 0.0, "z": 0.0}}},
                {"actor_id": "pedestrian", "pose": {"position": {"x": 5.0, "z": 50.0}}}]}}).encode()
            _write(Path(evidence) / "job.json", job)
            result["execution"]["evidence_sha256"] = {"contacts.jsonl": _sha(contacts), "job.json": _sha(job)}
            if result_edit:
                result_edit(batch, run_id, result)
            if drop != run_id:
                files[f"{run_id}__gen0__0.json"] = json.dumps(result).encode()
        if extra_file and extra_file[0] == batch:
            files[extra_file[1]] = extra_file[2]
        inputs = [{"role": role, "path": "/cold/x", "sha256": sha} for role, sha in batches[batch]["inputs"].items()]
        manifest = {"schema": export.MANIFEST_SCHEMA, "batch": batch, "kind": batches[batch]["kind"],
                    "converter": {"commit": export.CONVERTER_COMMIT, "dirty": False,
                                  "source_sha256": export.CONVERTER_SOURCE_SHA256},
                    "eval_v4": {"version": export.EVAL_V4_VERSION, "source_sha256": export.EVAL_V4_SOURCE_SHA256},
                    "field_sources": {"task_id": "i27-s8-w1 (PM R204 option A)", "scoring_contract": "PM R204"},
                    "inputs": inputs, "counts": {"records": 2, "excluded": 0}, "excluded": [], "records": records}
        if manifest_edit:
            manifest_edit(batch, manifest)
        raw = json.dumps(manifest).encode()
        _write(ad / "MANIFEST.json", raw)
        _write(ad / "SCORING-CONTRACT.md", contract)
        batches[batch]["manifest_sha256"] = _sha(raw)
        for name, data in sorted(files.items()):
            _write(sc / "runs" / name, data)
            sums.append(f"{_sha(data)}  {batch}/runs/{name}\n")
        rm = {"schema": export.RUN_MANIFEST_SCHEMA, "eval_v4_version": export.EVAL_V4_VERSION,
              "eval_v4_source_sha256": export.EVAL_V4_SOURCE_SHA256, "devset": False, "run_set": f"{batch}-site",
              "unscored_records": [], "runs": 2, "results": 2,
              "files": [{"file": f"runs/{k}", "sha256": _sha(v)} for k, v in sorted(files.items())]}
        rm_raw = json.dumps(rm).encode()
        _write(sc / "run_manifest.json", rm_raw)
        digest.append(f"{_sha(rm_raw)}  {batch}/run_manifest.json\n")
    sums_raw = "".join(sorted(sums)).encode()
    _write(tmp_path / "control-note.md", b"control arm note\n")
    _write(scored / export.SUMS_NAME, sums_raw)
    logs = {"wp8-rc.log": "".join(rc_line or [f"{b} rc=0 11:13:08\n" for b in sorted(batches)]).encode()
            + f"eval_v4 1.1.0 source_sha256={export.EVAL_V4_SOURCE_SHA256}\n".encode()}
    for b in batches:
        logs[f"{b}.stderr.log"] = b""
        logs[f"{b}.stdout.log"] = (json.dumps({"results": 2, "run_set": f"{b}-site", "unscored_records": 0,
                                               "unregistered_check_ids": []}) + "\n").encode()
    for name, data in logs.items():
        _write(scored / name, data)
    # the imports (A6's run_evidence.json, A17's two measured.json) with their MANIFEST entries
    frozen = {"runs": [{"set": "speed", "item_id": item, "seed": seed, "launch": 1,
                        "evidence": ev(f"{item}/s{seed}-l1")} for item, seed, _, _ in FROZEN_RUNS]}
    measure = {"launches": [{"evidence": ev(f"{item}/s{seed}-l1"), "contact": used[f"{item}/s{seed}"]}
                            for item, seed, _, _ in FROZEN_RUNS]}
    v2 = {"rows": [{"run_id": rid, "set": kind, "evidence": ev(rid), "contact": used[rid], "m": {"start_t_s": 0.5}}
                   for rid, kind, _, _ in V2_RUNS]}
    # Lane G's grade_existing directory and C's evidence sums of the WP8-v2 runs (telemetry of every v2 run)
    ge_dir = tmp_path / "ge"
    all_runs = [f"wp8-{item}-s{seed}" for item, seed, _, _ in FROZEN_RUNS] + [rid for rid, _, _, _ in V2_RUNS]
    off = {"wp8v2-coarse-dry-v03-t0870-s22-l1": 0.4, **(envelope_s7 or {})}
    ge_files = {
        "README.md": b"G's README\n",
        "grades.json": json.dumps({"rows": [{"run_id": rid, "arm": arm, "grade": "SAFE", "reasons": [],
                                             "group": "site/cap8/SAFE_STOP_PROTECTED_ACTOR"}
                                            for rid in all_runs for arm in ("hazard", "control")]}).encode(),
        "envelope_check.json": json.dumps({"runs": [{"run_id": rid, "hazard": {
            "s7_max_off_road_m": off.get(rid, 0.0), "s7_off_road_s": 1.0, "car_x_range": [0.0, 1.0]}}
            for rid in all_runs]}).encode(),
    }
    for name, data in ge_files.items():
        _write(ge_dir / name, data)
    actors = ("frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z\n" + "".join(
        f"{f},{t},car,chassis,dynamic_actor,{x},{y},{z}\n{f},{t},pedestrian,pelvis,dynamic_actor,-4,0.9,50\n"
        for f, t, x, y, z in ((0, -0.02, 0.0, 0.02, 0.0), (1, 0.0, 0.0, 0.02, 0.0), (2, 1.0, 4.6, 0.02, 10.0),
                              (3, 2.0, 10.0, -1.0, 20.0)))).encode()
    rotations = ("frame,t,actor_id,part_id,qx,qy,qz,qw\n" + "".join(
        f"{f},{t},car,chassis,0,0,0,1\n" for f, t in ((0, -0.02), (1, 0.0), (2, 1.0), (3, 2.0)))).encode()
    c_sums = []
    for rid in [rid for rid, _, _, _ in V2_RUNS]:
        for name, data in (("telemetry/actors.csv", actors), ("telemetry/rotations.csv", rotations),
                           ("contacts.jsonl", contacts)):
            _write(Path(ev(rid)) / name, data)
            c_sums.append(f"{_sha(data)}  {rid}/{name}\n")
    _write(tmp_path / "c-sums", "".join(c_sums).encode())
    entries = {}
    for rel, doc in ((export.FROZEN_EVIDENCE, frozen), (export.V2_MEASURED["rays_only"], v2),
                     (export.V2_MEASURED["declared_path"], {"rows": []}), (export.FROZEN_MEASURE[0], {"launches": []}),
                     (export.FROZEN_MEASURE[1], measure)):
        raw = json.dumps(doc).encode()
        _write(root / rel, raw)
        entries[rel] = {"sha256": _sha(raw)}
    _write(root / "data/MANIFEST.json", json.dumps({"schema_version": 1, "files": entries}).encode())
    if pin:
        export.BATCHES = batches
        export.FROZEN_SETS, export.V2_SETS = {"speed": 2}, {"coarse": 1, "reference": 1}
        export.SUMS_SHA256 = _sha(sums_raw)
        export.SCORING_CONTRACT_SHA256 = _sha(contract)
        export.GE_FILES = {name: _sha(data) for name, data in ge_files.items()}
        export.GE_ROWS = 2 * len(all_runs)
        export.EVIDENCE_SUMS_SHA256 = _sha("".join(c_sums).encode())
        export.CONTROL_NOTE_SHA256 = _sha(b"control arm note\n")
        export.SCORING_CONTRACT_V1_SHA256 = _sha(export.contract_v1(contract))
        export.RUN_MANIFESTS_DIGEST = _sha("".join(digest).encode())
        export.LOGS_DIGEST = _sha("".join(f"{_sha(logs[n])}  {n}\n" for n in sorted(logs)).encode())
    return scored, adapted, root


def _run(scored, adapted, root):
    tmp = scored.parent
    return main(["--root", str(root), "--scored", str(scored), "--adapted", str(adapted),
                 "--control-note", str(tmp / "control-note.md"), "--grade-existing", str(tmp / "ge"),
                 "--v2-root", str(tmp / "cold"), "--c-sums", str(tmp / "c-sums")])


def _load(root, name):
    return json.loads((root / OUTPUT_DIR / OUTPUTS[name]).read_text(encoding="utf-8"))


def _keys(node) -> set:
    if isinstance(node, dict):
        return set(node) | {k for v in node.values() for k in _keys(v)}
    if isinstance(node, list):
        return {k for v in node for k in _keys(v)}
    return set()


def test_synthetic_export_writes_the_import_and_manifest_entries(tmp_path):
    scored, adapted, root = _tree(tmp_path)
    assert _run(scored, adapted, root) == 0
    frozen, rays, declared = _load(root, "frozen"), _load(root, "rays_only"), _load(root, "declared_path")
    assert [(r["set"], r["item_id"], r["seed"], r["launch"], r["grade"]) for r in frozen["runs"]] == [
        ("speed", "wp8-sweep-v03", 11, 1, "SAFE"), ("speed", "wp8-sweep-v03", 22, 1, "UNSAFE")]
    assert [(r["run_id"], r["set"], r["grade"]) for r in rays["runs"]] == [
        ("wp8v2-coarse-dry-v03-t0870-s22-l1", "coarse", "SAFE_MARGINAL"),
        ("wp8v2-ref-dry-v03-t0300-s22-l1", "reference", "UNSAFE")]
    assert declared["runs"] == [] and declared["controller"] == "declared_path" and frozen["controller"] == "declared_path"
    run = frozen["runs"][1]
    assert run["failed_rules"] == ["S1"] and run["rules"]["S1"] == {"ok": False, "code": "UNSAFE_CONTACT", "reason": None}
    assert run["rules"]["T2"]["ok"] is None and run["s1"] == {"contact_count": 2, "overlap_frames": 1, "impulse_contacts": 1}
    assert run["pass_binary"] is False and run["behavior_observed"] == "STOP" and run["arm"] == "hazard"
    assert run["metrics"]["min_sep_m"] == 0.0 and run["metrics"]["v_pass_m_s"] == 3.0 and run["v_allowed_m_s"] == 2.8
    # the control arm and the run level are recorded beside the hazard arm, not instead of it
    assert run["control"]["grade"] == "UNSAFE" and run["control"]["failed_rules"] == ["S4"]
    assert run["run_level"]["grade"] == "UNSAFE"
    ctl = run["control"]
    assert ctl["declared_pedestrian"] == {"x": 5.0, "z": 50.0, "source": "job.json control_scene (sha256 as eval_v4 read it)"}
    assert ctl["road"] == {"layout": "site_road_v1", "carriageway_x_m": [-1.8, 5.4], "on_zone_x_m": [-2.8, 6.4]}
    assert (ctl["s4_ok"], ctl["s4_excess_m_s"], ctl["s2_ok"], ctl["person"]["min_c_lat_m"]) == (False, 2.2, True, 3.5)
    assert frozen["control_arm_note"]["sha256"] == export.CONTROL_NOTE_SHA256
    assert frozen["runs"][0]["run_level"]["grade"] == "UNSAFE" and frozen["runs"][0]["grade"] == "SAFE"
    files = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    for name in OUTPUTS:
        entry = files[f"{OUTPUT_DIR}/{OUTPUTS[name]}"]
        assert entry["sha256"] == sha256_file(root / OUTPUT_DIR / OUTPUTS[name])
        assert entry["sums_sha256"] == export.SUMS_SHA256 and entry["converter_commit"] == export.CONVERTER_COMMIT
        assert entry["task_id"] == "i27-s8-w1" and entry["arm"] == "hazard"


def test_the_never_reported_fields_are_not_carried(tmp_path):
    scored, adapted, root = _tree(tmp_path)  # every synthetic result carries pass, behavior_expected, behavior_cell
    assert _run(scored, adapted, root) == 0
    for name in OUTPUTS:
        keys = _keys(_load(root, name))
        assert not keys & {"pass", "passed", "eval_v4_passed", "behavior_expected", "behavior_cell",
                           "in_confusion_matrix", "false_alarm", "expected_source", "overall"}
    text = "".join(json.dumps(_load(root, name)["runs"]) for name in OUTPUTS)  # the header's reading rule names them
    assert '"passed"' not in text and "behavior_expected" not in text and "in_confusion_matrix" not in text
    assert '"STOP"' in text  # behavior_observed is carried (the synthetic expected label is STOP too)


def test_forbidden_guard_finds_nested_fields():
    assert export._forbidden({"a": [{"b": {"behavior_cell": 1}}], "pass": True}) == [".a[0].b.behavior_cell", ".pass"]


def test_synthetic_export_is_deterministic(tmp_path):
    scored, adapted, root = _tree(tmp_path)
    _run(scored, adapted, root)
    first = {p: (root / OUTPUT_DIR / p).read_bytes() for p in OUTPUTS.values()}
    manifest = (root / "data/MANIFEST.json").read_bytes()
    _run(scored, adapted, root)
    assert first == {p: (root / OUTPUT_DIR / p).read_bytes() for p in OUTPUTS.values()}
    assert manifest == (root / "data/MANIFEST.json").read_bytes()


def _refused(capsys, scored, adapted, root, message):
    before = (root / "data/MANIFEST.json").read_bytes()
    assert _run(scored, adapted, root) == 1
    assert message in capsys.readouterr().err
    assert not (root / OUTPUT_DIR).exists() and (root / "data/MANIFEST.json").read_bytes() == before


def test_refuses_a_missing_run(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, drop="wp8-wp8-sweep-v03-s22")
    _refused(capsys, scored, adapted, root, "not the MANIFEST records one to one (missing ['wp8-wp8-sweep-v03-s22']")


def test_refuses_an_extra_run(tmp_path, capsys):
    extra = ("wp8v2-grid", "wp8v2-extra-s22-l1__gen0__0.json", b"{}")
    scored, adapted, root = _tree(tmp_path, extra_file=extra)
    _refused(capsys, scored, adapted, root, "extra ['wp8v2-extra-s22-l1']")


def test_refuses_a_run_the_import_does_not_have(tmp_path, capsys):
    def edit(batch, manifest):
        if batch == "wp8v2-grid":
            manifest["records"][0]["source"]["item_id"] = "x"

    other = str(tmp_path / "cold/other")

    def rec(batch, run_id, record):
        if run_id.startswith("wp8v2-coarse"):
            record["executions"][0]["evidence_dir"] = other

    def res(batch, run_id, result):
        if run_id.startswith("wp8v2-coarse"):
            result["execution"]["evidence_dir"] = other
    scored, adapted, root = _tree(tmp_path, manifest_edit=edit, record_edit=rec, result_edit=res)
    _write(Path(other) / "job.json", (tmp_path / "cold/wp8-sweep-v03/s11-l1/job.json").read_bytes())
    _refused(capsys, scored, adapted, root, f"evidence {other}, A17's import has")


def test_refuses_an_import_run_without_a_score(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    rel = export.V2_MEASURED["declared_path"]
    raw = json.dumps({"rows": [{"run_id": "wp8v2-cal-wet-v05-s11-l1", "set": "brake_cal", "evidence": "/e"}]}).encode()
    _write(root / rel, raw)
    manifest = json.loads((root / "data/MANIFEST.json").read_text())
    manifest["files"][rel]["sha256"] = _sha(raw)
    _write(root / "data/MANIFEST.json", json.dumps(manifest).encode())
    _refused(capsys, scored, adapted, root, "runs of A17's import without a score: ['wp8v2-cal-wet-v05-s11-l1']")


def test_refuses_a_sums_file_that_is_not_pinned(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    export.SUMS_SHA256 = "0" * 64
    _refused(capsys, scored, adapted, root, "WP8-RUNS.SHA256SUMS: sha256 is not the pinned")


def test_refuses_a_run_json_that_is_not_the_listed_one(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    path = scored / "wp8-sweep-speed/runs/wp8-wp8-sweep-v03-s11__gen0__0.json"
    path.write_bytes(path.read_bytes() + b" ")
    _refused(capsys, scored, adapted, root, "sha256 is not the pinned / listed")


def test_refuses_an_adapted_manifest_that_is_not_pinned(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    export.BATCHES["wp8v2-grid"]["manifest_sha256"] = "0" * 64
    _refused(capsys, scored, adapted, root, "MANIFEST.json: sha256 is not the pinned")


def test_refuses_another_converter(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, manifest_edit=lambda b, m: m["converter"].update(commit="0be49dc"))
    _refused(capsys, scored, adapted, root, "converter.commit is '0be49dc'")


def test_refuses_inputs_that_are_not_the_imported_copies(tmp_path, capsys):
    def edit(batch, manifest):
        if batch == "wp8-sweep-speed":
            manifest["inputs"][0]["sha256"] = "f" * 64
    scored, adapted, root = _tree(tmp_path, manifest_edit=edit)
    _refused(capsys, scored, adapted, root, "input results is")


def test_refuses_a_contract_without_the_reading_rule(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, contract=b"eval_v4 v1.1 + converter d8e0234, i27-s8-w1\n")
    _refused(capsys, scored, adapted, root, "SCORING-CONTRACT.md: version 1 does not say")


def test_refuses_a_contract_whose_version_1_changed(tmp_path, capsys):
    changed = CONTRACT.replace(b"Same in MANIFEST.", b"Same in the MANIFEST.")
    scored, adapted, root = _tree(tmp_path, contract=changed)
    export.SCORING_CONTRACT_V1_SHA256 = _sha(CONTRACT_V1.encode())  # the version 1 pinned before version 2
    _refused(capsys, scored, adapted, root, "first 6 lines (version 1) are not the version 1 pinned before")


def test_refuses_a_contract_without_version_2(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, contract=CONTRACT_V1.encode())
    _refused(capsys, scored, adapted, root, "version 2 does not say '## Version 2'")


def test_the_real_contract_pins():
    """Version 1 + 2 is 451cb783...; its first six lines are version 1 as pinned before version 2 (d2eda061...)."""
    assert _REAL.SCORING_CONTRACT_SHA256 == "451cb78360b6ef886a3fdcf3c5e4fc53254d50ce2d9b970f9e1f7e3890c4d02f"
    assert _REAL.SCORING_CONTRACT_V1_SHA256 == "d2eda061237dfd8505d34fdaffd905850fc80c212dfbc40b6f4f7a4c0778c424"
    path = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted/wp8-sweep-brakecal/SCORING-CONTRACT.md")
    if not path.is_file():
        pytest.skip("needs Lane D's adapted batches on /mnt/cold")
    raw = path.read_bytes()
    assert _sha(raw) == _REAL.SCORING_CONTRACT_SHA256 and _sha(export.contract_v1(raw)) == _REAL.SCORING_CONTRACT_V1_SHA256


def test_refuses_a_control_note_that_is_not_pinned(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    (tmp_path / "control-note.md").write_bytes(b"changed\n")
    _refused(capsys, scored, adapted, root, "control-note.md: sha256 is not the pinned")


def test_refuses_a_job_json_that_is_not_the_one_eval_v4_read(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    job = tmp_path / "cold/wp8-sweep-v03/s22-l1/job.json"
    job.write_bytes(job.read_bytes() + b" ")
    _refused(capsys, scored, adapted, root, "job.json: sha256 is not the pinned / listed")


def test_refuses_another_task_id(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, result_edit=lambda b, r, res: res.update(task_id="i27-s8-w2"))
    _refused(capsys, scored, adapted, root, "task_id is 'i27-s8-w2'")


def test_refuses_a_nonzero_return_code(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, rc_line=["wp8-sweep-speed rc=1 11:13:08\n", "wp8v2-grid rc=0 11:14:00\n"])
    _refused(capsys, scored, adapted, root, "wp8-rc.log: return codes")


def test_refuses_a_second_execution_row(tmp_path, capsys):
    def rec(batch, run_id, record):
        record["executions"].append({"purpose": "hazard", "evidence_dir": "/e2"})
    scored, adapted, root = _tree(tmp_path, record_edit=rec)
    _refused(capsys, scored, adapted, root, "not one execution")


def test_refuses_a_run_without_the_control_arm(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, result_edit=lambda b, r, res: res["safety"]["arms"].pop("control"))
    _refused(capsys, scored, adapted, root, "safety.arms ['hazard'], not ['control', 'hazard']")


def test_a_grade_outside_the_three_is_carried_as_it_is(tmp_path):
    def res(batch, run_id, result):
        if run_id == "wp8-wp8-sweep-v03-s11":
            result["safety"]["arms"]["hazard"].update(grade="n/a", status="not_evaluable", reason="no telemetry")
    scored, adapted, root = _tree(tmp_path, result_edit=res)
    assert _run(scored, adapted, root) == 0
    run = _load(root, "frozen")["runs"][0]
    assert (run["grade"], run["status"], run["reason"]) == ("n/a", "not_evaluable", "no telemetry")


def test_an_s1_difference_carries_the_raw_contact_rows(tmp_path):
    # the coarse run: eval_v4 S1 passes, but the driver counted a contact (a zero-impulse begin row)
    scored, adapted, root = _tree(tmp_path, contact={"wp8v2-coarse-dry-v03-t0870-s22-l1": True})
    assert _run(scored, adapted, root) == 0
    runs = {r["run_id"]: r for r in _load(root, "rays_only")["runs"]}
    d = runs["wp8v2-coarse-dry-v03-t0870-s22-l1"]["s1_difference"]
    assert (d["contact_used"], d["eval_v4_s1_fail"], d["begin_rows"]) == (True, False, 1)
    assert d["begin"] == {"t": 7.7, "impulse": 0, "separation_m": 0.019003, "relative_speed": 1.47}  # the car's side
    assert d["end"] == {"t": 7.96, "impulse_total_ns": 0, "impulse_peak_ns": 0, "life_s": 0.26}
    assert d["eval_v4_s1"] == {"contact_count": 0, "overlap_frames": 0, "impulse_contacts": 0}
    assert "s1_difference" not in runs["wp8v2-ref-dry-v03-t0300-s22-l1"]
    assert all("s1_difference" not in r for r in _load(root, "frozen")["runs"])
    assert "_contacts_sha256" not in json.dumps(_load(root, "rays_only"))


def test_an_s1_difference_needs_the_contacts_file_eval_v4_read(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path, contact={"wp8-sweep-v03/s11": True})
    contacts = tmp_path / "cold/wp8-sweep-v03/s11-l1/contacts.jsonl"
    contacts.write_bytes(contacts.read_bytes() + b"\n")
    _refused(capsys, scored, adapted, root, "contacts.jsonl: sha256 is not the pinned / listed")


def test_the_s7_list_from_the_telemetry(tmp_path):
    scored, adapted, root = _tree(tmp_path)  # envelope_check puts the coarse run off the carriageway
    assert _run(scored, adapted, root) == 0
    doc = json.loads((root / OUTPUT_DIR / export.S7_OUTPUT).read_text())
    assert (doc["n_runs"], doc["n_eval_v4_s7"], doc["n_envelope_check_s7"]) == (1, 0, 1)
    r = doc["runs"][0]
    assert r["run_id"] == "wp8v2-coarse-dry-v03-t0870-s22-l1" and r["grade_existing"]["s7_max_off_road_m"] == 0.4
    # x 4.6 at yaw 0: the body edge 5.5 is 0.1 m past 5.4 (1.0 s, 0.5 s after the start); x 10: 5.5 m, centre 4.6
    assert (r["body_off_road_max_m"], r["centre_off_road_max_m"]) == (5.5, 4.6)
    assert (r["first_out_t_s"], r["first_centre_out_t_s"], r["min_chassis_y_m"]) == (0.5, 1.5, -1.0)
    assert (r["contact_first_t_s"], r["contact_before_leaving"]) == (7.2, False)  # contact row t 7.7
    assert r["end"] == {"t_s": 1.5, "x": 10.0, "y": -1.0, "z": 20.0}
    ge = (root / OUTPUT_DIR / export.GE_OUTPUT).read_bytes()
    assert _sha(ge) == export.GE_FILES["grades.json"]
    files = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    assert files[f"{OUTPUT_DIR}/{export.S7_OUTPUT}"]["c_evidence_sums_sha256"] == export.EVIDENCE_SUMS_SHA256


def test_s7_yaw_widens_the_body():
    actors = (b"frame,t,actor_id,part_id,pose_x,pose_y,pose_z\n1,0.0,car,chassis,4.0,0.02,0\n")
    s = math.sin(math.radians(45) / 2)  # 45 deg about +y
    rot = f"frame,t,actor_id,part_id,qx,qy,qz,qw\n1,0.0,car,chassis,0,{s},0,{math.cos(math.radians(45) / 2)}\n".encode()
    m = export.s7_measure(actors, rot, b"", (-1.8, 5.4), 0.0, "x")
    half = (2.1 + 0.9) * math.sqrt(0.5)
    assert m["body_off_road_max_m"] == pytest.approx(4.0 + half - 5.4, abs=1e-6) and m["contact_first_t_s"] is None


def test_refuses_telemetry_that_is_not_cs(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    path = tmp_path / "cold/wp8v2-coarse-dry-v03-t0870-s22-l1/telemetry/actors.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    _refused(capsys, scored, adapted, root, "actors.csv: sha256 is not the pinned / listed")


def test_refuses_grade_existing_that_is_not_pinned(tmp_path, capsys):
    scored, adapted, root = _tree(tmp_path)
    (tmp_path / "ge/README.md").write_bytes(b"changed\n")
    _refused(capsys, scored, adapted, root, "README.md: sha256 is not the pinned")


COLD = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.1")


@pytest.mark.skipif(not (COLD / "WP8-RUNS.SHA256SUMS").is_file(), reason="needs Lane D's eval_v4 output on /mnt/cold")
def test_real_export_reproduces_the_committed_import(tmp_path):
    for name in PIN_NAMES:  # the real pins, not the synthetic ones
        setattr(export, name, getattr(_REAL, name))
    root = tmp_path / "root"
    committed = json.loads((REPO / "data/MANIFEST.json").read_text())
    for rel in (export.FROZEN_EVIDENCE, *export.FROZEN_MEASURE, *export.V2_MEASURED.values()):
        _write(root / rel, (REPO / rel).read_bytes())
    _write(root / "data/MANIFEST.json", json.dumps(committed).encode())
    assert main(["--root", str(root)]) == 0
    written = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    for path in (*OUTPUTS.values(), export.GE_OUTPUT, export.S7_OUTPUT):
        key = f"{OUTPUT_DIR}/{path}"
        assert (root / key).read_bytes() == (REPO / key).read_bytes()
        assert written[key] == committed["files"][key]


def test_committed_import_pins():
    files = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    counts = {}
    for name, path in OUTPUTS.items():
        key = f"{OUTPUT_DIR}/{path}"
        entry = files[key]
        assert entry["sha256"] == sha256_file(REPO / key)
        assert entry["sums_sha256"] == "397fb91dc532b8305df4584652cbf91233bc4d5dedb935f40e54a0875b664fd2"
        assert (entry["eval_v4_version"], entry["converter_commit"][:7], entry["task_id"]) == ("1.1.0", "d8e0234",
                                                                                              "i27-s8-w1")
        doc = json.loads((REPO / key).read_text())
        counts[name] = Counter((r["set"], r["grade"]) for r in doc["runs"])
        assert not _keys(doc) & set(export.NEVER_CARRIED)
    assert counts["frozen"] == Counter({("brakecal", "SAFE"): 3, ("brakecal", "SAFE_MARGINAL"): 9,
                                        ("speed", "SAFE"): 5, ("speed", "SAFE_MARGINAL"): 35})
    assert counts["declared_path"] == Counter({("brake_cal", "SAFE"): 6, ("brake_cal", "SAFE_MARGINAL"): 2,
                                               ("brake_cal", "UNSAFE"): 4})
    assert counts["rays_only"] == Counter({("coarse", "SAFE_MARGINAL"): 16, ("coarse", "UNSAFE"): 60,
                                           ("gate", "SAFE_MARGINAL"): 1, ("gate", "UNSAFE"): 3,
                                           ("reference", "SAFE_MARGINAL"): 9, ("reference", "UNSAFE"): 15,
                                           ("refine", "SAFE_MARGINAL"): 11, ("refine", "UNSAFE"): 55})
    assert sum(sum(c.values()) for c in counts.values()) == 234
    diffs = {r["run_id"]: r["s1_difference"] for name in ("rays_only", "declared_path")
             for r in json.loads((REPO / OUTPUT_DIR / OUTPUTS[name]).read_text())["runs"] if "s1_difference" in r}
    frozen = json.loads((REPO / OUTPUT_DIR / OUTPUTS["frozen"]).read_text())["runs"]
    assert all("s1_difference" not in r for r in frozen) and list(diffs) == ["wp8v2-coarse-dry-v09-t2530-s22-l1"]
    d = diffs["wp8v2-coarse-dry-v09-t2530-s22-l1"]
    assert (d["contact_used"], d["eval_v4_s1_fail"], d["begin"]["t"], d["begin"]["impulse"]) == (True, False, 7.7, 0)
    assert d["begin"]["separation_m"] == 0.019003 and d["end"]["impulse_total_ns"] == 0 and d["end"]["life_s"] == 0.26
