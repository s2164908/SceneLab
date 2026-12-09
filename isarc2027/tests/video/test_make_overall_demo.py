"""make_overall_demo (task V10a): the window rules per source kind and their evidence, the frame
ranges read from the delivered clips' provenance, the results values through the paper's macro
formatter and the data guard, the approved text (U23) and every card's U16 length (new, redrawn
and cut whole), the order of the parts, the refusal to render without an approval, and a real build
of tiny clips with test-only text.
"""

import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
pytest.importorskip("imageio_ffmpeg")

from video import clip_common as cc  # noqa: E402
from video import make_overall_demo as mod  # noqa: E402
from video.encode import encode_frames  # noqa: E402
from video.make_system_walkthrough import SourceClip  # noqa: E402

# The approved text (U23 = Q29 unchanged, task-V10-notes.md), filled with the notes' values; typed here, not taken
# from the code under test.
EXPECTED_BURNED = [
    "Construction uses VR and simulation for hazard-recognition training, planning and inspection,"
    " but scenes are mostly hand-built.",
    "SceneLab has LLM agents write scenes, builds and runs them in Unity, and recomputes verdicts"
    " from rendered images and telemetry.",
    "RQ1: What do several agents gain over one, and at what cost?",
    "RQ2: How can physics be brought into generation so that falls, braking and pick-and-place"
    " behave credibly?",
    "RQ3: How is a plausible but wrong scene caught?",
    "Pipe-task pilot, share of runs the gates accepted: single agent A 55% vs multi-agent D 91% in"
    " phase 1, 0% vs 68% in phase 2; in phase 1, retrying A at equal spend would be expected to"
    " reach 81%.",
    "Stage 3.1 physics benchmark: 49 of 81 runs passed; construction-site tasks: 21 of 27 runs"
    " passed.",
    "Forged evidence: all 47 forgeries were detected, covering all 30 required case classes.",
    "All results are from simulation and descriptive.",
    "Internal review copy, not for public release before the ISARC 2027 results.",
]
VALUES = {
    "A1": "55%", "D1": "91%", "A2": "0%", "D2": "68%", "D1_matched": "81%", "exec_pass": "49",
    "exec_cells": "81", "site_pass": "21", "site_runs": "27", "forgeries": "47", "required": "30",
}  # fmt: skip


def derived_docs():
    """data/derived as on origin/main (the values the notes give), trimmed to what is read."""
    pilot = {
        "conditions": {
            "A": {"1": {"k": 6, "n": 11, "rate": 0.545455}, "2": {"k": 0, "n": 19, "rate": 0.0}},
            "D": {"1": {"k": 10, "n": 11, "rate": 0.909091}, "2": {"k": 13, "n": 19, "rate": 0.684211}},
        },
        "comparisons": {"D_vs_A": {"1": {"matched_retry": {"m": 4.408626, "v": 0.811734}}}},
    }
    stage31 = {
        "totals": {"cells": 81, "pass": 49},
        "by_task_set": {"C": {"pass": 21, "total": 27}, "O1": {"pass": 16, "total": 27}, "O2": {"pass": 12, "total": 27}},
        "adversarial": {
            "closed": 30, "detected": 30, "forgeries": 47, "n": 30, "real_bytes": 19,
            "real_bytes_capabilities": [1, 7, 8, 9], "real_bytes_classes": 8, "required": 30,
            "synthetic": 28, "synthetic_only_classes": 22,
        },
    }  # fmt: skip
    return {"pilot.json": pilot, "stage31.json": stage31, "site.json": {"n_pass": 21, "n_runs": 27}}


# --- windows ----------------------------------------------------------------------------------


def test_a_pipe_window_ends_four_seconds_after_the_later_goal():
    assert mod.window_pipe([488, 470], 750, 500) == (88, 588)
    assert mod.window_pipe([700], 750, 500) == (250, 750)  # clamped to the end


def test_a_montage_window_puts_the_event_three_seconds_in_which_is_the_segments_centre():
    assert mod.window_montage(100, 175, 125) == (25, 150)  # the montage's 4 s lead: the centre
    assert mod.window_montage(10, 175, 125) == (0, 125)  # c1's early event stays inside


def test_a_stage31_window_is_centred_on_the_event_and_skips_the_warm_up_frame():
    assert mod.window_centred(326, 750, 200) == (226, 426)
    assert mod.window_centred(30, 750, 200) == (1, 201)
    assert mod.window_centred(740, 750, 200) == (550, 750)


def test_two_events_are_both_in_the_window_or_refused():
    assert mod.window_two_events([511, 582], 750, 250) == (421, 671)
    with pytest.raises(ValueError, match="do not fit"):
        mod.window_two_events([100, 400], 750, 250)


def test_the_fallback_is_the_centre_of_the_usable_frames():
    assert mod.window_fallback(750, 200, 1) == (275, 475)
    with pytest.raises(ValueError):
        mod.window_fallback(100, 200)


# --- evidence ---------------------------------------------------------------------------------


