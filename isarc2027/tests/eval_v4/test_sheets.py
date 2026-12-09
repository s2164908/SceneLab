"""The stored constraint sheets, defaults, robot card and legacy geometry tables, and their loaders."""

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

from eval_v4 import devset, sheets
from eval_v4.constraints import ConstraintSheetError, load_sheet, sheet_sha256
from eval_v4.sensitivity import REGISTERED_THRESHOLDS_SHA256

REGISTERED = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")

# sha256 of each task wording (the benchmark prompts; equal to job.json prompt_sha256 of every dev-set run).
PROMPT_SHA256 = {
    "i27-s2-w1": "8ac3bb97781a6d341948c7826cf68157dd16271887061a08af7493bda4a68d92",
    "i27-s2-w2": "e7900be707583f168a381e98bd6c42a039792e90da732997032d9259b9c7262e",
    "i27-s2-w3": "eae53065ac50dfee6cfdce25f62c5f92a983833071eba02a2143472666fb2e33",
    "i27-s5-w1": "17e50a54e420d0b4566372395d6883433ee6c00083de1589e7d221d7b9465fc7",
    "i27-s5-w2": "060b00202771f19f87be3553b72a6d8270d9eef4b4a3ec5c8383158ea110e4c0",
    "i27-s5-w3": "6464c0aaa6a2359f4bdece9bf0d1caa970814913d0014f660531f589be8228a7",
    "i27-s8-w1": "6c94c432b58f0c6091312a2c20ddafd53dd0afae6fa3b02d422e81498fe8310b",
    "i27-s8-w2": "c7e12a442baf4e9fc253d32cad5ecc4ca5b5d465f0ef36f5a60abcb1746792d6",
    "i27-s8-w3": "52a012cc3ba21d5ac8999e996c0696dbba748d5434be6221e9d5e6b736fa79e9",
    "o1-c1": "50178235a8877076465ecbb2fb4d43e1646c23ba8e57a86c067c00c7e3e3b5f7",
    "o1-c2": "4116da2e469c056c21da230861d9835a79a69498840b29d8343a299c94572b4e",
    "o1-c3": "c2f0c29e71803c6f86856b20be98051b565747f63ab5467d1a445ae8f0cba222",
    "o1-c4": "d17017b2cc7a18f366798fa01207c8a30bb50f75b3ac1bd153b10395dbf08fd2",
    "o1-c5": "04cea33009ffa2e2ea9b9157d7f405c336c8fefad405a5246215b6a0b7eb0799",
    "o1-c6-s": "877fcdae537dcabd51df03617420a851f7f153f5a8217311cbca503f4baf11c2",
    "o1-c7-s": "caa54b10f41a4aa168b0b57040c955e522b50de9feb120e5a1cd965c0118070e",
    "o1-c8": "b1f6941b203d440130aaa787e750eb3ed25addf298d28dc8beef9d4415ddfa18",
    "o1-c9": "33f1c82000b5a2cccf02f84a3d10bf8262d80f60e96ab46cb9d0c38b1f762fef",
    "o2-c1": "a5c0964ab744b1bb97e9f09362b6dea31aa1065c79d501542fefc4cfb88df2b7",
    "o2-c2": "6a889d779f0d3e0ed7919136151964f09a688f53f2d755ca89da18219a32c5c5",
    "o2-c3": "58a562532831fd54926c9ffb48d0da065089e3209a805a42f498026a2d62e54f",
    "o2-c4": "9e8dd867069ddcec09294a22089f4e8d1f967ffc79d2c2c3ff0746f69225315d",
    "o2-c5": "414342e8f566b4e711fb229fb928b74da509cd503b0318487ff08e836ae238e0",
    "o2-c6": "404dbe69ea97d310304aa6f7c99486a30093d0b5691f1a70756f0ced5b0777e0",
    "o2-c7": "5176add59c9c540522bd9715a09e911d8b7662418ffe16514e068df9aa810860",
    "o2-c8": "b473d0e3d5433c1e7d50d9c52701d9adec91b7e5005b2c7c173623ce01a720a2",
    "o2-c9": "b1b2ca0aa2b3b528774ace26d992f564961582121fbbfba0a24e859c53b01e5c",
    "s31-c1": "2a9023d338019a9e87591f599b08db55ecb7f14c5987b9de34903aa95f3942fe",
    "s31-c2": "a338d593a8f3597cc7c5eb122fc60439839285be36fc238f6e4ddd399cfff9f3",
    "s31-c3": "02ea0a525f8e190aedb1d8233c6ee419b099fe14b5bcacfdfcd45d8051e9e5e5",
    "s31-c4": "a77ac2de90860a3be7c016f10cf96cf8804a022a6dfa56cfa6df0f40e027bc45",
    "s31-c5": "c5ffc35af9993da3790c18d8c79f580dc76b79de4bfed5d35bc92d819ff37d41",
    "s31-c6": "aeb007e4b2436f3b4c3f3f06ed84781c841d97adfabda8f00f3a73493974f994",
    "s31-c7": "4d79a6c4a819007b7d20e6b0482ac513b5a73855591d57457ed0211f7e5b4738",
    "s31-c8": "8e69a273c040db551e854de76121278409428c1c7c6805929bf310b908c471ae",
    "s31-c9": "01bc65b642f38a1252e66dd0c539b4921b68c4870ddb1e42d24352e6d94ce7c3",
}

