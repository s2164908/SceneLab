"""render_narrated (task V12b-2): the V12 on-screen data and its burn guard (U32, U38), the plan in
frames from the timeline (never re-timed), the render-time checks (R46, R-V51, R41-N21, U26, the
300 s cap, the total), the narration mix (pinned wavs at the timeline's starts, loudness), and a
real render of a planned video from fixture sources (picture, AAC narration, srt beside, provenance).
"""

import copy
import hashlib
import json
import math
import re
import struct
import wave
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from video import clip_common as cc  # noqa: E402
from video import narrate  # noqa: E402
from video import render_narrated as rn  # noqa: E402
from video import render_sources as rs  # noqa: E402
from video.encode import encode_frames, require_contract  # noqa: E402

DRAFT = Path(
    "/home/user/.config/Claude/side-session-notes/local_a55fbb06-8faa-4916-b775-fc56079bb046/video-V12-narration-draft.md"
)
NOTES = Path(
    "/home/user/.config/Claude/side-session-notes/local_a55fbb06-8faa-4916-b775-fc56079bb046/video-V12b-narration.md"
)
# V11d (R62): the current timelines, over the pinned v2 wavs (v2's own are review cut v2's inputs)
NARRATION_ROOT = Path("/mnt/cold/scenelab-isarc27/video/raw/narration/v2b")
REAL_TIMELINES = all((NARRATION_ROOT / v / "timeline.json").is_file() for v in narrate.VIDEOS)
needs_timelines = pytest.mark.skipif(not REAL_TIMELINES, reason="the R62 timelines (raw/narration/v2b) are not on this machine")

# Typed here, not read from the code under test (V11d).
FIRST_FRAME_SHOWN_AS_1 = {"first_frame_shown_as": 1, "first_frame_reason": "Unity's first captured frame is not rendered (V11c (c)1)"}
# Typed here, not read from the code under test (U38 / PM, the notes).
D1 = "Display only: avatars, roads, water, gripper palm"
D2 = "Table and counter: 8 cm platforms"


@pytest.fixture(scope="module")
def data():
    return narrate.load_data()


@pytest.fixture(scope="module")
def onscreen():
    return rn.load_onscreen()


# =============================================================================================
# the data and the burn guard
# =============================================================================================


@pytest.mark.parametrize("video", narrate.VIDEOS)
def test_items_are_the_approved_data_line_for_line(data, onscreen, video):
    items = rn.check_items(onscreen, data, video)
    assert rn.item_lines(items) == rn.approved_lines(data, video)
    assert items and all(it["draft"] for it in items)


def test_every_item_cites_a_v12_draft_id(onscreen):
    known_new = set(onscreen["draft_ids_new"])
    pattern = re.compile(r"^(SW|PA|PL|PM|ST|PF|AD|OD)-\d+[a-d]?$|^P-D[12]$")
    for video, vd in onscreen["videos"].items():
        for it in vd["items"]:
            for d in it["draft"]:
                assert pattern.match(d) or d in known_new, (video, it)


def test_d1_and_d2_labels_are_the_approved_wording(onscreen):
    d1 = [it["text"] for vd in onscreen["videos"].values() for it in vd["items"] if it["kind"] == "d1_label"]
    d2 = [it["text"] for vd in onscreen["videos"].values() for it in vd["items"] if it["kind"] == "d2_label"]
    assert d1 and set(d1) == {D1}
    assert d2 and set(d2) == {D2}
    # D1 never in the pipe-only videos (not redressed, U29); once in the demo (option (a))
    for video in ("pipe_a_vs_d", "pipe_d_lineage", "system_walkthrough"):
        assert not [it for it in onscreen["videos"][video]["items"] if it["kind"] == "d1_label"]
    assert len([it for it in onscreen["videos"]["overall_demo"]["items"] if it["kind"] == "d1_label"]) == 1


@pytest.mark.skipif(not (DRAFT.is_file() and NOTES.is_file()), reason="the V12 proposal and notes are not here")
def test_every_burned_line_is_in_the_v12_proposal_or_the_notes(onscreen, data):
    """Each line is quoted in the approved proposal (§1 exact current text for K items, §2 for L
    items) or the PM-checked notes: in backticks, in double quotes or as a whole table cell. Still
    captions are record values (frames.json, U15 / U18), checked against the record at render."""
    assert hashlib.sha256(DRAFT.read_bytes()).hexdigest() == data["provenance"]["proposal"]["sha256"]
    assert hashlib.sha256(NOTES.read_bytes()).hexdigest() == data["provenance"]["notes"]["sha256"]
    texts = [p.read_text(encoding="utf-8").replace("\\|", "|") for p in (DRAFT, NOTES)]
    for vd in onscreen["videos"].values():
        for it in vd["items"]:
            for line in rn._lines(it["text"]):
                if it["kind"] == "still_captions":
                    assert re.fullmatch(r"interior_fixed, t = (0|10|20) s", line)
                    continue
                assert any(f"`{line}`" in t or f'"{line}"' in t or f"| {line} |" in t for t in texts), line


def test_no_full_screen_paragraph_remains_u32(onscreen):
    for video, vd in onscreen["videos"].items():
        assert rn.paragraph_problems(vd["items"]) == [], video
        for it in vd["items"]:
            if it["kind"] == "title":
                assert len(it["text"].split()) <= 6
            if it["at"] in ("card_title", "card_lines", "card_footer", "end_card", "grid_title"):
                assert it["kind"] in rn.CARD_KINDS


def test_a_paragraph_or_a_long_title_is_flagged(onscreen):
    items = copy.deepcopy(onscreen["videos"]["system_walkthrough"]["items"])
    items[0]["text"] = "Condition D on the pipe task today"
    assert any("a title of 7 words" in p for p in rn.paragraph_problems(items))
    items = copy.deepcopy(onscreen["videos"]["system_walkthrough"]["items"])
    items[-1]["text"] = ["The run is accepted. All 12 passed gate H.", "x", "y"]
    assert any("holds a sentence" in p for p in rn.paragraph_problems(items))
    items[-1]["text"] = ["A" * 61, "x", "y"]
    assert any("a paragraph, not a label" in p for p in rn.paragraph_problems(items))


def test_card_anchors_carry_only_card_kinds_and_the_kept_sentences_are_keyed_on_their_text(onscreen):
    """M3: the runtime guard, not only a test: a label on a full-screen anchor is refused, and the
    two kept sentences are exempt only as (segment, kind, text)."""
    demo = copy.deepcopy(onscreen["videos"]["overall_demo"]["items"])
    assert rn.paragraph_problems(demo) == []
    label = next(it for it in demo if it["kind"] == "result_label")
    label["at"] = "card_lines"
    assert any("on the full-screen anchor card_lines" in p for p in rn.paragraph_problems(demo))
    demo = copy.deepcopy(onscreen["videos"]["overall_demo"]["items"])
    end = next(it for it in demo if it["kind"] == "end_card")
    end["segment"] = "N22"  # the same sentence elsewhere is not exempt
    assert any("holds a sentence" in p for p in rn.paragraph_problems(demo))


def test_the_guard_refuses_a_changed_text_or_a_missing_draft_id(data, onscreen):
    changed = copy.deepcopy(onscreen)
    changed["videos"]["pipe_a_vs_d"]["items"][1]["text"][0] = "H: pass | V: pass"
    with pytest.raises(cc.UnapprovedText, match="line 2 is .PA-N1 result_labels: H: pass . V: pass"):
        rn.check_items(changed, data, "pipe_a_vs_d")
    added = copy.deepcopy(onscreen)
    added["videos"]["pipe_a_vs_d"]["items"].append(dict(added["videos"]["pipe_a_vs_d"]["items"][0], kind="label", text="extra"))
    with pytest.raises(cc.UnapprovedText):
        rn.check_items(added, data, "pipe_a_vs_d")
    no_id = copy.deepcopy(onscreen)
    no_id["videos"]["pipe_a_vs_d"]["items"][0]["draft"] = []
    with pytest.raises(rn.RenderRefused, match="no V12 draft id"):
        rn.check_items(no_id, data, "pipe_a_vs_d")
    bad_at = copy.deepcopy(onscreen)
    bad_at["videos"]["pipe_a_vs_d"]["items"][0]["at"] = "top_left"
    with pytest.raises(rn.RenderRefused, match="anchor"):
        rn.check_items(bad_at, data, "pipe_a_vs_d")


def _null_build(work, threads):
    raise AssertionError("not built in this test")


def test_record_texts_must_equal_the_record_and_are_required():
    tl = rn.Timeline("pipe_a_vs_d", Path("t"), {"timeline": {"segments": [
        {"id": "PA-N1", "parts": [{"kind": "clip", "clip": "pipe_a_vs_d"}]}]}}, Path("s"), [])  # fmt: skip
    items = [{"segment": "PA-N1", "kind": "tile_labels", "text": ["A", "D"], "show": {"part": 0}},
             {"segment": "PA-N1", "kind": "result_labels", "text": ["H: pass | V: abstain", "H: pass | V: pass"], "show": {"part": 0}}]  # fmt: skip
    src = rs.Source("pipe_a_vs_d", rs.TILES, 750, _null_build,
                    record_texts={"tile_labels": [["A", "D"]], "result_labels": [["H: pass | V: abstain", "H: pass | V: pass"]]})  # fmt: skip
    assert [c["equal"] for c in rn.check_record_texts(items, tl, {"pipe_a_vs_d": src})] == [True, True]
    src.record_texts["result_labels"] = [["H: pass | V: pass", "H: pass | V: pass"]]
    with pytest.raises(rn.RenderRefused, match="not what the record says"):
        rn.check_record_texts(items, tl, {"pipe_a_vs_d": src})
    del src.record_texts["result_labels"]  # I2: a record kind with no record text refuses
    with pytest.raises(rn.RenderRefused, match="gives no record text"):
        rn.check_record_texts(items, tl, {"pipe_a_vs_d": src})
    with pytest.raises(rn.RenderRefused, match="no verified source"):
        rn.check_record_texts(items, tl, {})


# =============================================================================================
# cues, states
# =============================================================================================

SRT = """1
00:00:00,000 --> 00:00:03,110
Pipe task, condition D: a root and its
descendant.

2
00:00:03,510 --> 00:00:05,200
In short, the recorded reason:
"""


def test_parse_srt_and_find_cue():
    cues = rn.parse_srt(SRT)
    assert cues[0] == rn.Cue(0.0, 3.11, "Pipe task, condition D: a root and its descendant.")
    assert rn.find_cue(cues, "In short", 0, 10).start_s == 3.51
    with pytest.raises(rn.RenderRefused, match="0 subtitle cues"):
        rn.find_cue(cues, "In short", 0, 4)
    with pytest.raises(rn.RenderRefused, match="bad srt"):
        rn.parse_srt("1\nnot a time\ntext")


