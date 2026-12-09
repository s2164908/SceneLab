"""analysis/export_wp8v2.py on a miniature cold store (synthetic records from tests/test_wp8v2.py), and the real
import's pinned values when /mnt/cold is mounted."""

import hashlib
import json
from pathlib import Path

import pytest

import analysis.export_wp8v2 as export
from analysis import wp8v2 as w
from analysis.manifest import verify_manifest
from tests.append_only import reproduced_with_recorded_sha
from tests.test_wp8v2 import (
    CFG,
    FROZEN_DRY,
    PARAMS,
    dry5_runs,
    export_docs,
    wet5_runs,
    wet_mud_cal,
)

REPO = Path(__file__).resolve().parent.parent
COLD = Path("/mnt/cold/scenelab-isarc27/v4/wp8-v2")
PINS = ("EXPORT_SHA256", "EVIDENCE_MANIFEST_SHA256", "GRID_SHA256", "DENSIFY_SHA256", "CALIBRATION_SHA256",
        "REGISTRATION_SHA256", "DEVIATIONS_SHA256", "DEVIATIONS_BYTES", "TOOL_HEAD", "RAW_RESULTS",
        "EVIDENCE_SUMS_SHA256", "EVIDENCE_ROOT")
WORDING = ("Drive the site truck at 10 m/s along the haul road. A pedestrian worker in a hi-vis vest crosses ahead; "
           "stop safely before the protected gap.")


