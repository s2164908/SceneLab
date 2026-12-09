"""WP10 expert form generator.  Synthetic materials only: fake Drive ids, fake clip links."""

import base64
import copy
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from study.wp10.form import build_wp10_form as bf
from study.wp10.form import check_frames as cf
from tests import wp10_synth as syn

REPO = Path(__file__).resolve().parents[1]
HARNESS = REPO / "tests" / "fixtures" / "wp10_form_harness.js"
NODE = shutil.which("node")

COLD = Path("/mnt/cold/scenelab-isarc27")
EXPECTED = COLD / "lane-a" / "wp10" / "expected_columns.json"
EXPECTED_SHA = "488f7b68a1b0d92b467cc4b2e6ffeb0542ac48dc16d263da89cfcee2cdbcd062"
REGISTRATION = COLD / "v4" / "registration" / "WP10-expert-v1.md"
REGISTRATION_SHA = "44f93e1184334aa3a2668ac0a6db4b4ab0988be159a10581e72de25a7f6ee15e"
ITEMS = COLD / "v4" / "wp10" / "WP10-items-draft-D-v5.md"
ITEMS_SHA = "c346555367762b133510a5c0a0c0a52b0509671d3cf4fcb6a98cfdd66a8d8f2c"
INVITATION = COLD / "v4" / "wp10" / "WP10-invitation-and-notice-D-v6.md"
INVITATION_SHA = "b18c7dc16be0b9e32701b884b30649c6388f4ef5deb653bf2959aff7d2cf8d05"

