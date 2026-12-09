"""make_system_walkthrough (task V8c): the source-clip and database checks, the burn guard and the
exact text on screen (U21), the frame-exact cut of pipe_d_lineage, the provenance, and a real build
of the clip from tiny delivered clips.
"""

import copy
import json
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("yaml")
imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")

from video import clip_common as cc  # noqa: E402
from video import make_system_walkthrough as msw  # noqa: E402
from video import pilot_stats as ps  # noqa: E402
from video.encode import encode_frames  # noqa: E402

from test_pilot_stats import COUNTS, RUN_ROW, WINNER, FakeConnection  # noqa: E402

# What is burned, typed here and not taken from the code under test (U21, filled).
EXPECTED_BURNED = [
    "Condition D on the pipe task (pilot block 2, seed 33).",
    "Candidates are proposed and run in Unity; evolution adds refinement children; ranking"
    " compares those that pass gate H.",
    "The run is accepted only if gates H and V hold on every replay of the selected candidate.",
    "This run produced 12 candidates (3 initial, 9 refinements) over rounds 0-3. All 12 passed"
    " gate H.",
    "The selected candidate is a round-1 refinement. Its replays at seeds 11, 22 and 33 passed H"
    " and V, so the run was accepted.",
]
VALUES = {
    "block": "2",
    "seed": "33",
    "n": "12",
    "initial": "3",
    "refine": "9",
    "max_round": "3",
    "h_pass": "12",
    "winner_round": "1",
    "replay_seeds": "11, 22 and 33",
}
A_FRAMES = 20
CARD, CHASE, STILL = 10, 12, 4  # the tiny pipe_d_lineage: card, side by side, three pairs
LINEAGE_FRAMES = CARD + CHASE + 3 * STILL
CANDIDATE = {"id": WINNER, "round": 1, "kind": "refine"}
CARD_COLOUR, CHASE_COLOUR = (200, 30, 30), (30, 160, 60)
STILL_COLOURS = [(30, 40, 200), (200, 200, 30), (30, 200, 200)]


def stats_doc(**kw):
    counts = {**COUNTS, **kw.pop("counts", {})}
    return ps.query_pilot_stats(
        connect=lambda: FakeConnection(counts=counts, run={**RUN_ROW, **kw})
    )


def a_vs_d_doc(**mutate):
    doc = {
        "clip_id": "pipe_a_vs_d",
        "schema": cc.SCHEMA,
        "sources": {
            "manifest_entry": {
                "source": {"block": 2, "seed": 33, "d": {"run_id": ps.RUN_ID}, "scene": "heldout-01"}
            },
            "recordings": {
                "d_winner": {
                    "seed": 33,
                    "run_id": ps.RUN_ID,
                    "run_status": "ACCEPTED",
                    "candidate": CANDIDATE,
                }
            },
        },
    }
    for path, value in mutate.items():
        node = doc
        *head, last = path.split("__")
        for key in head:
            node = node[key]
        node[last] = value
    return doc


def lineage_doc(card=(CARD, CARD, CARD), **mutate):
    pairs = [
        {"part": f"interior_fixed t = {t} s", "clip": {"frames": STILL}} for t in (0, 10, 20)
    ]
    doc = {
        "clip_id": "pipe_d_lineage",
        "schema": cc.SCHEMA,
        "window_rule": {
            "parts": {
                "title_card_frames": card[0],
                "side_by_side_frames": CHASE,
                "interior_still_frames_each": STILL,
            }
        },
        "on_screen_text": {"card": {"frames": card[1]}, "burned_lines": ["root", "descendant"]},
        "segments": [{"part": "title card", "clip": {"frames": card[2]}}, {"side": 1}, *pairs],
        "sources": {
            "manifest_entry": {"source": {"run_id": ps.RUN_ID}},
            "recordings": {"d_winner": {"seed": 33, "candidate": CANDIDATE}},
        },
    }
    for path, value in mutate.items():
        node = doc
        *head, last = path.split("__")
        for key in head:
            node = node[key]
        node[last] = value
    return doc


def pair_of(**kw):
    return msw.check_pilot_pair(a_vs_d_doc(**kw), lineage_doc(), stats_doc())


def test_the_pilot_pair_is_block_2_seed_33():
    pair = pair_of()
    assert pair == {"block": 2, "seed": 33, "problems": []}
    assert msw.filled_values(stats_doc(), pair) == VALUES