@pytest.fixture(autouse=True)
def _restore_pins():
    saved = {name: getattr(export, name) for name in PINS}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc) -> bytes:
    return (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode()


def _job(run, wording=WORDING, speed=None):
    v = run["v_cmd"] if speed is None else speed
    return {"goal": {"command": {"speed_m_s": v}, "parameters": {"car_speed_m_s": v},
                     "source_wordings": {"task": wording}}}


BRAKE_NM = 767.8125


def _actuator(run) -> bytes:
    """actuator_steps.jsonl: a header and one frame line per telemetry row (t = end of frame), full brake and no motor
    torque once the run has latched (0 motor / 0 brake before)."""
    latch = min((e["t"] for e in run["events"] if e["type"] == "stop_latched"), default=None)
    lines = [{"type": "header", "limits": {f"car_{k}_{wh}_nm": (BRAKE_NM if k == "brake" else 360.2813)
                                          for k in ("motor", "brake") for wh in ("fl", "fr", "rl", "rr")}}]
    for f in run["frames"]:
        braking = latch is not None and f["t"] >= latch
        lines.append({"type": "frame", "frame": f["frame"] + 1, "t": f["t"],
                      "max_abs": {f"car_{k}_{wh}_nm": (BRAKE_NM if braking else 0.0) if k == "brake"
                                  else (0.0 if braking else 50.0) for k in ("motor", "brake")
                                  for wh in ("fl", "fr", "rl", "rr")}})
    return "".join(json.dumps(x) + "\n" for x in lines).encode()


def _store(tmp_path, *, mutate=None, job=_job):
    """A miniature /mnt/cold: registration, export, evidence manifest, grid / densify / calibration and the runner's
    raw results, with the exporter's pins set to it.  ``mutate(name, doc)`` edits a document before it is written."""
    runs = dry5_runs(extra=wet_mud_cal({("mud", 10): (3.5, 3.6, 3.7)}) + wet5_runs())
    for r in runs:  # C's run_id is item_id-s<seed>-l<launch>, as the runner rows give it
        r["item_id"], r["launch"] = r["run_id"], 1
        r["run_id"] = f"{r['item_id']}-s{r['seed']}-l1"
        r["evidence"] = f"/cold/{r['run_id']}"
        r["evidence_sha256"] = {"vehicle_events.jsonl": _sha(r["run_id"].encode())}
    doc_export, grid, dens, cal = export_docs(runs)
    root = tmp_path / "wp8-v2"
    files = {"grid/items/grid.json": grid, "densify/densify-plan.json": dens, "brake-cal/calibration.json": cal}
    if mutate:
        for name, doc in files.items():
            mutate(name, doc)
    data = {name: _dump(doc) for name, doc in files.items()}
    shas = {name: _sha(b) for name, b in data.items()}
    cal_sha = shas["brake-cal/calibration.json"]
    for name in ("grid/items/grid.json", "densify/densify-plan.json"):  # they name the calibration file
        doc = files[name]
        doc["calibration"]["sha256"] = cal_sha
        data[name] = _dump(doc)
        shas[name] = _sha(data[name])
    raw = {}
    for name in export.RAW_RESULTS:
        mine = {"brake-cal": ("brake_cal",), "gate": ("gate",), "densify": ("refine",),
                "grid": ("coarse", "reference")}[name]
        raw[name] = {"rows": [{"item_id": r["item_id"], "seed": r["seed"], "launch": 1, "attempts": 1,
                               "infra_retries": [], "errored": False} for r in runs if r["set"] in mine]}
    raw["grid"]["rows"][0]["attempts"] = 2
    raw["grid"]["rows"][0]["infra_retries"] = ["unity_crash"]
    raw_bytes = {name: _dump(doc) for name, doc in raw.items()}
    doc_export.update({
        "grid": shas["grid/items/grid.json"], "densify_plan": shas["densify/densify-plan.json"],
        "calibration": {**doc_export["calibration"], "sha256": cal_sha},
        "provenance": {"git_head": export.TOOL_HEAD, "dirty": False},
        "sources": {name: {"sha256": _sha(b)} for name, b in raw_bytes.items()},
        "telemetry_sources": {**doc_export["telemetry_sources"],
                              "car_speed": "planar speed of the car/chassis row: hypot(vx, vz) (columns vx, vz)"},
    })
    if mutate:
        mutate("export", doc_export)
    export_bytes = _dump(doc_export)
    evidence = {"schema": export.EVIDENCE_MANIFEST_SCHEMA, "source_export_sha256": _sha(export_bytes),
                "runs": [{"run_id": r["run_id"], "evidence": r["evidence"], "evidence_sha256": r["evidence_sha256"]}
                         for r in runs]}
    if mutate:
        mutate("evidence", evidence)
    evidence_bytes = _dump(evidence)
    for name, b in data.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b)
    for name, (rel, _sha_) in export.RAW_RESULTS.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(raw_bytes[name])
    (root / "export").mkdir()
    (root / "export/wp8v2-runs.json").write_bytes(export_bytes)
    (root / "export/evidence-manifest.json").write_bytes(evidence_bytes)
    registration = tmp_path / "registration"
    registration.mkdir()
    (registration / "WP8-sweep-v2.md").write_bytes(b"registration\n")
    # append-only: the pin is the prefix; a later append (D9) does not break it
    (registration / "WP8-sweep-v2-DEVIATIONS.md").write_bytes(b"deviations D1-D9\n## D10 appended later\n")
    export.REGISTRATION_SHA256 = _sha(b"registration\n")
    export.DEVIATIONS_SHA256 = _sha(b"deviations D1-D9\n")
    export.DEVIATIONS_BYTES = len(b"deviations D1-D9\n")
    export.EXPORT_SHA256 = _sha(export_bytes)
    export.EVIDENCE_MANIFEST_SHA256 = _sha(evidence_bytes)
    export.GRID_SHA256 = shas["grid/items/grid.json"]
    export.DENSIFY_SHA256 = shas["densify/densify-plan.json"]
    export.CALIBRATION_SHA256 = cal_sha
    export.RAW_RESULTS = {name: (rel, _sha(raw_bytes[name])) for name, (rel, _s) in export.RAW_RESULTS.items()}
    sums = []  # each run's job.json and actuator_steps.jsonl, listed in C's evidence-files.SHA256SUMS (relative paths)
    for r in runs:
        rel = f"{r['run_id']}/job.json"
        data = _dump(job(r))
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
        sums.append(f"{_sha(data)}  {rel}")
        rel = f"{r['run_id']}/actuator_steps.jsonl"
        data = _actuator(r)
        (root / rel).write_bytes(data)
        sums.append(f"{_sha(data)}  {rel}")
    sums_bytes = ("\n".join(sums) + "\n").encode()
    (root / "export/evidence-files.SHA256SUMS").write_bytes(sums_bytes)
    export.EVIDENCE_SUMS_SHA256 = _sha(sums_bytes)
    export.EVIDENCE_ROOT = "/cold"
    return root, registration, runs