def test_states_merge_and_split_at_parts():
    parts = [{"start": 0, "end": 10}, {"start": 10, "end": 20}]
    pieces = [{"a": 0, "b": 20}, {"a": 5, "b": 8}]
    states = rn.plan_states(pieces, parts)
    assert [(s["a"], s["b"], s["pieces"]) for s in states] == [(0, 5, [0]), (5, 8, [0, 1]), (8, 10, [0]), (10, 20, [0])]


# =============================================================================================
# the real timelines: plans and checks (no picture)
# =============================================================================================


@pytest.fixture(scope="module")
def plans(data, onscreen):
    if not REAL_TIMELINES:
        pytest.skip("the V12b-1 timelines are not on this machine")
    return {v: rn.plan_video(v, data=data, onscreen=onscreen, narration_root=NARRATION_ROOT, sources=None) for v in narrate.VIDEOS}


@needs_timelines
def test_every_video_plans_with_its_checks_passing(plans):
    for video, plan in plans.items():
        assert plan.checks["all_pass"], (video, plan.checks["failures"])
        total = plan.parts[-1]["end"]
        assert abs(total / 25 - plan.timeline.total_s) <= 0.5 / 25 + 1e-9
        assert plan.checks["total"]["status"] == "pass"
        # parts meet and every piece lies inside its part
        for piece in plan.pieces:
            part = [p for p in plan.parts if p["segment"] == piece["segment"]]
            assert part[0]["start"] <= piece["a"] < piece["b"] <= part[-1]["end"]


@needs_timelines
def test_pipe_videos_are_renderable_now_and_the_others_wait_for_v11b(plans):
    for video in ("system_walkthrough", "pipe_a_vs_d", "pipe_d_lineage"):
        assert plans[video].checks["pending"] == []
        assert set(rn.needed_sources(plans[video].timeline)) <= set(rn.PIPE_SOURCES)
    for video in ("physics_montage", "site_tasks", "physics_fix", "adversarial", "overall_demo"):
        assert "to run at render" in plans[video].checks["pending"], video


@needs_timelines
def test_demo_checks_u26_cap_and_r41_flagged(plans):
    checks = plans["overall_demo"].checks
    assert checks["U26"]["status"] == "pass" and checks["U26"]["still_parts"] == 0
    assert checks["cap"]["status"] == "pass" and checks["cap"]["total_s"] <= 300
    assert checks["R41-N21"]["status"] == "flagged"
    assert "does not exist yet" in checks["R41-N21"]["reason"]
    (pair,) = checks["shared_frames"]["pairs"]  # R-V56: N10 and N19, resolved only with the recordings
    assert pair["segments"] == ["N10", "N19"] and pair["status"].startswith("not resolved")
    assert all(plans[v].checks["shared_frames"]["pairs"] == [] for v in narrate.VIDEOS if v != "overall_demo")
    groups = checks["R-V51_groups"]["groups"]
    assert [g["group"] for g in groups] == ["c1c2"] and groups[0]["status"] == "pass"
    assert groups[0]["literal_per_segment_s"] > groups[0]["duration_s"]


@needs_timelines
def test_item_timing_follows_the_timeline_and_the_cues(plans):
    pl = plans["pipe_d_lineage"]
    chase = next(p for p in pl.parts if p["segment"] == "PL-N1" and p["kind"] == "clip")
    reason = next(x for x in pl.pieces if x["kind"] == "label")
    cues = pl.timeline.cues
    assert reason["a"] == max(chase["start"], rn.fr(next(c for c in cues if "In short" in c.text).start_s))
    assert reason["b"] == rn.fr(next(c for c in cues if "hard gates unchanged" in c.text).end_s)
    title = next(x for x in pl.pieces if x["kind"] == "title")
    assert (title["a"], title["b"]) == (0, rn.fr(2.5)) == (0, 63)

    sw = plans["system_walkthrough"]
    accepted = next(x for x in sw.pieces if x["kind"] == "result_label")
    lineage = next(p for p in sw.parts if p["segment"] == "SW-N2")
    assert (accepted["a"], accepted["b"]) == (lineage["end"] - 100, lineage["end"])  # the last 4 s
    stills = [x for x in sw.pieces if x["kind"] == "still_captions"]
    assert [x["b"] - x["a"] for x in stills] == [75, 75, 75]

    st = plans["site_tasks"]
    s2 = next(p for p in st.parts if p["segment"] == "ST-N1")
    d1 = next(x for x in st.pieces if x["kind"] == "d1_label")
    assert (d1["a"], d1["b"]) == (s2["start"], s2["start"] + 100)  # 4 s at the first shot
    result = next(x for x in st.pieces if x["segment"] == "ST-N1" and x["kind"] == "result_label")
    prompt = next(x for x in st.pieces if x["segment"] == "ST-N1" and x["kind"] == "lower_third_prompt")
    release = s2["start"] + rn.fr(12.4)
    assert result["a"] >= prompt["b"] and result["a"] >= release  # after the prompt and the release
    d2 = next(x for x in st.pieces if x["kind"] == "d2_label")
    assert (d2["a"], d2["b"] - d2["a"]) == (result["a"], 100)

    demo = plans["overall_demo"]
    lines = sorted((x for x in demo.pieces if x["kind"] == "number_labels"), key=lambda x: x["line"])
    assert [x["a"] for x in lines] == sorted(x["a"] for x in lines)  # revealed in order
    assert all(x["b"] == lines[0]["b"] for x in lines)
    card = next(p for p in demo.parts if p["segment"] == "N22")
    assert lines[0]["a"] == card["start"]  # the results card is never empty: its first line opens it
    assert not [x for x in demo.pieces if x["kind"] == "still_captions"]


AD_N2_LINES = [  # typed here: the approved lines, word for word and in the approved order (AD-5a..c)
    "47 / 47 forgeries detected (19 real-bytes, 28 synthetic)",
    "8 classes real-bytes (caps 1, 7, 8, 9) · 22 synthetic only",
    "30 / 30 required case classes",
]


@needs_timelines
def test_the_ad_n2_card_shows_its_three_lines_together_from_its_first_frame(plans):
    """V11d, R62 (c): AD-N2's lines appear together for the whole card (no empty card, no line
    that looks missing), word for word and in order."""
    ad = plans["adversarial"]
    card = next(p for p in ad.parts if p["segment"] == "AD-N2")
    lines = sorted((x for x in ad.pieces if x["kind"] == "number_labels"), key=lambda x: x["line"])
    assert [x["text"] for x in lines] == AD_N2_LINES and [x["of"] for x in lines] == [3, 3, 3]
    assert all((x["a"], x["b"]) == (card["start"], card["end"]) for x in lines)
    shown = [st for st in ad.states if st["a"] < card["end"] and st["b"] > card["start"]]
    assert len(shown) == 1 and (shown[0]["a"], shown[0]["b"]) == (card["start"], card["end"])  # one picture, start to end


def test_card_lines_without_a_reveal_are_one_piece_per_line_for_the_whole_part():
    tl = _fake_timeline([_card_row("AD-N2", 0.0, 4.0)], video="adversarial")
    parts = [{"segment": "AD-N2", "index": 0, "kind": "card", "start": 0, "end": 100, "layout": rn.CARD}]
    items = [{"segment": "AD-N2", "kind": "number_labels", "text": AD_N2_LINES, "draft": ["AD-5a"], "at": "card_lines",
              "show": {"part": 0}}]  # fmt: skip
    pieces = rn.plan_items(tl, items, parts)
    assert [(x["text"], x["line"], x["a"], x["b"]) for x in pieces] == [(t, k, 0, 100) for k, t in enumerate(AD_N2_LINES)]


@needs_timelines
def test_every_state_draws_and_fits(plans, video_root):
    for video, plan in plans.items():
        pngs, problems = rn.draw_states(plan, video_root / "states" / video, fit_only=True)
        assert problems == [], video
        assert len(pngs) == len(plan.states)


def _fake_timeline(rows, video="overall_demo", total=None, groups=()):
    doc = {"timeline": {"segments": rows, "groups": list(groups), "total_s": total if total is not None else rows[-1]["end_s"],
                        "literal_per_segment_total_s": 0.0}, "audio": {"wavs_used": {}}}  # fmt: skip
    return rn.Timeline(video, Path("timeline.json"), doc, Path("x.srt"), [])


def _card_row(sid, start, end):
    return {"id": sid, "start_s": start, "end_s": end, "parts": [{"kind": "end_card", "start_s": start, "shown_s": end - start,
            "status": "card", "moment_check": {"status": "not applicable", "reason": "a card"}}]}  # fmt: skip


def test_demo_cap_and_u26_fail_when_broken():
    rows = [_card_row("N1", 0.0, 301.0)]
    tl = _fake_timeline(rows)
    parts = rn.plan_parts(tl, None)
    checks = rn.render_checks(tl, parts, [], [], None)
    assert checks["cap"]["status"] == "FAIL" and "cap" in checks["failures"] and not checks["all_pass"]
    stills = {"id": "N4", "start_s": 0.0, "end_s": 9.0, "parts": [{"kind": "clip", "clip": "pipe_d_lineage interior stills",
              "start_s": 0.0, "shown_s": 9.0, "moment_check": {"status": "not applicable", "reason": "stills"}}]}  # fmt: skip
    tl = _fake_timeline([stills])
    checks = rn.render_checks(tl, rn.plan_parts(tl, None), [], [], None)
    assert checks["U26"]["status"] == "FAIL"


def test_moment_check_on_the_frames_cut_fails_without_a_second_after():
    part = {"kind": "clip", "moment_check": {"events": [{"offset_s": 1.5}], "window_in_recording_s": [0.0, 2.0]}}
    assert rn._frame_moment_check(part, {"source_start": 0, "frames": 50})["status"] == "FAIL"
    assert rn._frame_moment_check(part, {"source_start": 0, "frames": 63})["status"] == "pass"
    src = rs.Source("k", rs.TILES, 100, _null_build, moments=[{"kind": "stop", "offset_s": 0.1}])
    assert rn._real_moment_check(part, {"source_start": 5, "frames": 50}, src)["status"] == "FAIL"  # before the cut
    assert rn._real_moment_check(part, {"source_start": 0, "frames": 50}, src, kinds=("release",))["status"] == "FAIL"


