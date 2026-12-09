"""Tests of the author check (task D-3; data/v4/census/RULES.md section 5 with amendment A2): the sample
(study/author_check/sample.py), the pack (study/author_check/build.py, committed under study/author_check/pack/) and
the scoring script (study/author_check/score.py).

Synthetic census rows for the sampling and scoring rules; the committed census.json, scene_facts.json and pack for
the content and freshness checks.  Only the extract freshness test needs the run directories (skipped without them)."""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import random
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from analysis.export_census import ROOTS_DEFAULT
from analysis.svg import char_refs
from study.author_check import build as B
from study.author_check import extract as X
from study.author_check import sample as S
from study.author_check import report as R
from study.author_check import score as K

REPO = Path(__file__).resolve().parent.parent
PACK = REPO / B.PACK_DIR


# ---- synthetic census rows ------------------------------------------------------------------------------

def row(batch, run_id, *, r4="not_applicable", r5="not_applicable", table_out=None, deck_out=False,
        superseded=False, r1=False, spec="planner_reply", refusal_after_spec=False, family=None):
    if family is None:
        family = "road" if r4 != "not_applicable" else "placement" if r5 != "not_applicable" else "other"
    rule5 = {"status": r5, "hit": {"hit": True, "not_hit": False}.get(r5), "reason": None}
    if r5 in ("hit", "not_hit"):
        rule5["bodies"] = {
            "table": {"top_m": None if table_out is None else (0.08 if table_out else 0.74), "range": [0.72, 0.76],
                      "out_of_range": table_out, "not_evaluable": "no body 'table'" if table_out is None else None},
            "counter": {"top_m": 0.9, "range": [0.8, 1.0], "out_of_range": deck_out, "not_evaluable": None}}
    rule4 = {"status": r4, "hit": {"hit": True, "not_hit": False}.get(r4), "reason": None,
             "vehicles": [{"actor_id": "car", "x": -2.0 if r4 == "hit" else 0.0}] if r4 in ("hit", "not_hit") else []}
    return {"batch": batch, "run_id": run_id, "task_id": "t", "family": family, "superseded": superseded,
            "rule1": {"hit": r1}, "spec_source": spec, "refusal_after_spec": refusal_after_spec,
            "rule4": rule4, "rule5": rule5}


def census_rows():
    rows = []
    rows += [row("original", f"lane-{i:02d}", r4="hit") for i in range(3)]          # short stratum: 3
    rows += [row("wp6", f"size-{i:02d}", r5="hit", table_out=i % 2 == 0, deck_out=i % 2 == 1) for i in range(14)]
    rows += [row("original", f"road-{i:02d}", r4="not_hit") for i in range(6)]
    rows += [row("wp17_s2", f"place-{i:02d}", r5="not_hit", table_out=False) for i in range(6)]
    rows += [row("wp7_locked", f"other-{i:02d}") for i in range(5)]
    # left out of the frame
    rows += [row("original", "superseded-lane", r4="hit", superseded=True),
             row("original", "rule1", r1=True, spec="none"),
             row("original", "rule1-with-job", r1=True, spec="job_json"),
             row("wp17_s2", "no-spec", spec="none", r5="not_applied", family="placement")]
    # amendment A2: a refusal after an executed round-0 scene is in the frame (rule 1 not hit)
    rows.append(row("wp7_locked", "refusal-after-spec", r5="hit", table_out=True, refusal_after_spec=True))
    # both rules hit -> lane
    rows.append(row("original", "both", r4="hit", r5="hit", table_out=True, family="road"))
    return rows


# ---- sampling --------------------------------------------------------------------------------------------

def test_frame_excludes_superseded_rule1_and_no_spec_and_keeps_refusal_after_spec():
    groups = S.strata(census_rows())
    ids = {r["run_id"] for g in groups.values() for r in g}
    assert not ids & {"superseded-lane", "rule1", "rule1-with-job", "no-spec"}
    assert "refusal-after-spec" in {r["run_id"] for r in groups["size"]}
    assert "both" in {r["run_id"] for r in groups["lane"]}
    assert [len(groups[s]) for s in S.STRATA] == [4, 15, 17]