def write_telemetry(directory: Path, goal_step: int | None, steps: int = 1501) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    rows = ["step,sim_time_s,robot_z,goal_reached"]
    for step in range(steps):
        reached = goal_step is not None and step >= goal_step
        rows.append(f"{step},{step * 0.02:g},{1 + step * 0.02:g},{int(reached)}")
    (directory / "telemetry.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return directory


def test_the_pipe_goal_is_the_first_telemetry_row_that_reached_it(tmp_path):
    event = mod.pipe_goal(write_telemetry(tmp_path / "e", 976))
    assert (event["kind"], event["t_s"]) == ("goal_reached", 19.52)
    assert mod.event_frame(event, 0.0) == 488
    assert event["file"]["sha256"] == cc.file_sha256(tmp_path / "e" / "telemetry.csv")
    with pytest.raises(ValueError, match="never reaches"):
        mod.pipe_goal(write_telemetry(tmp_path / "f", None))


def write_jsonl(directory: Path, name: str, rows) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return directory


def stop_rows(stop_t):
    return [
        {"type": "safety_decision", "t": 1.0, "stopped": False, "gap_m": 9, "speed_m_s": 3, "hazard": "x"},
        {"type": "safety_decision", "t": stop_t, "stopped": True, "gap_m": 2, "speed_m_s": 0.01, "hazard": "x"},
    ]


def release_rows(t):
    return [{"type": "joint", "event": "removed", "t": t, "object_id": "pick_box"}]


def test_a_stage31_event_is_the_montages_rule_with_the_file_hashed(tmp_path):
    event = mod.stage31_event(5, write_jsonl(tmp_path / "e", "safety_events.jsonl", stop_rows(13.0753)))
    assert (event["kind"], event["t_s"]) == ("stop", 13.0753)
    assert mod.event_frame(event, 0.04) == 326
    assert event["file"]["path"].endswith("safety_events.jsonl")


# --- the delivered clips' frame ranges ----------------------------------------------------------


MONTAGE_LINES = ("Stage 3.1 physics capabilities", "Real Unity recordings, real time")  # U11


def montage_doc(card=75, seg=175, events=(10, 100, 100, 100, 100, 100, 100, 100, 100)):
    segments = [
        {
            "capability": cap,
            "clip": {"frames": seg},
            "window": {"start_frame": 50, "event_frame": 50 + off, "frames": seg, "event_t_s": 2.0 + off / 25},
            "event": {"kind": "stop", "detail": "d", "source": "safety_events.jsonl"},
        }
        for cap, off in zip(range(1, 10), events, strict=True)
    ]
    return {
        "on_screen_text": {"opening_card": {"clip": {"frames": card}, "lines": list(MONTAGE_LINES)}},
        "segments": segments,
        "output": {"frames": card + 9 * seg},
    }


def test_the_montage_redraws_its_card_at_u16_and_keeps_five_seconds_of_each_segment():
    parts = mod.montage_parts(montage_doc())
    assert [(p.id, p.source, p.card, p.count) for p in parts[:1]] == [("montage.card", None, "montage_opening", 100)]
    assert [(p.id, p.start, p.count) for p in parts[1:3]] == [
        ("montage.c1", 75, 125), ("montage.c2", 75 + 175 + 25, 125)
    ]  # fmt: skip
    assert sum(p.count for p in parts) == 100 + 9 * 125
    assert parts[2].window["evidence"]["segment"]["offset_in_segment"] == 100


def test_the_redrawn_montage_card_is_u11s_text_at_its_u16_length():
    card = mod.redrawn_card("montage_opening", list(MONTAGE_LINES))
    assert (card["lines"], card["decision"], card["characters"], card["frames"]) == (list(MONTAGE_LINES), "U11", 63, 100)
    doc = montage_doc()
    doc["on_screen_text"]["opening_card"]["lines"] = ["Stage 3.1 physics", "Real Unity recordings, real time"]
    with pytest.raises(cc.UnapprovedText):
        mod.montage_parts(doc)
    text = mod.plan_text(VALUES, [], {"montage_opening": list(MONTAGE_LINES)})
    assert text["cards"]["montage_opening"]["frames"] == 100 and text["burned_lines"] == EXPECTED_BURNED


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["segments"].reverse(),
        lambda d: d["output"].update(frames=1),
        lambda d: d["segments"][3]["window"].update(frames=170),
    ],
)
def test_a_montage_provenance_that_does_not_add_up_is_refused(mutate):
    doc = montage_doc()
    mutate(doc)
    with pytest.raises(mod.OverallRefused):
        mod.montage_parts(doc)


def site_doc(tmp_path, *, missing=()):
    cells, texts, at = {}, {}, 0
    for name, cap, card, rows, file in (
        ("i27-s2-w2", 2, 169, release_rows(12.44), "joint_events.jsonl"),
        ("i27-s5-w1", 5, 211, stop_rows(13.0753), "safety_events.jsonl"),
        ("i27-s8-w1", 8, 176, stop_rows(5.1951), "safety_events.jsonl"),
    ):
        directory = tmp_path / name
        if name not in missing:
            write_jsonl(directory / "evidence", file, rows)
        cells[name] = {
            "capability": cap,
            "directory": str(directory),
            "clip_frames": {"card_start": at, "episode_start": at + card, "episode_frames": 750},
            "episodes": {"hazard": {"frames_json": {"first_frame_t_s": 0.04}}},
            "prompt": f"Prompt of {name}.",
        }
        texts[name] = {"card_frames": card}
        at += card + 750
    return {
        "sources": {"cells": dict(reversed(list(cells.items())))},  # order comes from card_start
        "on_screen_text": {"cells": texts, "end_card": {"frames": 105, "lines": ["End.", "Card."]}},
        "output": {"frames": at + 105},
    }


