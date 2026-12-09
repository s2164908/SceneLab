"""Violation-time frames (03 §5.2, §6.1, §6.2; HANDOFF §7 "Ranker inputs fixed", point 2): stream A's beauty frames
bracket a violation between the canonical times, labelled with their own time; probe passes are never served; the
restricted cells still see t = 0 only, fail-closed; the MA vision critic gets at most four such frames beside the nine
canonical ones.  A fake capture on disk stands in for Unity's (no Unity, no model)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from scenelab.contracts.v2.capture import RULE, capture_profile
from scenelab.contracts.v2.gates import GateReport, GateResult
from scenelab.runs_v2.ma_roles import VISION_CANONICAL_FRAMES, VISION_VIOLATION_FRAMES
from scenelab.runs_v2.scheduler import Candidate
from scenelab.runs_v2.single_agent import (
    MAX_FRAMES,
    critic_bundle,
    frame_shown,
    violation_frames,
)
from scenelab.runs_v2.unity_exec import BEAUTY_KINDS, EPISODE_DIR, RunEvidence, bracket
from tests.runs_v2.test_ma_roles import BASE, GOAL, Recorder, _roles

CAMERAS = ("chase", "doorway_fixed", "room_fixed")
PERIOD = 0.5


def write_capture(root: Path, cid: UUID, *, beauty: bool = True) -> Path:
    """A capture as EpisodeCapture writes it: nine canonical triplets (PNG named by camera and time), their probe
    passes, stream A's 61 probe samples and, unless ``beauty`` is off (a capture from before the beauty stream), its
    61 beauty frames, and stream B's 31 probe samples.  Every image's bytes name its kind, camera and time."""
    capture = root / str(cid) / "job" / EPISODE_DIR / "capture"
    samples: list[dict[str, Any]] = []

    def add(kind: str, camera: str, t: float, file: str, width: int, height: int) -> None:
        (capture / file).parent.mkdir(parents=True, exist_ok=True)
        (capture / file).write_bytes(f"{kind}|{camera}|{t:g}".encode())
        samples.append(
            {
                "kind": kind,
                "camera": camera,
                "step": round(t / 0.02),
                "t": t,
                "file": file,
                "width": width,
                "height": height,
            }
        )

    for t in (0.0, 10.0, 20.0):
        for camera in CAMERAS:
            stem = f"canonical/{camera}_t{int(t):02d}"
            add("canonical", camera, t, stem + ".png", 1280, 720)
            add("canonical_probe", camera, t, stem + "_probe.png", 1280, 720)
    for k in range(61):
        add("probe_a", "chase", k * PERIOD, f"probe_a/{round(k * PERIOD / 0.02):04d}.png", 640, 360)
        if beauty:
            add(
                "beauty_a",
                "chase",
                k * PERIOD,
                f"beauty_a/{round(k * PERIOD / 0.02):04d}.png",
                640,
                360,
            )
    for k in range(31):
        add("probe_b", "doorway_fixed", float(k), f"probe_b/{k * 50:04d}.png", 1280, 720)
    (capture / "frames.json").write_text(json.dumps({"samples": samples, "problems": []}))
    return capture


@pytest.fixture
def store(tmp_path: Path) -> tuple[RunEvidence, UUID]:
    cid = uuid.uuid4()
    write_capture(tmp_path, cid)
    return RunEvidence(tmp_path), cid


def labels(frames: list[tuple[str, bytes, dict[str, Any]]]) -> list[str]:
    return [label for label, _, _ in frames]


# --- the capture contract ---------------------------------------------------------------------------------------
def test_stream_a_carries_beauty_frames_on_its_own_period() -> None:
    a, b = capture_profile(GOAL).streams
    assert (a.name, a.beauty, b.name, b.beauty) == ("A", True, "B", False)
    stream_a = RULE["stream_a"]
    assert isinstance(stream_a, dict) and stream_a["beauty"] is True
    # FB4's thinning of stream A thins them too
    assert list(BEAUTY_KINDS) == ["beauty_a"]
    assert BEAUTY_KINDS["beauty_a"] == ("A", stream_a["period_s"])


# --- serving: RunEvidence.frames ----------------------------------------------------------------------------------
def test_without_times_only_the_canonical_frames_are_served(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    frames = evidence.frames(cid, None, None)
    assert len(frames) == 9 and all(png.startswith(b"canonical|") for _, png, _ in frames)
    assert all(set(meta) == {"camera", "t_s", "width", "height"} for _, _, meta in frames)


def test_a_time_between_samples_gets_the_two_beauty_frames_around_it(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    frames = evidence.frames(cid, None, [6.2])
    assert labels(frames) == [
        "chase_t6",
        "chase_t6.5",
    ]  # each frame's own time, never the time asked for
    assert [png for _, png, _ in frames] == [b"beauty_a|chase|6", b"beauty_a|chase|6.5"]
    assert frames[0][2] == {
        "camera": "chase",
        "t_s": 6.0,
        "width": 640,
        "height": 360,
        "stream": "A",
        "requested_t_s": [6.2],
    }


def test_a_time_on_a_sample_gets_that_sample_and_the_next(store: tuple[RunEvidence, UUID]) -> None:
    evidence, cid = store
    assert labels(evidence.frames(cid, None, [6.5])) == ["chase_t6.5", "chase_t7"]


def test_a_bracketing_sample_on_a_canonical_time_is_the_canonical_frame(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    frames = evidence.frames(cid, None, [9.8])
    assert labels(frames) == ["chase_t9.5", "chase_t10"]
    canonical = frames[1]
    assert canonical[1] == b"canonical|chase|10" and canonical[2]["width"] == 1280
    assert "stream" not in canonical[2] and canonical[2]["requested_t_s"] == [9.8]


def test_a_time_on_the_canonical_schedule_gets_that_times_canonical_frames(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    frames = evidence.frames(cid, None, [10.0])
    assert labels(frames) == ["chase_t10", "doorway_fixed_t10", "room_fixed_t10"]
    assert all(
        "requested_t_s" not in meta for _, _, meta in frames
    )  # the ranker's fixed set, as before
    assert labels(evidence.frames(cid, list(CAMERAS), [0.0, 10.0, 20.0])) == [
        f"{c}_t{t}" for t in (0, 10, 20) for c in CAMERAS
    ]


@pytest.mark.parametrize(
    ("t", "expected"),
    [
        (30.2, ["chase_t30"]),  # the episode's last sample; nothing after it
        (31.0, []),  # more than one period after the last sample
        (-0.3, ["chase_t0"]),  # the pre-roll's last 0.5 s: the first sample, which is canonical
        (-1.98, []),  # deep in the pre-roll: nothing was captured within a period
    ],
)
def test_frames_are_served_only_within_one_period(
    store: tuple[RunEvidence, UUID], t: float, expected: list[str]
) -> None:
    evidence, cid = store
    assert labels(evidence.frames(cid, None, [t])) == expected


def test_a_frame_shared_by_two_times_is_served_once_with_both(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    frames = evidence.frames(cid, None, [6.2, 6.4])
    assert labels(frames) == ["chase_t6", "chase_t6.5"]
    assert [meta["requested_t_s"] for _, _, meta in frames] == [[6.2, 6.4], [6.2, 6.4]]


def test_probe_passes_are_never_served(store: tuple[RunEvidence, UUID]) -> None:
    evidence, cid = store
    times = [k * 0.37 for k in range(-3, 85)]
    served = evidence.frames(cid, None, times) + evidence.frames(cid, None, None)
    assert served and not any(b"probe" in png for _, png, _ in served)


def test_a_capture_without_beauty_frames_serves_nothing_between_canonical_times(
    tmp_path: Path,
) -> None:
    cid = uuid.uuid4()
    write_capture(tmp_path, cid, beauty=False)
    evidence = RunEvidence(tmp_path)
    assert evidence.frames(cid, None, [6.2]) == []
    assert evidence.frames(cid, None, [9.8]) == []  # brackets come from the beauty stream only
    assert len(evidence.frames(cid, None, [10.0])) == 3


def test_the_camera_filter_and_missing_files_apply(tmp_path: Path) -> None:
    cid = uuid.uuid4()
    capture = write_capture(tmp_path, cid)
    evidence = RunEvidence(tmp_path)
    assert evidence.frames(cid, ["room_fixed"], [6.2]) == []
    (capture / "beauty_a" / "0325.png").unlink()  # t = 6.5
    assert labels(evidence.frames(cid, None, [6.2])) == ["chase_t6"]


def test_the_bracket_rule() -> None:
    samples = [{"t": k * PERIOD} for k in range(5)]
    assert [s["t"] for s in bracket(samples, 0.7, PERIOD)] == [0.5, 1.0]
    assert [s["t"] for s in bracket(samples, 1.0, PERIOD)] == [1.0, 1.5]
    assert [s["t"] for s in bracket(samples, 2.4, PERIOD)] == [2.0]
    assert bracket([{"t": 0.0}, {"t": 2.0}], 1.0, PERIOD) == []  # a gap wider than a period


# --- the critic bundle and the cell filters ---------------------------------------------------------------------
def _report(cid: UUID, failures: list[tuple[str, str, float | None]]) -> GateReport:
    """Every gate passes except ``failures`` (gate, kind, t_first)."""
    results = [
        GateResult(gate="OB-ROBOT", kind="obligation_t0", hard=True, passed=True),
        GateResult(gate="OB-MOVE", kind="obligation_dynamic", hard=True, passed=True),
    ]
    results += [
        GateResult(gate=gate, kind=kind, hard=True, passed=False, t_first_s=t)  # type: ignore[arg-type]
        for gate, kind, t in failures
    ]
    return GateReport(
        candidate_id=cid,
        spec_sha256=BASE.sha256(),
        episode_seed=0,
        built=True,
        worker_seconds=120.0,
        results=results,
    )


def _candidate(cid: UUID, failures: list[tuple[str, str, float | None]]) -> Candidate:
    return Candidate(cid, BASE, BASE.sha256(), cid, None, "root", 0, report=_report(cid, failures))


def _images(blocks: list[dict[str, Any]]) -> list[str]:
    return [
        b["text"].split()[1]
        for b in blocks
        if b["type"] == "text" and b["text"].startswith("Image: ")
    ]


def _note(blocks: list[dict[str, Any]]) -> dict[str, Any] | None:
    for b in blocks:
        if b["type"] == "text" and b["text"].startswith('{"violation_frames"'):
            note: dict[str, Any] = json.loads(b["text"])["violation_frames"]
            return note
    return None


FAILURES: list[tuple[str, str, float | None]] = [
    ("H.static_penetration", "static", 0.0),
    ("H.dyn_stuck", "dynamic", 6.2),
    ("H.dyn_robot_penetration", "dynamic", 13.84),
]


@pytest.mark.parametrize("cell", ["MA", "S*-struct"])
def test_the_bundle_brackets_each_visible_violation(
    store: tuple[RunEvidence, UUID], cell: str
) -> None:
    evidence, cid = store
    blocks = critic_bundle(_candidate(cid, FAILURES), cell, evidence=evidence)  # type: ignore[arg-type]
    assert _images(blocks) == [
        "chase_t0",
        "doorway_fixed_t0",
        "room_fixed_t0",
        "chase_t6",
        "chase_t6.5",
        "chase_t13.5",
        "chase_t14",
    ]
    assert _note(blocks) is None


@pytest.mark.parametrize("cell", ["MA-static", "MA-verdict"])
def test_the_restricted_cells_still_see_t0_only(store: tuple[RunEvidence, UUID], cell: str) -> None:
    evidence, cid = store
    blocks = critic_bundle(_candidate(cid, FAILURES), cell, evidence=evidence)  # type: ignore[arg-type]
    assert _images(blocks) == ["chase_t0", "doorway_fixed_t0", "room_fixed_t0"]
    assert not any(b["type"] == "text" and "6.2" in b["text"] for b in blocks)


@pytest.mark.parametrize(
    ("cell", "meta", "shown"),
    [
        ("MA-verdict", {"t_s": 0.0}, True),
        ("MA-verdict", {"t_s": 0.0, "stream": "A"}, False),  # MA-verdict sees canonical frames only
        ("MA-static", {"t_s": 0.0, "stream": "A"}, True),  # the t = 0 probe stream
        ("MA-static", {"t_s": 6.0, "stream": "A"}, False),
        ("MA-static", {"t_s": 0.0, "stream": "Z"}, False),  # unknown stream: hidden
        ("MA-static", {}, False),  # no time: hidden
        ("MA-verdict", {"t_s": "0"}, False),
        ("MA", {}, True),
    ],
)
def test_a_served_frame_is_filtered_by_its_own_time_and_fails_closed(
    cell: str, meta: dict[str, Any], shown: bool
) -> None:
    assert frame_shown(cell, meta) is shown  # type: ignore[arg-type]


def test_a_store_that_serves_a_later_frame_for_t0_is_caught() -> None:
    """The filter reads the served frame's time, not the time asked for."""

    class Leaky:
        def frames(
            self, cid: UUID, cameras: Any, times: Any
        ) -> list[tuple[str, bytes, dict[str, Any]]]:
            return [("chase_t0", b"x", {"camera": "chase", "t_s": 6.0})]

    frames, missing = violation_frames(Leaky(), uuid.uuid4(), "MA-static", [0.0])  # type: ignore[arg-type]
    assert frames == [] and missing == [0.0]