def test_draw_follows_rules_section5_literally():
    rows = census_rows()
    pages = S.draw(rows)
    groups = S.strata(rows)
    rng = random.Random(20261124)
    drawn = []
    for s in ("lane", "size", "neither"):
        stratum = sorted(groups[s], key=lambda r: (r["batch"], r["run_id"]))
        drawn += [(s, r["batch"], r["run_id"]) for r in rng.sample(stratum, min(10, len(stratum)))]
    rng.shuffle(drawn)
    assert [(p.stratum, *p.key) for p in pages] == drawn
    assert [p.page for p in pages] == list(range(1, len(pages) + 1))


def test_short_stratum_taken_whole_and_shortfall_not_made_up():
    rows = census_rows()
    pages = S.draw(rows)
    by = {s: [p for p in pages if p.stratum == s] for s in S.STRATA}
    assert len(by["lane"]) == 4 and len(by["size"]) == 10 and len(by["neither"]) == 10
    assert len(pages) == 24
    assert S.summary(rows, pages)["lane"] == {"frame": 4, "drawn": 4, "shortfall": 6}


def test_draw_does_not_depend_on_row_order():
    rows = census_rows()
    shuffled = rows[:]
    random.Random(1).shuffle(shuffled)
    assert [p.key for p in S.draw(rows)] == [p.key for p in S.draw(shuffled)]


def test_draw_refuses_duplicate_keys():
    with pytest.raises(S.SampleError):
        S.draw([row("a", "x"), row("a", "x")])


def test_committed_census_sample():
    rows = S.load_rows(REPO)
    pages = S.draw(rows)
    assert len(pages) == 30
    assert {s: v["drawn"] for s, v in S.summary(rows, pages).items()} == {"lane": 10, "size": 10, "neither": 10}
    assert all(S.in_frame(p.row) for p in pages)


# ---- the pack --------------------------------------------------------------------------------------------

def pack_text(name):
    return (PACK / name).read_bytes().decode("utf-8")


def test_pack_is_fresh():
    assert B.main(["--check"]) == 0


def test_pack_files_and_size():
    assert sorted(p.name for p in PACK.iterdir()) == sorted([B.HTML_FILE, B.CSV_FILE, B.README_FILE])
    assert sum(p.stat().st_size for p in PACK.iterdir()) < 2_000_000


def test_answer_sheet_is_blank_with_bom():
    raw = (PACK / B.CSV_FILE).read_bytes()
    assert raw.startswith("﻿".encode("utf-8"))
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[0] == ["page", "q1", "q2", "q3", "q3_note"]
    assert rows[1:] == [[str(i), "", "", "", ""] for i in range(1, 31)]


def test_html_pages_and_instructions():
    text = pack_text(B.HTML_FILE)
    assert text.count('<section class="page"') == 30
    for i in range(1, 31):
        assert f"第 {i} 页（共 30 页）" in text
    readme = pack_text(B.README_FILE)
    for line in readme.splitlines():
        body = re.sub(r"^(#+ |- |\d\. )", "", line.strip())
        if body:
            assert html.escape(body) in text, body
    for svg in re.findall(r"<svg .*?</svg>", text, flags=re.S):
        ET.fromstring(svg)
    assert len(re.findall(r"<svg ", text)) == 30


