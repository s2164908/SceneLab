import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

from analysis.human import NO, YES, item_titles
from study import build_items as bi
from study.composite import CAMERAS, TIMES
from study.sample import Bundle, form_versions, sample_bundles

# ---------- COPY extract ----------

COPY_TEXT = """--
-- PostgreSQL database dump
--
SET statement_timeout = 0;

COPY public.visual_gate_reports (manifest_sha256, run_id, candidate_id, job_id, seed, status, complete, rubric_sha256, calibration_sha256, report_json, created_at) FROM stdin;
m1\trun-1\tc1\tjob-1\t11\tpass\tt\tr\tk\t{"a": "x\\ty"}\t2026-10-15 10:00:00+00
m2\trun-2\tc2\tjob-2\t22\tabstain\tf\tr\tk\t{}\t2026-10-15 10:00:00+00
\\.

--
-- PostgreSQL database dump complete
--
"""


def test_read_copy_table_keeps_rows_of_the_copy_block():
    rows = bi.read_copy_table(COPY_TEXT)
    assert [r["run_id"] for r in rows] == ["run-1", "run-2"]
    assert rows[0]["job_id"] == "job-1"
    assert rows[0]["seed"] == "11"
    assert rows[1]["status"] == "abstain"
    assert rows[0]["report_json"] == '{"a": "x\\ty"}'  # escaped tab stays inside the field


def test_read_copy_table_rejects_text_without_copy_block():
    with pytest.raises(ValueError, match="COPY"):
        bi.read_copy_table("SET x = 1;\n")


def test_read_copy_table_rejects_unterminated_block():
    with pytest.raises(ValueError, match="terminat"):
        bi.read_copy_table(COPY_TEXT.split("\\.")[0])


# ---------- bundles ----------


def _make_raw(root: Path, vgr: list[tuple[str, str, int, str]], *, skip: set = frozenset()):
    for run_id, job_id, _, _ in vgr:
        frames = root / "workspaces" / run_id / f"{job_id}-a1" / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        for c in CAMERAS:
            for t in TIMES:
                if (run_id, c, t) not in skip:
                    (frames / f"{c}_t{t}.png").write_bytes(b"png")


def _runs(*rows: tuple[str, str, int, str]) -> list[dict[str, str]]:
    return [
        {"run_id": r, "condition": c, "seed": str(s), "case_id": case, "status": "ACCEPTED"}
        for r, c, s, case in rows
    ]


def _vgr(rows: list[tuple[str, str, int, str]]) -> list[dict[str, str]]:
    return [
        {"run_id": r, "job_id": j, "seed": str(s), "status": st, "manifest_sha256": "m"}
        for r, j, s, st in rows
    ]


def test_load_bundles_maps_fields_and_uses_the_judged_job_directory(tmp_path):
    vgr = [("run-1", "job-a", 22, "fail"), ("other", "job-x", 11, "pass")]
    _make_raw(tmp_path, vgr)
    # a reference job directory V did not judge must be ignored
    (tmp_path / "workspaces" / "run-1" / "job-ref-a1" / "frames").mkdir(parents=True)
    bundles = bi.load_bundles(_vgr(vgr), _runs(("run-1", "B", 7, "heldout-03")), tmp_path)
    assert len(bundles) == 1
    b = bundles[0]
    assert (b.run_id, b.condition, b.case_id, b.seed, b.replay, b.verdict) == (
        "run-1",
        "B",
        "heldout-03",
        7,
        22,
        "fail",
    )
    assert set(b.frames) == {(c, t) for c in CAMERAS for t in TIMES}
    assert b.frames[("exterior_fixed", 20)] == (
        tmp_path / "workspaces/run-1/job-a-a1/frames/exterior_fixed_t20.png"
    )


def test_load_bundles_fails_on_a_missing_frame(tmp_path):
    vgr = [("run-1", "job-a", 11, "pass")]
    _make_raw(tmp_path, vgr, skip={("run-1", "chase", 10)})
    with pytest.raises(FileNotFoundError, match="chase_t10"):
        bi.load_bundles(_vgr(vgr), _runs(("run-1", "A", 1, "heldout-01")), tmp_path)


