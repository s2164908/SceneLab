"""video.telemetry_compare: the offline telemetry comparison of an existing replay (no Unity)."""

import json

import pytest

from video import telemetry_compare as tc

ACTORS = "frame,t,actor_id,pose_x\n1,-2,ball,0.5\n2,-1,ball,0.75\n"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def replay_dir(root, *, stored, replayed=ACTORS, record_path=None, telemetry=None, copy=True):
    """A replay directory whose stored side is a copy (``stored_evidence.dir``) or the record's."""
    directory = root / "raw" / "physics_fix" / "c4-run-exec3"
    write(directory / "evidence" / "telemetry" / "actors.csv", replayed)
    stored_dir = root / "stored" / "execution-3"
    write(stored_dir / "telemetry" / "actors.csv", stored)
    replay = {"record": {"run_id": "s31-run", "path": str(record_path)}, "execution_index": 3, "match": True}
    if copy:
        replay["stored_evidence"] = {"dir": str(stored_dir)}
    if telemetry is not None:
        replay["telemetry"] = telemetry
    write(directory / "replay.json", json.dumps(replay))
    return directory, stored_dir


def test_a_replay_with_a_stored_copy_is_compared_with_it(tmp_path):
    directory, stored = replay_dir(tmp_path, stored=ACTORS)
    doc = tc.compare_replay(directory)
    assert doc["telemetry"]["status"] == "identical" and doc["stored_source"] == "replay.json stored_evidence.dir"
    assert doc["telemetry"]["stored_dir"] == str(stored) and doc["consistent_with_replay_json"] is None


def test_an_older_replay_reads_the_records_evidence_dir(tmp_path):
    record = write(tmp_path / "record.json", json.dumps(
        {"run_id": "s31-run", "executions": [{}, {}, {}, {"evidence_dir": str(tmp_path / "stored" / "execution-3")}]}))  # fmt: skip
    directory, _ = replay_dir(tmp_path, stored=ACTORS.replace("0.75", "0.7"), record_path=record, copy=False)
    doc = tc.compare_replay(directory)
    assert doc["telemetry"]["status"] == "differs" and doc["stored_source"].endswith("executions[3]")
    assert doc["telemetry"]["files"]["telemetry/actors.csv"]["first_difference"]["line"] == 3


def test_the_record_must_be_the_replays_run(tmp_path):
    record = write(tmp_path / "record.json", json.dumps({"run_id": "s31-other", "executions": []}))
    directory, _ = replay_dir(tmp_path, stored=ACTORS, record_path=record, copy=False)
    with pytest.raises(ValueError, match="not the record"):
        tc.compare_replay(directory)


def test_an_existing_telemetry_block_is_checked_for_consistency(tmp_path):
    from video.replay_v3 import compare_telemetry

    directory, stored = replay_dir(tmp_path, stored=ACTORS)
    good = compare_telemetry(stored, directory / "evidence")
    write(directory / "replay.json", json.dumps({**json.loads((directory / "replay.json").read_text()), "telemetry": good}))
    assert tc.compare_replay(directory)["consistent_with_replay_json"] is True
    bad = {**good, "identical_without_frame_ms": False}
    write(directory / "replay.json", json.dumps({**json.loads((directory / "replay.json").read_text()), "telemetry": bad}))
    assert tc.compare_replay(directory)["consistent_with_replay_json"] is False


def test_main_writes_one_document_per_replay_below_raw_only(tmp_path, video_root, capsys):
    directory, _ = replay_dir(tmp_path, stored=ACTORS)
    out = video_root / "raw" / "telemetry_compare"
    assert tc.main(["--out", str(out), str(directory)]) == 0
    assert (out / "physics_fix__c4-run-exec3.json").is_file()
    assert "identical" in capsys.readouterr().out
    with pytest.raises(ValueError):
        tc.main(["--out", str(tmp_path / "elsewhere"), str(directory)])


def test_the_label_is_the_path_below_raw():
    assert tc.label(tc.Path("/v/raw/physics_montage/v11-formal/c2/launch-1")) == "physics_montage__v11-formal__c2__launch-1"
    assert tc.label(tc.Path("/x/y/z")) == "y__z"