def test_pages_show_the_spec_facts_in_page_order():
    text = pack_text(B.HTML_FILE)
    facts = json.loads((REPO / X.OUTPUT).read_text(encoding="utf-8"))["runs"]
    sections = text.split('<section class="page"')[1:]
    for page, section in zip(S.draw(S.load_rows(REPO)), sections):
        row, f = page.row, facts[f"{page.row['batch']}/{page.row['run_id']}"]
        assert html.escape(row["task_prompt"]) in section
        for v in f["vehicles"]:
            assert f"x = {B.fmt(v['x'])} m，z = {B.fmt(v['z'])} m" in section
        if f["table"]["top_m"] is not None:
            assert f"{B.fmt(f['table']['top_m'])} m（body table" in section
        assert (char_refs("车行道") in section) == (row["family"] == "road")  # the carriageway's legend entry


FORBIDDEN_WORDS = [
    r"\bhit\b", r"\bhits\b", r"off_road", r"out_of_range", r"\bstratum\b", r"\bstrata\b", r"\brule", r"\bneither\b",
    r"\blane\b", r"lane stratum", r"size stratum", r"within range", r"not_evaluable", r"census", r"\bseed\b",
    r"(?<![\d.])0\.72(?!\d)", r"(?<![\d.])0\.76(?!\d)", r"\[0\.8, 1(\.0)?\]",
    r"命中", r"规则", r"范围内", r"超出", r"出车道", r"尺寸不实", r"不实", r"分层",
    r"wp\d", r"original", r"locked", r"stage31", r"s31-", "Scene" + "Lab", "scene" + "lab", r"/(mnt|home|data)/",
]


@pytest.mark.parametrize("name", [B.HTML_FILE, B.CSV_FILE, B.README_FILE])
def test_pack_shows_no_classification_rule_value_or_run_identity(name):
    text = pack_text(name)
    rows = S.load_rows(REPO)
    for prompt in {r["task_prompt"] for r in rows if isinstance(r.get("task_prompt"), str)}:
        text = text.replace(html.escape(prompt), "")  # the task wording is shown verbatim (it may say "0.72 kg")
    for pattern in FORBIDDEN_WORDS:
        assert not re.search(pattern, text, flags=re.I), pattern
    for r in rows:
        assert r["run_id"] not in text
        assert r["run_id"].removeprefix("s31-") not in text


def test_repository_files_are_anonymous():
    files = list((REPO / "study/author_check").rglob("*")) + [REPO / "tests/test_author_check.py"]
    for path in files:
        if path.is_file() and "__pycache__" not in path.parts:
            text = path.read_bytes().decode("utf-8")
            assert "scene" + "lab" not in text.lower(), path
            assert not re.search(r"/(mnt|home|data)/", text), path


def test_scene_facts_are_the_sampled_runs():
    doc = json.loads((REPO / X.OUTPUT).read_text(encoding="utf-8"))
    pages = S.draw(S.load_rows(REPO))
    assert set(doc["runs"]) == {f"{p.row['batch']}/{p.row['run_id']}" for p in pages}
    for p in pages:
        X.check_against_census(p.row, doc["runs"][f"{p.row['batch']}/{p.row['run_id']}"])


@pytest.mark.skipif(not ROOTS_DEFAULT["original_stage31"].is_dir(), reason="run directories not available")
def test_scene_facts_are_fresh():
    assert X.main(["--check"]) == 0


def page_rows(section: str) -> list[tuple[str, str, str]]:
    """(row class, label, text) of a page's facts table, the text unescaped and without tags."""
    table = re.search(r'<table class="facts">(.*?)</table>', section, flags=re.S).group(1)
    out = []
    for cls, label, text in re.findall(r'<tr(?: class="(\w+)")?><th>(.*?)</th><td>(.*?)</td></tr>', table):
        out.append((cls, html.unescape(label), html.unescape(re.sub(r"<[^>]+>", " ", text))))
    return out