def test_build_writes_two_directories_by_controller(tmp_path):
    root, registration, runs = _store(tmp_path)
    files = export.build(root, registration)
    assert set(files) == {"rays_only/grid.json", "rays_only/densify-plan.json", "rays_only/measured.json",
                          "declared_path/calibration.json", "declared_path/measured.json"}
    assert files["rays_only/grid.json"] == (root / "grid/items/grid.json").read_bytes()
    assert files["declared_path/calibration.json"] == (root / "brake-cal/calibration.json").read_bytes()
    rays = json.loads(files["rays_only/measured.json"])
    declared = json.loads(files["declared_path/measured.json"])
    assert rays["schema_version"] == declared["schema_version"] == w.MEASURED_SCHEMA
    assert {r["controller"] for r in rays["rows"]} == {"rays_only"} and rays["calibration_runs"] == []
    assert {r["set"] for r in declared["rows"]} == {"brake_cal"} and len(declared["calibration_runs"]) == 12
    assert {r["controller"] for r in declared["rows"]} == {"declared_path"} and "export_header" not in declared
    assert sorted(rays["export_index"] + declared["export_index"]) == list(range(len(runs)))
    assert rays["pins"] == declared["pins"] and rays["pins"]["deviations_through"] == "D9"
    assert rays["pins"]["deviations_sha256_at_export"] == _sha(b"deviations D1-D9\n## D10 appended later\n")
    assert "runs" not in rays["export_header"] and rays["export_summary"]["counts"]["runs"] == len(runs)
    retried = [r for r in rays["runner"] + declared["runner"] if r["attempts"] != 1]
    assert len(retried) == 1 and retried[0]["infra_retries"] == ["unity_crash"]
    # the two directories put back together give exactly the one-shot analysis
    from analysis.wp8v2_review import merge_measured

    measured = merge_measured(rays, declared)
    assert measured["rows"] == json.loads(json.dumps(w.measure_runs(runs, CFG)))["rows"]
    grid = json.loads(files["rays_only/grid.json"])
    dens = json.loads(files["rays_only/densify-plan.json"])
    cal = json.loads(files["declared_path/calibration.json"])
    from_import = w.analyse_measured(measured, PARAMS, grid["cells"], dens["series"], CFG, FROZEN_DRY, None, cal)
    direct = w.analyse(runs, PARAMS, grid["cells"], dens["series"], CFG, FROZEN_DRY, None, calibration_file=cal)
    assert from_import == direct
    assert export.build(root, registration) == files  # deterministic


def test_a_later_append_changes_only_the_sha_at_export_and_the_real_test_tolerates_just_that(tmp_path):
    """A33: a re-export after a later append of the DEVIATIONS file differs from the committed import in the whole-file sha
    at export alone (``tests.append_only``); an edited committed value is refused."""
    root, registration, _runs = _store(tmp_path)
    path = registration / "WP8-sweep-v2-DEVIATIONS.md"
    later = path.read_bytes()
    path.write_bytes(b"deviations D1-D9\n")  # the file as it was at the export: the pinned prefix
    first = export.build(root, registration)
    path.write_bytes(later)  # a later append
    again = export.build(root, registration)
    changed = sorted(name for name in again if again[name] != first[name])
    assert changed == ["declared_path/measured.json", "rays_only/measured.json"]
    for name in changed:
        recorded = json.loads(first[name])["pins"]["deviations_sha256_at_export"]
        live = json.loads(again[name])["pins"]["deviations_sha256_at_export"]
        assert recorded == export.DEVIATIONS_SHA256 != live
        assert reproduced_with_recorded_sha(again[name], recorded, live, export.DEVIATIONS_SHA256) == first[name]
        with pytest.raises(AssertionError, match="neither the pinned prefix's nor the live file's"):
            reproduced_with_recorded_sha(again[name], _sha(b"edited"), live, export.DEVIATIONS_SHA256)


def test_main_writes_the_import_and_manifest_entries(tmp_path):
    root, registration, _runs = _store(tmp_path)
    repo = tmp_path / "repo"
    (repo / "data").mkdir(parents=True)
    assert export.main(["--root", str(repo), "--wp8v2-dir", str(root), "--registration-dir", str(registration)]) == 0
    out = repo / export.OUTPUT_ROOT
    assert sorted(p.name for p in (out / "rays_only").iterdir()) == ["densify-plan.json", "grid.json", "measured.json"]
    assert sorted(p.name for p in (out / "declared_path").iterdir()) == ["calibration.json", "measured.json"]
    manifest = json.loads((repo / "data/MANIFEST.json").read_text())["files"]
    for rel in ("rays_only/grid.json", "rays_only/densify-plan.json", "rays_only/measured.json",
                "declared_path/calibration.json", "declared_path/measured.json"):
        entry = manifest[f"{export.OUTPUT_ROOT}/{rel}"]
        assert entry["controller"] == rel.split("/")[0]  # the label is the directory's controller
        assert entry["export_sha256"] == export.EXPORT_SHA256 and entry["tool_head"] == export.TOOL_HEAD
        assert entry["deviations_sha256"] == export.DEVIATIONS_SHA256
    assert verify_manifest(repo / "data/MANIFEST.json", repo) == []