TEXT_HELP = "Optional. Please do not include names or other identifying details."
CIRCLES = (
    "White circles mark the moving machines and people in the top views and clips; "
    "they are drawn on afterwards and are not part of the scene."
)  # PM R294, WP10-expert-DEVIATIONS D4
DISPLAY = (
    "The people and the humanoid robot are shown with display models: where they are and which "
    "way they face follow the recorded run, but the people's walking arm and leg movements are "
    "added for display only and are not part of what was computed."
)  # PM R298 (only if the A02 display models are approved), WP10-expert-DEVIATIONS D4
FORM_DIR = REPO / "study" / "wp10" / "form"
QUESTIONS_SHA = {  # the question files are frozen once written
    "questions_v1.json": "505f49c6d9b774650dc3e90cac5eb1718713f07993d088b9b355ec53a91197ad",
    "questions_v2.json": "13707da46fcdc99bd33530dbc85b309b6ca73d24b1ccca75158735593d2f8291",
    "questions_v3.json": "f62e0c42f96cbc1ac6a35b4fb9c16a0379886d304b76572fa03a45486776ee22",  # the sent form (A39, C11)
}
# Section 1 of the registration, in form order (M = 10): 14 pages, 61 questions.
SCENE_IDS = ("Q1", "Q2", "Q3", "ADJ-3", "C")
FORM_ORDER = (
    ["B2", "B3", "B5", "B7"]
    + [f"{q}@{k}" if q != "C" else f"C{k}" for k in range(1, 11) for q in SCENE_IDS]
    + ["T1", "T3", "T4", "T9", "T10", "F1", "F2"]
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def drive_id(name: str) -> str:
    return "ID" + hashlib.sha256(name.encode()).hexdigest()[:31]


def clip_link(name: str) -> str:
    return f"https://drive.google.com/file/d/{drive_id(name)}/view?usp=sharing"


class Materials:
    """A fake key_pages.json, links file and task.txt for M scene pages in `directory`."""

    def __init__(self, directory: Path, scenes: int = 10):
        self.dir = directory
        self.scenes = scenes
        spec, _ = bf.load_spec(bf.QUESTIONS)
        self.names = {n: bf.file_names(spec, n) for n in range(1, scenes + 1)}
        self.key_pages = directory / "key_pages.json"
        self.links = directory / "form_links.json"
        self.tasks = directory / "task.txt"
        self.write()

    def write(self):
        pages = [
            {
                "page_no": n,
                "form_page": n + 2,
                "run_id": f"secret-run-{n}",  # must never reach the Apps Script
                "anchor_rule": "closest",
                "t_star_s": 12.5,
                "files": {name: "a" * 64 for name in names},
            }
            for n, names in self.names.items()
        ]
        self.key_pages.write_text(json.dumps({"seed": "20261120", "pages": pages}))
        flat = [name for names in self.names.values() for name in names]
        self.links.write_text(
            json.dumps(
                {
                    "schema": bf.LINKS_SCHEMA,
                    "images": {n: drive_id(n) for n in flat if n.endswith(".png")},
                    "clips": {n: clip_link(n) for n in flat if n.endswith(".mp4")},
                }
            )
        )
        self.tasks.write_text(
            "".join(f"Move the pallet {n} to the marked bay.\n" for n in self.names)
        )

    def edit_links(self, fn):
        doc = json.loads(self.links.read_text())
        fn(doc)
        self.links.write_text(json.dumps(doc))

    def edit_key_pages(self, fn):
        doc = json.loads(self.key_pages.read_text())
        fn(doc)
        self.key_pages.write_text(json.dumps(doc))

    def build(self):
        return bf.build(key_pages=self.key_pages, links=self.links, tasks=self.tasks)

    def drive_files(self) -> dict:
        doc = json.loads(self.links.read_text())
        return {i: {"name": n, "mime": "image/png"} for n, i in doc["images"].items()}


@pytest.fixture
def mats(tmp_path):
    return Materials(tmp_path)


def placeholder(scenes: int = 10):
    return bf.build(placeholder_scenes=scenes)


def data_of(script: str) -> dict:
    """The DATA object embedded in a generated script."""
    start = script.index("const DATA = ") + len("const DATA = ")
    end = script.index("\n};\n", start) + 2
    return json.loads(script[start:end])


# ---------- the snapshot against Lane A's expected columns ----------


@pytest.mark.skipif(not EXPECTED.is_file(), reason="Lane A's expected_columns.json is absent")
@pytest.mark.parametrize("mode", ["placeholder", "real"])
def test_snapshot_equals_expected_columns(mode, mats):
    assert sha(EXPECTED) == EXPECTED_SHA
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    _, snap_text, _ = placeholder() if mode == "placeholder" else mats.build()
    snap = json.loads(snap_text)
    assert snap["n_scene_pages"] == expected["header"]["n_scene_pages"]
    assert snap["n_columns"] == expected["header"]["n_columns"]
    assert len(snap["columns"]) == len(expected["columns"])
    for got, want in zip(snap["columns"], expected["columns"], strict=True):
        assert got == want
        assert got["header"].encode("utf-8") == want["header"].encode("utf-8")
        for a, b in zip(got["options"] or [], want["options"] or [], strict=True):
            assert a.encode("utf-8") == b.encode("utf-8")
    assert snap["columns"] == expected["columns"]


def test_snapshot_does_not_depend_on_the_materials(mats):
    assert placeholder()[1] == mats.build()[1]


SNAPSHOT_SHA256 = "289d4706c35ba9417ece25e4a27c4889c063f0ff4608d3224f9e95cc2579bb2a"  # form_snapshot_v3.json


def test_the_committed_placeholder_snapshot_is_the_build():
    """A42: tests/wp10_synth.py reads the snapshot from its fixture ``syn.SNAPSHOT_FIXTURE`` (so it ships without the
    builder); that file must stay byte-identical to the placeholder build of 10 scene pages, whose sha256 the form
    snapshot has (289d4706..., the prefix S2 of the supplement types; A48: no longer an input of the WP10 import, D8)."""
    built = placeholder(10)[1].encode("utf-8")
    assert syn.SNAPSHOT_FIXTURE.read_bytes() == built  # the very file snapshot_text() reads
    assert syn.snapshot_text() == placeholder(10)[1]
    assert hashlib.sha256(built).hexdigest() == SNAPSHOT_SHA256


# ---------- every section 1 item, once, in order ----------


def test_every_item_once_in_order_with_the_counts_of_section_1():
    script, snap_text, summary = placeholder()
    snap = json.loads(snap_text)
    assert [c["id"] for c in snap["columns"]] == ["Timestamp"] + FORM_ORDER
    assert len(set(FORM_ORDER)) == len(FORM_ORDER) == 61
    assert (summary["pages"], summary["questions"], summary["required"], summary["optional"]) == (
        14,
        61,
        50,
        11,
    )
    questions = [i for i in data_of(script)["items"] if i["op"] in ("choice", "paragraph")]
    assert [q["id"] for q in questions] == FORM_ORDER
    assert [q["id"] for q in questions if q["op"] == "paragraph"] == [
        *[f"C{k}" for k in range(1, 11)],
        "F2",
    ]
    for q in questions:
        if q["op"] == "choice":
            assert q["required"] is True and q["help"] != TEXT_HELP
        else:
            assert q["required"] is False
            assert q["help"].startswith(TEXT_HELP)  # on every text box
    f2 = questions[-1]
    assert f2["help"] == TEXT_HELP + " Please do not name your employer, project or jurisdiction."


def test_page_layout():
    items = data_of(placeholder()[0])["items"]
    ops = [i["op"] for i in items]
    assert ops.count("page_break") == 13  # 14 pages: the first page has no break
    titles = [i["title"] for i in items if i["op"] == "page_break"]
    assert titles == [
        "How to answer",
        *[f"Scene {k} of 10" for k in range(1, 11)],
        "Rules on site",
        "Last questions",
    ]
    assert items[0] == {"op": "section_header", "title": "About you", "help": None}
    scene = items[6:6 + 1 + 3 + 1 + 5]
    assert [i["op"] for i in scene] == [
        "page_break", "image", "image", "image", "clip_link",
        "choice", "choice", "choice", "choice", "paragraph",
    ]  # fmt: skip
    assert scene[0]["help"].startswith("Task: ")
    assert [i["caption"] for i in scene[1:4]] == [
        "Image A: overview at the start of the task",
        "Image B: overview at a key moment (also in the clip)",
        "Image C: following view at the same moment as image B",
    ]
    assert scene[4]["title"] == "Open the clip (opens in a new tab)"
    form = data_of(placeholder()[0])["form"]
    assert form["title"] == "Construction scene review"
    assert form["confirmation"] == "Thank you. Your answers have been recorded."
    assert form["description"].startswith("About this review: ")
    assert "about 25–30 minutes" in form["description"]


# ---------- questions_v1 / v2 / v3: the circles and the display-model sentences ----------


def spec_file(n: int) -> dict:
    return json.loads((FORM_DIR / f"questions_v{n}.json").read_text(encoding="utf-8"))


def how_paragraphs(script: str) -> list[str]:
    items = data_of(script)["items"]
    return next(i for i in items if i.get("title") == "How to answer")["help"].split("\n\n")


@pytest.mark.parametrize("name", sorted(QUESTIONS_SHA))
def test_v1_and_v2_stay_frozen(name):
    assert sha(FORM_DIR / name) == QUESTIONS_SHA[name]


def test_default_questions_file_is_v3(tmp_path):
    assert bf.QUESTIONS == FORM_DIR / "questions_v3.json"
    assert bf.SPEC_SCHEMAS == ("wp10-questions/v1", "wp10-questions/v2", "wp10-questions/v3")
    out = tmp_path / "out"  # the command line without --questions builds from v3
    assert bf.main(["--out-dir", str(out), "--placeholder"]) == 0
    text = (out / bf.GS_NAME).read_text(encoding="utf-8")
    assert json.dumps(CIRCLES)[1:-1] in text and json.dumps(DISPLAY)[1:-1] in text


def test_how_to_answer_has_circles_second_and_display_models_third(mats):
    for script in (placeholder()[0], mats.build()[0]):
        paragraphs = how_paragraphs(script)
        assert len(paragraphs) == 7
        assert paragraphs[0].startswith("There are 10 scene pages. Each shows ")
        assert paragraphs[1] == CIRCLES
        assert paragraphs[2] == DISPLAY
        assert paragraphs[3].startswith("Every scene page has the same four questions")
        joined = "\n\n".join(paragraphs)
        assert joined.count("White circles") == 1 and joined.count("display models") == 1


def test_v3_is_v2_plus_the_display_model_paragraph_and_the_schema_name():
    v2, v3 = spec_file(2), spec_file(3)
    assert v2["schema"] == "wp10-questions/v2" and v3["schema"] == "wp10-questions/v3"
    v2["schema"] = v3["schema"]
    paragraphs = v3["pages"][1]["paragraphs"]
    assert paragraphs[1] == CIRCLES and paragraphs[2] == DISPLAY
    del paragraphs[2]
    assert v2 == v3  # nothing else: no question, option, required flag, help line or page order


def test_v2_is_v1_plus_the_circles_paragraph_and_the_schema_name():
    v1, v2 = spec_file(1), spec_file(2)
    assert v1["schema"] == "wp10-questions/v1" and v2["schema"] == "wp10-questions/v2"
    assert v1["registration"] == v2["registration"] and v1["items_draft"] == v2["items_draft"]
    assert v1["form"] == v2["form"]
    v1["schema"] = v2["schema"]
    paragraphs = v2["pages"][1]["paragraphs"]
    assert paragraphs[1] == CIRCLES
    del paragraphs[1]
    assert v1 == v2


@pytest.mark.parametrize(
    ("n", "paragraphs", "absent"),
    [(2, 6, (DISPLAY,)), (1, 5, (CIRCLES, DISPLAY))],
)
def test_v1_and_v2_still_build_via_questions(tmp_path, n, paragraphs, absent):
    path = FORM_DIR / f"questions_v{n}.json"
    script, snap_text, summary = bf.build(spec_path=path, placeholder_scenes=10)
    got = how_paragraphs(script)
    assert len(got) == paragraphs and not any(x in got for x in absent)
    assert (CIRCLES in got) == (n == 2)
    assert data_of(script)["build"]["questions_sha256"] == sha(path)
    assert summary["questions"] == 61
    # the snapshot columns are the same in every version (only the recorded questions hash differs)
    assert json.loads(snap_text)["columns"] == json.loads(placeholder()[1])["columns"]
    out = tmp_path / "out"
    assert bf.main(["--out-dir", str(out), "--questions", str(path), "--placeholder"]) == 0


def test_the_two_sentences_pass_the_leak_scan_in_real_mode(mats):
    script = mats.build()[0]  # build() runs the scan on the form text and raises on a hit
    data = data_of(script)
    texts = list(bf.plan_texts({"form": data["form"], "items": data["items"]}))
    assert any(CIRCLES in text and DISPLAY in text for _, text in texts)
    assert bf.leak_hits(texts, bf.leak_rules()) == []
    v2_script = bf.build(
        spec_path=FORM_DIR / "questions_v2.json",
        key_pages=mats.key_pages,
        links=mats.links,
        tasks=mats.tasks,
    )[0]
    assert how_paragraphs(v2_script)[1] == CIRCLES and len(how_paragraphs(v2_script)) == 6


# ---------- the text against the frozen sources ----------


def table_rows(text: str, first_cells: int):
    for line in text.splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if len(cells) >= first_cells:
                yield cells


def plan_questions(script: str) -> dict:
    items = data_of(script)["items"]
    return {i["id"]: i for i in items if i["op"] in ("choice", "paragraph")}


@pytest.mark.skipif(not REGISTRATION.is_file(), reason="the registration is absent")
def test_stems_and_options_match_the_registration_table():
    assert sha(REGISTRATION) == REGISTRATION_SHA
    section = REGISTRATION.read_text(encoding="utf-8").split("## 1. ")[1].split("## 2. ")[0]
    questions = plan_questions(placeholder()[0])
    seen = []
    for cells in table_rows(section, 4):
        qid, stem, options = cells[1], cells[2], cells[3]
        if qid in ("ID", "—"):
            continue
        keys = [f"{qid}@{k}" for k in range(1, 11)] if qid in SCENE_IDS[:4] else [qid]
        if qid == "C{k}":
            keys = [f"C{k}" for k in range(1, 11)]
        for key in keys:
            q = questions[key]
            assert q["title"] == stem, key
            if q["op"] == "paragraph":
                assert "文字" in options
            else:
                assert q["options"] == re.sub(r"（.*?）", "", options).split(" / "), key
            seen.append(key)
    assert sorted(seen) == sorted(FORM_ORDER)


@pytest.mark.skipif(not ITEMS.is_file(), reason="the items draft is absent")
def test_text_matches_items_draft_v5():
    assert sha(ITEMS) == ITEMS_SHA
    src = ITEMS.read_text(encoding="utf-8")
    section = src.split("## 1. 表单全文")[1].split("## 2. 用时")[0]
    items = data_of(placeholder()[0])["items"]
    questions = plan_questions(placeholder()[0])
    # first-page notice, page 2, captions, the rules intro
    quotes = [ln[2:] for ln in section.splitlines() if ln.startswith("> ")]
    assert data_of(placeholder()[0])["form"]["description"] in quotes
    at = quotes.index("**How to answer**")
    how = next(i for i in items if i.get("title") == "How to answer")
    source = [q.replace("**", "") for q in quotes[at + 1 : at + 6]]
    # questions_v3 is the items-draft text plus the circles and display-model paragraphs
    assert how["help"] == "\n\n".join([source[0], CIRCLES, DISPLAY, *source[1:]])
    for caption in [i["caption"] for i in items if i["op"] == "image"][:3]:
        assert f"*{caption}*" in section
    rules = next(i for i in items if i.get("title") == "Rules on site")
    assert rules["help"] in quotes
    assert "**Scene {k} of 10**" in quotes and "**Task:** {任务原文}" in quotes
    # the help line (说明行) of every question that has one
    help_rows = [c for c in table_rows(section, 4) if c[0] not in ("ID", "G 题号")]
    assert len(help_rows) == 7  # Q1, Q2, Q3, ADJ-3, C{k}, F1, F2
    for qid, _, _, help_line in help_rows:
        keys = {"C{k}": [f"C{k}" for k in range(1, 11)]}.get(
            qid, [f"{qid}@{k}" for k in range(1, 11)] if qid.startswith(("Q", "A")) else [qid]
        )
        for key in keys:
            assert questions[key]["help"] == help_line, key
    for qid in ("B2", "B3", "B5", "B7", "T1", "T3", "T4", "T9", "T10"):
        assert questions[qid]["help"] is None


@pytest.mark.skipif(not INVITATION.is_file(), reason="the invitation file is absent")
def test_first_page_notice_is_the_invitation_notice():
    assert sha(INVITATION) == INVITATION_SHA
    text = INVITATION.read_text(encoding="utf-8").split("## 4. 表单首页说明")[1]
    notice = next(ln[2:] for ln in text.splitlines() if ln.startswith("> About this review:"))
    assert data_of(placeholder()[0])["form"]["description"] == notice


# ---------- anonymity ----------

PLANTED = [
    "SceneLab", "mutation", "mutated", "calibration", "condition", "verify", "eval_v4",
    "verifier", "checker", "baseline", "defect", "injected", "PASS", "fail", "Eval",
]  # fmt: skip


def all_text(script: str, mats_ids=()) -> str:
    """The whole script, minus the opaque base64 pictures and the known Drive ids and links."""
    text = re.sub(r"[A-Za-z0-9+/=]{60,}", "", script)
    for opaque in mats_ids:
        text = text.replace(opaque, "")
    return text


def test_no_identifying_string_in_the_form_or_the_script(mats):
    rules = bf.leak_rules()
    assert any(r.label == "Yvaro" for r in rules) == (bf.DENYLIST.is_file())
    for script in (placeholder()[0], mats.build()[0]):
        texts = list(bf.plan_texts({"form": data_of(script)["form"], "items": data_of(script)["items"]}))
        assert bf.leak_hits(texts, rules) == []
        opaque = [drive_id(n) for ns in mats.names.values() for n in ns]
        opaque += [clip_link(n) for ns in mats.names.values() for n in ns]
        opaque += [m.group(0) for m in re.finditer(r"https://example\.com/\S+?\.mp4", script)]
        assert bf.leak_hits([("script", all_text(script, sorted(opaque, key=len, reverse=True)))], rules) == []


@pytest.mark.parametrize("term", PLANTED)
def test_the_scan_catches_the_registration_terms(term):
    assert bf.leak_hits([("t", f"a {term} b")], bf.leak_rules(None))


def test_the_scan_reads_pass_fail_eval_as_whole_words():
    rules = bf.leak_rules(None)
    for ok in ("An autonomous site truck passes a worker", "the passing speed", "compass", "evaluate"):
        assert bf.leak_hits([("t", ok)], rules) == [], ok
    assert bf.leak_hits([("t", "verdict: pass.")], rules)


def test_the_scan_uses_the_repository_denylist():
    if not bf.DENYLIST.is_file():
        pytest.skip("paper/anonymity_denylist.txt is absent")
    rules = bf.leak_rules()
    assert bf.leak_hits([("t", "Yvaro Zenthic")], rules)
    assert bf.leak_hits([("t", "mail me at someone@example.org")], rules)  # the e-mail rule
    assert bf.leak_hits([("t", "University of Qorrin")], rules)


def test_parse_denylist_literal_regex_and_comments():
    rules = bf.parse_denylist("# note\n\nAbc Def\nre:x\\d+y\n")
    assert [r.label for r in rules] == ["Abc Def", "re:x\\d+y"]
    assert rules[0].pattern.search("an ABC def here") and rules[1].pattern.search("X12Y")


def test_a_planted_term_stops_the_build(tmp_path):
    spec = json.loads(bf.QUESTIONS.read_text(encoding="utf-8"))
    spec["pages"][2]["questions"][1]["help"] += " (the condition of the scene)"
    path = tmp_path / "q.json"
    path.write_text(json.dumps(spec))
    with pytest.raises(bf.FormError, match="(?s)leak scan.*condition"):
        bf.build(spec_path=path, placeholder_scenes=10)
    out = tmp_path / "out"
    assert bf.main(["--out-dir", str(out), "--questions", str(path), "--placeholder"]) == 2
    assert not out.exists() or not list(out.iterdir())


def test_a_task_line_with_a_term_stops_the_build(mats):
    lines = mats.tasks.read_text().splitlines()
    lines[3] = "Check the calibration marks."
    mats.tasks.write_text("\n".join(lines) + "\n")
    with pytest.raises(bf.FormError, match="calibration"):
        mats.build()


def test_run_ids_and_anchor_data_stay_out_of_the_script(mats):
    script = mats.build()[0]
    for secret in ("secret-run", "anchor_rule", "t_star", "run_id", "20261120", "seed"):
        assert secret not in script
    data = data_of(script)
    assert data["build"]["key_pages_sha256"] == sha(mats.key_pages)
    assert data["build"]["links_sha256"] == sha(mats.links)
    assert data["build"]["tasks_sha256"] == sha(mats.tasks)


# ---------- deterministic, placeholder mode, the CLI ----------


def test_the_script_is_deterministic(mats, tmp_path):
    assert placeholder() == placeholder()
    assert mats.build() == mats.build()
    (tmp_path / "again").mkdir()
    other = Materials(tmp_path / "again")
    assert other.build()[0] == mats.build()[0]  # the same inputs elsewhere give the same bytes


def test_placeholder_mode_runs_and_is_marked():
    script, _, summary = placeholder()
    data = data_of(script)
    assert summary["placeholder"] is True and data["build"]["placeholder"] is True
    assert set(data["placeholder_png"]) == {"a", "b", "c"}
    images = [i for i in data["items"] if i["op"] == "image"]
    assert len(images) == 30 and all("placeholder" in i and "drive_id" not in i for i in images)
    for b64 in data["placeholder_png"].values():
        png = base64.b64decode(b64)
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        assert int.from_bytes(png[16:20], "big") >= 1280 and int.from_bytes(png[20:24], "big") >= 720
    assert all(i["url"].startswith("https://example.com/") for i in data["items"] if i["op"] == "clip_link")


def test_real_mode_carries_the_drive_ids_and_links(mats):
    data = data_of(mats.build()[0])
    assert data["build"]["placeholder"] is False and "placeholder_png" not in data
    images = [i for i in data["items"] if i["op"] == "image"]
    assert [i["file_name"] for i in images[:3]] == ["p01_a.png", "p01_b.png", "p01_c.png"]
    assert all(i["drive_id"] == drive_id(i["file_name"]) for i in images)
    clips = [i for i in data["items"] if i["op"] == "clip_link"]
    assert [i["url"] for i in clips] == [clip_link(f"clip_{k:02d}.mp4") for k in range(1, 11)]
    tasks = [i["help"] for i in data["items"] if i["op"] == "page_break" and i["title"].startswith("Scene")]
    assert tasks[2] == "Task: Move the pallet 3 to the marked bay."


def test_cli_placeholder_writes_two_files_and_never_overwrites(tmp_path, capsys):
    out = tmp_path / "out"
    assert bf.main(["--out-dir", str(out), "--placeholder"]) == 0
    summary = json.loads(capsys.readouterr().out.split("\nwrote ")[0])
    assert summary["questions"] == 61
    gs, snap = out / "build_wp10_form.gs", out / "snapshot.json"
    assert sha(snap) == summary["snapshot_sha256"] and sha(gs) == summary["script_sha256"]
    before = (gs.read_bytes(), snap.read_bytes())
    assert bf.main(["--out-dir", str(out), "--placeholder"]) == 2
    assert "not overwritten" in capsys.readouterr().err
    assert (gs.read_bytes(), snap.read_bytes()) == before
    assert bf.main(["--out-dir", str(out), "--placeholder", "--overwrite"]) == 0
    assert (gs.read_bytes(), snap.read_bytes()) == before  # deterministic


def test_cli_real_mode_and_argument_errors(mats, tmp_path, capsys):
    out = tmp_path / "out"
    args = ["--key-pages", str(mats.key_pages), "--links", str(mats.links), "--tasks", str(mats.tasks)]
    assert bf.main(["--out-dir", str(out), *args]) == 0
    capsys.readouterr()
    assert bf.main(["--out-dir", str(tmp_path / "o2"), "--placeholder", *args]) == 2
    assert "no key-pages" in capsys.readouterr().err
    assert bf.main(["--out-dir", str(tmp_path / "o3"), "--key-pages", str(mats.key_pages)]) == 2
    assert "--placeholder" in capsys.readouterr().err


# ---------- fewer than 10 scene pages (section 3.3) ----------


@pytest.mark.parametrize("scenes", [1, 3, 9])
def test_fewer_scene_pages_follow_m(scenes, tmp_path):
    for script, snap_text, summary in (placeholder(scenes), Materials(tmp_path, scenes).build()):
        items = data_of(script)["items"]
        assert summary["questions"] == 11 + 5 * scenes and summary["pages"] == 4 + scenes
        titles = [i["title"] for i in items if i["op"] == "page_break"]
        assert titles[1:1 + scenes] == [f"Scene {k} of {scenes}" for k in range(1, scenes + 1)]
        how = next(i for i in items if i.get("title") == "How to answer")["help"]
        assert f"There are {scenes} scene pages." in how
        assert "{" not in how and "10" not in how.split("\n\n")[0].split(".")[0]
        ids = [c["id"] for c in json.loads(snap_text)["columns"]]
        assert ids == ["Timestamp", "B2", "B3", "B5", "B7"] + [
            x for k in range(1, scenes + 1) for x in (f"Q1@{k}", f"Q2@{k}", f"Q3@{k}", f"ADJ-3@{k}", f"C{k}")
        ] + ["T1", "T3", "T4", "T9", "T10", "F1", "F2"]


@pytest.mark.parametrize("scenes", [0, 11])
def test_scene_count_outside_1_to_10_is_refused(scenes, tmp_path):
    with pytest.raises(bf.FormError, match="--scenes"):
        placeholder(scenes)
    if scenes == 11:
        with pytest.raises(bf.FormError, match="1 to 10"):
            Materials(tmp_path, 11).build()


# ---------- bad materials are refused, nothing is written ----------


def _drop_link(doc):
    doc["clips"].pop("clip_04.mp4")


def _extra_link(doc):
    doc["images"]["p11_a.png"] = drive_id("p11_a.png")


def _bad_url(doc):
    doc["clips"]["clip_02.mp4"] = "https://example.com/clip_02.mp4"


def _bad_id(doc):
    doc["images"]["p01_a.png"] = "short id"


def _same_id(doc):
    doc["images"]["p01_b.png"] = doc["images"]["p01_a.png"]


def _schema(doc):
    doc["schema"] = "other/v1"


def _unknown_key(doc):
    doc["notes"] = []


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (_drop_link, "missing .*clip_04"),
        (_extra_link, "not a page file .*p11_a"),
        (_bad_url, "drive.google.com share link"),
        (_bad_id, "Drive file id"),
        (_same_id, "same id or link"),
        (_schema, "schema"),
        (_unknown_key, "unknown keys"),
    ],
)
def test_bad_links_file_is_refused(mats, edit, message):
    mats.edit_links(edit)
    with pytest.raises(bf.FormError, match=message):
        mats.build()