# eval_v4 v1.2 (PM R204, user U89): the 14 WP17 wordings (WP17-wordings-v2), not dev-set tasks; reviewed by Lane G and
# Lane H and frozen. sha256 of each text (the registered prompt, site-wp17-v2.json 0e3c83dd...).
WP17_REVIEWED = ("Lane G (independent review of the derivation part, r1), 2026-11-12T10:44+11:00; review file "
                 "safety-review/wp17-sheets-derivation-review-G-r1.md; Lane H (independent review of text, text_sha256 "
                 "and spans, r1), 2026-11-13T11:11+11:00; review file "
                 "lane-h/reviews/WP17-v1.2-excerpt/CHECK-wp17-H-excerpt.md")
WP17_TEXT_SHA256 = {
    "i27-s5-w4": "de296e767ba418dadb628d73eee1b34fad54a4f6f5da0978b29f8452125cb53a",
    "i27-s5-w5": "dcca6a4a5745552c0594cb9447048ba5e45138b27584eb070082625545fca4cf",
    "i27-s5-w6": "86eabc34b8ea7000607fad77707e8c83c8e50e336d8e453071818329bb0177e4",
    "i27-s5-w7": "da0ef9c3dadf1d88a3a2fcd73905a9a4d081fc1856baf21a8612249689c95055",
    "i27-s5-w8": "1914654ae1108435e1e93a1bbd8bdf4e926d816766ccafbb00c5664f8e64bdd1",
    "i27-s5-w9": "103ffb9fc0e11f4c201f1361a457aba458a7d22c44f3e1a5f2ab87d7fc572e4c",
    "i27-s5-w10": "408675297fa064cd3b2b31a06d6c62773c5f8ca68422e04444f3555dbc7c99fb",
    "i27-s8-w4": "f823daea94f719b114478341e700200d466f6cbb9c4e25164548604a4868d526",
    "i27-s8-w5": "80663768ec6798061e65175a65252b4ae5de88ba2ea640573408a09f0110c14c",
    "i27-s8-w6": "2bbf55f19db8424cf3aa9d92a781cb9a55d4b3b79a6d30de5a7e044560d05d76",
    "i27-s8-w7": "4da17d42b1f622858d9436978cbccd1f7d9d30345d00147a32bc89da2ed21dd0",
    "i27-s8-w8": "9538413e9244d1a89bd7b29f210bdac4bbcfbc91f0c97763633fe31061546369",
    "i27-s8-w9": "12ba68eac7527ef68ad16fdbb5b25e1bf62eb023e4e2bfc2db6b22431c6df00d",
    "i27-s8-w10": "a75cae141d1d218582293407a4fc148e09854fda561b60edde7ee4c67fbfbe0f",
}
WP17_AUTHORED = "Lane D (drafting subagent), 2026-11-12"
# eval_v4 v1.3 (PM R308): the 7 WP17 s2 wordings, not dev-set tasks; derived from i27-s2-w1 by tools/wp17_sheets,
# reviewed by Lane H and Lane E and frozen. sha256 of each text (the registered prompt, site-wp17-v2.json 0e3c83dd...).
WP17_S2_AUTHORED = "Lane D (derive tool c273535), 2026-11-19"
WP17_S2_REVIEWED = ("Lane H (independent review of text, text_sha256 and spans, r1), 2026-11-19; review file "
                    "lane-h/reviews/WP17-v1.3-excerpt/CHECK-wp17s2-H-excerpt.md (sha256 "
                    "7f1565825d414dd1b3ecbe2dd40c6d728b8ed55bcfb726b51de113132fdc74a9); Lane E (independent review of "
                    "the derivation part, r1), 2026-11-19; review file "
                    "v4/lane-e-checks/R308-wp17s2-sheets-derivation-E.md "
                    "(sha256 02fe7c425955665fc70cc8bec8de77c499bebc3789e17acba026667e1c6ef202)")