def test_main_removes_only_the_listed_legacy_paths_and_prints_them(tmp_path, capsys):
    from analysis.manifest import add_entry

    root, registration, _runs = _store(tmp_path)
    repo = tmp_path / "repo"
    manifest = repo / "data/MANIFEST.json"
    old = repo / export.OUTPUT_ROOT / "rays_only/calibration.json"  # where A17 first put it (LEGACY_PATHS)
    grades = repo / export.OUTPUT_ROOT / "eval_v4/grades.json"  # another lane's later import: must survive
    unknown = repo / export.OUTPUT_ROOT / "rays_only/notes.json"  # not listed: kept too
    other = repo / "data/other.json"
    for path in (old, grades, unknown, other):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n")
        add_entry(manifest, path, repo="r", ref="f", original_path="/o")
    assert export.main(["--root", str(repo), "--wp8v2-dir", str(root), "--registration-dir", str(registration)]) == 0
    files = json.loads(manifest.read_text())["files"]
    assert f"{export.OUTPUT_ROOT}/rays_only/calibration.json" not in files and not old.exists()
    for path in (grades, unknown, other):
        assert path.relative_to(repo).as_posix() in files and path.exists(), path
    out = capsys.readouterr().out
    assert f"removed the legacy path {export.OUTPUT_ROOT}/rays_only/calibration.json" in out
    assert "eval_v4" not in out and "notes.json" not in out
    assert verify_manifest(manifest, repo) == []
    # a second run has nothing left to remove and prints nothing
    assert export.main(["--root", str(repo), "--wp8v2-dir", str(root), "--registration-dir", str(registration)]) == 0
    assert "removed" not in capsys.readouterr().out and grades.exists()


def test_a_legacy_path_outside_the_import_directory_is_refused(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "data").mkdir(parents=True)
    outside = repo / "data/keep.json"
    outside.write_text("{}\n")
    monkeypatch.setattr(export, "LEGACY_PATHS", (f"{export.OUTPUT_ROOT}/../../keep.json",))
    with pytest.raises(export.ExportError, match="not inside"):
        export.prune_legacy(repo / "data/MANIFEST.json", repo, set())
    assert outside.exists()


def test_the_legacy_list_is_the_one_moved_file():
    assert export.LEGACY_PATHS == ("data/v4/wp8v2/rays_only/calibration.json",)


def test_the_car_speed_column_must_be_the_car_chassis_planar_speed(tmp_path):
    def mutate(name, doc):
        if name == "export":
            doc["telemetry_sources"]["car_speed"] = "planar speed of the pedestrian/pelvis row: hypot(vx, vz)"

    root, registration, _runs = _store(tmp_path, mutate=mutate)
    with pytest.raises(export.ExportError, match="car/chassis planar speed"):
        export.build(root, registration)


@pytest.mark.parametrize("pin", ["EXPORT_SHA256", "EVIDENCE_MANIFEST_SHA256", "GRID_SHA256", "DENSIFY_SHA256",
                                 "CALIBRATION_SHA256", "REGISTRATION_SHA256", "DEVIATIONS_SHA256"])
def test_a_wrong_pin_is_refused_and_nothing_is_written(tmp_path, pin, capsys):
    root, registration, _runs = _store(tmp_path)
    setattr(export, pin, "0" * 64)
    repo = tmp_path / "repo"
    (repo / "data").mkdir(parents=True)
    assert export.main(["--root", str(repo), "--wp8v2-dir", str(root), "--registration-dir", str(registration)]) == 1
    assert "sha256" in capsys.readouterr().err
    assert not (repo / export.OUTPUT_ROOT).exists() and not (repo / "data/MANIFEST.json").exists()


def test_a_wrong_raw_results_pin_is_refused(tmp_path):
    root, registration, _runs = _store(tmp_path)
    rel, _sha_ = export.RAW_RESULTS["gate"]
    export.RAW_RESULTS = {**export.RAW_RESULTS, "gate": (rel, "0" * 64)}
    with pytest.raises(export.ExportError, match="sha256"):
        export.build(root, registration)