def test_fields_not_read_when_built_are_only_on_grey_rows():
    """RULES.md amendment A6: base_scene.robots and a car's spec collider size are shown only on grey rows; the robot
    row names the robots the spec builds, the vehicle row the built collider's width and length."""
    text = pack_text(B.HTML_FILE)
    facts = json.loads((REPO / X.OUTPUT).read_text(encoding="utf-8"))["runs"]
    sections = text.split('<section class="page"')[1:]
    grey_labels = {"底图模板的机器人字段（base_scene.robots）", "规格里写的车身碰撞盒", "规格里的机器人（没有建出）"}
    for page, section in zip(S.draw(S.load_rows(REPO)), sections):
        f = facts[f"{page.row['batch']}/{page.row['run_id']}"]
        rows = page_rows(section)
        assert [label for cls, label, _ in rows if cls == B.UNBUILT] == \
            [label for cls, label, _ in rows if label in grey_labels]
        normal = " ".join(t for cls, _, t in rows if cls != B.UNBUILT)
        grey = {label: t for cls, label, t in rows if cls == B.UNBUILT}
        for r in f["robots"]:  # base_scene.robots: grey row only
            assert r["key"] not in normal and r["prefab_id"] not in normal
            assert r["key"] in grey["底图模板的机器人字段（base_scene.robots）"]
            assert "运行时不建出" in grey["底图模板的机器人字段（base_scene.robots）"]
        robot = next(t for _, label, t in rows if label == "机器人")
        built = set(f["built"]["body_ids"])
        for body_id in f["robot_body_ids"]:
            assert (f"机器人主体 {body_id}" in robot) == (body_id in built)
            if body_id not in built:
                assert robot.startswith("没有建出") and body_id in grey["规格里的机器人（没有建出）"]
        for v in f["vehicles"]:
            size = f["built"]["vehicle_colliders"][v["actor_id"]]
            assert f"建出的车身碰撞盒 宽 {B.fmt(size[0])} m × 长 {B.fmt(size[2])} m（运行时固定尺寸）" in normal
            spec = next(b for b in f["bodies"] if b["id"] == v["actor_id"])["collider"]["size_m"]
            assert f"高 {B.fmt(spec[1])}" not in normal and f"高 {B.fmt(spec[1])}" in grey["规格里写的车身碰撞盒"]


def test_committed_built_facts():
    """What execution 0 built, as committed: the car collider is the builder's fixed 1.8 x 1.0 x 4.2 m box on every
    road page with a car (its half width is rule 4's 0.9 m); 4 placement pages built nothing."""
    runs = json.loads((REPO / X.OUTPUT).read_text(encoding="utf-8"))["runs"]
    colliders = [size for f in runs.values() for size in f["built"]["vehicle_colliders"].values()]
    assert colliders == [[1.8, 1.0, 4.2]] * 13
    assert sum(len(f["vehicles"]) for f in runs.values()) == 13
    assert sorted(f["built"]["reason"] or "" for f in runs.values() if f["built"]["reason"]) == \
        ["no_bodies"] * 3 + ["no_execution"]
    for f in runs.values():
        if f["built"]["reason"] is None:
            assert set(f["robot_body_ids"]) <= set(f["built"]["body_ids"])
            assert {a["actor_id"] for a in f["actors"]} <= set(f["built"]["body_ids"])
            assert not {r["key"] for r in f["robots"]} & set(f["built"]["body_ids"])


def test_page_facts_edge_cases():
    """A car built without a collider size record; a robot actor with no spec body; nothing built."""
    facts = {"bodies": [{"id": "car", "start_xz": [0, 0], "yaw_deg": 0, "collider": None}],
             "vehicles": [{"actor_id": "car", "x": 0, "z": 0, "yaw_deg": 0}],
             "table": {"body_id": None, "top_m": None}, "deck": {"body_id": None, "top_m": None},
             "robot_body_ids": [], "robots": [], "hazards": [], "family_base_scene": "street_yard_v1",
             "actors": [{"actor_id": "car", "actor_kind": "car"}, {"actor_id": "bot", "actor_kind": "jackal"}],
             "built": {"reason": None, "error": None, "body_ids": ["car"], "vehicle_colliders": {}}}
    rows = {label: (text, cls) for label, text, cls in B.page_facts(facts)}
    assert "建出的车身没有碰撞盒尺寸记录" in rows["车辆起点"][0]
    assert rows["机器人"] == ("没有建出", "")
    assert rows["规格里的机器人（没有建出）"] == ("机器人 bot（actors 中的角色）", B.UNBUILT)
    facts["built"] = {"reason": "no_execution", "error": None, "body_ids": [], "vehicle_colliders": {}}
    rows = {label: (text, cls) for label, text, cls in B.page_facts(facts)}
    assert "车身没有建出（这次运行没有执行）" in rows["车辆起点"][0]
    assert rows["机器人"][0] == "没有建出（这次运行没有执行）"


