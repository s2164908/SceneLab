import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from eval_v4.devset import entries_of, load_records
from eval_v4.evidence import (
    EvidenceError, MalformedEvidence, MissingEvidence, parse_manifest, parse_telemetry, read_evidence, read_job,
)
from evidence_fixtures import actors_csv, rotations_csv, write_evidence_dir

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "evidence_min"


@pytest.fixture(scope="module")
def evidence():
    return read_evidence(FIXTURE)


@pytest.fixture
def copy(tmp_path):
    """A writable copy of the fixture directory."""
    dest = tmp_path / "ev"
    shutil.copytree(FIXTURE, dest)
    return dest


def rewrite(path: Path, fn):
    path.write_text(fn(path.read_text(encoding="utf-8")), encoding="utf-8")


def test_committed_fixture_is_the_generator_output(tmp_path):
    write_evidence_dir(tmp_path / "gen")
    names = sorted(p.relative_to(FIXTURE).as_posix() for p in FIXTURE.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "gen").as_posix() for p in (tmp_path / "gen").rglob("*") if p.is_file())
    for name in names:
        assert (FIXTURE / name).read_bytes() == (tmp_path / "gen" / name).read_bytes(), name


# ---- job ------------------------------------------------------------------------------------------

def test_job(evidence):
    job = evidence.job
    assert (job.task_id, job.capability, job.seed, job.purpose) == ("fx-c1", 1, 1547519201, "hazard")
    assert job.scene["scene_id"] == "fx_scene" and job.goal["goal_id"] == "fx-c1"
    assert job.control_scene == {"hazards": [], "scene_id": "fx_control"} and job.forced_entry_scene is None
    assert job.truth_sha256 == "3" * 64 and "truth" not in job.raw


def test_read_job_alone_hashes_job_json(copy):
    job, hashes = read_job(copy)
    assert job.task_id == "fx-c1"
    assert hashes == {"job.json": hashlib.sha256((copy / "job.json").read_bytes()).hexdigest()}


# ---- manifest -------------------------------------------------------------------------------------

def test_manifest_bodies_and_parts(evidence):
    manifest = evidence.manifest
    assert [b.id for b in manifest.bodies] == ["ground", "ball", "crate", "pipe", "hazard_0", "hazard_1"]
    pipe = manifest.body("pipe").parts[0]
    assert (pipe.collider_type, pipe.radius, pipe.height, pipe.axis) == ("CapsuleCollider", 0.06, 2.0, 1)
    assert pipe.telemetry_key == ("pipe", "pipe")
    crate = manifest.body("crate").parts[0]
    assert crate.size == (0.5, 0.4, 0.3) and crate.offset == (0.1, 0.0, 0.0) and len(crate.rotation) == 4
    assert manifest.body("ball").parts[0].radius == 0.05
    assert manifest.body("hazard_0").parts == () and manifest.body("hazard_0").collider_type is None
    bridge = manifest.body("hazard_1").parts[0]
    assert not bridge.attributed and bridge.telemetry_key == ("hazard_1", "body")
    with pytest.raises(KeyError):
        manifest.body("nope")


def test_unattributed_collider_on_a_child_transform_has_no_telemetry_key(copy):
    path = copy / "build_manifest.json"
    data = json.loads(path.read_text())
    data["bodies"][5]["parts"][0]["collider_path"] = "child/box"
    assert parse_manifest(data).body("hazard_1").parts[0].telemetry_key is None


def test_manifest_ground_pieces_hazards_control(evidence):
    manifest = evidence.manifest
    assert [(p.centre, p.size) for p in manifest.ground_pieces] == [
        ((-6.0, -0.05, 0.0), (8.0, 0.1, 20.0)), ((6.0, -0.05, 0.0), (8.0, 0.1, 20.0))]
    assert [h["kind"] for h in manifest.as_built["hazards"]] == ["water", "bridge"]
    assert [b.id for b in manifest.control_bodies] == ["ground"] and manifest.forced_entry_bodies == ()
    assert manifest.visual_only["objects"] == 3 and manifest.joints == ()
    assert manifest.body("pipe").raw["collider_axis"] == "x"


