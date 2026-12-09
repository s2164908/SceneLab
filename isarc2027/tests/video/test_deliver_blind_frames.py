"""deliver_blind_frames: the blind-review frames for Lane D, from R42 cells (V3a).

Real files throughout: a synthetic R42 cell tree (``launches.json``, ``launch-<k>/replay.json`` and real
1280x720 PNGs written by Pillow, a ``frames.sha256`` in ``sha256sum`` format) for units of REAL records
(``data/stage31/records``, ``data/site/records``), delivered into a tmp tree that stands in for Lane D's
``BLIND_FRAMES_ROOT`` (the constant is moved with monkeypatch; the real tree is never touched).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("imageio_ffmpeg")

from PIL import Image  # noqa: E402

from video import clip_common as cc  # noqa: E402
from video import deliver_blind_frames as dbf  # noqa: E402
from video import frames, preflight  # noqa: E402
from video.replay_common import Refused  # noqa: E402

CLONE = Path(__file__).resolve().parents[2]
DATA = CLONE / "data"
FPS, COUNT = 10, 300
COMMIT = "c" * 40
CAPTURE_TEXT = (
    "PNG, 1280x720, 10 fps, the whole 30 s hazard episode, raw Unity frames with no overlays; "
    "Lane D picks the frames"
)

# (family, unit_id, k): three real records. Record 1 has two hazards and then a replay (k = 1 is the
# record's execution 1, the replay at 2 is no hazard), record 2 is a site record (hazard, replay), and
# record 3 has four hazards (k = 3).
UNITS = [
    ("stage31", "s31-8d523aa7eee1c7374de6", 1),
    ("site", "s31-ca9d95d8b280d9877704", 0),
    ("stage31", "s31-1d4d71be4274eb2932d2", 3),
]


def record_of(family, unit_id):
    return json.loads((DATA / family / "records" / f"{unit_id}.json").read_text(encoding="utf-8"))


def png(path, n, size=(1280, 720)):
    Image.new("RGB", size, (n % 256, (n * 7) % 256, 90)).save(path)


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    """300 real 1280x720 PNGs, built once and copied into each test's cells."""
    directory = tmp_path_factory.mktemp("frame-template")
    for n in range(COUNT + 1):  # one spare, for the "301 frames" refusal
        png(directory / f"frame_{n:06d}.png", n)
    return directory