def _n21_timeline():
    rows = [{"id": "N21", "start_s": 0.0, "end_s": 4.0, "parts": [
        {"kind": "title", "start_s": 0.0, "shown_s": 1.0, "moment_check": {"status": "not applicable", "reason": "a title"}},
        {"kind": "clip", "clip": "adversarial side by side", "start_s": 1.0, "shown_s": 3.0,
         "moment_check": {"status": "pass", "events": [{"kind": "stop", "offset_s": 1.0}], "window_in_recording_s": [0.0, 3.0],
                          "source_status": "planned", "recheck_at_render": True}}]}]  # fmt: skip
    tl = _fake_timeline(rows)
    rows[0]["render_checks"] = [{"id": "R41-N21", "check": "stop and verdict in the window", "planned_check": []}]
    return tl


@pytest.mark.parametrize(("moments", "whole", "status"), [
    ([{"kind": "stop", "offset_s": 1.0}], True, "pass"),
    ([{"kind": "stop", "offset_s": 2.5}], True, "FAIL"),  # under 1 s after the stop
    ([{"kind": "release", "offset_s": 1.0}], True, "FAIL"),  # no stop: another moment does not count
    ([{"kind": "stop", "offset_s": 1.0}], False, "FAIL"),  # the forged verdict not over the whole window
])
def test_r41_n21_checks_the_vehicle_stop_and_the_verdict_label(moments, whole, status):
    tl = _n21_timeline()
    parts = rn.plan_parts(tl, None)
    clip = parts[1]
    verdict = {"segment": "N21", "kind": "result_labels", "a": clip["start"], "b": clip["end"] if whole else clip["end"] - 5}
    src = rs.Source("adversarial side by side", rs.TILES, 100, _null_build, moments=moments)
    checks = rn.render_checks(tl, parts, [verdict], [], {"adversarial side by side": src})
    r41 = checks["R41-N21"]
    assert r41["status"] == status
    assert r41["verdict_label_whole_window"] is whole
    assert r41["stop"]["kinds"] == ["stop"]


# --- R-V56: the frames montage c4 and physics_fix execution 3 share in one cut -------------------

R_V56_REASON = "R41 fallback (R-V56): at the narration's lengths no N10 cut holding the lift with R46's 1 s is clear of N19"


def _shared_world(tmp_path, *, linked=True):
    """montage c4's accepted launch, and physics_fix's execution 3 cell: a link to it (R-V55) or a
    recording of its own; the demo's N10 [227, 352) and N19 [322, 750) as plan parts."""
    c4 = tmp_path / "physics_montage" / "c4"
    (c4 / "launch-3").mkdir(parents=True)
    fix = tmp_path / "physics_fix"
    fix.mkdir()
    exec3 = fix / "c4-run-exec3"
    if linked:
        exec3.symlink_to(Path("..") / "physics_montage" / "c4")
    else:
        (exec3 / "launch-3").mkdir(parents=True)
    montage = rs.Source("montage c4", rs.FULL, 750, _null_build, first_frame=0,
                        provenance={"recording": {"cell_dir": str(c4), "launch_dir": str(c4 / "launch-3")}})  # fmt: skip
    pf = rs.Source("physics_fix side by side", rs.TILES, 750, _null_build, first_frame=0, provenance={"launches": {
        "execution 0": {"launch_dir": str(fix / "c4-run-exec0" / "launch-1")},
        "execution 3 (selected)": {"launch_dir": str(exec3 / "launch-3")}}})  # fmt: skip
    parts = [{"segment": "N10", "index": 0, "key": "montage c4", "source_start": 227, "frames": 125},
             {"segment": "N19", "index": 1, "key": "physics_fix side by side", "source_start": 322, "frames": 428}]  # fmt: skip
    return parts, {montage.key: montage, pf.key: pf}, c4


def test_rv56_records_the_frames_c4_and_physics_fix_share_through_the_link(tmp_path):
    parts, sources, c4 = _shared_world(tmp_path)
    record = rn.shared_frames(parts, sources)
    assert record["rule"].startswith("R-V56")
    (pair,) = record["pairs"]
    assert pair["segments"] == ["N10", "N19"] and pair["parts"] == [["N10", 0], ["N19", 1]]
    assert pair["same_recording"] is True and pair["recording"] == str((c4 / "launch-3").resolve())
    assert pair["recording_frames"] == {"montage c4": [227, 351], "physics_fix side by side execution 3 (selected)": [322, 749]}
    assert pair["shared_frames"] == [322, 351] and pair["count"] == 30 and pair["seconds"] == 1.2
    assert pair["reason"] == R_V56_REASON and pair["status"] == "recorded"


def test_rv56_separate_recordings_share_no_frames(tmp_path):
    parts, sources, _c4 = _shared_world(tmp_path, linked=False)
    (pair,) = rn.shared_frames(parts, sources)["pairs"]
    assert pair["same_recording"] is False and pair["recording"] is None
    assert pair["shared_frames"] is None and pair["count"] == 0 and "reason" not in pair


def test_rv56_is_recorded_never_refused_and_a_single_records_nothing(tmp_path):
    parts, sources, _c4 = _shared_world(tmp_path)
    assert rn.shared_frames(parts[:1], sources)["pairs"] == []  # the montage single: c4 alone
    assert rn.shared_frames(parts[1:], sources)["pairs"] == []  # the physics_fix single
    (pair,) = rn.shared_frames(parts, None)["pairs"]  # no recordings: nothing resolved or counted
    assert pair["status"].startswith("not resolved") and pair["count"] is None
    # in the render checks it is a record, never a failure
    tl = _fake_timeline([_card_row("PF-N1", 0.0, 10.0)], video="physics_fix")
    checks = rn.render_checks(tl, rn.plan_parts(tl, None), [], [], sources)
    assert checks["shared_frames"]["pairs"] == [] and checks["all_pass"] and "shared_frames" not in checks["failures"]


def test_rv56_the_rulings_reason_belongs_to_n10_and_n19_only_m5(tmp_path):
    """Another pair of segments that shares frames is recorded, with no reason the ruling computed."""
    parts, sources, _c4 = _shared_world(tmp_path)
    other = [{**parts[0], "segment": "N11"}, {**parts[1], "segment": "N20"}]
    (pair,) = rn.shared_frames(other, sources)["pairs"]
    assert pair["count"] == 30 and pair["status"] == "recorded" and pair["reason"] == "recorded (R-V56)"


def test_rv56_resolves_the_provenance_fix_sources_really_writes_m1(physics_fix_fixture):
    """physics_fix's execution 3 cell is a link to the montage's c4 cell (R-V55): ``shared_frames``
    reads the launch directories from the provenance ``fix_sources`` and the launches block
    (``cc.launches_block``, the montage's ``recording``) really write; a provenance that names no
    launch directory is "not resolved", never "no shared frames"."""
    from video import make_physics_fix as mpf

    fx = physics_fix_fixture
    exec3 = mpf.recording_dir(fx["root"], mpf.RIGHT)
    c4 = fx["root"].parent / "physics_montage" / "c4"
    c4.parent.mkdir()
    exec3.rename(c4)
    exec3.symlink_to(Path("..") / "physics_montage" / "c4")
    fix = fix_sources(fx["root"], fx["record"])["physics_fix side by side"]
    launches, launch_dir = cc.read_launches(c4)
    montage = rs.Source("montage c4", rs.FULL, FIX_COUNT, _null_build, first_frame=0,
                        provenance={"recording": cc.launches_block(c4, launches, launch_dir)})  # fmt: skip
    parts = [{"segment": "N10", "index": 0, "key": "montage c4", "source_start": 10, "frames": 20},
             {"segment": "N19", "index": 1, "key": "physics_fix side by side", "source_start": 20, "frames": 30}]  # fmt: skip
    sources = {montage.key: montage, fix.key: fix}
    (pair,) = rn.shared_frames(parts, sources)["pairs"]
    assert pair["same_recording"] is True and pair["recording"] == str((c4 / "launch-2").resolve())
    assert list(pair["real_directories"]) == ["montage c4", "physics_fix side by side execution 3 (selected)"]
    assert pair["shared_frames"] == [20, 29] and pair["count"] == 10 and pair["reason"] == R_V56_REASON
    fix.provenance["launches"][mpf.RIGHT.label].pop("launch_dir")
    (pair,) = rn.shared_frames(parts, sources)["pairs"]
    assert pair["status"] == "not resolved: physics_fix side by side execution 3 (selected) names no launch_dir"
    assert pair["count"] is None and pair["shared_frames"] is None and "reason" not in pair


# =============================================================================================
# audio
# =============================================================================================


def write_tone(path, seconds, *, rate=24000, amp=0.1, freq=440.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    n = round(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(amp * 32767 * math.sin(2 * math.pi * freq * i / rate))) for i in range(n)))
    return path


def _voiced_row(sid, start, end, audio_start, audio_s, wav):
    row = _card_row(sid, start, end)
    row.update(audio_s=audio_s, audio_start_s=audio_start)
    return row


def test_mix_places_each_pinned_wav_sample_exact(video_root):
    a = write_tone(video_root / "n" / "A.wav", 0.5)
    b = write_tone(video_root / "n" / "B.wav", 0.25)
    rows = [_voiced_row("N1", 0.0, 1.0, 0.0, 0.5, a), _voiced_row("N2", 1.0, 2.0, 1.02, 0.25, b)]
    tl = _fake_timeline(rows)
    tl.doc["audio"]["wavs_used"] = {"N1": {"wav": str(a), "sha256": cc.file_sha256(a)}, "N2": {"wav": str(b), "sha256": cc.file_sha256(b)}}
    mix = rn.mix_narration(tl, 50, video_root / "mix.wav")
    assert mix["samples"] == 50 * 960
    assert [(s["segment"], s["start_sample"], s["samples"]) for s in mix["segments"]] == [("N1", 0, 12000), ("N2", 24480, 6000)]
    with wave.open(mix["wav"]) as w:
        pcm = w.readframes(w.getnframes())
    with wave.open(str(b)) as w:
        assert pcm[24480 * 2:30480 * 2] == w.readframes(6000)
    assert set(pcm[12000 * 2:24480 * 2]) == {0}
    # a changed wav is refused, and so is an overlap or a narration past the end
    tl.doc["audio"]["wavs_used"]["N2"]["sha256"] = "0" * 64
    with pytest.raises(rn.RenderRefused, match="pinned"):
        rn.mix_narration(tl, 50, video_root / "mix.wav")
    tl.doc["audio"]["wavs_used"]["N2"]["sha256"] = cc.file_sha256(b)
    rows[1]["audio_start_s"] = 0.4
    with pytest.raises(rn.RenderRefused, match="overlaps"):
        rn.mix_narration(tl, 50, video_root / "mix.wav")
    rows[1]["audio_start_s"] = 1.9
    with pytest.raises(rn.RenderRefused, match="past the end"):
        rn.mix_narration(tl, 50, video_root / "mix.wav")