def test_site_tasks_keep_cards_whole_and_cut_each_episode_around_its_event(tmp_path):
    parts = mod.site_parts(site_doc(tmp_path))
    assert [p.id for p in parts] == [
        "site.i27-s2-w2.card", "site.i27-s2-w2.episode", "site.i27-s5-w1.card",
        "site.i27-s5-w1.episode", "site.i27-s8-w1.card", "site.i27-s8-w1.episode", "site.end_card",
    ]  # fmt: skip
    s5 = parts[3]
    assert (s5.start, s5.count) == (919 + 211 + 226, 200)  # event frame 326, centred
    assert s5.window["evidence"]["hazard"]["frame"] == 326 and s5.window["fallback"] is None
    assert (parts[-1].start, parts[-1].count) == (169 + 211 + 176 + 3 * 750, 105)


def test_a_site_episode_without_evidence_falls_back_to_the_centre_and_says_so(tmp_path):
    parts = mod.site_parts(site_doc(tmp_path, missing=("i27-s5-w1",)))
    s5 = parts[3]
    assert s5.start == 919 + 211 + 275 and "fallback" in s5.window["rule"]
    assert "No such file" in s5.window["fallback"]


def fix_doc(tmp_path, left_t=23.32, right_t=20.48):
    recordings = {}
    for name, t in (("execution 0", left_t), ("execution 3 (selected)", right_t)):
        directory = tmp_path / name.split()[1]
        write_jsonl(directory / "evidence", "joint_events.jsonl", release_rows(t))
        recordings[name] = {"directory": str(directory), "episode": {"frames_json": {"first_frame_t_s": 0.04}}}
    return {
        "clip_frames": {"card_start": 0, "episode_start": 349, "episode_frames": 750},
        "segments": [{"part": "opening card", "clip": {"frames": 349}}, {"part": "episode"}],
        "on_screen_text": {"card_paragraphs": ["Passed after evolution.", "Shown: two executions."]},
        "sources": {"recordings": recordings, "record": {"capability": 4}},
        "output": {"frames": 1099},
    }


def test_physics_fix_shows_both_placements_in_its_ten_seconds(tmp_path):
    card, episode = mod.fix_parts(fix_doc(tmp_path))
    assert (card.start, card.count) == (0, 349)
    assert (episode.start, episode.count) == (349 + 421, 250)
    assert {e["frame"] for e in episode.window["evidence"].values()} == {511, 582}


def test_physics_fix_with_placements_too_far_apart_centres_on_the_selected_one(tmp_path):
    _card, episode = mod.fix_parts(fix_doc(tmp_path, left_t=2.0))
    assert episode.start == 349 + 511 - 125 and episode.window["fallback"]


def adversarial_doc(tmp_path):
    write_jsonl(tmp_path / "adv" / "evidence", "safety_events.jsonl", stop_rows(5.1951))
    return {
        "clip_frames": {"opening_start": 0, "episode_start": 423, "episode_frames": 750, "end_start": 1173},
        "on_screen_text": {"opening_paragraphs": ["Forged evidence."], "end_paragraphs": ["All detected."]},
        "sources": {
            "record": {"capability": 8},
            "recording": {"directory": str(tmp_path / "adv"), "episode": {"frames_json": {"first_frame_t_s": 0.04}}},
        },
        "output": {"frames": 1567},
    }


def test_adversarial_keeps_both_cards_and_ten_seconds_around_the_stop(tmp_path):
    parts = mod.adversarial_parts(adversarial_doc(tmp_path))
    assert [(p.start, p.count) for p in parts] == [(0, 423), (423 + 4, 250), (1173, 394)]


def pipe_recording(tmp_path, name, goal_step):
    directory = tmp_path / name
    write_telemetry(directory / "evidence", goal_step)
    return {"directory": str(directory), "frames": {"frames_json": {"first_frame_t_s": 0.0}}}


def walkthrough_sources(tmp_path):
    a_doc = {"sources": {"recordings": {"a_final": pipe_recording(tmp_path, "a", 975), "d_winner": pipe_recording(tmp_path, "d", 976)}}}
    lineage_doc = {
        "window_rule": {"parts": {"title_card_frames": 406, "side_by_side_frames": 750, "interior_still_frames_each": 75}},
        "on_screen_text": {"card": {"frames": 406}},
        "segments": [{"part": "title card", "clip": {"frames": 406}}]
        + [{"part": f"interior_fixed t = {t} s", "clip": {"frames": 75}} for t in (0, 10, 20)],
        "sources": {"recordings": {"d_root": pipe_recording(tmp_path, "r", 976), "d_winner": pipe_recording(tmp_path, "d", 976)}},
    }  # fmt: skip
    a = SourceClip("pipe_a_vs_d", Path("a.mp4"), Path("a.json"), a_doc, 750, "a" * 64)
    lineage = SourceClip("pipe_d_lineage", Path("l.mp4"), Path("l.json"), lineage_doc, 1381, "b" * 64)
    walk = {
        "clip_frames": {
            "starts": {"card_intro": 0, "card_counts": 329, "pipe_a_vs_d": 450, "card_selected": 1200, "pipe_d_lineage": 1354},
            "frames": {"card_intro": 329, "card_counts": 121, "pipe_a_vs_d": 750, "card_selected": 154, "pipe_d_lineage": 975},
        },
        "segments": [{"part": "a", "source_sha256": "a" * 64}, {"part": "l", "source_sha256": "b" * 64}],
        "output": {"frames": 2329},
        "on_screen_text": {"cards": {k: {"paragraphs": [f"Card {k}."]} for k in ("intro", "counts", "selected")}},
    }  # fmt: skip
    return walk, a, lineage


