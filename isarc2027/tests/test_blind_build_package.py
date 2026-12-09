import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image

from study.blind.build_package import FramesError, pick_evenly, pipe_frame_name, replay_frames
from study.blind.package import FRAME_NAME


def test_pipe_frame_names_are_neutral_and_valid():
    for camera in ("chase", "interior_fixed", "exterior_fixed"):
        name = pipe_frame_name(f"{camera}_k2")
        assert FRAME_NAME.fullmatch(name + ".png") and "fixed" not in name and "chase" not in name


def test_pick_evenly_takes_first_and_last():
    assert pick_evenly(301) == [0, 43, 86, 129, 171, 214, 257, 300]
    assert pick_evenly(8) == list(range(8))
    with pytest.raises(FramesError):
        pick_evenly(7)


def _delivery(root: Path, n=20, used_match=True, tamper=False) -> Path:
    root.mkdir()
    lines = []
    for i in range(n):
        path = root / f"frame_{i:06d}.png"
        Image.new("RGB", (8, 8), (i, 0, 0)).save(path)
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    (root / "frames.sha256").write_text("\n".join(lines) + "\n")
    launches = [{"launch": 1, "exit": 3, "match": False}, {"launch": 2, "exit": 0, "match": used_match}]
    (root / "launches.json").write_text(json.dumps({"launches": launches, "accepted_launch": 2, "exit_code": 0}))
    if tamper:
        Image.new("RGB", (8, 8), (255, 255, 255)).save(root / "frame_000019.png")
    return root


def test_replay_frames_picks_eight_checked_frames(tmp_path):
    picked = replay_frames(_delivery(tmp_path / "u"), min_frames=8)
    assert list(picked) == [f"view_k{k}" for k in range(8)]
    # frame 0 is the renderer's warm-up frame, drawn before the scene lighting is applied
    assert picked["view_k0"].name == "frame_000001.png"
    assert picked["view_k7"].name == "frame_000019.png"


def test_replay_frames_rejects_a_mismatched_launch(tmp_path):
    with pytest.raises(FramesError, match="matches the archive"):
        replay_frames(_delivery(tmp_path / "u", used_match=False), min_frames=8)


def test_replay_frames_rejects_a_changed_frame(tmp_path):
    with pytest.raises(FramesError, match="sha256"):
        replay_frames(_delivery(tmp_path / "u", tamper=True), min_frames=8)


def test_a_short_delivery_is_rejected(tmp_path):
    with pytest.raises(FramesError, match="fewer than"):
        replay_frames(_delivery(tmp_path / "u"))  # 20 frames, not a full 30 s at 10 fps


def test_frames_are_ordered_by_number_not_by_name(tmp_path):
    root = tmp_path / "u"
    root.mkdir()
    lines = []
    for i in range(12):
        path = root / f"frame_{i}.png"  # not zero-padded: name order would put 10 before 2
        Image.new("RGB", (8, 8), (i, 0, 0)).save(path)
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    (root / "frames.sha256").write_text("\n".join(lines) + "\n")
    (root / "launches.json").write_text(
        json.dumps({"launches": [{"launch": 1, "exit": 0, "match": True}], "accepted_launch": 1,
                    "exit_code": 0}))
    picked = replay_frames(root, min_frames=8)
    assert picked["view_k0"].name == "frame_1.png" and picked["view_k7"].name == "frame_11.png"


def test_an_accepted_launch_that_is_not_the_first_match_is_rejected(tmp_path):
    root = _delivery(tmp_path / "u")
    rows = [{"launch": 1, "exit": 0, "match": True}, {"launch": 2, "exit": 0, "match": True}]
    (root / "launches.json").write_text(json.dumps({"launches": rows, "accepted_launch": 2, "exit_code": 0}))
    with pytest.raises(FramesError, match="accepted launch"):
        replay_frames(root, min_frames=8)


def test_a_cell_that_did_not_exit_0_is_rejected(tmp_path):
    root = _delivery(tmp_path / "u")
    summary = json.loads((root / "launches.json").read_text())
    (root / "launches.json").write_text(json.dumps({**summary, "exit_code": 1}))
    with pytest.raises(FramesError, match="exit_code 1"):
        replay_frames(root, min_frames=8)