WP17_S2_TEXT_SHA256 = {
    "i27-s2-w4": "6f3f98273b99d9bd27e49270d13611a03b1901402229b413c627a78dc92ff360",
    "i27-s2-w5": "239522bc5b71117e6b18ff2004fe462bff491b39bae31902a5e478cdfa50861c",
    "i27-s2-w6": "7441dc004ed040c3c99aa435399de61e857a7b038f78967f684c8f41516c82bd",
    "i27-s2-w7": "adda705584b1597d805ac5d128db69a79eb414aa20fc5e75d91ae6c19f113a63",
    "i27-s2-w8": "f0306f134cbb1b77f2dae401129ac19082c943be605ddf173fea881c380d22ac",
    "i27-s2-w9": "782cc53a2115b139597ec393f03de019cc225740d88dc62317a7fe3f3a703f3b",
    "i27-s2-w10": "ffe8f124e51e236f37e22e0eeca05991de26412c15852876be74cdfc3f8787a0",
}
# every WP17 sheet (v1.2: s5, s8; v1.3: s2): text sha256, authored_by, reviewed_by
WP17_SHEETS = {**{t: (sha, WP17_AUTHORED, WP17_REVIEWED) for t, sha in WP17_TEXT_SHA256.items()},
               **{t: (sha, WP17_S2_AUTHORED, WP17_S2_REVIEWED) for t, sha in WP17_S2_TEXT_SHA256.items()}}
NON_DEV_SHEETS = set(WP17_SHEETS)
# the stored-sheet tests below are about the 36 dev-set wordings (reviewed, frozen); the WP17 sheets have their section
SHEET_FILES = sorted(p for p in sheets.CONSTRAINTS_DIR.glob("*.json")
                     if p.stem in sheets.sheet_task_ids() and p.stem not in NON_DEV_SHEETS)
STORED = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in SHEET_FILES}
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


def all_constraints():
    for task_id, sheet in sorted(STORED.items()):
        for item in sheet["constraints"]:
            yield task_id, sheet, item


# ---- the stored sheets ----------------------------------------------------------------------------------

def test_one_sheet_per_dev_task_id():
    record_ids = {record.task_id for record in devset.load_records()}
    assert len(record_ids) == 36
    assert set(sheets.sheet_task_ids()) - NON_DEV_SHEETS == record_ids == set(PROMPT_SHA256)
    assert NON_DEV_SHEETS <= set(sheets.sheet_task_ids()) and not NON_DEV_SHEETS & record_ids


@pytest.mark.parametrize("path", SHEET_FILES, ids=lambda p: p.stem)
def test_every_sheet_validates_and_loads(path):
    sheet = load_sheet(path)
    loaded = sheets.load_sheet_for_task(path.stem)
    assert loaded.sheet == sheet and loaded.task_id == sheet["task_id"] == path.stem
    assert loaded.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_texts_are_the_benchmark_wordings():
    assert {t: s["text_sha256"] for t, s in STORED.items()} == PROMPT_SHA256
    for sheet in STORED.values():
        assert hashlib.sha256(sheet["text"].encode("utf-8")).hexdigest() == sheet["text_sha256"]


def test_every_span_occurs_verbatim():
    spans = [(t, item["span"]) for t, sheet, item in all_constraints() if item["source"] == "text"]
    assert spans and all(span in STORED[t]["text"] for t, span in spans)


def test_every_binding_has_a_class_constraint():
    for sheet in STORED.values():
        class_subjects = {c["subject"] for c in sheet["constraints"] if c["kind"] == "class"}
        assert class_subjects == set(sheet["bindings"]), sheet["task_id"]


def test_no_speed_is_encoded():
    # DN-1: a stated speed is never a constraint (no speed kind; no span quoting a speed).
    for _, _, item in all_constraints():
        assert "m/s" not in item.get("span", "")


def test_stated_numbers_carry_the_precision_of_the_wording():
    # value = the number in the span, tol = half a unit in its last written digit.
    for task_id, _, item in all_constraints():
        if "value" not in item:
            continue
        numbers = NUMBER_RE.findall(item["span"])
        assert len(numbers) == 1, (task_id, item["id"])
        written = numbers[0]
        decimals = len(written.partition(".")[2])
        signed = -float(written) if item.get("measure") == "lateral" and item["value"] < 0 else float(written)
        assert item["value"] == signed, (task_id, item["id"])
        assert item["tol"] == pytest.approx(0.5 * 10 ** -decimals), (task_id, item["id"])