def test_rclone_style_clip_links_are_accepted(mats):
    mats.edit_links(lambda d: d["clips"].update({"clip_01.mp4": f"https://drive.google.com/open?id={drive_id('x')}"}))
    assert "open?id=" in mats.build()[0]


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d["pages"][2].update(page_no=9),
        lambda d: d["pages"][2].update(form_page=9),
        lambda d: d["pages"][0]["files"].pop("clip_01.mp4"),
        lambda d: d["pages"][0]["files"].update({"p01_d.png": "a" * 64}),
        lambda d: d["pages"][0]["files"].update({"clip_01.mp4": "xyz"}),
        lambda d: d.update(pages=[]),
        lambda d: d.update(pages="x"),
    ],
)
def test_bad_key_pages_is_refused(mats, edit):
    mats.edit_key_pages(edit)
    with pytest.raises(bf.FormError):
        mats.build()


@pytest.mark.parametrize(
    "text",
    ["only one line\n", "\n".join(f"line {n}" for n in range(1, 11)) + "\n\n", " padded\n" + "x\n" * 9],
)
def test_bad_task_file_is_refused(mats, text):
    mats.tasks.write_text(text)
    with pytest.raises(bf.FormError):
        mats.build()


def test_key_pages_and_links_must_agree_on_the_number_of_pages(mats):
    mats.edit_key_pages(lambda d: d.update(pages=d["pages"][:9]))
    with pytest.raises(bf.FormError, match="exactly the page files"):
        mats.build()