def test_load_bundles_rejects_an_unknown_status(tmp_path):
    vgr = [("run-1", "job-a", 11, "maybe")]
    _make_raw(tmp_path, vgr)
    with pytest.raises(ValueError, match="maybe"):
        bi.load_bundles(_vgr(vgr), _runs(("run-1", "A", 1, "heldout-01")), tmp_path)


def _bundle(run_id: str, condition: str, verdict: str, replay: int = 11) -> Bundle:
    frames = {(c, t): Path(f"/f/{run_id}/{replay}/{c}_t{t}.png") for c in CAMERAS for t in TIMES}
    return Bundle(run_id, condition, "heldout-01", 1, replay, verdict, frames)


def _with_counts(condition: str, counts: dict[str, int]) -> list[Bundle]:
    out = []
    for verdict, n in counts.items():
        out += [_bundle(f"{condition}-{verdict}-{k}", condition, verdict) for k in range(n)]
    return out


def test_verdict_counts_by_condition():
    bundles = _with_counts("A", {"pass": 2, "fail": 1}) + _with_counts("B", {"abstain": 3})
    assert bi.verdict_counts(bundles) == {
        "A": {"abstain": 0, "fail": 1, "pass": 2},
        "B": {"abstain": 3, "fail": 0, "pass": 0},
    }


def test_assert_counts_accepts_the_reported_counts():
    bundles = _with_counts("A", {"abstain": 59, "fail": 4, "pass": 26})
    bi.assert_counts(bundles)  # default expectation is condition A of the report


def test_assert_counts_fails_loudly_on_any_mismatch():
    bundles = _with_counts("A", {"abstain": 58, "fail": 4, "pass": 26})
    with pytest.raises(AssertionError, match="abstain"):
        bi.assert_counts(bundles)
    with pytest.raises(AssertionError, match="A"):
        bi.assert_counts(_with_counts("B", {"pass": 1}))


# ---------- opaque item ids ----------


def _sample() -> list[Bundle]:
    pool = []
    for cond in "ABC":
        for verdict in ("pass", "fail", "abstain"):
            pool += [_bundle(f"{cond}-{verdict}-{k}", cond, verdict) for k in range(6)]
    return sample_bundles(pool)


def test_assign_item_ids_is_a_seeded_shuffle_of_the_sample():
    sampled = _sample()
    key = bi.assign_item_ids(sampled)
    assert list(key) == [f"S{k:02d}" for k in range(1, 31)]
    assert sorted(key.values(), key=lambda b: b.run_id) == sorted(sampled, key=lambda b: b.run_id)
    assert bi.assign_item_ids(sampled) == key
    # position must not encode the stratum: the shuffled order is not the sampled order
    assert list(key.values()) != sampled
    first_ten = Counter(b.verdict for b in list(key.values())[:10])
    assert first_ten != Counter({"fail": 10})
    import random

    expected = list(sampled)
    random.Random("20261113:items").shuffle(expected)
    assert list(key.values()) == expected


# ---------- text ----------

GUIDE_MD = """<!--
Source: somewhere/calibration.py, sha e4170b79.
-->

# Rating guide

You will rate 30 scenes. Each scene is
shown as one image.

* Each row is one camera. From top to bottom: **chase**, **interior_fixed**,
  **exterior_fixed**.
* Each column is one moment.

## Question 1 - Prompt adherence (1-5)

Does the picture show the scene?

* **5** - Everything matches.
* **1** - Not the requested scene.

## Question 2 - Robot visibility in the expected views (1-5)

In the six frames, can you see the robot?

* **5** - Clearly.

## Question 3 - Enough to judge?

Answer **Yes** if you can decide.

## Question 4 - Accept overall?

Answer **Yes** if you would accept it.

## Working method

Work alone.
"""


