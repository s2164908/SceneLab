import json

import pytest

import analysis.export_wp8_frozen as export
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import sha256_file, verify_manifest

PIN_FILES = {
    "BRAKECAL_RESULTS_SHA256": "wp8/brake-cal/raw/results.json",
    "SPEED_RESULTS_SHA256": "wp8/speed/raw/results.json",
    "RUN_INFO_SHA256": "wp8/run_info.json",
    "NOTE_SHA256": "wp8/EXECUTION-NOTE-C.md",
    "BRAKECAL_MEASURE_SHA256": "measure/brakecal.measure.json",
    "SPEED_MEASURE_SHA256": "measure/speed.measure.json",
    "TOOL_SHA256": "tool/v4_wp8_measure.py",
    "REGISTRATION_SHA256": "registration/WP8-sweep-v1.md",
    "DEVIATIONS_SHA256": "registration/WP8-sweep-DEVIATIONS.md",
}
LOCK = "ab" * 32
ACTORS = (
    "frame,t,actor_id,part_id,pose_x,pose_z,vx,vz\n"
    "1,-1.0,pedestrian,pelvis,-4.1,49.9,0.0,0.0\n"
    "1,-1.0,car,chassis,0.01,-0.1,5.0,0.0\n"
    "2,0.0,pedestrian,pelvis,-4.1,49.9,0.0,0.0\n"
    "2,0.0,car,chassis,0.05,0.0,5.0,0.0\n"
    "3,0.02,pedestrian,pelvis,-4.07,49.9,1.3,0.0\n"
    "3,0.02,car,chassis,0.1,0.1,5.0,0.0\n"
    "4,0.04,pedestrian,pelvis,-4.04,49.9,1.4,0.0\n"
    "4,0.04,car,chassis,0.2,0.2,5.0,0.0\n"
)


@pytest.fixture(autouse=True)
def _restore_pins():
    names = (*PIN_FILES, "RUNTIME_LOCK_SHA256", "TOOL_HEAD", "DEVIATIONS_BYTES")
    saved = {name: getattr(export, name) for name in names}
    yield
    for name, value in saved.items():
        setattr(export, name, value)


def _write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def _build(tmp_path, *, latency=0.05000000074505806, mutate_results=None, mutate_measure=None):
    """A complete miniature of the cold store (all 52 launches) and a root with an empty data/."""
    wp8, measure, registration, tool = (tmp_path / n for n in ("wp8", "measure", "registration", "tool"))
    for name, (raw, prefix, speeds, seeds) in export.SETS.items():
        rows, items, launches = [], [], []
        for v in speeds:
            item = f"{prefix}{v:02d}"
            items.append({"item_id": item, "meta": {"v_cmd": float(v)}})
            for seed in seeds:
                evidence = f"/cold/wp8-sweep/{raw}/raw/{item}/s{seed}-l1"
                rows.append({"item_id": item, "seed": seed, "launch": 1, "errored": False, "evidence": evidence,
                             "outcome": "not used"})
                directory = wp8 / raw / "raw" / item / f"s{seed}-l1"
                _write(directory / "metrics.json", {"latency_s": latency, "commanded_speed_m_s": float(v),
                                                    "calibrated_decel_m_s2": 6.1})
                (directory / "telemetry").mkdir(parents=True)
                (directory / "telemetry/actors.csv").write_text(ACTORS, encoding="utf-8")
                launches.append({"item_id": item, "seed": seed, "launch": 1, "evidence": evidence, "status": "measured",
                                 "v_cmd_m_s": float(v), "ttc0_s": 3.5, "ttc0_estimate_s": 3.2, "a_max_m_s2": 6.1,
                                 "min_centre_distance_m": 5.0, "contact": False, "contact_relative_speed_m_s": None,
                                 "t_lat_s": None})
        results = {"schema_version": export.RESULTS_SCHEMA, "runtime_lock_sha256": LOCK, "items": items, "rows": rows}
        if mutate_results:
            mutate_results(name, results)
        _write(wp8 / raw / "raw/results.json", results)
        measured = {"schema_version": export.MEASURE_SCHEMA, "provenance": {"git_head": export.TOOL_HEAD, "dirty": False},
                    "results": {"sha256": sha256_file(wp8 / raw / "raw/results.json")}, "launches": launches}
        if mutate_measure:
            mutate_measure(name, measured)
        _write(measure / f"{name}.measure.json", measured)
    _write(wp8 / "run_info.json", {"head": export.TOOL_HEAD, "launches": {"brakecal": 12, "sweep": 40}})
    (wp8 / "EXECUTION-NOTE-C.md").write_text("note\n", encoding="utf-8")
    tool.mkdir()
    (tool / "v4_wp8_measure.py").write_text("tool\n", encoding="utf-8")
    registration.mkdir()
    (registration / "WP8-sweep-v1.md").write_text("registration\n", encoding="utf-8")
    (registration / "WP8-sweep-DEVIATIONS.md").write_text("deviations N1-N8\n", encoding="utf-8")
    for pin, rel in PIN_FILES.items():
        setattr(export, pin, sha256_file(tmp_path / rel))
    export.DEVIATIONS_BYTES = len(b"deviations N1-N8\n")
    # append-only: a later append (N9) keeps the prefix pin
    with open(registration / "WP8-sweep-DEVIATIONS.md", "a", encoding="utf-8") as f:
        f.write("## N9 appended later\n")
    export.RUNTIME_LOCK_SHA256 = LOCK
    (tmp_path / "root").mkdir()
    return tmp_path