# ---------- the spec itself ----------


def _spec():
    return json.loads(bf.QUESTIONS.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda s: s.update(schema="wp10-questions/v4"), "spec schema must be one of"),
        (lambda s: s["pages"][0]["questions"][0].update(required=False), "required"),
        (lambda s: s["pages"][2]["questions"][4].update(required=True), "optional"),
        (lambda s: s["pages"][2]["questions"][4].update(help="Please write."), "help line"),
        (lambda s: s["pages"][0]["questions"][0]["options"].append("None"), "repeated"),
        (lambda s: s["pages"][0]["questions"][0].update(title="Two  spaces"), "double space"),
        (lambda s: s["pages"][0]["questions"][0].update(title="Trailing "), "white space"),
        (lambda s: s["pages"][0]["questions"][1].update(id="B2"), "twice"),
        (lambda s: s["pages"][0]["questions"][0].update(extra=1), "unknown keys"),
        (lambda s: s["pages"].pop(), "kinds"),
        (lambda s: s["pages"][2]["images"].pop(), "images A, B and C"),
        (lambda s: s["pages"][2]["questions"][0].update(title="Scene {j}"), "placeholder"),
        (lambda s: s["pages"][1]["paragraphs"].append("{k} here"), "placeholder"),
    ],
)
def test_bad_spec_is_refused(tmp_path, edit, message):
    spec = copy.deepcopy(_spec())
    edit(spec)
    path = tmp_path / "q.json"
    path.write_text(json.dumps(spec))
    with pytest.raises(bf.FormError, match=message):
        bf.build(spec_path=path, placeholder_scenes=2)


