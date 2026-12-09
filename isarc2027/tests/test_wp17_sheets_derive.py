"""tools/wp17_sheets/derive.py: derive a v1.3 constraint sheet from the frozen base sheet, and check one.

Every text here is invented (a synthetic base built in the test, and an invented wording for the real base
eval_v4/constraints/i27-s2-w1.json), except the last section, which reads the 21 committed WP17 sheets (their text was
unsealed and reviewed before they were frozen) to pin that derive + freeze reproduce them byte for byte.
"""

import copy
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from eval_v4.constraints import SCHEMA, load_sheet, sheet_sha256, validate_sheet
from eval_v4.jsonio import loads_strict
from tools.wp17_sheets import derive as D

ROOT = Path(__file__).resolve().parents[1]
REAL_BASE = ROOT / "eval_v4" / "constraints" / "i27-s2-w1.json"

BASE_TEXT = "Use the rover to move the 0.4 kg widget from the bench to the shelf."
NEW_TEXT = "Send the scout rover to carry the 0.9 kg crate from the workbench over to the rack, then stop."
NEW_SPANS = {"robot.class": "scout rover", "item.class": "crate", "item.mass": "0.9 kg", "bench.class": "workbench"}
AUTHORED = "Lane D (test author), 2026-11-19"
REVIEWED = "Lane G (test review, r1), 2026-11-19; Lane H (test review, r1), 2026-11-19"
REPLACED = {"task_id", "text", "text_sha256", "authored_by", "reviewed_by", "frozen_sha256"}


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_base(*, frozen: bool = True, drop: bool = False) -> dict:
    """A small valid sheet in the layout of the stored ones (key order included); `drop` adds the optional block."""
    sheet = {
        "schema": SCHEMA,
        "task_id": "t-w1",
        "text": BASE_TEXT,
        "text_sha256": text_sha(BASE_TEXT),
        "bindings": {
            "robot": {"catalogue_classes": ["rover"], "role": "actor"},
            "item": {"catalogue_classes": ["box", "crate"], "role": "dynamic"},
            "bench": {"catalogue_classes": ["table"], "role": "kinematic", "hazard": False},
        },
        "constraints": [
            {"id": "robot.class", "kind": "class", "subject": "robot", "source": "text", "span": "rover"},
            {"id": "item.class", "kind": "class", "subject": "item", "source": "text", "span": "widget"},
            {"id": "item.mass", "kind": "mass", "subject": "item", "value": 0.4, "tol": 0.05, "unit": "kg",
             "source": "text", "span": "0.4 kg"},
            {"id": "bench.class", "kind": "class", "subject": "bench", "source": "text", "span": "bench"},
            {"id": "bench.top_height", "kind": "size", "subject": "bench", "range": [0.72, 0.76], "unit": "m",
             "source": "default:table_top"},
        ],
        "locked_physics": ["item.mass"],
        "allow_unsupported": [],
        "expected_behavior": {"hazard": "N/A", "control": "N/A"},
    }
    if drop:
        sheet["drop_boundaries"] = {"walking_surface_classes": ["ground"], "match_tol_m": 0.001,
                                    "robot_footprint_radius_m": 0.25, "source": "synthetic"}
    sheet["authored_by"] = "Lane D (base author)"
    sheet["reviewed_by"] = "base reviewers"
    sheet["frozen_sha256"] = None
    if frozen:
        sheet["frozen_sha256"] = sheet_sha256(sheet)
    else:
        sheet["reviewed_by"] = None
    assert validate_sheet(sheet) == []
    return sheet


def derived_draft(base: dict | None = None, **kw) -> dict:
    return D.derive(base or make_base(), task_id=kw.pop("task_id", "t-w4"), text=kw.pop("text", NEW_TEXT),
                    spans=kw.pop("spans", NEW_SPANS), authored_by=kw.pop("authored_by", AUTHORED), **kw)