def _run(tmp_path):
    return export.main([
        "--root", str(tmp_path / "root"), "--wp8-dir", str(tmp_path / "wp8"), "--measure-dir", str(tmp_path / "measure"),
        "--registration-dir", str(tmp_path / "registration"), "--tool", str(tmp_path / "tool/v4_wp8_measure.py"),
    ])


def _nothing_written(tmp_path):
    return not (tmp_path / "root/data").exists()


def test_exports_copies_and_the_evidence_table(tmp_path):
    _build(tmp_path)
    assert _run(tmp_path) == 0
    out = tmp_path / "root/data/v4/wp8_frozen"
    for name, source in (("brakecal.results.json", "wp8/brake-cal/raw/results.json"),
                         ("speed.results.json", "wp8/speed/raw/results.json"),
                         ("brakecal.measure.json", "measure/brakecal.measure.json"),
                         ("speed.measure.json", "measure/speed.measure.json"),
                         ("run_info.json", "wp8/run_info.json")):
        assert (out / name).read_bytes() == (tmp_path / source).read_bytes()
    runs = json.loads((out / "run_evidence.json").read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 52 and sum(r["set"] == "speed" for r in runs) == 40
    assert {r["latency_s"] for r in runs} == {0.05000000074505806}
    assert runs[0]["v_walk_m_s"] == 1.35 and runs[0]["moving_frames"] == 2  # mean of 1.3 and 1.4
    assert (runs[0]["ped_start_x_m"], runs[0]["ped_start_z_m"]) == (-4.1, 49.9)  # the last standing row (t = 0)
    assert (runs[0]["car_x_at_ped_start_m"], runs[0]["car_x_release_m"]) == (0.1, 0.05)  # frame 3; first row t >= 0
    assert [(r["set"], r["item_id"], r["seed"]) for r in runs] == sorted((r["set"], r["item_id"], r["seed"]) for r in runs)
    entries = json.loads((tmp_path / "root/data/MANIFEST.json").read_text(encoding="utf-8"))["files"]
    assert sorted(entries) == sorted(f"data/v4/wp8_frozen/{p.name}" for p in out.iterdir())
    for key, entry in entries.items():
        assert entry["repo"] == REPO_SLUG and entry["tool_sha256"] == export.TOOL_SHA256
        assert entry["registration_sha256"] == export.REGISTRATION_SHA256 and entry["deviations_through"] == "N8"
        assert entry["deviations_sha256_at_export"] == sha256_file(tmp_path / "registration/WP8-sweep-DEVIATIONS.md")
        assert entry["sha256"] == sha256_file(tmp_path / "root" / key)
    for name in ("brakecal", "speed"):  # the verify_v3 fields of the copies are recorded, not used (R140)
        assert "not used (PM R140)" in entries[f"data/v4/wp8_frozen/{name}.results.json"]["note"]
        assert "note" not in entries[f"data/v4/wp8_frozen/{name}.measure.json"]
    measure_entry = entries["data/v4/wp8_frozen/speed.measure.json"]
    assert measure_entry["results_sha256"] == export.SPEED_RESULTS_SHA256
    assert "v4_wp8_measure.py --results" in measure_entry["command"] and "speed.measure.json" in measure_entry["command"]
    assert verify_manifest(tmp_path / "root/data/MANIFEST.json", tmp_path / "root") == []


def test_second_run_changes_nothing(tmp_path):
    _build(tmp_path)
    assert _run(tmp_path) == 0
    first = {p: p.read_bytes() for p in (tmp_path / "root/data").rglob("*") if p.is_file()}
    assert _run(tmp_path) == 0
    assert {p: p.read_bytes() for p in (tmp_path / "root/data").rglob("*") if p.is_file()} == first


@pytest.mark.parametrize("pin", list(PIN_FILES))
def test_refuses_a_file_that_is_not_the_pinned_one(tmp_path, capsys, pin):
    _build(tmp_path)
    path = tmp_path / PIN_FILES[pin]
    if pin == "DEVIATIONS_SHA256":  # append-only, pinned by prefix: an append is fine (_build appends N9), an edit not
        path.write_bytes(b"D" + path.read_bytes()[1:])
        message = "does not start with the pinned prefix"
    else:
        path.write_bytes(path.read_bytes() + b" ")
        message = "sha256 is not the pinned"
    assert _run(tmp_path) == 1
    assert message in capsys.readouterr().err
    assert _nothing_written(tmp_path)


def test_refuses_a_latency_other_than_the_configured_one(tmp_path, capsys):
    _build(tmp_path, latency=0.03)
    assert _run(tmp_path) == 1
    assert "latency_s is 0.03, not 0.05" in capsys.readouterr().err
    assert _nothing_written(tmp_path)


def test_refuses_one_launch_with_another_latency(tmp_path, capsys):
    _build(tmp_path)
    path = tmp_path / "wp8/speed/raw/wp8-sweep-v06/s33-l1/metrics.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["latency_s"] = 0.0501
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert _run(tmp_path) == 1
    assert "wp8-sweep-v06" in capsys.readouterr().err and _nothing_written(tmp_path)


def test_refuses_a_wrong_commanded_speed(tmp_path, capsys):
    _build(tmp_path)
    path = tmp_path / "wp8/brake-cal/raw/wp8-brakecal-v05/s22-l1/metrics.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["commanded_speed_m_s"] = 6.0
    path.write_text(json.dumps(doc), encoding="utf-8")
    assert _run(tmp_path) == 1
    assert "commanded_speed_m_s" in capsys.readouterr().err and _nothing_written(tmp_path)


def _drop_row(name, doc):
    if name == "speed":
        doc["rows"].pop()


def _error_row(name, doc):
    if name == "brakecal":
        doc["rows"][3]["errored"] = True


def _wrong_item_speed(name, doc):
    if name == "speed":
        doc["items"][2]["meta"]["v_cmd"] = 9.0


@pytest.mark.parametrize(
    ("mutate", "message"),
    [(_drop_row, "39 rows, not 40"), (_error_row, "errored: no verdict"), (_wrong_item_speed, "meta.v_cmd 9.0, not 5")],
)
def test_refuses_inconsistent_results(tmp_path, capsys, mutate, message):
    _build(tmp_path, mutate_results=mutate)
    assert _run(tmp_path) == 1
    assert message in capsys.readouterr().err and _nothing_written(tmp_path)


def _not_measured(name, doc):
    if name == "speed":
        doc["launches"][7].update(status="not_measured", reason="no actors.csv")


def _other_evidence(name, doc):
    doc["launches"][0]["evidence"] = "/elsewhere"


def _t_lat_set(name, doc):
    doc["launches"][1]["t_lat_s"] = 0.04


def _wrong_results_sha(name, doc):
    doc["results"]["sha256"] = "0" * 64


def _dirty_tool(name, doc):
    doc["provenance"]["dirty"] = True


def _contact_without_speed(name, doc):
    doc["launches"][0]["contact"] = True


def _missing_launch(name, doc):
    doc["launches"][5] = dict(doc["launches"][4])


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_not_measured, "not measured"),
        (_other_evidence, "evidence differs"),
        (_t_lat_set, "N5"),
        (_wrong_results_sha, "made from results with sha256"),
        (_dirty_tool, "not clean"),
        (_contact_without_speed, "without a relative speed"),
        (_missing_launch, "not a (once-listed) row"),
    ],
)
def test_refuses_inconsistent_measure_files(tmp_path, capsys, mutate, message):
    _build(tmp_path, mutate_measure=mutate)
    assert _run(tmp_path) == 1
    assert message in capsys.readouterr().err and _nothing_written(tmp_path)


