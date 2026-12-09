"""The stage 3 cells' Unity executor and evidence, without Unity: a fake suite copies a recorded real
episode (``artifacts/telemetry-v2-r3/street_yard``) into the job directory, and the worker lock is a
no-op, so the executor's verifier wiring, the run directory and the summaries are tested offline."""

from __future__ import annotations

import json
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from PIL import Image

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.unity_exec import (
    RunEvidence,
    UnityV2Executor,
    _canonical_complete,
    summarise_column,
)

REPO = Path(__file__).resolve().parents[2]
RECORDED = REPO / "artifacts" / "telemetry-v2-r3" / "street_yard"
SPEC = SceneSpec.model_validate_json(
    (REPO / "fixtures/v2/scenes/street_yard_canonical.json").read_bytes()
)
GOAL = GoalSpec.model_validate_json(
    (REPO / "fixtures/v2/goals/street_yard_canonical.json").read_bytes()
)
CAT_PATH = REPO / "fixtures/v2/catalogues/street_yard_dev.json"
CAT = Catalogue.model_validate_json(CAT_PATH.read_bytes())


class Hold:
    rc = 0


def no_lock(held: list[tuple[str, str]]) -> Any:
    @contextmanager
    def lock(lane: str, purpose: str) -> Any:
        held.append((lane, purpose))
        yield Hold()

    return lock


def recorded_suite(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
    assert (
        GoalSpec.model_validate_json(goal.read_bytes()) == GOAL
    )  # the suite stages its capture profile
    out.mkdir(parents=True)
    shutil.copy(RECORDED / "summary.json", out / "summary.json")
    shutil.copytree(RECORDED / "episode", out / "first_in_session")
    (out / "editmode.log").write_text("EditMode: 50 passed\n")
    return 0


def executor(tmp_path: Path, suite: Any, held: list[tuple[str, str]]) -> UnityV2Executor:
    ticks = iter([100.0, 217.5])
    return UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_suite=suite,
        lock=no_lock(held),
        clock=lambda: next(ticks),
    )


def test_an_executed_candidate_is_verified_into_a_gate_report(tmp_path: Path) -> None:
    held: list[tuple[str, str]] = []
    cid = uuid4()
    report = executor(tmp_path, recorded_suite, held)(SPEC, cid)
    assert report.built and report.results and report.worker_seconds == 117.5
    assert report.candidate_id == cid and report.spec_sha256 == SPEC.sha256()
    assert {r.gate for r in report.results} >= {"H.editmode_tests", "H.dyn_arrival"}
    base = tmp_path / "candidates" / str(cid)
    assert SceneSpec.model_validate_json((base / "spec.json").read_bytes()) == SPEC
    stored = GateReport.model_validate_json((base / "gate_report.json").read_bytes())
    assert stored == report
    assert held == [("s3-dev", f"candidate-{str(cid)[:8]}")]  # every job runs under the lock