def test_a_violation_with_no_frame_is_said_so(store: tuple[RunEvidence, UUID]) -> None:
    evidence, cid = store
    cand = _candidate(cid, [("H.dyn_stuck", "dynamic", 31.0), ("H.dyn_tipover", "dynamic", 6.2)])
    blocks = critic_bundle(cand, "MA", evidence=evidence)
    assert _images(blocks) == ["chase_t6", "chase_t6.5"]
    assert _note(blocks) == {
        "none_captured_near_t_s": [31.0],
        "over_the_frame_cap_t_s": [],
        "frame_cap": MAX_FRAMES,
    }


def test_the_frame_cap_holds_and_what_it_cut_is_said(store: tuple[RunEvidence, UUID]) -> None:
    evidence, cid = store
    failures = [(f"H.dyn_g{k}", "dynamic", 1.2 + 2 * k) for k in range(6)]
    blocks = critic_bundle(_candidate(cid, failures), "MA", evidence=evidence)
    assert len(_images(blocks)) == MAX_FRAMES
    note = _note(blocks)
    assert note is not None and note["none_captured_near_t_s"] == []
    assert note["over_the_frame_cap_t_s"] == [11.2]  # 9.2 keeps chase_t9, the ninth frame


# --- the MA vision critic ---------------------------------------------------------------------------------------
def _vision_images(cell: str, evidence: RunEvidence, cand: Candidate) -> list[str]:
    rec = Recorder()
    _roles(rec, cell, evidence=evidence, vision=True).critique([cand])
    (call,) = [c for c in rec.calls if c.role == "vision_critic"]
    assert sum(b["type"] == "image" for b in call.blocks) == len(_images(call.blocks))
    return _images(call.blocks)


def test_the_vision_critic_sees_the_canonical_frames_and_the_earliest_violations_frames(
    store: tuple[RunEvidence, UUID],
) -> None:
    evidence, cid = store
    canonical = labels(evidence.frames(cid, None, None))
    failures = [*FAILURES, ("H.dyn_tipover", "dynamic", 9.8), ("H.dyn_lpi", "dynamic", 21.1)]
    images = _vision_images("MA", evidence, _candidate(cid, failures))
    # 6.2, 9.8, 13.84 and 21.1 bracket seven new frames (chase_t10 is already there); the cap keeps the earliest four
    assert images == [*canonical, "chase_t6", "chase_t6.5", "chase_t9.5", "chase_t13.5"]
    assert len(images) == VISION_CANONICAL_FRAMES + VISION_VIOLATION_FRAMES


@pytest.mark.parametrize("cell", ["MA-static", "MA-verdict"])
def test_the_restricted_vision_critics_are_unchanged(
    store: tuple[RunEvidence, UUID], cell: str
) -> None:
    evidence, cid = store
    images = _vision_images(cell, evidence, _candidate(cid, FAILURES))
    assert images == ["chase_t0", "doorway_fixed_t0", "room_fixed_t0"]