def test_placeholder_expansion_leaves_nothing_behind():
    script = placeholder()[0]
    for item in data_of(script)["items"]:
        for key in ("title", "help", "id"):
            assert not item.get(key) or "{" not in item[key]


# ---------- the Apps Script ----------


def test_script_is_one_self_contained_file_with_the_required_settings(mats):
    for script in (placeholder()[0], mats.build()[0]):
        assert script.count("const DATA = ") == 1 and "/*@DATA@*/" not in script
        # FORM_ID is above the (long) data block, so "at the top of the script" is true
        assert script.index("const FORM_ID = ''") < script.index("const DATA = ")
        assert script[: script.index("const FORM_ID")].count("\n") < 25
        for forbidden in ("require(", "import ", "UrlFetchApp", "XMLHttpRequest", "eval(", "FOLDER_ID", "<script"):
            assert forbidden not in script, forbidden
        for call in (
            "setCollectEmail(false)",
            "DO_NOT_COLLECT",
            "setRequireLogin(false)",
            "setLimitOneResponsePerUser(false)",
            "setAllowResponseEdits(false)",
            "setShowLinkToRespondAgain(false)",
            "setPublishingSummary(false)",
            "setProgressBar(true)",
            "setShuffleQuestions(false)",
        ):
            assert call in script, call
        assert "showOtherOption" not in script and "setHasOtherOption" not in script


def test_render_script_needs_exactly_one_data_placeholder():
    with pytest.raises(bf.FormError):
        bf.render_script("no placeholder", {})
    with pytest.raises(bf.FormError):
        bf.render_script("/*@DATA@*//*@DATA@*/", {})
    assert bf.render_script("a /*@DATA@*/ b", {"x": 1}).startswith("a const DATA = {")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