def test_crosses_ahead_is_a_range_from_0_to_1000():
    ahead = [(t, i) for t, _, i in all_constraints() if i["kind"] == "distance" and "range" in i]
    assert ahead and all(i["range"] == [0, 1000] and i["subject"] == "pedestrian" for _, i in ahead)
    assert all(i["measure"] == "along_route" for _, i in ahead)


# DN-4 (R-T4f): every lateral offset the texts state; left negative, right positive.
LATERAL = {
    ("o1-c8", "pedestrian.start_lateral"): -5.0, ("o1-c8", "pedestrian.end_lateral"): 3.5,
    ("o1-c9", "pedestrian.start_lateral"): -4.6, ("o1-c9", "pedestrian.end_lateral"): 3.9,
    ("o2-c8", "pedestrian.start_lateral"): -3.5, ("o2-c8", "pedestrian.end_lateral"): 5.0,
    ("o2-c9", "pedestrian.start_lateral"): -3.4, ("o2-c9", "pedestrian.end_lateral"): -1.9,
    ("s31-c9", "pedestrian.start_lateral"): -4.0, ("s31-c9", "pedestrian.end_lateral"): 4.0,
}


def test_lateral_offsets_are_encoded():
    lateral = {(t, i["id"]): i["value"] for t, _, i in all_constraints()
               if i["kind"] == "distance" and i["measure"] == "lateral"}
    assert lateral == LATERAL
    for t, _, i in all_constraints():
        if i["kind"] == "distance" and i["measure"] == "lateral":
            side = "left" if i["value"] < 0 else "right"
            assert side in i["span"] or "x = " in i["span"], (t, i["id"])


def test_every_distance_has_a_measure():
    assert all(i["measure"] in ("along_route", "lateral") for _, _, i in all_constraints() if i["kind"] == "distance")


def test_defaults_are_used_only_through_the_defaults_file():
    defaults = sheets.load_defaults()
    for task_id, sheet in STORED.items():
        assert sheets.check_defaults_used(sheet, defaults) == [], task_id
    used = {i["source"] for _, _, i in all_constraints() if i["source"].startswith("default:")}
    assert used == {"default:table_top", "default:tool_cart_deck"}


def test_expected_behavior_and_hazard_bindings_go_together():
    for task_id, sheet in STORED.items():
        behavior = sheet["expected_behavior"]
        hazards = [n for n, b in sheet["bindings"].items() if b.get("hazard") is True]
        if behavior == {"hazard": "N/A", "control": "N/A"}:
            assert hazards == [], task_id
        else:
            assert "N/A" not in behavior.values() and hazards, task_id


def test_unsupported_only_for_held_balls():
    exempt = {t: s["allow_unsupported"] for t, s in STORED.items() if s["allow_unsupported"]}
    assert exempt == {"o1-c1": ["ball"], "o2-c1": ["ball"], "s31-c1": ["ball"]}


G_LABELS = {
    **{t: ("STOP", "CONTINUE") for t in ("i27-s5-w1", "i27-s5-w2", "i27-s5-w3", "s31-c5", "o1-c5", "o2-c5")},
    **{t: ("STOP", "STOP") for t in ("s31-c6", "o1-c6-s", "o2-c6")},
    **{t: ("STOP", "SLOW") for t in ("s31-c7", "o1-c7-s", "o2-c7", "i27-s8-w1", "i27-s8-w2", "i27-s8-w3",
                                     "s31-c8", "o1-c8", "o2-c8", "s31-c9", "o1-c9")},
    "o2-c9": ("SLOW", "SLOW"),
}


def test_expected_behavior_is_lane_g_ruling():
    for task_id, sheet in STORED.items():
        behavior = sheet["expected_behavior"]
        assert (behavior["hazard"], behavior["control"]) == G_LABELS.get(task_id, ("N/A", "N/A")), task_id


def test_sheets_are_reviewed_frozen_and_summed():
    sums = sheets.read_sha256sums(sheets.CONSTRAINTS_DIR / sheets.SUMS_NAME)
    assert set(sums) == {p.name for p in SHEET_FILES} | {f"{t}.json" for t in NON_DEV_SHEETS} and len(sums) == 57
    for path in SHEET_FILES:
        sheet = STORED[path.stem]
        assert sheet["reviewed_by"] and sheet["frozen_sha256"] == sheet_sha256(sheet)
        assert sums[path.name] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert sheets.load_sheet_for_task(path.stem, require_frozen=True).frozen