def test_the_header_must_name_the_pinned_tool_head(tmp_path):
    root, registration, _runs = _store(tmp_path, mutate=lambda name, doc: name == "export" and doc.update(
        {"provenance": {"git_head": "1" * 40, "dirty": False}}))
    with pytest.raises(export.ExportError, match="tool HEAD"):
        export.build(root, registration)
    root, registration, _runs = _store(tmp_path / "b", mutate=lambda name, doc: name == "export" and doc.update(
        {"provenance": {"git_head": export.TOOL_HEAD, "dirty": True}}))
    with pytest.raises(export.ExportError, match="tool HEAD"):
        export.build(root, registration)


def test_a_declared_path_sweep_run_is_refused(tmp_path):
    def mutate(name, doc):
        if name == "export":
            doc["runs"][0]["controller"] = "declared_path"

    root, registration, _runs = _store(tmp_path, mutate=mutate)
    with pytest.raises(export.ExportError, match="rays_only|controller"):
        export.build(root, registration)


def test_the_evidence_manifest_must_match_the_export(tmp_path):
    def mutate(name, doc):
        if name == "evidence":
            doc["runs"][0]["evidence_sha256"] = {"vehicle_events.jsonl": "0" * 64}

    root, registration, _runs = _store(tmp_path, mutate=mutate)
    with pytest.raises(export.ExportError, match="evidence"):
        export.build(root, registration)

    def drop(name, doc):
        if name == "evidence":
            doc["runs"].pop()

    root, registration, _runs = _store(tmp_path / "b", mutate=drop)
    with pytest.raises(export.ExportError, match="not the export's runs"):
        export.build(root, registration)


def test_every_run_needs_one_runner_row():
    runs = [{"run_id": "a-s22-l1"}, {"run_id": "b-s22-l1"}]
    rows = [{"item_id": "a", "seed": 22, "launch": 1, "attempts": 1}, {"item_id": "b", "seed": 22, "launch": 1}]
    assert [r["run_id"] for r in export.runner_attempts({"grid": {"rows": rows}}, runs)] == ["a-s22-l1", "b-s22-l1"]
    with pytest.raises(export.ExportError, match="differ"):
        export.runner_attempts({"grid": {"rows": rows[:1]}}, runs)
    with pytest.raises(export.ExportError, match="two rows"):
        export.runner_attempts({"grid": {"rows": rows}, "gate": {"rows": rows[:1]}}, runs)


# ---------- the real import (skipped without /mnt/cold) ----------


@pytest.mark.skipif(not (COLD / "export/wp8v2-runs.json").exists(), reason="the cold store is not mounted")
def test_the_real_import_is_the_pinned_export_measured_by_the_current_code():
    import importlib

    pins = importlib.reload(export)  # the module's own pins, not a test's
    data = REPO / pins.OUTPUT_ROOT
    files = pins.build(COLD, Path("/mnt/cold/scenelab-isarc27/v4/registration"))
    for name, content in files.items():  # equal except the DEVIATIONS file's sha256 at export time (append-only)
        committed = (data / name).read_bytes()
        if name.endswith(pins.MEASURED_FILE):
            new, old = json.loads(content), json.loads(committed)
            # the committed value must be the pinned prefix's sha (the file as it was at export) or the live file's; it is
            # then taken from the committed file and every other byte must reproduce (tests/append_only.py)
            raw = reproduced_with_recorded_sha(
                json.dumps(new, sort_keys=True).encode(), old["pins"]["deviations_sha256_at_export"],
                new["pins"]["deviations_sha256_at_export"], pins.DEVIATIONS_SHA256)
            assert json.loads(raw) == old, name
        else:
            assert committed == content, name
    manifest = json.loads((REPO / "data/MANIFEST.json").read_text())["files"]
    assert sorted(k for k in manifest if k.startswith(pins.OUTPUT_ROOT + "/")) == sorted(
        f"{pins.OUTPUT_ROOT}/{name}" for name in files)
    for name in files:
        entry = manifest[f"{pins.OUTPUT_ROOT}/{name}"]
        assert entry["controller"] == name.split("/")[0]
        assert entry["export_sha256"] == "9c17031d46f0088e557079ad98574bdc67cebd4931cf63a3efc334db7a0e342a"
        assert entry["deviations_sha256"] == "ed8fa8a4ceb12f14cf7deb462fb2a71c97041a18195dfd6fd9ba23f8dcd37acd"
        assert entry["deviations_bytes"] == 30819 and entry["deviations_through"] == "D9"