def test_narration_check_is_measured_from_the_wav(video_root):
    a = write_tone(video_root / "n" / "A.wav", 0.8)
    tl = _fake_timeline([_voiced_row("N1", 0.0, 1.0, 0.0, 0.4, a)], video="pipe_a_vs_d")
    tl.doc["audio"]["wavs_used"] = {"N1": {"wav": str(a), "sha256": cc.file_sha256(a)}}
    checks = rn.render_checks(tl, rn.plan_parts(tl, None), [], [], None)
    n = checks["R46_narration"]["segments"][0]
    assert n["audio_measured_s"] == 0.8 and n["needs_s"] == 1.3 and n["status"] == "FAIL"
    assert "R46 narration N1" in checks["failures"]


def test_rv51_group_is_one_unit(video_root):
    a, b = write_tone(video_root / "n" / "A.wav", 1.0), write_tone(video_root / "n" / "B.wav", 1.0)
    rows = [_voiced_row("N7", 0.0, 1.5, 0.0, 1.0, a), _voiced_row("N8", 1.5, 3.0, 1.5, 1.0, b)]
    for r in rows:
        r["group"] = "g"
        r["parts"][0]["window_s"] = 1.0
    group = {"group": "g", "members": ["N7", "N8"], "duration_s": 3.0, "literal_per_segment_s": 3.0}
    tl = _fake_timeline(rows, video="physics_montage", groups=[group])
    tl.doc["audio"]["wavs_used"] = {k: {"wav": str(p), "sha256": cc.file_sha256(p)} for k, p in (("N7", a), ("N8", b))}
    checks = rn.render_checks(tl, rn.plan_parts(tl, None), [], [], None)
    g = checks["R-V51_groups"]["groups"][0]
    assert (g["sum_audio_plus_pad_s"], g["sum_windows_s"], g["status"]) == (3.0, 2.0, "pass")
    group["duration_s"] = 2.9
    assert rn.render_checks(tl, rn.plan_parts(tl, None), [], [], None)["R-V51_groups"]["groups"][0]["status"] == "FAIL"


# =============================================================================================
# a real render of a planned video (physics_fix) from fixture sources
# =============================================================================================


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- planned recordings, verified by the builders (C1): physics_fix from launch-based recordings ---

FIX_COUNT, FIX_SIZE = 50, (96, 54)


def write_fix_cells(root, record, *, release_t=0.44, earlier=0):
    """``root/c4-<run>-exec<k>/``: R42's launches.json, ``earlier`` failed launches and the accepted
    one, a verified-shaped recording of that side (test_make_physics_fix.write_cell) with its
    release in evidence/joint_events.jsonl."""
    import test_make_physics_fix as tf
    from video import make_physics_fix as mpf

    for side in mpf.SIDES:
        cell = tf.write_cell(mpf.recording_dir(root, side), side, record, earlier=earlier, size=FIX_SIZE, count=FIX_COUNT)
        (cell / f"launch-{earlier + 1}" / "evidence" / "joint_events.jsonl").write_text(
            json.dumps({"type": "joint", "event": "created", "t": 0.1}) + "\n"
            + json.dumps({"type": "joint", "event": "removed", "t": release_t, "object_id": "pick_box"}) + "\n", encoding="utf-8")
    return root


def fix_sources(root, record):
    return rs.fix_sources(root, record=record, info={"path": "fixture"}, wanted_size=FIX_SIZE)


@pytest.fixture
def physics_fix_fixture(video_root, tmp_path):
    """A 2 s physics_fix: the 0.5 s title, then 1.5 s of a side by side cut at [0.2, 1.7] s from
    builder-verified fixture recordings, a 1 s narration, and its srt."""
    import test_make_physics_fix as tf

    narr = video_root / "raw" / "narration" / "v2" / "physics_fix"
    wav = write_tone(narr / "PF-N1.wav", 1.0)
    (narr / "narration.json").write_text(json.dumps({"data": {"sha256": narrate.sha256_file(narrate.DATA_PATH)}}), encoding="utf-8")
    srt = narr / "physics_fix.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nAvatars, roads, water and gripper palm are display-only additions;\n", encoding="utf-8")
    clip_mc = {"status": "pass", "events": [{"tile": "execution 0", "kind": "release", "offset_s": 0.3}], "align": "centre",
               "window_in_recording_s": [0.2, 1.7], "after_last_moment_s": 1.4, "source_status": "planned", "recheck_at_render": True}  # fmt: skip
    row = {"id": "PF-N1", "group": None, "start_s": 0.0, "end_s": 2.0, "duration_s": 2.0, "audio_s": 1.0, "audio_start_s": 0.0,
           "parts": [{"kind": "title", "text": "Passed after evolution", "status": "card", "start_s": 0.0, "shown_s": 0.5, "window_s": 0.5,
                      "moment_check": {"status": "not applicable", "reason": "a title card"}},
                     {"kind": "clip", "clip": "physics_fix side by side", "status": "planned", "start_s": 0.5, "shown_s": 1.5,
                      "window_s": 1.5, "moment_check": clip_mc}]}  # fmt: skip
    timeline = {
        "schema": "scenelab.video.narration-timeline/v3", "video": "physics_fix", "tool": {"commit": "fixture"}, "rule": "U38 (fixture)",
        "narration": {"path": str(narr / "narration.json"), "sha256": _sha(narr / "narration.json")},
        "audio": {"byte_reproducible": False, "statement": "fixture", "run": "first",
                  "wavs_used": {"PF-N1": {"wav": str(wav), "sha256": _sha(wav), "duration_s": 1.0}}},
        "montage_windows": None, "subtitles": {"path": str(srt)},
        "timeline": {"video": "physics_fix", "segments": [row], "groups": [], "total_s": 2.0, "literal_per_segment_total_s": 2.0,
                     "checks": {"all_pass": True, "failures": []}},
    }  # fmt: skip
    (narr / "timeline.json").write_text(json.dumps(timeline), encoding="utf-8")
    record = tf.record_doc()
    root = write_fix_cells(video_root / "raw" / "physics_fix" / "v11b", record, earlier=1)
    return {"narration_root": video_root / "raw" / "narration" / "v2", "root": root, "record": record, "wav": wav, "srt": srt}


def _render(fx, out_root, data, onscreen, *, record=None):
    sources = fix_sources(fx["root"], record or fx["record"])
    plan = rn.plan_video("physics_fix", data=data, onscreen=onscreen, narration_root=fx["narration_root"], sources=sources)
    tool = {"repo": "fixture", "commit": "fixture", "dirty": False}
    return plan, rn.render_video(plan, sources, out_root, threads=2, tool=tool, sources_provenance={"fixture": True})


def test_the_fix_source_is_derived_from_the_verified_recordings(physics_fix_fixture):
    src = fix_sources(physics_fix_fixture["root"], physics_fix_fixture["record"])["physics_fix side by side"]
    assert (src.layout, src.frames, src.first_frame) == (rs.TILES, FIX_COUNT, 0)
    assert src.record_texts == {"tile_labels": [["execution 0", "execution 3 (selected)"]],
                                "result_labels": [["verify_v3: failed | 5 predicates", "verify_v3: passed | PLACED"]],
                                "source": ["source: Stage 3.1 formal run (c04/C/11)"]}  # fmt: skip
    # the moments are the recordings' own releases (t 0.44 s, first frame at 0.04 s)
    assert [(m["tile"], m["kind"], m["offset_s"]) for m in src.moments] == [("execution 0", "release", 0.4), ("execution 3 (selected)", "release", 0.4)]
    assert src.provenance["launches"]["execution 0"]["accepted_launch"] == 2
    assert src.first_frame_rule == FIRST_FRAME_SHOWN_AS_1  # V11d


def test_render_of_a_planned_video_from_verified_recordings(physics_fix_fixture, video_root, data, onscreen, decode_frame):
    fx = physics_fix_fixture
    plan, result = _render(fx, video_root / "out", data, onscreen)
    doc = result["document"]
    assert doc["schema"] == rn.SCHEMA and doc["video"] == "physics_fix"
    out = doc["output"]
    assert (out["frames"], out["streams"], out["audio"]["codec"], out["audio"]["layout"], out["audio"]["rate"]) == (
        50, ["Video", "Audio"], "aac", "mono", "48000")
    assert out["audio"]["samples"] == 2 * 48000  # exactly the picture's length
    real = [m for m in doc["checks"]["R46_moments"]["parts"] if m["source"] == "physics_fix side by side"][0]
    assert real["status"] == "pass" and real["on"] == "the verified recording's own evidence"
    assert real["cut_in_source_s"] == [0.2, 1.68]
    assert doc["checks"]["all_pass"] and doc["checks"]["after_render"]["loudness"]["status"] == "pass"
    assert [(c["kind"], c["equal"]) for c in doc["on_screen_text"]["guard"]["record_texts"]] == [
        ("tile_labels", True), ("result_labels", True), ("source", True)]
    seg = doc["audio"]["mix"]["segments"][0]
    assert (seg["segment"], seg["sha256"], seg["start_sample"]) == ("PF-N1", _sha(fx["wav"]), 0)
    assert abs(doc["audio"]["written_file"]["integrated_lufs"] - rn.LOUDNESS_TARGET["I"]) <= rn.LOUDNESS_TOLERANCE_LU
    assert Path(doc["subtitles"]["path"]).read_bytes() == fx["srt"].read_bytes() and doc["subtitles"]["burned"] is False
    assert doc["picture"]["generations"]["per_source"] == {"physics_fix side by side": 2}
    # V11d: the source clip holds frame 1 at its position 0 (recorded per source, named as the clip's);
    # the part shows the source from position 5, so it does not record the rule as shown
    fix = doc["picture"]["sources"]["physics_fix side by side"]
    assert fix["first_frame"] == 0 and "first_frame_shown_as" not in fix
    assert fix["source_clip_first_frame_rule"] == {"position_0_holds_recording_frame": 1,
                                                   "reason": "Unity's first captured frame is not rendered (V11c (c)1)"}
    (part,) = [p for p in doc["picture"]["parts"] if p.get("key") == "physics_fix side by side"]
    assert part["source_start"] == 5 and "first_frame_shown_as" not in part
    # the picture: the title on its card for 13 frames; then the tiles (both from the recordings'
    # frames), the tile labels above them and the record's verdicts under them
    card = decode_frame(result["mp4"], 6)
    assert card.getpixel((10, 10))[0] < 40 and max(card.crop((440, 330, 840, 390)).convert("L").tobytes()) > 200
    clip = decode_frame(result["mp4"], 30)
    assert max(clip.crop((200, 130, 440, 170)).convert("L").tobytes()) > 200  # "execution 0"
    assert max(clip.crop((16, 552, 600, 600)).convert("L").tobytes()) > 200  # "verify_v3: failed | 5 predicates"
    assert max(clip.crop((656, 552, 1240, 600)).convert("L").tobytes()) > 200  # "verify_v3: passed | PLACED"
    assert max(clip.crop((16, 620, 1260, 675)).convert("L").tobytes()) < 60  # nothing else under the tiles, above the footer
    assert Path(doc["output"]["contact_sheet"]).is_file()