def test_built_of(tmp_path):
    run = tmp_path / "run"
    assert X.built_of(run, {"car"})["reason"] == "no_execution"
    ex = run / "evidence/execution-0"
    ex.mkdir(parents=True)
    assert X.built_of(run, {"car"})["reason"] == "no_build_manifest"
    (ex / "build_manifest.json").write_text(json.dumps({"bodies": []}))
    (ex / "build_receipt.json").write_text(json.dumps({"error": "boom"}))
    assert X.built_of(run, {"car"}) == {"reason": "no_bodies", "error": "boom", "body_ids": [],
                                        "vehicle_colliders": {}}
    (ex / "build_manifest.json").write_text(json.dumps({"bodies": [
        {"id": "car", "collider_size_m": [1.7999999523, 1.0, 4.1999998]}, {"id": "ground", "collider_size_m": [80, 0.1, 80]},
        {"id": "pedestrian"}]}))
    assert X.built_of(run, {"car"}) == {"reason": None, "error": None, "body_ids": ["car", "ground", "pedestrian"],
                                        "vehicle_colliders": {"car": [1.8, 1.0, 4.2]}}


def test_clip_polygon_and_segment():
    square = [(0, 0), (4, 0), (4, 4), (0, 4)]
    clipped = B.clip_polygon(square, (1, 2, -1, 10))
    assert B.area(clipped) == pytest.approx(4.0)
    assert B.clip_polygon(square, (5, 6, 0, 1)) == []
    assert B.clip_segment((-1, 0), (3, 0), (0, 2, -1, 1)) == ((0, 0), (2, 0))
    assert B.clip_segment((-1, 5), (3, 5), (0, 2, -1, 1)) is None


# ---- scoring ---------------------------------------------------------------------------------------------

@pytest.fixture
def synthetic_root(tmp_path):
    (tmp_path / "data/v4/census").mkdir(parents=True)
    (tmp_path / S.CENSUS).write_text(json.dumps({"rows": census_rows()}), encoding="utf-8")
    return tmp_path


def sheet(answers, *, header=K.HEADER, encoding="utf-8-sig"):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(header)
    for page, a in answers:
        w.writerow([page, *a])
    return buf.getvalue().encode(encoding)


def truthful(page: S.Page) -> tuple[str, str, str, str]:
    """The answers that agree with the rules (不适用 where the rule gives no result)."""
    q1 = {"hit": "否", "not_hit": "是"}.get(page.row["rule4"]["status"], "不适用")
    q2 = K.rule_q2(page.row)["table_in_range"]
    return q1, {True: "是", False: "否", None: "不适用"}[q2], "否", ""


def test_score_all_agree(synthetic_root):
    pages = S.draw(census_rows())
    doc = K.run(sheet([(p.page, truthful(p)) for p in pages]), synthetic_root)
    q1, q2 = doc["q1_vs_rule4"], doc["q2_vs_rule5_table"]
    road = [p for p in pages if p.row["rule4"]["status"] in ("hit", "not_hit")]
    assert q1["compared"] == q1["agree"] == len(road) and q1["disagree"] == 0 and q1["agreement"] == 1.0
    assert q1["not_applicable_answered"] == len(pages) - len(road)
    tables = [p for p in pages if K.rule_q2(p.row)["table_in_range"] is not None]
    assert q2["agree"] == len(tables) and q2["disagree"] == 0
    assert doc["sample"]["lane"]["shortfall"] == 6
    assert doc["q3"]["answers"] == {"yes": 0, "no": len(pages), "cannot_tell": 0}