def test_strip_provenance_removes_the_leading_comment_only():
    text = bi.strip_provenance(GUIDE_MD)
    assert text.startswith("# Rating guide")
    assert "<!--" not in text and "calibration.py" not in text and "e4170b79" not in text
    with pytest.raises(ValueError, match="comment"):
        bi.strip_provenance("# no comment here\n")


def test_markdown_to_plain():
    plain = bi.markdown_to_plain(bi.strip_provenance(GUIDE_MD))
    assert "**" not in plain and "#" not in plain
    assert plain.startswith(
        "Rating guide\n\nYou will rate 30 scenes. Each scene is shown as one image."
    )
    assert (
        "• Each row is one camera. From top to bottom: chase, interior_fixed, exterior_fixed.\n"
        "• Each column is one moment."
    ) in plain
    assert "\n\nQuestion 1 - Prompt adherence (1-5)\n\nDoes the picture show the scene?" in plain
    assert "• 5 - Everything matches.\n• 1 - Not the requested scene." in plain
    assert not plain.endswith("\n")
    assert "\n\n\n" not in plain


def test_question_help_comes_from_the_guide_sections():
    help_ = bi.question_help(bi.strip_provenance(GUIDE_MD))
    assert set(help_) == {"adherence", "visibility", "enough", "accept"}
    assert help_["adherence"] == (
        "Does the picture show the scene?\n\n"
        "• 5 - Everything matches.\n• 1 - Not the requested scene."
    )
    assert help_["enough"] == "Answer Yes if you can decide."
    assert "Work alone" not in help_["accept"]


def test_calibration_prompt_is_the_first_quote_block():
    guide = (
        "# Guide\n\nIntro:\n\n> Build a scene with a pipe\n> and a robot.\n\n"
        "More text.\n> later quote\n"
    )
    assert bi.calibration_prompt(guide) == "Build a scene with a pipe and a robot."
    with pytest.raises(ValueError):
        bi.calibration_prompt("no quote\n")


def test_load_prompts():
    jsonl = (
        json.dumps({"case_id": "heldout-01", "prompt": "Build A."})
        + "\n"
        + json.dumps({"case_id": "heldout-02", "prompt": "Build B."})
        + "\n"
    )
    assert bi.load_prompts(jsonl) == {"heldout-01": "Build A.", "heldout-02": "Build B."}
    with pytest.raises(ValueError, match="duplicate"):
        bi.load_prompts(jsonl + json.dumps({"case_id": "heldout-01", "prompt": "x"}) + "\n")


# ---------- items.csv ----------


def test_items_csv_has_no_key_columns():
    key = {"S02": _bundle("r2", "C", "fail"), "S01": _bundle("r1", "A", "pass")}
    text = bi.items_csv(key, {"heldout-01": 'Build "it", now.'}, {"S01": "aa", "S02": "bb"})
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["item_id", "image", "prompt", "image_sha256"]
    assert rows[1] == ["S01", "S01.jpg", 'Build "it", now.', "aa"]
    assert rows[2][0] == "S02"
    assert "r1" not in text and "pass" not in text and "fail" not in text


# ---------- form script ----------


def _form_data():
    ids = [f"S{k:02d}" for k in range(1, 31)]
    return bi.form_data(
        versions=form_versions(ids),
        requests={i: f"Request for {i}." for i in ids},
        instructions="Rating guide\n\nRate.",
        question_help={"adherence": "h1", "visibility": "h2", "enough": "h3", "accept": "h4"},
        example_request="Calibration request.",
    )


def test_form_data_titles_come_from_analysis_human():
    data = _form_data()
    assert data["yes"] == YES and data["no"] == NO
    assert len(data["titles"]) == 30
    for k, titles in enumerate(data["titles"], start=1):
        assert titles == item_titles(k)
    assert data["practice"]["titles"] == {
        name: title.replace("Scene 01 - ", "Practice - ") for name, title in item_titles(1).items()
    }
    assert data["sections"] == [f"Scene {k:02d}" for k in range(1, 31)]
    assert data["form_titles"] == [f"Scene rating study (form {v})" for v in (1, 2, 3)]
    images = {i["image"] for i in data["items"].values()}
    assert images == {f"S{k:02d}.jpg" for k in range(1, 31)}
    assert [e["image"] for e in data["examples"]] == ["example-1.jpg", "example-2.jpg"]
    assert data["practice"]["image"] == "practice.jpg"
    assert data["background"] == {
        "title": "Do you have experience with Unity or computer graphics?",
        "choices": [YES, NO],
    }