def test_the_walkthrough_keeps_its_cards_and_cuts_each_clip_to_twenty_seconds(tmp_path):
    parts = mod.walkthrough_parts(*walkthrough_sources(tmp_path))
    assert [(p.id, p.source, p.start, p.count) for p in parts] == [
        ("walkthrough.card_intro", "system_walkthrough", 0, 329),
        ("walkthrough.card_counts", "system_walkthrough", 329, 121),
        ("walkthrough.pipe_a_vs_d", "pipe_a_vs_d", 88, 500),
        ("walkthrough.card_selected", "system_walkthrough", 1200, 154),
        ("walkthrough.lineage_chase", "pipe_d_lineage", 406 + 88, 500),
    ]
    assert parts[2].window["evidence"]["d_winner"]["t_s"] == 19.52


def test_a_walkthrough_of_other_pipe_clips_is_refused(tmp_path):
    walk, a, lineage = walkthrough_sources(tmp_path)
    walk["segments"][0]["source_sha256"] = "c" * 64
    with pytest.raises(mod.OverallRefused, match="not made from"):
        mod.walkthrough_parts(walk, a, lineage)
    walk, a, lineage = walkthrough_sources(tmp_path)
    walk["clip_frames"]["frames"]["card_counts"] = 120
    with pytest.raises(mod.OverallRefused, match="add up"):
        mod.walkthrough_parts(walk, a, lineage)


# --- the results values -----------------------------------------------------------------------


def test_the_values_are_rendered_by_the_papers_formatter_as_the_notes_give_them():
    values, facts, problems = mod.results_values(derived_docs())
    assert (values, problems) == (VALUES, [])
    assert facts["D1_matched"] == {"macro": "PilotDOneMatchedV", "file": "pilot.json",
                                   "path": ["comparisons", "D_vs_A", "1", "matched_retry", "v"], "value": 0.811734}  # fmt: skip
    assert (facts["A1"]["k"], facts["A1"]["n"]) == (6, 11)
    assert facts["by_task_set_sum"]["pass"] == 49


def test_the_percent_is_the_paper_macros_rendering_not_a_new_rounding(monkeypatch):
    from analysis import paper_numbers

    assert mod.paper_numbers is paper_numbers
    calls = []
    real = paper_numbers.format_value
    monkeypatch.setattr(paper_numbers, "format_value", lambda *a: calls.append(a) or real(*a))
    mod.results_values(derived_docs())
    assert (0.811734, "rate_pct", 0) in calls
    assert mod.screen_text("81\\%") == "81%"
    with pytest.raises(mod.OverallRefused):
        mod.screen_text("1\\,794")


@pytest.mark.parametrize(
    "mutate, fragment",
    [
        (lambda d: d["pilot.json"]["conditions"]["A"]["1"].update(rate=0.6), "not k/n"),
        (lambda d: d["stage31.json"]["by_task_set"]["C"].update(total=26), "sum"),
        (lambda d: d["stage31.json"]["adversarial"].update(detected=29), "detected"),
        (lambda d: d["pilot.json"]["conditions"]["D"].pop("2"), "D2"),
    ],
)
def test_derived_files_that_do_not_add_up_are_problems(mutate, fragment):
    docs = copy.deepcopy(derived_docs())
    mutate(docs)
    _values, _facts, problems = mod.results_values(docs)
    assert any(fragment in p for p in problems), problems
    with pytest.raises(mod.OverallRefused, match="data guard"):
        mod.plan_text(*mod.results_values(docs)[::2])


def test_any_other_value_is_refused_before_composing():
    docs = derived_docs()
    docs["site.json"]["n_pass"] = 22
    values, _facts, problems = mod.results_values(docs)
    with pytest.raises(mod.OverallRefused, match="site_pass"):
        mod.plan_text(values, problems)


# --- the text ---------------------------------------------------------------------------------


def test_the_approved_lines_are_the_notes_text_filled():
    text = mod.plan_text(VALUES, [])
    assert text["burned_lines"] == EXPECTED_BURNED == list(mod.APPROVED_LINES)


def test_every_new_card_is_u16():
    cards = mod.plan_text(VALUES, [])["cards"]
    for key, card in cards.items():
        joined = "\n".join(card["paragraphs"])
        assert card["seconds"] == max(4.0, len(joined) / 20), key
        assert card["frames"] == round(card["seconds"] * 25 + 1e-9), key
    assert {k: c["frames"] for k, c in cards.items()} == {
        "need": 320, "rq1": 100, "rq2": 133, "rq3": 100, "results": 536, "end": 100
    }  # fmt: skip


def test_a_changed_template_is_not_burned(monkeypatch):
    monkeypatch.setitem(mod.CARD_TEMPLATES, "end", ("Public copy.",))
    with pytest.raises(cc.UnapprovedText):
        mod.plan_text(VALUES, [])


def test_the_parts_are_in_q29s_order():
    cards = mod.plan_text(VALUES, [])["cards"]
    sections = {k: [mod.Part(f"{k}.x", 10, k)] for k in (mod.WALKTHROUGH, mod.MONTAGE, mod.SITE, mod.FIX, mod.ADVERSARIAL)}
    ids = [p.id for p in mod.assemble(cards, sections)]
    assert ids == [
        "card.need", "card.rq1", "system_walkthrough.x", "card.rq2", "physics_montage.x",
        "site_tasks.x", "physics_fix.x", "card.rq3", "adversarial.x", "card.results", "card.end",
    ]  # fmt: skip