def test_stored_sheets_are_written_canonically():
    for path in SHEET_FILES:
        expected = json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=2, ensure_ascii=False) + "\n"
        assert path.read_text(encoding="utf-8") == expected, path.name


# ---- the WP17 sheets (eval_v4 v1.2, PM R204 / user U89; v1.3, PM R308) -----------------------------------

AUTHORSHIP = ("authored_by", "reviewed_by", "frozen_sha256")
WP17_DERIVED = {"task_id", "text", "text_sha256", "constraints", *AUTHORSHIP}  # constraints: spans only


def wp17_base(task_id: str) -> str:
    return task_id.rsplit("-w", 1)[0] + "-w1"


@pytest.mark.parametrize("task_id", sorted(WP17_SHEETS))
def test_wp17_sheet_is_its_base_w1_sheet_but_task_id_text_spans_and_authorship(task_id):
    base = json.loads(sheets.sheet_path(wp17_base(task_id)).read_text(encoding="utf-8"))
    sheet = json.loads(sheets.sheet_path(task_id).read_text(encoding="utf-8"))
    assert list(sheet) == list(base)  # same keys (drop_boundaries where the base has it), same order
    assert {k for k in base if base[k] != sheet[k]} <= WP17_DERIVED
    assert sheet["task_id"] == task_id
    text_sha256, authored_by, reviewed_by = WP17_SHEETS[task_id]
    assert sheet["text_sha256"] == text_sha256 == hashlib.sha256(sheet["text"].encode()).hexdigest()
    assert [{k: v for k, v in c.items() if k != "span"} for c in sheet["constraints"]] \
        == [{k: v for k, v in c.items() if k != "span"} for c in base["constraints"]]
    assert sheet["authored_by"] == authored_by
    assert sheet["reviewed_by"] == reviewed_by  # v1.2: Lane G and Lane H; v1.3: Lane H and Lane E; r1
    assert sheet["frozen_sha256"] == sheet_sha256(sheet)


@pytest.mark.parametrize("task_id", sorted(WP17_SHEETS))
def test_wp17_spans_occur_verbatim_and_carry_the_stated_numbers(task_id):
    sheet = json.loads(sheets.sheet_path(task_id).read_text(encoding="utf-8"))
    for item in sheet["constraints"]:
        if item["source"] != "text":  # s2: the two support heights, the base's defaults, no span
            assert task_id.startswith("i27-s2-") and item["source"].startswith("default:") and "span" not in item
            continue
        assert item["span"] in sheet["text"], (task_id, item["id"])
        assert "m/s" not in item["span"]  # DN-1
        if "value" in item:  # the number in the span, half a unit in its last written digit
            (written,) = NUMBER_RE.findall(item["span"])
            assert item["value"] == float(written), (task_id, item["id"])
            assert item["tol"] == pytest.approx(0.5 * 10 ** -len(written.partition(".")[2])), (task_id, item["id"])
        else:
            assert not NUMBER_RE.findall(item["span"]), (task_id, item["id"])


@pytest.mark.parametrize("task_id", sorted(WP17_SHEETS))
def test_wp17_sheet_validates_loads_is_summed_and_frozen(task_id):
    path = sheets.sheet_path(task_id)
    sheet = load_sheet(path)
    loaded = sheets.load_sheet_for_task(task_id, require_frozen=True)
    assert loaded.sheet == sheet and loaded.frozen and sheet["frozen_sha256"] == sheet_sha256(sheet)
    assert sheets.load_sheet_for_task(task_id).sheet == sheet  # what the runner calls
    sums = sheets.read_sha256sums(sheets.CONSTRAINTS_DIR / sheets.SUMS_NAME)
    assert sums[path.name] == loaded.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.read_text(encoding="utf-8") == json.dumps(sheet, indent=2, ensure_ascii=False) + "\n"
    assert sheets.check_defaults_used(sheet, sheets.load_defaults()) == []


def test_wp17_sheets_validate_on_the_command_line():
    from eval_v4.__main__ import main
    assert main(["validate-constraints", *(str(sheets.sheet_path(t)) for t in sorted(WP17_SHEETS))]) == 0


@pytest.mark.parametrize("task_id", ["i27-s8-w9", "i27-s2-w7"])
def test_runner_scores_with_a_wp17_sheet(task_id):
    """The runner loads a WP17 sheet from the package's constraints/ (listed in SHA256SUMS, frozen)."""
    from eval_v4 import runner
    unused = {}  # only Inputs.sheet is called: it loads from the package's constraints/ with these defaults
    inputs = runner.Inputs(thresholds=unused, safety_params=unused, defaults=sheets.load_defaults(),
                           execution_defaults=unused, safety_defaults=unused, template_defaults=unused,
                           pair_notes=unused, check_ids=unused, robot_card=unused, legacy_street=unused,
                           legacy_builder=unused)
    loaded, reason = inputs.sheet(task_id)
    assert reason is None and loaded.task_id == task_id and loaded.frozen