def test_render_form_script_embeds_data_and_folder_constant():
    data = _form_data()
    template = "const FOLDER_ID = 'X';\n/*@DATA@*/\nfunction buildForms() {}\n"
    script = bi.render_form_script(template, data)
    assert script.startswith("const FOLDER_ID = 'X';\nconst DATA = ")
    blob = re.search(r"^const DATA = (.*);$", script, re.M).group(1)
    assert json.loads(blob) == data
    with pytest.raises(ValueError, match="placeholder"):
        bi.render_form_script("no placeholder", data)


def test_real_template_renders_and_keeps_settings():
    script = bi.render_form_script(bi.TEMPLATE.read_text(), _form_data())
    assert "/*@DATA@*/" not in script
    for needle in (
        "const FOLDER_ID = ",
        "setCollectEmail(false)",
        "EmailCollectionType.DO_NOT_COLLECT",
        "setRequireLogin(false)",
        "setLimitOneResponsePerUser(false)",
        "setProgressBar(true)",
        "setShuffleQuestions(false)",
        "FormApp.DestinationType.SPREADSHEET",
        "getPublishedUrl()",
        "function buildForm1()",
        "function buildForm2()",
        "function buildForm3()",
    ):
        assert needle in script, needle
    assert script.count("const FOLDER_ID = ") == 1
    # publishing must not be silently skipped, and the title is set once by FormApp.create
    assert "trySetting_(function () { form.setPublished" not in script
    assert "publishOrWarn_(form, title)" in script
    assert "form.setTitle(" not in script
    assert "could not be checked by the script" in script


ABOUT_VERBATIM = (
    "About this study: This rating task is part of a research project on automatically generated"
    " simulation scenes. Taking part is voluntary, and you can stop at any time. We do not collect"
    " your name or email address. Your ratings will be analysed together with the other raters’"
    " and may be reported in aggregate in a research paper."
)


def test_about_note_is_verbatim_and_first_on_the_first_page():
    data = _form_data()
    assert data["about"] == ABOUT_VERBATIM
    script = bi.render_form_script(bi.TEMPLATE.read_text(), data)
    assert ABOUT_VERBATIM in script  # curly apostrophe kept (ensure_ascii=False)
    assert "form.setDescription(DATA.about + '\\n\\n' + DATA.instructions);" in script
    assert script.count("setDescription(DATA.instructions)") == 0


def test_form_asks_nothing_identifying():
    script = bi.render_form_script(bi.TEMPLATE.read_text(), _form_data())
    # only the background question, the practice questions and the scored questions are asked
    assert script.count("addTextItem") == 0 and script.count("addParagraphTextItem") == 0
    # the only multiple-choice items are the background question and Q3/Q4 (Yes/No)
    assert script.count("addMultipleChoiceItem()") == 3
    text = json.dumps(_form_data()).lower()
    assert "consent" not in text and "ethic" not in text and "rater id" not in text


def test_real_guide_asks_for_a_computer_and_has_zoom_hint():
    plain = bi.markdown_to_plain(bi.strip_provenance(bi.GUIDE.read_text()))
    assert "Please use a laptop or desktop computer, not a phone." in plain
    assert "You can zoom in to see details" in plain
    assert "pinch" not in plain and "on a phone" not in plain