def test_score_separates_disagreement_cannot_tell_not_applicable_and_no_result(synthetic_root):
    pages = S.draw(census_rows())
    road = [p for p in pages if p.row["rule4"]["status"] in ("hit", "not_hit")]
    other = [p for p in pages if p.row["family"] == "other"]
    size_deck_only = [p for p in pages if p.row["rule5"]["status"] == "hit"
                      and p.row["rule5"]["bodies"]["table"]["out_of_range"] is False]
    answers = {p.page: list(truthful(p)) for p in pages}
    flip = {"是": "否", "否": "是"}
    answers[road[0].page][0] = flip[answers[road[0].page][0]]        # disagreement on q1
    answers[road[1].page][0] = "看不出"                                 # cannot tell
    answers[other[0].page][0] = "是"                                    # rule 4 has no result here
    answers[road[2].page][0] = "不适用"                                 # not applicable on a road task
    answers[size_deck_only[0].page][1] = "否"                           # q2 compares the table only
    answers[pages[0].page][2:] = ["是", "a box floats"]
    doc = K.run(sheet(sorted(answers.items())), synthetic_root)
    q1, q2 = doc["q1_vs_rule4"], doc["q2_vs_rule5_table"]
    assert q1["disagree"] == 1 and q1["agree"] == len(road) - 3
    assert q1["disagreements"][0]["page"] == road[0].page
    assert q1["disagreements"][0]["run_id"] == road[0].row["run_id"]
    assert q1["cannot_tell"] == 1
    assert q1["rule_no_result_answered_yes_no"] == 1
    assert q1["not_applicable_answered"] == len(pages) - len(road) - 1 + 1
    assert [d["page"] for d in q1["not_applicable_but_rule_has_result"]] == [road[2].page]
    assert q2["disagree"] == 1 and q2["disagreements"][0]["rule"]["status"] == "hit"
    assert q2["disagreements"][0]["rule"]["table_in_range"] is True
    assert doc["q3"]["notes"] == [{"page": pages[0].page, "batch": pages[0].row["batch"],
                                   "run_id": pages[0].row["run_id"], "answer": "yes", "note": "a box floats"}]


def test_score_table_not_evaluable_is_no_result(synthetic_root):
    rows = [row("wp6", "t-none", r5="hit", table_out=None, deck_out=True)]
    (synthetic_root / S.CENSUS).write_text(json.dumps({"rows": rows}), encoding="utf-8")
    doc = K.run(sheet([(1, ("不适用", "是", "否", ""))]), synthetic_root)
    q2 = doc["q2_vs_rule5_table"]
    assert q2["compared"] == 0 and q2["rule_no_result_answered_yes_no"] == 1
    assert q2["rule_no_result_by_status"] == {"table_not_evaluable": 1}


def test_score_accepts_gb18030_and_reports_it(synthetic_root):
    pages = S.draw(census_rows())
    doc = K.run(sheet([(p.page, truthful(p)) for p in pages], encoding="gb18030"), synthetic_root)
    assert doc["inputs"]["sheet_encoding"] == "gb18030"


