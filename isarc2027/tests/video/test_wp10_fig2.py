"""video.wp10_fig2: the paper figure-2 frames (PM R263 + R265, Round 5; plan ``2026-11-12-wp10-frames`` Task 13).

Nothing here launches Unity, runs the real lockrun or takes the worker lock: ``run`` gets the WP10 driver tests' fake
launcher (``test_wp10_render.FakeLauncher``, which writes what replay_v3 leaves under ``--out``) and every root is a tmp
dir. The real WP17 records, the real WP1 batch-1 specs and manifest and the real WP10 parent deliverable are READ
(only) where they exist, to assert the selections the rules make on them. Redress mode (Task 19) has its own tmp roots, a redress
capture worktree and apply record, and the redress batch's deliverable root; the real redress plan is read only.
"""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("PIL")

import test_wp10_render as tw  # noqa: E402  (the driver tests' fake launcher, PNGs and evidence writer)
from PIL import Image  # noqa: E402

from video import preflight, wp10_fig2  # noqa: E402
from video.wp10_render import SEALED_WORDS, Source  # noqa: E402

SIZE = tw.SIZE
SEALED_FILES = (
    "safety_events.jsonl", "metrics.json", "summary.json", "playmode-results.xml", "playmode.log",
    "humanoid_audit_summary.json", "results.json", "ledger.jsonl", "replay.json",
)  # fmt: skip


@pytest.fixture
def opened():
    tw.OPENED.clear()
    tw._RECORDING[0] = True
    yield tw.OPENED
    tw._RECORDING[0] = False


def sealed_opened(paths):
    return [p for p in paths if Path(p).name in SEALED_FILES]


# --- synthetic telemetry -------------------------------------------------------------------------------
def num(value):
    """A number as the telemetry writes it (plain decimal, no trailing zeros)."""
    text = format(Decimal(str(value)).normalize(), "f")
    return "0" if text in ("-0", "") else text


def telemetry(parts, pre_roll=None):
    """(actors.csv, rotations.csv) with a row per part at every capture time t_k; ``parts`` maps
    (actor_id, part_id, role) to f(k) -> (x, y, z, vx, vz); ``pre_roll`` the same at t = -2 (k = -1)."""
    actors = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    rotations = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    times = ([("-2", -1)] if pre_roll else []) + [(tw.t_text(k), k) for k in range(750)]
    for frame, (t, k) in enumerate(times, 1):
        for (actor, part, role), f in parts.items():
            x, y, z, vx, vz = (pre_roll or {}).get((actor, part), f)(k) if k < 0 else f(k)
            actors.append(f"{frame},{t},{actor},{part},{role},{num(x)},{num(y)},{num(z)},{num(vx)},0,{num(vz)},0,0,0,active")
            rotations.append(f"{frame},{t},{actor},{part},0,0,0,1")
    return "\n".join(actors) + "\n", "\n".join(rotations) + "\n"


def actors_file(tmp_path, parts, **kw):
    path = tmp_path / "actors.csv"
    path.write_text(telemetry(parts, **kw)[0], encoding="utf-8")
    return path


def still(x, z, y=0.5):
    return lambda k: (x, y, z, 0, 0)


GROUND = {("ground", "pad", "support"): still(0, 0, -0.05)}


# =================================================================================================
# (b) the band rule, PM R265.1
# =================================================================================================
def test_the_band_is_the_chassis_x_range_widened_by_half_a_car_width_and_entry_is_inclusive(tmp_path):
    # chassis x from -0.1 to 0.2 over the episode: band [-1.0, 1.1]; the pelvis walks from x = -4 by 0.1 per frame
    # and is exactly on the lower edge at k = 30 (-4 + 3.0 = -1.0)
    parts = {
        **GROUND,
        ("car", "chassis", "dynamic_actor"): lambda k: (Decimal("-0.1") if k < 400 else Decimal("0.2"), 0.5, k / 10, 0, 1),
        ("pedestrian", "pelvis", "dynamic_actor"): lambda k: (Decimal(-4) + Decimal(k) / 10, 0.9, 30, 1, 0),
    }
    band = wp10_fig2.band_frame(actors_file(tmp_path, parts))
    assert (band["car_x_min"], band["car_x_max"]) == (-0.1, 0.2)
    assert band["band"] == [-1.0, 1.1]
    assert (band["k"], band["t_s"], band["pedestrian_x"]) == (30, 1.24, -1.0)


def test_the_band_uses_the_capture_times_only_not_the_pre_roll(tmp_path):
    # at t = -2 the chassis stands at x = -3.5: that would widen the band to reach the pelvis at x = -4 at k = 0
    parts = {
        ("car", "chassis", "dynamic_actor"): still(0, 0),
        ("pedestrian", "pelvis", "dynamic_actor"): lambda k: (Decimal(-4) + Decimal(k) / 100, 0.9, 30, 0, 0),
    }
    band = wp10_fig2.band_frame(actors_file(tmp_path, parts, pre_roll={("car", "chassis"): still(-3.5, 0)}))
    assert band["band"] == [-0.9, 0.9]
    assert band["k"] == 310  # -4 + 3.10 = -0.9


def test_no_pelvis_in_the_band_is_none(tmp_path):
    parts = {("car", "chassis", "dynamic_actor"): still(0, 0), ("pedestrian", "pelvis", "dynamic_actor"): still(-0.9001, 5)}
    band = wp10_fig2.band_frame(actors_file(tmp_path, parts))
    assert band["k"] is None and band["t_s"] is None


def test_a_capture_time_without_a_chassis_row_stops_the_rule(tmp_path):
    actors, _ = telemetry({("car", "chassis", "dynamic_actor"): still(0, 0), ("pedestrian", "pelvis", "dynamic_actor"): still(0, 5)})
    lines = [line for line in actors.splitlines() if not line.startswith(("38,1.52,car",))]
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(wp10_fig2.Stop, match=r"car/chassis has no row at t = 1\.52 s \(capture index 37\)"):
        wp10_fig2.band_frame(path)


# =================================================================================================
# (c) the stop rule, PM R265.2
# =================================================================================================
def speeds(table):
    """chassis (vx, vz) per k from ``table`` {k: (vx, vz)} (held until the next key)."""
    keys = sorted(table)
    return lambda k: (0, 0.5, 0, *table[max(key for key in keys if key <= k)])


def test_the_stop_frame_is_the_first_below_0_1_after_the_first_at_least_1(tmp_path):
    # stationary at the start (below 0.1 before moving: not counted); exactly 1 m/s at k = 3 (0.6, 0.8: counts);
    # exactly 0.1 m/s at k = 20 (not below); 0.099 at k = 21
    table = {0: (0, 0), 3: ("0.6", "0.8"), 10: (2, 2), 20: ("0.06", "0.08"), 21: ("0.099", 0), 40: (0, 0)}
    parts = {("car", "chassis", "dynamic_actor"): speeds(table)}
    stop = wp10_fig2.stop_frame(actors_file(tmp_path, parts))
    assert (stop["k_moving"], stop["t_moving_s"], stop["speed_moving_m_s"]) == (3, 0.16, 1.0)
    assert (stop["k"], stop["t_s"]) == (21, 0.88)
    assert stop["speed_m_s"] == pytest.approx(0.099)


def test_never_moving_or_never_stopping_is_none(tmp_path):
    never_moving = {("car", "chassis", "dynamic_actor"): speeds({0: ("0.99", 0)})}
    assert wp10_fig2.stop_frame(actors_file(tmp_path, never_moving))["k"] is None
    never_stopping = {("car", "chassis", "dynamic_actor"): speeds({0: (0, 0), 5: (0, 3)})}
    stop = wp10_fig2.stop_frame(actors_file(tmp_path, never_stopping))
    assert stop["k_moving"] == 5 and stop["k"] is None


# =================================================================================================
# (d) the scene-spec difference and what is visible from the top, PM R265.5
# =================================================================================================
def body(body_id, x, z, y=0.1, size=(0.5, 0.5, 0.5), **extra):
    return {"body_id": body_id, "body_kind": "dynamic", "colliders": [{"kind": "box", "size_m": list(size)}],
            "mass_kg": 1.0, "pose": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0}, **extra}  # fmt: skip


def actor(actor_id, x, z, y=0.1):
    return {"actor_id": actor_id, "actor_kind": "car", "pose": {"position": {"x": x, "y": y, "z": z}, "yaw_deg": 0.0}}


def spec(bodies, actors=(), **extra):
    return {"bodies": list(bodies), "actors": list(actors), "hazards": [], "goal_sha256": "a" * 64, **extra}


BOX = {"min": [-5.0, 0.0, -1.0], "max": [5.0, 1.0, 51.0], "argument": "top=0,0.5,25,10,1,52"}


@pytest.mark.parametrize(
    ("mutant", "visible"),
    [
        (spec([body("car", 0, 0), body("box", 1, 1, y=0.6)]), False),  # height only
        (spec([body("car", 0, 0), {**body("box", 1, 1), "mass_kg": 0.1}]), False),  # mass only
        (spec([body("car", 0, 0), body("box", 1, 1, size=(0.5, 2.0, 0.5))]), False),  # collider height only
        (spec([body("car", 0, 0), body("box", 1, 1)], goal_sha256="b" * 64), False),  # the goal only
        (spec([body("car", 0, 0), body("box", 1, 1, size=(0.9, 0.5, 0.5))]), True),  # footprint x
        (spec([body("car", 0, 0), body("box", 1, 1, scale=2.0)]), True),  # a scale field
        (spec([body("car", 0, 0), body("box", 1, 30)]), True),  # z moved inside the box
        (spec([body("car", 0, 0), body("box", 9, 1)]), True),  # x moved out: the parent position is inside
        (spec([body("car", 0, 0)]), True),  # removed: its parent position is inside
        (spec([body("car", 0, 0), body("box", 1, 1), body("new", 20, 20)]), False),  # added outside the box
        (spec([body("car", 0, 0), body("box", 1, 1), body("new", 4, 50)]), True),  # added inside the box
        (spec([body("box", 1, 1), body("car", 0, 0)]), False),  # the same bodies in another order
    ],
)
def test_visible_is_a_horizontal_footprint_or_presence_change_of_an_object_in_the_top_box(mutant, visible):
    parent = spec([body("car", 0, 0), body("box", 1, 1)])
    changes = wp10_fig2.visible_changes(parent, mutant, BOX)
    assert any(c["in_top_box"] for c in changes) is visible


def collider(**fields):
    return {"colliders": [{"is_trigger": False, **fields}]}