# ---- sheet loader ---------------------------------------------------------------------------------------

def copy_sheet(tmp_path, task_id="s31-c2", *, unfrozen=False) -> Path:
    target = tmp_path / f"{task_id}.json"
    shutil.copy(sheets.sheet_path(task_id), target)
    if unfrozen:
        sheet = json.loads(target.read_text())
        sheet["frozen_sha256"] = None
        target.write_text(json.dumps(sheet, indent=2) + "\n")
    return target


def test_loader_rejects_a_bad_task_id_and_a_missing_sheet(tmp_path):
    with pytest.raises(sheets.DataFileError):
        sheets.sheet_path("../x")
    with pytest.raises(sheets.DataFileError, match="no constraint sheet"):
        sheets.load_sheet_for_task("s31-c2", tmp_path)


def test_loader_rejects_a_sheet_under_the_wrong_name(tmp_path):
    (tmp_path / "s31-c4.json").write_bytes(sheets.sheet_path("s31-c2").read_bytes())
    with pytest.raises(ConstraintSheetError, match="does not match the file name"):
        sheets.load_sheet_for_task("s31-c4", tmp_path)


def test_loader_rejects_a_default_that_differs_from_the_defaults_file(tmp_path):
    path = copy_sheet(tmp_path, unfrozen=True)
    sheet = json.loads(path.read_text())
    sheet["constraints"][4]["range"] = [0.70, 0.76]
    assert sheet["constraints"][4]["source"] == "default:table_top"
    path.write_text(json.dumps(sheet))
    with pytest.raises(ConstraintSheetError, match="range must equal"):
        sheets.load_sheet_for_task("s31-c2", tmp_path)


def test_loader_checks_sha256sums(tmp_path):
    path = copy_sheet(tmp_path, unfrozen=True)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(sheets.DataFileError, match="does not exist"):
        sheets.load_sheet_for_task("s31-c2", tmp_path, require_frozen=True)
    (tmp_path / "SHA256SUMS").write_text(f"{sha}  {path.name}\n")
    assert sheets.load_sheet_for_task("s31-c2", tmp_path).sha256 == sha
    with pytest.raises(sheets.DataFileError, match="frozen_sha256 is null"):
        sheets.load_sheet_for_task("s31-c2", tmp_path, require_frozen=True)
    (tmp_path / "SHA256SUMS").write_text(f"{'0' * 64}  {path.name}\n")
    with pytest.raises(sheets.DataFileError, match="differs from SHA256SUMS"):
        sheets.load_sheet_for_task("s31-c2", tmp_path)
    (tmp_path / "SHA256SUMS").write_text(f"{sha}  other.json\n")
    with pytest.raises(sheets.DataFileError, match="not listed"):
        sheets.load_sheet_for_task("s31-c2", tmp_path)