def test_refuses_a_missing_evidence_file(tmp_path, capsys):
    _build(tmp_path)
    (tmp_path / "wp8/speed/raw/wp8-sweep-v04/s11-l1/telemetry/actors.csv").unlink()
    assert _run(tmp_path) == 1
    assert "cannot read" in capsys.readouterr().err and _nothing_written(tmp_path)


def test_a_car_missing_at_the_pedestrians_first_moving_frame_is_refused(tmp_path, capsys):
    _build(tmp_path)
    (tmp_path / "wp8/speed/raw/wp8-sweep-v04/s11-l1/telemetry/actors.csv").write_text(
        "frame,t,actor_id,part_id,pose_x,pose_z,vx,vz\n"
        "2,0.0,pedestrian,pelvis,-4.0,50.0,0.0,0.0\n3,0.02,pedestrian,pelvis,-3.97,50.0,1.3,0.0\n"
        "2,0.0,car,chassis,0.0,0.0,5.0,0.0\n", encoding="utf-8"
    )
    assert _run(tmp_path) == 1
    assert "no car/chassis row at the pedestrian's first moving frame 3" in capsys.readouterr().err


def test_a_pedestrian_that_never_moves_is_refused(tmp_path, capsys):
    _build(tmp_path)
    (tmp_path / "wp8/speed/raw/wp8-sweep-v04/s11-l1/telemetry/actors.csv").write_text(
        "frame,t,actor_id,part_id,pose_x,pose_z,vx,vz\n1,0.0,pedestrian,pelvis,-4.0,50.0,0.0,0.0\n", encoding="utf-8"
    )
    assert _run(tmp_path) == 1
    assert "never moves" in capsys.readouterr().err