# --- rendering ----------------------------------------------------------------------------------


def test_the_text_is_approved_as_u23_and_nothing_is_rendered_without_an_approval(video_root, monkeypatch):
    assert mod.APPROVED_DECISION == "U23"
    text = mod.plan_text(VALUES, [])
    monkeypatch.setattr(mod, "APPROVED_DECISION", None)
    with pytest.raises(mod.ApprovalPending):
        mod.render([], text, {}, out_dir=video_root / "out", name="x", threads=1)
    assert not (video_root / "out").exists()


TEST_TEMPLATES = {k: (f"TEST ONLY {k} card.",) for k in mod.CARD_TEMPLATES}
COLOURS = {"one": (200, 40, 40), "two": (40, 200, 40)}


@pytest.fixture
def tiny(video_root, tmp_path, write_frames, monkeypatch):
    """Two tiny delivered clips and a plan of cuts and new cards, with test-only card text."""
    clips = {}
    for name, (r, g, b) in COLOURS.items():
        frames = write_frames(tmp_path / name, 30, size=(1280, 720), color=lambda n, r=r, g=g, b=b: (r, (g + 6 * n) % 256, b))
        clips[name] = encode_frames(frames, video_root / "clips" / f"{name}.mp4")
    monkeypatch.setattr(mod, "CARD_TEMPLATES", {k: TEST_TEMPLATES[k] for k in ("need", "end")})
    monkeypatch.setattr(mod, "APPROVED_LINES", tuple(TEST_TEMPLATES["need"] + TEST_TEMPLATES["end"]))
    monkeypatch.setattr(mod, "APPROVED_DECISION", "TEST")
    text = mod.plan_text(VALUES, [])
    parts = [
        mod.Part("card.need", text["cards"]["need"]["frames"], card="need"),
        mod.Part("one.window", 10, "one", 12),
        mod.Part("two.window", 8, "two", 5),
        mod.Part("card.end", text["cards"]["end"]["frames"], card="end"),
    ]
    return {"clips": clips, "text": text, "parts": parts, "root": video_root}


def build(tiny, out):
    return mod.render(tiny["parts"], tiny["text"], tiny["clips"], out_dir=tiny["root"] / out, name="demo", threads=2)


def test_a_render_joins_cards_and_frame_exact_cuts(tiny, decode_frame):
    result = build(tiny, "a")
    assert result["frames"] == 100 + 10 + 8 + 100
    info = cc.clip_facts(result["clip"], result["frames"])
    assert info["frames"] == 218
    first_cut = decode_frame(result["clip"], 100).getpixel((640, 360))
    assert abs(first_cut[1] - (40 + 6 * 12)) < 8 and first_cut[0] > 150
    assert [a["source_frame"] for a in result["alignment"] if a["part"] == "two.window"] == [5, 9, 12]
    assert result["contact_sheet"] == tiny["root"] / "a" / "demo" / "contact-sheet.png"
    assert result["contact_sheet"].exists() and len(result["stills"]) == 4


def test_a_render_refuses_lines_that_are_not_the_approved_ones(tiny, monkeypatch):
    monkeypatch.setattr(mod, "APPROVED_LINES", ("something else",))
    with pytest.raises(cc.UnapprovedText):
        build(tiny, "c")
    assert not (tiny["root"] / "c").exists()


def test_the_same_inputs_render_the_same_file(tiny):
    first, second = build(tiny, "a"), build(tiny, "b")
    assert cc.file_sha256(first["clip"]) == cc.file_sha256(second["clip"])


# --- the command line -------------------------------------------------------------------------


@pytest.fixture
def fake_inputs(tmp_path, monkeypatch):
    sections = {
        mod.WALKTHROUGH: mod.walkthrough_parts(*walkthrough_sources(tmp_path)),
        mod.MONTAGE: mod.montage_parts(montage_doc()),
        mod.SITE: mod.site_parts(site_doc(tmp_path)),
        mod.FIX: mod.fix_parts(fix_doc(tmp_path)),
        mod.ADVERSARIAL: mod.adversarial_parts(adversarial_doc(tmp_path)),
    }
    values, facts, problems = mod.results_values(derived_docs())
    inputs = mod.Inputs(
        {}, derived_docs(), {"pilot.json": {"commit": "c"}}, values, facts, problems, sections,
        {"montage_opening": list(MONTAGE_LINES)},
    )  # fmt: skip
    monkeypatch.setattr(mod, "load_all", lambda clips_root, repo, ref: inputs)
    monkeypatch.setattr(cc, "tool_info", lambda root, command, script: {"commit": "abc", "command": list(command)})
    return inputs


def test_plan_only_writes_the_plan_json_and_no_picture(video_root, fake_inputs, capsys):
    assert mod.main(["--plan-only"]) == 0
    plan_path = video_root / "raw" / "overall_demo" / "plan.json"
    doc = json.loads(plan_path.read_text(encoding="utf-8"))
    assert doc["approval"] == {"decision": "Q29", "status": "approved", "approved_decision": "U23"}
    assert doc["plan"]["total_frames"] == 7045 and doc["plan"]["within_3_to_5_min"]
    assert doc["burned_lines"] == EXPECTED_BURNED
    assert len(doc["plan"]["windows"]) == 1 + 1 + 9 + 3 + 1 + 1 and doc["plan"]["fallbacks"] == []
    assert {c["part"] for c in doc["plan"]["card_length_check"]} >= {"site.end_card", "physics_fix.card"}
    assert not list(video_root.rglob("*.mp4")) and not list(video_root.rglob("*.png"))
    assert "281.8 s" in capsys.readouterr().out