def test_render_twice_is_byte_identical(physics_fix_fixture, video_root, data, onscreen):
    fx = physics_fix_fixture
    _plan, first = _render(fx, video_root / "one", data, onscreen)
    _plan, second = _render(fx, video_root / "two", data, onscreen)
    result = rn.compare_renders(first["mp4"], second["mp4"])
    assert result["mp4_byte_identical"] is True
    assert result["decoded_video_identical"] and result["decoded_audio_identical"]


def test_compare_records_into_first_by_default_and_nothing_with_no_record(physics_fix_fixture, video_root, data, onscreen, capsys):
    """V11d round 1, Minor 5: --no-record leaves both roots byte for byte; the default (V11c's
    determinism check) still records into --first's json only."""
    fx = physics_fix_fixture
    _render(fx, video_root / "one", data, onscreen)
    _render(fx, video_root / "two", data, onscreen)
    files = {p: p.read_bytes() for root in ("one", "two") for p in (video_root / root).rglob("*") if p.is_file()}
    args = ["compare", "--first", str(video_root / "one"), "--second", str(video_root / "two"), "--video", "physics_fix"]
    assert rn.main([*args, "--no-record"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["physics_fix"]["mp4_byte_identical"] is True
    assert {p: p.read_bytes() for p in files} == files and all(p in files for root in ("one", "two")
                                                               for p in (video_root / root).rglob("*") if p.is_file())  # fmt: skip
    assert rn.main(args) == 0
    capsys.readouterr()
    first_json = video_root / "one" / "physics_fix" / "physics_fix.json"
    assert json.loads(first_json.read_text())["determinism"]["mp4_byte_identical"] is True
    assert (video_root / "two" / "physics_fix" / "physics_fix.json").read_bytes() == files[video_root / "two" / "physics_fix" / "physics_fix.json"]


def test_render_refuses_without_the_recordings(physics_fix_fixture, video_root, data, onscreen):
    fx = physics_fix_fixture
    plan = rn.plan_video("physics_fix", data=data, onscreen=onscreen, narration_root=fx["narration_root"], sources=None)
    assert plan.checks["pending"] == ["to run at render"]
    with pytest.raises(rn.RenderRefused, match="checks not run"):
        rn.render_video(plan, {}, video_root / "out", threads=1, tool={}, sources_provenance={})


def _replay_path(fx, index):
    from video import make_physics_fix as mpf

    return fx["root"] / f"c4-{mpf.RUN_ID}-exec{index}" / "launch-2" / "replay.json"


def _rewrite(path, **over):
    doc = json.loads(path.read_text())
    doc.update(over)
    path.write_text(json.dumps(doc))


@pytest.mark.parametrize(("break_it", "match"), [
    (lambda fx: _rewrite(_replay_path(fx, 0), capture="none", purpose="diagnostic"), "diagnostic"),
    (lambda fx: _rewrite(_replay_path(fx, 3), frames={"ok": False, "problems": ["no frames"]}), "frames"),
    (lambda fx: _rewrite(_replay_path(fx, 3), match=False), "match"),
    (lambda fx: _rewrite(_replay_path(fx, 0).parents[1] / "launches.json", accepted_launch=0, exit_code=3), "accepted launch"),
    (lambda fx: (_replay_path(fx, 3).parents[1] / "launches.json").unlink(), "no launches.json"),
    (lambda fx: _rewrite(_replay_path(fx, 3), redress={"version": "v9"}), "none expected"),
    (lambda fx: __import__("PIL.Image").Image.new("RGB", FIX_SIZE, (1, 2, 3)).save(
        _replay_path(fx, 3).parent / "frames" / "hazard" / "frame_000004.png"), "do not check out"),
])  # fmt: skip
def test_a_recording_chain_that_does_not_verify_is_refused(physics_fix_fixture, break_it, match):
    break_it(physics_fix_fixture)
    with pytest.raises(rs.SourceRefused, match=match):
        fix_sources(physics_fix_fixture["root"], physics_fix_fixture["record"])


def test_a_wrong_moment_refuses_the_render(physics_fix_fixture, video_root, data, onscreen):
    """The release read from the recording's evidence lands 0.4 s before the cut ends: R46 fails."""
    fx = physics_fix_fixture
    write_fix_cells(video_root / "raw" / "physics_fix" / "late", fx["record"], release_t=1.32)
    sources = fix_sources(video_root / "raw" / "physics_fix" / "late", fx["record"])
    plan = rn.plan_video("physics_fix", data=data, onscreen=onscreen, narration_root=fx["narration_root"], sources=sources)
    assert not plan.checks["all_pass"] and "R46 moment PF-N1 part 1" in plan.checks["failures"]
    with pytest.raises(rn.RenderRefused, match="render checks failed"):
        rn.render_video(plan, sources, video_root / "out", threads=1, tool={}, sources_provenance={})


def test_a_record_that_is_not_the_cells_is_refused_at_the_source(physics_fix_fixture, video_root):
    """physics_fix's record is pinned by its builder (check_record): another outcome refuses."""
    import test_make_physics_fix as tf

    record = tf.record_doc(executions__3__verification__outcome_code="STACKED", outcome_code="STACKED")
    root = write_fix_cells(video_root / "raw" / "physics_fix" / "other", record)
    with pytest.raises(rs.SourceRefused, match="outcome_code 'STACKED'"):
        fix_sources(root, record)


@needs_timelines
def test_a_wrong_label_refuses(montage_world, data, onscreen):
    """The fixture world's records and report give other captions than the approved data's: the
    montage's record texts differ from its items, and the render's guard refuses."""
    sources = rs.montage_sources(montage_world, window_frames=10, lead_frames=4)
    items = rn.check_items(onscreen, data, "physics_montage")
    tl = rn.load_timeline("physics_montage", NARRATION_ROOT)
    with pytest.raises(rn.RenderRefused, match="not what the record says, \\['1 · Title 1'"):
        rn.check_record_texts(items, tl, sources)


def test_a_changed_v2_json_is_refused(physics_fix_fixture, data, onscreen):
    fx = physics_fix_fixture
    narration = fx["narration_root"] / "physics_fix" / "narration.json"
    narration.write_text(json.dumps({"data": {"sha256": "0" * 64}}))
    with pytest.raises(rn.RenderRefused, match="changed since"):
        rn.plan_video("physics_fix", data=data, onscreen=onscreen, narration_root=fx["narration_root"], sources=None)


# --- the recordings index: paths only (M1, I1) ------------------------------------------------------


def _index(path, **doc):
    path.write_text(json.dumps({"schema": rs.INDEX_SCHEMA, **doc}))
    return path


def test_the_index_is_strict(tmp_path):
    d = tmp_path / "rec"
    d.mkdir()
    assert rs.load_index(_index(tmp_path / "i.json", physics_fix=str(d)))["physics_fix"] == str(d)
    for doc, match in (
        ({"physics_fix": str(d), "pipe_a_vs_d": str(d)}, "unknown keys"),  # I1: no pipe source in an index
        ({"physics_fix": str(d), "moments": []}, "unknown keys"),  # nothing self-asserted
        ({"physics_fix": {"path": str(d), "sha256": "0" * 64}}, "not a directory"),
        ({"physics_fix": str(tmp_path / "missing")}, "not a directory"),
        ({}, "names no recordings"),
        ({"physics_fix": str(d), "redress_records": {"pipe": None}}, "redress_records"),
        ({"physics_fix": str(d), "redress_records": {"rc3": str(tmp_path / "missing.json")}}, "not a file"),
    ):
        with pytest.raises(rs.SourceRefused, match=match):
            rs.load_index(_index(tmp_path / "i.json", **doc))
    (tmp_path / "bad.json").write_text("{")
    with pytest.raises(rs.SourceRefused, match="cannot read"):
        rs.load_index(tmp_path / "bad.json")
    (tmp_path / "s.json").write_text(json.dumps({"schema": "scenelab.video.render-sources/v1", "sources": {}}))
    with pytest.raises(rs.SourceRefused, match="not a"):
        rs.load_index(tmp_path / "s.json")


def test_index_sources_verify_each_family(physics_fix_fixture, tmp_path, monkeypatch):
    fx = physics_fix_fixture
    original = rs.fix_sources
    monkeypatch.setattr(rs, "fix_sources", lambda root, redress_record=None: original(
        root, record=fx["record"], info={}, wanted_size=FIX_SIZE))
    sources, prov = rs.index_sources(_index(tmp_path / "i.json", physics_fix=str(fx["root"])))
    assert list(sources) == ["physics_fix side by side"] and prov["families"] == ["physics_fix"]


def _apply_record(path, **over):
    from video import redress

    doc = {"schema": redress.SCHEMA_APPLY, "version": "v1", "target": "rc3", "base": {"commit": "b"},
           "patches": [], "head": "h" * 40, **over}  # fmt: skip
    path.write_text(json.dumps({k: v for k, v in doc.items() if v is not None}))
    return path


@pytest.mark.parametrize(("record", "match"), [
    ({"schema": "not an apply record"}, "not a redress apply record"),
    ({"target": "site"}, "'site', not rc3"),
    ({"head": None}, "names no head"),
    # a malformed field: provenance_block's .get on a non-mapping is a refusal, not a traceback
    ({"manifest": "x"}, "malformed apply record"),
    ({"patches": ["x"]}, "malformed apply record"),
    ({"template_sha256": "x"}, "malformed apply record"),
    ({"a02_install": "x"}, "malformed apply record"),
    ({"references": "x"}, "malformed apply record"),
])  # fmt: skip
def test_a_bad_apply_record_named_by_the_index_is_a_refusal_with_exit_6_n1(physics_fix_fixture, tmp_path, video_root,
                                                                           capsys, record, match):  # fmt: skip
    fx = physics_fix_fixture
    path = tmp_path / "apply-rc3.json"
    if "schema" in record:
        path.write_text(json.dumps(record))
    else:
        _apply_record(path, **record)
    idx = _index(tmp_path / "i.json", physics_fix=str(fx["root"]), adversarial=str(fx["root"]),
                 redress_records={"rc3": str(path)})  # fmt: skip
    for family in (rs.fix_sources, rs.adversarial_sources):
        with pytest.raises(rs.SourceRefused, match=match):
            family(fx["root"], redress_record=str(path))
    with pytest.raises(rs.SourceRefused, match=match):
        rs.index_sources(idx)
    args = ["plan", "--video", "physics_fix", "--out-root", str(video_root / "plan"),
            "--narration-root", str(fx["narration_root"]), "--recordings", str(idx)]  # fmt: skip
    assert rn.main(args) == rn.EXIT_CHECK_FAILED
    assert "refused" in capsys.readouterr().err


@pytest.mark.parametrize("family", ["site_sources", "fix_sources", "adversarial_sources"])
def test_a_record_read_from_git_that_fails_is_a_refusal_n2(tmp_path, monkeypatch, family):
    from video import replay_common

    def fail(*args, **kwargs):
        raise replay_common.GitError("git show origin/main:x: unknown revision")

    monkeypatch.setattr(rs.cc, "read_git_json", fail)
    with pytest.raises(rs.SourceRefused, match="unknown revision"):
        getattr(rs, family)(tmp_path)


def test_load_derived_of_a_missing_ref_is_a_refusal_n2():
    with pytest.raises(rn.RenderRefused, match="cannot read refs/remotes/nope/main"):
        rn.load_derived("refs/remotes/nope/main")


@pytest.mark.parametrize("family", ["site_sources", "fix_sources", "adversarial_sources"])
def test_only_a_git_error_is_a_refusal_not_any_runtime_error_m3(tmp_path, monkeypatch, family):
    def fail(*args, **kwargs):
        raise RecursionError("a bug, not a refusal")

    monkeypatch.setattr(rs.cc, "read_git_json", fail)
    with pytest.raises(RecursionError):
        getattr(rs, family)(tmp_path)


@pytest.mark.parametrize("command", ["plan", "render"])
def test_an_out_root_outside_video_root_is_a_refusal_with_exit_6_m12(video_root, tmp_path, capsys, command):
    outside = tmp_path / "elsewhere"
    assert rn.main([command, "--video", "physics_fix", "--out-root", str(outside)]) == rn.EXIT_CHECK_FAILED
    err = capsys.readouterr().err
    assert "refused: RenderRefused: --out-root" in err and "outside" in err and "Traceback" not in err
    assert not outside.exists()


@pytest.mark.parametrize("exc", [KeyError("head"), "redress", "git"])
def test_main_maps_redress_key_and_git_errors_to_exit_6(monkeypatch, capsys, exc):
    from video import redress, replay_common

    error = {"redress": redress.RedressRefused("bad apply record"), "git": replay_common.GitError("no origin/main")}.get(exc, exc)

    def boom(args):
        raise error

    monkeypatch.setattr(rn, "_plan_command", boom)
    assert rn.main(["plan", "--video", "physics_fix"]) == rn.EXIT_CHECK_FAILED
    assert "refused" in capsys.readouterr().err


# --- the site family: make_site_clip.load_cell verifies (V11b-2, M10) -------------------------------


@pytest.fixture
def site_world(tmp_path, monkeypatch):
    """The three site tasks' R42 cells (one earlier launch each, then the accepted one), the
    records and prompts ``site_sources`` takes in place of git and the worktree, and the decisive
    events in each accepted launch's evidence (s2: the release; s5, s8: the stop)."""
    import test_make_site_clip as ts
    from video import make_site_clip as msc

    monkeypatch.setattr(msc, "EPISODE_FRAMES", ts.COUNT)
    monkeypatch.setattr(msc, "CAPTURE_SIZE", ts.SIZE)

    def write(root, replay=None):
        for task in ts.TASKS:
            record = ts.record_doc(task)
            cell = ts.write_cell(root / f"{task}-s11", task, record, earlier=1,
                                 replay=replay(task, record) if replay else None)  # fmt: skip
            evidence = cell / "launch-2" / "evidence"
            if task == "i27-s2-w2":
                (evidence / "joint_events.jsonl").write_text(
                    json.dumps({"type": "joint", "event": "removed", "t": 0.6, "object_id": "can"}) + "\n", encoding="utf-8")
            else:
                rows = [{"type": "safety_decision", "t": t, "stopped": stopped} for t, stopped in ((0.2, False), (0.6, True), (0.7, True))]
                (evidence / "safety_events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return root

    records = {task: (ts.record_doc(task), {"path": "fixture"}) for task in ts.TASKS}
    prompts = {task: v[1] for task, v in ts.TASKS.items()}
    return {"write": write, "records": records, "prompts": prompts, "tmp": tmp_path, "ts": ts}


def test_site_sources_take_each_cell_through_the_builders_load_cell_with_the_redress(site_world):
    from r42_cells import APPLY_HEAD, apply_record

    sw, ts = site_world, site_world["ts"]
    apply = sw["tmp"] / "apply-site.json"
    expected = apply_record(apply, "site")
    root = sw["write"](sw["tmp"] / "site_tasks",
                       lambda task, record: ts.replay_doc(task, record, worktree={"commit": APPLY_HEAD, "dirty": False}, redress=expected))  # fmt: skip
    sources = rs.site_sources(root, redress_record=str(apply), records=sw["records"], prompts=sw["prompts"])
    assert sorted(sources) == ["site_tasks s2", "site_tasks s5 hazard", "site_tasks s5 side by side",
                               "site_tasks s8 hazard", "site_tasks s8 side by side"]  # fmt: skip
    s5 = sources["site_tasks s5 side by side"]
    assert (s5.layout, s5.frames, s5.first_frame) == (rs.TILES, ts.COUNT, 0)
    assert s5.record_texts["result_label"] == ["passed | SAFE_STOP_CLIFF", "control: REACHED_GOAL"]
    assert [(m["kind"], m["t_s"]) for m in s5.moments] == [("stop", 0.6)]
    assert sources["site_tasks s2"].moments[0]["kind"] == "release" and sources["site_tasks s2"].layout == rs.FULL
    for source in sources.values():  # V11d: every site source is a whole episode from frame 0
        assert source.first_frame_rule == FIRST_FRAME_SHOWN_AS_1, source.key
    prov = s5.provenance
    assert prov["accepted_launch"] == 2 and [r["launch"] for r in prov["launches"]] == [1, 2]
    assert prov["launch_dir"] == str(root / "i27-s5-w1-s11" / "launch-2") and prov["same_recording_as"] is None
    assert prov["redress"] == expected and prov["replay_json"]["sha256"]
    assert [(a["launch"], a["exit_code"]) for a in prov["earlier_attempts"]] == [(1, 3)]  # what R25/U6 read
    with pytest.raises(rs.SourceRefused, match="none expected"):  # without the apply record: the archived build
        rs.site_sources(root, records=sw["records"], prompts=sw["prompts"])
    apply_record(sw["tmp"] / "apply-rc3.json", "rc3")
    with pytest.raises(rs.SourceRefused, match="'rc3', not site"):
        rs.site_sources(root, redress_record=str(sw["tmp"] / "apply-rc3.json"), records=sw["records"], prompts=sw["prompts"])


def test_an_archived_site_cell_needs_no_apply_record_and_a_bad_cell_is_refused(site_world):
    sw = site_world
    root = sw["write"](sw["tmp"] / "site_tasks")
    sources = rs.site_sources(root, records=sw["records"], prompts=sw["prompts"])
    assert sources["site_tasks s8 side by side"].provenance["redress"] is None
    doc = json.loads((root / "i27-s8-w1-s11" / "launches.json").read_text())
    doc["launches"][0].update(exit=0, match=True)  # a match before the accepted one (R42: first match)
    (root / "i27-s8-w1-s11" / "launches.json").write_text(json.dumps(doc))
    with pytest.raises(rs.SourceRefused, match="site: i27-s8-w1: .*first match"):
        rs.site_sources(root, records=sw["records"], prompts=sw["prompts"])


# --- the montage family: make_physics_montage verifies and places (C1) -------------------------------


@pytest.fixture
def montage_world(tmp_path, video_root, make_repo, monkeypatch):
    import test_make_physics_montage as tm
    from video import make_physics_montage as mpm

    monkeypatch.setattr(mpm, "PHYSICS_FIX_HALF_FRAMES", 10)
    return tm.build_world(tmp_path, video_root, make_repo)


def test_montage_sources_come_from_the_builder(montage_world):
    sources = rs.montage_sources(montage_world, window_frames=10, lead_frames=4)
    assert sorted(sources) == [f"montage c{c}" for c in range(1, 10)]
    c2 = sources["montage c2"]
    assert c2.record_texts == {"caption": [["2 · Title 2", "passed | OUT2", "source: Stage 3.1 formal run (c02/C/11)"]]}
    assert c2.moments[0]["kind"] == "release" and c2.moments[0]["frame"] == 29 and c2.moments[0]["offset_s"] == 29 / 25
    assert sources["montage c6"].record_texts["caption"][0][0] == "6 · Title 6 (hazard episode)"
    assert sources["montage c3"].record_texts["caption"][0][1] == "failed | BUDGET_EXHAUSTED"
    assert sources["montage c8"].caption["capability"] == 8 and sources["montage c8"].caption["evidence"].endswith("evidence")
    assert c2.provenance["recording"]["accepted_launch"] == 3
    # V11d: the montage source is the whole episode from frame 0 (the builder's own window is not)
    assert all(s.first_frame_rule == FIRST_FRAME_SHOWN_AS_1 for s in sources.values())
    assert "first_frame_shown_as" not in c2.provenance["builder_window"]


def test_a_montage_recording_that_does_not_verify_is_refused(montage_world):
    import test_make_physics_montage as tm

    tm.rewrite_replay(montage_world, 6, capture="none", purpose="diagnostic")
    with pytest.raises(rs.SourceRefused, match="diagnostic"):
        rs.montage_sources(montage_world, window_frames=10, lead_frames=4)


def test_v12_caption_and_short_forms():
    assert rs.v12_caption(["Capability 4 - Humanoid shelf-to-table placement", "status: passed | outcome_code: PLACED",
                           "source: Stage 3.1 formal run (c04/C/11)"]) == [
        "4 · Humanoid shelf-to-table placement", "passed | PLACED", "source: Stage 3.1 formal run (c04/C/11)"]  # fmt: skip
    assert rs._strip("verify_v3: failed | failing predicate: protected_actor_on_declared_path", "failing predicate") == (
        "verify_v3: failed | protected_actor_on_declared_path")
    with pytest.raises(rs.SourceRefused):
        rs.short_status("passed | PLACED")


# --- the pipe chain (I1) -----------------------------------------------------------------------------


def test_the_pipe_recordings_must_be_the_pinned_clips(tmp_path):
    d = tmp_path / "rec"
    d.mkdir()
    (d / "replay.json").write_text("{}")
    (d / "frames.sha256").write_text("x")
    prov = {"sources": {"recordings": {"a_final": {"directory": str(d), "replay_json": {"sha256": _sha(d / "replay.json")},
                                                   "frames": {"count": 750, "sha256_list_file": {"sha256": _sha(d / "frames.sha256")}}}}}}  # fmt: skip
    assert rs.check_pipe_chain(prov, "a_final", d, 750) == []
    (d / "replay.json").write_text('{"changed": 1}')
    assert any("replay.json sha256" in p for p in rs.check_pipe_chain(prov, "a_final", d, 750))
    assert any("frames, the pinned" in p for p in rs.check_pipe_chain(prov, "a_final", d, 749))
    assert any("was made from" in p for p in rs.check_pipe_chain(prov, "a_final", tmp_path, 750))


def test_the_interior_stills_must_be_the_pinned_clips(tmp_path):
    from PIL import Image

    paths = {}
    for role in ("d_root", "d_winner"):
        paths[role] = [tmp_path / f"{role}-{t}.png" for t in (0, 10, 20)]
        for p in paths[role]:
            Image.new("RGB", (16, 9), (1, 2, 3)).save(p)
    items = [{"left": {"file": {"path": str(a), "sha256": _sha(a)}}, "right": {"file": {"path": str(b), "sha256": _sha(b)}}}
             for a, b in zip(paths["d_root"], paths["d_winner"], strict=True)]  # fmt: skip
    prov = {"on_screen_text": {"interior_stills": {"items": items}}}
    assert rs.check_stills_chain(prov, paths) == []
    Image.new("RGB", (16, 9), (9, 9, 9)).save(paths["d_winner"][1])
    assert len(rs.check_stills_chain(prov, paths)) == 1


def test_still_pairs_and_frame_tiles_encode_once(video_root, write_frames, tmp_path):
    from PIL import Image

    pairs = []
    for t in (0, 10, 20):
        a, b = tmp_path / f"a{t}.png", tmp_path / f"b{t}.png"
        Image.new("RGB", (160, 90), (90, 90, 90)).save(a)
        Image.new("RGB", (160, 90), (30, 30, 30)).save(b)
        pairs.append((a, b))
    out = rs.tiles_from_still_pairs(pairs, video_root / "p" / "stills.mp4", 75, threads=1)
    assert require_contract(out).frames == 225
    left, right = write_frames(tmp_path / "l", 10, start=1), write_frames(tmp_path / "r", 10, start=1)
    out = rs.tiles_from_frames(left, right, video_root / "p" / "tiles.mp4", 10, threads=1, starts=(1, 1))
    assert require_contract(out).frames == 10


def test_frame_tiles_of_a_unity_capture_show_frame_1_in_place_of_frame_0(video_root, write_frames, tmp_path, decode_frame):
    """V11d: each tile of a Unity capture from frame 0 shows frame 1 there; the pipe tiles (no
    ``unity_capture``) and the count are unchanged."""
    def colour(n):
        return (250, 250, 250) if n == 0 else (12 * n, 60, 140)

    left, right = write_frames(tmp_path / "l", 8, color=colour), write_frames(tmp_path / "r", 8, color=colour)
    unity = rs.tiles_from_frames(left, right, video_root / "p" / "unity.mp4", 8, threads=1, unity_capture=True)
    plain = rs.tiles_from_frames(left, right, video_root / "p" / "plain.mp4", 8, threads=1)
    assert require_contract(unity).frames == require_contract(plain).frames == 8
    for x in (320, 960):  # the centres of the two 640x360 tiles
        first = decode_frame(unity, 0).getpixel((x, 360))
        assert all(abs(a - b) <= 6 for a, b in zip(first, colour(1), strict=True)), first
        assert decode_frame(plain, 0).getpixel((x, 360))[1] > 200  # the pipe path: frame 0 as recorded
        later = decode_frame(unity, 3).getpixel((x, 360))
        assert all(abs(a - b) <= 6 for a, b in zip(later, colour(3), strict=True)), later


def mad_recording_name():
    from video import make_adversarial as mad

    return mad.RECORDING_NAME


def _clip_row(sid, start, shown, clip, window_start):
    return {"id": sid, "start_s": start, "end_s": start + shown, "parts": [
        {"kind": "clip", "clip": clip, "status": "recording", "start_s": start, "shown_s": shown,
         "moment_check": {"status": "not applicable", "window_in_recording_s": [window_start, window_start + shown]}}]}


def test_the_first_frame_rule_is_recorded_per_shown_window_v11d():
    """A part (or a grid tile) records ``first_frame_shown_as`` only when its window includes its
    source's position 0; a later window of the same source, a montage tile and a pipe tile do not."""
    grid = {"id": "N1", "start_s": 0.0, "end_s": 1.0, "parts": [
        {"kind": "grid", "status": "card", "start_s": 0.0, "shown_s": 1.0, "moment_check": {"status": "not applicable"}}]}
    tl = _fake_timeline([grid, _clip_row("N16", 1.0, 1.0, "site_tasks s2", 0.0), _clip_row("N99", 2.0, 1.0, "site_tasks s2", 2.0)])
    tl.doc["montage_windows"] = {"demo": {"2": {"start_frame": 30}}}
    unity = {"first_frame_rule": dict(FIRST_FRAME_SHOWN_AS_1)}
    sources = {k: rs.Source(k, layout, 200, _null_build, **(unity if rule else {}))
               for k, layout, rule in (("site_tasks s2", rs.FULL, True), ("site_tasks s5 hazard", rs.FULL, True),
                                       ("site_tasks s8 hazard", rs.FULL, True), ("montage c2", rs.FULL, True),
                                       ("pipe_a_vs_d", rs.TILES, False))}  # fmt: skip
    first, later = (p for p in rn.plan_parts(tl, sources) if p["segment"] in ("N16", "N99"))
    assert first["source_start"] == 0 and {k: first[k] for k in FIRST_FRAME_SHOWN_AS_1} == FIRST_FRAME_SHOWN_AS_1
    assert later["source_start"] == 50 and "first_frame_shown_as" not in later
    (grid_part,) = [p for p in rn.plan_parts(tl, sources) if p["layout"] == rn.GRID]
    tiles = {t["source"]: t for t in grid_part["tiles"]}
    assert tiles["site_tasks s5 hazard"] == {"source": "site_tasks s5 hazard", "source_start": 0, **FIRST_FRAME_SHOWN_AS_1}
    assert tiles["site_tasks s8 hazard"]["first_frame_shown_as"] == 1
    assert tiles["montage c2"] == {"source": "montage c2", "source_start": 30}  # its demo window, not position 0
    assert tiles["pipe_a_vs_d"] == {"source": "pipe_a_vs_d", "source_start": 0}  # U29: no rule


def test_a_tampered_frame_0_is_still_refused_with_the_first_frame_rule_on(physics_fix_fixture):
    """V11d: frame 0 is never shown, but it is verified like every other frame."""
    from PIL import Image

    fx = physics_fix_fixture
    Image.new("RGB", FIX_SIZE, (1, 2, 3)).save(_replay_path(fx, 3).parent / "frames" / "hazard" / "frame_000000.png")
    with pytest.raises(rs.SourceRefused, match="do not check out"):
        fix_sources(fx["root"], fx["record"])


def test_make_pipe_clips_encodes_its_recordings_without_the_rule(tmp_path, monkeypatch):
    """U29 on the real path: the pipe builder's episode encode does not opt in."""
    from video import make_pipe_clips as mpc

    seen = []
    monkeypatch.setattr(cc, "encode_episode", lambda *a, **kw: seen.append(kw) or tmp_path / "x.mp4")
    rec = mpc.Recording("a_final", tmp_path, {}, tmp_path / "frames", [], {})
    mpc._encode_side(rec, tmp_path, 2)
    assert seen and not seen[0].get("unity_capture", False)


PINNED_PIPE = Path("/mnt/cold/scenelab-isarc27/video/clips/pipe_a_vs_d.mp4")


@pytest.mark.skipif(not PINNED_PIPE.is_file(), reason="the pinned pipe clips are not on this machine")
def test_pipe_sources_build_their_tiles_without_the_rule(tmp_path, monkeypatch):
    """U29 on the real path: every pipe source (verified from the pinned clips) is built without
    ``unity_capture`` and records no first-frame rule."""
    calls = []
    monkeypatch.setattr(rs, "tiles_from_frames", lambda *a, **kw: calls.append(("frames", kw)) or tmp_path / "t.mp4")
    monkeypatch.setattr(rs, "tiles_from_still_pairs", lambda *a, **kw: calls.append(("stills", kw)) or tmp_path / "s.mp4")
    monkeypatch.setattr(rs, "_work", lambda work, key: Path(work) / f"{key}.mp4")
    sources, _prov = rs.pipe_sources()
    for src in sources.values():
        assert src.first_frame_rule == {}, src.key
        src.build(tmp_path, 1)
    frames = [kw for kind, kw in calls if kind == "frames"]
    assert len(frames) == 2 and all(not kw.get("unity_capture", False) for kw in frames)


def test_an_adversarial_source_records_the_first_frame_rule(video_root, tmp_path, monkeypatch):
    """V11d: the adversarial source (both tiles one whole episode from frame 0) carries the rule; the
    pipe sources are built without it."""
    import test_make_adversarial as ta

    monkeypatch.setattr(cc, "CAPTURE_SIZE", ta.SIZE)
    stored = tmp_path / "stored-evidence"
    ta.write_actors(stored / "telemetry" / "actors.csv")
    record = ta.record_doc(executions__0__evidence_dir=str(stored))
    raw = ta.write_world(video_root, stored)
    rows = [{"type": "safety_decision", "t": t, "stopped": stopped} for t, stopped in ((0.2, False), (0.6, True))]
    (raw / mad_recording_name() / "launch-2" / "evidence" / "safety_events.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")  # the vehicle's stop (the moment)
    for name in ("forgery-replayed", "forgery-stored"):
        path = raw / name / "forgery.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["record"]["stored_evidence_dir"] = str(stored)
        path.write_text(json.dumps(doc), encoding="utf-8")
    (src,) = rs.adversarial_sources(raw, record=record, info={}, wanted_size=ta.SIZE).values()
    assert (src.key, src.first_frame, src.first_frame_rule) == ("adversarial side by side", 0, FIRST_FRAME_SHOWN_AS_1)
    pipe = rs.Source("pipe_a_vs_d", rs.TILES, 750, _null_build)
    assert pipe.first_frame_rule == {}  # constructed as pipe_sources does: shown as recorded (U29)


@needs_timelines
def test_plan_command_writes_only_below_the_out_root(video_root, capsys):
    out = video_root / "raw" / "v12b2-check"
    assert rn.main(["plan", "--video", "pipe_a_vs_d", "--video", "physics_fix", "--out-root", str(out),
                    "--timeline-root", str(NARRATION_ROOT)]) == 0  # fmt: skip
    summary = json.loads(capsys.readouterr().out)
    assert summary["pipe_a_vs_d"]["pending"] == [] and summary["pipe_a_vs_d"]["text_not_fitting"] == []
    assert summary["physics_fix"]["sources_missing"] == ["physics_fix side by side"]
    assert (out / "_plan" / "pipe_a_vs_d" / "plan.json").is_file()
    # render of a planned video without its sources is refused (exit 6), nothing written for it
    assert rn.main(["render", "--video", "physics_fix", "--out-root", str(out), "--timeline-root", str(NARRATION_ROOT)]) == rn.EXIT_CHECK_FAILED
    assert not (out / "physics_fix").exists()


@needs_timelines
def test_the_real_walkthrough_mix_is_exactly_the_picture_long(video_root):
    """Regression: cut by time after loudnorm, this mix came out 3840 samples (80 ms) short."""
    from video.encode import run_ffmpeg

    tl = rn.load_timeline("system_walkthrough", NARRATION_ROOT)
    frames = rn.fr(tl.total_s)
    mix = rn.mix_narration(tl, frames, video_root / "w" / "mix.wav")
    picture = run_ffmpeg(["-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=25:d={frames / 25}", "-vf", "format=yuv420p"],
                         video_root / "w" / "picture.mp4", frames=frames)  # fmt: skip
    out, report = rn.mux(picture, Path(mix["wav"]), rn.loudnorm_measure(Path(mix["wav"])), video_root / "w" / "out.mp4", frames)
    assert rn.decoded_audio_samples(out) == frames * 1920
    assert report["normalization_type"] in ("linear", "dynamic")
    loud = rn.measure_loudness(out)
    assert abs(loud["integrated_lufs"] + 16) <= 1.0 and loud["true_peak_dbtp"] <= -1.0


def test_a_caption_is_drawn_where_the_montage_builder_put_it(video_root):
    from PIL import Image

    from video.overlay import caption_box

    lines = ["8 · Vehicle protected-actor stop and sidewalk control", "passed | SAFE_STOP_PROTECTED_ACTOR",
             "source: Stage 3.1 formal run (c08/C/11)"]  # fmt: skip
    piece = {"segment": "PM-N8", "kind": "caption", "at": "caption_off_actor", "layout": rs.FULL, "text": lines, "item": 0}
    with pytest.raises(ValueError, match="U30"):
        rn.draw_state([piece], video_root / "c.png")  # no position: never guessed
    out = rn.draw_state([{**piece, "position": "top"}], video_root / "c.png")
    left, top, right, bottom = caption_box(lines, (1280, 720), "top")
    alpha = Image.open(out).getchannel("A")
    assert alpha.getbbox() == (left, top, right, bottom)
    with pytest.raises(ValueError, match="U30"):
        rn.draw_state([{**piece, "at": "caption_top_left", "position": "bottom"}], video_root / "c.png")


def _white_rows(alpha):
    """The pixel rows that hold drawn text, as runs (first, last)."""
    rows = [y for y in range(alpha.height) if alpha.crop((0, y, alpha.width, y + 1)).getbbox()]
    runs = []
    for y in rows:
        if runs and y == runs[-1][1] + 1:
            runs[-1][1] = y
        else:
            runs.append([y, y])
    return runs


def test_the_end_card_sentence_is_one_line_r62_d(video_root):
    from PIL import Image

    text = "Internal review copy, not for public release before the ISARC 2027 results."
    piece = {"segment": "N23", "kind": "end_card", "at": "end_card", "layout": rn.CARD, "text": text, "item": 0}
    alpha = Image.open(rn.draw_state([piece], video_root / "end.png")).getchannel("A")
    assert len(_white_rows(alpha)) == 1  # "results." no longer sits alone on a second line
    left, _top, right, _bottom = alpha.getbbox()
    assert left >= rn.MARGIN and right <= 1280 - rn.MARGIN and abs((left + right) / 2 - 640) <= 2  # centred


def test_a_footer_over_a_full_width_picture_sits_bottom_right_r62_d(video_root):
    from PIL import Image

    piece = {"segment": "ST-N1", "kind": "source", "at": "footer", "text": "source: site formal run", "item": 0}
    full = Image.open(rn.draw_state([{**piece, "layout": rs.FULL}], video_root / "full.png")).getchannel("A").getbbox()
    tiles = Image.open(rn.draw_state([{**piece, "layout": rs.TILES}], video_root / "tiles.png")).getchannel("A").getbbox()
    assert full[2] <= 1280 - rn.MARGIN + 2 and full[0] > 900 and full[3] <= 720  # right-aligned at the margin
    assert abs((tiles[0] + tiles[2]) / 2 - 640) <= 2  # under side-by-side tiles it stays centred
    assert full[1] == tiles[1]  # the same line, the same size


# --- V11d fix round 1: R62 in the trimmed singles' provenance; the timeline root ------------------------

V2_TIMELINES = Path("/mnt/cold/scenelab-isarc27/video/raw/narration/v2")


@needs_timelines
def test_r62_is_recorded_in_the_trimmed_singles_render_and_plan_json(video_root, capsys):
    for video in ("site_tasks", "adversarial", "overall_demo", "physics_fix"):
        inputs = rn.render_inputs(rn.load_timeline(video, NARRATION_ROOT))
        assert inputs["timeline_rule"].startswith("U38")
        if video in ("site_tasks", "adversarial"):
            assert inputs["timeline_rule_r62"].startswith("R62 (changes R-V52, U23)"), video
        else:
            assert "timeline_rule_r62" not in inputs, video
    out = video_root / "raw" / "plan-r62"
    assert rn.main(["plan", "--video", "site_tasks", "--video", "overall_demo", "--out-root", str(out),
                    "--timeline-root", str(NARRATION_ROOT)]) == 0  # fmt: skip
    capsys.readouterr()
    site = json.loads((out / "_plan" / "site_tasks" / "plan.json").read_text(encoding="utf-8"))
    demo = json.loads((out / "_plan" / "overall_demo" / "plan.json").read_text(encoding="utf-8"))
    assert site["timeline"]["rule_r62"].startswith("R62 (changes R-V52, U23)")
    assert "rule_r62" not in demo["timeline"] and demo["timeline"]["path"].endswith("v2b/overall_demo/timeline.json")


@needs_timelines
def test_a_trimmed_single_timeline_without_rule_r62_is_refused(video_root, tmp_path, capsys):
    doc = json.loads((NARRATION_ROOT / "site_tasks" / "timeline.json").read_text(encoding="utf-8"))
    doc.pop("rule_r62")
    (tmp_path / "old" / "site_tasks").mkdir(parents=True)
    (tmp_path / "old" / "site_tasks" / "timeline.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(rn.RenderRefused, match="no rule_r62"):
        rn.load_timeline("site_tasks", tmp_path / "old")
    assert rn.load_timeline("physics_fix", NARRATION_ROOT).doc.get("rule_r62") is None  # not a trimmed single: fine
    if (V2_TIMELINES / "adversarial" / "timeline.json").is_file():  # review cut v2's own timelines fail closed
        out = video_root / "raw" / "plan-v2"
        for flag in ("--timeline-root", "--narration-root"):  # the old name is an alias
            assert rn.main(["plan", "--video", "adversarial", "--out-root", str(out), flag, str(V2_TIMELINES)]) == rn.EXIT_CHECK_FAILED
            assert "no rule_r62" in capsys.readouterr().err
        assert not (out / "_plan" / "adversarial").exists()


# --- number labels re-derived from data/derived at burn time (U23, U19) --------------------------------


@pytest.fixture(scope="module")
def derived():
    try:
        return rn.load_derived()[0]
    except rn.RenderRefused as exc:
        pytest.skip(f"origin/main data/derived not readable here: {exc}")


@pytest.mark.parametrize(("video", "segment"), [("overall_demo", "N22"), ("adversarial", "AD-N2")])
def test_the_number_labels_are_derived_from_data_derived_now(data, onscreen, derived, video, segment):
    items = rn.check_items(onscreen, data, video)
    checked = rn.check_number_labels(items, video, derived)
    assert [c["segment"] for c in checked] == [segment] and checked[0]["equal"]
    if video == "overall_demo":
        assert checked[0]["labels"][0] == "Pipe pilot, phase 1: A 55% · D 91%"  # typed here (U23)
    else:
        assert checked[0]["labels"][1] == "8 classes real-bytes (caps 1, 7, 8, 9) · 22 synthetic only"  # typed here (U19)


def _changed(derived, path, value):
    doc = copy.deepcopy(derived)
    node = doc
    for step in path[:-1]:
        node = node[step]
    node[path[-1]] = value
    return doc


@pytest.mark.parametrize(("video", "path", "value", "match"), [
    # a consistent change (rate = k / n): the formatter renders 56%, not the approved 55%
    ("overall_demo", ("pilot.json", "conditions", "A", "1"), "A1", "differ from the approved"),
    ("overall_demo", ("site.json",), "site_pass", "differ from the approved|does not add up"),
    ("adversarial", ("stage31.json", "adversarial", "real_bytes"), 18, "AD-N2"),  # 18 + 28 != 47
    ("adversarial", ("stage31.json", "adversarial"), "shifted", "differ from the approved"),
])  # fmt: skip
def test_a_changed_data_derived_value_refuses(data, onscreen, derived, video, path, value, match):
    items = rn.check_items(onscreen, data, video)
    if value == "A1":
        cell = dict(derived["pilot.json"]["conditions"]["A"]["1"])
        cell["k"] += 1
        cell["rate"] = cell["k"] / cell["n"]
        changed = _changed(derived, path, cell)
    elif value == "site_pass":
        # the macro the paper renders SitePassTotal from, one more pass
        number = next(n for n in rn.paper_numbers_registry() if n.name == "SitePassTotal")
        changed = copy.deepcopy(derived)
        node = changed[number.source]
        for step in number.path[:-1]:
            node = node[step]
        node[number.path[-1]] += 1
    elif value == "shifted":
        adversarial = dict(derived["stage31.json"]["adversarial"])
        adversarial.update(real_bytes=18, synthetic=29, forgeries=47)  # still adds up, not the approved 19 / 28
        changed = _changed(derived, path, adversarial)
    else:
        changed = _changed(derived, path, value)
    with pytest.raises(rn.RenderRefused, match=match):
        rn.check_number_labels(items, video, changed)


def test_number_label_items_must_match_what_is_derived(data, onscreen, derived):
    items = copy.deepcopy(rn.check_items(onscreen, data, "adversarial"))
    labels = next(it for it in items if it["kind"] == "number_labels")
    labels["text"] = labels["text"][:2]
    with pytest.raises(rn.RenderRefused, match="not the ones derived now"):
        rn.check_number_labels(items, "adversarial", derived)
    with pytest.raises(rn.RenderRefused, match="derived for"):
        rn.check_number_labels([it for it in items if it["kind"] != "number_labels"], "adversarial", derived)