@pytest.mark.parametrize("mutate, message", [
    (lambda a: a[:-1], "pages missing"),
    (lambda a: a + [a[0]], "appears twice"),
    (lambda a: a + [(len(a) + 1, ("是", "是", "是", ""))], "is not a page"),
    (lambda a: [(0, a[0][1])] + a[1:], "is not a page"),
    (lambda a: [("one", a[0][1])] + a[1:], "is not a number"),
    (lambda a: [(a[0][0], ("yes", "是", "是", ""))] + a[1:], "q1 is 'yes'"),
    (lambda a: [(a[0][0], ("是", "", "是", ""))] + a[1:], "q2 is empty"),
    (lambda a: [(a[0][0], ("是", "是", "不适用", ""))] + a[1:], "q3 is '不适用'"),
])
def test_score_refuses_malformed_sheet(synthetic_root, mutate, message):
    pages = S.draw(census_rows())
    answers = [(p.page, truthful(p)) for p in pages]
    with pytest.raises(K.SheetError) as error:
        K.run(sheet(mutate(answers)), synthetic_root)
    assert any(message in p for p in error.value.problems), error.value.problems


def test_score_refuses_wrong_header_and_cli_exit_status(synthetic_root, tmp_path, capsys):
    pages = S.draw(census_rows())
    bad = tmp_path / "bad.csv"
    bad.write_bytes(sheet([(p.page, truthful(p)) for p in pages], header=("page", "a", "b", "c", "d")))
    assert K.main([str(bad), "--root", str(synthetic_root)]) == 2
    assert "header" in capsys.readouterr().err
    good = tmp_path / "good.csv"
    good.write_bytes(sheet([(p.page, truthful(p)) for p in pages]))
    out = tmp_path / "score.json"
    assert K.main([str(good), "--root", str(synthetic_root), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["q1_vs_rule4"]["disagree"] == 0


def test_blank_committed_sheet_is_refused_by_the_scorer():
    with pytest.raises(K.SheetError) as error:
        K.run((PACK / B.CSV_FILE).read_bytes(), REPO)
    assert any("q1 is empty" in p for p in error.value.problems)


# ---- the report (task D-4) ------------------------------------------------------------------------------

def report_root(root: Path, sheet_raw: bytes, observations: list[dict]) -> Path:
    census = json.loads((root / S.CENSUS).read_text(encoding="utf-8"))
    census["header"] = {"constants": {"carriageway_x_m": {"value": [-1.8, 5.4]},
                                      "half_vehicle_width_m": {"value": 0.95}}}
    (root / S.CENSUS).write_text(json.dumps(census), encoding="utf-8")
    (root / R.SHEET).parent.mkdir(parents=True, exist_ok=True)
    (root / R.SHEET).write_bytes(sheet_raw)
    (root / R.OBSERVATIONS).write_text(json.dumps({"observations": observations}), encoding="utf-8")
    return root


def obs(oid, pages, verdict="holds in the spec/build"):
    return {"id": oid, "pages": pages, "observation": "x", "verdict": verdict, "reason": "y", "fields_read": []}


def test_report_reasons_and_not_applicable_mismatches(synthetic_root):
    pages = S.draw(census_rows())
    road = [p for p in pages if p.row["rule4"]["status"] in ("hit", "not_hit")]
    other = [p for p in pages if p.row["family"] == "other"]
    tables = [p for p in pages if K.rule_q2(p.row)["table_in_range"] is not None]
    answers = {p.page: list(truthful(p)) for p in pages}
    flip = {"是": "否", "否": "是"}
    answers[road[0].page][0] = flip[answers[road[0].page][0]]
    answers[road[1].page][0] = "不适用"
    answers[other[0].page][0] = "否"
    answers[tables[0].page][1] = flip[answers[tables[0].page][1]]
    answers[pages[0].page][2:] = ["是", "a note"]
    root = report_root(synthetic_root, sheet(sorted(answers.items())), [obs("O1", [pages[0].page])])
    doc = R.build(root)
    (d1,) = doc["q1_vs_rule4"]["disagreements"]
    hit = road[0].row["rule4"]["status"] == "hit"
    assert d1["why"].startswith("rule 4 is hit" if hit else "rule 4 is not hit")
    assert ("entirely within" if hit else "not entirely within") in d1["why"] and "[-1.8, 5.4]" in d1["why"]
    assert "half width 0.95 m" in d1["why"]
    (d2,) = doc["q2_vs_rule5_table"]["disagreements"]
    assert "0.08 m, outside" in d2["why"] or "0.74 m, inside" in d2["why"]
    m1 = doc["not_applicable_mismatch"]["q1"]
    assert [x["page"] for x in m1["author_not_applicable_rule_has_result"]] == [road[1].page]
    assert [(x["page"], x["answer"]) for x in m1["author_yes_no_rule_has_no_result"]] == [(other[0].page, "no")]
    assert doc["not_applicable_mismatch"]["q2"] == {"author_not_applicable_rule_has_result": [],
                                                    "author_yes_no_rule_has_no_result": []}
    assert doc["rater"]["who"].endswith("not an independent expert")
    assert doc["q3"]["observations"][0]["id"] == "O1"
    assert doc["inputs"]["sheet"] == R.SHEET


@pytest.mark.parametrize("observations, message", [
    ([], "no observation covers"),
    ([obs("O1", [1]), obs("O2", [1, 2])], "has no question 3 note"),
    ([obs("O1", [1]), obs("O1", [1])], "id appears twice"),
    ([obs("O1", [1], verdict="maybe")], "verdict not one of"),
    ([{**obs("O1", [1]), "per_page": {"2": "not checked"}}], "both verdict and per_page"),
    ([obs("O1", [1]), obs("O2", [])], "no pages"),
])
def test_report_refuses_observations_that_do_not_fit_the_notes(observations, message):
    with pytest.raises(R.ReportError, match=message):
        R.check_observations({"observations": observations}, {1: "a note"})


def test_committed_sheet_is_the_one_received():
    raw = (REPO / R.SHEET).read_bytes()
    assert hashlib.sha256(raw).hexdigest().startswith("361d62f60be9e9ff")
    assert len(K.read_sheet(K.decode(raw)[0], 30)) == 30


def test_committed_author_check():
    doc = json.loads((REPO / R.OUTPUT).read_text(encoding="utf-8"))
    census_raw = (REPO / S.CENSUS).read_bytes()
    assert doc["inputs"]["census_sha256"] == hashlib.sha256(census_raw).hexdigest()
    assert doc["inputs"]["sheet_sha256"] == hashlib.sha256((REPO / R.SHEET).read_bytes()).hexdigest()
    assert doc["form"]["answer_sheet_sha256"] == hashlib.sha256((PACK / B.CSV_FILE).read_bytes()).hexdigest()
    assert doc["form"]["versions"][-1]["html_sha256"] == hashlib.sha256((PACK / B.HTML_FILE).read_bytes()).hexdigest()
    for q in ("q1_vs_rule4", "q2_vs_rule5_table"):
        assert doc[q]["compared"] == doc[q]["agree"] + doc[q]["disagree"]
        assert all(d["why"] for d in doc[q]["disagreements"])
    noted = {n["page"] for n in doc["q3"]["notes"] if n["note"]}
    assert set().union(*(o["pages"] for o in doc["q3"]["observations"])) == noted
    manifest = json.loads((REPO / R.MANIFEST).read_text(encoding="utf-8"))["files"][R.OUTPUT]
    assert manifest["sha256"] == hashlib.sha256((REPO / R.OUTPUT).read_bytes()).hexdigest()


def test_author_check_is_fresh():
    assert R.main(["--check"]) == 0


def test_report_leaves_the_score_unchanged():
    doc = R.build(REPO)
    scored = K.run((REPO / R.SHEET).read_bytes(), REPO)
    assert doc["inputs"].pop("score_schema") == scored.pop("schema")
    for key in ("sheet", "scorer", "observations", "observations_sha256"):
        doc["inputs"].pop(key)
    for q in ("q1_vs_rule4", "q2_vs_rule5_table"):
        for item in doc[q]["disagreements"]:
            item.pop("why")
    obs = doc["q3"].pop("observations"), doc["q3"].pop("observations_note")
    assert obs[0]
    assert {k: doc[k] for k in scored} == scored