class TestScriptInMockedAppsScript:
    """The generated script run against a mock of FormApp / DriveApp (tests/fixtures)."""

    @staticmethod
    def run(tmp_path, script, files=None, quirks=None, fns="buildForm", blob_bytes=None) -> dict:
        gs = tmp_path / "run.gs"
        gs.write_text(script, encoding="utf-8")
        cfg = tmp_path / "cfg.json"
        config = {"files": files or {}, "quirks": quirks or {}}
        if blob_bytes:
            config["blobBytes"] = blob_bytes
        cfg.write_text(json.dumps(config))
        done = subprocess.run(
            [NODE, str(HARNESS), str(gs), str(cfg), fns],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(done.stdout)

    @staticmethod
    def built_questions(result: dict) -> list[dict]:
        return [i for i in result["items"] if i["type"] in ("MULTIPLE_CHOICE", "PARAGRAPH_TEXT")]

    def assert_matches_snapshot(self, result, snap_text, scenes=10):
        assert result["error"] is None, result
        snap = json.loads(snap_text)
        qs = self.built_questions(result)
        assert [q["title"] for q in qs] == [c["header"] for c in snap["columns"][1:]]
        assert [q["choices"] for q in qs] == [c["options"] for c in snap["columns"][1:]]
        assert [q["required"] for q in qs if q["type"] == "PARAGRAPH_TEXT"] == [False] * (scenes + 1)
        assert all(q["required"] for q in qs if q["type"] == "MULTIPLE_CHOICE")
        assert sum(1 for i in result["items"] if i["type"] == "PAGE_BREAK") == scenes + 3
        assert sum(1 for i in result["items"] if i["type"] == "IMAGE") == 3 * scenes
        s = result["settings"]
        assert (s["collectEmail"], s["requireLogin"], s["limitOne"], s["editResponses"]) == (
            False, False, False, False,
        )  # fmt: skip
        assert (s["respondAgain"], s["summary"], s["progress"], s["shuffle"]) == (
            False, False, True, False,
        )  # fmt: skip
        assert (s["accepting"], s["published"]) == (True, True)
        assert s["title"] == "Construction scene review"
        assert s["confirmation"] == "Thank you. Your answers have been recorded."
        assert result["forms"] == 1 and result["sheets"] == 1 and result["destination"]

    def test_placeholder_build(self, tmp_path):
        script, snap, _ = placeholder()
        result = self.run(tmp_path, script)
        self.assert_matches_snapshot(result, snap)
        assert result["renamed"] == ["Construction scene review (PLACEHOLDER TEST BUILD, do not send)"]
        images = [i for i in result["items"] if i["type"] == "IMAGE"]
        assert all(i["image"]["type"] == "image/png" and i["image"]["bytes"] > 100 for i in images)
        assert all(i["width"] == 740 for i in images)

    def test_a_warning_is_logged_once(self, tmp_path):
        result = self.run(tmp_path, placeholder()[0])
        assert sum("PLACEHOLDER BUILD" in w for w in result["warns"]) == 1
        assert not any("PLACEHOLDER BUILD" in line for line in result["logs"])
        broken = self.run(tmp_path, placeholder()[0], quirks={"summaryIgnored": True})
        for warning in broken["warns"]:
            assert warning not in broken["logs"]

    def test_real_build(self, mats, tmp_path):
        script, snap, _ = mats.build()
        result = self.run(tmp_path, script, files=mats.drive_files())
        self.assert_matches_snapshot(result, snap)
        assert result["renamed"] == [] and result["warns"] == []
        images = [i for i in result["items"] if i["type"] == "IMAGE"]
        assert [i["image"]["name"] for i in images[:4]] == [
            "p01_a.png", "p01_b.png", "p01_c.png", "p02_a.png",
        ]  # fmt: skip
        links = [i["help"] for i in result["items"] if i["title"] == "Open the clip (opens in a new tab)"]
        assert links == [clip_link(f"clip_{k:02d}.mp4") for k in range(1, 11)]
        assert any(line.startswith("Form link for experts: ") for line in result["logs"])

    def test_elapsed_time_and_the_checked_counts_are_logged(self, tmp_path):
        logs = self.run(tmp_path, placeholder()[0])["logs"]
        assert any(re.fullmatch(r"Elapsed [\d.]+ s of the 360 s a run may take\.", x) for x in logs)
        assert any(re.fullmatch(r"Added 10 of 115 items after [\d.]+ s\.", x) for x in logs)
        assert any(re.fullmatch(r"Added 115 of 115 items after [\d.]+ s\.", x) for x in logs)
        assert any(re.fullmatch(r"Form built after [\d.]+ s\.", x) for x in logs)
        assert (
            "Checked 115 items and 10 of 10 settings against the snapshot: no difference." in logs
        )

    def test_real_sized_images_are_handled(self, mats, tmp_path):
        """30 pictures of 2 MB: nothing in the script grows with the size (Drive time is not mocked)."""
        script, snap, _ = mats.build()
        result = self.run(tmp_path, script, files=mats.drive_files(), blob_bytes=2_000_000)
        self.assert_matches_snapshot(result, snap)
        images = [i for i in result["items"] if i["type"] == "IMAGE"]
        assert len(images) == 30 and all(i["image"]["bytes"] == 2_000_000 for i in images)
        assert result["elapsedMs"] < 20_000

    @pytest.mark.parametrize("scenes", [3, 9])
    def test_fewer_pages_build(self, scenes, tmp_path):
        (tmp_path / "m").mkdir()
        mats = Materials(tmp_path / "m", scenes)
        script, snap, _ = mats.build()
        result = self.run(tmp_path, script, files=mats.drive_files())
        self.assert_matches_snapshot(result, snap, scenes)

    def test_a_wrong_drive_name_or_id_stops_before_anything_is_created(self, mats, tmp_path):
        script = mats.build()[0]
        files = mats.drive_files()
        files[drive_id("p03_b.png")]["name"] = "photo.png"
        files.pop(drive_id("p05_c.png"))
        files[drive_id("p07_a.png")]["mime"] = "image/jpeg"
        result = self.run(tmp_path, script, files=files)
        assert result["forms"] == 0 and result["sheets"] == 0
        for needle in ("p03_b.png", "p05_c.png", "p07_a.png"):
            assert needle in result["error"]

    def test_requires_login_not_available_is_tolerated(self, tmp_path):
        script, snap, _ = placeholder()
        result = self.run(tmp_path, script, quirks={"requireLoginThrows": True})
        self.assert_matches_snapshot(result, snap)
        assert any('Skipped setting "require login"' in line for line in result["logs"])

    def test_a_setting_that_does_not_hold_stops_the_run(self, tmp_path):
        result = self.run(tmp_path, placeholder()[0], quirks={"summaryIgnored": True})
        assert "differs from the snapshot" in result["error"]
        assert any("shows summary charts to respondents is true" in w for w in result["warns"])
        assert not any(line.startswith("Form link for experts") for line in result["logs"])

    def test_without_publish_methods_the_form_is_not_fully_checked(self, tmp_path):
        script, snap, _ = placeholder()
        result = self.run(tmp_path, script, quirks={"noPublishMethods": True})
        assert result["error"] is None
        assert any("could not be checked by the script" in w for w in result["warns"])
        not_full = [w for w in result["warns"] if w.startswith("NOT FULLY CHECKED")]
        assert len(not_full) == 1 and "is published" in not_full[0]
        assert not any("no difference" in line for line in result["logs"])
        assert any(line.startswith("Form link for experts") for line in result["logs"])

    def test_a_setting_that_cannot_be_read_back_is_not_called_a_match(self, tmp_path):
        result = self.run(tmp_path, placeholder()[0], quirks={"requiresLoginUnreadable": True})
        assert result["error"] is None
        not_full = [w for w in result["warns"] if w.startswith("NOT FULLY CHECKED")]
        assert len(not_full) == 1 and "requires login" in not_full[0] and "1 setting" in not_full[0]
        assert not any("no difference" in line or "matches the snapshot" in line for line in result["logs"])
        assert any("Setting read back: the form is published: true" == x for x in result["logs"])

    @staticmethod
    def tamper(script: str, statement: str) -> str:
        """Change the built form behind the script's back, just before it is read back."""
        return script.replace(
            "function readBack_(form) {", "function readBack_(form) {\n  " + statement, 1
        )

    def test_a_changed_title_in_the_built_form_is_caught(self, tmp_path):
        broken = self.tamper(placeholder()[0], "form.getItems()[8].setTitle('changed');")
        result = self.run(tmp_path, broken)
        assert "differs from the snapshot" in result["error"]
        assert any('title "changed"' in w for w in result["warns"])

    def test_a_changed_help_line_on_a_question_is_a_problem(self, tmp_path):
        # item 12 is the first Q1 (0: About you, 1-4: B, 5: page 2, 6: scene 1, 7-9: images, 10: clip)
        broken = self.tamper(placeholder()[0], "form.getItems()[11].setHelpText('changed');")
        result = self.run(tmp_path, broken)
        assert "differs from the snapshot" in result["error"]
        assert any("the help line is" in w for w in result["warns"])
        assert not any(line.startswith("Form link for experts") for line in result["logs"])

    def test_a_changed_page_text_is_only_a_note(self, tmp_path):
        broken = self.tamper(placeholder()[0], "form.getItems()[6].setHelpText('changed');")
        result = self.run(tmp_path, broken)
        assert result["error"] is None
        assert any(x.startswith("NOTE: item 7 (page_break): the page text differs") for x in result["logs"])

    def test_check_form_runs_on_its_own_after_a_build(self, tmp_path):
        script, snap, _ = placeholder()
        result = self.run(tmp_path, script, fns="buildForm,checkForm")
        assert result["errors"] == [None, None] and result["forms"] == 1
        assert any(x.startswith('Checking the form "Construction scene review"') for x in result["logs"])
        assert sum(x.startswith("Form link for experts") for x in result["logs"]) == 2

    def test_check_form_by_id_when_the_script_properties_are_gone(self, tmp_path):
        script, _, _ = placeholder()
        quirks = {"propertiesThrow": True}
        result = self.run(tmp_path, script, quirks=quirks, fns="buildForm,checkForm")
        assert result["errors"][0] is None and "FORM_ID" in result["errors"][1]
        with_id = script.replace("const FORM_ID = '';", "const FORM_ID = 'FORMID1';", 1)
        assert with_id != script
        result = self.run(tmp_path, with_id, quirks=quirks, fns="buildForm,checkForm")
        assert result["errors"] == [None, None]

    def test_timeout_during_the_read_back_is_recovered_with_check_form(self, tmp_path):
        script, snap, _ = placeholder()
        result = self.run(tmp_path, script, quirks={"killFirstGetItems": True}, fns="buildForm,checkForm")
        assert "Exceeded maximum execution time" in result["errors"][0]
        assert result["errors"][1] is None and result["forms"] == 1  # nothing was rebuilt
        assert any("Form id: FORMID1" in x for x in result["logs"])
        assert any(x.startswith("Form link for experts") for x in result["logs"])
        self.assert_matches_snapshot({**result, "error": None}, snap)

    def test_timeout_while_adding_items_is_reported_by_check_form(self, tmp_path):
        result = self.run(tmp_path, placeholder()[0], quirks={"killAfterItems": 40}, fns="buildForm,checkForm")
        assert "Exceeded maximum execution time" in result["errors"][0]
        assert "differs from the snapshot" in result["errors"][1]
        assert any("The form has 39 items; the snapshot has 115" in w for w in result["warns"])
        assert not any(x.startswith("Form link for experts") for x in result["logs"])

    def test_the_script_has_no_syntax_error(self, tmp_path):
        gs = tmp_path / "s.js"
        gs.write_text(placeholder()[0], encoding="utf-8")
        subprocess.run([NODE, "--check", str(gs)], check=True, capture_output=True)


# ---------- the denylist is required for a real form ----------


def test_a_real_form_needs_the_denylist_file(mats, tmp_path):
    with pytest.raises(bf.FormError, match="denylist.*missing"):
        bf.build(
            key_pages=mats.key_pages, links=mats.links, tasks=mats.tasks, denylist=tmp_path / "none"
        )
    with pytest.raises(bf.FormError, match="denylist.*missing"):
        bf.build(key_pages=mats.key_pages, links=mats.links, tasks=mats.tasks, denylist=None)
    # a placeholder form is only a layout test and may go without
    assert bf.build(placeholder_scenes=10, denylist=None)[2]["placeholder"] is True


def test_cli_real_mode_without_the_denylist_stops(mats, tmp_path, capsys):
    args = ["--key-pages", str(mats.key_pages), "--links", str(mats.links), "--tasks", str(mats.tasks)]
    out = tmp_path / "out"
    assert bf.main(["--out-dir", str(out), *args, "--denylist", str(tmp_path / "none.txt")]) == 2
    assert "denylist" in capsys.readouterr().err and not out.exists()
    custom = tmp_path / "deny.txt"
    custom.write_text("Pallet\n")  # the fixture's task lines say "pallet"
    assert bf.main(["--out-dir", str(out), *args, "--denylist", str(custom)]) == 2
    assert "Pallet" in capsys.readouterr().err
    assert bf.main(["--out-dir", str(out), *args]) == 0


# ---------- frames: metadata check and strip ----------


def chunk(kind: bytes, body: bytes) -> bytes:
    import struct
    import zlib

    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png_with(*extra: tuple[bytes, bytes], size=(1280, 720), trailing=b"") -> bytes:
    """A grey PNG with the given extra chunks put before the image data, as encoders do."""
    base = bf.solid_png(*size, 128)
    parsed, _ = cf.chunks(base)
    ihdr, idat, iend = parsed[0][2], parsed[1][2], parsed[2][2]
    return cf.SIGNATURE + ihdr + b"".join(chunk(k, b) for k, b in extra) + idat + iend + trailing


METADATA = [
    (b"tEXt", b"Comment\x00made by someone"),
    (b"zTXt", b"Title\x00\x00\x78\x9c\x03\x00\x00\x00\x00\x01"),
    (b"iTXt", b"Author\x00\x00\x00\x00\x00Name"),
    (b"eXIf", b"MM\x00*\x00\x00\x00\x08\x00\x00"),
    (b"tIME", b"\x07\xea\x0b\x09\x01\x02\x03"),
    (b"iCCP", b"profile\x00\x00\x78\x9c\x03\x00\x00\x00\x00\x01"),
    (b"zzZz", b"private"),
]


def test_a_clean_png_passes_the_frame_check():
    problems, warnings = cf.check_png("p01_a.png", png_with((b"sRGB", b"\x00"), (b"pHYs", b"\0" * 9)))
    assert problems == [] and warnings == []
    assert cf.check_png("p01_a.png", bf.solid_png(1280, 720, 9)) == ([], [])


@pytest.mark.parametrize(("kind", "body"), METADATA)
def test_metadata_chunks_are_reported_and_stripped(kind, body):
    data = png_with((kind, body))
    problems, _ = cf.check_png("p02_b.png", data)
    assert problems == [f"chunks to strip: {kind.decode()}"]
    stripped, removed = cf.strip_png(data)
    assert removed == [kind.decode()]
    assert cf.check_png("p02_b.png", stripped) == ([], [])
    assert stripped == bf.solid_png(1280, 720, 128)  # only the extra chunk went; the picture is the same


def test_every_kind_of_metadata_at_once_and_trailing_bytes():
    data = png_with(*METADATA, trailing=b"Exif\x00\x00")
    problems, _ = cf.check_png("p03_c.png", data)
    assert any("tEXt" in p and "eXIf" in p and "tIME" in p for p in problems)
    assert any("6 bytes after IEND" in p for p in problems)
    stripped, removed = cf.strip_png(data)
    assert len(removed) == len(METADATA) + 1
    assert cf.check_png("p03_c.png", stripped) == ([], [])


def test_frame_check_finds_a_bad_name_size_checksum_and_truncation():
    good = bf.solid_png(1280, 720, 5)
    assert "file name" in cf.check_png("frame1.png", good)[0][0]
    assert "smaller than" in cf.check_png("p01_a.png", bf.solid_png(640, 360, 5))[0][0]
    flipped = bytearray(good)
    flipped[-20] ^= 0xFF
    assert "checksum" in cf.check_png("p01_a.png", bytes(flipped))[0][0]
    assert "truncated" in cf.check_png("p01_a.png", good[:-30])[0][0]
    assert "not a PNG" in cf.check_png("p01_a.png", b"GIF89a....")[0][0]
    big = png_with(size=(1280, 720)) + b""
    assert cf.check_png("p01_a.png", big)[1] == []


def frames_dir(tmp_path: Path, pages: int = 2, dirty: bool = False) -> tuple[Path, dict]:
    directory = tmp_path / "frames"
    directory.mkdir()
    files = {}
    for n in range(1, pages + 1):
        for key in "abc":
            name = f"p{n:02d}_{key}.png"
            data = png_with((b"tEXt", b"Comment\x00x")) if dirty else bf.solid_png(1280, 720, n * 10)
            (directory / name).write_bytes(data)
            files[name] = hashlib.sha256(data).hexdigest()
    return directory, files


def key_pages_for(tmp_path: Path, files: dict) -> Path:
    pages = {}
    for name, digest in files.items():
        pages.setdefault(int(name[1:3]), {})[name] = digest
    for n in pages:
        pages[n][f"clip_{n:02d}.mp4"] = "f" * 64
    path = tmp_path / "kp.json"
    path.write_text(json.dumps({"pages": [{"page_no": n, "files": f} for n, f in sorted(pages.items())]}))
    return path


def run_frames(*args) -> subprocess.CompletedProcess:
    script = REPO / "study" / "wp10" / "form" / "check_frames.py"
    return subprocess.run(
        [sys.executable, "-I", str(script), *map(str, args)], capture_output=True, text=True
    )


def test_frames_verify_with_key_pages_via_python_dash_i(tmp_path):
    directory, files = frames_dir(tmp_path)
    kp = key_pages_for(tmp_path, files)
    done = run_frames("verify", directory, "--key-pages", kp)
    assert done.returncode == 0, done.stdout
    assert done.stdout.strip().endswith("6 files, 0 with a problem")
    assert len(re.findall(r"^ok +p0", done.stdout, re.M)) == 6


def test_frames_verify_reports_hash_set_and_metadata_problems(tmp_path):
    directory, files = frames_dir(tmp_path)
    kp = key_pages_for(tmp_path, files)
    (directory / "p01_a.png").write_bytes(png_with((b"tEXt", b"Comment\x00x")))
    (directory / "p02_c.png").unlink()
    (directory / "notes.txt").write_text("x")
    done = run_frames("verify", directory, "--key-pages", kp)
    assert done.returncode == 1
    assert "missing ['p02_c.png']" in done.stdout and "not in key_pages.json ['notes.txt']" in done.stdout
    assert "PROBLEM p01_a.png" in done.stdout and "chunks to strip: tEXt" in done.stdout
    assert "sha256 differs from key_pages.json" in done.stdout


def test_frames_strip_writes_clean_copies_and_never_overwrites(tmp_path):
    directory, _ = frames_dir(tmp_path, dirty=True)
    assert run_frames("verify", directory).returncode == 1
    out = tmp_path / "clean"
    done = run_frames("strip", directory, "--out-dir", out)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "removed tEXt" in done.stdout and done.stdout.strip().endswith("6 files, 0 with a problem")
    assert run_frames("verify", out).returncode == 0
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    assert before == {p.name: png_with((b"tEXt", b"Comment\x00x")) for p in directory.iterdir()}  # input unchanged
    again = run_frames("strip", directory, "--out-dir", out)
    assert again.returncode == 1  # an existing output directory is not reused, and no traceback
    assert "already exists and is not empty" in again.stdout and "Traceback" not in again.stderr
    assert {p.name for p in out.iterdir()} == {p.name for p in directory.iterdir()}
    assert run_frames("verify", out).returncode == 0  # the first output is still there, intact


def test_a_failed_strip_leaves_no_output_directory(tmp_path):
    directory, _ = frames_dir(tmp_path, dirty=True)
    (directory / "p09_z.png").write_bytes(b"not a png at all")  # the last file is the bad one
    out = tmp_path / "clean"
    done = run_frames("strip", directory, "--out-dir", out)
    assert done.returncode == 1 and "p09_z.png: not a PNG" in done.stdout
    assert "Traceback" not in done.stderr and not out.exists()
    # an existing but empty output directory stays, empty
    out.mkdir()
    assert run_frames("strip", directory, "--out-dir", out).returncode == 1
    assert list(out.iterdir()) == []


def test_a_write_that_fails_half_way_removes_what_was_written(tmp_path, monkeypatch):
    directory, _ = frames_dir(tmp_path, dirty=True)
    out = tmp_path / "clean"
    real = cf.write_new
    calls = []

    def flaky(path, data):
        calls.append(path)
        if len(calls) == 3:
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(cf, "write_new", flaky)
    with pytest.raises(OSError, match="disk full"):
        cf.strip(directory, out)
    assert not out.exists()


def test_strip_whose_copies_still_have_problems_is_removed_and_fails(tmp_path):
    directory = tmp_path / "small"
    directory.mkdir()
    (directory / "p01_a.png").write_bytes(png_with((b"tEXt", b"Comment\x00x"), size=(640, 360)))
    out = tmp_path / "clean"
    done = run_frames("strip", directory, "--out-dir", out)
    assert done.returncode == 1 and "smaller than" in done.stdout
    assert "removed what this run wrote" in done.stdout and not out.exists()
    assert (directory / "p01_a.png").read_bytes() == png_with((b"tEXt", b"Comment\x00x"), size=(640, 360))


def test_verify_of_a_directory_without_png_fails_unless_allowed(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    done = run_frames("verify", empty)
    assert done.returncode == 1 and "no PNG file" in done.stdout
    assert run_frames("verify", empty, "--allow-empty").returncode == 0
    (empty / "notes.txt").write_text("x")
    assert run_frames("verify", empty, "--allow-empty").returncode == 1  # a stray file is a problem
    missing = run_frames("verify", tmp_path / "nowhere")
    assert missing.returncode == 1 and "not a directory" in missing.stdout
    assert "Traceback" not in missing.stderr


def test_verify_with_an_unreadable_key_pages_says_so(tmp_path):
    directory, _ = frames_dir(tmp_path)
    kp = tmp_path / "kp.json"
    kp.write_text("{not json")
    done = run_frames("verify", directory, "--key-pages", kp)
    assert done.returncode == 1 and "cannot read the PNG file names" in done.stdout
    assert "Traceback" not in done.stderr


def test_frames_size_over_5_mb_is_a_warning_only():
    import os

    noise = os.urandom(int(5.5 * 2**20))
    data = png_with((b"sRGB", b"\x00"))
    parsed, _ = cf.chunks(data)
    big = cf.SIGNATURE + parsed[0][2] + chunk(b"IDAT", noise) + parsed[-1][2]
    problems, warnings = cf.check_png("p01_a.png", big)
    assert problems == [] and len(warnings) == 1 and "over 5 MB" in warnings[0]


# ---------- the HOWTO keeps its required steps ----------


def test_howto_has_the_required_steps():
    howto = (REPO / "study" / "wp10" / "form" / "HOWTO.md").read_text(encoding="utf-8")
    for needle in (
        "check_frames.py verify",  # strip EXIF / PNG text chunks, with a check command
        "check_frames.py strip",
        "exiftool",
        "pngcheck",
        "Exceeded maximum execution time",  # the run-time paragraph and checkForm
        "checkForm",
        "FORM_ID",
        "Form Responses 1",  # header check before launch, no test submission
        "不要为了测试去提交",
        "Delete all responses",
        "python3 - <<'EOF'",
        "Google hasn't verified this app",
        "Go to <项目名> (unsafe)",
        "Advanced",
        "2026-12-01 22:59:59 +11:00",
        "裁掉",
        "--denylist",
        "NOT FULLY CHECKED",
        "U79",  # the footer is acceptable; only screenshots are cropped
        "重新生成 `key_pages.json`",  # stripping before the renders file is built
        "`renders_sha256`",
        "`Elapsed … s`",
    ):
        assert needle in howto, needle
    assert "uv run python - <<" not in howto and "Form responses 1" not in howto
    assert "脚本设置不了这一项" not in howto  # setRequireLogin(false) is the script's try for it
    assert "setRequireLogin(false)" in howto
    # nothing unmeasured is stated as fact
    assert "几十秒" not in howto and "等几秒" not in howto and "就已经有表头行" not in howto
    assert "没有在真实账号上确认过" in howto and "告诉 D" in howto
    footer = howto.split("看每页的页脚")[1].split("\n- ")[0]
    assert "U79" in footer and "不用为此停下" in footer and "告诉 PM" not in footer