def test_real_guide_help_text_is_self_contained():
    help_ = bi.question_help(bi.strip_provenance(bi.GUIDE.read_text()))
    assert "above" not in help_["visibility"]
    assert (
        "chase at t = 0, 10 and 20 s, interior_fixed at t = 10 and 20 s,"
        " and exterior_fixed at t = 20 s" in help_["visibility"]
    )
    # rubric question and anchors stay verbatim
    assert help_["visibility"].startswith(
        "In the six frames marked 'robot expected', can you see the robot?"
    )
    assert "• 4 - Identifiable in all six, but hard to make out in one." in help_["visibility"]


def test_versions_must_each_hold_every_item_once():
    ids = [f"S{k:02d}" for k in range(1, 31)]
    bad = form_versions(ids)
    bad[1] = bad[1][:-1] + [bad[1][0]]
    with pytest.raises(ValueError, match="version 2"):
        bi.form_data(
            versions=bad,
            requests={i: "r" for i in ids},
            instructions="i",
            question_help={"adherence": "", "visibility": "", "enough": "", "accept": ""},
            example_request="e",
        )


# ---------- safety checks ----------


def test_key_path_must_be_outside_the_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "study").mkdir(parents=True)
    with pytest.raises(ValueError, match="repo"):
        bi.check_key_path(repo / "study" / "out" / "key.json", repo=repo, images=tmp_path / "img")
    with pytest.raises(ValueError, match="image"):
        bi.check_key_path(tmp_path / "img" / "key.json", repo=repo, images=tmp_path / "img")
    bi.check_key_path(tmp_path / "human" / "key.json", repo=repo, images=tmp_path / "img")


def _png(path: Path, colour: tuple[int, int, int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), colour).save(path)
    return path


def test_assert_disjoint_frames(tmp_path):
    a = _png(tmp_path / "a.png", (1, 2, 3))
    b = _png(tmp_path / "b.png", (4, 5, 6))
    same_as_a = _png(tmp_path / "c.png", (1, 2, 3))
    bi.assert_disjoint_frames([a], [b])
    with pytest.raises(AssertionError, match="c.png"):
        bi.assert_disjoint_frames([a], [b, same_as_a])


# ---------- optional dedupe ----------


def test_dedupe_accept_rejects_near_reference_and_near_taken():
    grey = {"ref": 100, "near_ref": 101, "far": 150, "near_far": 151, "other": 50}
    thumbs = {k: Image.new("L", (480, 270), v) for k, v in grey.items()}
    b = {k: _bundle(k, "A", "pass") for k in grey}
    b["near_far"] = _bundle("near_far", "A", "fail")
    skipped: dict = {}
    accept = bi.dedupe_accept(
        thumbs["ref"], lambda bundle: thumbs[bundle.run_id], threshold=2.0, skipped=skipped
    )
    assert not accept(b["near_ref"], ())
    assert accept(b["far"], ())
    assert not accept(b["near_far"], (b["far"],))
    assert accept(b["other"], (b["far"],))
    assert skipped == {
        ("near_ref", 11): ("pass", "reference"),
        ("near_far", 11): ("fail", "within_sample"),
    }


def test_dedupe_summary_counts_per_stratum():
    skipped = {
        ("r1", 11): ("pass", "reference"),
        ("r2", 22): ("pass", "within_sample"),
        ("r3", 11): ("fail", "within_sample"),
    }
    sampled = [_bundle(f"s{k}", "A", v) for k, v in enumerate(["pass", "pass", "fail", "abstain"])]
    zero = {"skipped_when_reached_vs_reference": 0, "skipped_when_reached_within_sample": 0}
    assert bi.dedupe_summary(skipped, sampled) == {
        "abstain": {**zero, "sampled": 1},
        "fail": {**zero, "skipped_when_reached_within_sample": 1, "sampled": 1},
        "pass": {
            "skipped_when_reached_vs_reference": 1,
            "skipped_when_reached_within_sample": 1,
            "sampled": 2,
        },
    }