def test_a_render_run_without_the_approval_is_refused_and_writes_nothing(video_root, fake_inputs, monkeypatch):
    monkeypatch.setattr(mod, "APPROVED_DECISION", None)
    with pytest.raises(mod.ApprovalPending):
        mod.main([])
    assert not (video_root / "final").exists()


# --- the real delivered clips (read only; skipped where they are not) ---------------------------


REAL_CLIPS = Path("/mnt/cold/scenelab-isarc27/video/clips")


@pytest.mark.skipif(not (REAL_CLIPS / "system_walkthrough.json").exists(), reason="no delivered clips here")
def test_the_real_plan_is_four_point_seven_minutes_with_every_window_from_evidence():
    repo = Path(__file__).resolve().parents[2]
    try:
        inputs = mod.load_all(REAL_CLIPS, repo)
    except mod.OverallRefused as exc:
        if "cannot read" in str(exc):
            pytest.skip(f"no origin/main here: {exc}")
        raise
    text = mod.plan_text(inputs.values, inputs.problems, inputs.redrawn)
    plan = mod.plan_document(mod.assemble(text["cards"], inputs.sections), text)
    assert plan["total_frames"] == 7045 and plan["fallbacks"] == []
    assert len(plan["card_length_check"]) == 10  # 3 walkthrough, 3 + 1 site, 1 fix, 2 adversarial cards
    lineage = [p for p in inputs.sections[mod.WALKTHROUGH] if p.source == mod.LINEAGE]
    assert [(p.id, p.count) for p in lineage] == [("walkthrough.lineage_chase", 500)]  # U26
    first, last = lineage[0].window["side_by_side_frames"]
    assert first <= lineage[0].start and lineage[0].end - 1 <= last


@pytest.mark.skipif(not (REAL_CLIPS / "system_walkthrough.json").exists(), reason="no delivered clips here")
def test_the_whole_real_plan_has_no_still_part_or_still_window_u26():
    repo = Path(__file__).resolve().parents[2]
    try:
        inputs = mod.load_all(REAL_CLIPS, repo)
    except mod.OverallRefused as exc:
        if "cannot read" in str(exc):
            pytest.skip(f"no origin/main here: {exc}")
        raise
    text = mod.plan_text(inputs.values, inputs.problems, inputs.redrawn)
    parts = mod.assemble(text["cards"], inputs.sections)
    plan = mod.plan_document(parts, text)
    assert not [p.id for p in parts if "still" in p.id]
    assert not [w["part"] for w in plan["windows"] if "still" in w["part"] or "U18" in w["rule"]]
    # the still pairs as the delivered clips' provenance place them: pipe_d_lineage's (its
    # interior_fixed segments, after card + side by side) and the walkthrough's copy of them
    lineage = inputs.sources[mod.LINEAGE].provenance
    walk = inputs.sources[mod.WALKTHROUGH].provenance
    lo, hi = walk["sources"][mod.LINEAGE]["used"]["interior_pairs_frames"]
    shift = walk["clip_frames"]["starts"][mod.LINEAGE] - walk["sources"][mod.LINEAGE]["used"]["frames"][0]
    stills = {mod.LINEAGE: (lo, hi), mod.WALKTHROUGH: (lo + shift, hi + shift)}
    parts_doc = lineage["window_rule"]["parts"]
    assert lo == parts_doc["title_card_frames"] + parts_doc["side_by_side_frames"]
    for part in parts:
        if part.source in stills:
            first, last = stills[part.source]
            assert part.end - 1 < first or part.start > last, part.id  # no frame of a still pair
    assert all(p.u16_text for p in parts if p.source == mod.WALKTHROUGH)  # only its cards are used


def test_the_provenance_lists_the_total_duration_and_every_window(fake_inputs):
    text = mod.plan_text(fake_inputs.values, fake_inputs.problems, fake_inputs.redrawn)
    plan = mod.plan_document(mod.assemble(text["cards"], fake_inputs.sections), text)
    plan_doc = {"tool": {"commit": "abc"}, "plan": plan, "data": mod.data_block(fake_inputs), "sources": {},
                "approval": {"decision": "Q29", "status": "approved", "approved_decision": "U23"}}  # fmt: skip
    result = {"decision": "U23", "alignment": [], "card_clips": {}}
    doc = mod.provenance(plan_doc, {"frames": 7045}, result, text)
    assert (doc["schema"], doc["clip_id"], doc["decision"]["id"]) == ("isarc27-video-clip/v1", "overall_demo", "U23")
    assert doc["total_duration_s"] == 281.8 and doc["window_rule"]["frames"] == 7045
    windows = doc["window_rule"]["windows"]
    assert len(windows) == 16
    assert "U26" in doc["decision"]["related"] and doc["cut"] == "review"
    assert "U18" not in doc["decision"]["related"]  # R-V45: U26 replaces it in the demo
    assert mod.provenance(plan_doc, {"frames": 7045}, result, text, cut="final")["cut"] == "final"
    assert doc["on_screen_text"]["redrawn_cards"]["montage_opening"]["decision"] == "U11"
    assert all({"source_clip", "source_frames", "rule", "evidence", "part"} <= set(w) for w in windows)
    assert doc["on_screen_text"]["burned_lines"] == EXPECTED_BURNED
    assert doc["on_screen_text"]["data"]["values"] == VALUES