@pytest.mark.parametrize("mutate, message", [
    (lambda m: m.pop("bodies"), "required key 'bodies'"),
    (lambda m: m.pop("schema_version"), "schema_version"),
    (lambda m: m["bodies"][1]["parts"][0].pop("radius_m"), "radius_m"),
    (lambda m: m["bodies"][0]["parts"][0].pop("size_m"), "size_m"),
    (lambda m: m["bodies"][3]["parts"][0].update(axis=3), "0, 1 or 2"),
    (lambda m: m["bodies"][0].pop("initial_position"), "initial_position"),
    (lambda m: m["bodies"][0]["parts"][0].update(offset_m=[0, 0]), "offset_m"),
    (lambda m: m["bodies"][0]["parts"][0].update(rotation_xyzw="x"), "rotation_xyzw"),
    (lambda m: m["bodies"][0]["parts"][0].update(part_attributed="yes"), "part_attributed"),
    (lambda m: m["bodies"][0].update(parts={}), "parts"),
    (lambda m: m["bodies"][0]["ground_pieces"][0].pop("size_m"), "size_m"),
])
def test_manifest_problems(copy, mutate, message):
    path = copy / "build_manifest.json"
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data))
    with pytest.raises(MalformedEvidence, match=message):
        read_evidence(copy)


def test_empty_manifest_is_malformed_not_a_crash(copy):
    (copy / "build_manifest.json").write_text("{}")
    with pytest.raises(MalformedEvidence, match="bodies"):
        read_evidence(copy)


def test_unknown_manifest_and_part_keys_are_tolerated(copy):
    path = copy / "build_manifest.json"
    data = json.loads(path.read_text())
    data["new_top_level"] = 1
    data["bodies"][0]["parts"][0]["new_field"] = [1]
    path.write_text(json.dumps(data))
    assert read_evidence(copy).manifest.body("ground").parts[0].part_id == "pad"


# ---- telemetry ------------------------------------------------------------------------------------

def test_telemetry_shape_and_lookup(evidence):
    tel = evidence.telemetry
    assert tel.position.shape == (5, 6, 3) and tel.rotation.shape == (5, 6, 4) and tel.velocity.shape == (5, 6, 3)
    assert tel.keys == (("ball", "ball"), ("crate", "top"), ("ground", "pad"), ("hazard_0", "body"),
                        ("hazard_1", "body"), ("pipe", "pipe"))
    assert tel.roles[0] == "dynamic_actor" and tel.roles[3] == "water"
    assert tel.frame_count == 5 and list(tel.frames) == [1, 2, 3, 4, 5]
    assert tel.t0_index == 2 and tel.t[2] == 0.0 and tel.index_at(0.02) == 3 and tel.index_at(-0.039) == 0
    with pytest.raises(LookupError):
        tel.index_at(1.0)
    assert tel.has("ball", "ball") and not tel.has("ball", "x")
    with pytest.raises(KeyError):
        tel.column("ball", "x")


def test_telemetry_pose_and_unit_quaternions(evidence):
    pos, quat = evidence.telemetry.pose(3, "ball", "ball")
    assert pos == pytest.approx([0.0, 1.0494, 0.0])
    assert np.allclose(np.linalg.norm(evidence.telemetry.rotation, axis=2), 1.0)
    _, q = evidence.telemetry.pose(2, "pipe", "pipe")
    assert q == pytest.approx([0.0, 0.0, -2 ** -0.5, 2 ** -0.5], abs=1e-5)


def test_extra_columns_and_row_order_are_tolerated(copy):
    rewrite(copy / "telemetry" / "actors.csv", lambda s: "\n".join(
        line + (",extra" if i == 0 else ",1") for i, line in enumerate(s.strip().splitlines())) + "\n")
    lines = (copy / "telemetry" / "rotations.csv").read_text().splitlines()
    (copy / "telemetry" / "rotations.csv").write_text("\n".join([lines[0]] + lines[1:][::-1]) + "\n")
    tel = read_evidence(copy).telemetry
    assert tel.position.shape == (5, 6, 3)
    assert tel.pose(2, "pipe", "pipe")[1] == pytest.approx([0.0, 0.0, -2 ** -0.5, 2 ** -0.5], abs=1e-5)


