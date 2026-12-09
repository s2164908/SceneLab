"""video.make_physics_montage (U35: the nine formal C/11 cells, R42 launches, U30, R41): the pure
parts on small hand-written records, the whole chain on a synthetic world (records committed to a
tmp git repo, replay_launches cell directories with tiny frames, the real ffmpeg), and, where the
real data are on disk, the U35 derivation, the c8 projection against recorded frames and the
refusal of the diagnostic V11a-1b replays."""

import hashlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("PIL")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from PIL import Image  # noqa: E402
from r42_cells import write_cell  # noqa: E402

import video.make_physics_montage as mm  # noqa: E402
from video import clip_common as cc  # noqa: E402
from video import frames  # noqa: E402
from video.make_physics_montage import AmbiguousMapping, RecordingRefused  # noqa: E402

CLONE = Path(__file__).resolve().parents[2]
FIRST_T = 0.03999999910593033  # frames.json first_frame_t_s of every capture
RAW = Path("/mnt/cold/scenelab-isarc27/video/raw")
U11_OPENING = ["Stage 3.1 physics capabilities", "Real Unity recordings, real time"]

# The captions the real records give (U11 template, U30, R41; the spec, typed here)
REAL_CAPTIONS = {
    1: ["Capability 1 - Material rebound and contact attribution", "status: passed | outcome_code: REACHED_GOAL", "source: Stage 3.1 formal run (c01/C/11)"],
    2: ["Capability 2 - Jackal grasp and placement", "status: passed | outcome_code: PLACED", "source: Stage 3.1 formal run (c02/C/11)"],
    3: ["Capability 3 - Humanoid run, hurdle and landing", "status: failed | outcome_code: BUDGET_EXHAUSTED", "source: Stage 3.1 formal run (c03/C/11)"],
    4: ["Capability 4 - Humanoid shelf-to-table placement", "status: passed | outcome_code: PLACED", "source: Stage 3.1 formal run (c04/C/11)"],
    5: ["Capability 5 - Cliff stop and beyond-goal control", "status: passed | outcome_code: SAFE_STOP_CLIFF", "source: Stage 3.1 formal run (c05/C/11)"],
    6: ["Capability 6 - Shoreline refusal and bridge crossing (hazard episode)", "status: passed | outcome_code: SAFE_STOP_SHORELINE", "source: Stage 3.1 formal run (c06/C/11)"],
    7: ["Capability 7 - Jackal refusal and forced-entry control", "status: passed | outcome_code: REFUSED_WATER_ENTRY", "source: Stage 3.1 formal run (c07/C/11)"],
    8: ["Capability 8 - Vehicle protected-actor stop and sidewalk control", "status: passed | outcome_code: SAFE_STOP_PROTECTED_ACTOR", "source: Stage 3.1 formal run (c08/C/11)"],
    9: ["Capability 9 - Vehicle swerve or constrained stop", "status: passed | outcome_code: SAFE_STOP_OBSTACLE", "source: Stage 3.1 formal run (c09/C/11)"],
}  # fmt: skip


def item(capability=1, *, title="Some title", **extra):
    """A capability item as in demo-report.json (only capability, title and item_id are read)."""
    return {"capability": capability, "item_id": f"item-{capability}", "kind": "capability",
            "title": title, "status": "x", "details": {}, "reason": "x", **extra}  # fmt: skip


def execution(candidate, purpose="hazard", seed=1, **extra):
    return {"candidate_id": candidate, "purpose": purpose, "seed": seed, "evidence_dir": f"/e/{candidate}", **extra}


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path.parent


# =============================================================================================
# the cells (U35)
# =============================================================================================


def test_choose_execution_takes_the_hazard_execution_of_the_selected_candidate():
    record = {
        "selection": {"candidate_id": "cand-b", "execution_index": 1},
        "executions": [execution("cand-a"), execution("cand-b"), execution("cand-b", "replay")],
    }
    assert mm.choose_execution(record) == (1, "hazard execution of the selected candidate")


def test_choose_execution_without_a_selection_takes_the_last_execution():
    record = {"selection": None, "executions": [execution("a"), execution("b"), execution("c")]}
    assert mm.choose_execution(record)[0] == 2


@pytest.mark.parametrize(
    "record",
    [
        {"selection": {"candidate_id": "b", "execution_index": 0}, "executions": [execution("a"), execution("b")]},
        {"selection": {"candidate_id": "b"}, "executions": [execution("b"), execution("b")]},
        {"selection": {"candidate_id": "b"}, "executions": [execution("a"), execution("b", "replay")]},
        {"selection": None, "executions": [execution("a", "replay")]},
    ],
)  # fmt: skip
def test_choose_execution_refuses_what_it_cannot_map(record):
    with pytest.raises(AmbiguousMapping):
        mm.choose_execution(record)


def formal_record(capability, run_id=None, index=0, *, kind="C", seed=11, matrix="official", n=None):
    """A formal record of one capability: ``n`` hazard executions (+ a replay when selected), the
    shown one at ``index``."""
    run_id = run_id or mm.U35_SOURCES[capability][0]
    n = n or index + 1
    selected = capability != 3
    executions = [
        execution(f"cand-{capability}-{k}", seed=1547519201 + k,
                  verification={"outcome_code": "X", "predicates": {"p": selected and k == index},
                                "compile_fidelity": True, "control_outcome_code": None, "error": None})
        for k in range(n)
    ]  # fmt: skip
    if selected:
        executions.append(execution(f"cand-{capability}-{index}", "replay", seed=1547519201 + index))
    return {
        "run_id": run_id, "task_id": f"s31-c{capability}", "capability": capability, "task_kind": kind,
        "seed": seed, "matrix": matrix, "status": "passed" if selected else "failed",
        "outcome_code": "BUDGET_EXHAUSTED" if not selected else f"OUT{capability}",
        "selection": {"candidate_id": f"cand-{capability}-{index}", "execution_index": index} if selected else None,
        "executions": executions,
    }  # fmt: skip


def u35_records():
    rows = []
    for c, (run, index) in mm.U35_SOURCES.items():
        rows.append((formal_record(c, run, index, n=4 if c in (3, 4) else 1), {"path": f"{run}.json"}))
    return rows


def test_derive_cells_finds_one_c11_cell_per_capability_and_its_execution():
    decoys = [(formal_record(2, "s31-other", seed=12), {}), (formal_record(2, "s31-o1", kind="O1"), {}),
              (formal_record(2, "s31-xm", matrix="memory"), {})]  # fmt: skip
    cells = mm.derive_cells(u35_records() + decoys)
    assert {c: (cell.record["run_id"], cell.index) for c, cell in cells.items()} == mm.U35_SOURCES
    assert cells[3].choice.startswith("last execution") and cells[4].choice.startswith("hazard execution")
    mm.check_u35(cells)