def test_reference_census_counts_every_pool_bundle_near_the_reference():
    pool = [
        _bundle("a", "A", "pass"),
        _bundle("b", "B", "abstain"),
        _bundle("c", "A", "fail"),
        _bundle("d", "C", "pass", replay=11),
        _bundle("d", "C", "pass", replay=22),  # second bundle of run "d"
    ]
    grey = {("a", 11): 101, ("b", 11): 99, ("c", 11): 150, ("d", 11): 100, ("d", 22): 100}
    census = bi.reference_census(
        pool,
        Image.new("L", (480, 270), 100),
        lambda b: Image.new("L", (480, 270), grey[(b.run_id, b.replay)]),
        threshold=2.0,
    )
    assert census == {
        "per_stratum": {"abstain": 1, "fail": 0, "pass": 3},
        "total": 4,
        "distinct_runs": 3,
        "pool_size": 5,
    }


def test_dedupe_meta_states_order_and_both_kinds_of_count():
    skipped = {("r1", 11): ("pass", "reference")}
    sampled = [_bundle("s1", "A", "pass")]
    census = {"per_stratum": {"abstain": 0, "fail": 0, "pass": 2}, "total": 2,
              "distinct_runs": 2, "pool_size": 9}
    meta = bi.dedupe_meta(used=True, skipped=skipped, sampled=sampled, census=census)
    assert meta["used"] is True
    assert meta["reference_near_in_pool"] == census
    assert meta["per_stratum"]["pass"]["skipped_when_reached_vs_reference"] == 1
    assert meta["skipped_when_reached_total"] == 1
    assert "skipped_total" not in meta
    rule = meta["rule"]
    assert "whole pool" in rule and "skipped when reached" in rule
    assert "reference_near_in_pool" in rule
    off = bi.dedupe_meta(used=False, skipped={}, sampled=sampled, census=None)
    assert off["used"] is False and off["per_stratum"] is None
    assert off["reference_near_in_pool"] is None


def _frames(tmp_path: Path, grey: int) -> dict:
    return {
        (c, t): _png(tmp_path / f"{c}_t{t}.png", (grey, grey, grey)) for c in CAMERAS for t in TIMES
    }


def test_thumb_cache_never_reuses_a_thumbnail_of_changed_frames(tmp_path):
    cache = tmp_path / "cache"
    bundle = Bundle("r", "A", "heldout-01", 1, 11, "pass", _frames(tmp_path / "f", 40))
    first = bi.ThumbCache(cache)(bundle)
    assert len(list(cache.glob("*.png"))) == 1
    _frames(tmp_path / "f", 200)  # same paths, new content
    second = bi.ThumbCache(cache)(bundle)
    assert bi.mean_abs_diff(first, second) > 100
    assert len(list(cache.glob("*.png"))) == 2


def test_thumb_cache_name_depends_on_the_parameter_tag(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    bundle = Bundle("r", "A", "heldout-01", 1, 11, "pass", _frames(tmp_path / "f", 40))
    bi.ThumbCache(cache)(bundle)
    monkeypatch.setattr(bi, "THUMB_CACHE_TAG", bi.THUMB_CACHE_TAG + "-changed")
    bi.ThumbCache(cache)(bundle)
    assert len(list(cache.glob("*.png"))) == 2


def test_assert_examples_apart():
    sample = {"S01": Image.new("L", (480, 270), 100), "S02": Image.new("L", (480, 270), 200)}
    bi.assert_examples_apart({"example-1.jpg": Image.new("L", (480, 270), 150)}, sample)
    with pytest.raises(AssertionError, match=r"example-2\.jpg.*S02"):
        bi.assert_examples_apart(
            {
                "example-1.jpg": Image.new("L", (480, 270), 150),
                "example-2.jpg": Image.new("L", (480, 270), 201),
            },
            sample,
        )


def test_dedupe_is_on_by_default():
    import argparse

    seen = {}

    def fake_build(args: argparse.Namespace) -> None:
        seen["dedupe"] = args.dedupe

    real = bi.build
    bi.build = fake_build
    try:
        bi.main(["--vgr-sql", "x.sql"])
        assert seen["dedupe"] is True
        bi.main(["--vgr-sql", "x.sql", "--no-dedupe"])
        assert seen["dedupe"] is False
    finally:
        bi.build = real