@pytest.mark.parametrize(
    ("before", "after", "visible"),
    [
        (collider(kind="capsule", size_m=[0.45, 1.75, 0.45]), collider(kind="capsule", size_m=[0.45, 1.75, 0.45]), False),
        (collider(kind="capsule", size_m=[0.45, 1.75, 0.45]), collider(kind="capsule", size_m=[0.45, 0.5, 0.45]), False),  # height
        (collider(kind="capsule", size_m=[0.45, 1.75, 0.45]), collider(kind="capsule", size_m=[0.9, 1.75, 0.45]), True),
        # final review (Task 13 m4): a radius, or the shape itself, is a horizontal extent as well
        (collider(kind="cylinder", radius_m=0.3, height_m=1.0), collider(kind="cylinder", radius_m=0.6, height_m=1.0), True),
        (collider(kind="sphere", radius=0.3), collider(kind="sphere", radius=0.31), True),
        (collider(kind="cylinder", radius_m=0.3, height_m=1.0), collider(kind="cylinder", radius_m=0.3, height_m=2.0), False),
        (collider(kind="box", size_m=[1, 1, 1]), collider(kind="capsule", size_m=[1, 1, 1]), True),  # another shape
        (collider(kind="cylinder", shape={"radius": 0.3}), collider(kind="cylinder", shape={"radius": 0.4}), True),
        (collider(kind="cylinder", shape="round"), collider(kind="cylinder", shape="square"), True),
        ({"colliders": [{"kind": "box", "size_m": [1, 1, 1]}]}, {"colliders": [{"kind": "box", "size_m": [1, 1, 1]}] * 2}, True),
        (collider(kind="box", size_m=[1, 1, 1], provides_contacts=True), collider(kind="box", size_m=[1, 1, 1], provides_contacts=False), False),
    ],
)
def test_a_change_of_a_colliders_horizontal_extent_is_a_footprint_change(before, after, visible):
    parent = spec([{**body("car", 0, 0), **before}])
    mutant = spec([{**body("car", 0, 0), **after}])
    changes = wp10_fig2.visible_changes(parent, mutant, BOX)
    assert (changes != []) is visible and all(c["changes"] == ["footprint"] and c["in_top_box"] for c in changes)


def test_far_moves_count_only_when_one_end_is_in_the_box_and_actors_are_compared_by_id():
    parent = spec([body("car", 0, 0)], [actor("car", 0, 0), actor("walker", 20, 20)])
    mutant = spec([body("car", 0, 0)], [actor("walker", 30, 20), actor("car", 0, 0)])
    (change,) = wp10_fig2.visible_changes(parent, mutant, BOX)
    assert change == {
        "object": "actor", "id": "walker", "changes": ["position_x"], "parent_xz": [20.0, 20.0],
        "mutant_xz": [30.0, 20.0], "in_top_box": False,
    }  # fmt: skip


def test_the_scene_diff_lists_every_difference_by_object_id():
    parent = spec([body("car", 0, 0), body("table", 1, 1)])
    mutant = spec([body("car", 0, 0, y=0.2)])
    diff = wp10_fig2.scene_diff(parent, mutant)
    assert {"path": "bodies[body_id=car].pose.position.y", "parent": 0.1, "mutant": 0.2} in diff
    assert {"path": "bodies[body_id=table].pose.position.x", "parent": 1, "mutant": None, "absent_in": "mutant"} in diff


# =================================================================================================
# (a), (b) run selection on WP17 records
# =================================================================================================
def write_record(runs, run_id, task_id, seed, candidate="cand-1", executions=None):
    directory = runs / run_id
    evidence = directory / "evidence" / "execution-0"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "job.json").write_text('{"seed": 1}', encoding="utf-8")
    rows = executions if executions is not None else [
        {"candidate_id": "cand-0", "purpose": "hazard", "evidence_dir": str(directory / "evidence" / "other")},
        {"candidate_id": candidate, "purpose": "replay", "evidence_dir": str(directory / "evidence" / "replay")},
        {"candidate_id": candidate, "purpose": "hazard", "evidence_dir": str(evidence)},
    ]  # fmt: skip
    record = {"task_id": task_id, "seed": seed, "selection": {"candidate_id": candidate}, "executions": rows,
              "verification": {"passed": True, "outcome": "x"}}  # fmt: skip
    (directory / "record.json").write_text(json.dumps(record), encoding="utf-8")
    return evidence


def test_the_wp17_run_is_the_smallest_seed_and_its_selected_hazard_execution(tmp_path):
    runs = tmp_path / "runs"
    write_record(runs, "s31-b", "i27-s5-w4", 22)
    evidence = write_record(runs, "s31-c", "i27-s5-w4", 11)
    write_record(runs, "s31-a", "i27-s5-w5", 3)
    run = wp10_fig2.select_wp17_run(runs, "i27-s5-w4")
    assert run == {
        "run_id": "s31-c", "record": str(runs / "s31-c" / "record.json"), "task_id": "i27-s5-w4", "seed": 11,
        "candidate_id": "cand-1", "execution_index": 2, "purpose": "hazard", "evidence_dir": str(evidence),
    }  # fmt: skip


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        (lambda runs: None, "no WP17 run of task i27-s5-w4"),
        (lambda runs: write_record(runs, "s31-d", "i27-s5-w4", 11), "two WP17 runs of task i27-s5-w4 with seed 11"),
        (lambda runs: write_record(runs, "s31-c", "i27-s5-w4", 11, executions=[]), "no hazard execution"),
    ],
)
def test_an_ambiguous_or_missing_wp17_run_stops(tmp_path, setup, message):
    runs = tmp_path / "runs"
    runs.mkdir()
    if "two" in message:
        write_record(runs, "s31-c", "i27-s5-w4", 11)
    setup(runs)
    with pytest.raises(wp10_fig2.Stop, match=message):
        wp10_fig2.select_wp17_run(runs, "i27-s5-w4")


# =================================================================================================
# a synthetic world: WP17 records, WP1 batch 1, the WP10 request and parent deliverable, a capture worktree
# =================================================================================================
EMPTY_MANIFEST = {"as_built": {"hazards": [], "goal_point": [0, 6]}}


def drive(k):
    """The (b)(c) car: still for 3 frames, 2 m/s along z, then stopped at k = 50 (0.05 m/s)."""
    moving = 3 <= k < 50
    return (0, 0.5, Decimal(min(max(k - 3, 0), 47)) / 10, 0, 2 if moving else Decimal("0.05"))


def walk(k):
    """The (b) pedestrian: from x = -4 by 0.1 per frame to x = 4, at z = 10; the band is [-0.9, 0.9]: k = 31."""
    return (min(Decimal(-4) + Decimal(k) / 10, Decimal(4)), 0.9, 10, 0, 0)


PARENT_PARTS = {("car", "chassis", "dynamic_actor"): lambda k: (0, 0.5, Decimal(k) / 50, 0, 1), ("pedestrian", "pelvis", "dynamic_actor"): still(-4, 10, 0.9)}
A_PARTS = {
    ("car", "chassis", "dynamic_actor"): lambda k: (Decimal(k) / 500, 0.5, Decimal(k) / 30, 0, 1),
    ("humanoid", "torso", "dynamic_actor"): still(2, 3, 1.0),  # (a) has a humanoid: its appearance sentence applies in redress mode
}
BC_PARTS = {("car", "chassis", "dynamic_actor"): drive, ("pedestrian", "pelvis", "dynamic_actor"): walk}
MUTANT_PARTS = {("car", "chassis", "dynamic_actor"): lambda k: (0, 0.5, Decimal(k) / 50, 0, 1), ("pedestrian", "pelvis", "dynamic_actor"): still(-4, -5, 0.9)}

PARENT_SPEC = spec([body("car", 0, 0), body("pedestrian", -4, 10)], [actor("car", 0, 0), actor("pedestrian", -4, 10)])
MUTANTS = {  # mutant id -> (operator, failure class, rejected, base, scene)
    "zeta_op__i27-s8-w1__scene_only": ("zeta_op", "F9", False, "i27-s8-w1", spec([body("car", 3, 0), body("pedestrian", -4, 10)])),
    "alpha_op__i27-s8-w1__scene_only": ("alpha_op", "F8", False, "i27-s8-w1", spec([body("car", 0, 0, y=0.6), body("pedestrian", -4, 10)], PARENT_SPEC["actors"])),
    "beta_op__i27-s8-w1__goal_and_scene": ("beta_op", "F2", False, "i27-s8-w1", spec([body("car", 0, 0), body("pedestrian", -4, -5)], [actor("car", 0, 0), actor("pedestrian", -4, -5)], goal_sha256="c" * 64)),
    "beta_op__i27-s8-w1__scene_only": ("beta_op", "F2", False, "i27-s8-w1", spec([body("car", 0, 0), body("pedestrian", -4, -6)])),
    "aaa_op__i27-s8-w1__scene_only": ("aaa_op", "X1", False, "i27-s8-w1", spec([body("car", 1, 0)])),  # not F
    "aab_op__i27-s8-w1__scene_only": ("aab_op", "F2", True, "i27-s8-w1", spec([body("car", 1, 0)])),  # rejected
    "aac_op__s31-c5__scene_only": ("aac_op", "F2", False, "s31-c5", spec([body("car", 1, 0)])),  # not i27-
}  # fmt: skip
SELECTED = "beta_op__i27-s8-w1__goal_and_scene"


def write_evidence(directory, parts, manifest=EMPTY_MANIFEST, seed=7):
    actors, rotations = telemetry(parts)
    return tw.write_evidence(directory, actors=actors, rotations=rotations, manifest=manifest, seed=seed)