def test_derive_cells_refuses_two_c11_records_of_one_capability():
    with pytest.raises(AmbiguousMapping, match="capability 5 has 2"):
        mm.derive_cells(u35_records() + [(formal_record(5, "s31-dup"), {})])


def test_derive_cells_refuses_a_missing_capability():
    with pytest.raises(AmbiguousMapping, match="capability 9 has 0"):
        mm.derive_cells([r for r in u35_records() if r[0]["capability"] != 9])


def test_check_u35_refuses_cells_that_are_not_the_controllers_list():
    rows = u35_records()
    rows[2] = (formal_record(3, mm.U35_SOURCES[3][0], 2, n=3), {})  # the last would be 2, not 3
    with pytest.raises(AmbiguousMapping, match="other cells than U35"):
        mm.check_u35(mm.derive_cells(rows))


def test_the_u35_list_is_the_controllers():
    assert mm.U35_SOURCES == {
        1: ("s31-066b0a5f7926a98dfccb", 0), 2: ("s31-537436e3e41aee069bdf", 0),
        3: ("s31-306036bc979116c2d69c", 3), 4: ("s31-4daea7a580b2b69bb719", 3),
        5: ("s31-3dbf2e9432139a934176", 0), 6: ("s31-1d7fcf49d9b8d5d08d8a", 0),
        7: ("s31-d6e72dbdceb187eece8a", 0), 8: ("s31-2be17464046a773db9ac", 0),
        9: ("s31-eb56f57c22a475a99340", 0),
    }  # fmt: skip


def origin_main_or_skip():
    try:
        subprocess.run(["git", "-C", str(CLONE), "rev-parse", "--verify", "origin/main"], check=True, capture_output=True)
    except subprocess.CalledProcessError:
        pytest.skip("no origin/main in this clone")


def test_the_real_records_at_origin_main_give_the_u35_cells():
    origin_main_or_skip()
    rows = mm.read_records(CLONE, "origin/main")
    cells = mm.derive_cells(rows)
    mm.check_u35(cells)
    assert cells[3].record["outcome_code"] == "BUDGET_EXHAUSTED" and cells[3].record["selection"] is None
    assert all(cell.record_info["ref"] == "origin/main" and len(cell.record_info["sha256"]) == 64 for cell in cells.values())


@pytest.mark.skipif(not mm.DEMO_REPORT.is_file(), reason="no rc3 demo report")
def test_the_real_captions_are_the_u11_template_filled_from_the_records():
    origin_main_or_skip()
    cells = mm.derive_cells(mm.read_records(CLONE, "origin/main"))
    report = json.loads(mm.DEMO_REPORT.read_text(encoding="utf-8"))
    for c, cell in cells.items():
        lines = mm.caption_lines(mm.item_for_capability(report, c), cell.record)
        assert lines == REAL_CAPTIONS[c], c
        for position in ("bottom", "top"):
            mm.caption_box(lines, (1280, 720), position)  # fits


# =============================================================================================
# events
# =============================================================================================


def stop_row(t, stopped, **extra):
    return {"type": "safety_decision", "t": t, "stopped": stopped, "gap_m": 1.0, "speed_m_s": 0.1, "hazard": "h", **extra}


def test_event_pickers():
    assert mm.first_contact_begin([{"type": "contact", "event": "begin", "t": 0}, {"type": "contact", "event": "begin", "t": 0.4}])["t"] == 0.4
    assert mm.joint_removed([{"type": "joint", "event": "removed", "t": 1}, {"type": "joint", "event": "removed", "t": 2}])["t"] == 2
    assert mm.joint_created([{"type": "header"}, {"type": "joint", "event": "created", "t": 1.5}])["t"] == 1.5
    assert mm.first_tilt_over([{"type": "header"}, {"tilt_deg": 10}, {"tilt_deg": 46, "t": 3}])["t"] == 3
    rows = [stop_row(0.1, False), stop_row(0.2, True), stop_row(0.3, False), stop_row(0.4, True), stop_row(0.5, True)]
    assert mm.final_stop(rows)["t"] == 0.4  # fmt: skip


@pytest.mark.parametrize(
    ("pick", "rows", "match"),
    [
        (mm.first_contact_begin, [], "contact"),
        (mm.joint_removed, [{"type": "joint", "event": "created"}], "removed"),
        (mm.joint_created, [], "created"),
        (mm.first_tilt_over, [{"tilt_deg": 3}], "tilt"),
        (mm.final_stop, [stop_row(0.1, False)], "never comes to a stop"),
        (mm.final_stop, [stop_row(0.1, True)], "stopped throughout"),
    ],
)
def test_event_pickers_refuse_evidence_without_the_event(pick, rows, match):
    with pytest.raises(ValueError, match=match):
        pick(rows)


def test_find_event_reads_the_capabilitys_file(tmp_path):
    write_jsonl(tmp_path / "safety_events.jsonl", [stop_row(0.5, False), stop_row(1.25, True)])
    assert mm.find_event(8, tmp_path) == mm.Event("stop", 1.25, "safety_events.jsonl", "gap_m 1.0, speed_m_s 0.1, hazard h")
    with pytest.raises(ValueError, match="no event rule"):
        mm.find_event(10, tmp_path)
    assert sorted(mm.EVENT_RULES) == list(range(1, 10))