@pytest.mark.parametrize(
    "mutate",
    [
        {"sources__manifest_entry__source__block": 3},
        {"sources__manifest_entry__source__seed": 22},
        {"sources__recordings__d_winner__seed": 22},
        {"sources__recordings__d_winner__run_status": "FAILED"},
        {"sources__recordings__d_winner__candidate": {**CANDIDATE, "round": 2}},
        {"sources__recordings__d_winner__candidate": {**CANDIDATE, "id": "other"}},
    ],
)
def test_a_pilot_pair_of_another_block_seed_or_winner_is_a_problem(mutate):
    assert pair_of(**mutate)["problems"]


# --- the burn guard and what is burned -----------------------------------------------------------


def plan(stats=None, pair=None, values=None):
    stats = stats or stats_doc()
    pair = pair or pair_of()
    return msw.plan_text(values or msw.filled_values(stats, pair), stats, pair)


def test_the_plan_lists_every_burned_paragraph_in_order():
    assert plan()["burned_lines"] == EXPECTED_BURNED
    assert list(msw.APPROVED_LINES) == EXPECTED_BURNED


def test_each_card_lasts_the_longer_of_four_seconds_and_characters_over_twenty_u16():
    cards = plan()["cards"]
    for card in cards.values():
        text = "\n".join(card["paragraphs"])
        assert card["characters"] == len(text)
        assert card["seconds"] == max(4.0, len(text) / 20)
        assert card["frames"] == cc.verbatim_card_frames(text)
    assert cards["intro"]["seconds"] == pytest.approx(13.15)
    assert cards["counts"]["seconds"] == pytest.approx(4.85)
    assert cards["selected"]["seconds"] == pytest.approx(6.15)
    # no paragraph is split across cards and every word survives the wrapping
    for card in cards.values():
        assert " ".join(w for w in " ".join(card["lines"]).split()) == " ".join(
            " ".join(card["paragraphs"]).split()
        )


@pytest.mark.parametrize("key", sorted(VALUES))
def test_the_burn_guard_refuses_any_other_value(key):
    values = {**VALUES, key: "1" if VALUES[key] != "1" else "2"}
    problems = msw.burn_guard(values, stats_doc(), pair_of())
    assert any(p.startswith("(a)") and key in p for p in problems), problems


@pytest.mark.parametrize(
    ("kw", "fragment"),
    [
        ({"counts": {"n": 13}}, "n is 13"),
        ({"counts": {"h_pass": 11}}, "h_pass"),
        ({"winner_round": 2}, "winner_round"),
        ({"winner_kind": "initial"}, "winner_kind"),
        ({"status": "FAILED"}, "run_status"),
        ({"replay_json": {**RUN_ROW["replay_json"], "all_h_passed": False}}, "all_h_passed"),
        ({"replay_json": {**RUN_ROW["replay_json"], "all_v_passed": False}}, "all_v_passed"),
        ({"replay_json": {**RUN_ROW["replay_json"], "seeds": [11, 22, 34]}}, "replay_seeds"),
    ],
)
def test_the_plan_refuses_before_composing_when_the_database_says_otherwise(kw, fragment):
    stats = stats_doc(**kw)
    with pytest.raises(msw.WalkthroughRefused, match=r"\(c\).*" + fragment):
        msw.plan_text(msw.filled_values(stats, pair_of()), stats, pair_of())


def test_the_plan_refuses_a_block_or_seed_that_is_not_pipe_a_vs_ds():
    pair = pair_of(sources__manifest_entry__source__block=3)
    with pytest.raises(msw.WalkthroughRefused, match=r"\(b\).*block"):
        msw.plan_text(msw.filled_values(stats_doc(), pair), stats_doc(), pair)


def test_the_plan_refuses_a_changed_template(monkeypatch):
    original = msw.card_paragraphs

    def other(values):
        cards = original(values)
        cards["counts"] = [cards["counts"][0].replace("produced", "made")]
        return cards

    monkeypatch.setattr(msw, "card_paragraphs", other)
    with pytest.raises(cc.UnapprovedText, match="U21"):
        plan()


# --- the delivered clips ---------------------------------------------------------------------------