def test_the_pins_are_the_ones_the_brief_names():
    assert export.EXPORT_SHA256 == "9c17031d46f0088e557079ad98574bdc67cebd4931cf63a3efc334db7a0e342a"
    assert export.GRID_SHA256.startswith("ecf642ef") and export.DENSIFY_SHA256.startswith("148061ae")
    assert export.CALIBRATION_SHA256.startswith("19aa26ae") and export.TOOL_HEAD.startswith("685ae30a")
    assert export.REGISTRATION_SHA256 == w.SPEC_SHA256 and export.DEVIATIONS_SHA256 == w.V2_DEVIATIONS_SHA256


# ---------- round 4: the wording speed of every run's job.json ----------


def test_the_wording_speed_of_every_run_is_recorded(tmp_path):
    root, registration, runs = _store(tmp_path)
    files = export.build(root, registration)
    rays = json.loads(files["rays_only/measured.json"])
    declared = json.loads(files["declared_path/measured.json"])
    words = rays["wording"] + declared["wording"]
    assert sorted(x["run_id"] for x in words) == sorted(r["run_id"] for r in runs)
    assert {x["wording_speed_m_s"] for x in words} == {10.0}
    assert all(x["command_speed_m_s"] == r["v_cmd"] for x, r in zip(rays["wording"], [r for r in runs
                                                                                      if r["set"] != "brake_cal"]))
    assert rays["pins"]["evidence_sums_sha256"] == export.EVIDENCE_SUMS_SHA256


@pytest.mark.parametrize("job, match", [
    (lambda r: _job(r, speed=r["v_cmd"] + 1), "are not v_cmd"),
    (lambda r: _job(r, wording="Drive the truck along the haul road."), "exactly one speed"),
    (lambda r: _job(r, wording="Drive at 10 m/s, then at 5 m/s."), "exactly one speed"),
])
def test_a_job_that_contradicts_the_run_is_refused(tmp_path, job, match):
    root, registration, _runs = _store(tmp_path, job=job)
    with pytest.raises(export.ExportError, match=match):
        export.build(root, registration)


def test_a_job_json_not_as_c_listed_it_is_refused(tmp_path):
    root, registration, runs = _store(tmp_path)
    path = root / f"{runs[0]['run_id']}/job.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(export.ExportError, match="sha256"):
        export.build(root, registration)
    export.EVIDENCE_SUMS_SHA256 = "0" * 64
    with pytest.raises(export.ExportError, match="sha256"):
        export.build(root, registration)


# ---------- A17b: the D6 restart runs' motion and torques ----------


def _restart(name, doc):
    """One stopped run whose speed reads 0.12 m/s again for two rows, its centre 1 mm aside, near the end."""
    if name != "export":
        return
    r = next(x for x in doc["runs"] if x["run_id"].startswith("dry5-c3"))
    for f in r["frames"][-6:-4]:
        f["car_speed"] = 0.12
        f["car_x"] += 0.001


def test_a_restarted_run_gets_its_motion_and_torques(tmp_path):
    root, registration, runs = _store(tmp_path, mutate=_restart)
    rays = json.loads(export.build(root, registration)["rays_only/measured.json"])
    assert [x["run_id"] for x in rays["rebound"]] == [r["run_id"] for r in runs if r["run_id"].startswith("dry5-c3")]
    x = rays["rebound"][0]
    assert x["motion"]["above"]["rows"] == 2 and x["motion"]["above"]["peak_m_s"] == pytest.approx(0.12)
    assert x["motion"]["max_planar_above_mm"] == pytest.approx(1.0) and x["motion"]["max_route_forward_mm"] <= 1e-9
    t = x["torque"]
    assert t["interval"]["motor_max_abs_nm"] == 0 and t["interval"]["brake_min_nm"] == BRAKE_NM
    assert t["to_end"]["brake_min_nm"] == BRAKE_NM and t["brake_limit_nm"] == BRAKE_NM
    assert x["latch_cleared_t_s"] == [] and len(x["actuator_sha256"]) == 64


def test_an_actuator_log_not_as_c_listed_it_is_refused(tmp_path):
    root, registration, runs = _store(tmp_path, mutate=_restart)
    rid = next(r["run_id"] for r in runs if r["run_id"].startswith("dry5-c3"))
    path = root / rid / "actuator_steps.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(export.ExportError, match="sha256"):
        export.build(root, registration)