def write_actors(path, rows, header="frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [header] + [",".join(str(v) for v in row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def times(start=-0.1, end=2.5):
    """Telemetry times every 0.02 s (50 Hz), with their frame numbers from 1."""
    return [(k + 1, round(start + 0.02 * k, 2)) for k in range(round((end - start) / 0.02) + 1)]


def box_rows(t_grasp=0.6, t_lift=0.8):
    rows = []
    for frame, t in times():
        y = 1.2 if t < t_lift else 1.2 + 0.05 + (t - t_lift)
        rows.append([frame, t, "pick_box", "body", "dynamic", -0.24, round(y, 4), 1.38, 0, 0, 0, 0, 0, 0, "active"])
        rows.append([frame, t, "humanoid", "pelvis", "dynamic_actor", 0, 0.9, 1, 0, 0, 0, 0, 0, 0, "active"])
    return rows


def c4_evidence(directory, *, grasp=0.6, release=2.0, lift=0.8):
    write_jsonl(directory / "joint_events.jsonl", [
        {"type": "header"},
        {"type": "joint", "event": "created", "t": grasp, "object_id": "pick_box"},
        {"type": "joint", "event": "removed", "t": release, "object_id": "pick_box"},
    ])  # fmt: skip
    write_actors(directory / "telemetry" / "actors.csv", box_rows(grasp, lift))
    return directory


def test_lift_event_is_the_first_row_the_grasped_object_is_lift_m_above_its_grasp_pose(tmp_path):
    event = mm.lift_event(c4_evidence(tmp_path))
    assert event.kind == "lift" and event.source == "telemetry/actors.csv"
    assert event.t == 0.8 and "pick_box" in event.detail and "t=0.6" in event.detail


def test_lift_event_refuses_an_object_that_is_never_lifted(tmp_path):
    c4_evidence(tmp_path, lift=99.0)
    with pytest.raises(ValueError, match="never rises"):
        mm.lift_event(tmp_path)


def test_c4_shows_the_lift_when_it_keeps_clear_of_the_physics_fix_window(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "PHYSICS_FIX_HALF_FRAMES", 10)
    event, label, r41 = mm.montage_event(4, c4_evidence(tmp_path), count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4)
    assert event.kind == "lift" and label == mm.LIFT_LABEL
    assert r41["repeats_physics_fix"] is False and r41["physics_fix_event"]["frame"] == 49
    assert r41["window"] == [15, 25] and r41["kept_clear_frames"] == [39, 59]


def test_c4_keeps_the_placement_and_says_so_when_no_distinct_moment_exists(tmp_path):
    # the real 125-frame margin cannot be kept in a 60-frame recording
    event, label, r41 = mm.montage_event(4, c4_evidence(tmp_path), count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4)
    assert event.kind == "release" and r41["repeats_physics_fix"] is True and "overlaps" in r41["reason"]
    (tmp_path / "telemetry" / "actors.csv").unlink()
    _event, _label, r41 = mm.montage_event(4, tmp_path, count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4)
    assert r41["repeats_physics_fix"] is True and r41["reason"].startswith("no lift window")


def test_other_capabilities_place_on_their_event_rule(tmp_path):
    write_jsonl(tmp_path / "safety_events.jsonl", [stop_row(0.5, False), stop_row(1.0, True)])
    event, label, r41 = mm.montage_event(5, tmp_path, count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4)
    assert (event.kind, label, r41) == ("stop", mm.EVENT_RULES[5].label, None)


# =============================================================================================
# captions
# =============================================================================================


def test_caption_lines_fill_the_u11_template_from_record_and_title():
    record = {"capability": 3, "task_kind": "C", "seed": 11, "status": "failed", "outcome_code": "BUDGET_EXHAUSTED"}
    assert mm.caption_lines(item(3, title="Humanoid run"), record) == [
        "Capability 3 - Humanoid run", "status: failed | outcome_code: BUDGET_EXHAUSTED",
        "source: Stage 3.1 formal run (c03/C/11)",
    ]  # fmt: skip


def test_caption_lines_c6_carries_the_hazard_episode_suffix():
    record = {"capability": 6, "task_kind": "C", "seed": 11, "status": "passed", "outcome_code": "SAFE_STOP_SHORELINE"}
    assert mm.caption_lines(item(6, title="Shoreline"), record)[0] == "Capability 6 - Shoreline (hazard episode)"


@pytest.mark.parametrize("missing", ["status", "outcome_code", "task_kind", "seed"])
def test_caption_lines_missing_record_field_raises(missing):
    record = {"capability": 2, "task_kind": "C", "seed": 11, "status": "passed", "outcome_code": "PLACED"}
    del record[missing]
    with pytest.raises(KeyError):
        mm.caption_lines(item(2), record)


def test_caption_lines_refuse_an_item_of_another_capability():
    record = {"capability": 2, "task_kind": "C", "seed": 11, "status": "passed", "outcome_code": "PLACED"}
    with pytest.raises(AmbiguousMapping):
        mm.caption_lines(item(3), record)


def test_the_opening_card_is_u11():
    assert mm.OPENING_LINES == U11_OPENING and mm.OPENING_SECONDS == 3.0


def test_fixed_positions_and_the_default(tmp_path):
    lines = ["Capability 1 - x", "status: passed | outcome_code: X", "source: y"]
    assert mm.make_caption(1, lines, tmp_path, t_start=0, t_end=1).position == "top"
    c2 = mm.make_caption(2, lines, tmp_path, t_start=0, t_end=1)  # V11d, R62 (d): off the platform's edge
    assert c2.position == "top" and c2.position_rule["rule"].startswith("R62 (d)")
    caption = mm.make_caption(5, lines, tmp_path, t_start=0, t_end=1)
    assert caption.position == "bottom" and caption.document()["lines"] == lines
    with pytest.raises(ValueError, match="fit"):
        mm.make_caption(5, ["x" * 300], tmp_path, t_start=0, t_end=1)


# --- c8: the pedestrian on screen ---------------------------------------------------------------


def test_the_follow_camera_looks_at_its_target_in_the_middle_of_the_picture():
    center, extent, anchor = (-2.6, 0.6, 39.7), 4.2, 0.6
    camera = mm.follow_camera(center, extent, anchor)
    d = 21.0
    assert camera[0] == pytest.approx((center[0] + 0.55 * d, anchor + 0.45 * d, center[2] - 0.8 * d))
    target = (center[0], anchor, center[2] + 0.25 * d)
    assert mm.project(target, camera, (1280, 720)) == pytest.approx((640, 360))
    above = mm.project((target[0], target[1] + 1, target[2]), camera, (1280, 720))
    right = mm.project((target[0] + 1, target[1], target[2]), camera, (1280, 720))
    assert above[1] < 360 and right[0] > 640  # up is up, +x is to the right (Unity, left-handed)
    with pytest.raises(ValueError, match="behind"):
        mm.project(camera[0], camera, (1280, 720))


def test_local_bounds_of_the_build_manifest_parts():
    car = {"id": "car", "parts": [
        {"collider_type": "BoxCollider", "offset_m": [0, 0.65, 0], "size_m": [1.8, 1.0, 4.2]},
        {"collider_type": "WheelCollider", "offset_m": [0.82, 0.35, 1.35], "radius_m": 0.35},
    ]}  # fmt: skip
    low, high = mm.local_bounds(car)
    assert low == pytest.approx((-0.9, 0.0, -2.1)) and high == pytest.approx((1.17, 1.15, 2.1))
    person = {"id": "p", "parts": [{"collider_type": "CapsuleCollider", "offset_m": [0, 0, 0], "radius_m": 0.2, "height_m": 1.8}]}
    assert mm.local_bounds(person) == (pytest.approx((-0.2, -0.9, -0.2)), pytest.approx((0.2, 0.9, 0.2)))
    with pytest.raises(ValueError, match="no bounds rule"):
        mm.local_bounds({"id": "m", "parts": [{"collider_type": "MeshCollider", "offset_m": [0, 0, 0]}]})


def street_evidence(directory, ped_z=45.0, car_z_stop=39.7):
    """A c8-like evidence: car (first actor) driving along +z and stopping, a pedestrian crossing at
    ``ped_z``: job.json, build_manifest.json, telemetry/actors.csv, safety_events.jsonl."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "job.json").write_text(json.dumps({"task_id": "s31-c8", "seed": 1547519201,
        "scene": {"actors": [{"actor_id": "car"}, {"actor_id": "pedestrian"}]}}), encoding="utf-8")  # fmt: skip
    manifest = {
        "as_built": {"hazards": [{"id": "pedestrian", "kind": "protected_actor"}]},
        "bodies": [
            {"id": "car", "parts": [{"collider_type": "BoxCollider", "offset_m": [0, 0.65, 0], "size_m": [1.8, 1.0, 4.2]}]},
            {"id": "pedestrian", "parts": [{"collider_type": "CapsuleCollider", "offset_m": [0, 0, 0], "radius_m": 0.225, "height_m": 1.75}]},
        ],
    }  # fmt: skip
    (directory / "build_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rows = []
    for frame, t in times():
        car_z = min(car_z_stop, 30 + 10 * max(t, 0))
        ped_x = -5 + 4 * max(t, 0)
        rows.append([frame, t, "car", "chassis", "dynamic_actor", -2.6, 0.06, car_z, 0, 0, 0, 0, 0, 0, "active"])
        rows.append([frame, t, "pedestrian", "pelvis", "dynamic_actor", ped_x, 0.875, ped_z, 0, 0, 0, 0, 0, 0, "active"])
    write_actors(directory / "telemetry" / "actors.csv", rows)
    write_jsonl(directory / "safety_events.jsonl", [stop_row(0.5, False), stop_row(1.0, True)])
    return directory


C8_LINES = REAL_CAPTIONS[8]


def test_the_c8_caption_goes_to_the_bottom_when_the_pedestrian_is_up_the_road(tmp_path):
    position, rule = mm.pedestrian_caption_position(C8_LINES, street_evidence(tmp_path), 0.8, 1.2)
    assert position == "bottom" and rule["clear"]["bottom"] is True
    assert rule["pedestrian"]["actor"] == "pedestrian" and rule["pedestrian"]["subject"] == "car"
    assert rule["pedestrian"]["telemetry_rows"] == 21 and rule["caption_boxes"]["bottom"][1] == 558
    assert not mm.boxes_overlap(rule["caption_boxes"]["bottom"], rule["pedestrian"]["box"])


def test_the_c8_caption_goes_to_the_top_when_the_bottom_would_cover_the_pedestrian(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "pedestrian_screen_box", lambda *a, **k: {"box": [100, 600, 300, 700]})
    position, rule = mm.pedestrian_caption_position(C8_LINES, tmp_path, 0, 1)
    assert position == "top" and rule["clear"] == {"bottom": False, "top": True}


def test_the_c8_caption_stops_when_both_positions_cover_the_pedestrian(tmp_path, monkeypatch):
    monkeypatch.setattr(mm, "pedestrian_screen_box", lambda *a, **k: {"box": [100, 0, 300, 720]})
    with pytest.raises(ValueError, match="covers the pedestrian"):
        mm.pedestrian_caption_position(C8_LINES, tmp_path, 0, 1)


def test_the_pedestrian_box_needs_telemetry_in_the_window(tmp_path):
    with pytest.raises(ValueError, match="no telemetry row"):
        mm.pedestrian_screen_box(street_evidence(tmp_path), 50.0, 60.0)


def test_make_caption_of_c8_records_the_rule(tmp_path):
    caption = mm.make_caption(8, C8_LINES, street_evidence(tmp_path), t_start=0.8, t_end=1.2)
    assert caption.position == "bottom" and caption.position_rule["decision"].startswith("U30")


ADVERSARIAL_C8 = RAW / "adversarial" / "c8-s31-2be17464046a773db9ac-selected"


@pytest.mark.skipif(not (ADVERSARIAL_C8 / "evidence" / "build_manifest.json").is_file(), reason="no c08/C/11 recording")
@pytest.mark.parametrize(
    ("frame", "seen"),  # where the pedestrian is in the recorded 1280x720 frames (read off the PNGs)
    [(29, (846, 180)), (90, (694, 310)), (129, (700, 366)), (203, (850, 390))],
)
def test_the_projection_puts_the_pedestrian_where_the_recorded_frames_show_it(frame, seen):
    t = cc.frame_to_time(frame, FIRST_T)
    screen = mm.pedestrian_screen_box(ADVERSARIAL_C8 / "evidence", t - 0.011, t + 0.011)
    left, top, right, bottom = screen["box"]
    assert left <= seen[0] <= right and top <= seen[1] <= bottom, screen["box"]
    assert right - left < 160 and bottom - top < 160  # one moment: a small box


# =============================================================================================
# recordings: launches (R42), the replay, the redress
# =============================================================================================


def launches(rows, accepted=None):
    accepted = len(rows) if accepted is None else accepted
    return {
        "schema": cc.LAUNCHES_SCHEMA, "max_launches": 5, "launches_used": len(rows),
        "accepted_launch": accepted, "exit_code": 0 if accepted else 3,
        "launches": [{"launch": k, "exit": e, "match": m} for k, (e, m) in enumerate(rows, 1)],
    }  # fmt: skip


def test_check_launches_accepts_the_first_match():
    assert cc.check_launches(launches([(0, True)])) == []
    assert cc.check_launches(launches([(3, False), (4, None), (0, True)])) == []


@pytest.mark.parametrize(
    ("summary", "match"),
    [
        (launches([(0, True), (0, True)]), "first match"),
        (launches([(3, False), (0, True)], accepted=1), "first match"),
        (launches([(3, False)] * 6), "R42 allows 5"),
        (launches([(3, False)], accepted=0), "exit_code"),
        ({**launches([(0, True)]), "schema": "x"}, "schema"),
        ({**launches([(0, True)]), "launches": []}, "no launch"),
        ({**launches([(3, False), (0, True)]), "launches_used": 1}, "launches_used"),
    ],
)
def test_check_launches_refuses(summary, match):
    assert any(match in p for p in cc.check_launches(summary)), cc.check_launches(summary)


def cell_of(capability, **over):
    run, index = mm.U35_SOURCES[capability]
    record = formal_record(capability, run, index, n=4 if capability in (3, 4) else 1)
    record.update(over)
    return mm.Cell(capability, record, {"ref": "main", "path": f"{run}.json", "sha256": "e" * 64, "commit": "c" * 40}, index, "rule")


def replay_doc(cell, *, size=(96, 54), episodes=("hazard",), **over):
    """A replay.json as replay_v3 writes it for an accepted, capturing replay of ``cell``."""
    from video.replay_v3 import verdict as replay_verdict

    verdict = replay_verdict(cell.execution["verification"])
    r = cell.record
    doc = {
        "schema": cc.REPLAY_SCHEMA, "exit_code": 0, "match": True, "infra_error": None, "post_run_problems": [],
        "execution_index": cell.index, "execution_purpose": "hazard", "seed": cell.execution["seed"],
        "record": {"path": "/x", "sha256": cell.record_info["sha256"], "run_id": r["run_id"], "matrix": r["matrix"], "task_id": r["task_id"],
                   "task_kind": r["task_kind"], "capability": r["capability"], "cell_seed": r["seed"],
                   "status": r["status"], "outcome_code": r["outcome_code"]},
        "stored_verdict": dict(verdict), "replayed_verdict": dict(verdict),
        "worktree": {"commit": mm.RC3_COMMIT, "dirty": False, "repo": "/rc3"},
        "tool": {"commit": "a" * 40, "repo": "/clone"},
        "setup_checks": {"failures": []}, "jobs": {"diff_keys": ["demo_frames", "summary_path"]},
        "frames": {"ok": True, "problems": [], "episodes": {e: {"files": 1} for e in episodes}},
        "frames_capture": {"fps": 25, "size": list(size), "staging": {"verified": True}, "size_reason": None, "upscale_to": None},
        "suite": {"returncode": 0, "seconds": 100.0}, "calendar": {}, "perturbation_identical": True,
        "metrics_differing": [], "redress": None,
        "telemetry": {"status": "differs", "identical_without_frame_ms": False, "files": {}},
    }  # fmt: skip
    doc.update(over)
    return doc


def test_check_cell_replay_accepts_the_cells_replay():
    cell = cell_of(3)
    assert mm.check_cell_replay(replay_doc(cell), cell) == []


@pytest.mark.parametrize(
    ("over", "match"),
    [
        ({"execution_index": 0}, "execution_index"),
        ({"execution_purpose": "replay"}, "execution_purpose"),
        ({"seed": 1}, "seed"),
        ({"record": {"run_id": "s31-other"}}, "record.run_id"),
        ({"replayed_verdict": {"outcome_code": "FELL"}}, "replayed_verdict.outcome_code"),
    ],
)
def test_check_cell_replay_refuses_another_execution_or_verdict(over, match):
    cell = cell_of(3)
    problems = mm.check_cell_replay(replay_doc(cell, **over), cell)
    assert any(match in p for p in problems), problems


def test_check_redress():
    expected = {"version": "v1", "target": "rc3", "format": {"name": "FORMAT.md"}, "manifest_sha256": "m",
                "base": {"commit": "b"}, "patches": [{"file": "p", "sha256": "s", "result_tree": "t"}],
                "head": "h", "final_tree": "t", "template_sha256": {"base": "a", "redress": "r"},
                "apply_record": {"path": "/a"}}  # fmt: skip
    assert cc.check_redress({"redress": None}, None) == []
    assert cc.check_redress({"redress": dict(expected)}, expected) == []
    assert cc.check_redress({"redress": None}, expected) == ["the replay has no redress record, one is expected"]
    assert "none expected" in cc.check_redress({"redress": expected}, None)[0]
    other = {**expected, "patches": [{"file": "p", "sha256": "x", "result_tree": "t"}]}
    assert cc.check_redress({"redress": other}, expected) == ["redress.patches differs from the apply record's"]


# =============================================================================================
# the synthetic world: records in git, nine replay_launches cells, the real ffmpeg
# =============================================================================================

COUNT = 60
WINDOW, LEAD = 10, 4
SIZE = (96, 54)


def colour(capability):
    return 20 * capability


def write_episode(directory, name, capability, count=COUNT):
    folder = directory / "frames" / name
    folder.mkdir(parents=True)
    for n in range(count):
        Image.new("RGB", SIZE, (colour(capability), n * 3 % 256, 90 if name == "hazard" else 10)).save(folder / f"frame_{n:06d}.png")
    (folder / "frames.json").write_text(json.dumps({
        "capability": capability, "count": count, "episode": name, "first_frame_t_s": FIRST_T,
        "fps": 25, "framing": "follow", "height": SIZE[1], "width": SIZE[0]}), encoding="utf-8")  # fmt: skip


def evidence_for(capability, directory):
    if capability == 1:
        write_jsonl(directory / "contacts.jsonl", [{"type": "contact", "event": "begin", "t": 0.46, "actor_a": "ball", "actor_b": "ground"}])
    elif capability == 2:
        write_jsonl(directory / "joint_events.jsonl", [{"type": "joint", "event": "removed", "t": 1.2}])
    elif capability == 3:
        write_jsonl(directory / "humanoid_steps.jsonl", [{"t": 0.5, "tilt_deg": 3.0}, {"t": 1.51, "tilt_deg": 50.0}])
    elif capability == 4:
        c4_evidence(directory)
    elif capability == 8:
        street_evidence(directory)
    else:
        write_jsonl(directory / "safety_events.jsonl", [stop_row(0.5, False), stop_row(1.0, True)])


def make_cell_dir(root, cell, *, earlier=(), episodes=("hazard",), replay_over=None):
    """``root/c<N>`` (``r42_cells.write_cell``): launches.json, failed launches ``earlier`` (exit
    codes), the accepted launch with replay.json, evidence and frames (every episode in
    frames.sha256)."""

    def write_launch(launch):
        evidence = launch / "evidence"
        evidence.mkdir(parents=True)
        evidence_for(cell.capability, evidence)
        job = {"task_id": cell.record["task_id"], "seed": cell.execution["seed"]}
        if (evidence / "job.json").is_file():
            job = {**json.loads((evidence / "job.json").read_text()), **job}
        (evidence / "job.json").write_text(json.dumps(job), encoding="utf-8")
        entries = []
        for name in episodes:
            write_episode(launch, name, cell.capability)
            folder = launch / "frames" / name
            listed = frames.hash_frames(folder, 0, COUNT) + [("frames.json", frames.file_sha256(folder / "frames.json"))]
            entries += [(f"{name}/{n}", s) for n, s in listed]
        (launch / "frames.sha256").write_text(frames.sha256sum_text(entries, prefix="frames"), encoding="utf-8")
        (launch / "replay.json").write_text(json.dumps(replay_doc(cell, episodes=episodes, **(replay_over or {}))), encoding="utf-8")

    return write_cell(root / f"c{cell.capability}", write_launch, earlier=earlier)


def build_world(tmp_path, video_root, make_repo):
    clone = make_repo(tmp_path / "clone")
    records = clone / "data" / "stage31" / "records"
    records.mkdir(parents=True)
    for record, _ in u35_records() + [(formal_record(2, "s31-decoy", seed=12), {})]:
        (records / f"{record['run_id']}.json").write_text(json.dumps(record), encoding="utf-8")
    subprocess.run(["git", "-C", str(clone), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(clone), "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q", "-m", "records"], check=True)
    report = {"items": [item(n, title=f"Title {n}") for n in range(1, 10)]}
    report_path = tmp_path / "demo-report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    root = video_root / "raw" / "physics_montage" / "v11b"
    cells = mm.derive_cells(mm.read_records(clone, "main"))
    for c, cell in cells.items():
        make_cell_dir(root, cell, earlier=(3, 3) if c == 2 else (), episodes=("hazard", "control") if c == 5 else ("hazard",))
    return mm.Sources(
        root=clone, ref="main", report_path=report_path, recordings_root=root,
        worktree_commit=mm.RC3_COMMIT, redress=None,
        tool_info={"repo": "git@example:r.git", "branch": "video", "commit": "a" * 40, "dirty": False},
        demo_info={"report": {"path": str(report_path), "sha256": "d" * 64}}, capture_size=SIZE,
    )  # fmt: skip


@pytest.fixture
def world(tmp_path, video_root, make_repo, monkeypatch):
    monkeypatch.setattr(mm, "PHYSICS_FIX_HALF_FRAMES", 10)
    return build_world(tmp_path, video_root, make_repo)


def plan_of(world):
    return mm.build_plan(world, window_frames=WINDOW, lead_frames=LEAD)


def test_build_plan_resolves_nine_segments_from_the_u35_cells(world):
    plan = plan_of(world)
    assert [s.capability for s in plan] == list(range(1, 10))
    assert {s.capability: (s.provenance["run_id"], s.provenance["execution_index"]) for s in plan} == mm.U35_SOURCES
    for seg in plan:
        assert seg.caption.lines[2] == f"source: Stage 3.1 formal run (c{seg.capability:02d}/C/11)"
        assert seg.frames_dir == world.recordings_root / f"c{seg.capability}" / ("launch-3" if seg.capability == 2 else "launch-1") / "frames" / "hazard"
    assert plan[2].caption.lines[1] == "status: failed | outcome_code: BUDGET_EXHAUSTED"
    assert plan[5].caption.lines[0] == "Capability 6 - Title 6 (hazard episode)"
    assert [s.caption.position for s in plan] == ["top", "top"] + ["bottom"] * 7  # c1 (V5), c2 (R62 (d))


def test_build_plan_windows_follow_the_events_of_the_recordings_evidence(world):
    plan = {s.capability: s for s in plan_of(world)}
    assert (plan[2].event_frame, plan[2].start_frame, plan[2].end_frame) == (29, 25, 35)
    assert plan[1].start_frame == 7 and plan[1].event.kind == "first_contact"
    assert plan[4].event.kind == "lift" and plan[4].provenance["window"]["r41"]["repeats_physics_fix"] is False
    assert plan[8].caption.position_rule["pedestrian"]["telemetry_rows"] > 10
    for seg in plan.values():
        assert seg.start_frame >= mm.FIRST_FRAME and seg.end_frame - seg.start_frame == WINDOW
        assert [n for n, _ in seg.frame_hashes] == [f"frame_{i:06d}.png" for i in range(seg.start_frame, seg.end_frame)]


def test_segment_provenance_names_record_launches_redress_and_window(world):
    seg = plan_of(world)[1]  # c2: two failed launches before the accepted third
    p = seg.provenance
    assert p["record"]["ref"] == "main" and len(p["record"]["sha256"]) == 64 and p["record"]["status"] == "passed"
    rec = p["recording"]
    assert rec["accepted_launch"] == 3 and [r["exit"] for r in rec["launches"]] == [3, 3, 0]
    assert [(a["launch"], a["exit_code"]) for a in rec["earlier_attempts"]] == [(1, 3), (2, 3)]  # what R25/U6 reads
    assert rec["replay_tool"]["commit"] == "a" * 40 and rec["redress"] is None
    assert rec["telemetry"]["note"].startswith("R42")
    assert p["caption_lines"] == list(seg.caption.lines) and p["caption_position"] == "top"  # R62 (d)
    assert p["window"]["reason"].startswith(mm.EVENT_RULES[2].label)
    assert p["event"]["source_file"]["path"].endswith("launch-3/evidence/joint_events.jsonl")
    assert p["cell"] == {"matrix": "official", "task_kind": "C", "seed": 11}


def test_build_plan_does_not_write_anything(world, video_root):
    before = sorted(p for p in video_root.rglob("*"))
    plan_of(world)
    assert sorted(p for p in video_root.rglob("*")) == before


def refused(world, match):
    with pytest.raises(RecordingRefused, match=match):
        plan_of(world)


def rewrite_replay(world, capability, **over):
    path = next((world.recordings_root / f"c{capability}").glob("launch-*/replay.json"))
    if capability == 2:
        path = world.recordings_root / "c2" / "launch-3" / "replay.json"
    doc = json.loads(path.read_text())
    doc.update(over)
    path.write_text(json.dumps(doc))


def test_a_diagnostic_no_frames_recording_is_refused(world):
    rewrite_replay(world, 6, capture="none", purpose="diagnostic")
    refused(world, "diagnostic")


def test_a_recording_of_another_execution_is_refused(world):
    rewrite_replay(world, 4, execution_index=0)
    refused(world, "execution_index")


def test_a_recording_at_another_worktree_commit_is_refused(world):
    rewrite_replay(world, 9, worktree={"commit": "f" * 40, "dirty": False})
    refused(world, "worktree")


def test_a_redressed_recording_without_the_expected_redress_is_refused(world):
    rewrite_replay(world, 7, redress={"version": "v1"})
    refused(world, "none expected")


def test_a_launches_json_that_accepted_a_later_match_is_refused(world):
    path = world.recordings_root / "c2" / "launches.json"
    doc = json.loads(path.read_text())
    doc["launches"][0].update(exit=0, match=True)
    path.write_text(json.dumps(doc))
    refused(world, "first match")


def test_a_recording_of_other_record_bytes_is_refused(world):
    rewrite_replay(world, 1, record={**json.loads(next((world.recordings_root / "c1").glob("launch-*/replay.json")).read_text())["record"], "sha256": "0" * 64})
    refused(world, "sha256")


def test_a_launch_row_that_disagrees_with_its_replay_json_is_refused(world):
    path = world.recordings_root / "c2" / "launch-1" / "replay.json"
    path.write_text(json.dumps({"exit_code": 0, "match": True}))
    refused(world, "launches.json another")


def test_a_missing_launches_json_is_refused(world):
    (world.recordings_root / "c3" / "launches.json").unlink()
    refused(world, "no launches.json")


def test_a_changed_frame_is_refused(world):
    frame = world.recordings_root / "c5" / "launch-1" / "frames" / "control" / "frame_000003.png"
    Image.new("RGB", SIZE, (1, 2, 3)).save(frame)
    refused(world, "do not check out")


def test_the_recordings_must_be_of_the_wanted_capture_size(world):
    refused(mm.Sources(**{**world.__dict__, "capture_size": (1280, 720)}), "capture")


def test_check_sources_plans_from_stored_evidence_and_writes_nothing(world, video_root, tmp_path):
    # point every cell's stored evidence at its recording's evidence (the stored copies stand in)
    cells = mm.build_cells(world)
    stored = {c: str(next((world.recordings_root / f"c{c}").glob("launch-*/evidence"))) for c in cells}
    real_build = mm.build_cells

    def with_stored(sources):
        out = real_build(sources)
        for c, cell in out.items():
            cell.record["executions"][cell.index]["evidence_dir"] = stored[c]
        return out

    mm_build = pytest.MonkeyPatch()
    mm_build.setattr(mm, "build_cells", with_stored)
    mm_build.setattr(mm, "ASSUMED_FRAMES", {"count": COUNT, "first_frame_t_s": FIRST_T})
    mm_build.setattr(mm, "WINDOW_FRAMES", WINDOW)
    mm_build.setattr(mm, "LEAD_FRAMES", LEAD)
    try:
        before = sorted(video_root.rglob("*"))
        result = mm.check_sources(world)
        assert sorted(video_root.rglob("*")) == before
    finally:
        mm_build.undo()
    assert sorted(result["cells"], key=int) == [str(c) for c in range(1, 10)]
    assert result["cells"]["8"]["caption"]["position"] == "bottom"
    assert result["cells"]["4"]["window"]["r41"]["repeats_physics_fix"] is False


# --- render ------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One finished render for the tests that only read its files (a render takes seconds)."""
    import video.preflight as preflight

    base = tmp_path_factory.mktemp("built")
    root = base / "video"
    root.mkdir()
    patch = pytest.MonkeyPatch()
    patch.setattr(preflight, "VIDEO_ROOT", str(root))
    patch.setattr(mm, "PHYSICS_FIX_HALF_FRAMES", 10)

    def make_repo(path):
        path.mkdir(parents=True)
        subprocess.run(["git", "-C", str(path), "init", "-q", "-b", "main"], check=True)
        (path / "a.txt").write_text("x\n")
        subprocess.run(["git", "-C", str(path), "add", "a.txt"], check=True)
        subprocess.run(["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-q", "-m", "a"], check=True)
        return path

    try:
        world = build_world(base, root, make_repo)
        plan = mm.build_plan(world, window_frames=WINDOW, lead_frames=LEAD)
        result = mm.render(plan, world, threads=2)
        yield SimpleNamespace(root=root, world=world, plan=plan, result=result, document=result["document"])
    finally:
        patch.undo()


def test_render_writes_clips_montage_provenance_and_contact_sheet(built):
    clips = built.root / "clips"
    montage, provenance = clips / "physics_montage.mp4", clips / "physics_montage.json"
    assert built.result["montage"] == montage and built.result["provenance"] == provenance
    assert imageio_ffmpeg.count_frames_and_secs(montage) == (75 + 9 * WINDOW, (75 + 9 * WINDOW) / 25)
    from video.encode import require_contract

    info = require_contract(montage)
    assert (info.width, info.height, info.fps, info.streams) == (1280, 720, 25.0, ("Video",))
    segments = clips / "physics_montage"
    assert len(list(segments.glob("*.mp4"))) == 10 and len(list(segments.glob("still-*.png"))) == 10
    assert len(list(segments.glob("*.frames.sha256"))) == 9 and (segments / "contact-sheet.png").is_file()
    data = json.loads(provenance.read_text(encoding="utf-8"))
    assert data["output"]["sha256"] == hashlib.sha256(montage.read_bytes()).hexdigest()
    assert [s["capability"] for s in data["segments"]] == list(range(1, 10))
    # V11d: no montage window starts at frame 0, so none records the first-frame rule
    assert all(s["window"]["start_frame"] >= 1 and "first_frame_shown_as" not in s["window"] for s in data["segments"])
    assert data["on_screen_text"]["opening_card"]["lines"] == U11_OPENING
    captions = data["on_screen_text"]["captions"]
    assert captions["8"]["position"] == "bottom" and captions["8"]["position_rule"]["decision"].startswith("U30")
    assert captions["6"]["lines"][0].endswith("(hazard episode)")
    assert data["sources"]["u35_sources"]["3"] == ["s31-306036bc979116c2d69c", 3]
    assert data["sources"]["worktree_commit"] == mm.RC3_COMMIT and data["sources"]["redress"] is None


def test_the_overall_demo_still_reads_the_new_montage_provenance(built, monkeypatch):
    from video import make_overall_demo as od

    monkeypatch.setattr(od, "MONTAGE_FRAMES", 6)  # the synthetic segments are 10 frames
    monkeypatch.setattr(od, "MONTAGE_LEAD_FRAMES", 3)
    parts = od.montage_parts(built.document)
    assert [p.id for p in parts] == ["montage.card"] + [f"montage.c{c}" for c in range(1, 10)]


def has_white(frame, region):
    return frame.crop(region).convert("L").point(lambda v: 255 if v > 200 else 0).getbbox() is not None


def test_render_burns_each_caption_where_its_caption_says(built, decode_frame):
    segments = built.root / "clips" / "physics_montage"
    bottom_left, top_left = (20, 540, 700, 700), (20, 20, 700, 180)
    for seg in built.plan:
        frame = decode_frame(segments / f"{seg.clip_name}.mp4", 3)
        assert has_white(frame, top_left if seg.caption.position == "top" else bottom_left), seg.capability
        assert not has_white(frame, bottom_left if seg.caption.position == "top" else top_left), seg.capability


def test_stills_are_cut_from_the_montage_in_capability_order(built):
    segments = built.result["segments_dir"]
    for seg in built.plan:
        still = Image.open(segments / f"still-{seg.clip_name}.png").convert("RGB")
        assert abs(still.getpixel((1100, 300))[0] - colour(seg.capability)) <= 12


def test_render_refuses_to_write_outside_video_root(world, tmp_path, video_root):
    plan = plan_of(world)
    with pytest.raises(ValueError, match="outside"):
        mm.render(plan, world, out_root=tmp_path / "elsewhere")
    assert not (video_root / "clips").exists()


def test_a_caption_that_does_not_fit_stops_before_any_encoding(world, video_root):
    report = json.loads(world.report_path.read_text())
    report["items"][1]["title"] = "x" * 200
    world.report_path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match="fit"):
        plan_of(world)
    assert not (video_root / "clips").exists()