@pytest.fixture
def delivered(video_root, tmp_path, write_frames, monkeypatch):
    """Tiny delivered pipe_a_vs_d and pipe_d_lineage in VIDEO_ROOT/clips with provenance."""

    def colours(n):
        return (20 + 9 * n, 90, 120)

    a_frames = write_frames(tmp_path / "fa", A_FRAMES, size=(1280, 720), color=colours)
    clips = video_root / "clips"
    a = encode_frames(a_frames, clips / "pipe_a_vs_d.mp4")

    def lineage_colour(n):
        if n < CARD:
            return CARD_COLOUR
        if n < CARD + CHASE:
            return (30, 160 - 6 * (n - CARD), 60)
        return STILL_COLOURS[(n - CARD - CHASE) // STILL]

    b_frames = write_frames(tmp_path / "fb", LINEAGE_FRAMES, size=(1280, 720), color=lineage_colour)
    b = encode_frames(b_frames, clips / "pipe_d_lineage.mp4")
    shas = {"pipe_a_vs_d": cc.file_sha256(a), "pipe_d_lineage": cc.file_sha256(b)}
    docs = {"pipe_a_vs_d": a_vs_d_doc(), "pipe_d_lineage": lineage_doc()}
    frames = {"pipe_a_vs_d": A_FRAMES, "pipe_d_lineage": LINEAGE_FRAMES}
    for name, doc in docs.items():
        doc["output"] = {"frames": frames[name], "sha256": shas[name]}
        doc["tool"] = {"commit": "abc"}
        (clips / f"{name}.json").write_text(json.dumps(doc), encoding="utf-8")
    monkeypatch.setattr(msw, "SOURCE_SHA256", shas)
    raw = video_root / "raw" / "system_walkthrough"
    raw.mkdir(parents=True)
    (raw / ps.STATS_NAME).write_text(json.dumps(stats_doc()), encoding="utf-8")
    return {"clips": clips, "raw": raw, "shas": shas, "root": video_root, "docs": docs}


def rewrite(delivered, name, **change):
    path = delivered["clips"] / f"{name}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.update(change)
    path.write_text(json.dumps(doc), encoding="utf-8")


def test_a_delivered_clip_is_checked_against_its_pin_and_its_provenance(delivered):
    source = msw.load_source("pipe_a_vs_d", delivered["clips"])
    assert (source.frames, source.sha256) == (A_FRAMES, delivered["shas"]["pipe_a_vs_d"])


def test_a_clip_that_is_not_the_pinned_one_is_refused(delivered, monkeypatch):
    monkeypatch.setattr(msw, "SOURCE_SHA256", {**delivered["shas"], "pipe_a_vs_d": "0" * 64})
    with pytest.raises(msw.WalkthroughRefused, match="pinned"):
        msw.load_source("pipe_a_vs_d", delivered["clips"])


def test_a_provenance_that_does_not_describe_the_file_is_refused(delivered):
    rewrite(delivered, "pipe_a_vs_d", output={"frames": A_FRAMES, "sha256": "1" * 64})
    with pytest.raises(msw.WalkthroughRefused, match="provenance says"):
        msw.load_source("pipe_a_vs_d", delivered["clips"])
    rewrite(delivered, "pipe_d_lineage", output={"frames": LINEAGE_FRAMES + 1, "sha256": "x"})
    with pytest.raises(msw.WalkthroughRefused, match="frames"):
        msw.load_source("pipe_d_lineage", delivered["clips"])


def test_a_missing_clip_is_refused(delivered):
    (delivered["clips"] / "pipe_a_vs_d.mp4").unlink()
    with pytest.raises(msw.WalkthroughRefused, match="cannot use"):
        msw.load_source("pipe_a_vs_d", delivered["clips"])


def test_the_lineage_range_is_everything_after_its_own_card_read_from_its_provenance(delivered):
    source = msw.load_source("pipe_d_lineage", delivered["clips"])
    assert msw.lineage_range(source) == (CARD, CHASE + 3 * STILL)


@pytest.mark.parametrize(
    "mutate",
    [
        {"window_rule__parts__title_card_frames": CARD + 1},  # the three places disagree
        {"on_screen_text__card__frames": CARD - 1},
        {"window_rule__parts__side_by_side_frames": CHASE + 1},  # does not add up
        {"window_rule__parts__interior_still_frames_each": STILL + 1},
        {"segments": [{"part": "something else", "clip": {"frames": CARD}}]},
    ],
)
def test_a_lineage_provenance_that_does_not_add_up_is_refused(delivered, mutate):
    doc = lineage_doc()
    for path, value in mutate.items():
        node = doc
        *head, last = path.split("__")
        for key in head:
            node = node[key]
        node[last] = value
    rewrite(delivered, "pipe_d_lineage", **{k: doc[k] for k in ("window_rule", "on_screen_text", "segments")})
    source = msw.load_source("pipe_d_lineage", delivered["clips"])
    with pytest.raises(msw.WalkthroughRefused):
        msw.lineage_range(source)


# --- a real build -----------------------------------------------------------------------------------


def run_render(delivered, tmp_path, *, out_name="out", threads=2, argv=()):
    from video import preflight

    root = delivered["root"]
    clone = tmp_path / "clone"
    if not clone.exists():
        from test_make_adversarial import git

        clone.mkdir()
        git(clone, "init", "-q", "-b", "main")
        git(clone, "remote", "add", "origin", "git@example.invalid:new/repo.git")
        (clone / "f").write_text("x", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-q", "-m", "x")
    args = msw.parse_args(
        ["--raw-root", str(delivered["raw"]), "--clips-root", str(delivered["clips"]), *argv]
    )
    inputs = msw.load_all(args)
    assert preflight.VIDEO_ROOT == str(root)
    return msw.render(
        inputs.a_vs_d,
        inputs.lineage,
        inputs.stats,
        inputs.stats_info,
        inputs.pair,
        inputs.values,
        out_root=root / out_name,
        threads=threads,
        tool=cc.tool_info(clone, ["python", "-m", "video.make_system_walkthrough"], "x.py"),
        manifest_entry=msw.manifest_entry(msw.DEFAULT_MANIFEST),
    )


@pytest.fixture
def built(delivered, tmp_path):
    return delivered | {"result": run_render(delivered, tmp_path), "tmp": tmp_path}


def card_frames():
    return {k: c["frames"] for k, c in plan()["cards"].items()}


def test_the_clip_is_three_cards_and_two_delivered_clips_in_order(built, decode_frame):
    cards = card_frames()
    out = built["result"]["clip"]
    document = built["result"]["document"]
    expected = [cards["intro"], cards["counts"], A_FRAMES, cards["selected"], CHASE + 3 * STILL]
    assert document["output"]["frames"] == sum(expected) == document["clip_frames"]["total"]
    starts = cc.part_offsets(expected)
    assert list(document["clip_frames"]["starts"].values()) == starts
    # the lineage part starts with the side by side (not its card) and ends with the last pair
    first = decode_frame(out, starts[4]).getpixel((640, 360))
    assert max(abs(a - b) for a, b in zip(first, (30, 160, 60), strict=True)) < 12, first
    last = decode_frame(out, sum(expected) - 1).getpixel((640, 360))
    assert max(abs(a - b) for a, b in zip(last, STILL_COLOURS[2], strict=True)) < 12, last
    assert not any(
        max(abs(a - b) for a, b in zip(decode_frame(out, i).getpixel((640, 360)), CARD_COLOUR, strict=True)) < 12
        for i in (starts[4], starts[4] + 3)
    )
    # pipe_a_vs_d is whole: its first and last frame
    for n in (0, A_FRAMES - 1):
        got = decode_frame(out, starts[2] + n).getpixel((640, 360))
        assert max(abs(a - b) for a, b in zip(got, (20 + 9 * n, 90, 120), strict=True)) < 12, n


def test_the_alignment_check_is_in_the_provenance_and_catches_a_cut_a_frame_off(built, tmp_path):
    document = built["result"]["document"]
    checks = document["sources"]["cut"]["alignment_checked"]
    assert {c["part"] for c in checks} == {"pipe_a_vs_d", "pipe_d_lineage"}
    assert all(c["mean_abs_diff"] < msw.CUT_TOLERANCE for c in checks)
    lineage = next(c for c in checks if c["part"] == "pipe_d_lineage" and c["source_frame"] == CARD)
    assert lineage["mean_abs_diff"] < lineage["mean_abs_diff_to_the_frame_before"]
    starts = document["clip_frames"]["starts"]
    placed = [
        {
            "id": "pipe_d_lineage",
            "source": built["clips"] / "pipe_d_lineage.mp4",
            "source_start": CARD - 1,  # one frame early: the reason card
            "count": CHASE,
            "final_start": starts["pipe_d_lineage"],
        }
    ]
    with pytest.raises(RuntimeError, match="not its source frame|a frame off"):
        msw.check_alignment(built["result"]["clip"], placed, built["root"] / "scratch")


def test_the_provenance_names_the_database_result_the_sources_the_text_and_the_guard(built):
    document = built["result"]["document"]
    text = document["on_screen_text"]
    assert text["burned_lines"] == EXPECTED_BURNED
    assert text["burn_guard"]["passed"] is True and text["source_footer"] is None
    assert text["values"] == VALUES and text["approved_values"] == VALUES
    stats = document["sources"]["pilot_stats"]
    assert stats["run_id"] == ps.RUN_ID and stats["read_only_proof"]["transaction_read_only"] == "on"
    assert [q["sql"] for q in stats["queries"]][0].startswith("SELECT count(*)")
    assert stats["values"]["winner_round"] == 1 and stats["sha256"]
    for name in ("pipe_a_vs_d", "pipe_d_lineage"):
        source = document["sources"][name]
        assert source["mp4"]["sha256"] == built["shas"][name] == source["mp4"]["pinned_sha256"]
        assert source["provenance_json"]["sha256"]
    used = document["sources"]["pipe_d_lineage"]["used"]
    assert used["frames"] == [CARD, LINEAGE_FRAMES - 1] and used["skipped_frames"] == [0, CARD - 1]
    assert document["sources"]["pipe_a_vs_d"]["used"]["frames"] == [0, A_FRAMES - 1]
    assert document["decision"]["id"] == "U21"
    assert document["sources"]["pilot_pair"] == {"block": 2, "seed": 33}
    assert "re-encode" in document["sources"]["cut"]["how"]
    assert document["output"]["target_duration_s"]["within"] is False  # tiny parts: see the real run


def test_stills_and_a_contact_sheet_are_written(built):
    document = built["result"]["document"]
    assert Path(document["output"]["contact_sheet"]).is_file()
    assert len(document["output"]["stills"]) == 12
    assert all(Path(p).is_file() for p in document["output"]["stills"])


def test_the_same_inputs_render_the_same_file(built):
    again = run_render(built, built["tmp"], out_name="out-again")
    assert again["document"]["output"]["sha256"] == built["result"]["document"]["output"]["sha256"]


# --- command line ---------------------------------------------------------------------------------


def run_main(delivered, *args):
    return msw.main(
        ["--raw-root", str(delivered["raw"]), "--clips-root", str(delivered["clips"]), *args]
    )


def test_plan_only_checks_everything_prints_the_burned_lines_and_writes_nothing(
    delivered, capsys
):
    before = sorted(delivered["root"].rglob("*"))
    assert run_main(delivered, "--plan-only") == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["burned_lines"] == EXPECTED_BURNED and printed["values"] == VALUES
    assert printed["pipe_d_lineage_cut"] == {"start": CARD, "count": CHASE + 3 * STILL}
    assert sorted(delivered["root"].rglob("*")) == before


def test_a_missing_or_failing_stored_result_stops_the_run(delivered):
    stored = delivered["raw"] / ps.STATS_NAME
    bad = stats_doc(counts={"n": 13, "refine": 10})
    stored.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(msw.WalkthroughRefused, match=r"\(a\)|\(c\)"):
        run_main(delivered, "--plan-only")
    stored.unlink()
    with pytest.raises(msw.WalkthroughRefused, match="--query|pilot_stats|cannot read"):
        run_main(delivered, "--plan-only")


def test_a_stored_result_of_a_connection_that_was_not_read_only_stops_the_run(delivered):
    bad = copy.deepcopy(stats_doc())
    bad["read_only_proof"]["transaction_read_only"] = "off"
    (delivered["raw"] / ps.STATS_NAME).write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(msw.WalkthroughRefused, match="read_only"):
        run_main(delivered, "--plan-only")


def test_the_delivered_clips_of_another_pilot_pair_stop_the_run(delivered):
    doc = a_vs_d_doc(sources__manifest_entry__source__block=3)
    rewrite(delivered, "pipe_a_vs_d", sources=doc["sources"])
    with pytest.raises(msw.WalkthroughRefused, match=r"\(b\).*block"):
        run_main(delivered, "--plan-only")