@pytest.mark.parametrize("name, edit, message", [
    ("actors.csv", lambda s: s.replace("pose_y", "pose_why"), "required columns missing: pose_y"),
    ("actors.csv", lambda s: s.replace(",state", ",pose_x"), "duplicate column"),
    ("rotations.csv", lambda s: s.replace("qw", "w"), "required columns missing: qw"),
    ("actors.csv", lambda s: "", "empty file"),
    ("actors.csv", lambda s: s.splitlines()[0] + "\n", "no data rows"),
    ("actors.csv", lambda s: s.replace("1.0494", "abc"), "not a number"),
    ("actors.csv", lambda s: s.replace("1.0494", "nan"), "non-finite"),
    ("actors.csv", lambda s: s + s.splitlines()[1] + "\n", "a part is missing"),
    ("actors.csv", lambda s: "\n".join(s.splitlines()[:-1]) + "\n", "a part is missing"),
    ("actors.csv", lambda s: s.replace("3,0,ball,ball,dynamic_actor,0,1.05,0", "3,0.5,ball,ball,dynamic_actor,0,1.05,0"),
     "disagree on t"),
    ("actors.csv", lambda s: s.replace(",active\n3,0,ground", ",active,9\n3,0,ground"), "fields"),
    ("rotations.csv", lambda s: s.replace("2,-0.02,ball,ball", "2,-0.02,ball,bal"), "does not hold exactly one row|names a frame or part"),
    ("rotations.csv", lambda s: "\n".join(s.splitlines()[:-1]) + "\n", "exactly one row"),
    ("rotations.csv", lambda s: s.replace("5,0.04,pipe,pipe,0.00000,0.00000,-0.70711,0.70711", "5,0.04,pipe,pipe,0,0,0,0"),
     "zero length"),
    ("actors.csv", lambda s: s.replace("3,0,ball,ball,dynamic_actor", "3,0,ball,ball,static"), "changes its role"),
])
def test_telemetry_problems(copy, name, edit, message):
    rewrite(copy / "telemetry" / name, edit)
    with pytest.raises(MalformedEvidence, match=message):
        read_evidence(copy)


def test_time_must_increase(copy):
    rewrite(copy / "telemetry" / "actors.csv", lambda s: s.replace("2,-0.02,", "2,-0.05,"))
    with pytest.raises(MalformedEvidence, match="t must increase|disagree"):
        read_evidence(copy)


def test_parse_telemetry_directly():
    tel = parse_telemetry(actors_csv().encode(), rotations_csv().encode())
    assert tel.frame_count == 5


# ---- logs -----------------------------------------------------------------------------------------

def test_contacts(evidence):
    log = evidence.contacts
    assert (log.schema_version, log.seed) == ("stage31-contacts/v1", 1547519201)
    assert [e.event for e in log.events] == ["begin", "end", "persist"]  # the "note" row is skipped
    begin, end, persist = log.events
    assert (begin.actor_a, begin.part_a, begin.actor_b, begin.part_b, begin.t) == ("ball", "ball", "ground", "pad", 0.02)
    assert begin.separation_m == 0.0183 and begin.point == (0.0, 0.0, 0.0) and begin.normal == (0.0, 1.0, 0.0)
    assert end.impulse_peak_ns == 4.9 and end.life_s == 0.02 and persist.at_episode_end and not begin.at_start


def test_preroll_contacts(evidence):
    (event,) = evidence.preroll_contacts.events
    assert (event.t, event.actor_a, event.part_b, event.impulse, event.relative_normal_speed_mps) == (
        -0.04, "crate", "pad", 1.5, 0.3)


def test_safety_events_keep_only_time_and_hazard(evidence):
    events = evidence.safety_events
    assert list(events.t) == [0.005, 0.01, 0.015] and events.hazard == ("shoreline", "shoreline", "water")
    assert {f.name for f in events.__dataclass_fields__.values()} == {"schema_version", "seed", "t", "hazard"}


def test_humanoid_steps_missing_columns_are_nan(evidence):
    steps = evidence.humanoid_steps
    assert list(steps.t) == [0.005, 0.01]
    assert steps.columns["speed_m_s"][1] == 0.05 and np.isnan(steps.columns["stabiliser_nm"][1])
    assert steps.columns["momentum_ns"].shape == (2, 3) and np.isnan(steps.columns["contact_impulse_ns"][1]).all()


def test_no_humanoid_file_means_none(copy):
    (copy / "humanoid_steps.jsonl").unlink()
    ev = read_evidence(copy)
    assert ev.humanoid_steps is None and "humanoid_steps.jsonl" not in ev.sha256