def test_a_candidate_that_did_not_build_is_an_unbuilt_report_not_an_error(tmp_path: Path) -> None:
    def broken(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
        out.mkdir(parents=True)
        (out / "summary.json").write_text(json.dumps({"build_success": False, "passed": False}))
        return 1

    report = executor(tmp_path, broken, [])(SPEC, uuid4())
    assert not report.built and not report.results and report.compile_errors
    assert report.hard_failures() == [] and not report.dvc_valid()


def test_the_evidence_summarises_the_episode_deterministically(tmp_path: Path) -> None:
    cid = uuid4()
    executor(tmp_path, recorded_suite, [])(SPEC, cid)
    evidence = RunEvidence(tmp_path / "candidates")
    first = evidence.telemetry_summary(cid, None, None, 0)
    assert first == RunEvidence(tmp_path / "candidates").telemetry_summary(cid, None, None, 0)
    robot = first["robots"]["hum_0"]  # the street yard's one robot is the humanoid
    assert robot["rows"] == 1501 and robot["columns"]["speed_m_s"]["max"] > 0
    window = evidence.telemetry_summary(cid, ["speed_m_s"], [0.0, 5.0], 10)
    rows = window["robots"]["hum_0"]["raw_rows"]
    assert 1 <= len(rows) <= 10 and all(r["t"] <= 5.0 for r in rows)
    assert (
        evidence.frames(cid, None, None) == []  # the recorded episode has no capture
        and "no capture" in evidence.mask_stats(cid, "x")["error"]
    )
    assert "50 passed" in evidence.logs(cid, "editmode") and "no playmode" in evidence.logs(
        cid, "playmode"
    )
    assert "unknown" in evidence.logs(cid, "secrets")


def test_column_summary() -> None:
    rows = [{"t": t * 0.5, "v": v} for t, v in enumerate([3.0, 1.0, 2.0, 1.0, 5.0])]
    s = summarise_column(rows, "v")
    assert s is not None and (s["min"], s["max"], s["mean"], s["p50"]) == (1.0, 5.0, 2.4, 2.0)
    assert (s["t_min_s"], s["t_max_s"], s["samples"]) == (0.5, 2.0, 5)
    assert summarise_column([{"t": 0.0, "v": None}], "v") is None


IDENTITY = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def captured_suite(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
    """The recorded episode plus a capture of nine canonical triplets and two stream-A probes."""
    recorded_suite(spec, catalogue, goal, out)
    capture = out / "first_in_session" / "capture"
    samples = []
    for t in (0.0, 10.0, 20.0):
        for camera in ("yard_fixed", "gate_fixed", "chase"):
            stem = f"canonical/{camera}_t{int(t):02d}"
            samples.append(
                {
                    "kind": "canonical",
                    "camera": camera,
                    "t": t,
                    "file": stem + ".png",
                    "exr": stem + ".exr",
                    "mask": stem + "_mask.png",
                    "width": 4,
                    "height": 2,
                    "world_to_camera": IDENTITY,
                    "projection": IDENTITY,
                }
            )
            (capture / stem).parent.mkdir(parents=True, exist_ok=True)
            (capture / f"{stem}.png").write_bytes(f"png {camera} {t}".encode())
            (capture / f"{stem}.exr").write_bytes(b"exr")
            labels = np.array([[0, 2, 2, 1], [2, 2, 1, 1]], dtype=np.uint8)  # none, floor, robot
            Image.fromarray(labels, mode="L").save(capture / f"{stem}_mask.png")
    for step in (0, 25):
        name = f"probe_a/{step:04d}.png"
        samples.append(
            {
                "kind": "probe_a",
                "camera": "chase",
                "t": step * 0.02,
                "file": name,
                "width": 640,
                "height": 360,
            }
        )
        (capture / name).parent.mkdir(parents=True, exist_ok=True)
        (capture / name).write_bytes(b"probe")
    (capture / "frames.json").write_text(
        json.dumps({"samples": samples, "problems": [], "mask_labels": MASK_LABELS})
    )
    return 0


def test_the_canonical_frames_are_served_with_time_labels_and_complete_the_build_facts(
    tmp_path: Path,
) -> None:
    cid = uuid4()
    report = executor(tmp_path, captured_suite, [])(SPEC, cid)
    frames_gate = {r.gate: r for r in report.results}.get("H.frames_complete")
    if frames_gate is not None:
        assert frames_gate.passed
    evidence = RunEvidence(tmp_path / "candidates")
    frames = evidence.frames(cid, None, None)
    assert [label for label, _, _ in frames][:3] == ["chase_t0", "gate_fixed_t0", "yard_fixed_t0"]
    assert len(frames) == 9  # the canonical frames only; the probes are the verifier's
    assert frames[0][1] == b"png chase 0.0" and frames[0][2]["t_s"] == 0.0
    late = evidence.frames(cid, ["chase"], [10.0, 20.0])
    assert [label for label, _, _ in late] == ["chase_t10", "chase_t20"]
    stats = evidence.mask_stats(cid, "chase_t10")
    assert stats["labels"]["floor"]["pixels"] == 4 and stats["labels"]["robot"]["bbox"] == [
        2,
        0,
        3,
        1,
    ]
    assert stats["robot"] == {"visible": True, "pixels": 3, "touches_border": True}
    assert "no canonical frame" in evidence.mask_stats(cid, "chase_t5")["error"]


def test_a_capture_missing_a_mask_is_not_complete(tmp_path: Path) -> None:
    def no_mask(spec: Path, catalogue: Path, goal: Path, out: Path) -> int:
        captured_suite(spec, catalogue, goal, out)
        (out / "first_in_session" / "capture" / "canonical" / "chase_t10_mask.png").unlink()
        return 0

    assert _canonical_complete(tmp_path / "missing" / "frames.json") is False
    executor(tmp_path, no_mask, [])(SPEC, cid := uuid4())
    index = (
        tmp_path / "candidates" / str(cid) / "job" / "first_in_session" / "capture" / "frames.json"
    )
    assert _canonical_complete(index) is False
    (index.parent / "canonical" / "chase_t10_mask.png").write_bytes(b"mask")
    assert _canonical_complete(index) is True


# --- replays with the seeds' episode inputs (05 §13) ---------------------------------------------------
TEMPLATE = "e" * 64


def recorded_replay_suite(
    spec: Path, catalogue: Path, goal: Path, out: Path, seeds: Any, dm1a_promoted: bool
) -> int:
    """``--seeds ... --episode-inputs v2``: per seed, the recorded episode with that seed in its trace
    header and the inputs the suite gives it (its copy, and the receipt's ``episode_inputs`` block)."""
    from scenelab.contracts.v2.episode import make_episode_inputs_v2
    from scenelab.runs_v2.record import as_built
    from tests.runs_v2.support import unity_receipt

    # the suite pins the template's hash into the spec before it builds; the inputs carry that spec's hash
    scene = as_built(SceneSpec.model_validate_json(spec.read_bytes()), TEMPLATE)
    out.mkdir(parents=True)
    summary = json.loads((RECORDED / "summary.json").read_text()) | {"template_sha256": TEMPLATE}
    summary["playmode_seeds"] = {str(s): {"seconds": 40.0 + s} for s in seeds}
    (out / "summary.json").write_text(json.dumps(summary))
    for seed in seeds:
        inputs = make_episode_inputs_v2(scene, seed, dm1a_promoted=dm1a_promoted)
        episode = out / f"seed_{seed}" / "first_in_session"
        shutil.copytree(RECORDED / "episode", episode)
        header = episode / "trace" / "trace_header.json"
        header.write_text(json.dumps({**json.loads(header.read_text()), "episode_seed": seed}))
        receipt = episode / "episode_receipt.json"
        doc = json.loads(receipt.read_text()) | {"episode_inputs": unity_receipt(inputs)}
        receipt.write_text(json.dumps(doc))
        (out / f"seed_{seed}" / "episode_inputs.json").write_bytes(inputs.canonical_json())
    return 0


def test_a_replay_runs_every_seed_with_its_episode_inputs(tmp_path: Path) -> None:
    from scenelab.contracts.v2.episode import make_episode_inputs_v2

    held: list[tuple[str, str]] = []
    calls: list[tuple[list[int], bool]] = []

    def suite(spec: Path, cat: Path, goal: Path, out: Path, seeds: Any, promoted: bool) -> int:
        calls.append((list(seeds), promoted))
        return recorded_replay_suite(spec, cat, goal, out, seeds, promoted)

    execute = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_replay_suite=suite,
        lock=no_lock(held),
        clock=iter([0.0, 300.0]).__next__,
    )
    cid = uuid4()
    episodes = execute.replay(SPEC, cid, (11, 22, 66), dm1a_promoted=True)
    assert calls == [([11, 22, 66], True)]  # one suite call: one build for every seed
    assert held == [("s3-dev", f"replay-{str(cid)[:8]}")]
    from scenelab.runs_v2.record import as_built

    for seed, e in episodes.items():
        assert e.report.built and e.report.episode_seed == seed and e.report.candidate_id == cid
        assert e.template_sha256 == TEMPLATE
        assert e.inputs == make_episode_inputs_v2(
            as_built(SPEC, TEMPLATE), seed, dm1a_promoted=True
        )
        assert e.receipt is not None and e.receipt["seed"] == seed
        assert e.report.worker_seconds == 40.0 + seed
    assert episodes[66].inputs.controller == "swapped" and episodes[66].inputs.heldout_camera
    assert (tmp_path / "candidates" / str(cid) / "replay_22_gate_report.json").is_file()


def test_a_replay_seed_that_did_not_run_is_an_unbuilt_report_with_the_inputs_it_was_due() -> None:
    from scenelab.contracts.v2.episode import make_episode_inputs_v2

    def broken(spec: Path, cat: Path, goal: Path, out: Path, seeds: Any, promoted: bool) -> int:
        out.mkdir(parents=True)
        (out / "summary.json").write_text(json.dumps({"build_success": False}))
        return 1

    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        execute = UnityV2Executor(
            GOAL, CAT, CAT_PATH, Path(tmp), run_replay_suite=broken, lock=no_lock([])
        )
        episodes = execute.replay(SPEC, uuid4(), (11, 22, 33))
    assert all(not e.report.built and e.receipt is None for e in episodes.values())
    assert episodes[33].inputs == make_episode_inputs_v2(SPEC, 33)


def test_replay_selected_completes_a_record_that_recomputes_as_final(tmp_path: Path) -> None:
    """The selected candidate's replays, inputs and receipts go into the record; recompute(final)
    then checks each replay's inputs against make_episode_inputs_v2 and its receipt."""
    from scenelab.runs_v2.record import recompute
    from scenelab.runs_v2.unity_exec import ReplayEpisode, replay_selected
    from tests.runs_v2.support import unity_receipt
    from tests.runs_v2.test_record import _with_log, ma_record, replay

    rec = ma_record("G")

    class Replayer:
        seeds: Any = None

        def replay(
            self, spec: SceneSpec, cid: Any, seeds: Any, *, dm1a_promoted: bool = False
        ) -> dict[int, ReplayEpisode]:
            from scenelab.contracts.v2.episode import make_episode_inputs_v2

            self.seeds = tuple(seeds)
            assert cid == rec.selected_id
            out = {}
            for s in seeds:
                inputs = make_episode_inputs_v2(spec, s, dm1a_promoted=dm1a_promoted)
                out[s] = ReplayEpisode(replay(rec, s), inputs, unity_receipt(inputs))
            return out

    replayer = Replayer()
    done = _with_log(replay_selected(rec, replayer))  # type: ignore[arg-type]
    assert replayer.seeds == (11, 22, 33, 44, 55, 66)
    assert sorted(done.replay_inputs) == ["11", "22", "33", "44", "55", "66"]
    assert recompute(done, final=True) == []
    nothing = rec.model_copy(update={"selected_id": None})
    assert replay_selected(nothing, replayer).replays == {}  # type: ignore[arg-type]


# --- fair turns on the worker (the daemon's pattern of PR #118) --------------------------------------------
def test_every_execution_and_replay_takes_a_fair_turn_behind_lanes_queued_earlier(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """A run takes the worker many times: before each execution and the replay call the executor writes its
    QUEUE line, lets every lane queued before it go first, then takes the lock (it used to re-take the lock
    ahead of a polling lane queued during its previous job)."""
    import functools
    from datetime import datetime

    from scenelab.ops.worker_lock import USAGE_LOG, fair_worker_lock

    assert UnityV2Executor(GOAL, CAT, CAT_PATH, tmp_path).lock is fair_worker_lock  # the default
    state = tmp_path / "state"
    state.mkdir()
    log = state / USAGE_LOG

    def append(*events: str) -> None:
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        with log.open("a", encoding="utf-8") as fh:
            fh.write("".join(f"{now} {e}\n" for e in events))

    def other_lane_runs(
        seconds: float,
    ) -> None:  # while the executor yields, the earlier lane has its turn
        append("START s3-ops chunk", "END s3-ops chunk rc=0")

    monkeypatch.setattr("scenelab.ops.worker_lock.lock_is_free", lambda root=None: False)
    execute = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_suite=recorded_suite,
        run_replay_suite=recorded_replay_suite,
        lock=functools.partial(
            fair_worker_lock, root=state, sleep=other_lane_runs, clock=lambda: 0.0
        ),
    )
    cid = uuid4()
    append("QUEUE s3-ops chunk (waiting for the worker lock)")
    assert execute(SPEC, cid).built
    append("QUEUE s3-ops chunk (waiting for the worker lock)")
    assert execute.replay(SPEC, cid, (11,))[11].report.built
    events = [tuple(line.split()[1:4]) for line in log.read_text().splitlines()]
    for purpose in (f"candidate-{str(cid)[:8]}", f"replay-{str(cid)[:8]}"):
        i = events.index(("QUEUE", "s3-dev", purpose))
        assert events[i - 1] == ("QUEUE", "s3-ops", "chunk") and events[i + 1 : i + 5] == [
            ("START", "s3-ops", "chunk"),
            ("END", "s3-ops", "chunk"),
            ("START", "s3-dev", purpose),
            ("END", "s3-dev", purpose),
        ]