# --- review fix round 1 (R-V42) ----------------------------------------------------------------


def test_a_card_cut_whole_from_a_clip_must_be_at_least_its_u16_length():
    text = "x" * 100  # 5 s: 125 frames
    ok = mod.Part("clip.card", 125, "clip", 0, u16_text=text)
    assert mod.check_card_lengths([ok]) == [{"part": "clip.card", "frames": 125, "u16_frames": 125, "characters": 100}]
    with pytest.raises(mod.OverallRefused, match="shorter than U16: clip.card is 124 frames, U16 asks 125"):
        mod.check_card_lengths([mod.Part("clip.card", 124, "clip", 0, u16_text=text)])
    with pytest.raises(mod.OverallRefused, match="no text"):
        mod.check_card_lengths([mod.Part("clip.card", 125, "clip", 0, u16_text=" ")])


def test_assemble_refuses_a_reused_card_shorter_than_u16(tmp_path):
    cards = mod.plan_text(VALUES, [], {"montage_opening": list(MONTAGE_LINES)})["cards"]
    sections = {k: [] for k in (mod.WALKTHROUGH, mod.SITE, mod.FIX, mod.ADVERSARIAL)}
    sections[mod.MONTAGE] = [mod.Part("montage.card", 75, mod.MONTAGE, 0, u16_text="\n".join(MONTAGE_LINES))]
    with pytest.raises(mod.OverallRefused, match="montage.card is 75 frames, U16 asks 100"):
        mod.assemble(cards, sections)
    sections[mod.MONTAGE] = [mod.Part("montage.card", 75, card="montage_opening")]
    with pytest.raises(mod.OverallRefused, match="not the U16 length"):
        mod.assemble(cards, sections)


def test_the_lineage_twenty_seconds_are_one_pure_chase_window_u26(tmp_path):
    parts = mod.walkthrough_parts(*walkthrough_sources(tmp_path))
    assert not [p for p in parts if "still" in p.id]
    lineage = [p for p in parts if p.source == "pipe_d_lineage"]
    assert len(lineage) == 1
    chase = lineage[0]
    assert (chase.id, chase.count) == ("walkthrough.lineage_chase", 500)
    w = chase.window
    # the side by side is frames 406..1155 of the clip (card 406, then 750); the still pairs follow
    assert w["side_by_side_frames"] == [406, 1155]
    assert w["source_frames"] == [494, 993] and w["episode_frames"] == [88, 587] and w["frames"] == 500
    assert 406 <= chase.start and chase.end - 1 <= 1155
    # the a_vs_d evidence rule: ends 4 s after the later goal_reached of root and winner
    assert {e["frame"] for e in w["evidence"].values()} == {488} and w["fallback"] is None
    assert "U26" in w["rule"] and "4 s after the later goal_reached" in w["rule"]
    assert "U18" not in w["rule"]


def test_the_lineage_window_is_clamped_to_the_side_by_side_not_into_the_stills(tmp_path):
    walk, a, lineage = walkthrough_sources(tmp_path)
    late = pipe_recording(tmp_path, "late", 1490)  # goal at frame 745 of 750
    lineage.provenance["sources"]["recordings"]["d_winner"] = late
    chase = mod.walkthrough_parts(walk, a, lineage)[-1]
    assert chase.window["episode_frames"] == [250, 749] and chase.window["source_frames"] == [656, 1155]


def test_a_lineage_without_evidence_falls_back_inside_the_side_by_side(tmp_path):
    walk, a, lineage = walkthrough_sources(tmp_path)
    lineage.provenance["sources"]["recordings"]["d_root"]["directory"] = str(tmp_path / "missing")
    chase = mod.walkthrough_parts(walk, a, lineage)[-1]
    assert (chase.start, chase.count) == (406 + 125, 500) and chase.window["fallback"]


def test_a_lineage_side_by_side_shorter_than_twenty_seconds_is_refused(tmp_path):
    walk, a, lineage = walkthrough_sources(tmp_path)
    lineage.provenance["window_rule"]["parts"]["side_by_side_frames"] = 499  # a consistent shorter clip
    lineage = SourceClip(lineage.clip_id, lineage.path, lineage.provenance_path, lineage.provenance, 1381 - 251, lineage.sha256)
    walk["clip_frames"]["frames"]["pipe_d_lineage"] -= 251
    walk["output"]["frames"] -= 251
    with pytest.raises(mod.OverallRefused, match="shorter than the 500-frame window"):
        mod.walkthrough_parts(walk, a, lineage)


def test_the_total_is_review_cut_ones_7045_frames(fake_inputs, video_root, monkeypatch):
    assert mod.TOTAL_FRAMES == 7045
    mod.check_total({"total_frames": 7045})
    with pytest.raises(mod.OverallRefused, match="not the 7045"):
        mod.check_total({"total_frames": 7044})
    monkeypatch.setattr(mod, "TOTAL_FRAMES", 7046)
    with pytest.raises(mod.OverallRefused, match="not the 7046"):
        mod.main(["--plan-only"])
    assert not (video_root / "raw").exists()


def test_the_final_cut_goes_to_final_and_the_review_cut_stays_in_review(video_root):
    assert mod.output_target(True, None) == (video_root / "final", "overall_demo")
    assert mod.output_target(False, None) == (video_root / "final" / "review", "overall_demo-review1")
    assert mod.output_target(True, str(video_root / "raw" / "x")) == (video_root / "raw" / "x", "overall_demo")