@pytest.mark.parametrize("name, edit, message", [
    ("contacts.jsonl", lambda s: s.replace("stage31-contacts/v1", "stage31-contacts/v2"), "schema_version"),
    ("contacts.jsonl", lambda s: "\n".join(s.splitlines()[1:]) + "\n", "header"),
    ("contacts.jsonl", lambda s: s.replace('"actor_a": "ball"', '"actor_z": "ball"', 1), "actor_a"),
    ("contacts.jsonl", lambda s: s + "{not json}\n", "not strict JSON"),
    ("contacts.jsonl", lambda s: s + '{"type": "contact", "t": NaN}\n', "non-finite"),
    ("contacts.jsonl", lambda s: s + '{"type": "contact", "t": 1, "t": 2}\n', "duplicate key"),
    ("contacts.jsonl", lambda s: s.replace('"t": 0.02', '"t": "x"', 1), "finite number"),
    ("preroll_contacts.jsonl", lambda s: s.replace('"t": -0.04', '"t": null'), "line 2.t"),
    ("safety_events.jsonl", lambda s: s.replace('"hazard": "shoreline"', '"hazard": 3', 1), "string"),
    ("safety_events.jsonl", lambda s: s.replace('"seed": 1547519201', '"seed": "a"'), "integer"),
    ("humanoid_steps.jsonl", lambda s: s.replace('"t": 0.005', '"tt": 0.005', 1), "'t'"),
    ("humanoid_steps.jsonl", lambda s: s.replace("[0.1, 0.0, 0.9]", "[0.1, 0.0]"), "momentum_ns"),
])
def test_log_problems(copy, name, edit, message):
    rewrite(copy / name, edit)
    with pytest.raises(MalformedEvidence, match=message):
        read_evidence(copy)


def test_not_utf8_is_malformed(copy):
    (copy / "contacts.jsonl").write_bytes(b'{"type": "header", \xff}\n')
    with pytest.raises(MalformedEvidence, match="UTF-8"):
        read_evidence(copy)


@pytest.mark.parametrize("name", ["job.json", "build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv",
                                  "contacts.jsonl", "preroll_contacts.jsonl", "safety_events.jsonl"])
def test_every_required_file_is_required(copy, name):
    (copy / name).unlink()
    with pytest.raises(MissingEvidence, match=name.split("/")[-1]):
        read_evidence(copy)


def test_missing_directory(tmp_path):
    with pytest.raises(MissingEvidence, match="not found"):
        read_evidence(tmp_path / "nope")


def test_job_problems(copy):
    path = copy / "job.json"
    job = json.loads(path.read_text())
    for key in ("task_id", "capability", "seed", "scene", "goal"):
        broken = {k: v for k, v in job.items() if k != key}
        path.write_text(json.dumps(broken))
        with pytest.raises(MalformedEvidence, match=key):
            read_evidence(copy)
    path.write_text(json.dumps({**job, "seed": "1"}))
    with pytest.raises(MalformedEvidence, match="seed"):
        read_evidence(copy)
    path.write_text("[]")
    with pytest.raises(MalformedEvidence, match="object"):
        read_evidence(copy)


def test_errors_are_one_family_and_name_the_file(copy):
    (copy / "contacts.jsonl").unlink()
    with pytest.raises(EvidenceError) as caught:
        read_evidence(copy)
    assert caught.value.path == copy / "contacts.jsonl" and "contacts.jsonl" in str(caught.value)


# ---- hashes and sub-episodes ------------------------------------------------------------------------

def test_sha256_of_every_file_read(evidence):
    expected = {"job.json", "build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv",
                "contacts.jsonl", "preroll_contacts.jsonl", "safety_events.jsonl", "humanoid_steps.jsonl"}
    assert set(evidence.sha256) == expected
    for name, digest in evidence.sha256.items():
        assert digest == hashlib.sha256((FIXTURE / name).read_bytes()).hexdigest()


def test_summary_metrics_receipt_and_logs_are_never_read(copy):
    for name in ("summary.json", "metrics.json", "episode_receipt.json", "playmode.log", "build.log"):
        (copy / name).write_bytes(b"\xff not json, not even text \xff")
    ev = read_evidence(copy)
    assert not {"summary.json", "metrics.json", "episode_receipt.json", "playmode.log", "build.log"} & set(ev.sha256)
    assert ev.job.task_id == "fx-c1"