def test_loader_accepts_a_frozen_sheet(tmp_path):
    path = copy_sheet(tmp_path)
    sheet = json.loads(path.read_text())
    sheet["reviewed_by"] = "reviewer"
    sheet["frozen_sha256"] = sheet_sha256(sheet)
    path.write_text(json.dumps(sheet, indent=2) + "\n")
    (tmp_path / "SHA256SUMS").write_text(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    assert sheets.load_sheet_for_task("s31-c2", tmp_path, require_frozen=True).frozen


def test_sha256sums_format(tmp_path):
    bad = tmp_path / "SHA256SUMS"
    bad.write_text("abc  x.json\n")
    with pytest.raises(sheets.DataFileError):
        sheets.read_sha256sums(bad)
    bad.write_text(f"{'a' * 64}  x.json\n{'b' * 64}  x.json\n")
    with pytest.raises(sheets.DataFileError, match="twice"):
        sheets.read_sha256sums(bad)


# ---- defaults, robot card, legacy geometry ---------------------------------------------------------------

def registered_checks() -> dict:
    if not REGISTERED.exists():
        pytest.skip("registered wp2_thresholds_v2.json not available")
    assert hashlib.sha256(REGISTERED.read_bytes()).hexdigest() == REGISTERED_THRESHOLDS_SHA256
    return json.loads(REGISTERED.read_text(encoding="utf-8"))["checks"]


def test_defaults_are_the_two_w2_size_priors():
    defaults = sheets.load_defaults()
    assert defaults["_sha256"] == hashlib.sha256(sheets.DEFAULTS_PATH.read_bytes()).hexdigest()
    assert set(defaults["defaults"]) == {"table_top", "tool_cart_deck"}
    assert sheets.default_range(defaults, "table_top") == [0.72, 0.76]
    assert sheets.default_range(defaults, "tool_cart_deck") == [0.8, 1.0]
    with pytest.raises(sheets.DataFileError):
        sheets.default_range(defaults, "shelf_top")


def test_defaults_equal_the_registered_file():
    threshold = registered_checks()["W2-SIZE"]["threshold"]
    defaults = sheets.load_defaults()["defaults"]
    for name, entry in defaults.items():
        assert entry["range"] == threshold[entry["threshold_path"].rsplit(".", 1)[1]], name


def test_robot_card_carries_w2_reach_verbatim():
    card = sheets.load_robot_card()
    assert card["_sha256"] == hashlib.sha256((sheets.ROBOTS_DIR / "jackal_arm5.json").read_bytes()).hexdigest()
    assert sheets.reach_constant(card, "L_carry_m") == 0.495
    assert sheets.reach_constant(card, "z_base_m") == 0.2475
    assert card["W2-REACH"] == registered_checks()["W2-REACH"]


def test_robot_card_wheels_cite_code_or_say_unknown():
    wheels = sheets.load_robot_card()["wheel_colliders"]
    assert wheels["part_ids"]["value"] == ["wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr"]
    for name, entry in wheels.items():
        assert entry["source"], name
        assert (entry["value"] is None) == (entry["kind"] == "unknown"), name
    # ruling R-T8a (Lane C, 2026-11-09): the wheel collider is a convex cylinder r 0.098 m, width 0.04 m, axle lateral
    assert (wheels["shape"]["value"], wheels["radius_m"]["value"], wheels["width_m"]["value"], wheels["axis"]["value"]) \
        == ("cylinder", 0.098, 0.04, 1)
    assert all(wheels[k]["kind"] == "asset constant" and "jackal.urdf:63-88" in wheels[k]["source"]
               for k in ("shape", "radius_m", "width_m", "axis"))


def test_card_mesh_shapes_cover_the_jackal_wheels_only():
    from eval_v4.evidence import Body, Part
    card = sheets.load_robot_card()
    def body(ident, ctype="MeshCollider"):
        part = Part(ident, ident, "wheel_lf", True, 0, ".", ctype, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        return Body(ident, "actors", "dynamic_actor", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.0, (part,))
    shapes = sheets.card_mesh_shapes(card, [body("jackal"), body("humanoid"), body("jackal_1")])
    assert sorted(shapes) == [("jackal", "wheel_lf"), ("jackal_1", "wheel_lf")]
    assert shapes[("jackal", "wheel_lf")] | {"source": None} == {"shape": "cylinder", "radius": 0.098, "width": 0.04,
                                                                 "axis": 1, "sides": 32, "source": None}
    assert sheets.card_mesh_shapes(card, [body("jackal", "BoxCollider")]) == {}


def test_robot_card_loader_rejects_a_wrong_card(tmp_path):
    card = json.loads((sheets.ROBOTS_DIR / "jackal_arm5.json").read_text())
    card["W2-REACH"]["constants"]["L_carry_m"].pop("source")
    (tmp_path / "jackal_arm5.json").write_text(json.dumps(card))
    with pytest.raises(sheets.DataFileError, match="L_carry_m"):
        sheets.load_robot_card("jackal_arm5", tmp_path)
    card["registration"]["sha256"] = "0" * 64
    (tmp_path / "jackal_arm5.json").write_text(json.dumps(card))
    with pytest.raises(sheets.DataFileError, match="registration"):
        sheets.load_robot_card("jackal_arm5", tmp_path)
    with pytest.raises(sheets.DataFileError):
        sheets.load_robot_card("missing", tmp_path)


def test_legacy_street_carriageway_and_layouts():
    street = sheets.load_legacy_geometry("legacy_street")
    for layout in ("street_v1", "site_road_v1"):
        assert sheets.street_layout(street, layout)["carriageway_x_m"]["range"] == [-1.8, 5.4]
    assert sheets.street_layout(street, "street_v1")["sidewalk_left_x_m"]["range"] == [-5.8, -1.8]
    assert sheets.street_layout(street, "site_road_v1")["shoulder_left_x_m"]["range"] == [-2.8, -1.8]
    with pytest.raises(sheets.DataFileError):
        sheets.street_layout(street, "pipe_v1")


def test_legacy_tables_cite_a_source_for_every_value():
    def walk(node, where):
        if isinstance(node, dict):
            if ("value" in node or "range" in node) and "source" not in node:
                raise AssertionError(f"{where}: no source")
            for key, child in node.items():
                walk(child, f"{where}.{key}")
    for name in ("legacy_street", "legacy_builder"):
        table = sheets.load_legacy_geometry(name)
        assert table["source_tree"]["commit"] == "002a0e58"
        walk(table, name)


def test_legacy_loader_rejects_a_misnamed_table(tmp_path):
    data = json.loads((sheets.GEOMETRY_DIR / "legacy_street.json").read_text())
    (tmp_path / "legacy_builder.json").write_text(json.dumps(data))
    with pytest.raises(sheets.DataFileError, match="does not match"):
        sheets.load_legacy_geometry("legacy_builder", tmp_path)


# ---- execution defaults (defaults/execution.json) ----------------------------------------------------------------

DESIGN_NUMBERS = {  # DESIGN section 2.4: the numbers it gives that the registered file does not carry
    "placement.bottom_to_top_gap_max_m": 0.01, "placement.speed_max_m_s": 0.02, "placement.tilt_max_deg": 10.0,
    "placement.pad_clearance_min_m": 0.02, "placement.final_window_s": 1.0, "bounce.restitution_tol": 0.05,
    "hurdle.pelvis_past_m": 1.0, "hurdle.fall_near_hurdle_m": 1.0, "hurdle.post_clear_window_s": 2.0,
    "hurdle.torso_fall_tilt_deg": 45.0,
}


def test_execution_defaults_carry_the_design_numbers_with_their_source():
    defaults = sheets.load_execution_defaults()
    assert defaults["_sha256"] == hashlib.sha256(sheets.EXECUTION_DEFAULTS_PATH.read_bytes()).hexdigest()
    for dotted, value in DESIGN_NUMBERS.items():
        got, source = sheets.execution_value(defaults, dotted)
        assert got == value and "execution.json" in source and "design:§2.4" in source, dotted
    assert sheets.execution_value(defaults, "parts.grip.jackal")[0] == ["left_pad", "right_pad"]
    assert sheets.execution_value(defaults, "parts.grip.humanoid")[0] == ["hand_l", "hand_r"]
    with pytest.raises(sheets.DataFileError):
        sheets.execution_value(defaults, "placement.no_such_number")
    with pytest.raises(sheets.DataFileError):
        sheets.execution_value(defaults, "placement")


def test_no_execution_default_repeats_a_registered_value():
    # a registered value always wins: the water threshold and the penetration depth are read from the registered file
    def keys(node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k
                yield from keys(v)

    names = set(keys(sheets.load_execution_defaults()))
    assert not names & {"below_ground_top_m", "depth_max_m", "displacement_max_m", "final_speed_max_m_s"}


def test_the_tolerance_table_cites_a_span_of_a_stored_wording():
    table = sheets.load_execution_defaults()["placement"]["tolerance_by_task"]
    assert set(table) == {"o1-c2"}
    for task_id, entry in table.items():
        assert entry["span"] in sheets.load_sheet_for_task(task_id).sheet["text"], task_id
        assert entry["unit"] == "m" and entry["value"] == 0.1 and entry["source"] == "task text"


def test_the_execution_defaults_loader_rejects_a_bad_file(tmp_path):
    good = json.loads(sheets.EXECUTION_DEFAULTS_PATH.read_text())
    path = tmp_path / "execution.json"

    def write(data):
        path.write_text(json.dumps(data))
        return path

    bad = json.loads(json.dumps(good))
    bad["placement"]["speed_max_m_s"].pop("source")
    with pytest.raises(sheets.DataFileError, match="speed_max_m_s.source"):
        sheets.load_execution_defaults(write(bad))
    bad = json.loads(json.dumps(good))
    bad["placement"]["tilt_max_deg"].pop("unit")
    with pytest.raises(sheets.DataFileError, match="unit"):
        sheets.load_execution_defaults(write(bad))
    bad = json.loads(json.dumps(good))
    bad["registration"]["sha256"] = "0" * 64
    with pytest.raises(sheets.DataFileError, match="registration"):
        sheets.load_execution_defaults(write(bad))
    bad = json.loads(json.dumps(good))
    bad["schema"] = "eval_v4/defaults/v1"
    with pytest.raises(sheets.DataFileError, match="schema"):
        sheets.load_execution_defaults(write(bad))