@pytest.fixture
def fake_final(video_root, fake_inputs, monkeypatch):
    """main with render, output_block and the delivery faked; ``calls`` in the order they happen."""
    calls = []

    def fake_render(parts, text, paths, *, out_dir, name, threads, work_dir=None):
        calls.append(("render", out_dir, name, work_dir))
        return {"clip": out_dir / f"{name}.mp4", "frames": sum(p.count for p in parts), "contact_sheet": "s",
                "stills": [], "decision": "U23", "alignment": [], "card_clips": {}}  # fmt: skip

    def fake_deliver(out_dir, clips_root, pinned, document, memory):
        calls.append(("deliver", out_dir, pinned, document["cut"], memory))
        return {"copies": {}, "readme": {"path": str(out_dir / "README.md"), "sha256": "r"}}

    monkeypatch.setattr(mod, "render", fake_render)
    monkeypatch.setattr(cc, "output_block", lambda clip, frames, **extra: {"frames": frames, "duration_s": frames / 25, "sha256": "x", "path": str(clip)})
    monkeypatch.setattr(mod.final_delivery, "deliver", fake_deliver)
    return calls


def test_final_mode_checks_the_delivery_first_then_renders_and_delivers(video_root, fake_final, monkeypatch):
    calls = fake_final
    monkeypatch.setattr(mod.final_delivery, "check_sources", lambda root, pins, memory: calls.append(("check", pins, memory)))
    memory = video_root / "raw" / "memory" / "diag-summary.json"
    assert mod.main(["--final"]) == 0
    work = video_root / "raw" / "overall_demo" / "final-work"
    assert calls == [
        ("check", mod.SOURCE_SHA256, memory),
        ("render", video_root / "final", "overall_demo", work),
        ("deliver", video_root / "final", mod.SOURCE_SHA256, "final", memory),
    ]
    doc = json.loads((video_root / "final" / "overall_demo.json").read_text(encoding="utf-8"))
    assert doc["cut"] == "final" and doc["output"]["frames"] == 7045
    assert not (video_root / "final" / "review").exists()
    calls.clear()
    assert mod.main([]) == 0  # the review cut: no delivery check, its intermediates where they were
    assert calls == [("render", video_root / "final" / "review", "overall_demo-review1", None)]
    assert (video_root / "final" / "review" / "overall_demo-review1.json").exists()
    calls.clear()
    mod.main(["--final", "--out-dir", str(video_root / "raw" / "x"), "--work-dir", str(video_root / "raw" / "w")])
    assert calls[1] == ("render", video_root / "raw" / "x", "overall_demo", video_root / "raw" / "w")


def test_a_refused_delivery_leaves_final_untouched(video_root, fake_final):
    # the real check: no delivered clips and no memory summary under this VIDEO_ROOT
    with pytest.raises(mod.final_delivery.DeliveryRefused):
        mod.main(["--final"])
    assert fake_final == [] and not (video_root / "final").exists()


def test_the_final_render_keeps_only_stills_and_contact_sheet_in_its_folder(tiny):
    work = tiny["root"] / "raw" / "final-work"
    result = mod.render(tiny["parts"], tiny["text"], tiny["clips"], out_dir=tiny["root"] / "final",
                        name="overall_demo", threads=2, work_dir=work)  # fmt: skip
    own = tiny["root"] / "final" / "overall_demo"
    names = sorted(p.name for p in own.iterdir())
    assert names == sorted(["contact-sheet.png", *(Path(s).name for s in result["stills"])])
    assert all(p.is_file() for p in own.iterdir())
    assert list(work.glob("card-*.mp4")) and (work / "alignment").exists()
    assert sorted(p.name for p in (tiny["root"] / "final").iterdir()) == ["overall_demo", "overall_demo.mp4"]


def test_the_required_classes_come_from_the_case_count_macro():
    values, facts, problems = mod.results_values(derived_docs())
    assert (values["required"], facts["required"]["macro"], facts["required"]["path"]) == ("30", "AdversarialCaseCount", ["adversarial", "n"])
    docs = copy.deepcopy(derived_docs())
    docs["stage31.json"]["adversarial"]["n"] = 31
    assert any("AdversarialCaseCount" in p for p in mod.results_values(docs)[2])


def test_the_fallback_picks_the_selected_side_by_its_key(tmp_path):
    doc = fix_doc(tmp_path, left_t=2.0)
    recordings = doc["sources"]["recordings"]
    doc["sources"]["recordings"] = {"z execution 0": recordings["execution 0"], "a execution 3 (selected)": recordings["execution 3 (selected)"]}
    _card, episode = mod.fix_parts(doc)
    assert episode.start == 349 + 511 - 125  # the selected side's release, though it sorts first
    del doc["sources"]["recordings"]["a execution 3 (selected)"]
    doc["sources"]["recordings"]["b execution 3"] = recordings["execution 3 (selected)"]
    with pytest.raises(mod.OverallRefused, match="selected"):
        mod.fix_parts(doc)


def test_the_redrawn_montage_card_counts_in_the_montage_section(video_root, fake_inputs):
    mod.main(["--plan-only"])
    doc = json.loads((video_root / "raw" / "overall_demo" / "plan.json").read_text(encoding="utf-8"))
    assert doc["plan"]["sections_seconds"]["montage"] == 49.0 and "montage.card" not in doc["plan"]["sections_seconds"]