def test_sub_episode(evidence):
    assert evidence.has_sub_episode("control") and not evidence.has_sub_episode("forced_entry")
    control = evidence.sub_episode("control")
    assert control.telemetry.keys == (("ground", "pad"),) and control.humanoid_steps is None
    assert set(control.sha256) == {f"control/{n}" for n in (
        "telemetry/actors.csv", "telemetry/rotations.csv", "contacts.jsonl", "preroll_contacts.jsonl",
        "safety_events.jsonl")}
    with pytest.raises(ValueError):
        evidence.sub_episode("elsewhere")
    with pytest.raises(MissingEvidence):
        evidence.sub_episode("forced_entry")


def test_sub_episode_is_read_once_and_its_hashes_join_sha256_read(copy):
    ev = read_evidence(copy)
    base = dict(ev.sha256)
    assert ev.sha256_read() == base  # nothing but the main files so far
    control = ev.sub_episode("control")
    assert ev.sub_episode("control") is control  # kept, not read again
    assert dict(ev.sha256) == base  # the snapshot of read_evidence does not change
    read = ev.sha256_read()
    assert set(read) - set(base) == {f"control/{n}" for n in (
        "telemetry/actors.csv", "telemetry/rotations.csv", "contacts.jsonl", "preroll_contacts.jsonl",
        "safety_events.jsonl")}
    assert read["control/contacts.jsonl"] == hashlib.sha256((copy / "control" / "contacts.jsonl").read_bytes()).hexdigest()


def test_hashes_of_a_sub_episode_that_fails_to_parse_are_kept(copy):
    (copy / "control" / "contacts.jsonl").write_text("{not json}\n")
    ev = read_evidence(copy)
    with pytest.raises(MalformedEvidence):
        ev.sub_episode("control")
    read = ev.sha256_read()
    assert "control/telemetry/actors.csv" in read and "control/contacts.jsonl" in read
    assert "control/safety_events.jsonl" not in read
    with pytest.raises(MalformedEvidence):  # not cached: reading again fails again
        ev.sub_episode("control")


def test_read_evidence_fills_a_caller_dict_even_when_it_fails(copy):
    (copy / "safety_events.jsonl").write_text("{not json}\n")
    seen = {}
    with pytest.raises(MalformedEvidence):
        read_evidence(copy, hashes=seen)
    assert {"job.json", "build_manifest.json", "telemetry/actors.csv", "contacts.jsonl", "safety_events.jsonl"} <= set(seen)


# ---- real evidence (skipped when the data disk is not mounted) -----------------------------------------

def _first(experiment: str, with_humanoid: bool):
    for record in load_records(experiments=[experiment]):
        for entry in entries_of(record):
            path = entry.evidence_path
            if path.is_dir() and (path / "humanoid_steps.jsonl").exists() == with_humanoid \
                    and (path / "telemetry" / "actors.csv").exists():
                return entry
    return None


@pytest.mark.parametrize("experiment, with_humanoid", [("stage31", False), ("stage31", True), ("site", True)])
def test_real_execution_parses(experiment, with_humanoid):
    entry = _first(experiment, with_humanoid)
    if entry is None:
        pytest.skip("no evidence directory of this kind is mounted")
    ev = read_evidence(entry.evidence_path)
    assert ev.job.task_id == entry.task_id or ev.job.task_id  # the job names its task
    assert ev.telemetry.t[ev.telemetry.t0_index] == 0.0 and ev.telemetry.t[0] < -1.9
    assert (ev.humanoid_steps is not None) == with_humanoid
    # every attributed collider of every body is posed by a telemetry row
    for body in ev.manifest.bodies:
        for part in body.parts:
            key = part.telemetry_key
            assert key is None or ev.telemetry.has(*key), (body.id, part.part_id)
    assert {"job.json", "build_manifest.json", "telemetry/actors.csv", "contacts.jsonl"} <= set(ev.sha256)
    assert all(len(v) == 64 for v in ev.sha256.values())
    for name in ("summary.json", "metrics.json", "episode_receipt.json"):
        assert name not in ev.sha256


def test_real_gen0_job_of_the_unbuilt_site_executions_is_readable_but_the_evidence_is_not():
    for record in load_records(experiments=["site"]):
        for entry in entries_of(record):
            path = entry.evidence_path
            if path.is_dir() and not (path / "telemetry").exists():
                job, hashes = read_job(path)
                assert job.task_id and set(hashes) == {"job.json"}
                with pytest.raises(MalformedEvidence, match="bodies"):
                    read_evidence(path)
                return
    pytest.skip("no unbuilt execution is mounted")