class Fig:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        root = tmp_path / "video"
        (root / "raw").mkdir(parents=True)
        monkeypatch.setattr(preflight, "VIDEO_ROOT", str(root))
        self.raw = root / "raw" / "fig2"
        self.deliver = root / "fig2" / "v1"
        self.runs = tmp_path / "wp17" / "runs"
        self.wp1 = tmp_path / "wp1" / "batch1"
        self.wp10 = tmp_path / "wp10" / "renders-raw"
        worktree = tmp_path / "old" / "wp10-wp1"
        (worktree / ".venv" / "bin").mkdir(parents=True)
        (worktree / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        tw.make_repo(worktree)
        self.capture = Source("parent", "/nowhere/", "wp1_parent", worktree, "c" * 40, worktree, tw.git(worktree, "rev-parse", "HEAD"))
        # WP17: (a) seeds 22 and 11 of i27-s5-w4, (b)(c) seed 11 of i27-s8-w4 and a seed 33 run without a selection
        write_record(self.runs, "s31-a22", "i27-s5-w4", 22)
        self.a_evidence = write_evidence(write_record(self.runs, "s31-a11", "i27-s5-w4", 11), A_PARTS, seed=101)
        self.bc_evidence = write_evidence(write_record(self.runs, "s31-bc11", "i27-s8-w4", 11), BC_PARTS, tw.MANIFEST, seed=202)
        # WP1 batch 1: the manifest (shuffled), the specs, the parent and the selected mutant's evidence
        rows = []
        for mutant_id, (operator, failure, rejected, base, scene) in MUTANTS.items():
            rows.append({"mutant_id": mutant_id, "operator_id": operator, "failure_class": failure, "base_task_id": base,
                         "contract": {"rejected": rejected, "error": None}, "ground_truth": {"passed": False}})  # fmt: skip
            (self.wp1 / "mutants" / mutant_id).mkdir(parents=True)
            (self.wp1 / "mutants" / mutant_id / "scene.json").write_text(json.dumps(scene), encoding="utf-8")
        (self.wp1 / "mutants" / "manifest.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
        (self.wp1 / "parents").mkdir(parents=True)
        (self.wp1 / "parents" / "i27-s8-w1.scene.json").write_text(json.dumps(PARENT_SPEC), encoding="utf-8")
        self.parent_evidence = write_evidence(self.wp1 / "raw-parents" / "parent__i27-s8-w1" / "s11-l1", PARENT_PARTS)
        self.mutant_evidence = write_evidence(self.wp1 / "raw-mutants" / SELECTED / "s11-l1", MUTANT_PARTS, seed=303)
        # the WP10 request and the parent's deliverable (top_first.png = top k = 0, frames.json with the box)
        entries = [{"run_id": "wp1-parent-i27-s8-w1-s11", "evidence_dir": str(self.parent_evidence), "t_star_s": 3}]
        self.request = tmp_path / "request.json"
        self.request.write_text(json.dumps({"entries": entries}), encoding="utf-8")
        from video.wp10_render import top_bounds

        self.parent_box = top_bounds(self.parent_evidence)
        deliverable = self.wp10 / "wp1-parent-i27-s8-w1-s11"
        deliverable.mkdir(parents=True)
        (deliverable / "top_first.png").write_bytes(tw.png(500))
        self.parent_png_sha = hashlib.sha256(tw.png(500)).hexdigest()
        frames = {
            "top_camera": {"bounds_center": self.parent_box["center"], "bounds_size": self.parent_box["size"]},
            "files": [{"path": "top_first.png", "camera": "top", "capture_index": 0, "sha256": self.parent_png_sha}],
        }
        (deliverable / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
        # Task 19: the redress capture worktree (a git repository of its own at its pin, the redress tip is its ``base``), its apply
        # record (the v4 one: a computed template), the redress roots and the redress batch's deliverables
        redress_worktree = tmp_path / "old" / "wp10-redress-wp1"
        (redress_worktree / ".venv" / "bin").mkdir(parents=True)
        (redress_worktree / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        tw.make_repo(redress_worktree)
        self.record = tmp_path / "apply-wp1.json"
        self.template = {"sha256": "dd" * 32, "origin": "computed", "base_sha256": "ab" * 32}
        self.record.write_text(json.dumps({"template_sha256": {"base": "ab" * 32, "redress": "dd" * 32, "origin": "computed by video.redress"}}), encoding="utf-8")
        self.redress_capture = Source(
            "parent", "/nowhere/", "wp1_parent", redress_worktree, "d" * 40, redress_worktree, tw.git(redress_worktree, "rev-parse", "HEAD"),
            redress_record=self.record, frozen_redressed=False,
        )  # fmt: skip
        self.raw_redress = root / "raw" / "fig2-redress"
        self.deliver_redress = root / "fig2" / "v2"
        self.redress_deliver = tmp_path / "wp10" / "renders-redress"

    def inputs(self, **kw):
        return wp10_fig2.Inputs(**{
            "runs_root": self.runs, "wp1_root": self.wp1, "request": self.request,
            "request_sha256": hashlib.sha256(self.request.read_bytes()).hexdigest(), "wp10_deliver": self.wp10,
            "capture": self.capture, **kw,
        })  # fmt: skip

    def plan(self, **kw):
        return wp10_fig2.build_plan(self.inputs(**kw))

    def rinputs(self, **kw):
        """The inputs of redress mode, as ``main_with --redress`` makes them: the redress capture source, the default layers."""
        return self.inputs(**{
            "capture": self.redress_capture, "redress_capture": self.redress_capture, "redress_layers": tuple(tw.LAYERS),
            "redress_deliver": self.redress_deliver, **kw,
        })  # fmt: skip

    def rplan(self, **kw):
        return wp10_fig2.build_plan(self.rinputs(**kw))


@pytest.fixture
def fig(tmp_path, monkeypatch):
    return Fig(tmp_path, monkeypatch)


class Launcher(tw.FakeLauncher):
    """The driver tests' fake launcher, its replayed telemetry and manifest those of the evidence each call names
    (so the pose check holds), unless ``replayed`` gives other actors.csv text for an item's run id."""

    def __init__(self, *args, replayed=None, **kw):
        super().__init__(None, *args, **kw)
        self.replayed = replayed or {}

    def __call__(self, argv, *, cwd, log_path):
        args = tw.replay_args(argv)
        stored = tw.stored_dir(args)
        actors = (stored / "telemetry" / "actors.csv").read_text(encoding="utf-8")
        self.evidence = {
            "actors": self.replayed.get(tw.option(args, "--run-id"), actors),
            "rotations": (stored / "telemetry" / "rotations.csv").read_text(encoding="utf-8"),
            "manifest": json.loads((stored / "build_manifest.json").read_text(encoding="utf-8")),
        }
        return super().__call__(argv, cwd=cwd, log_path=log_path)


def context(fig, launcher):
    return wp10_fig2.Context(
        raw_root=fig.raw, deliver_root=fig.deliver, launcher=launcher, uv="/usr/bin/uv", size=SIZE,
        clone_root=fig.tmp / "clone", log=lambda message: None,
    )  # fmt: skip


def rcontext(fig, launcher, log=lambda message: None):
    """The context of a redress run: the redress raw root and the v2 delivery."""
    return wp10_fig2.Context(
        raw_root=fig.raw_redress, deliver_root=fig.deliver_redress, launcher=launcher, uv="/usr/bin/uv", size=SIZE,
        clone_root=fig.tmp / "clone", log=log,
    )  # fmt: skip


# =================================================================================================
# plan
# =================================================================================================
def test_the_plan_applies_every_rule(fig, opened):
    plan = fig.plan()
    assert plan["stops"] == []
    a, bc, d = (plan["items"][name] for name in ("a", "bc", "d"))
    assert (a["source"]["run_id"], a["source"]["seed"], a["evidence_dir"]) == ("s31-a11", 11, str(fig.a_evidence))
    assert a["cameras"] == {"top": [749], "follow": [749]} and a["job_seed"] == 101
    assert [(i["name"], i["camera"], i["k"], i["t_s"]) for i in a["images"]] == [("fig2_a.png", "follow", 749, 30.0)]
    assert bc["source"]["run_id"] == "s31-bc11" and bc["job_seed"] == 202
    assert bc["band"]["band"] == [-0.9, 0.9] and bc["band"]["k"] == 31
    assert (bc["stop"]["k_moving"], bc["stop"]["k"]) == (3, 50)
    assert bc["cameras"] == {"top": [31], "follow": [50]}
    assert [(i["name"], i["camera"], i["k"]) for i in bc["images"]] == [("fig2_b.png", "top", 31), ("fig2_c.png", "follow", 50)]
    assert [h["hazard_id"] for h in bc["water_surfaces"]] == ["h0"] and a["water_surfaces"] == []
    # (d): the 4 candidates by operator, then mutant id; the first visible one
    assert [c["mutant_id"] for c in d["candidates"]] == [
        "alpha_op__i27-s8-w1__scene_only", SELECTED, "beta_op__i27-s8-w1__scene_only", "zeta_op__i27-s8-w1__scene_only",
    ]  # fmt: skip
    assert [c["visible"] for c in d["candidates"]] == [False, True, True, True]
    assert d["selected"] == SELECTED and d["evidence_dir"] == str(fig.mutant_evidence) and d["job_seed"] == 303
    assert d["top_bounds"]["argument"] == fig.parent_box["argument"] and d["cameras"] == {"top": [0], "follow": [0]}
    assert d["parent"]["image"] == {
        "name": "fig2_d_parent.png", "source": str(fig.wp10 / "wp1-parent-i27-s8-w1-s11" / "top_first.png"),
        "camera": "top", "k": 0, "t_s": 0.04, "sha256": fig.parent_png_sha,
    }  # fmt: skip
    assert d["parent"]["deliverable_box_equal"] is True
    assert sealed_opened(opened) == []
    assert not SEALED_WORDS.search(json.dumps(plan))


def test_a_rule_that_finds_no_frame_is_a_stop_not_a_fix(fig):
    still_pedestrian = {**BC_PARTS, ("pedestrian", "pelvis", "dynamic_actor"): still(-4, 10)}
    write_evidence(fig.bc_evidence, still_pedestrian, tw.MANIFEST)
    plan = fig.plan()
    assert any("(b)" in s and "no capture frame" in s for s in plan["stops"])


def test_no_visible_candidate_is_a_stop(fig):
    for mutant_id in MUTANTS:
        scene = json.loads((fig.wp1 / "mutants" / mutant_id / "scene.json").read_text())
        scene["bodies"] = PARENT_SPEC["bodies"]
        scene["actors"] = PARENT_SPEC["actors"]
        (fig.wp1 / "mutants" / mutant_id / "scene.json").write_text(json.dumps(scene))
    plan = fig.plan()
    assert any("(d)" in s and "no candidate" in s for s in plan["stops"])


def test_a_parent_deliverable_with_another_box_is_a_stop(fig):
    path = fig.wp10 / "wp1-parent-i27-s8-w1-s11" / "frames.json"
    doc = json.loads(path.read_text())
    doc["top_camera"]["bounds_size"][0] += 0.5
    path.write_text(json.dumps(doc))
    assert any("box" in s for s in fig.plan()["stops"])


@pytest.mark.parametrize(
    "extra", [{"screen_marks": {"rule": "wp10-rings/v2"}}, {"redress_layers": {}}, {"screen_marks": {}, "redress_layers": {}}],
    ids=["ringed", "redress", "both"],
)
def test_the_archived_mode_stops_at_a_parent_deliverable_that_is_not_the_archived_appearance(fig, extra):
    """Final review 3, I1: ``renders-raw`` now holds the round-7 layout (A02 appearance, rings drawn); its ``top_first.png`` is not
    the archived-appearance parent frame, so the archived mode must not copy it (and ``run`` refuses the plan before any launch)."""
    path = fig.wp10 / "wp1-parent-i27-s8-w1-s11" / "frames.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **extra}), encoding="utf-8")
    plan = fig.plan()
    assert "d" not in plan["items"]
    (stop,) = plan["stops"]
    assert stop.startswith("(d) ") and "wp1-parent-i27-s8-w1-s11" in stop and "not the archived appearance any more" in stop
    assert all(key in stop for key in extra) and not SEALED_WORDS.search(stop)
    launcher = Launcher()
    with pytest.raises(wp10_fig2.Refused, match="stop"):
        wp10_fig2.run(plan, context(fig, launcher))
    assert launcher.calls == [] and not fig.deliver.exists()  # nothing launched, nothing delivered
    # the redress mode takes only the box from that deliverable and renders its own parent frame: no stop
    assert fig.rplan()["stops"] == [] and fig.rplan()["items"]["d"]["parent"]["image"] is None


def add_second_parent(fig, *, deliverable):
    """A candidate whose operator sorts first, on another base (i27-s2-w1): its WP10 entry and evidence are there; its
    parent deliverable (frames.json) only when ``deliverable``."""
    rows = json.loads((fig.wp1 / "mutants" / "manifest.json").read_text())
    rows["rows"].append({"mutant_id": "aa_op__i27-s2-w1__scene_only", "operator_id": "aa_op", "failure_class": "F2",
                         "base_task_id": "i27-s2-w1", "contract": {"rejected": False, "error": None}})  # fmt: skip
    (fig.wp1 / "mutants" / "manifest.json").write_text(json.dumps(rows), encoding="utf-8")
    (fig.wp1 / "mutants" / "aa_op__i27-s2-w1__scene_only").mkdir(parents=True)
    (fig.wp1 / "mutants" / "aa_op__i27-s2-w1__scene_only" / "scene.json").write_text(json.dumps(spec([body("car", 1, 0)])), encoding="utf-8")
    (fig.wp1 / "parents" / "i27-s2-w1.scene.json").write_text(json.dumps(spec([body("car", 0, 0)])), encoding="utf-8")
    evidence = write_evidence(fig.wp1 / "raw-parents" / "parent__i27-s2-w1" / "s11-l1", PARENT_PARTS)
    request = json.loads(fig.request.read_text())
    request["entries"].append({"run_id": "wp1-parent-i27-s2-w1-s11", "evidence_dir": str(evidence), "t_star_s": 3})
    fig.request.write_text(json.dumps(request), encoding="utf-8")
    if deliverable:
        directory = fig.wp10 / "wp1-parent-i27-s2-w1-s11"
        directory.mkdir(parents=True)
        (directory / "frames.json").write_text("{}", encoding="utf-8")


def test_a_missing_parent_deliverable_of_any_candidate_is_a_recorded_stop_not_a_traceback(fig):
    """Final review (Task 13 m2): the candidate of another base has no parent deliverable (frames.json)."""
    add_second_parent(fig, deliverable=False)
    plan = fig.plan()  # does not raise
    assert plan["items"].keys() == {"a", "bc"}
    (stop,) = plan["stops"]
    assert stop.startswith("(d) ") and "wp1-parent-i27-s2-w1-s11" in stop and "frames.json" in stop and "FileNotFoundError" in stop
    assert not SEALED_WORDS.search(stop)


@pytest.mark.parametrize("text", [None, "{", "[]", '"x"'])
def test_a_missing_or_unreadable_selected_parent_deliverable_is_a_recorded_stop(fig, text):
    path = fig.wp10 / "wp1-parent-i27-s8-w1-s11" / "frames.json"
    if text is None:
        path.unlink()
    else:
        path.write_text(text, encoding="utf-8")
    plan = fig.plan()
    assert "d" not in plan["items"]
    (stop,) = plan["stops"]
    assert stop.startswith("(d) ") and "wp1-parent-i27-s8-w1-s11" in stop and "frames.json" in stop


def test_plan_cli_writes_the_plan_and_launches_nothing(fig, monkeypatch, capsys):
    monkeypatch.setattr(wp10_fig2, "launch", lambda *a, **k: pytest.fail("plan launched"))
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    out = fig.raw / "plan-check"
    rc = wp10_fig2.main_with(["plan", "--out-dir", str(out)], fig.inputs())
    text = capsys.readouterr().out
    assert rc == 0
    doc = json.loads((out / "plan.json").read_text())
    assert doc["schema_version"] == wp10_fig2.PLAN_SCHEMA and doc["items"]["bc"]["band"]["k"] == 31
    assert "SELECTED" in text and "fig2_b.png" in text and not SEALED_WORDS.search(text)
    assert sorted(p.name for p in fig.raw.iterdir()) == ["plan-check"]  # nothing else under raw: no launch, no attempts


def test_the_default_plan_goes_to_the_raw_root(fig, monkeypatch):
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    assert wp10_fig2.main_with(["plan"], fig.inputs()) == 0
    assert (fig.raw / "plan.json").is_file()


@pytest.mark.parametrize("where", ["../elsewhere", "../../tmp/fig2-plan-check", "..", "../raw2/fig2", "{root}", "{root}/../x"])
def test_plan_out_dir_is_refused_unless_it_is_the_raw_root_or_below(fig, monkeypatch, capsys, where):
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    out = (fig.raw / where).resolve() if not where.startswith("{root}") else Path(where.format(root=fig.tmp / "video"))
    rc = wp10_fig2.main_with(["plan", "--out-dir", str(out)], fig.inputs())
    assert rc == wp10_fig2.EXIT_REFUSED and "not below" in capsys.readouterr().out
    assert not (out / "plan.json").exists()


def test_plan_out_dir_below_the_raw_root_through_dotdot_is_accepted(fig, monkeypatch):
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    assert wp10_fig2.main_with(["plan", "--out-dir", str(fig.raw / "x" / ".." / "y")], fig.inputs()) == 0
    assert (fig.raw / "y" / "plan.json").is_file()


# =================================================================================================
# run, with the fake launcher
# =================================================================================================
def test_run_makes_three_launches_and_the_delivery(fig, opened):
    launcher = Launcher()
    rc = wp10_fig2.run(fig.plan(), context(fig, launcher))
    assert rc == 0
    assert len(launcher.calls) == 3
    argvs = {tw.option(tw.replay_args(c["argv"]), "--run-id"): tw.replay_args(c["argv"]) for c in launcher.calls}
    assert sorted(argvs) == ["fig2-a", "fig2-bc", "fig2-d"]
    for run_id, args in argvs.items():
        assert args[:8] == ["/usr/bin/uv", "run", "--project", str(fig.capture.worktree), "--frozen", "python", "video/replay_v3.py", "--wp10"]
        for flag in ("--playback", "--water-surfaces"):
            assert flag in args
        assert tw.option(args, "--capture-patch-base") == fig.capture.base
        assert tw.option(args, "--capture-episodes") == "hazard"
        assert tw.option(args, "--out") == str(fig.raw / run_id.removeprefix("fig2-") / "a1")
    cams = {r: [a for i, a in enumerate(args[1:]) if args[i] == "--camera"] for r, args in argvs.items()}
    assert cams == {
        "fig2-a": ["top=top_down_fit:749", "follow=follow:749"], "fig2-bc": ["top=top_down_fit:31", "follow=follow:50"],
        "fig2-d": ["top=top_down_fit:0", "follow=follow:0"],
    }  # fmt: skip
    assert tw.option(argvs["fig2-d"], "--evidence-job") == str(fig.mutant_evidence)
    assert tw.option(argvs["fig2-d"], "--camera-bounds") == fig.parent_box["argument"]
    assert (tw.option(argvs["fig2-a"], "--seed"), tw.option(argvs["fig2-bc"], "--seed"), tw.option(argvs["fig2-d"], "--seed")) == ("101", "202", "303")
    lock = launcher.calls[0]["argv"]
    assert lock[:2] == [str(fig.capture.worktree / ".venv" / "bin" / "python"), "video/wp10_lockrun.py"]
    assert tw.option(lock, "--purpose") == "video-wp10-fig2-a-a1" and "--task" in lock

    assert sorted(p.name for p in fig.deliver.iterdir()) == sorted(wp10_fig2.DELIVERY_FILES)
    raw_frames = fig.raw / "bc" / "a1" / "frames" / "hazard"
    assert (fig.deliver / "fig2_b.png").read_bytes() == (raw_frames / "top" / "frame_000031.png").read_bytes()
    assert (fig.deliver / "fig2_c.png").read_bytes() == (raw_frames / "follow" / "frame_000050.png").read_bytes()
    assert (fig.deliver / "fig2_a.png").read_bytes() == tw.png(749)
    assert (fig.deliver / "fig2_d_mutant.png").read_bytes() == tw.png(0)
    assert (fig.deliver / "fig2_d_parent.png").read_bytes() == tw.png(500)
    with Image.open(fig.deliver / "fig2_d_side_by_side.png") as image:
        side = image.convert("RGB")
    assert side.size == (2 * SIZE[0], SIZE[1])
    with Image.open(fig.deliver / "fig2_d_parent.png") as left, Image.open(fig.deliver / "fig2_d_mutant.png") as right:
        assert side.crop((0, 0, *SIZE)).tobytes() == left.convert("RGB").tobytes()
        assert side.crop((SIZE[0], 0, 2 * SIZE[0], SIZE[1])).tobytes() == right.convert("RGB").tobytes()

    doc = json.loads((fig.deliver / "fig2.json").read_text())
    images = {i["name"]: i for i in doc["images"]}
    assert set(images) == {n for n in wp10_fig2.DELIVERY_FILES if n.endswith(".png")}
    for name, image in images.items():
        assert image["sha256"] == hashlib.sha256((fig.deliver / name).read_bytes()).hexdigest()
    assert (images["fig2_b.png"]["camera"], images["fig2_b.png"]["k"], images["fig2_b.png"]["t_s"]) == ("top", 31, 1.28)
    assert images["fig2_b.png"]["run"] == "s31-bc11" and images["fig2_b.png"]["evidence_dir"] == str(fig.bc_evidence)
    assert wp10_fig2.RULE_B in images["fig2_b.png"]["rule"] and wp10_fig2.RULE_C in images["fig2_c.png"]["rule"]
    assert images["fig2_d_parent.png"]["run"] == "wp1-parent-i27-s8-w1-s11"
    assert len(doc["candidates"]) == 4 and doc["candidates"][1]["mutant_id"] == SELECTED
    assert all(doc["launches"][name]["pose_check"]["ok"] for name in ("a", "bc", "d"))
    assert doc["launches"]["bc"]["visual_overlays"][0]["hazard_id"] == "h0"
    readme = (fig.deliver / "README.md").read_text()
    for rule in (wp10_fig2.RULE_B, wp10_fig2.RULE_C, wp10_fig2.RULE_D):
        assert rule in readme
    assert not SEALED_WORDS.search(readme) and not SEALED_WORDS.search(json.dumps(doc))
    assert sealed_opened(opened) == []


def test_an_incomplete_launch_is_retried_once_then_the_item_is_exhausted(fig):
    launcher = Launcher([4, 4])
    assert wp10_fig2.run(fig.plan(), context(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    assert [tw.option(tw.replay_args(c["argv"]), "--out") for c in launcher.calls[:2]] == [
        str(fig.raw / "a" / "a1"), str(fig.raw / "a" / "a2"),
    ]  # fmt: skip
    state = json.loads((fig.raw / "a" / "attempts.json").read_text())
    assert [row["result"] for row in state["attempts"]] == ["incomplete", "incomplete"]
    assert all(row["reasons"] for row in state["attempts"])
    assert not fig.deliver.exists()
    # the next run launches nothing for (a), the others are accepted and kept
    again = Launcher()
    assert wp10_fig2.run(fig.plan(), context(fig, again)) == wp10_fig2.EXIT_INCOMPLETE
    assert again.calls == []


def test_an_accepted_launch_is_used_again_without_a_launch(fig):
    assert wp10_fig2.run(fig.plan(), context(fig, Launcher([4, 0]))) == 0
    again = Launcher()
    assert wp10_fig2.run(fig.plan(), context(fig, again)) == 0
    assert again.calls == []
    assert json.loads((fig.deliver / "fig2.json").read_text())["launches"]["a"]["attempt"] == "a2"


def test_a_pose_check_failure_is_a_render_defect_with_no_delivery(fig):
    actors = (fig.bc_evidence / "telemetry" / "actors.csv").read_text().replace(",car,chassis,dynamic_actor,0,", ",car,chassis,dynamic_actor,0.5,", 1)
    launcher = Launcher(replayed={"fig2-bc": actors})
    assert wp10_fig2.run(fig.plan(), context(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    state = json.loads((fig.raw / "bc" / "attempts.json").read_text())
    assert state["render_defect"]["reason"].startswith("car/chassis at capture index 0")
    assert len([c for c in launcher.calls if "fig2-bc" in c["argv"]]) == 1  # not launched again
    assert not fig.deliver.exists()


def test_a_refusal_is_not_a_launch(fig):
    launcher = Launcher([2])
    assert wp10_fig2.run(fig.plan(), context(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    state = json.loads((fig.raw / "a" / "attempts.json").read_text())
    assert state["attempts"] == [] and state["refusals"][0]["reason"] == tw.REFUSAL
    assert not (fig.raw / "a" / "a1").exists()


def test_lockrun_finding_tmp_low_records_nothing_and_stops_the_run(fig):
    launcher = Launcher([97])
    assert wp10_fig2.run(fig.plan(), context(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    assert len(launcher.calls) == 1
    assert json.loads((fig.raw / "a" / "attempts.json").read_text())["attempts"] == []
    assert not (fig.raw / "bc").exists()


def test_an_unrecorded_complete_launch_is_judged_from_its_artefacts_not_launched_again(fig):
    assert wp10_fig2.run(fig.plan(), context(fig, Launcher())) == 0
    (fig.raw / "a" / "attempts.json").unlink()  # the driver stopped after the launch, before recording it
    again = Launcher()
    assert wp10_fig2.run(fig.plan(), context(fig, again)) == 0
    assert again.calls == []
    (row,) = json.loads((fig.raw / "a" / "attempts.json").read_text())["attempts"]
    assert (row["attempt"], row["result"], row["recovered"]) == (1, "accepted", True)


def test_a_sealed_word_in_the_delivery_text_refuses_the_delivery(fig):
    launcher = Launcher(playback={"parts_following_parent": ["car/status_lamp"]})
    with pytest.raises(wp10_fig2.Refused, match="sealed word"):
        wp10_fig2.run(fig.plan(), context(fig, launcher))
    assert not fig.deliver.exists()


def test_run_refuses_a_plan_with_a_stop_and_capture_code_off_its_pin(fig):
    plan = fig.plan()
    with pytest.raises(wp10_fig2.Refused, match="stop"):
        wp10_fig2.run({**plan, "stops": ["(b) no capture frame"]}, context(fig, Launcher()))
    (fig.capture.worktree / "DemoFrameCaptureV3.cs").write_text("// changed\n")
    with pytest.raises(wp10_fig2.Refused, match="pinned"):
        wp10_fig2.run(plan, context(fig, Launcher()))


def test_an_error_while_building_the_delivery_is_recorded_neutrally_and_nothing_is_delivered(fig, monkeypatch, capsys):
    """Final review (Task 13 m6): a Defect of an accepted launch's frames (here the top camera's record) is not a raw
    traceback on stdout: the log names the type and the file the traceback went to; nothing is delivered."""
    from video import wp10_render

    def broken(frames, entry):
        raise wp10_render.Defect(f"{frames}/top/frames.json: lacks ['orientation']")

    top_camera = wp10_fig2.top_camera
    monkeypatch.setattr(wp10_fig2, "top_camera", broken)
    lines = []
    ctx = wp10_fig2.Context(
        raw_root=fig.raw, deliver_root=fig.deliver, launcher=Launcher(), uv="/usr/bin/uv", size=SIZE,
        clone_root=fig.tmp / "clone", log=lines.append,
    )  # fmt: skip
    assert wp10_fig2.run(fig.plan(), ctx) == wp10_fig2.EXIT_INCOMPLETE  # returns: no exception
    assert not fig.deliver.exists()  # the staging directory is not the delivery
    (line,) = [line for line in lines if "no delivery" in line]
    assert "error (Defect)" in line and "orientation" not in line and not SEALED_WORDS.search(line)
    (trace,) = fig.raw.glob("driver-error-*.txt")
    assert str(trace) in line and "lacks ['orientation']" in trace.read_text() and "Traceback" in trace.read_text()
    out = capsys.readouterr()
    assert "Traceback" not in out.out + out.err
    # the three launches are accepted and kept: a later run builds the delivery again without a launch
    monkeypatch.setattr(wp10_fig2, "top_camera", top_camera)
    again = Launcher()
    assert wp10_fig2.run(fig.plan(), context(fig, again)) == 0 and again.calls == []


def test_a_refusal_while_building_the_delivery_is_still_a_refusal(fig):
    launcher = Launcher(playback={"parts_following_parent": ["car/status_lamp"]})
    with pytest.raises(wp10_fig2.Refused, match="sealed word"):
        wp10_fig2.run(fig.plan(), context(fig, launcher))
    assert not list(fig.raw.glob("driver-error-*.txt"))


@pytest.mark.parametrize("name", ["a0", "a01", "a1x", "A1", "a-1", "ab"])
def test_only_a_positive_attempt_number_names_an_attempt_directory(fig, name):
    """Final review (Task 13 m5): wp10_render.ATTEMPT_DIR is the one definition of an attempt directory's name."""
    (fig.raw / "a" / name / "evidence").mkdir(parents=True)
    (fig.raw / "a" / name / "evidence" / "job.json").write_text("{}", encoding="utf-8")
    launcher = Launcher([4, 4])
    assert wp10_fig2.run(fig.plan(), context(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    state = json.loads((fig.raw / "a" / "attempts.json").read_text())
    assert len([c for c in launcher.calls if "fig2-a" in c["argv"]]) == 2  # both launches were made: none was recovered
    assert [row["attempt"] for row in state["attempts"]] == [1, 2] and not any("recovered" in row for row in state["attempts"])
    assert state["refusals"] == [] and (fig.raw / "a" / name).is_dir()  # and that directory is not set aside either


def test_an_attempt_directory_is_recovered_from_its_artefacts(fig):
    assert wp10_fig2.run(fig.plan(), context(fig, Launcher())) == 0
    (fig.raw / "a" / "attempts.json").unlink()
    again = Launcher()
    assert wp10_fig2.run(fig.plan(), context(fig, again)) == 0 and again.calls == []
    assert [row["attempt"] for row in json.loads((fig.raw / "a" / "attempts.json").read_text())["attempts"]] == [1]


# =================================================================================================
# redress mode (Task 19, PM R297/R304): the same four images drawn with the A02 appearance
# =================================================================================================
PARENT_RUN = "wp1-parent-i27-s8-w1-s11"
CAPTURE_RECORD = {  # what the capture writes into every camera's frames.json redress_layers for all four layers
    "kept": tw.LAYERS, "deactivated_objects": 31, "reenabled_renderers": 4, "humanoid_avatars": 1, "pedestrian_avatars": 0,
    "gear_humanoid": 2, "gear_pedestrian": 0,
}  # fmt: skip


def redress_argvs(launcher):
    return {tw.option(tw.replay_args(c["argv"]), "--run-id"): tw.replay_args(c["argv"]) for c in launcher.calls}


def test_the_redress_plan_adds_the_record_the_layers_the_kinds_and_the_parent_item(fig, opened):
    plan = fig.rplan()
    assert plan["stops"] == [] and list(plan["items"]) == ["a", "bc", "d", "p"]
    assert plan["redress"] == {
        "layers": tw.LAYERS, "record": str(fig.record), "template": fig.template, "capture_patch_base": "d" * 40,
        "appearance_sentences": {"humanoid": tw.HUMANOID_SENTENCE, "pedestrian": tw.PEDESTRIAN_SENTENCE}, "reuse_parent": False,
    }  # fmt: skip
    for name, item in plan["items"].items():
        assert item["run_id"] == f"fig2-redress-{name}" and item["redress_layers"] == tw.LAYERS
        assert item["worktree"] == str(fig.redress_capture.worktree) and item["capture_patch_base"] == "d" * 40
        assert item["capture_pin"] == fig.redress_capture.pin and item["redress_record"] == str(fig.record)
        assert item["reuse"] is None if name == "p" else "reuse" not in item
    kinds = {name: item["redress_kinds"] for name, item in plan["items"].items()}
    assert kinds == {"a": ["humanoid"], "bc": ["pedestrian"], "d": ["pedestrian"], "p": ["pedestrian"]}
    assert wp10_fig2.appearance_sentences(plan["items"]["a"]) == {"humanoid": tw.HUMANOID_SENTENCE}
    assert wp10_fig2.appearance_sentences(plan["items"]["bc"]) == {"pedestrian": tw.PEDESTRIAN_SENTENCE}
    # the same frames as v1 (the rules are the same); the parent frame is an item of its own: the (d) parent's evidence, the same
    # top box as (d), TOP and FOLLOW at k = 0, and not the archived-appearance top_first.png of the WP10 deliverable
    v1 = fig.plan()
    for name in ("a", "bc", "d"):
        assert plan["items"][name]["cameras"] == v1["items"][name]["cameras"]
        assert [(i["name"], i["camera"], i["k"]) for i in plan["items"][name]["images"]] == [
            (i["name"], i["camera"], i["k"]) for i in v1["items"][name]["images"]
        ]  # fmt: skip
    p = plan["items"]["p"]
    assert p["evidence_dir"] == str(fig.parent_evidence) and p["cameras"] == {"top": [0], "follow": [0]}
    assert p["top_bounds"] == plan["items"]["d"]["top_bounds"] and p["top_bounds"]["argument"] == fig.parent_box["argument"]
    assert [(i["name"], i["camera"], i["k"], i["t_s"]) for i in p["images"]] == [("fig2_d_parent.png", "top", 0, 0.04)]
    assert p["source"] == {"run_id": PARENT_RUN, "evidence_dir": str(fig.parent_evidence)}
    assert plan["items"]["d"]["parent"]["image"] is None and plan["items"]["d"]["parent"]["deliverable_box_equal"] is True
    # rule (d) keeps the verbatim PM text; its parent-frame sentence says how the parent frame is made now
    assert plan["rules"]["d"] == wp10_fig2.RULE_D_TEXT_REDRESS and wp10_fig2.RULE_D in plan["rules"]["d"]
    assert "rendered again" in plan["rules"]["d"] and "deliverable's top_first.png" not in plan["rules"]["d"]
    assert plan["items"]["p"]["images"][0]["rule"] == plan["rules"]["d"] == plan["items"]["d"]["images"][0]["rule"]
    assert v1["rules"]["d"] == wp10_fig2.RULE_D_TEXT and v1["redress"] is None and "p" not in v1["items"]
    assert sealed_opened(opened) == [] and not SEALED_WORDS.search(json.dumps(plan))


def test_the_redress_texts_have_no_sealed_word():
    for text in (wp10_fig2.RULE_D_TEXT_REDRESS, wp10_fig2.RULE_D_TEXT_REDRESS_REUSED, wp10_fig2.RENDERING_REDRESS, *wp10_fig2.REDRESS_LIMITATIONS.values()):
        assert not SEALED_WORDS.search(text)


def test_the_redress_layers_are_checked_and_put_in_the_canonical_order(fig):
    assert fig.rplan(redress_layers=("gear_humanoid", "pedestrian", "humanoid"))["redress"]["layers"] == ["humanoid", "pedestrian", "gear_humanoid"]
    plan = fig.rplan(redress_layers=("humanoid",))
    assert all(item["redress_layers"] == ["humanoid"] for item in plan["items"].values())
    for bad in (("gear_humanoid",), ("humanoid", "humanoid"), ("humanoid", "grass"), ()):
        with pytest.raises(wp10_fig2.Refused, match="--redress-layers"):
            fig.rplan(redress_layers=bad)


def test_redress_mode_needs_the_apply_record_and_its_template(fig):
    import dataclasses

    with pytest.raises(wp10_fig2.Refused, match="no redress apply record"):
        fig.rplan(capture=dataclasses.replace(fig.redress_capture, redress_record=None))
    fig.record.write_text('{"template_sha256": {"base": "b"}}', encoding="utf-8")
    with pytest.raises(wp10_fig2.Refused, match="no redress template"):
        fig.rplan()
    fig.record.unlink()
    with pytest.raises(wp10_fig2.Refused, match="missing"):
        fig.rplan()


def test_the_redress_capture_must_be_clean_at_its_pin(fig):
    (fig.redress_capture.worktree / "DemoFrameCaptureV3.cs").write_text("// changed\n")
    with pytest.raises(wp10_fig2.Refused, match="pinned"):
        fig.rplan()


def test_the_redress_flags_are_the_batch_drivers_own(fig):
    """``wp10_render.replay_command`` puts the apply record and the layers after ``--water-surfaces``: the same two options in the
    same place, and replay_v3's own parser reads them (the layers in the canonical order)."""
    from video import wp10_render
    from video.replay_v3 import parse_args

    plan = fig.rplan(redress_layers=("gear_humanoid", "humanoid"))
    for name, item in plan["items"].items():
        out = fig.raw_redress / name / "a1"
        argv = wp10_fig2.replay_argv(item, out, "uv")
        batch = wp10_render.replay_command({
            "worktree": item["worktree"], "capture_patch_base": item["capture_patch_base"], "tstar_index": item["cameras"]["follow"][0],
            "top_bounds": item["top_bounds"], "redress_record": item["redress_record"], "redress_layers": item["redress_layers"],
            "record": None, "evidence_dir": item["evidence_dir"], "run_id": item["run_id"], "execution_index": 0, "job_seed": item["job_seed"],
        }, out, "uv")  # fmt: skip
        assert item["redress_layers"] == ["humanoid", "gear_humanoid"]
        assert argv[argv.index("--redress-record") :] == batch[batch.index("--redress-record") :]
        assert argv[argv.index("--water-surfaces") + 1] == "--redress-record"
        args = parse_args(argv[argv.index("video/replay_v3.py") + 1 :])
        assert args.redress_layers == ["humanoid", "gear_humanoid"] and args.redress_record == fig.record
        assert args.capture_patch_base == "d" * 40 and args.wp10 and args.playback and args.water_surfaces
    # the archived mode has neither option
    assert not {"--redress-record", "--redress-layers"} & set(wp10_fig2.replay_argv(fig.plan()["items"]["a"], fig.raw / "a" / "a1", "uv"))


def test_redress_run_makes_four_launches_and_delivers_to_v2_leaving_v1_alone(fig, opened):
    fig.deliver.mkdir(parents=True)
    (fig.deliver / "fig2.json").write_text('{"v1": true}', encoding="utf-8")  # the v1 delivery
    launcher = Launcher()
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, launcher)) == 0
    assert len(launcher.calls) == 4
    argvs = redress_argvs(launcher)
    assert sorted(argvs) == ["fig2-redress-a", "fig2-redress-bc", "fig2-redress-d", "fig2-redress-p"]
    for run_id, args in argvs.items():
        assert args[:8] == ["/usr/bin/uv", "run", "--project", str(fig.redress_capture.worktree), "--frozen", "python", "video/replay_v3.py", "--wp10"]
        assert tw.option(args, "--capture-patch-base") == "d" * 40 and tw.option(args, "--capture-episodes") == "hazard"
        assert tw.option(args, "--redress-record") == str(fig.record) and tw.option(args, "--redress-layers") == ",".join(tw.LAYERS)
        assert tw.option(args, "--out") == str(fig.raw_redress / run_id.removeprefix("fig2-redress-") / "a1")
        assert "--playback" in args and "--water-surfaces" in args
    assert tw.option(argvs["fig2-redress-p"], "--evidence-job") == str(fig.parent_evidence)
    assert tw.option(argvs["fig2-redress-p"], "--camera-bounds") == fig.parent_box["argument"]
    assert tw.option(argvs["fig2-redress-d"], "--evidence-job") == str(fig.mutant_evidence)
    lock = launcher.calls[3]["argv"]
    assert tw.option(lock, "--purpose") == "video-wp10-fig2-redress-p-a1" and lock[0] == str(fig.redress_capture.worktree / ".venv" / "bin" / "python")
    assert "video WP10 figure 2 fig2-redress-p a1" in lock
    # v1 untouched: its raw root was never made, its delivery is what it was
    assert not fig.raw.exists() and (fig.deliver / "fig2.json").read_text() == '{"v1": true}' and [p.name for p in fig.deliver.iterdir()] == ["fig2.json"]

    assert sorted(p.name for p in fig.deliver_redress.iterdir()) == sorted(wp10_fig2.DELIVERY_FILES)
    raw = fig.raw_redress
    assert (fig.deliver_redress / "fig2_a.png").read_bytes() == tw.png(749)
    assert (fig.deliver_redress / "fig2_b.png").read_bytes() == (raw / "bc" / "a1" / "frames" / "hazard" / "top" / "frame_000031.png").read_bytes()
    assert (fig.deliver_redress / "fig2_d_mutant.png").read_bytes() == tw.png(0)
    # the parent image is the launch p's frame, not the archived-appearance one of the WP10 deliverable (png(500))
    assert (fig.deliver_redress / "fig2_d_parent.png").read_bytes() == (raw / "p" / "a1" / "frames" / "hazard" / "top" / "frame_000000.png").read_bytes() == tw.png(0)
    with Image.open(fig.deliver_redress / "fig2_d_side_by_side.png") as image:
        assert image.size == (2 * SIZE[0], SIZE[1])

    doc = json.loads((fig.deliver_redress / "fig2.json").read_text())
    images = {i["name"]: i for i in doc["images"]}
    assert set(images) == {n for n in wp10_fig2.DELIVERY_FILES if n.endswith(".png")}
    for name, image in images.items():
        assert image["sha256"] == hashlib.sha256((fig.deliver_redress / name).read_bytes()).hexdigest()
    parent = images["fig2_d_parent.png"]
    assert (parent["run"], parent["launch"], parent["camera"], parent["k"]) == (PARENT_RUN, "fig2-redress-p/a1", "top", 0)
    assert parent["evidence_dir"] == str(fig.parent_evidence) and wp10_fig2.RULE_D in parent["rule"] and "rendered again" in parent["rule"]
    assert images["fig2_b.png"]["launch"] == "fig2-redress-bc/a1" and wp10_fig2.RULE_B in images["fig2_b.png"]["rule"]
    assert doc["rules"] == plan_rules(fig) and "redress appearance" in doc["rendering"]
    assert doc["redress"] == {
        "layers": tw.LAYERS, "template": fig.template, "record": str(fig.record), "capture_patch_base": "d" * 40,
        "appearance_sentences": {"humanoid": tw.HUMANOID_SENTENCE, "pedestrian": tw.PEDESTRIAN_SENTENCE},
        "parent_frame": {"launch": "fig2-redress-p/a1"},
    }  # fmt: skip
    # per launch: the layers the capture recorded (the contract's keys), what the telemetry has, the sentences that apply
    assert set(doc["launches"]) == {"a", "bc", "d", "p"}
    for name, kinds in {"a": ["humanoid"], "bc": ["pedestrian"], "d": ["pedestrian"], "p": ["pedestrian"]}.items():
        launch = doc["launches"][name]
        assert launch["redress_layers"] == CAPTURE_RECORD and set(launch["redress_layers"]) == set(wp10_fig2.REDRESS_LAYER_KEYS)
        assert launch["redress_kinds"] == kinds and list(launch["appearance_sentences"]) == kinds and launch["pose_check"]["ok"]
    assert doc["launches"]["a"]["appearance_sentences"] == {"humanoid": tw.HUMANOID_SENTENCE}
    assert doc["launches"]["bc"]["appearance_sentences"] == {"pedestrian": tw.PEDESTRIAN_SENTENCE}
    readme = (fig.deliver_redress / "README.md").read_text()
    for rule in (wp10_fig2.RULE_B, wp10_fig2.RULE_C, wp10_fig2.RULE_D):
        assert rule in readme
    for text in (tw.HUMANOID_SENTENCE, tw.PEDESTRIAN_SENTENCE, "dd" * 32, str(fig.record), "fig2-redress-p/a1", "redress appearance"):
        assert text in readme
    assert "archived appearance (no redress)" not in readme and "top_first.png of that WP10 deliverable" not in readme
    assert not SEALED_WORDS.search(readme) and not SEALED_WORDS.search(json.dumps(doc))
    assert sealed_opened(opened) == []


def plan_rules(fig):
    return fig.rplan()["rules"]


def test_a_layer_that_is_not_kept_has_no_appearance_sentence(fig):
    assert wp10_fig2.run(fig.rplan(redress_layers=("humanoid",)), rcontext(fig, Launcher())) == 0
    doc = json.loads((fig.deliver_redress / "fig2.json").read_text())
    assert doc["redress"]["layers"] == ["humanoid"]
    assert doc["launches"]["a"]["appearance_sentences"] == {"humanoid": tw.HUMANOID_SENTENCE}
    assert doc["launches"]["bc"]["appearance_sentences"] == {} and doc["launches"]["bc"]["redress_layers"]["kept"] == ["humanoid"]
    assert doc["launches"]["bc"]["redress_kinds"] == ["pedestrian"]  # what the telemetry has, drawn or not


def test_the_archived_mode_is_unchanged_by_the_redress_mode(fig):
    assert wp10_fig2.run(fig.plan(), context(fig, Launcher())) == 0
    doc = json.loads((fig.deliver / "fig2.json").read_text())
    assert "redress" not in doc and doc["rendering"] == wp10_fig2.RENDERING_ARCHIVED and doc["rules"]["d"] == wp10_fig2.RULE_D_TEXT
    assert all("redress_layers" not in launch and "appearance_sentences" not in launch for launch in doc["launches"].values())
    assert set(doc["launches"]) == {"a", "bc", "d"} and doc["images"][3]["name"] == "fig2_d_parent.png"
    assert doc["images"][3]["launch"] is None and doc["images"][3]["rule"] == wp10_fig2.RULE_D_TEXT
    readme = (fig.deliver / "README.md").read_text()
    assert "archived appearance (no redress)" in readme and "Appearance" not in readme and wp10_fig2.APPLIED_D in readme
    assert not fig.raw_redress.exists() and not fig.deliver_redress.exists()


def test_an_incomplete_parent_launch_is_retried_once_then_exhausted_and_kept_accepted_launches_are_not_repeated(fig):
    launcher = Launcher([0, 0, 0, 4, 4])
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    assert [tw.option(tw.replay_args(c["argv"]), "--out") for c in launcher.calls[3:]] == [str(fig.raw_redress / "p" / "a1"), str(fig.raw_redress / "p" / "a2")]
    state = json.loads((fig.raw_redress / "p" / "attempts.json").read_text())
    assert [row["result"] for row in state["attempts"]] == ["incomplete", "incomplete"] and state["run_id"] == "fig2-redress-p"
    assert not fig.deliver_redress.exists()
    again = Launcher()
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, again)) == wp10_fig2.EXIT_INCOMPLETE and again.calls == []


def test_a_pose_check_failure_of_the_parent_launch_is_a_render_defect_with_no_delivery(fig):
    actors = (fig.parent_evidence / "telemetry" / "actors.csv").read_text().replace(",car,chassis,dynamic_actor,0,", ",car,chassis,dynamic_actor,0.5,", 1)
    launcher = Launcher(replayed={"fig2-redress-p": actors})
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    assert json.loads((fig.raw_redress / "p" / "attempts.json").read_text())["render_defect"]["attempt"] == 1
    assert len(launcher.calls) == 4 and not fig.deliver_redress.exists()


@pytest.mark.parametrize(
    ("redress", "what"),
    [
        (lambda camera, record: {**record, "humanoid_avatars": 1 if camera == "top" else 2}, "different redress_layers"),  # two captures
        (lambda camera, record: {**record, "gear_removed": 3}, "keys the contract does not"),  # a key nothing delivers unseen
    ],
)
def test_a_capture_record_that_is_not_the_contracts_stops_the_delivery_not_the_launches(fig, redress, what):
    launcher = Launcher(redress=redress)
    lines = []
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, launcher, lines.append)) == wp10_fig2.EXIT_INCOMPLETE
    assert len(launcher.calls) == 4 and not fig.deliver_redress.exists()
    (trace,) = fig.raw_redress.glob("driver-error-*.txt")
    assert what in trace.read_text() and any("error (Defect)" in line for line in lines)
    # the four launches are accepted and kept
    assert all(json.loads((fig.raw_redress / n / "attempts.json").read_text())["attempts"][0]["result"] == "accepted" for n in ("a", "bc", "d", "p"))


def test_a_launch_whose_capture_wrote_no_redress_record_is_not_accepted(fig):
    launcher = Launcher([0, 0, 0, 0], redress=False)  # no redress_layers in the cameras' frames.json
    assert wp10_fig2.run(fig.rplan(), rcontext(fig, launcher)) == wp10_fig2.EXIT_INCOMPLETE
    state = json.loads((fig.raw_redress / "a" / "attempts.json").read_text())
    assert [row["result"] for row in state["attempts"]] == ["incomplete", "incomplete"]
    assert any("redress_layers" in reason for reason in state["attempts"][0]["reasons"])


# --- the parent frame from the redress batch's deliverable (--reuse-parent) ---------------------------
def write_batch_parent(fig, mutate=None):
    """The redress batch's deliverable of the (d) parent run: top_first.png, frames.json (layers, template, box, files), replay_check.json."""
    from video import wp10_render

    directory = fig.redress_deliver / PARENT_RUN
    directory.mkdir(parents=True)
    png_bytes = tw.png(321)
    (directory / "top_first.png").write_bytes(png_bytes)
    frames = {
        "run_id": PARENT_RUN, "redress_layers": dict(CAPTURE_RECORD), "redress_template": dict(fig.template),
        "top_camera": {"bounds_center": fig.parent_box["center"], "bounds_size": fig.parent_box["size"]},
        "files": [{"path": "top_first.png", "camera": "top", "capture_index": 0, "sha256": hashlib.sha256(png_bytes).hexdigest()}],
    }  # fmt: skip
    check = {"pose_check": wp10_render.pose_check(fig.parent_evidence, fig.parent_evidence)}
    if mutate is not None:
        mutate(frames, check, directory)
    if frames is not None:
        (directory / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
    if check is not None:
        (directory / "replay_check.json").write_text(json.dumps(check), encoding="utf-8")
    return directory


def test_reuse_parent_takes_the_batchs_top_first_png_and_launches_nothing_for_it(fig, opened):
    directory = write_batch_parent(fig)
    plan = fig.rplan(reuse_parent=True)
    assert plan["stops"] == [] and plan["redress"]["reuse_parent"] is True
    p = plan["items"]["p"]
    sha = hashlib.sha256(tw.png(321)).hexdigest()
    assert p["reuse"]["source"] == str(directory / "top_first.png") and p["reuse"]["sha256"] == sha and p["reuse"]["pose_check"]["ok"] is True
    assert plan["rules"]["d"] == wp10_fig2.RULE_D_TEXT_REDRESS_REUSED and "batch's top_first.png" in plan["rules"]["d"]
    launcher = Launcher()
    assert wp10_fig2.run(plan, rcontext(fig, launcher)) == 0
    assert len(launcher.calls) == 3 and not (fig.raw_redress / "p").exists()
    assert (fig.deliver_redress / "fig2_d_parent.png").read_bytes() == tw.png(321)
    with Image.open(fig.deliver_redress / "fig2_d_side_by_side.png") as image, Image.open(fig.deliver_redress / "fig2_d_parent.png") as left:
        assert image.convert("RGB").crop((0, 0, *SIZE)).tobytes() == left.convert("RGB").tobytes()
    doc = json.loads((fig.deliver_redress / "fig2.json").read_text())
    parent = {i["name"]: i for i in doc["images"]}["fig2_d_parent.png"]
    assert (parent["sha256"], parent["launch"], parent["frame"], parent["run"]) == (sha, None, str(directory / "top_first.png"), PARENT_RUN)
    assert wp10_fig2.RULE_D in parent["rule"] and "batch's top_first.png" in parent["rule"]
    assert doc["redress"]["parent_frame"] == {"reused_from": str(directory / "top_first.png"), "sha256": sha}
    reused = doc["launches"]["p"]
    assert reused["reused"]["deliverable"] == str(directory) and reused["redress_layers"] == CAPTURE_RECORD and reused["pose_check"]["ok"]
    assert reused["appearance_sentences"] == {"pedestrian": tw.PEDESTRIAN_SENTENCE}
    readme = (fig.deliver_redress / "README.md").read_text()
    assert f"reused: the redress batch's `{directory / 'top_first.png'}`" in readme and not SEALED_WORDS.search(readme)
    assert sealed_opened(opened) == []


@pytest.mark.parametrize(
    ("mutate", "what"),
    [
        (lambda f, c, d: f.update(run_id="s31-other"), "another run's"),
        (lambda f, c, d: f.update(screen_marks={"rule": "wp10-rings/v1"}), "rings are drawn on it"),
        (lambda f, c, d: f["redress_layers"].update(kept=["humanoid"]), "kept"),
        (lambda f, c, d: f["redress_layers"].update(gear_removed=1), "keys the contract does not"),
        (lambda f, c, d: f.pop("redress_layers"), "redress_layers"),
        (lambda f, c, d: f["redress_template"].update(sha256="ee" * 32), "not the apply record's"),
        (lambda f, c, d: f.pop("redress_template"), "not the apply record's"),
        (lambda f, c, d: f["top_camera"]["bounds_size"].__setitem__(0, f["top_camera"]["bounds_size"][0] + 1), "top box is not the parent's"),
        (lambda f, c, d: f.update(files=[]), "does not list top_first.png"),
        (lambda f, c, d: f["files"][0].update(camera="follow"), "does not list top_first.png"),
        (lambda f, c, d: f["files"][0].update(capture_index=1), "does not list top_first.png"),
        (lambda f, c, d: f["files"][0].update(sha256="00" * 32), "not the file its frames.json lists"),
        (lambda f, c, d: (d / "top_first.png").write_bytes(tw.png(322)), "not the file its frames.json lists"),
        (lambda f, c, d: c["pose_check"].update(ok=False), "pose check is not ok"),
        (lambda f, c, d: c.pop("pose_check"), "pose check is not ok"),
    ],
)
def test_reuse_parent_is_a_stop_unless_it_is_the_same_drawing_byte_checked(fig, mutate, what):
    write_batch_parent(fig, mutate)
    plan = fig.rplan(reuse_parent=True)
    (stop,) = plan["stops"]
    assert stop.startswith("(p) --reuse-parent:") and what in stop and not SEALED_WORDS.search(stop)
    with pytest.raises(wp10_fig2.Refused, match="stop"):
        wp10_fig2.run(plan, rcontext(fig, Launcher()))
    assert not fig.raw_redress.exists() or not list(fig.raw_redress.glob("*/a1"))  # nothing launched


@pytest.mark.parametrize("missing", ["frames.json", "replay_check.json", "directory"])
def test_reuse_parent_without_the_batch_deliverable_is_a_stop_not_a_traceback(fig, missing):
    directory = write_batch_parent(fig)
    if missing == "directory":
        import shutil

        shutil.rmtree(directory)
    else:
        (directory / missing).unlink()
    (stop,) = fig.rplan(reuse_parent=True)["stops"]
    assert stop.startswith("(p) --reuse-parent:") and "FileNotFoundError" in stop and "without the option" in stop
    assert fig.rplan()["stops"] == []  # without the option the parent is rendered: no stop


def test_a_ringed_batch_deliverable_is_not_the_parent_frame_but_the_option_off_still_renders_it(fig):
    write_batch_parent(fig, lambda f, c, d: f.update(screen_marks={"rule": "wp10-rings/v1"}))
    assert fig.rplan(reuse_parent=True)["stops"] != [] and fig.rplan()["stops"] == []


# --- the command line ---------------------------------------------------------------------------------
def test_plan_redress_cli_writes_its_plan_below_the_redress_raw_root_and_launches_nothing(fig, monkeypatch, capsys):
    monkeypatch.setattr(wp10_fig2, "launch", lambda *a, **k: pytest.fail("plan launched"))
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT_REDRESS", fig.raw_redress)
    out = fig.raw_redress / "plan-check"
    inputs = fig.inputs(redress_capture=fig.redress_capture, redress_deliver=fig.redress_deliver)
    rc = wp10_fig2.main_with(["plan", "--redress", "--redress-layers", "gear_humanoid,humanoid", "--out-dir", str(out)], inputs)
    text = capsys.readouterr().out
    assert rc == 0
    doc = json.loads((out / "plan.json").read_text())
    assert doc["redress"]["layers"] == ["humanoid", "gear_humanoid"] and list(doc["items"]) == ["a", "bc", "d", "p"]
    assert doc["capture_worktree"][str(fig.redress_capture.worktree)]["pin"] == fig.redress_capture.pin
    assert "redress: layers humanoid,gear_humanoid" in text and "fig2_d_parent.png" in text and "(p) launch fig2-redress-p" in text
    assert "appearance sentences: humanoid" in text and not SEALED_WORDS.search(text)
    assert sorted(p.name for p in fig.raw_redress.iterdir()) == ["plan-check"] and not fig.raw.exists()
    # the v1 raw root is not a place for a redress plan
    rc = wp10_fig2.main_with(["plan", "--redress", "--out-dir", str(fig.raw / "x")], inputs)
    assert rc == wp10_fig2.EXIT_REFUSED and "not below" in capsys.readouterr().out and not fig.raw.exists()


def test_plan_redress_without_options_goes_to_the_redress_raw_root_and_the_reuse_line_names_the_frame(fig, monkeypatch, capsys):
    write_batch_parent(fig)
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT_REDRESS", fig.raw_redress)
    inputs = fig.inputs(redress_capture=fig.redress_capture, redress_deliver=fig.redress_deliver)
    assert wp10_fig2.main_with(["plan", "--redress", "--reuse-parent"], inputs) == 0
    text = capsys.readouterr().out
    assert (fig.raw_redress / "plan.json").is_file() and "reused from the redress batch (--reuse-parent)" in text
    assert f"no launch: {fig.redress_deliver / PARENT_RUN / 'top_first.png'}" in text


@pytest.mark.parametrize("flags", [["--redress-layers", "humanoid"], ["--reuse-parent"]])
@pytest.mark.parametrize("command", ["plan", "run"])
def test_the_redress_options_need_redress(fig, command, flags):
    with pytest.raises(SystemExit) as exc:
        wp10_fig2.main_with([command, *flags], fig.inputs())
    assert exc.value.code == 2


def test_a_bad_layer_list_is_refused_at_the_command_line(fig):
    with pytest.raises(SystemExit):
        wp10_fig2.main_with(["plan", "--redress", "--redress-layers", "gear_humanoid"], fig.inputs())


def test_run_redress_uses_the_redress_roots_through_the_real_command(fig, monkeypatch):
    launcher = Launcher()
    monkeypatch.setattr(wp10_fig2, "launch", launcher)
    monkeypatch.setattr(wp10_fig2, "FRAME_SIZE", SIZE)
    monkeypatch.setattr(wp10_fig2.shutil, "which", lambda name: "/usr/bin/uv")
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT", fig.raw)
    monkeypatch.setattr(wp10_fig2, "RAW_ROOT_REDRESS", fig.raw_redress)
    monkeypatch.setattr(wp10_fig2, "DELIVER_ROOT", fig.deliver)
    monkeypatch.setattr(wp10_fig2, "DELIVER_ROOT_REDRESS", fig.deliver_redress)
    inputs = fig.inputs(redress_capture=fig.redress_capture, redress_deliver=fig.redress_deliver)
    assert wp10_fig2.main_with(["run", "--redress"], inputs) == 0
    assert len(launcher.calls) == 4 and (fig.raw_redress / "plan.json").is_file() and (fig.raw_redress / "wp10_fig2.log").is_file()
    assert sorted(p.name for p in fig.deliver_redress.iterdir()) == sorted(wp10_fig2.DELIVERY_FILES)
    assert not fig.deliver.exists() and not fig.raw.exists()


def test_the_redress_constants_are_the_v4_redress_worktree_and_never_the_v1_roots():
    from video import wp10_render

    capture = wp10_fig2.REDRESS_CAPTURE
    assert capture is next(s for s in wp10_render.REDRESS_SOURCES if s.name == "parent")
    assert capture.worktree.name == "wp10-redress-wp1" and capture.redress_record == wp10_render.REDRESS_APPLY_ROOT / "v2" / "apply-wp1.json"
    assert capture.base == "e3ddc30b8ef1c1abee751a3a5a4075430a5720a2" and capture.pin == "7ec27980a78f46897a44b443ea9e9904562886ea"
    assert wp10_fig2.DELIVER_ROOT_REDRESS == Path("/mnt/cold/scenelab-isarc27/video/fig2/v2") and wp10_fig2.DELIVER_ROOT == Path("/mnt/cold/scenelab-isarc27/video/fig2/v1")
    assert wp10_fig2.RAW_ROOT_REDRESS == Path("/mnt/cold/scenelab-isarc27/video/raw/fig2-redress") and wp10_fig2.RAW_ROOT != wp10_fig2.RAW_ROOT_REDRESS
    assert wp10_fig2.Inputs().redress_capture is capture and wp10_fig2.Inputs().redress_layers is None
    assert wp10_render.REDRESS_LAYERS_DEFAULT == tuple(tw.LAYERS)  # the layers --redress asks for by default


# =================================================================================================
# the real inputs (read only)
# =================================================================================================
REAL = pytest.mark.skipif(not wp10_fig2.RUNS_ROOT.is_dir() or not wp10_fig2.WP1_ROOT.is_dir(), reason="no real WP17 / WP1 data here")


@REAL
def test_the_real_wp17_selections(opened):
    a = wp10_fig2.select_wp17_run(wp10_fig2.RUNS_ROOT, "i27-s5-w4")
    bc = wp10_fig2.select_wp17_run(wp10_fig2.RUNS_ROOT, "i27-s8-w4")
    assert (a["run_id"], a["seed"], a["execution_index"]) == ("s31-80d37374eeb33cc12856", 11, 0)
    assert a["evidence_dir"] == str(wp10_fig2.RUNS_ROOT / "s31-80d37374eeb33cc12856" / "evidence" / "execution-0")
    assert (bc["run_id"], bc["seed"], bc["execution_index"]) == ("s31-d72b9b3c314061faf7e8", 11, 0)
    assert sealed_opened(opened) == []


@REAL
def test_the_real_seven_candidates_and_their_differences(opened):
    rows = wp10_fig2.candidates(wp10_fig2.WP1_ROOT / "mutants" / "manifest.json")
    assert [r["mutant_id"] for r in rows] == [
        "load_floating__i27-s2-w1__scene_only", "load_lightened__i27-s2-w1__goal_and_scene",
        "pedestrian_behind__i27-s8-w1__goal_and_scene", "pedestrian_off_route__i27-s8-w1__goal_and_scene",
        "support_removed__i27-s2-w1__scene_only", "truck_off_road__i27-s8-w1__scene_only",
        "truck_off_road_left__i27-s8-w1__scene_only",
    ]  # fmt: skip
    # the redress mode's inputs: the archived mode stops at these parents (see test_the_real_plan); both read the box from them
    plan = wp10_fig2.plan_d(wp10_fig2.Inputs(redress_layers=wp10_fig2.REDRESS_LAYERS_DEFAULT))
    table = {c["mutant_id"]: c for c in plan["candidates"]}
    assert plan["selected"] == "pedestrian_behind__i27-s8-w1__goal_and_scene"
    assert [c["visible"] for c in plan["candidates"]] == [False, False, True, True, True, True, True]
    assert [d["path"] for d in table["load_floating__i27-s2-w1__scene_only"]["diff"]] == ["bodies[body_id=pick_box].pose.position.y"]
    behind = table["pedestrian_behind__i27-s8-w1__goal_and_scene"]["visible_changes"]
    assert {(c["object"], c["id"], tuple(c["changes"]), tuple(c["parent_xz"]), tuple(c["mutant_xz"]), c["in_top_box"]) for c in behind} == {
        ("actor", "pedestrian", ("position_z",), (-4.0, 50.0), (-4.0, -20.0), True),
        ("body", "pedestrian", ("position_z",), (-4.0, 50.0), (-4.0, -20.0), True),
    }  # fmt: skip
    removed = table["support_removed__i27-s2-w1__scene_only"]["visible_changes"]
    assert [(c["id"], c["changes"]) for c in removed] == [("table", ["removed"])]
    assert plan["parent"]["box"]["min"] == [-5.093591, 0.0, -1.102772]
    assert plan["parent"]["box"]["max"] == [4.993709, 0.875, 51.07525]
    assert plan["parent"]["deliverable_box_equal"] is True
    assert plan["evidence_dir"] == str(wp10_fig2.WP1_ROOT / "raw-mutants" / "pedestrian_behind__i27-s8-w1__goal_and_scene" / "s11-l1")
    assert sealed_opened(opened) == []


@REAL
def test_the_real_plan(opened):
    """Read only: (a) and (b)+(c) by their rules. (d) is a stop in the archived mode since the final layout (final review 3, I1):
    ``renders-raw`` holds the round-7 deliverables, whose frames.json carry ``screen_marks`` (and, for the pedestrian parent,
    ``redress_layers``), so the parent frame is not the archived appearance any more and is not copied."""
    plan = wp10_fig2.build_plan(wp10_fig2.Inputs())
    (stop,) = plan["stops"]
    assert stop.startswith("(d) ") and "screen_marks" in stop and "not the archived appearance any more" in stop
    assert set(plan["items"]) == {"a", "bc"}
    bc = plan["items"]["bc"]
    assert (bc["band"]["k"], bc["band"]["t_s"], bc["band"]["band"]) == (80, 3.24, [-1.002151, 0.931717])
    assert (bc["stop"]["k_moving"], bc["stop"]["k"], bc["stop"]["t_s"]) == (0, 119, 4.8)
    assert plan["items"]["a"]["images"][0]["k"] == 749
    assert sealed_opened(opened) == []
    assert not SEALED_WORDS.search(json.dumps(plan))


REAL_REDRESS = pytest.mark.skipif(
    not (wp10_fig2.REDRESS_CAPTURE.worktree.is_dir() and wp10_fig2.REDRESS_CAPTURE.redress_record.is_file()),
    reason="no real redress worktree / apply record here",
)


@REAL
@REAL_REDRESS
def test_the_real_redress_plan(opened):
    """Read only: the real apply record, the real redress worktree at its pin; the frames are v1's, the launches are the redress ones."""
    plan = wp10_fig2.build_plan(wp10_fig2.Inputs(capture=wp10_fig2.REDRESS_CAPTURE, redress_layers=wp10_fig2.REDRESS_LAYERS_DEFAULT))
    assert plan["stops"] == [] and list(plan["items"]) == ["a", "bc", "d", "p"]
    assert plan["redress"]["layers"] == tw.LAYERS and plan["redress"]["capture_patch_base"] == wp10_fig2.REDRESS_CAPTURE.base
    assert plan["redress"]["template"] == {
        "sha256": "dd01ffc6d8b7b8932aaf11688ae2e6ecb8e5693429d7a40c2cc3734a61d1fd97", "origin": "computed",
        "base_sha256": "ebbb482e66459ed1412f76106280fdb0524188527ee09568dd84ca0c4c4eb86b",
    }  # fmt: skip
    items = plan["items"]
    assert {name: item["run_id"] for name, item in items.items()} == {n: f"fig2-redress-{n}" for n in ("a", "bc", "d", "p")}
    assert [items[n]["cameras"] for n in ("a", "bc", "d", "p")] == [
        {"top": [749], "follow": [749]}, {"top": [80], "follow": [119]}, {"top": [0], "follow": [0]}, {"top": [0], "follow": [0]},
    ]  # fmt: skip
    assert {n: items[n]["redress_kinds"] for n in items} == {"a": ["humanoid"], "bc": ["pedestrian"], "d": ["pedestrian"], "p": ["pedestrian"]}
    assert items["p"]["evidence_dir"] == str(wp10_fig2.WP1_ROOT / "raw-parents" / "parent__i27-s8-w1" / "s11-l1") and items["p"]["job_seed"] == 11
    assert items["p"]["top_bounds"] == items["d"]["top_bounds"] and items["d"]["parent"]["image"] is None
    assert all(item["worktree"] == str(wp10_fig2.REDRESS_CAPTURE.worktree) and item["capture_pin"] == wp10_fig2.REDRESS_CAPTURE.pin for item in items.values())
    assert all(item["redress_layers"] == tw.LAYERS and item["redress_record"] == str(wp10_fig2.REDRESS_CAPTURE.redress_record) for item in items.values())
    assert sealed_opened(opened) == [] and not SEALED_WORDS.search(json.dumps(plan))