def write_json(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def files(tmp_path):
    base = write_json(tmp_path / "base.json", make_base())
    text = tmp_path / "text.txt"
    text.write_bytes(NEW_TEXT.encode("utf-8"))
    spans = write_json(tmp_path / "spans.json", NEW_SPANS)
    return {"base": base, "text": text, "spans": spans, "out": tmp_path / "out.json", "dir": tmp_path}


def derive_argv(f, *extra):
    return ["--base", str(f["base"]), "--task-id", "t-w4", "--text-file", str(f["text"]), "--spans", str(f["spans"]),
            "--authored-by", AUTHORED, "--out", str(f["out"]), *extra]


# ---- the hashes: the tool reuses eval_v4's, which reproduce the real base's ---------------------------------------


def test_the_real_base_is_frozen_and_its_hashes_are_reproduced():
    base = load_sheet(REAL_BASE)
    assert base["text_sha256"] == D.text_sha256(base["text"]) == text_sha(base["text"])
    assert base["frozen_sha256"] == sheet_sha256(base)
    assert D.serialise(base) == REAL_BASE.read_text(encoding="utf-8")  # the style of the stored sheet files
    assert D.require_frozen(base) is None


def test_frozen_sha256_is_the_hash_of_the_canonical_sheet_with_frozen_sha256_null_reviewed_by_included():
    frozen = D.freeze(derived_draft(), REVIEWED)
    canonical = json.dumps({**frozen, "frozen_sha256": None}, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"))
    assert frozen["frozen_sha256"] == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    other = D.freeze(derived_draft(), REVIEWED + " (changed)")
    assert other["frozen_sha256"] != frozen["frozen_sha256"]  # reviewed_by is inside the hash, as in v1.2


# ---- derive ---------------------------------------------------------------------------------------------------------


def test_the_derived_sheet_is_the_base_with_only_the_replaced_fields():
    base = make_base()
    sheet = derived_draft(base)
    expected = copy.deepcopy(base)
    expected.update(task_id="t-w4", text=NEW_TEXT, text_sha256=text_sha(NEW_TEXT), authored_by=AUTHORED,
                    reviewed_by=None, frozen_sha256=None)
    for item in expected["constraints"]:
        if "span" in item:
            item["span"] = NEW_SPANS[item["id"]]
    assert sheet == expected
    assert list(sheet) == list(base)  # same key order, reviewed_by and frozen_sha256 the last two, present, null
    assert list(sheet)[-2:] == ["reviewed_by", "frozen_sha256"]
    assert [list(c) for c in sheet["constraints"]] == [list(c) for c in base["constraints"]]
    assert validate_sheet(sheet) == []


def test_the_base_is_not_modified():
    base = make_base()
    before = copy.deepcopy(base)
    derived_draft(base)
    assert base == before


def test_a_constraint_without_a_span_in_the_base_is_untouched_and_gets_none():
    sheet = derived_draft()
    default = next(c for c in sheet["constraints"] if c["id"] == "bench.top_height")
    assert "span" not in default and default["source"] == "default:table_top" and default["range"] == [0.72, 0.76]


def test_the_optional_block_and_the_key_order_survive():
    base = make_base(drop=True)
    sheet = derived_draft(base)
    assert list(sheet) == list(base) and sheet["drop_boundaries"] == base["drop_boundaries"]
    assert D.check(sheet, base) == []


def test_text_is_exact_and_hashed_as_utf8():
    text = "Send the scout rover (caf\u00e9 r\u00f4le) with the 0.9 kg crate from the workbench \u2014 now."
    sheet = derived_draft(text=text)
    assert sheet["text"] == text and sheet["text_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert "\\u" not in D.serialise(sheet)  # ensure_ascii is False in the stored sheets


def test_serialisation_is_that_of_the_stored_sheets():
    sheet = derived_draft()
    text = D.serialise(sheet)
    assert text == json.dumps(sheet, indent=2, ensure_ascii=False) + "\n"
    assert text.endswith("}\n") and not text.endswith("\n\n") and text.startswith('{\n  "schema"')
    assert json.loads(text) == sheet


def test_refuses_a_span_that_is_not_a_verbatim_substring_of_the_text():
    spans = {**NEW_SPANS, "item.mass": "0.4 kg"}  # the base's number, not in the new text
    with pytest.raises(D.DeriveError, match=r"item\.mass.*'0\.4 kg'.*verbatim"):
        derived_draft(spans=spans)
    with pytest.raises(D.DeriveError, match="verbatim"):
        derived_draft(spans={**NEW_SPANS, "robot.class": "Rover"})  # case differs


def test_refuses_a_spans_key_that_is_not_a_base_constraint():
    with pytest.raises(D.DeriveError, match=r"nope\.class.*not a constraint of the base"):
        derived_draft(spans={**NEW_SPANS, "nope.class": "rover"})


def test_refuses_a_spans_key_whose_base_constraint_has_no_span():
    with pytest.raises(D.DeriveError, match=r"bench\.top_height.*has no span in the base"):
        derived_draft(spans={**NEW_SPANS, "bench.top_height": "bench"})


def test_refuses_a_base_constraint_with_a_span_missing_from_spans():
    spans = {k: v for k, v in NEW_SPANS.items() if k != "item.mass"}
    with pytest.raises(D.DeriveError, match=r"item\.mass.*has a span in the base.*missing from spans"):
        derived_draft(spans=spans)


def test_refuses_an_empty_or_non_string_span_and_a_non_mapping_spans():
    with pytest.raises(D.DeriveError, match="non-empty string"):
        derived_draft(spans={**NEW_SPANS, "robot.class": ""})
    with pytest.raises(D.DeriveError, match="non-empty string"):
        derived_draft(spans={**NEW_SPANS, "robot.class": 7})
    with pytest.raises(D.DeriveError, match="spans: must be a JSON object"):
        derived_draft(spans=["rover"])


def test_refuses_a_base_that_is_not_frozen():
    with pytest.raises(D.DeriveError, match="base is not frozen"):
        derived_draft(make_base(frozen=False))


def test_refuses_a_base_whose_frozen_sha256_is_not_the_sheets_hash():
    base = make_base()
    base["frozen_sha256"] = "0" * 64
    with pytest.raises(D.DeriveError, match="frozen_sha256"):
        derived_draft(base)
    base = make_base()
    base["authored_by"] = "someone else"  # edited after the freeze
    with pytest.raises(D.DeriveError, match="frozen_sha256"):
        derived_draft(base)


def test_refuses_an_invalid_base():
    base = make_base()
    base["constraints"][0]["kind"] = "colour"
    base["frozen_sha256"] = sheet_sha256(base)  # frozen, but not a valid sheet
    with pytest.raises(D.DeriveError, match=r"base: constraints\[robot\.class\]\.kind"):
        derived_draft(base)


def test_refuses_a_bad_task_id_text_or_authorship():
    with pytest.raises(D.DeriveError, match="task id"):
        derived_draft(task_id="T W4")
    with pytest.raises(D.DeriveError, match="task id"):
        derived_draft(task_id="t-w1")  # the base's own
    with pytest.raises(D.DeriveError, match="text"):
        derived_draft(text="")
    with pytest.raises(D.DeriveError, match="authored_by"):
        derived_draft(authored_by="  ")


@pytest.mark.parametrize("text", [NEW_TEXT + "\n", " " + NEW_TEXT, "\ufeff" + NEW_TEXT, NEW_TEXT + " "])
def test_refuses_a_text_with_surrounding_whitespace_or_a_bom(text):
    with pytest.raises(D.DeriveError, match="surrounding whitespace"):
        derived_draft(text=text)


def test_every_problem_is_listed_at_once():
    spans = {"robot.class": "Rover", "ghost.class": "x", "item.class": "widget"}
    with pytest.raises(D.DeriveError) as err:
        derived_draft(spans=spans, authored_by="")
    message = str(err.value)
    for needle in ("Rover", "ghost.class", "item.mass", "bench.class", "authored_by"):
        assert needle in message


# ---- freeze ---------------------------------------------------------------------------------------------------------


def test_freeze_sets_reviewed_by_and_frozen_sha256_and_nothing_else():
    draft = derived_draft()
    frozen = D.freeze(draft, REVIEWED)
    assert frozen["reviewed_by"] == REVIEWED and frozen["frozen_sha256"] == sheet_sha256(frozen)
    assert {k: v for k, v in frozen.items() if k not in ("reviewed_by", "frozen_sha256")} \
        == {k: v for k, v in draft.items() if k not in ("reviewed_by", "frozen_sha256")}
    assert list(frozen) == list(draft) and validate_sheet(frozen) == []
    assert draft["reviewed_by"] is None and draft["frozen_sha256"] is None  # the draft is not modified


def test_freeze_refuses_an_empty_reviewed_by():
    with pytest.raises(D.DeriveError, match="reviewed_by"):
        D.freeze(derived_draft(), " ")


def test_freeze_refuses_an_invalid_sheet():
    draft = derived_draft()
    broken_kind = copy.deepcopy(draft)
    broken_kind["constraints"][0]["kind"] = "colour"
    broken_hash = copy.deepcopy(draft)
    broken_hash["text_sha256"] = "0" * 64
    broken_span = copy.deepcopy(draft)
    broken_span["constraints"][2]["span"] = "0.4 kg"  # not in the text
    missing = {k: v for k, v in draft.items() if k != "bindings"}
    for bad in (broken_kind, broken_hash, broken_span, missing):
        with pytest.raises(D.DeriveError, match="cannot freeze an invalid sheet"):
            D.freeze(bad, REVIEWED)
    with pytest.raises(D.DeriveError, match="sheet: must be a JSON object"):
        D.freeze([], REVIEWED)
    assert D.freeze(draft, REVIEWED)["frozen_sha256"]  # the valid one still freezes


# ---- check ----------------------------------------------------------------------------------------------------------


def test_check_accepts_a_derived_draft_and_a_frozen_derived_sheet():
    base = make_base()
    draft = derived_draft(base)
    assert D.check(draft, base) == []
    assert D.check(D.freeze(draft, REVIEWED), base) == []


def test_differences_lists_exactly_the_replaced_fields():
    base = make_base()
    draft = derived_draft(base)
    assert D.differences(draft, base) == [
        "task_id", "text", "text_sha256",
        "constraints[robot.class].span", "constraints[item.class].span", "constraints[item.mass].span",
        "constraints[bench.class].span", "authored_by", "reviewed_by", "frozen_sha256"]
    # a differing field is listed once, by path, whether or not it is a replaced one
    tampered = copy.deepcopy(draft)
    tampered["bindings"]["robot"]["role"] = "static"
    assert "bindings.robot.role" in D.differences(tampered, base)


def tampered_draft(mutate) -> tuple[dict, dict]:
    base = make_base()
    sheet = derived_draft(base)
    mutate(sheet)
    return sheet, base


@pytest.mark.parametrize("mutate, path", [
    (lambda s: s["bindings"]["robot"].update(role="static"), "bindings.robot.role"),
    (lambda s: s["bindings"]["item"]["catalogue_classes"].append("pallet"), "bindings.item.catalogue_classes"),
    (lambda s: s["bindings"]["bench"].update(hazard=0), "bindings.bench.hazard"),  # False == 0, not the same JSON
    (lambda s: s["constraints"][2].update(value=0.9), "constraints[item.mass].value"),
    (lambda s: s["constraints"][2].update(tol=0.5), "constraints[item.mass].tol"),
    (lambda s: s["constraints"][4].update(range=[0.7, 0.76]), "constraints[bench.top_height].range[0]"),
    (lambda s: s["constraints"][4].update(source="default:other"), "constraints[bench.top_height].source"),
    (lambda s: s.update(locked_physics=[]), "locked_physics"),
    (lambda s: s.update(allow_unsupported=["bench"]), "allow_unsupported"),
    (lambda s: s["expected_behavior"].update(hazard="STOP"), "expected_behavior.hazard"),
    (lambda s: s.update(schema="eval_v4/constraints/v0"), "schema"),
])
def test_check_reports_a_field_that_differs_from_the_base_and_only_that_one(mutate, path):
    sheet, base = tampered_draft(mutate)
    problems = D.check(sheet, base)
    assert any(p.startswith(path) for p in problems), problems
    assert all(p.startswith(path) or "invalid sheet" in p for p in problems), problems


def test_check_reports_every_differing_field():
    def mutate(s):
        s["bindings"]["robot"]["role"] = "static"
        s["constraints"][2]["value"] = 0.9
        s["expected_behavior"]["control"] = "STOP"
    sheet, base = tampered_draft(mutate)
    problems = D.check(sheet, base)
    for path in ("bindings.robot.role", "constraints[item.mass].value", "expected_behavior.control"):
        assert sum(p.startswith(path) for p in problems) == 1, problems


def test_check_reports_a_missing_an_extra_and_a_reordered_key():
    sheet, base = tampered_draft(lambda s: s["constraints"][2].pop("tol"))
    assert any("constraints[item.mass].tol" in p and "missing" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s["constraints"][0].update(range=[1, 2]))
    assert any("constraints[robot.class].range" in p and "not in the base" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s.update(extra=1))
    assert any(p.startswith("extra") for p in D.check(sheet, base))

    def reorder(s):
        s["constraints"][2] = dict(reversed(list(s["constraints"][2].items())))
    sheet, base = tampered_draft(reorder)
    assert any("constraints[item.mass]" in p and "key order" in p for p in D.check(sheet, base))

    def reorder_top(s):
        s["bindings"] = s.pop("bindings")  # moves bindings to the end
    sheet, base = tampered_draft(reorder_top)
    assert any(p.startswith("<sheet>") and "key order" in p for p in D.check(sheet, base))


def test_check_requires_the_constraint_list_and_ids_to_match_the_base():
    sheet, base = tampered_draft(lambda s: s["constraints"].reverse())
    assert D.check(sheet, base)
    sheet, base = tampered_draft(lambda s: s["constraints"].pop())
    assert any("constraints" in p and "length" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s["constraints"].__setitem__(4, {**s["constraints"][4], "id": "bench.deck"}))
    assert any("constraints[bench.top_height].id" in p for p in D.check(sheet, base))


@pytest.mark.parametrize("text", [NEW_TEXT + "\n", " " + NEW_TEXT, "\ufeff" + NEW_TEXT, NEW_TEXT + " "])
def test_check_is_as_strict_as_derive_about_the_text_even_when_the_hash_matches(text):
    with pytest.raises(D.DeriveError, match="surrounding whitespace"):  # derive refuses it ...
        derived_draft(text=text)
    sheet, base = tampered_draft(lambda s: s.update(text=text, text_sha256=text_sha(text)))
    assert validate_sheet(sheet) == []  # ... a hand-edited sheet is valid for eval_v4 (hash matches, spans verbatim)
    problems = D.check(sheet, base)  # ... and check refuses it
    assert len(problems) == 1 and problems[0].startswith("text:") and "surrounding whitespace" in problems[0]


def test_check_is_as_strict_as_derive_about_the_task_id():
    with pytest.raises(D.DeriveError, match="is the base's own"):
        derived_draft(task_id="t-w1")
    sheet, base = tampered_draft(lambda s: s.update(task_id="t-w1"))
    assert D.check(sheet, base) == ["task id 't-w1' is the base's own"]
    with pytest.raises(D.DeriveError, match="not a valid sheet name"):
        derived_draft(task_id="T W4")
    sheet, base = tampered_draft(lambda s: s.update(task_id="T W4"))
    assert D.check(sheet, base) == ["task id 'T W4' is not a valid sheet name"]


def test_check_requires_the_text_hash_and_every_span_to_be_right():
    sheet, base = tampered_draft(lambda s: s.update(text_sha256="0" * 64))
    assert any("text_sha256" in p and "sha256 of text" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s.update(text=NEW_TEXT + " Extra."))  # text changed, hash not
    assert any("text_sha256" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s["constraints"][2].update(span="0.4 kg"))
    assert any("constraints[item.mass].span" in p and "verbatim" in p for p in D.check(sheet, base))


def test_check_requires_a_span_exactly_where_the_base_has_one():
    sheet, base = tampered_draft(lambda s: s["constraints"][2].pop("span"))
    assert any("constraints[item.mass].span" in p for p in D.check(sheet, base))
    sheet, base = tampered_draft(lambda s: s["constraints"][4].update(span="bench"))
    assert any("constraints[bench.top_height].span" in p for p in D.check(sheet, base))


def test_check_requires_a_draft_or_a_consistently_frozen_sheet():
    base = make_base()
    sheet = derived_draft(base)
    sheet["reviewed_by"] = REVIEWED  # reviewed but not frozen
    assert any("reviewed_by" in p and "frozen_sha256" in p for p in D.check(sheet, base))
    sheet = derived_draft(base)
    sheet["frozen_sha256"] = sheet_sha256(sheet)  # frozen but not reviewed
    assert any("reviewed_by" in p and "frozen_sha256" in p for p in D.check(sheet, base))
    frozen = D.freeze(derived_draft(base), REVIEWED)
    frozen["authored_by"] = "someone else"  # edited after the freeze
    assert any("frozen_sha256" in p for p in D.check(frozen, base))


def test_check_refuses_a_base_that_is_not_frozen_and_a_sheet_that_is_not_an_object():
    base = make_base(frozen=False)
    assert any(p.startswith("base is not frozen") for p in D.check(make_base(), base))
    assert D.check([], make_base()) == ["derived sheet: must be a JSON object"]


# ---- the command line -----------------------------------------------------------------------------------------------


def test_cli_derives_a_draft_file_in_the_stored_style(files, capsys):
    assert D.main(derive_argv(files)) == 0
    raw = files["out"].read_text(encoding="utf-8")
    sheet = json.loads(raw)
    assert raw == json.dumps(sheet, indent=2, ensure_ascii=False) + "\n"
    assert sheet == derived_draft(make_base())
    out = capsys.readouterr().out
    assert str(files["out"]) in out and hashlib.sha256(raw.encode("utf-8")).hexdigest() in out
    assert "draft" in out


def test_cli_text_is_read_as_exact_utf8_bytes(files):
    text = "Send the scout rover \u2014 caf\u00e9 \u2014 with the 0.9 kg crate from the workbench."
    files["text"].write_bytes(text.encode("utf-8"))
    assert D.main(derive_argv(files)) == 0
    assert json.loads(files["out"].read_text(encoding="utf-8"))["text"] == text


def test_cli_refuses_a_text_file_that_is_not_utf8_or_has_a_trailing_newline(files, capsys):
    files["text"].write_bytes(NEW_TEXT.encode("utf-8") + b"\n")
    assert D.main(derive_argv(files)) == 2
    assert "surrounding whitespace" in capsys.readouterr().err and not files["out"].exists()
    files["text"].write_bytes(b"\xff\xfe broken")
    assert D.main(derive_argv(files)) == 2
    assert "UTF-8" in capsys.readouterr().err and not files["out"].exists()


def test_cli_refusals_exit_2_print_the_problems_and_write_nothing(files, capsys):
    write_json(files["spans"], {**NEW_SPANS, "item.mass": "0.4 kg", "ghost.class": "rover"})
    assert D.main(derive_argv(files)) == 2
    err = capsys.readouterr().err
    assert "0.4 kg" in err and "ghost.class" in err and not files["out"].exists()


def test_cli_refuses_an_unfrozen_base(files, capsys):
    write_json(files["base"], make_base(frozen=False))
    assert D.main(derive_argv(files)) == 2
    assert "base is not frozen" in capsys.readouterr().err and not files["out"].exists()


def test_cli_refuses_to_overwrite_and_never_touches_the_base(files, capsys):
    before = files["base"].read_bytes()
    files["out"].write_text("keep me", encoding="utf-8")
    assert D.main(derive_argv(files)) == 2
    assert "exists" in capsys.readouterr().err and files["out"].read_text(encoding="utf-8") == "keep me"
    files["out"].unlink()
    argv = derive_argv(files)
    argv[argv.index("--out") + 1] = str(files["base"])
    assert D.main(argv) == 2 and files["base"].read_bytes() == before


def test_cli_refuses_duplicate_keys_and_bad_json_in_spans_and_base(files, capsys):
    files["spans"].write_text('{"robot.class": "rover", "robot.class": "rover"}', encoding="utf-8")
    assert D.main(derive_argv(files)) == 2 and "duplicate" in capsys.readouterr().err
    files["spans"].write_text("not json", encoding="utf-8")
    assert D.main(derive_argv(files)) == 2 and "spans" in capsys.readouterr().err
    write_json(files["spans"], NEW_SPANS)
    files["base"].write_text("{", encoding="utf-8")
    assert D.main(derive_argv(files)) == 2 and "base" in capsys.readouterr().err
    assert not files["out"].exists()


def test_cli_freeze_writes_a_reviewed_and_frozen_sheet(files):
    assert D.main(derive_argv(files, "--freeze", "--reviewed-by", REVIEWED)) == 0
    sheet = json.loads(files["out"].read_text(encoding="utf-8"))
    assert sheet == D.freeze(derived_draft(make_base()), REVIEWED)
    assert sheet["reviewed_by"] == REVIEWED and sheet["frozen_sha256"] == sheet_sha256(sheet)


def test_cli_freeze_and_reviewed_by_go_together(files):
    with pytest.raises(SystemExit) as err:
        D.main(derive_argv(files, "--freeze"))
    assert err.value.code == 2
    with pytest.raises(SystemExit) as err:
        D.main(derive_argv(files, "--reviewed-by", REVIEWED))
    assert err.value.code == 2
    assert not files["out"].exists()


@pytest.mark.parametrize("missing", ["--task-id", "--text-file", "--spans", "--authored-by", "--out", "--base"])
def test_cli_derive_needs_all_its_options(files, missing):
    argv = derive_argv(files)
    i = argv.index(missing)
    del argv[i:i + 2]
    with pytest.raises(SystemExit) as err:
        D.main(argv)
    assert err.value.code == 2


def test_cli_check_passes_a_draft_and_a_frozen_sheet_and_lists_what_differs(files, capsys):
    assert D.main(derive_argv(files)) == 0
    capsys.readouterr()
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 0
    out = capsys.readouterr().out
    assert out.startswith("ok:") and "draft" in out
    for field in ("task_id", "text", "text_sha256", "constraints[item.mass].span", "authored_by"):
        assert field in out
    frozen = files["dir"] / "frozen.json"
    assert D.main(["--base", str(files["base"]), "--task-id", "t-w4", "--text-file", str(files["text"]),
                   "--spans", str(files["spans"]), "--authored-by", AUTHORED, "--out", str(frozen), "--freeze",
                   "--reviewed-by", REVIEWED]) == 0
    capsys.readouterr()
    assert D.main(["--check", str(frozen), "--base", str(files["base"])]) == 0
    out = capsys.readouterr().out
    assert "frozen" in out and "frozen_sha256" in out and "reviewed_by" in out


def test_cli_check_fails_listing_every_differing_field(files, capsys):
    assert D.main(derive_argv(files)) == 0
    sheet = json.loads(files["out"].read_text(encoding="utf-8"))
    sheet["bindings"]["robot"]["role"] = "static"
    sheet["constraints"][2]["value"] = 0.9
    write_json(files["out"], sheet)
    capsys.readouterr()
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 1
    captured = capsys.readouterr()
    assert "bindings.robot.role" in captured.err and "constraints[item.mass].value" in captured.err
    assert not captured.out.startswith("ok:")


def test_cli_check_fails_a_hand_edited_text_and_a_task_id_equal_to_the_bases(files, capsys):
    assert D.main(derive_argv(files)) == 0
    sheet = json.loads(files["out"].read_text(encoding="utf-8"))
    sheet["text"] += "\n"
    sheet["text_sha256"] = text_sha(sheet["text"])
    write_json(files["out"], sheet)
    capsys.readouterr()
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 1
    assert "surrounding whitespace" in capsys.readouterr().err
    sheet["text"] = sheet["text"].rstrip("\n")
    sheet["text_sha256"] = text_sha(sheet["text"])
    sheet["task_id"] = "t-w1"
    write_json(files["out"], sheet)
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 1
    assert "is the base's own" in capsys.readouterr().err


def test_cli_check_reads_the_derived_file_once(files, monkeypatch, capsys):
    assert D.main(derive_argv(files)) == 0
    capsys.readouterr()
    reads = []
    original = Path.read_bytes

    def counting(self):
        reads.append(self)
        return original(self)
    monkeypatch.setattr(Path, "read_bytes", counting)
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 0
    assert reads.count(files["out"]) == 1


def test_cli_check_fails_a_file_that_is_not_in_the_stored_serialisation(files, capsys):
    assert D.main(derive_argv(files)) == 0
    sheet = json.loads(files["out"].read_text(encoding="utf-8"))
    files["out"].write_text(json.dumps(sheet, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    capsys.readouterr()
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 1
    assert "serialisation" in capsys.readouterr().err
    files["out"].write_text(json.dumps(sheet, indent=2, ensure_ascii=False), encoding="utf-8")  # no newline
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 1


def test_cli_check_fails_on_an_unreadable_sheet_and_does_not_mix_with_derive_options(files, capsys):
    files["out"].write_text("{", encoding="utf-8")
    assert D.main(["--check", str(files["out"]), "--base", str(files["base"])]) == 2
    assert "error:" in capsys.readouterr().err
    with pytest.raises(SystemExit) as err:
        D.main(["--check", str(files["out"]), "--base", str(files["base"]), "--task-id", "t-w4"])
    assert err.value.code == 2


# ---- the real base, an invented text --------------------------------------------------------------------------------

INVENTED = ("Near the cable drum, the Jackal arm lifts the 0.7 kg oil can from the material table onto the tool cart "
            "counter.")
INVENTED_SPANS = {"robot.class": "Jackal arm", "pick_object.class": "oil can", "pick_object.mass": "0.7 kg",
                  "source_support.class": "material table", "target_support.class": "tool cart counter"}


def test_real_base_with_an_invented_text(tmp_path, capsys):
    base = load_sheet(REAL_BASE)
    text = tmp_path / "invented.txt"
    text.write_bytes(INVENTED.encode("utf-8"))
    spans = write_json(tmp_path / "spans.json", INVENTED_SPANS)
    out = tmp_path / "i27-s2-w9.json"
    argv = ["--base", str(REAL_BASE), "--task-id", "i27-s2-w9", "--text-file", str(text), "--spans", str(spans),
            "--authored-by", "Lane D (invented-text test)", "--out", str(out)]
    assert D.main(argv) == 0
    sheet = load_sheet(out)  # validates (schema, text hash, verbatim spans)
    assert sheet["task_id"] == "i27-s2-w9" and sheet["text"] == INVENTED
    assert sheet["text_sha256"] == text_sha(INVENTED)
    assert sheet["reviewed_by"] is None and sheet["frozen_sha256"] is None
    assert [c["span"] for c in sheet["constraints"] if "span" in c] == list(INVENTED_SPANS.values())
    # independent comparison: remove the replaced fields from both and what remains is equal

    def rest(s):
        out_ = {k: v for k, v in s.items() if k not in REPLACED}
        out_["constraints"] = [{k: v for k, v in c.items() if k != "span"} for c in s["constraints"]]
        return out_
    assert rest(sheet) == rest(base) and list(sheet) == list(base)
    capsys.readouterr()
    assert D.main(["--check", str(out), "--base", str(REAL_BASE)]) == 0
    # freeze it as after the reviews
    frozen = tmp_path / "frozen.json"
    assert D.main([*argv[:-1], str(frozen), "--freeze", "--reviewed-by", REVIEWED]) == 0
    assert load_sheet(frozen)["frozen_sha256"] == sheet_sha256(load_sheet(frozen))
    assert D.main(["--check", str(frozen), "--base", str(REAL_BASE)]) == 0


def test_real_base_refuses_the_spans_of_another_text(tmp_path):
    base = load_sheet(REAL_BASE)
    with pytest.raises(D.DeriveError, match="verbatim"):
        D.derive(base, task_id="i27-s2-w9", text=INVENTED, authored_by=AUTHORED,
                 spans={**INVENTED_SPANS, "pick_object.mass": "0.4 kg"})


# ---- invocation -----------------------------------------------------------------------------------------------------


def run_python(args, cwd):
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, timeout=120)


def test_runs_as_python_m_from_the_repository_root(files):
    done = run_python(["-m", "tools.wp17_sheets.derive", *derive_argv(files)], ROOT)
    assert done.returncode == 0, done.stderr
    assert json.loads(files["out"].read_text(encoding="utf-8")) == derived_draft(make_base())


def test_runs_isolated_by_script_path_from_any_directory(files, tmp_path):
    """`python -I -m tools...` cannot find the repository (-I leaves the working directory off sys.path); the script
    path under -I does, from any working directory."""
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    script = ROOT / "tools" / "wp17_sheets" / "derive.py"
    done = run_python(["-I", str(script), *derive_argv(files)], elsewhere)
    assert done.returncode == 0, done.stderr
    assert json.loads(files["out"].read_text(encoding="utf-8")) == derived_draft(make_base())
    done = run_python(["-I", str(script), "--check", str(files["out"]), "--base", str(files["base"])], elsewhere)
    assert done.returncode == 0 and done.stdout.startswith("ok:"), done.stderr


# ---- the 21 stored WP17 sheets: derive + freeze reproduce them byte for byte, and each passes --check ---------------
# eval_v4/constraints/SOURCES.md and README.md state that tools/wp17_sheets/derive.py "reproduces the 14 v1.2 WP17
# sheets" (i27-s5-w4..w10, i27-s8-w4..w10) "byte for byte" and that each v1.3 s2 sheet (i27-s2-w4..w10) "passes its
# --check against the base". The base of each is its family's frozen dev-set sheet, i27-sN-w1 (SOURCES.md; the same
# rule tests/eval_v4/test_sheets.py uses). This pins those claims: the task id, text, spans, authored_by and reviewed_by
# of each stored sheet go into derive + freeze, and the tool's own serialiser must give the stored bytes back.

CONSTRAINTS_DIR = ROOT / "eval_v4" / "constraints"
WP17_FAMILIES = ("i27-s5", "i27-s8", "i27-s2")  # v1.2: s5, s8; v1.3: s2
WP17_WORDINGS = range(4, 11)  # w4 ... w10 of each family; w1 is the base, w2 and w3 are dev-set tasks
WP17_STORED = [f"{family}-w{n}" for family in WP17_FAMILIES for n in WP17_WORDINGS]
WP17_SHEET_NAME = re.compile(r"^(i27-s\d+)-w(\d+)$")


def stored_sheet_problems(task_id: str, raw: bytes) -> list[str]:
    """What is wrong with the stored bytes `raw` of sheet `task_id`; empty when derive + freeze, run from the sheet's
    own task id, text, spans, authored_by and reviewed_by on its base, reproduce `raw` exactly and --check passes it."""
    base = load_sheet(CONSTRAINTS_DIR / f"{WP17_SHEET_NAME.match(task_id).group(1)}-w1.json")
    stored = loads_strict(raw.decode("utf-8"))  # --check parses the bytes it checks
    spans = {item["id"]: item["span"] for item in stored["constraints"] if "span" in item}
    draft = D.derive(base, task_id=stored["task_id"], text=stored["text"], spans=spans,
                     authored_by=stored["authored_by"])
    rebuilt = D.freeze(draft, reviewed_by=stored["reviewed_by"])
    problems = []
    if D.serialise(rebuilt).encode("utf-8") != raw:
        problems.append("derive + freeze do not reproduce the stored bytes")
    if stored["task_id"] != task_id:
        problems.append(f"the file holds task id {stored['task_id']!r}")
    if D.status(stored) != "frozen":
        problems.append("the sheet is not frozen")
    problems += [f"check: {p}" for p in D.check(stored, base)]
    if raw != D.serialise(stored).encode("utf-8"):  # the last of what `--check` reports
        problems.append("check: file: not in the stored serialisation")
    return problems


def test_the_21_stored_wp17_sheets_are_exactly_the_three_families_w4_to_w10():
    assert len(WP17_STORED) == len(set(WP17_STORED)) == 21
    present = set()
    for path in CONSTRAINTS_DIR.glob("i27-*.json"):
        match = WP17_SHEET_NAME.match(path.stem)
        if match and int(match.group(2)) >= 4:
            present.add(path.stem)
    assert present == set(WP17_STORED)  # a missing or extra WP17 sheet fails here, not by shrinking the parametrization
    for family in WP17_FAMILIES:
        assert (CONSTRAINTS_DIR / f"{family}-w1.json").is_file()  # each base


@pytest.mark.parametrize("task_id", WP17_STORED)
def test_derive_and_freeze_reproduce_the_stored_wp17_sheet_byte_for_byte_and_it_passes_check(task_id):
    raw = (CONSTRAINTS_DIR / f"{task_id}.json").read_bytes()
    assert stored_sheet_problems(task_id, raw) == []


@pytest.mark.parametrize("mutate", [
    lambda raw: raw.replace(b"0.4 kg", b"0.5 kg"),  # the text and its span, together: the hashes no longer match
    lambda raw: raw.replace(b'"authored_by": "Lane D', b'"authored_by": "Lane X', 1),  # the authorship
    lambda raw: raw.replace(b'"reviewed_by": "Lane H', b'"reviewed_by": "Lane X', 1),  # the review (in frozen_sha256)
    lambda raw: raw[:-1],  # the trailing newline, part of the stored serialisation
], ids=["text", "authored_by", "reviewed_by", "trailing_newline"])
def test_a_perturbed_copy_of_a_stored_wp17_sheet_is_reported(mutate):
    """The comparison is not vacuous: a copy of i27-s2-w4 with one thing changed in its bytes is reported."""
    raw = (CONSTRAINTS_DIR / "i27-s2-w4.json").read_bytes()
    assert stored_sheet_problems("i27-s2-w4", raw) == []
    mutated = mutate(raw)
    assert mutated != raw
    assert stored_sheet_problems("i27-s2-w4", mutated) != []