class World:
    """One test's world: a tmp ``VIDEO_ROOT``, Lane D's key directory (``BLIND_FRAMES_ROOT`` below it),
    stored jobs, and the request."""

    def __init__(self, tmp_path, template, monkeypatch):
        self.tmp, self.template = tmp_path, template
        self.video = tmp_path / "video"
        (self.video / "raw").mkdir(parents=True)
        monkeypatch.setattr(preflight, "VIDEO_ROOT", str(self.video))
        self.key = tmp_path / "blind-v2"
        self.key.mkdir()
        self.root = self.key / "frames"
        monkeypatch.setattr(dbf, "BLIND_FRAMES_ROOT", self.root)
        self.cells = self.video / "raw" / "v3" / "blind"
        self.rows = []
        self.request_path = self.key / "video_request.json"
        self.index = {}

    def add_unit(self, family, unit_id, k, *, evidence=None):
        record = record_of(family, unit_id)
        index = [i for i, e in enumerate(record["executions"]) if e["purpose"] == "hazard"][k]
        execution = record["executions"][index]
        stored = self.tmp / "stored" / unit_id / f"execution-{index}"
        stored.mkdir(parents=True)
        job = json.dumps({"unit": unit_id, "index": index}).encode()
        (stored / "job.json").write_bytes(job)
        row = {
            "unit_id": unit_id, "family": family, "task_id": record["task_id"],
            "hazard_execution_index": k, "evidence_dir": execution["evidence_dir"],
            "job_sha256": hashlib.sha256(job).hexdigest(),
            "archived_outcome_code": execution["verification"]["outcome_code"],
            "archived_execution_verdict": "pass",
        }  # fmt: skip
        self.rows.append(row)
        self.index[unit_id] = {"index": index, "seed": execution["seed"], "stored": stored, "row": row}
        return row

    def write_request(self, capture=CAPTURE_TEXT, **over):
        request = {"schema": dbf.REQUEST_SCHEMA, "frame_spec": {"capture": capture}, "executions": self.rows, **over}
        self.request_path.write_text(json.dumps(request, indent=2), encoding="utf-8")
        return hashlib.sha256(self.request_path.read_bytes()).hexdigest()

    # --- cells ---

    def replay(self, unit_id, *, accepted, fps=FPS, size=(1280, 720), **over):
        info = self.index[unit_id]
        row = info["row"]
        doc = {
            "schema": cc.REPLAY_SCHEMA, "exit_code": 0 if accepted else 3, "match": accepted,
            "infra_error": None, "post_run_problems": [],
            "worktree": {"commit": COMMIT, "dirty": False}, "setup_checks": {"failures": []},
            "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
            "frames": {"ok": True, "problems": []},
            "frames_capture": {"fps": fps, "size": list(size), "size_reason": None, "upscale_to": None,
                               "staging": {"verified": True}},
            "record": {"run_id": unit_id, "task_id": row["task_id"]},
            "execution_index": info["index"], "execution_purpose": "hazard", "seed": info["seed"],
            "stored_evidence": {"dir": str(info["stored"]), "record_evidence_dir": row["evidence_dir"]},
            "redress": None, "tool": {"commit": "t" * 40},
        }  # fmt: skip
        for key, value in over.items():
            *path, last = key.split("__")
            node = doc
            for step in path:
                node = node[step]
            node[last] = value
        return doc

    def frames_into(self, launch, *, count=COUNT, fps=FPS, size=(1280, 720), skip=(), control=2):
        """Unity's output for the launch: hazard frames and frames.json, a short control episode, and
        the recording's own ``frames.sha256`` over everything (paths ``frames/<episode>/<name>``)."""
        entries = []
        for episode, n_frames in (("hazard", count), ("control", control)):
            directory = launch / "frames" / episode
            directory.mkdir(parents=True)
            for n in range(n_frames):
                if n in skip:
                    continue
                if (episode, size) == ("hazard", (1280, 720)):
                    shutil.copyfile(self.template / f"frame_{n:06d}.png", directory / f"frame_{n:06d}.png")
                else:
                    png(directory / f"frame_{n:06d}.png", n + 1000, size=size)
            meta = {"capability": 6, "count": n_frames, "episode": episode, "fps": fps, "width": size[0],
                    "height": size[1], "stride_frames": 50 // fps, "first_frame_t_s": (50 // fps) * 0.02}  # fmt: skip
            (directory / "frames.json").write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
            entries += [(p.name, frames.file_sha256(p), f"frames/{episode}") for p in sorted(directory.iterdir())]
        text = "".join(f"{sha}  {prefix}/{name}\n" for name, sha, prefix in sorted(entries, key=lambda e: e[2] + e[0]))
        (launch / "frames.sha256").write_text(text, encoding="utf-8")

    def cell(self, unit_id, *, earlier=1, accepted=True, times=True, **frames_kw):
        """The cell ``video.replay_launches`` leaves: ``earlier`` launches that did not match, then (with
        ``accepted``) the accepted one with frames; without it, five launches that did not."""
        cell = self.cells / unit_id
        failed = earlier if accepted else 5
        rows = []
        for k in range(1, failed + 1):
            launch = cell / f"launch-{k}"
            launch.mkdir(parents=True)
            (launch / "replay.json").write_text(json.dumps(self.replay(unit_id, accepted=False)), encoding="utf-8")
            rows.append({"launch": k, "exit": 3, "match": False, "replay_exit_code": 3})
        if accepted:
            launch = cell / f"launch-{failed + 1}"
            launch.mkdir(parents=True)
            (launch / "replay.json").write_text(json.dumps(self.replay(unit_id, accepted=True)), encoding="utf-8")
            self.frames_into(launch, **frames_kw)
            rows.append({"launch": failed + 1, "exit": 0, "match": True, "replay_exit_code": 0})
        for k, row in enumerate(rows):
            if times:  # rows of older cells have no times: both kinds are delivered
                row["started_at"] = f"2026-11-05T14:{k * 10:02d}:00+11:00"
                row["ended_at"] = f"2026-11-05T14:{k * 10 + 5:02d}:00+11:00"
        summary = {
            "schema": cc.LAUNCHES_SCHEMA, "command": ["replay_v3", "--frames-fps", "10"], "max_launches": 5,
            "launches_used": len(rows), "accepted_launch": len(rows) if accepted else None,
            "waits_for_the_worker": 0, "resumed_after": 0, "launches": rows, "complete": True,
            "exit_code": 0 if accepted else 3,
        }  # fmt: skip
        (cell / "launches.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
        return cell

    def deliver(self, sha=None, **kw):
        if sha is None:
            sha = hashlib.sha256(self.request_path.read_bytes()).hexdigest()
        return dbf.deliver(self.request_path, sha, data_root=DATA, **kw)


@pytest.fixture
def world(tmp_path, template, monkeypatch):
    w = World(tmp_path, template, monkeypatch)
    for family, unit_id, k in UNITS[:2]:
        w.add_unit(family, unit_id, k)
    w.write_request()
    return w


def refusal(world, **kw):
    """Run ``deliver`` and expect it to refuse a unit (exit 3): the problems of the refused units. A
    refused unit has no files entry (nothing was planned for it); the other units are delivered or pending."""
    code, manifest = world.deliver(**kw)
    refused = [e for e in manifest["units"] if e["status"] == "refused"]
    assert code == dbf.EXIT_UNIT_REFUSED == 3 and refused and manifest["refused"] == [e["unit_id"] for e in refused]
    assert all(e["files"] is None and e["mode"] is None for e in refused)
    world.last = manifest
    return [p for e in refused for p in e["problems"]]


def run_refusal(world, **kw):
    """Run ``deliver`` and expect the whole run to be refused (exit 2): the problems."""
    with pytest.raises(dbf.DeliveryRefused) as exc:
        world.deliver(**kw)
    return exc.value.problems


def only_the_good_unit_is_there(world):
    """UNITS[0] is the refused one in these tests: nothing for it, and UNITS[1] was delivered."""
    assert listing(world.root) == [UNITS[1][1]] and len(listing(world.root / UNITS[1][1])) == 302


def listing(path):
    return sorted(p.name for p in Path(path).iterdir())


# --- the happy path: hazard only, contiguous, hashed ------------------------------------------------


def test_a_cell_with_an_accepted_launch_delivers_the_hazard_frames_the_sha_list_and_launches_json(world):
    world.cell(UNITS[0][1], earlier=2)
    world.cell(UNITS[1][1], earlier=0, times=False)  # an older cell: rows without times
    code, manifest = world.deliver()
    assert code == 0 and manifest["complete"] is True and manifest["problems"] == []
    for _family, unit_id, _k in UNITS[:2]:
        dest = world.root / unit_id
        expected = [f"frame_{n:06d}.png" for n in range(COUNT)] + ["frames.sha256", "launches.json"]
        assert listing(dest) == sorted(expected)  # hazard only: no control, no frames.json, nothing else
        cell = world.cells / unit_id
        launches = json.loads((cell / "launches.json").read_text())
        accepted = cell / f"launch-{launches['accepted_launch']}"
        for n in (0, 1, 149, COUNT - 1):  # Unity's own names, and its bytes
            name = f"frame_{n:06d}.png"
            assert (dest / name).read_bytes() == (accepted / "frames" / "hazard" / name).read_bytes()
        assert (dest / "launches.json").read_bytes() == (cell / "launches.json").read_bytes()
    first = json.loads((world.cells / UNITS[0][1] / "launches.json").read_text())["launches"]
    assert all("started_at" in row for row in first)
    assert all("started_at" not in row for row in json.loads((world.cells / UNITS[1][1] / "launches.json").read_text())["launches"])


def test_the_delivered_frames_sha256_covers_exactly_the_frames_and_checks_with_sha256sum(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.deliver()
    dest = world.root / UNITS[0][1]
    text = (dest / "frames.sha256").read_text()
    lines = text.splitlines()
    assert len(lines) == COUNT and [line.split("  ")[1] for line in lines] == [f"frame_{n:06d}.png" for n in range(COUNT)]
    checked = subprocess.run(["sha256sum", "-c", "--quiet", "frames.sha256"], cwd=dest, capture_output=True, text=True)
    assert checked.returncode == 0, checked.stdout + checked.stderr
    # the same bytes as the recording's own list says for these frames
    accepted = world.cells / UNITS[0][1] / "launch-2"
    own = frames.parse_sha256sum((accepted / "frames.sha256").read_text())
    assert {f"frames/hazard/{name}": sha for sha, name in (line.split("  ") for line in lines)}.items() <= own.items()
    assert not any("control" in key for key in frames.parse_sha256sum(text))
    manifest_hash = hashlib.sha256(text.encode()).hexdigest()
    entry = json.loads((world.cells / "delivery.json").read_text())["units"][0]
    assert entry["files"]["frames.sha256"]["sha256"] == manifest_hash == entry["frames_manifest_sha256"]


def test_the_hazard_ordinal_is_resolved_through_the_record_and_shown_in_the_plan(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    _code, manifest = world.deliver(dry_run=True)
    first, second = manifest["units"]
    assert (first["hazard_execution_index"], first["record_index"]) == (1, 1)  # record 1's hazards are 0 and 1
    assert first["replay_v3_args"][:4] == ["--record", f"data/stage31/records/{UNITS[0][1]}.json", "--execution", "1"]
    assert first["replay_v3_args"][-2:] == ["--seed", str(world.index[UNITS[0][1]]["seed"])]
    assert second["replay_v3_args"][1] == f"data/site/records/{UNITS[1][1]}.json"


# --- the manifest ---------------------------------------------------------------------------------


def test_delivery_json_records_units_source_destination_counts_and_hashes(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1], earlier=0)
    code, manifest = world.deliver()
    written = json.loads((world.cells / "delivery.json").read_text())
    assert written == manifest and code == 0 and written["schema"] == dbf.SCHEMA
    assert written["request"]["sha256"] == hashlib.sha256(world.request_path.read_bytes()).hexdigest()
    assert written["expected"] == {"episode": "hazard", "size": [1280, 720], "fps": 10, "seconds": 30, "frames_per_unit": 300}
    assert written["destination_root"] == str(world.root) and written["source_root"] == str(world.cells)
    one = written["units"][0]
    assert one["unit_id"] == UNITS[0][1] and one["source"] == str(world.cells / UNITS[0][1])
    assert one["destination"] == str(world.root / UNITS[0][1]) and one["mode"] == "frames_and_launches"
    assert (one["accepted_launch"], one["launches_used"], one["verified"]) == (2, 2, True)
    assert one["files"]["frames"] == 300 and one["files"]["total"] == 302
    assert one["files"]["launches.json"]["sha256"] == hashlib.sha256((world.cells / UNITS[0][1] / "launches.json").read_bytes()).hexdigest()
    assert one["recording"]["recording_frames_sha256"]["sha256"] == frames.file_sha256(world.cells / UNITS[0][1] / "launch-2" / "frames.sha256")
    assert one["recording"]["capture"] == {"fps": 10, "size": [1280, 720]} and one["recording"]["worktree_commit"] == COMMIT
    assert one["first_started_at"] == "2026-11-05T14:00:00+11:00" and one["last_ended_at"] == "2026-11-05T14:15:00+11:00"
    assert written["without_accepted_launch"] == [] and one["states"] == {"new": 302, "identical": 0}


# --- count and contiguity ---------------------------------------------------------------------------


@pytest.mark.parametrize("kw, match", [
    ({"count": 299}, "299 frame files, not frame_000000.png .. frame_000299.png"),
    ({"count": 301}, "301 frame files"),
    ({"skip": (150,)}, "missing \\[150\\]"),  # 299 files: a gap
])  # fmt: skip
def test_frames_that_are_not_exactly_0_to_299_are_refused(world, kw, match):
    world.cell(UNITS[0][1], **kw)
    world.cell(UNITS[1][1])
    problems = refusal(world)
    assert any(re.search(match, p) for p in problems), problems
    only_the_good_unit_is_there(world)  # nothing written for the refused unit, the good one delivered


def test_a_gap_hidden_by_the_right_number_of_files_is_refused(world):
    # 300 files, but frame_000299 is replaced by frame_000300: the count is right, the names are not
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    hazard = world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard"
    (hazard / "frame_000299.png").rename(hazard / "frame_000300.png")
    problems = refusal(world)
    assert any("missing [299], extra [300]" in p for p in problems), problems


def test_frames_json_must_say_the_rate_the_count_and_the_size(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard" / "frames.json"
    original = json.loads(path.read_text())
    for key, bad in (("fps", 25), ("count", 299), ("width", 960), ("height", 540), ("episode", "control")):
        path.write_text(json.dumps({**original, key: bad}))
        problems = refusal(world)
        assert any(("frames.json" in p and (key in p or "episode" in p)) for p in problems), (key, problems)


@pytest.mark.parametrize("content, match", [
    ("[]", r"frames\.json is not an object \(list\)"),
    ('[1, 2]', r"frames\.json is not an object \(list\)"),
    ('"text"', r"frames\.json is not an object \(str\)"),
    ("null", r"frames\.json is not an object \(NoneType\)"),
    ("not json", r"frames\.json is unreadable"),
    ("", r"frames\.json is unreadable"),
])  # fmt: skip
def test_a_frames_json_that_is_not_an_object_is_refused_never_skipped(world, content, match):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    (world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard" / "frames.json").write_text(content)
    problems = refusal(world)
    assert any(re.search(match, p) for p in problems), problems
    only_the_good_unit_is_there(world)


def test_an_empty_frames_json_object_is_compared_not_skipped(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    (world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard" / "frames.json").write_text("{}")
    problems = refusal(world)
    for key, want in (("fps", 10), ("count", 300), ("width", 1280), ("height", 720)):
        assert any(f"frames.json {key} is None, not {want}" in p for p in problems), (key, problems)
    only_the_good_unit_is_there(world)


# --- sha256 -----------------------------------------------------------------------------------------


def test_a_frame_that_is_not_what_the_recordings_own_sha256_list_says_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    hazard = world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard"
    png(hazard / "frame_000042.png", 999)  # changed after the recording was listed
    problems = refusal(world)
    assert any("do not match the recording's" in p and "frame_000042.png" in p for p in problems), problems
    only_the_good_unit_is_there(world)


def test_a_frame_missing_from_the_recordings_own_sha256_list_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    sums = world.cells / UNITS[0][1] / "launch-2" / "frames.sha256"
    sums.write_text("".join(line + "\n" for line in sums.read_text().splitlines() if "frame_000007.png" not in line))
    problems = refusal(world)
    assert any("frame_000007.png is not in the sha256 list" in p for p in problems), problems


# --- no accepted launch ----------------------------------------------------------------------------


def test_a_cell_with_no_accepted_launch_delivers_launches_json_only_and_says_so(world, capsys):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1], accepted=False)
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", hashlib.sha256(world.request_path.read_bytes()).hexdigest(),
                     "--data-root", str(DATA)])  # fmt: skip
    err = capsys.readouterr().err
    assert code == 0
    assert f"NO ACCEPTED LAUNCH: {UNITS[1][1]}: launches.json only (5 launches, none matched the archive)" in err
    assert f"NO ACCEPTED LAUNCH: {UNITS[0][1]}" not in err
    dest = world.root / UNITS[1][1]
    assert listing(dest) == ["launches.json"]  # no frames, no frames.sha256
    assert (dest / "launches.json").read_bytes() == (world.cells / UNITS[1][1] / "launches.json").read_bytes()
    manifest = json.loads((world.cells / "delivery.json").read_text())
    assert manifest["without_accepted_launch"] == [UNITS[1][1]]
    entry = manifest["units"][1]
    assert (entry["mode"], entry["accepted_launch"], entry["files"]["frames"], entry["files"]["total"]) == ("launches_only", None, 0, 1)
    assert entry["files"]["frames.sha256"] is None and entry["recording"] is None


def test_a_cell_that_has_not_used_all_five_launches_is_pending_not_unaccepted(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1], accepted=False)
    path = world.cells / UNITS[1][1] / "launches.json"
    full = json.loads(path.read_text())
    summary = {**full, "launches": full["launches"][:3], "launches_used": 3}
    path.write_text(json.dumps(summary))
    code, manifest = world.deliver()
    assert code == 0 and manifest["pending"] == [UNITS[1][1]] and manifest["delivered"] == [UNITS[0][1]]
    reason = manifest["units"][1]["pending_reason"]
    assert "no launch accepted after 3 of 5 launches" in reason and "R42 reports a unit only after all 5" in reason
    assert "replay_launches --resume" in reason and not (world.root / UNITS[1][1]).exists()
    path.write_text(json.dumps({**full, "complete": False}))  # all five rows, but replay_launches still writing
    _code, manifest = world.deliver()
    assert manifest["pending"] == [UNITS[1][1]]
    assert "replay_launches has not finished the cell (5 of 5 launches so far)" in manifest["units"][1]["pending_reason"]
    path.write_text(json.dumps(full))  # now complete: delivered as launches-only
    _code, manifest = world.deliver()
    assert manifest["pending"] == [] and manifest["without_accepted_launch"] == [UNITS[1][1]]


# --- size -------------------------------------------------------------------------------------------


def test_frames_captured_at_960x540_are_refused_with_no_fallback(world):
    world.cell(UNITS[0][1], size=(960, 540))
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "replay.json"
    replay = json.loads(path.read_text())
    replay["frames_capture"].update(size=[960, 540], size_reason="R25/U6", upscale_to=[1280, 720])
    path.write_text(json.dumps(replay))
    problems = refusal(world)
    assert any("captured at [960, 540], not 1280x720: the blind frames have no smaller fallback" in p for p in problems), problems
    assert any("frames.json width is 960" in p for p in problems)
    only_the_good_unit_is_there(world)


def test_one_frame_that_is_not_1280x720_is_refused_even_when_the_replay_says_it_is(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    png(world.cells / UNITS[0][1] / "launch-2" / "frames" / "hazard" / "frame_000100.png", 1, size=(640, 360))
    problems = refusal(world)
    assert any("1 of 300 hazard frames are not 1280x720" in p and "frame_000100.png is 640x360" in p for p in problems), problems


def test_a_capture_at_another_rate_than_the_requests_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "replay.json"
    replay = json.loads(path.read_text())
    replay["frames_capture"]["fps"] = 25
    path.write_text(json.dumps(replay))
    assert any("capture fps 25" in p for p in refusal(world))


# --- whose replay it is -------------------------------------------------------------------------------


@pytest.mark.parametrize("change, match", [
    ({"record": {"run_id": "s31-0000000000000000000a", "task_id": "x"}}, "run_id"),
    ({"execution_index": 0}, "execution_index is 0, the request's is 1"),  # the other hazard of the record
    ({"execution_index": 2}, "execution_index is 2"),  # the replay execution after the hazards
    ({"execution_purpose": "replay"}, "execution_purpose is 'replay'"),
    ({"seed": 12345}, "seed is 12345"),
    ({"stored_evidence": {"dir": "/nonexistent", "record_evidence_dir": "/x"}}, "stored evidence_dir"),
])  # fmt: skip
def test_a_cell_whose_replay_is_of_another_run_execution_purpose_or_seed_is_refused(world, change, match):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "replay.json"
    replay = json.loads(path.read_text())
    replay.update(change)
    path.write_text(json.dumps(replay))
    problems = refusal(world)
    assert any(match in p for p in problems), problems
    only_the_good_unit_is_there(world)


def test_an_earlier_launch_of_another_execution_is_refused_too(world):
    world.cell(UNITS[0][1], earlier=2)
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-1" / "replay.json"
    replay = json.loads(path.read_text())
    replay["execution_index"] = 0
    path.write_text(json.dumps(replay))
    assert any("launch-1" in p and "execution_index" in p for p in refusal(world))


def test_the_stored_job_must_be_the_one_the_request_pins(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    (world.index[UNITS[0][1]]["stored"] / "job.json").write_bytes(b'{"another": "job"}')
    assert any("job_sha256" in p for p in refusal(world))
    shutil.rmtree(world.index[UNITS[0][1]]["stored"])
    assert any("cannot read the stored job" in p for p in refusal(world))


def test_a_launch_the_cell_calls_accepted_but_whose_replay_says_otherwise_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "replay.json"
    replay = json.loads(path.read_text())
    replay.update(exit_code=3, match=False)
    path.write_text(json.dumps(replay))
    assert any("launches.json" in p for p in refusal(world))


def test_a_replay_that_is_not_a_clean_capture_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    path = world.cells / UNITS[0][1] / "launch-2" / "replay.json"
    original = json.loads(path.read_text())
    for change, match in (
        ({"capture": "none"}, "diagnostic"),
        ({"worktree": {"commit": COMMIT, "dirty": True}}, "not clean"),
        ({"frames": {"ok": False, "problems": ["x"]}}, "frames:"),
        ({"post_run_problems": ["moving the frames"]}, "post_run_problems"),
    ):
        path.write_text(json.dumps({**original, **change}))
        assert any(match in p for p in refusal(world)), change


def test_a_unit_with_no_cell_is_pending_and_a_wrong_one_is_refused_in_the_same_run(world):
    world.cell(UNITS[0][1], count=299)  # wrong; the second unit has no cell at all yet
    problems = refusal(world)
    assert any(UNITS[0][1] in p and "299 frame files" in p for p in problems)
    by_id = {e["unit_id"]: e for e in world.last["units"]}
    assert by_id[UNITS[0][1]]["status"] == "refused" and by_id[UNITS[1][1]]["status"] == "pending"
    assert "no launches.json yet" in by_id[UNITS[1][1]]["pending_reason"]
    assert world.last["refused"] == [UNITS[0][1]] and world.last["pending"] == [UNITS[1][1]]
    assert not world.root.exists()  # nothing was ready, so nothing was written (the key dir stays Lane D's)


# --- JSON that parses but is not shaped as the tools write it: that unit is refused, the run goes on ----


def rewrite_json(path, change):
    path.write_text(json.dumps(change(json.loads(path.read_text()))), encoding="utf-8")


def assert_unreadable_cell(world, match):
    problems = refusal(world)
    assert any("unreadable cell" in p and re.search(match, p) for p in problems), problems
    assert all(UNITS[0][1] in p for p in problems)
    only_the_good_unit_is_there(world)  # the other unit was still delivered (exit 3, no traceback)


@pytest.mark.parametrize("launches, match", [
    ({"1": {"launch": 1}}, r"'launches' is not a list \(dict\)"),
    ("launch-1", r"'launches' is not a list \(str\)"),
    (7, r"'launches' is not a list \(int\)"),
])  # fmt: skip
def test_launches_that_are_not_a_list_refuse_the_unit_not_the_run(world, launches, match):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    rewrite_json(world.cells / UNITS[0][1] / "launches.json", lambda doc: {**doc, "launches": launches})
    assert_unreadable_cell(world, match)


@pytest.mark.parametrize("bad_row, match", [
    (3, r"launches\[1\] is not an object \(int\)"),
    ("launch-2", r"launches\[1\] is not an object \(str\)"),
    (None, r"launches\[1\] is not an object \(NoneType\)"),
    ([1, 2], r"launches\[1\] is not an object \(list\)"),
])  # fmt: skip
def test_a_launch_row_that_is_not_an_object_refuses_the_unit_not_the_run(world, bad_row, match):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])

    def change(doc):
        doc["launches"][1] = bad_row
        return doc

    rewrite_json(world.cells / UNITS[0][1] / "launches.json", change)
    assert_unreadable_cell(world, match)


@pytest.mark.parametrize("launch, match", [(2, r"launch-2.replay\.json is not a JSON object \(list\)"),
                                           (1, r"launch-1.replay\.json is not a JSON object \(list\)")])
def test_a_replay_json_that_is_not_an_object_refuses_the_unit_not_the_run(world, launch, match):
    world.cell(UNITS[0][1], earlier=1)  # launch 1 failed, launch 2 accepted
    world.cell(UNITS[1][1])
    (world.cells / UNITS[0][1] / f"launch-{launch}" / "replay.json").write_text(json.dumps([1, 2]))
    assert_unreadable_cell(world, match)


def test_a_launches_json_that_is_not_an_object_refuses_the_unit_not_the_run(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    (world.cells / UNITS[0][1] / "launches.json").write_text("[]")
    assert_unreadable_cell(world, r"launches\.json is not a JSON object \(list\)")
    (world.cells / UNITS[0][1] / "launches.json").write_text("{not json")
    assert_unreadable_cell(world, r"launches\.json is unusable")


@pytest.mark.parametrize("change, match", [
    ({"stored_evidence": [1]}, "AttributeError"),
    ({"record": 5}, "AttributeError"),
    ({"frames_capture": "x"}, "AttributeError"),
])  # fmt: skip
def test_a_field_of_another_shape_inside_a_replay_is_refused_as_an_unreadable_cell(world, change, match):
    # the net under the explicit checks: any other wrong shape is the unit's refusal, not a traceback
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    rewrite_json(world.cells / UNITS[0][1] / "launch-2" / "replay.json", lambda doc: {**doc, **change})
    assert_unreadable_cell(world, match)


# --- the request and its sha256 ---------------------------------------------------------------------


def test_the_run_refuses_a_request_whose_sha256_is_not_the_one_given(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    right = hashlib.sha256(world.request_path.read_bytes()).hexdigest()
    flipped = ("0" if right[0] != "0" else "1") + right[1:]
    for bad, match in ((flipped, "not the"), (right[:20], "all 64 hex digits"), ("", "all 64 hex digits"), ("g" * 64, "all 64 hex digits")):
        with pytest.raises(Refused, match=match):
            world.deliver(bad)
    assert not world.root.exists() and not (world.cells / "delivery.json").exists()
    world.deliver(right.upper())  # any case of the full hash is the hash
    assert (world.root / UNITS[0][1] / "launches.json").is_file()


def test_main_returns_2_for_a_wrong_sha256_and_prints_why(world, capsys):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", "0" * 64, "--data-root", str(DATA)])
    assert code == 2 and "refused" in capsys.readouterr().err and not world.root.exists()


def test_a_request_that_is_malformed_or_asks_for_something_else_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    for capture, match in (
        ("PNG, 960x540, 10 fps, the whole 30 s hazard episode", "960x540, not 1280x720"),
        ("PNG, 1280x720, 12 fps, the whole 30 s hazard episode", "not one of"),
        ("PNG, 1280x720, 10 fps, the first 20 s of the episode", "20 s at 10 fps is 200 frames, not a whole 30 s episode"),
        ("PNG, 1280x720, 10 fps, the episode", "cannot read one size, one rate and one duration"),
        ("PNG, 1280x720 and 640x360, 10 fps, 30 s", "cannot read one size"),
    ):
        sha = world.write_request(capture)
        with pytest.raises(Refused, match=match):
            world.deliver(sha)
    sha = world.write_request(schema="blind-v1/other")
    with pytest.raises(Refused, match="is not a blind-v2/video-request/v1"):
        world.deliver(sha)


@pytest.mark.parametrize("change, match", [
    ({"unit_id": "../escape"}, "not a plain name"),
    ({"unit_id": "a/b"}, "not a plain name"),
    ({"family": "elsewhere"}, "family"),
    ({"hazard_execution_index": -1}, "non-negative"),
    ({"hazard_execution_index": True}, "non-negative"),
    ({"job_sha256": "abc"}, "not a sha256"),
])  # fmt: skip
def test_a_malformed_unit_is_refused(world, change, match):
    world.rows[0].update(change)
    sha = world.write_request()
    with pytest.raises(Refused, match=match):
        world.deliver(sha)


def test_a_unit_named_twice_is_refused(world):
    world.rows.append(dict(world.rows[0]))
    sha = world.write_request()
    with pytest.raises(Refused, match="names a unit twice"):
        world.deliver(sha)


def test_the_request_must_agree_with_the_record(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    for key, bad, match in (
        ("evidence_dir", "/somewhere/else", "evidence_dir of execution 1"),
        ("archived_outcome_code", "FELL", "outcome_code of execution 1"),
        ("task_id", "o9-c9", "task_id"),
        ("hazard_execution_index", 2, "2 hazard execution.*no hazard ordinal 2"),  # index 2 is the replay
    ):
        good = world.rows[0][key]
        world.rows[0][key] = bad
        sha = world.write_request()
        assert any(re.search(match, p) for p in refusal(world, sha=sha)), (key, world.last["units"][0])
        assert not (world.root / UNITS[0][1]).exists()  # nothing for the unit that disagrees ...
        assert len(listing(world.root / UNITS[1][1])) == 302  # ... and the other one is delivered
        world.rows[0][key] = good
    world.write_request()


# --- the destination: Lane D's tree, and no other ----------------------------------------------------


def test_the_destination_is_the_constant_plus_one_plain_name(world):
    root = world.root
    assert dbf.require_blind_destination(root / "s31-aaaaaaaaaaaaaaaaaaaa") == root / "s31-aaaaaaaaaaaaaaaaaaaa"
    for bad in (
        world.tmp / "elsewhere" / "s31-aaaaaaaaaaaaaaaaaaaa",
        root / ".." / "elsewhere" / "s31-aaaaaaaaaaaaaaaaaaaa",
        root,
        root / "a" / "b",
        root / ".." / "frames-x" / "u",
        world.key / "u",
        Path("/data/scenelab-isarc27/frames/u"),
        root / ".hidden/..",
    ):
        with pytest.raises(Refused, match="only destination"):
            dbf.require_blind_destination(bad)


def test_a_unit_directory_that_is_a_link_is_refused_and_nothing_goes_through_it(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    elsewhere = world.tmp / "elsewhere"
    elsewhere.mkdir()
    world.root.mkdir()
    (world.root / UNITS[0][1]).symlink_to(elsewhere, target_is_directory=True)
    problems = refusal(world)
    assert any("is a link: nothing is delivered through a link" in p for p in problems), problems
    assert listing(elsewhere) == []  # nothing went through the link ...
    assert len(listing(world.root / UNITS[1][1])) == 302  # ... and the other unit was delivered
    with pytest.raises(Refused, match="is a link"):
        dbf.require_blind_destination(world.root / UNITS[0][1])


def test_a_link_back_inside_the_root_is_refused_too(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.root.mkdir()
    (world.root / "real").mkdir()
    (world.root / UNITS[0][1]).symlink_to("real", target_is_directory=True)
    assert any("is a link" in p for p in refusal(world))
    assert listing(world.root / "real") == [] and len(listing(world.root / UNITS[1][1])) == 302


def test_a_root_that_is_a_link_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    elsewhere = world.tmp / "elsewhere"
    elsewhere.mkdir()
    world.root.symlink_to(elsewhere, target_is_directory=True)
    assert any("is a link" in p for p in run_refusal(world))  # the whole run: no unit can be delivered
    assert listing(elsewhere) == [] and not (world.cells / "delivery.json").exists()


def test_a_root_under_data_is_refused(world, monkeypatch):
    monkeypatch.setattr(dbf, "BLIND_FRAMES_ROOT", Path("/data/scenelab-isarc27/blind-v2/frames"))
    with pytest.raises(Refused, match="under /data"):
        dbf.require_blind_destination(Path("/data/scenelab-isarc27/blind-v2/frames/u1"))


def test_a_destination_whose_directory_is_a_file_or_whose_key_dir_is_missing_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.root.mkdir()
    (world.root / UNITS[0][1]).write_text("a file")
    assert any("exists and is not a directory" in p for p in refusal(world))
    (world.root / UNITS[0][1]).unlink()
    world.request_path = world.tmp / "video_request.json"  # the request is not in Lane D's directory
    world.write_request()
    shutil.rmtree(world.key)
    assert any("key directory" in p and "does not exist" in p for p in run_refusal(world))


def test_the_default_destination_is_lane_ds_frames_directory():
    # the real constants (no write happens here): the one place this tool delivers to
    assert str(dbf.BLIND_FRAMES_ROOT) == "/mnt/cold/scenelab-isarc27/human/blind-v2/frames"
    assert str(dbf.BLIND_REQUEST) == "/mnt/cold/scenelab-isarc27/human/blind-v2/video_request.json"


def test_a_source_cell_that_leads_outside_video_root_raw_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    elsewhere = world.tmp / "elsewhere-cell"
    shutil.move(world.cells / UNITS[0][1], elsewhere)
    (world.cells / UNITS[0][1]).symlink_to(elsewhere, target_is_directory=True)
    assert any("outside" in p for p in refusal(world))


# --- idempotence and conflicts ----------------------------------------------------------------------------


def test_running_again_with_the_same_bytes_leaves_every_file_alone(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1], accepted=False)
    first_code, first = world.deliver()
    assert first_code == 0 and [u["states"] for u in first["units"]] == [{"new": 302, "identical": 0}, {"new": 1, "identical": 0}]
    stamps = {p: p.stat().st_mtime_ns for d in world.root.iterdir() for p in d.iterdir()}
    second_code, second = world.deliver()
    assert second_code == 0 and [u["states"] for u in second["units"]] == [{"new": 0, "identical": 302}, {"new": 0, "identical": 1}]
    assert {p: p.stat().st_mtime_ns for d in world.root.iterdir() for p in d.iterdir()} == stamps
    assert [u["files"] for u in first["units"]] == [u["files"] for u in second["units"]]


def test_an_existing_file_with_other_bytes_is_refused_and_never_overwritten(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    (world.root / UNITS[0][1]).mkdir(parents=True)
    (world.root / UNITS[0][1] / "frame_000007.png").write_bytes(b"Lane D's own file")
    problems = refusal(world)
    assert any("frame_000007.png exists with different bytes: never overwritten" in p for p in problems), problems
    assert (world.root / UNITS[0][1] / "frame_000007.png").read_bytes() == b"Lane D's own file"
    assert listing(world.root / UNITS[0][1]) == ["frame_000007.png"]
    assert len(listing(world.root / UNITS[1][1])) == 302  # the unit without a conflict is delivered
    manifest = json.loads((world.cells / "delivery.json").read_text())
    assert manifest["refused"] == [UNITS[0][1]] and manifest["delivered"] == [UNITS[1][1]] and manifest["complete"] is False


def test_a_different_launches_json_or_a_stray_file_in_the_destination_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.deliver()
    dest = world.root / UNITS[0][1]
    original = (dest / "launches.json").read_bytes()
    (dest / "launches.json").write_bytes(original + b" ")
    assert any("launches.json exists with different bytes" in p for p in refusal(world))
    (dest / "launches.json").write_bytes(original)
    (dest / "frame_000300.png").write_bytes(b"left over from a 25 fps delivery")
    assert any("frame_000300.png is not part of this delivery" in p for p in refusal(world))
    (dest / "frame_000300.png").unlink()
    (dest / "frame_000001.png").unlink()  # a missing file is simply written
    code, manifest = world.deliver()
    assert code == 0 and manifest["units"][0]["states"] == {"new": 1, "identical": 301}


def test_a_link_in_the_destination_is_refused(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.deliver()
    dest = world.root / UNITS[0][1]
    outside = world.tmp / "outside.png"
    outside.write_bytes((dest / "frame_000002.png").read_bytes())
    (dest / "frame_000002.png").unlink()
    (dest / "frame_000002.png").symlink_to(outside)
    assert any("is not a plain file" in p for p in refusal(world))


# --- dry run ----------------------------------------------------------------------------------------


def test_dry_run_plans_everything_and_writes_nothing(world, capsys):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1], accepted=False)
    before = sorted(p for p in world.tmp.rglob("*"))
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", hashlib.sha256(world.request_path.read_bytes()).hexdigest(),
                     "--data-root", str(DATA), "--dry-run"])  # fmt: skip
    out, err = capsys.readouterr()
    assert code == 0 and sorted(p for p in world.tmp.rglob("*")) == before
    assert not world.root.exists() and not (world.cells / "delivery.json").exists()
    plan = json.loads(out)
    assert plan["dry_run"] is True and [u["mode"] for u in plan["units"]] == ["frames_and_launches", "launches_only"]
    assert plan["units"][0]["files"]["frames"] == 300 and plan["units"][0]["states"] == {"new": 302, "identical": 0}
    assert "NO ACCEPTED LAUNCH" in err and "dry run: nothing was written" in err


def test_dry_run_reports_what_a_real_run_would_refuse(world, capsys):
    world.cell(UNITS[0][1], count=299)
    world.cell(UNITS[1][1])
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", hashlib.sha256(world.request_path.read_bytes()).hexdigest(),
                     "--data-root", str(DATA), "--dry-run"])  # fmt: skip
    assert code == 3 and "REFUSED" in (err := capsys.readouterr().err) and "299 frame files" in err and not world.root.exists()


def test_dry_run_sees_an_existing_destination_as_identical_after_a_real_run(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    world.deliver()
    _code, plan = world.deliver(dry_run=True)
    assert [u["states"] for u in plan["units"]] == [{"new": 0, "identical": 302}] * 2
    assert plan["dry_run"] is True and json.loads((world.cells / "delivery.json").read_text())["dry_run"] is False


# --- --list-units: what to record each unit as, before any cell exists ----------------------------------


def test_list_units_needs_no_cell_and_gives_the_record_index_seed_and_places(world, capsys):
    sha = hashlib.sha256(world.request_path.read_bytes()).hexdigest()
    before = sorted(world.tmp.rglob("*"))
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", sha, "--data-root", str(DATA), "--list-units"])
    listed = json.loads(capsys.readouterr().out)
    assert code == 0 and sorted(world.tmp.rglob("*")) == before  # no cell, nothing written
    assert listed["frames_fps"] == 10 and listed["frames_per_unit"] == 300 and listed["request"]["sha256"] == sha
    first, second = listed["units"]
    assert (first["unit_id"], first["hazard_execution_index"], first["record_index"]) == (UNITS[0][1], 1, 1)
    assert first["seed"] == world.index[UNITS[0][1]]["seed"] and first["frames_fps"] == 10
    assert first["replay_v3_args"] == ["--record", f"data/stage31/records/{UNITS[0][1]}.json", "--execution", "1", "--seed", str(first["seed"])]
    assert first["cell"] == str(world.cells / UNITS[0][1]) and first["destination"] == str(world.root / UNITS[0][1])
    assert second["replay_v3_args"][0:2] == ["--record", f"data/site/records/{UNITS[1][1]}.json"]


def test_list_units_maps_the_ordinal_not_the_position(tmp_path, world):
    # a unit of a record with four hazards: k = 3 is execution 3, and a k with no hazard is refused
    world.add_unit(*UNITS[2])
    sha = world.write_request()
    listed = dbf.list_units(world.request_path, sha, data_root=DATA)
    assert [(u["hazard_execution_index"], u["record_index"]) for u in listed["units"]] == [(1, 1), (0, 0), (3, 3)]
    world.rows[2]["hazard_execution_index"] = 4
    with pytest.raises(dbf.DeliveryRefused, match="no hazard ordinal 4"):
        dbf.list_units(world.request_path, world.write_request(), data_root=DATA)


def test_list_units_refuses_a_unit_that_disagrees_with_its_record_and_a_wrong_sha(world, capsys):
    world.rows[1]["evidence_dir"] = "/somewhere/else"
    sha = world.write_request()
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", sha, "--data-root", str(DATA), "--list-units"])
    assert code == 2 and "evidence_dir of execution 0" in capsys.readouterr().err
    with pytest.raises(Refused, match="not the"):
        dbf.list_units(world.request_path, "0" * 64, data_root=DATA)


def test_list_units_and_dry_run_exclude_each_other(world):
    with pytest.raises(SystemExit) as exc:
        dbf.main(["--request-sha256", "0" * 64, "--dry-run", "--list-units"])
    assert exc.value.code == 2


# --- incremental delivery: ready units now, pending ones later, --units (V3a) ------------------------


@pytest.fixture
def three(world):
    """The world with a third unit in the request (record 3: four hazards, k = 3)."""
    world.add_unit(*UNITS[2])
    world.write_request()
    return world


A, B, C = (u[1] for u in UNITS)


def stamps(root):
    return {p: p.stat().st_mtime_ns for d in Path(root).iterdir() for p in d.iterdir()}


def test_ready_units_are_delivered_and_the_rest_are_listed_as_pending(three, capsys):
    three.cell(A)  # complete, accepted
    three.cell(B, accepted=False)
    path = three.cells / B / "launches.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "complete": False}))  # replay_launches still at it
    # C: no cell at all
    sha = hashlib.sha256(three.request_path.read_bytes()).hexdigest()
    code = dbf.main(["--request", str(three.request_path), "--request-sha256", sha, "--data-root", str(DATA)])
    err = capsys.readouterr().err
    assert code == 0  # pending is not an error
    assert listing(three.root) == [A] and len(listing(three.root / A)) == 302  # nothing at all for B and C
    assert f"PENDING: {B}: replay_launches has not finished the cell (5 of 5 launches so far)" in err
    assert f"PENDING: {C}: no launches.json yet: the cell has not been recorded" in err
    assert "3 units: 1 delivered, 2 pending" in err
    manifest = json.loads((three.cells / "delivery.json").read_text())
    assert (manifest["delivered"], manifest["pending"], manifest["refused"], manifest["not_selected"]) == ([A], [B, C], [], [])
    assert manifest["complete"] is False and manifest["exit_code"] == 0 and manifest["problems"] == []
    by_id = {e["unit_id"]: e for e in manifest["units"]}
    assert [by_id[u]["status"] for u in (A, B, C)] == ["delivered", "pending", "pending"]
    assert by_id[B]["pending_reason"] and by_id[B]["files"] is None and by_id[B]["mode"] is None
    assert by_id[A]["pending_reason"] is None and by_id[A]["checked_at"] == manifest["generated_at"]


def test_a_cell_whose_summary_is_not_final_yet_is_pending_even_with_an_accepted_launch(three):
    three.cell(A)
    path = three.cells / A / "launches.json"
    summary = json.loads(path.read_text())
    path.write_text(json.dumps({**summary, "complete": False, "exit_code": None}))  # the write after acceptance
    code, manifest = three.deliver()
    assert code == 0 and A in manifest["pending"] and not three.root.exists()


def test_a_later_run_adds_the_units_that_became_ready_and_leaves_delivered_files_alone(three):
    three.cell(A)
    code, first = three.deliver()
    assert code == 0 and first["delivered"] == [A] and first["pending"] == [B, C] and first["complete"] is False
    before = stamps(three.root)
    assert list(before) and all(p.parent.name == A for p in before)
    three.cell(B)  # recorded since
    three.cell(C, accepted=False)  # five launches, none matched: launches.json only
    code, second = three.deliver()
    assert code == 0 and second["delivered"] == [A, B, C] and second["pending"] == [] and second["complete"] is True
    assert second["without_accepted_launch"] == [C]
    assert {p: m for p, m in stamps(three.root).items() if p in before} == before  # A's files: not even touched
    states = {e["unit_id"]: e["states"] for e in second["units"]}
    assert states == {A: {"new": 0, "identical": 302}, B: {"new": 302, "identical": 0}, C: {"new": 1, "identical": 0}}
    assert listing(three.root / C) == ["launches.json"] and len(listing(three.root / B)) == 302
    third_code, third = three.deliver()  # and once more: nothing to do
    assert third_code == 0 and {e["unit_id"]: e["states"]["new"] for e in third["units"]} == {A: 0, B: 0, C: 0}


def test_a_later_run_still_refuses_a_delivered_file_whose_bytes_changed(three):
    three.cell(A)
    three.deliver()
    three.cell(B)
    (three.root / A / "frame_000010.png").write_bytes(b"changed on Lane D's side")
    problems = refusal(three)
    assert any(A in p and "frame_000010.png exists with different bytes" in p for p in problems)
    assert (three.root / A / "frame_000010.png").read_bytes() == b"changed on Lane D's side"  # never overwritten
    assert len(listing(three.root / B)) == 302  # the newly ready unit is still delivered
    assert three.last["delivered"] == [B] and three.last["refused"] == [A] and three.last["pending"] == [C]


def test_a_delivered_unit_whose_cell_vanishes_is_refused_not_quietly_pending(three):
    three.cell(A)
    three.deliver()
    shutil.rmtree(three.cells / A)
    problems = refusal(three)
    assert any(A in p and "not ready yet, but" in p and "already holds files" in p for p in problems), problems
    assert len(listing(three.root / A)) == 302  # left as it is


def test_a_wrong_cell_is_refused_even_while_it_is_still_being_recorded(three):
    three.cell(A, accepted=False)
    path = three.cells / A / "launches.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "complete": False}))
    replay_path = three.cells / A / "launch-3" / "replay.json"
    replay = json.loads(replay_path.read_text())
    replay["seed"] = 1  # a launch of another seed: no further launch makes it right
    replay_path.write_text(json.dumps(replay))
    assert any("seed is 1" in p for p in refusal(three))
    assert not three.root.exists()


def test_a_dry_run_in_a_partial_state_plans_the_ready_units_and_writes_nothing(three, capsys):
    three.cell(A)
    three.cell(B, accepted=False)
    before = sorted(three.tmp.rglob("*"))
    sha = hashlib.sha256(three.request_path.read_bytes()).hexdigest()
    code = dbf.main(["--request", str(three.request_path), "--request-sha256", sha, "--data-root", str(DATA), "--dry-run"])
    captured = capsys.readouterr()
    plan = json.loads(captured.out)
    assert code == 0 and sorted(three.tmp.rglob("*")) == before
    assert (plan["ready"], plan["pending"], plan["delivered"]) == ([A, B], [C], []) and plan["dry_run"] is True
    assert "ready (dry run)" in captured.err and f"PENDING: {C}" in captured.err


def test_units_limits_a_run_to_the_named_units_and_the_manifest_keeps_the_others(three):
    for unit in (A, B, C):
        three.cell(unit)
    code, manifest = three.deliver(units=[B])
    assert code == 0 and manifest["selected"] == [B] and manifest["delivered"] == [B]
    assert manifest["not_selected"] == [A, C] and listing(three.root) == [B] and manifest["complete"] is False
    assert [e["status"] for e in manifest["units"]] == ["not_selected", "delivered", "not_selected"]
    first_run_at = manifest["generated_at"]
    code, manifest = three.deliver(units=[A, C])  # a list; order of the request is kept
    assert manifest["selected"] == [A, C] and manifest["delivered"] == [A, B, C] and manifest["not_selected"] == []
    carried = {e["unit_id"]: e for e in manifest["units"]}[B]
    assert carried["carried_over"] is True and carried["status"] == "delivered" and carried["checked_at"] == first_run_at
    assert manifest["complete"] is True and listing(three.root) == sorted([A, B, C])
    assert json.loads((three.cells / "delivery.json").read_text())["delivered"] == [A, B, C]


def test_units_does_not_look_at_the_other_units_not_even_a_wrong_one(three):
    three.cell(A)
    three.cell(B, count=299)  # wrong, but not selected
    code, manifest = three.deliver(units=[A])
    assert code == 0 and manifest["delivered"] == [A] and manifest["refused"] == [] and manifest["not_selected"] == [B, C]
    assert three.deliver(units=[B])[0] == 3  # looked at, it is refused


def test_units_from_the_command_line_space_or_comma_separated_and_unknown_names_refused(three, capsys):
    for unit in (A, B, C):
        three.cell(unit)
    sha = hashlib.sha256(three.request_path.read_bytes()).hexdigest()
    base = ["--request", str(three.request_path), "--request-sha256", sha, "--data-root", str(DATA)]
    assert dbf.main([*base, "--units", A, B, "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["selected"] == [A, B]
    assert dbf.main([*base, "--units", f"{A},{C}", "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["selected"] == [A, C]
    assert dbf.main([*base, "--units", A, "--units", C, "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["selected"] == [A, C]
    assert dbf.main([*base, "--units", A, "s31-notinthere"]) == 2  # the whole run is refused, A included
    assert "--units names ['s31-notinthere'], which the request does not have" in capsys.readouterr().err
    assert not three.root.exists() and not (three.cells / "delivery.json").exists()


def test_a_manifest_of_another_request_is_not_carried_over(three):
    for unit in (A, B, C):
        three.cell(unit)
    three.deliver(units=[B])
    three.request_path.write_text(json.dumps({**json.loads(three.request_path.read_text()), "note": "another file"}))
    _code, manifest = three.deliver(units=[A])  # the same units in another request file: another sha256
    by_id = {e["unit_id"]: e for e in manifest["units"]}
    assert by_id[B]["status"] == "not_selected" and "carried_over" not in by_id[B]


def test_list_units_takes_units_too(three):
    sha = hashlib.sha256(three.request_path.read_bytes()).hexdigest()
    listed = dbf.list_units(three.request_path, sha, data_root=DATA, units=[C, A])
    assert [u["unit_id"] for u in listed["units"]] == [A, C]
    with pytest.raises(dbf.DeliveryRefused, match="does not have"):
        dbf.list_units(three.request_path, sha, data_root=DATA, units=["nope"])


# --- a write that fails, and the exit codes -----------------------------------------------------------


def test_a_failed_write_is_exit_4_with_the_manifest_saying_which_unit_and_a_rerun_completes_it(world, monkeypatch, capsys):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    real, calls = shutil.copyfile, []

    def failing(src, dst, *a, **k):
        calls.append(dst)
        if len(calls) == 5:
            raise OSError(28, "No space left on device")
        return real(src, dst, *a, **k)

    monkeypatch.setattr(shutil, "copyfile", failing)
    sha = hashlib.sha256(world.request_path.read_bytes()).hexdigest()
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", sha, "--data-root", str(DATA)])
    assert code == 4 and "INCOMPLETE" in capsys.readouterr().err
    manifest = json.loads((world.cells / "delivery.json").read_text())
    assert manifest["complete"] is False and manifest["exit_code"] == 4
    assert [u["verified"] for u in manifest["units"]] == [False, True]
    assert any(UNITS[0][1] in p and "No space left" in p for p in manifest["problems"])
    assert listing(world.root / UNITS[0][1]) == [f"frame_{n:06d}.png" for n in range(4)]  # no .part left behind
    monkeypatch.setattr(shutil, "copyfile", real)
    code = dbf.main(["--request", str(world.request_path), "--request-sha256", sha, "--data-root", str(DATA)])
    assert code == 0 and len(listing(world.root / UNITS[0][1])) == 302
    assert json.loads((world.cells / "delivery.json").read_text())["complete"] is True


def test_launches_json_is_written_last_so_its_presence_marks_a_whole_unit(world):
    world.cell(UNITS[0][1])
    world.cell(UNITS[1][1])
    _code, plan = world.deliver(dry_run=True)
    unit = dbf.plan_unit(
        dbf.Unit(UNITS[0][1], "stage31", world.index[UNITS[0][1]]["row"]["task_id"], 1,
                 world.rows[0]["evidence_dir"], world.rows[0]["job_sha256"], world.rows[0]["archived_outcome_code"]),
        dbf.parse_frame_spec({"capture": CAPTURE_TEXT}), data_root=DATA, source_root=world.cells,
    )  # fmt: skip
    assert unit.status == "ready" and [a.name for a in unit.artifacts][-2:] == ["frames.sha256", "launches.json"] and plan["units"][0]["files"]["total"] == 302


def test_help_documents_every_exit_code_and_has_no_destination_option(capsys):
    with pytest.raises(SystemExit) as exc:
        dbf.main(["--help"])
    assert exc.value.code == 0
    text = capsys.readouterr().out
    for code, word in (("0", "done"), ("2", "refused for the whole run"), ("3", "at least one unit is refused"), ("4", "incomplete")):
        assert f"  {code}  {word}" in text
    assert "--dry-run" in text and "--request-sha256" in text and "--units UNIT_ID" in text
    assert "--dest" not in text and "--out" not in text  # Lane D's tree is the constant, not an option
    with pytest.raises(SystemExit):
        dbf.main([])  # the sha256 is required


# --- the real request (read only; skipped where Lane D's file is not) ----------------------------------

REAL_REQUEST = Path("/mnt/cold/scenelab-isarc27/human/blind-v2/video_request.json")
REAL_REQUEST_SHA256_PREFIX = "a27d8805ae5751694b23"


def test_the_real_request_reads_as_18_units_whose_hazard_ordinals_map_to_hazard_executions():
    if not REAL_REQUEST.is_file():
        pytest.skip(f"{REAL_REQUEST} is not on this machine")
    sha = hashlib.sha256(REAL_REQUEST.read_bytes()).hexdigest()
    assert sha.startswith(REAL_REQUEST_SHA256_PREFIX)
    spec, units, info = dbf.read_request(REAL_REQUEST, sha)
    assert (spec.size, spec.fps, spec.seconds, spec.count) == ((1280, 720), 10, 30, 300) and len(units) == 18
    assert info["sha256"] == sha
    listed = dbf.list_units(REAL_REQUEST, sha, data_root=DATA)["units"]  # the real destination is only named
    assert [u["record_index"] for u in listed] == [u.k for u in units]  # all 18: hazards come first
    assert all(u["destination"].startswith("/mnt/cold/scenelab-isarc27/human/blind-v2/frames/s31-") for u in listed)
    for unit in units:
        record = record_of(unit.family, unit.unit_id)
        index = dbf.hazard_record_index(record, unit.k)
        execution = record["executions"][index]
        assert execution["purpose"] == "hazard" and execution["evidence_dir"] == unit.evidence_dir
        assert (execution["verification"] or {}).get("outcome_code") == unit.outcome_code
    with pytest.raises(Refused, match="not the"):
        dbf.read_request(REAL_REQUEST, "0" * 64)


def test_the_real_request_dry_run_without_cells_has_all_18_units_pending_and_writes_nothing(tmp_path, monkeypatch):
    if not REAL_REQUEST.is_file():
        pytest.skip(f"{REAL_REQUEST} is not on this machine")
    video = tmp_path / "video"
    (video / "raw").mkdir(parents=True)
    monkeypatch.setattr(preflight, "VIDEO_ROOT", str(video))
    monkeypatch.setattr(dbf, "BLIND_FRAMES_ROOT", tmp_path / "blind-v2" / "frames")
    (tmp_path / "blind-v2").mkdir()
    sha = hashlib.sha256(REAL_REQUEST.read_bytes()).hexdigest()
    code, plan = dbf.deliver(REAL_REQUEST, sha, dry_run=True)
    assert code == 0 and len(plan["pending"]) == 18 and plan["delivered"] == plan["ready"] == plan["refused"] == []
    assert all("no launches.json yet" in e["pending_reason"] for e in plan["units"]) and plan["complete"] is False
    assert sorted(p.name for p in (tmp_path / "blind-v2").iterdir()) == [] and list((video / "raw").iterdir()) == []