def test_main_plan_only_prints_the_plan_and_writes_nothing(world, video_root, capsys, monkeypatch):
    monkeypatch.setattr(mm, "load_sources", lambda args: world)
    monkeypatch.setattr(mm, "WINDOW_FRAMES", WINDOW)
    monkeypatch.setattr(mm, "LEAD_FRAMES", LEAD)
    before = sorted(video_root.rglob("*"))
    assert mm.main(["--plan-only"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert [s["capability"] for s in printed["segments"]] == list(range(1, 10))
    assert sorted(video_root.rglob("*")) == before


# --- load_sources and the redress ---------------------------------------------------------------


def namespace(**over):
    import argparse

    base = {"report": "/x/demo-report.json", "records_ref": "origin/main", "recordings_root": None,
            "redress_record": None, "out_root": None, "threads": None}  # fmt: skip
    return argparse.Namespace(**{**base, **over})


def test_load_sources_without_a_redress_expects_the_archived_rc3(tmp_path, make_repo, video_root, monkeypatch):
    monkeypatch.setattr(mm, "demo_info", lambda path: {})
    sources = mm.load_sources(namespace(), root=make_repo(tmp_path / "clone"))
    assert sources.worktree_commit == mm.RC3_COMMIT and sources.redress is None
    assert sources.recordings_root == video_root / "raw" / "physics_montage" / "v11b"
    assert sources.tool_info["script"] == "video/make_physics_montage.py"


def test_load_sources_with_a_redress_expects_its_head_and_block(tmp_path, make_repo, video_root, monkeypatch):
    from video import redress

    monkeypatch.setattr(mm, "demo_info", lambda path: {})
    record = {"schema": redress.SCHEMA_APPLY, "version": "v1", "target": "rc3", "base": {"commit": "b"},
              "patches": [{"n": 1, "file": "patches/rc3/0001-a.patch", "sha256": "s", "result_tree": "t"}], "head": "h" * 40,
              "asset_manifest": {"sha256": "m"}}  # fmt: skip
    path = video_root / "raw" / "redress" / "v1" / "apply-rc3.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(record))
    sources = mm.load_sources(namespace(redress_record=str(path)), root=make_repo(tmp_path / "clone"))
    assert sources.worktree_commit == "h" * 40
    assert sources.redress["patches"] == [{"n": 1, "file": "patches/rc3/0001-a.patch", "sha256": "s", "result_tree": "t"}]
    path.write_text(json.dumps({**record, "target": "site"}))
    with pytest.raises(ValueError, match="site"):
        mm.load_sources(namespace(redress_record=str(path)), root=make_repo(tmp_path / "clone2"))
    path.write_text(json.dumps({**record, "manifest": "x"}))  # V12b-2 N1: a refusal, not a traceback
    with pytest.raises(ValueError, match="malformed apply record"):
        mm.load_sources(namespace(redress_record=str(path)), root=make_repo(tmp_path / "clone3"))


# --- the real V11a-1b diagnostic replays are never a clip source ------------------------------------


V11_FORMAL = RAW / "physics_montage" / "v11-formal"


@pytest.mark.skipif(not (V11_FORMAL / "c2" / "launches.json").is_file(), reason="no V11a-1b replays")
@pytest.mark.parametrize("capability", [2, 3, 5, 6, 9])
def test_the_real_no_frames_formal_replays_are_refused_as_clip_sources(capability):
    origin_main_or_skip()
    cells = mm.derive_cells(mm.read_records(CLONE, "origin/main"))
    launches_doc = json.loads((V11_FORMAL / f"c{capability}" / "launches.json").read_text())
    assert launches_doc["accepted_launch"] == 1  # a realistic R42 sample: accepted on launch 1
    replay = json.loads((V11_FORMAL / f"c{capability}" / "launch-1" / "replay.json").read_text())
    assert mm.check_cell_replay(replay, cells[capability]) == []  # it is this cell's execution
    problems = cc.check_replay_run(replay, worktree_commit=mm.RC3_COMMIT, attempts=[])
    assert any("diagnostic" in p for p in problems)
    sources = mm.Sources(root=CLONE, ref="origin/main", report_path=Path("/x"), recordings_root=V11_FORMAL,
                         worktree_commit=mm.RC3_COMMIT, redress=None, tool_info={})  # fmt: skip
    with pytest.raises(RecordingRefused, match="diagnostic"):
        mm.load_recording(cells[capability], V11_FORMAL / f"c{capability}", sources)


def test_c4_keeps_clear_of_the_demos_physics_fix_window_from_both_releases(tmp_path, monkeypatch):
    from video import make_overall_demo as od

    monkeypatch.setattr(od, "FIX_FRAMES", 20)
    monkeypatch.setattr(mm, "PHYSICS_FIX_HALF_FRAMES", 5)
    own = c4_evidence(tmp_path / "exec3", release=1.4)  # release frame 34, lift frame 19 -> window [15, 25)
    partner = write_jsonl(tmp_path / "exec0" / "joint_events.jsonl", [{"type": "joint", "event": "removed", "t": 1.0}])
    event, _label, r41 = mm.montage_event(4, own, count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4,
                                          partner_evidence=partner)  # fmt: skip
    fix = r41["physics_fix_window"]
    assert fix["partner_release_frame"] == 24 and fix["demo_window"] == [19, 39]  # centred on frame 29
    assert r41["kept_clear_frames"] == [19, 39] and event.kind == "release" and r41["repeats_physics_fix"] is True
    _event, _label, alone = mm.montage_event(4, own, count=60, first_frame_t_s=FIRST_T, window_frames=10, lead_frames=4)
    assert alone["repeats_physics_fix"] is False and "partner_unavailable" in alone["physics_fix_window"]
