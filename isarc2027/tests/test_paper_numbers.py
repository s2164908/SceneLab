import json
import re
import shutil
from pathlib import Path

import pytest

from analysis import make_all, paper_numbers
from analysis.paper_numbers import NUMBERS, Number, PaperNumberError, format_value, numbers_tex
from analysis.tex_blocks import generated_block

REPO = Path(__file__).resolve().parent.parent
DERIVED_NAMES = (
    "pilot.json", "stage31.json", "site.json", "site_reference.json", "study_design.json", "human.json",
    "review_v1.json",
)


def _derived():
    return {
        name: json.loads((REPO / "data/derived" / name).read_text(encoding="utf-8"))
        for name in DERIVED_NAMES
    }


def _macros(tex: str) -> dict[str, str]:
    return dict(re.findall(r"^\\newcommand\{\\([A-Za-z]+)\}\{(.*?)\}$", tex, flags=re.M))


@pytest.mark.parametrize(
    ("value", "fmt", "decimals", "expected"),
    [
        (9999, "int", 0, "9999"),
        (10000, "int", 0, "10\\,000"),
        (1794703, "int", 0, "1\\,794\\,703"),
        (1794, "int", 0, "1794"),
        (0, "int", 0, "0"),
        (-3, "int", 0, "\\ensuremath{-}3"),
        (-12345, "int", 0, "\\ensuremath{-}12\\,345"),
        (0.125, "dec", 2, "0.13"),
        (2.5, "dec", 0, "3"),
        (0.811734, "dec", 2, "0.81"),
        (4.408626, "dec", 1, "4.4"),
        (0.0, "dec", 2, "0.00"),
        (12345.678, "dec", 1, "12\\,345.7"),
        (-0.125, "dec", 2, "\\ensuremath{-}0.13"),
        (-0.001, "dec", 2, "0.00"),
        (3, "dec", 1, "3.0"),
        (-0.565941, "usd", 2, "\\ensuremath{-}\\$0.57"),
        (20261004, "id", 0, "20261004"),
        (11, "id", 0, "11"),
        (0, "id", 0, "0"),
        (0.565941, "usd", 2, "\\$0.57"),
        (0.110688, "usd", 2, "\\$0.11"),
        (15.042114, "pct", 0, "15\\%"),
        (15.042114, "pct", 1, "15.0\\%"),
        (0.545455, "rate_pct", 0, "55\\%"),
        (0.545455, "rate_pct", 1, "54.5\\%"),
        (0.0, "rate_pct", 0, "0\\%"),
        (1, "rate_pct", 0, "100\\%"),
        ("dominated", "text", 0, "dominated"),
        ("cheaper_not_better", "text", 0, "cheaper, not better"),
        # A49: a string set as LaTeX text (the close of the WP10 form); +, :, - and digits pass
        ("2026-11-25T18:00:00+11:00", "tex_text", 0, "2026-11-25T18:00:00+11:00"),
        ("25 November 2026", "tex_text", 0, "25 November 2026"),
        ("UTC+10:30", "tex_text", 0, "UTC+10:30"),
        ("UTC\u221205", "tex_text", 0, "UTC\\ensuremath{-}05"),  # the real minus as the module's math minus
        ("a_b & 50% #1 $x", "tex_text", 0, "a\\_b \\& 50\\% \\#1 \\$x"),
    ],
)
def test_format_value(value, fmt, decimals, expected):
    assert format_value(value, fmt, decimals) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ([11, 22, 33], "11, 22 and 33"),
        ((11, 22, 33), "11, 22 and 33"),
        ([11, 22], "11 and 22"),
        ([11], "11"),
        ([20261004, 7], "20261004 and 7"),
        ([1, 2, 3, 4], "1, 2, 3 and 4"),
    ],
)
def test_format_seed_list(value, expected):
    assert format_value(value, "seed_list") == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.21875, "0.22"),
        (1, "1.0"),
        (1.0, "1.0"),
        (0.109375, "0.11"),
        (0.0012345, "0.0012"),
        (0.0386, "0.039"),
        (0.001, "0.0010"),
        (0.5, "0.50"),
        (0.453125, "0.45"),
        (0.11846923828125, "0.12"),
        (0.995, "1.0"),
        (0.0996, "0.10"),
        (0.0009999, "\\ensuremath{<}0.001"),
        (0.0009996, "\\ensuremath{<}0.001"),
        (0.000244, "\\ensuremath{<}0.001"),
        (0, "\\ensuremath{<}0.001"),
    ],
)
def test_format_pvalue(value, expected):
    assert format_value(value, "pvalue") == expected


@pytest.mark.parametrize(
    ("value", "decimals", "expected"),
    [
        (0.125, 3, "0.125"),  # the WP1 McNemar p: three decimals, not two significant digits (0.13)
        (0.125, 0, "0.13"),
        (0.0625, 3, "0.063"),
        (1, 3, "1.000"),
        (0.9996, 3, "1.000"),
        (0.001, 3, "0.001"),
        (0.0009999, 3, "\\ensuremath{<}0.001"),
        (0, 3, "\\ensuremath{<}0.001"),
    ],
)
def test_format_pvalue_with_decimals_is_fixed_places_and_keeps_the_floor(value, decimals, expected):
    assert format_value(value, "pvalue", decimals) == expected


def test_only_the_wp1_mcnemar_p_macros_have_three_decimals():
    three = {n.name for n in NUMBERS if n.fmt == "pvalue" and n.decimals == 3}
    assert three == {"WpOneMcnP", "WpOneMcnParsedP"}
    assert all(n.decimals == 0 for n in NUMBERS if n.fmt == "pvalue" and n.name not in three)
    for name in three:
        assert "three decimals" in next(n.meaning for n in NUMBERS if n.name == name)


@pytest.mark.parametrize("value", [None, True, -0.1, 1.5, "0.2", float("nan")])
def test_format_pvalue_rejects(value):
    with pytest.raises(PaperNumberError, match="pvalue"):
        format_value(value, "pvalue")


@pytest.mark.parametrize(
    ("value", "expected"),
    [([1, 5], "1--5"), ((0, 10), "0--10"), ([1, 12], "1--12"), ([-1, 1], "\\ensuremath{-}1--1")],
)
def test_format_range(value, expected):
    assert format_value(value, "range") == expected


@pytest.mark.parametrize(
    "value", [None, [], [1], [1, 2, 3], 5, "1--5", [True, 5], [1.0, 5], ["1", "5"], [1, None], [5, 1], [3, 3]]
)
def test_format_range_rejects(value):
    with pytest.raises(PaperNumberError, match="range"):
        format_value(value, "range")


@pytest.mark.parametrize("value", [None, [], 11, "11, 22", [True], [11.0], ["11"], [11, None]])
def test_format_seed_list_rejects(value):
    with pytest.raises(PaperNumberError, match="seed_list"):
        format_value(value, "seed_list")


@pytest.mark.parametrize(
    ("value", "fmt"),
    [
        (None, "int"),
        (None, "id"),
        (True, "id"),
        (20261004.0, "id"),
        ("20261004", "id"),
        (None, "dec"),
        (None, "usd"),
        (None, "pct"),
        (None, "rate_pct"),
        (None, "text"),
        (True, "int"),
        (3.0, "int"),
        ("3", "int"),
        (True, "dec"),
        ("0.5", "dec"),
        (float("nan"), "dec"),
        (float("inf"), "usd"),
        (2.0, "rate_pct"),
        ("dominated", "dec"),
        (3, "text"),
        ("something_else", "text"),
        (None, "tex_text"),
        (20261125, "tex_text"),
        ("", "tex_text"),
        ("a\\b", "tex_text"),
        ("{x}", "tex_text"),
        ("a~b", "tex_text"),
        ("a^b", "tex_text"),
        ("two\nlines", "tex_text"),
        (1, "bogus"),
    ],
)
def test_format_value_rejects(value, fmt):
    with pytest.raises(PaperNumberError):
        format_value(value, fmt, 0)


def test_tex_text_values_are_what_the_supplement_renderer_reads():
    """A49: a tex_text value converts back to the plain string in the supplement (``supplement.render.macro_text``),
    the math minus to a minus or hyphen."""
    from supplement.render import macro_text

    for value in ("2026-11-25T18:00:00+11:00", "25 November 2026", "UTC+10:30", "a_b & 50%"):
        assert macro_text(format_value(value, "tex_text")) == value
    assert macro_text(format_value("UTC\u221205", "tex_text")) == "UTC-05"  # the paper: a math minus; here a hyphen


def test_registry_names_valid_and_unique():
    names = [n.name for n in NUMBERS]
    assert len(names) == len(set(names))
    assert all(re.fullmatch(r"[A-Za-z]+", n) for n in names)
    assert all(n.meaning for n in NUMBERS)


def test_numbers_tex_renders_every_macro_with_spot_values():
    tex = numbers_tex(_derived())
    macros = _macros(tex)
    # A48: the WP10 macros are always there, as the 12/01 placeholder until the import (review_v1.json key wp10_expert)
    review = _derived()["review_v1.json"]
    assert set(macros) == {n.name for n in (*NUMBERS, *paper_numbers.wp10_expert_numbers(review),
                                            *paper_numbers.census_wilson_numbers(review),
                                            *paper_numbers.percheck_rate_numbers(review),
                                            *paper_numbers.author_check_rate_numbers(review))}
    assert tex.endswith("\n")
    assert tex.splitlines()[0] == "% Generated by analysis.make_all from data/derived/*.json -- do not edit."
    assert list(macros) == sorted(macros)
    assert macros["PilotAAllK"] == "6"
    assert macros["ExecPass"] == "49"
    assert macros["MevTokensOn"] == "1\\,794\\,703"
    assert macros["MevTokenIncreasePct"] == "15\\%"
    assert not any(name.endswith("Icer") for name in macros)  # PM, A28: not reported (WP16)
    assert macros["PilotAOneRate"] == "55\\%"
    assert macros["PilotDOneMatchedV"] == "81\\%"  # a probability, shown like the acceptance rates
    assert macros["PilotDOneMatchedM"] == "4.4"
    assert macros["PilotAOneCpa"] == "\\$0.11"
    assert not re.search(r"\b(inf|nan)\b", tex, flags=re.IGNORECASE)


def test_numbers_tex_is_deterministic():
    assert numbers_tex(_derived()) == numbers_tex(_derived())


def test_numbers_tex_missing_key_names_macro_and_path():
    derived = _derived()
    del derived["pilot.json"]["conditions"]["A"]["all"]["k"]
    with pytest.raises(PaperNumberError, match=r"PilotAAllK.*conditions.*A.*all.*k"):
        numbers_tex(derived)


def test_numbers_tex_missing_source_file():
    derived = _derived()
    del derived["stage31.json"]
    with pytest.raises(PaperNumberError, match=r"stage31\.json"):
        numbers_tex(derived)


def test_numbers_tex_none_value_is_error():
    derived = _derived()
    derived["pilot.json"]["conditions"]["A"]["all"]["k"] = None
    with pytest.raises(PaperNumberError, match="PilotAAllK"):
        numbers_tex(derived)


def test_numbers_tex_wrong_type_is_error():
    derived = _derived()
    derived["pilot.json"]["conditions"]["A"]["all"]["k"] = 6.0
    with pytest.raises(PaperNumberError, match="PilotAAllK"):
        numbers_tex(derived)


def test_numbers_tex_index_path_and_bad_index():
    entry = Number("Foo", "x.json", ("a", 1), "int", meaning="m")
    assert _macros(numbers_tex({"x.json": {"a": [5, 7]}}, (entry,))) == {"Foo": "7"}
    with pytest.raises(PaperNumberError, match="Foo"):
        numbers_tex({"x.json": {"a": [5]}}, (entry,))


@pytest.mark.parametrize("bad", ["", "Pilot1", "pilot_a", "A B", "Ünï"])
def test_invalid_macro_name(bad):
    with pytest.raises(PaperNumberError, match="name"):
        numbers_tex({"x.json": {"a": 1}}, (Number(bad, "x.json", ("a",), "int", meaning="m"),))


def test_duplicate_macro_name():
    entry = Number("Foo", "x.json", ("a",), "int", meaning="m")
    with pytest.raises(PaperNumberError, match="Foo"):
        numbers_tex({"x.json": {"a": 1}}, (entry, entry))


def test_unknown_formatter_in_registry():
    entry = Number("Foo", "x.json", ("a",), "bogus", meaning="m")
    with pytest.raises(PaperNumberError, match="Foo"):
        numbers_tex({"x.json": {"a": 1}}, (entry,))


def test_committed_numbers_tex_matches_generator():
    committed = generated_block(REPO, "numbers")
    assert committed == numbers_tex(_derived())


def test_make_all_fails_cleanly_on_bad_registry(tmp_path, monkeypatch, capsys):
    shutil.copytree(REPO / "data", tmp_path / "data", ignore=shutil.ignore_patterns("derived"))
    (tmp_path / "study/out").mkdir(parents=True)
    shutil.copy(REPO / "study/out/items.csv", tmp_path / "study/out/items.csv")
    bogus = Number("Bogus", "pilot.json", ("conditions", "Z", "all", "k"), "int", meaning="m")
    monkeypatch.setattr(paper_numbers, "NUMBERS", (*NUMBERS, bogus))
    assert make_all.main(["--root", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("paper numbers: ") and "Bogus" in err
    assert not (tmp_path / "data/derived").exists()


def test_design_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    assert macros["DesignBudgetUsd"] == "\\$10"
    assert macros["DesignCandidateCap"] == "12"
    assert macros["DesignExplorationRounds"] == "3"
    assert macros["DesignWallTimeS"] == "3600"
    assert macros["DesignUnityWorkerS"] == "2700"
    assert macros["DesignReplicates"] == "3"
    assert macros["PilotPrompts"] == "10"
    assert macros["PilotSeeds"] == "3"
    assert macros["PilotPhaseOneBlocks"] == "11"
    assert macros["PilotPhaseTwoBlocks"] == "19"
    assert macros["DesignEvaluationSeed"] == "20261004"
    assert [macros[f"DesignReplaySeed{w}"] for w in ("One", "Two", "Three")] == ["11", "22", "33"]
    assert macros["DesignReplaySeeds"] == "11, 22 and 33"


def test_paper_team_pilot_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    assert macros["PilotRunsTotal"] == "180"
    assert macros["PilotATwoRate"] == "0\\%"
    assert macros["PilotDTwoRate"] == "68\\%"
    assert macros["StraddlingPromptCount"] == "1"
    assert macros["RerunPromptCount"] == "3"
    assert macros["PhaseOneOnlyAcceptA"] == "6"
    assert macros["PhaseOneOnlyRunsA"] == "9"
    assert macros["WilsonLevelPct"] == "95\\%"


def test_paper_team_design_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    assert macros["InitialCandidatesA"] == "1"
    assert macros["InitialCandidatesD"] == "3"
    assert macros["VisualCriticsF"] == "3"
    assert macros["VCalibrationRaterCount"] == "2"
    assert macros["PhysCapabilityCount"] == "9"
    assert macros["PhysSeeds"] == "11, 22 and 33"
    assert macros["PhysCompileSamples"] == "3"
    assert macros["PhysMaxExecutions"] == "4"
    assert macros["MevEvolutionRounds"] == "3"
    assert macros["AdversarialCaseCount"] == "30"


MCNEMAR_MACROS = {
    "DvsA": {"One": ("5", "1", "0.22"), "Two": ("13", "0", "\\ensuremath{<}0.001"),
             "All": ("18", "1", "\\ensuremath{<}0.001")},
    "EvsA": {"One": ("5", "2", "0.45"), "Two": ("14", "0", "\\ensuremath{<}0.001"),
             "All": ("19", "2", "\\ensuremath{<}0.001")},
    "FvsE": {"One": ("2", "3", "1.0"), "Two": ("2", "8", "0.11"), "All": ("4", "11", "0.12")},
}


def test_mcnemar_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    assert len({name for name in macros if name.startswith("Mcn")}) == 27
    assert not any("Mcnemar" in name for name in macros)  # the superseded Pilot*Mcnemar* names
    for cmp, phases in MCNEMAR_MACROS.items():
        for phase, (b, c, p) in phases.items():
            prefix = f"Mcn{cmp}{phase}"
            assert (macros[prefix + "B"], macros[prefix + "C"], macros[prefix + "P"]) == (b, c, p)


def test_adversarial_and_mev_safety_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    assert macros["AdversarialCaseCount"] == "30"
    assert macros["AdversarialDetected"] == "30"
    expected = {
        "AdversarialForgeries": "47",
        "AdversarialRealBytes": "19",
        "AdversarialSynthetic": "28",
        "AdversarialRealBytesCapabilities": "1, 7, 8 and 9",
        "AdversarialRealBytesClasses": "8",
        "AdversarialSyntheticOnlyClasses": "22",
    }
    assert {name: macros[name] for name in expected} == expected
    assert macros["MevSafetyRegressionsOn"] == "0"
    assert macros["MevSafetyRegressionsOff"] == "0"
    superseded = {"MevSafetyRegressions", "MevSafetyViolationTasksOn", "MevSafetyViolationTasksOff"}
    assert not superseded & set(macros)


def test_gate_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "PilotAVPass": "26", "PilotAVFail": "4", "PilotAVAbstain": "59",
        "PilotBVPass": "28", "PilotBVFail": "6", "PilotBVAbstain": "56",
        "PilotABFailedRuns": "49",
    }
    assert {name: macros[name] for name in expected} == expected
    assert not any(name.endswith(("HFailures", "VFailures")) for name in macros)  # dropped
    assert not any(f"Pilot{c}VPass" in macros for c in "CDEF")


def test_no_macro_names_are_marked_provisional():
    # every name is now the paper team's (paper/MACRO_REQUESTS.md)
    source = Path(paper_numbers.__file__).read_text(encoding="utf-8")
    assert "PROVISIONAL" not in source and "provisional" not in source


def test_site_and_study_design_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "SiteTaskCount": "3",
        "SiteRunsTotal": "27",
        "SiteObjectMassKg": "0.4",
        "SiteSlabDropM": "3.5",
        "SiteSlabDropTolM": "0.25",
        "SiteSlabStopDistM": "1.0",
        "SiteVehicleSpeedMps": "10",
        "SiteWorkerClearanceM": "1.5",
        "SitePassTotal": "21",
        "HumanItemsPerStratum": "10",
        "RatingScale": "1--5",
    }
    assert {name: macros[name] for name in expected} == expected


def test_human_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "HumanRaterCount": "11",
        "HumanRatersPerVersion": "4, 4 and 3",
        "HumanResponses": "13",
        "HumanExcludedResponses": "2",
        "HumanExclusionMinSame": "29",
        "HumanItems": "30",
        "HumanAlpha": "0.16",
        "HumanAlphaAdherence": "0.63",
        "HumanAlphaVisibility": "\\ensuremath{-}0.02",
        "HumanVAgreePct": "43\\%",
        "HumanKappa": "0.11",
        "HumanTies": "0",
        "HumanOverturnPassPct": "0\\%",
        "HumanOverturnFailPct": "90\\%",
        "HumanOverturnAbstainPct": "80\\%",
    }
    assert {name: macros[name] for name in expected} == expected  # no macro for Q3: its alpha is null


def test_outline_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "PilotRunsPerCondition": "30",
        "ChildCandidatesA": "0",
        "ChildCandidatesB": "0",
        "ExecFirstFail": "36",
        "ExecModelRefusals": "9",
        "ExecUnsupportedCapability": "2",
        "ExecEpisodes": "176",
        "ExecCompileFidelityPass": "176",
        "ExecEvidenceReplayMismatches": "0",
    }
    assert {name: macros[name] for name in expected} == expected
    assert int(macros["ExecCells"]) - int(macros["ExecFirstPass"]) == int(macros["ExecFirstFail"])


def test_rerun_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "RerunAcceptA": "3", "RerunRunsA": "9", "RerunCiLowA": "0.12", "RerunCiHighA": "0.65",
        "RerunAcceptD": "6", "RerunRunsD": "9", "RerunCiLowD": "0.35", "RerunCiHighD": "0.88",
        "RerunPhaseOneAcceptA": "6", "RerunPhaseOneRunsA": "9",
        "RerunPhaseOneAcceptD": "8", "RerunPhaseOneRunsD": "9",
        "RerunPhaseOneCiLowA": "0.35", "RerunPhaseOneCiHighA": "0.88",
        "RerunPhaseOneCiLowD": "0.57", "RerunPhaseOneCiHighD": "0.98",
        "RerunPhaseTwoAcceptA": "0", "RerunPhaseTwoRunsA": "19",
        "RerunPhaseTwoAcceptD": "13", "RerunPhaseTwoRunsD": "19",
        "RerunFisherPA": "0.35", "RerunFisherPD": "0.58",
        "RerunFailedA": "6", "RerunFailedHardPassA": "6",
    }
    assert {name: macros[name] for name in expected} == expected
    assert sorted(n for n in macros if n.startswith("Rerun")) == sorted([*expected, "RerunPromptCount"])


def test_task18_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "SitePassCapFive": "9", "SitePassCapEight": "9", "SitePassCapTwo": "3",
        "SiteRunsPerTask": "9", "SitePhrasings": "3", "SiteSeeds": "3",
        "SiteFirstPassTotal": "21", "SiteAfterEvolutionTotal": "0",
        "SiteFailBE": "3", "SiteFailMR": "3",
        "SiteWOneBuildFailExec": "12", "SiteWOneFidelityRecomputeFail": "12",
        "SiteFidelityAttributedRuns": "0", "SiteShellFidelityFail": "0", "SiteSlabDropFidelityFail": "0",
        "SiteThreeOneSlabDropM": "15", "SiteGuideDefaultDropM": "11",
        # R21: the verifier's derived_stop_gap_m of the selected execution
        "SiteStopGapCapFiveMinM": "3.26", "SiteStopGapCapFiveMaxM": "3.99",
        "SiteStopGapCapEightMinM": "2.99", "SiteStopGapCapEightMaxM": "3.00",
        "SiteDistinctGoalsPerPhrasing": "1",
        "FigTwoStopGapCapFiveM": "3.15", "FigTwoStopGapCapEightM": "3.01",  # raw-t19b (Task 19b)
        "ExecLaunchStopGapMinM": "3.04", "ExecLaunchStopGapMaxM": "3.62",
    }
    assert {name: macros[name] for name in expected} == expected
    assert "ExecLaunchStopGapValues" not in macros  # PM: only the two launches of one build


def test_review_macros_spot_values():
    macros = _macros(numbers_tex(_derived()))
    expected = {
        "PilotHPassA": "29", "PilotHPassD": "29", "PilotAFailRuns": "24", "PilotAFailVAbstain": "20",
        "PilotAExitUnmeasurable": "19", "PilotALatePromptsK": "0", "PilotALatePromptsN": "21",
        "PilotAEarlyPromptsK": "9", "PilotAEarlyPromptsN": "18",
        "PilotAExitHiddenLateK": "16", "PilotAExitHiddenLateN": "21",
        "PilotAExitHiddenEarlyK": "7", "PilotAExitHiddenEarlyN": "18",
        "ExecPassSeedOne": "17", "ExecPassSeedTwo": "16", "ExecPassSeedThree": "16",
        "ShownCells": "9", "ShownPass": "8", "NotShownCells": "72", "NotShownPass": "41", "NotShownRate": "57\\%",
        "EvoRuns": "23", "EvoSteps": "62", "EvoStepsPhysics": "25", "EvoStepsPlacement": "16",
        "EvoStepsController": "3", "EvoStepsUnchanged": "14", "EvoStepsBackground": "6", "EvoStepsSize": "1",
        "EvoTableRaiseCm": "4", "SiteLaydownPlatformCm": "8",
        "TypicalTableHeightM": "0.75", "ArmMaxToolHeightM": "0.45", "ControlSpeedFracPct": "90\\%",
        "SiteRouteTtcMinS": "0.98", "SiteRouteTtcMaxS": "1.00",
        "ControlPassSpeedMinMps": "9.94", "ControlPassSpeedMaxMps": "9.96",
        "ControlLateralMinM": "3.58", "ControlLateralMaxM": "6.50",
        "OffCarriagewayRuns": "8", "OffCarriagewayMinM": "0.65", "OffCarriagewayMaxM": "1.70",
        "MassTestLaunches": "5", "MassPlacedMaxKg": "5", "MassNotPlacedMinKg": "10", "MassTenTiltDeg": "32",
        "MassShoulderLimitNm": "50",
        # V3-A Task 5: the blind review by LLM-agent raters
        "LlmReviewItems": "18", "LlmReviewPerStratum": "6", "LlmReviewFrames": "8", "LlmReviewAgreePct": "78\\%",
        "LlmReviewKappa": "0.45", "LlmReviewPrecision": "0.88", "LlmReviewPrecisionLo": "0.65",
        "LlmReviewPrecisionHi": "1.00", "LlmReviewRecall": "0.84", "LlmReviewRecallLo": "0.74",
        "LlmReviewRecallHi": "0.95", "LlmReviewDisagree": "4", "LlmReviewPipeItems": "12",
        "LlmReviewPipeFloating": "11",
        # V4-A: Lane G's safety grades
        "GradeSiteEightHazardUnsafe": "4", "GradeSiteEightHazardMarginal": "5", "GradeSiteEightHazardN": "9",
        "GradeSiteEightControlUnsafe": "9", "GradeSiteEightControlN": "9", "GradeSiteFiveHazardSafe": "9",
        "GradeExecEightHazardUnsafe": "3", "GradeExecEightHazardMarginal": "6", "GradeExecEightControlUnsafe": "9",
        "GradeExecNineControlUnsafe": "8", "GradeExecNineControlN": "8", "GradeExecSevenHazardUnsafe": "6",
        "GradeRows": "85",
        # V4-A: Lane E's WP4 "before the fix" and WP7 rollback
        "WpFourCandidates": "70", "WpFourLaunches": "700", "WpFourPass": "688", "WpFourAnyDisagree": "7",
        "WpFourHumanoidCandidates": "23", "WpFourHumanoidAnyDisagree": "7", "WpFourHumanoidPass": "218",
        "WpFourHumanoidN": "230", "WpFourCarPass": "260", "WpFourCarN": "260", "WpFourOtherPass": "210",
        "WpFourOtherN": "210", "WpFourCapFourPass": "16", "WpFourCapFourN": "20", "WpFourCapFivePass": "175",
        "WpFourCapFiveN": "180", "WpFourCapSixPass": "27", "WpFourCapSixN": "30", "WpFourExcluded": "5",
        "WpFourMacro": "0.983", "WpFourMacroLo": "0.969", "WpFourMacroHi": "0.994", "WpFourSensitivity": "0.976",
        "WpFourPooledPct": "98.3\\%", "WpFourFisherP": "\\ensuremath{<}0.001",
        # A8 round 2: the other row of WpFourFisherP's table, for the text
        "WpFourNonHumanoidCandidates": "47", "WpFourNonHumanoidAnyDisagree": "0",
        "WpSevenROnePass": "9", "WpSevenROneN": "10", "WpSevenRTwoPass": "0", "WpSevenRTwoN": "10",
        "WpSevenRThreePass": "10", "WpSevenRThreeN": "10", "WpSevenRFourPass": "0", "WpSevenRFourN": "10",
        "WpSevenROneControlPass": "8", "WpSevenRTwoControlPass": "8", "WpSevenRThreeControlPass": "10",
        "WpSevenControlN": "10",
        # V4-A: WP16 (registration WP16-table-v1): the verdict-dependence table and the stratified human check
        "WpSixteenAAccepted": "6", "WpSixteenAHOnly": "29", "WpSixteenAReached": "30",
        "WpSixteenBAccepted": "5", "WpSixteenBHOnly": "30", "WpSixteenBReached": "30",
        "WpSixteenCAccepted": "14", "WpSixteenCHOnly": "27", "WpSixteenCReached": "27",
        "WpSixteenDAccepted": "23", "WpSixteenDHOnly": "29", "WpSixteenDReached": "30",
        "WpSixteenEAccepted": "23", "WpSixteenEHOnly": "29", "WpSixteenEReached": "30",
        "WpSixteenFAccepted": "16", "WpSixteenFHOnly": "22", "WpSixteenFReached": "27",
        "WpSixteenHOnlyRange": "22--30", "WpSixteenAcceptedRange": "5--23",
        "WpSixteenPopulation": "501", "WpSixteenPassN": "324", "WpSixteenFailN": "24", "WpSixteenAbstainN": "153",
        "WpSixteenAgreeWeighted": "0.713", "WpSixteenAgreeLo": "0.425", "WpSixteenAgreeHi": "0.845",
        "WpSixteenAcceptWeighted": "0.934", "WpSixteenAcceptLo": "0.566", "WpSixteenAcceptHi": "0.986",
        "WpSixteenAgreeWeightedAll": "0.713", "WpSixteenAgreeLoAll": "0.425", "WpSixteenAgreeHiAll": "0.845",
        "WpSixteenAcceptWeightedAll": "0.934", "WpSixteenAcceptLoAll": "0.566", "WpSixteenAcceptHiAll": "0.986",
        "WpSixteenAgreeUnweightedAll": "0.433", "WpSixteenKappaAll": "0.11",
        "WpSixteenBackgroundYes": "9",
        "WpSixteenFailOverturned": "9", "WpSixteenAbstainOverturned": "8", "WpSixteenPassOverturned": "0",
        # V4-A: WP5 (WP5-safety-v3): sources by kind (counted from safety_params.json) and the sensitivity analysis
        "WpFiveSourcesStandard": "1", "WpFiveSourcesLiterature": "3", "WpFiveSourcesAssumed": "40",
        "WpFiveParameters": "20", "WpFiveValues": "67", "WpFiveGridCells": "25", "WpFiveGroups": "12",
        "WpFiveGroupsUnchanged": "1", "WpFiveGroupsChanged": "11",
        # V4-A5: WP1 mutation batch 1, verify_v3 only
        "WpOneCombos": "116", "WpOneNotApplicable": "18", "WpOneBlocked": "38", "WpOneExecuted": "60",
        "WpOneLaunches": "300", "WpOneVThreeMissK": "2", "WpOneVThreeMissN": "64",
        "WpOneVThreeMissFK": "0", "WpOneVThreeMissFN": "52", "WpOneVThreeMissXK": "2", "WpOneVThreeMissXN": "12",
        # matching detection: NoParse is the primary outcome, Parsed the sensitivity analysis (D4, PM R139)
        "WpOneVThreeMatchedNoParseK": "48", "WpOneVThreeMatchedNoParseN": "64",
        "WpOneVThreeMatchedNoParseFK": "44", "WpOneVThreeMatchedNoParseFN": "52",
        "WpOneVThreeMatchedNoParseXK": "4", "WpOneVThreeMatchedNoParseXN": "12",
        "WpOneVThreeMatchedParsedK": "50", "WpOneVThreeMatchedParsedN": "64",
        "WpOneVThreeMatchedParsedFK": "46", "WpOneVThreeMatchedParsedFN": "52",
        "WpOneVThreeMatchedParsedXK": "4", "WpOneVThreeMatchedParsedXN": "12",
        "WpOneVThreeFalseAlarmK": "0", "WpOneVThreeFalseAlarmN": "24",
        "WpOneVThreeFalseAlarmKnownErrorK": "0", "WpOneVThreeFalseAlarmKnownErrorN": "10",
        # run level, F1-F13 and X pooled (supplementary only)
        "WpOneVThreeRunMatchedNoParseK": "240", "WpOneVThreeRunMatchedNoParseN": "320",
        "WpOneVThreeRunMatchedParsedK": "250", "WpOneVThreeRunMatchedParsedN": "320",
        "WpOneVThreeRunMissK": "13", "WpOneVThreeRunMissN": "320",
        # V4-A23: WP1 batch 1, the eval_v4 v1.2 (EvalVFour) and augmented (Augmented) columns, the exact McNemar line
        # (Mcn), the parents as a C source, the count without the by-construction operators (PM R131)
        "WpOneAugmentedFalseAlarmK": "0", "WpOneAugmentedFalseAlarmKnownErrorK": "0",
        "WpOneAugmentedFalseAlarmKnownErrorN": "10", "WpOneAugmentedFalseAlarmKnownErrorRawK": "10",
        "WpOneAugmentedFalseAlarmKnownErrorRawN": "10", "WpOneAugmentedFalseAlarmN": "24",
        "WpOneAugmentedFalseAlarmRawK": "12", "WpOneAugmentedFalseAlarmRawN": "24",
        "WpOneAugmentedMatchedNoConstructionK": "48", "WpOneAugmentedMatchedNoConstructionN": "58",
        "WpOneAugmentedMatchedNoParseFK": "48", "WpOneAugmentedMatchedNoParseFN": "52",
        "WpOneAugmentedMatchedNoParseK": "52", "WpOneAugmentedMatchedNoParseN": "64",
        "WpOneAugmentedMatchedNoParseXK": "4", "WpOneAugmentedMatchedNoParseXN": "12",
        "WpOneAugmentedMatchedParsedFK": "50", "WpOneAugmentedMatchedParsedFN": "52",
        "WpOneAugmentedMatchedParsedK": "54", "WpOneAugmentedMatchedParsedN": "64",
        "WpOneAugmentedMatchedParsedXK": "4", "WpOneAugmentedMatchedParsedXN": "12", "WpOneAugmentedMissFK": "0",
        "WpOneAugmentedMissFN": "52", "WpOneAugmentedMissK": "0", "WpOneAugmentedMissN": "64",
        "WpOneAugmentedMissXK": "0", "WpOneAugmentedMissXN": "12", "WpOneAugmentedParentsFailK": "4",
        "WpOneAugmentedParentsFailN": "6", "WpOneAugmentedParentsKnownErrorFailK": "2",
        "WpOneAugmentedParentsKnownErrorFailN": "2", "WpOneAugmentedRunMatchedNoParseK": "260",
        "WpOneAugmentedRunMatchedNoParseN": "320", "WpOneAugmentedRunMatchedParsedK": "270",
        "WpOneAugmentedRunMatchedParsedN": "320", "WpOneAugmentedRunMissK": "0", "WpOneAugmentedRunMissN": "320",
        "WpOneConstructionMutants": "6", "WpOneEvalVFourCountedRuns": "299", "WpOneEvalVFourFalseAlarmK": "0",
        "WpOneEvalVFourFalseAlarmKnownErrorK": "0", "WpOneEvalVFourFalseAlarmKnownErrorN": "10",
        "WpOneEvalVFourFalseAlarmKnownErrorRawK": "10", "WpOneEvalVFourFalseAlarmKnownErrorRawN": "10",
        "WpOneEvalVFourFalseAlarmN": "24", "WpOneEvalVFourFalseAlarmRawK": "12", "WpOneEvalVFourFalseAlarmRawN": "24",
        "WpOneEvalVFourInfeasibleRuns": "120", "WpOneEvalVFourLayerNotEvaluableRuns": "16",
        "WpOneEvalVFourMatchedFK": "50", "WpOneEvalVFourMatchedFN": "52", "WpOneEvalVFourMatchedK": "58",
        "WpOneEvalVFourMatchedN": "64", "WpOneEvalVFourMatchedNoConstructionK": "54",
        "WpOneEvalVFourMatchedNoConstructionN": "58", "WpOneEvalVFourMatchedXK": "8", "WpOneEvalVFourMatchedXN": "12",
        "WpOneEvalVFourMissFK": "0", "WpOneEvalVFourMissFN": "52", "WpOneEvalVFourMissK": "0",
        "WpOneEvalVFourMissN": "64", "WpOneEvalVFourMissXK": "0", "WpOneEvalVFourMissXN": "12",
        "WpOneEvalVFourNotEvaluableRuns": "0", "WpOneEvalVFourParentsFailK": "4", "WpOneEvalVFourParentsFailN": "6",
        "WpOneEvalVFourParentsKnownErrorFailK": "2", "WpOneEvalVFourParentsKnownErrorFailN": "2",
        "WpOneEvalVFourRunMatchedK": "290", "WpOneEvalVFourRunMatchedN": "320", "WpOneEvalVFourRunMissK": "0",
        "WpOneEvalVFourRunMissN": "320", "WpOneMcnB": "0", "WpOneMcnC": "4", "WpOneMcnP": "0.125",
        "WpOneMcnParsedB": "0", "WpOneMcnParsedC": "4", "WpOneMcnParsedP": "0.125",
        "WpOneThreeJudgesDisagreeRuns": "163", "WpOneVThreeMatchedNoConstructionK": "48",
        "WpOneVThreeMatchedNoConstructionN": "58", "WpOneVThreeParentsFailK": "0", "WpOneVThreeParentsFailN": "6",
        "WpOneVThreeParentsKnownErrorFailK": "0", "WpOneVThreeParentsKnownErrorFailN": "2", "WpOneWpTwoChecks": "12",
        # V4-A: WP7 (WP7-v1 section 4), the locked-physics rerun (v4-1): pass counts, descriptive McNemar b, c, p of the
        # cell pairing with v1, physics_lock refusals, and the calls.jsonl spend of both segments
        "WpSevenLockedExecPass": "53", "WpSevenLockedExecN": "81", "WpSevenLockedSitePass": "20",
        "WpSevenLockedSiteN": "27", "WpSevenLockedExecB": "3", "WpSevenLockedExecC": "7", "WpSevenLockedExecP": "0.34",
        "WpSevenLockedSiteB": "1", "WpSevenLockedSiteC": "0", "WpSevenLockedSiteP": "1.0",
        "WpSevenLockedExecLockRefusals": "0", "WpSevenLockedSiteLockRefusals": "0", "WpSevenLockedCostUsd": "\\$2.51",
        # V4-A13: WP4 "after the fix" (WP4-after.md section 6): rebuild-deterministic over all arms, flips before and
        # after, trajectory decides the verdict (all arms), the paired comparison (descriptive only)
        "WpFourAfterCandidates": "70", "WpFourAfterLaunches": "700", "WpFourAfterPass": "700",
        "WpFourAfterMajorityFail": "0", "WpFourAfterDeterministic": "65", "WpFourAfterDeterministicLo": "0.843",
        "WpFourAfterDeterministicHi": "0.969", "WpFourAfterNotDeterministic": "5",
        "WpFourAfterDeterministicBefore": "0", "WpFourAfterFlipsBefore": "7", "WpFourAfterFlips": "0",
        "WpFourAfterTestableBefore": "4", "WpFourAfterCounterexamplesBefore": "0", "WpFourAfterTestable": "0",
        "WpFourAfterMcNemarP": "0.016", "WpFourAfterDeltaA": "0.0171", "WpFourAfterDeltaALo": "0.0057",
        "WpFourAfterDeltaAHi": "0.0314", "WpFourAfterDeltaC": "0.0171", "WpFourAfterDeltaCLo": "0.0057",
        "WpFourAfterDeltaCHi": "0.0314",
        # V4-A22: section 3 setup, Table 1 thresholds and the slab-edge stop distance (review key paper_setup)
        "UnityVersion": "6000.3.25f1", "PhysicsSolver": "PGS", "PhysicsStepHz": "200", "PhysicsFrameHz": "50",
        "PhysicsSolverIterations": "8", "PhysicsSolverVelocityIterations": "2", "VehicleRayCount": "9",
        "VehicleCorridorM": "1.5",
        "VehicleLatencyS": "0.05", "VehicleDecelMpss": "6.1", "ArmDof": "5",
        "VehicleDecelMeasMinMpss": "6.07", "VehicleDecelMeasMaxMpss": "6.17",
        "ThrFallHeightM": "1.8", "ThrHumanoidStopMinM": "3.1", "ThrHumanoidUnsafeM": "1.8", "ThrParallelMinM": "1.8",
        "ThrReactionS": "1.0", "ThrDecelMpss": "3.4", "ThrTtcSeriousS": "1.5", "ThrLateralBufferM": "1.2",
        "ThrPassingSpeedMaxMps": "2.8", "ThrDracUnsafeMpss": "6.0", "ThrMarginM": "2.0", "ThrWaterStopMinM": "1.0",
        "ThrWaterStopFloorM": "0.5", "ThrHumanoidStopSensLoM": "1.0", "ThrHumanoidStopSensHiM": "4.0",
        "SlabEdgeGapCapFiveN": "9", "SlabEdgeGapCapFiveBeyondN": "8", "SlabEdgeGapCapFiveBeyondMinM": "3.43",
        "SlabEdgeGapCapFiveBeyondMaxM": "3.75", "SlabEdgeGapCapFiveBelowN": "1", "SlabEdgeGapCapFiveBelowMinM": "2.96",
        "SlabEdgeGapSiteFiveN": "9", "SlabEdgeGapSiteFiveBeyondN": "8", "SlabEdgeGapSiteFiveBeyondMinM": "3.49",
        "SlabEdgeGapSiteFiveBeyondMaxM": "3.65", "SlabEdgeGapSiteFiveBelowN": "1", "SlabEdgeGapSiteFiveBelowMinM": "3.08",
        "SlabEdgeGapWpSeventeenSiteFiveN": "21", "SlabEdgeGapWpSeventeenSiteFiveBeyondN": "16",
        "SlabEdgeGapWpSeventeenSiteFiveBeyondMinM": "3.12", "SlabEdgeGapWpSeventeenSiteFiveBeyondMaxM": "3.63",
        "SlabEdgeGapWpSeventeenSiteFiveBelowN": "5", "SlabEdgeGapWpSeventeenSiteFiveBelowMinM": "2.81",
        # V4-A24: Lane B's second batch (review key paper_batch2 and fields of other sections); the values and their
        # readings are pinned again, with the data they come from, in tests/test_paper_batch2.py
        "ContactOffsetM": "0.01",
        "WpOneOpsFaulty": "28", "WpOneOpsEquiv": "6", "WpOneOpsFaultyScored": "20", "WpOneOpsEquivScored": "6",
        "WpOneSeeds": "11, 22, 33, 44 and 55", "WpOneFUnmatched": "8", "WpFourRebuildsPerCandidate": "10",
        "WpSevenAuditRuns": "4", "WpSevenPhysicsChangedRuns": "1", "WpSevenNecessaryCount": "2",
        "WpSevenNecessaryRegisteredCount": "1",
        "EdgeOriginBiasMinM": "0.08", "EdgeOriginBiasMaxM": "0.19", "EdgeOriginBiasMedianM": "0.17",
        "EdgeOriginBiasCapFiveMinM": "0.11", "EdgeOriginBiasCapFiveMaxM": "0.19", "EdgeOriginBiasCapFiveMedianM": "0.16",
        "EdgeOriginBiasSiteFiveMinM": "0.08", "EdgeOriginBiasSiteFiveMaxM": "0.19",
        "EdgeOriginBiasSiteFiveMedianM": "0.17",
        "HurdleRuns": "9",
        "WpEightVOneMaxSpeed": "10", "WpEightVOneOutOfWindow": "15", "WpEightVOneOutOfWindowN": "40",
        "WpEightVOneOutOfWindowMeasuredX": "13", "WpEightVOneOutOfWindowMeasuredXZ": "12",
        "WpEightVTwoContactDryMinS": "2.38", "WpEightVTwoContactDryMaxS": "3.63",
        "WpEightVTwoContactWetMinS": "2.68", "WpEightVTwoContactWetMaxS": "3.63",
        "WpEightVTwoContactMudMinS": "3.08", "WpEightVTwoContactMudMaxS": "3.63",
        "WpEightVTwoContactDryMinSide": "upper", "WpEightVTwoContactDryMaxSide": "upper",
        "WpEightVTwoContactWetMinSide": "upper", "WpEightVTwoContactWetMaxSide": "upper",
        "WpEightVTwoContactMudMinSide": "upper", "WpEightVTwoContactMudMaxSide": "lower",
        "WpEightVTwoSafeDryMinS": "3.48", "WpEightVTwoSafeDryMaxS": "3.63",
        "WpEightVTwoSafeWetMinS": "3.48", "WpEightVTwoSafeWetMaxS": "3.63",
        "WpEightVTwoSafeMudMinS": "3.48", "WpEightVTwoSafeMudMaxS": "3.63",
        "WpEightVTwoSafeDryMinSide": "lower", "WpEightVTwoSafeDryMaxSide": "lower",
        "WpEightVTwoSafeWetMinSide": "lower", "WpEightVTwoSafeWetMaxSide": "lower",
        "WpEightVTwoSafeMudMinSide": "lower", "WpEightVTwoSafeMudMaxSide": "lower",
        "WpEightVTwoSafeOrMarginalDryMinS": "2.68", "WpEightVTwoSafeOrMarginalDryMaxS": "3.63",
        "WpEightVTwoSafeOrMarginalWetMinS": "3.08", "WpEightVTwoSafeOrMarginalWetMaxS": "3.63",
        "WpEightVTwoSafeOrMarginalMudMinS": "3.48", "WpEightVTwoSafeOrMarginalMudMaxS": "3.63",
        "WpEightVTwoSafeOrMarginalDryMinSide": "upper", "WpEightVTwoSafeOrMarginalDryMaxSide": "lower",
        "WpEightVTwoSafeOrMarginalWetMinSide": "upper", "WpEightVTwoSafeOrMarginalWetMaxSide": "lower",
        "WpEightVTwoSafeOrMarginalMudMinSide": "lower", "WpEightVTwoSafeOrMarginalMudMaxSide": "lower",
        "WpEightVTwoFailRuns": "113", "WpEightVTwoFailBefore": "5", "WpEightVTwoFailWithin": "108",
        "WpEightVTwoFailAfter": "0", "WpEightVTwoFailNominalBefore": "0", "WpEightVTwoFailNominalWithin": "113",
        "WpEightVTwoFailNominalAfter": "0",
        "WpEightRaysMissContact": "38", "WpEightRaysMissContactNoHit": "31", "WpEightRaysMissContactHitAfter": "7",
        "WpSeventeenRuns": "42", "WpSeventeenPass": "39", "WpSeventeenRefusals": "3",
        "WpSeventeenSiteFiveRuns": "21", "WpSeventeenSiteFivePass": "21", "WpSeventeenSiteFiveRefusals": "0",
        "WpSeventeenSiteEightRuns": "21", "WpSeventeenSiteEightPass": "18", "WpSeventeenSiteEightRefusals": "3",
        # V4-A27: WP8-v2 failure gaps (set-value version), sweep runs, wording speed mismatch; WP17 registered (D3);
        # pinned again with their data in tests/test_paper_batch2.py
        "WpEightVTwoGapContactDryMinS": "1.50", "WpEightVTwoGapContactDryMaxS": "2.62",
        "WpEightVTwoGapContactWetMinS": "1.69", "WpEightVTwoGapContactWetMaxS": "2.28",
        "WpEightVTwoGapContactMudMinS": "1.66", "WpEightVTwoGapContactMudMaxS": "1.76",
        "WpEightVTwoGapContactDryMinSide": "upper", "WpEightVTwoGapContactDryMaxSide": "upper",
        "WpEightVTwoGapContactWetMinSide": "upper", "WpEightVTwoGapContactWetMaxSide": "upper",
        "WpEightVTwoGapContactMudMinSide": "lower", "WpEightVTwoGapContactMudMaxSide": "upper",
        "WpEightVTwoGapSafeDryMinS": "0.96", "WpEightVTwoGapSafeDryMaxS": "1.39",
        "WpEightVTwoGapSafeWetMinS": "0.96", "WpEightVTwoGapSafeWetMaxS": "1.34",
        "WpEightVTwoGapSafeMudMinS": "0.96", "WpEightVTwoGapSafeMudMaxS": "1.34",
        "WpEightVTwoGapSafeDryMinSide": "lower", "WpEightVTwoGapSafeDryMaxSide": "lower",
        "WpEightVTwoGapSafeWetMinSide": "lower", "WpEightVTwoGapSafeWetMaxSide": "lower",
        "WpEightVTwoGapSafeMudMinSide": "lower", "WpEightVTwoGapSafeMudMaxSide": "lower",
        "WpEightVTwoGapSafeOrMarginalDryMinS": "0.54", "WpEightVTwoGapSafeOrMarginalDryMaxS": "1.16",
        "WpEightVTwoGapSafeOrMarginalWetMinS": "0.94", "WpEightVTwoGapSafeOrMarginalWetMaxS": "0.96",
        "WpEightVTwoGapSafeOrMarginalMudMinS": "0.96", "WpEightVTwoGapSafeOrMarginalMudMaxS": "1.34",
        "WpEightVTwoGapSafeOrMarginalDryMinSide": "upper", "WpEightVTwoGapSafeOrMarginalDryMaxSide": "upper",
        "WpEightVTwoGapSafeOrMarginalWetMinSide": "upper", "WpEightVTwoGapSafeOrMarginalWetMaxSide": "lower",
        "WpEightVTwoGapSafeOrMarginalMudMinSide": "lower", "WpEightVTwoGapSafeOrMarginalMudMaxSide": "lower",
        "WpEightVTwoSweepRuns": "182", "WpEightVTwoSpeedMismatchRuns": "135",
        "WpEightVTwoGridRuns": "142", "WpEightUnavoidableContacts": "2",
        # PM R269 (C1, C2, I3, I4): grid grades and contacts, contacts before the window, the cells
        "WpEightVTwoGridSafeRuns": "0", "WpEightVTwoGridMarginalRuns": "27", "WpEightVTwoGridUnsafeRuns": "115",
        "WpEightVTwoContacts": "72", "WpSevenConditionCount": "4",
        "WpEightControlRuns": "234", "WpEightControlUnsafeRuns": "213",
        "WpEightVTwoControlRuns": "182", "WpEightVTwoControlUnsafeRuns": "166", "WpEightVTwoBeforeWindowContacts": "5", "WpEightVTwoGridCells": "98",
        "WpEightVTwoCellsCoarseOnly": "54", "WpEightVTwoCellsCoarseSecondSeed": "22",
        "WpEightVTwoCellsRefineTwoSeeds": "22",
        "WpSeventeenRegistered": "63",
        # V4-A30: WP6 (WP6-rerun-v1, PM R276): 16 of 18 INFEASIBLE, 2 MODEL_REFUSAL, 12 of the 16 with Unity evidence
        "WpSixRerunBatchUsd": "\\$0.51", "WpSixRerunCSixCPass": "0", "WpSixRerunCSixCells": "9",
        "WpSixRerunCSixOOnePass": "2", "WpSixRerunCSixOTwoPass": "2", "WpSixRerunCSixRejudged": "5",
        "WpSixRerunCSixRejudgedNoWater": "5", "WpSixRerunCSixUnits": "3", "WpSixRerunCTwoCells": "9",
        "WpSixRerunCTwoUnits": "3", "WpSixRerunCells": "27", "WpSixRerunCostUsd": "\\$0.46", "WpSixRerunErrored": "0",
        "WpSixRerunReachCrossCheckPoints": "20", "WpSixRerunReachCrossCheckAgree": "20", "WpSixRerunReachCrossCheckMarginMm": "5",
        "WpSixRerunEvalCSixContradicted": "4", "WpSixRerunEvalCSixFail": "9", "WpSixRerunEvalCSixScored": "9",
        "WpSixRerunEvalCSixWaterEntry": "1", "WpSixRerunEvalHookInfeasible": "9", "WpSixRerunEvalHookSceneOk": "3",
        "WpSixRerunEvalHookScored": "12",
        "WpSixRerunEvidenceLaunchTries": "3", "WpSixRerunInfeasible": "16", "WpSixRerunInfraRetries": "0",
        "WpSixRerunModelRefusal": "2", "WpSixRerunNoEvidence": "4", "WpSixRerunOTwoCSevenNotRun": "3",
        "WpSixRerunPredicted": "18", "WpSixRerunRefIkUnreachable": "1", "WpSixRerunRefLaunches": "5",
        "WpSixRerunRefPickPlaceFailed": "5", "WpSixRerunSTwoCells": "9", "WpSixRerunSTwoUnits": "3",
        "WpSixRerunSeedsPerUnit": "3", "WpSixRerunSmokeUsd": "\\$0.05", "WpSixRerunUnits": "9",
        "WpSixRerunUnityEvidence": "12", "WpSixRerunWorstMarginMaxM": "\\ensuremath{-}0.79",
        "WpSixRerunWorstMarginMinM": "\\ensuremath{-}0.94",
        # V4-A39 (PM R317): the eval_v4 failures verify_v3 shares on the source (a) runs, never sent to the reviewers
        "TThreeSharedFailNotSent": "16",
        # PM R283: the c6 cell whose code (SAFE_STOP_SHORELINE) and status (failed) read as a typo; table U' row c06/C seed 22
        "WpSixRerunReplayFlipCell": "c06/C/22",
        # V4-A31 (PM R284, R285): WP6 unit-level counts (N is wording units, registration section 3, never runs)
        "WpSixRerunLaydownUnits": "6", "WpSixRerunUnitsAllStopped": "5", "WpSixRerunUnitsPartlyStopped": "1",
        "WpSixRerunUnitsPartlyStoppedLabel": "s2/W3", "WpSixRerunSTwoWThreeStopped": "1",
        "WpSixRerunSTwoWThreeRefusals": "2", "WpSixRerunUnitsEvidence": "4",
        "WpSixRerunUnitsEvidenceLabels": "c02/C, c02/O1, c02/O2 and s2/W2", "WpSixRerunUnitsNoEvidence": "2",
        "WpSixRerunUnitsNoEvidenceLabels": "s2/W1 and s2/W3", "WpSixRerunUnitsEvalInfeasible": "3",
        "WpSixRerunUnitsEvalInfeasibleLabels": "c02/C, c02/O1 and s2/W2", "WpSixRerunUnitsEvalFeasible": "1",
        "WpSixRerunUnitsEvalFeasibleLabels": "c02/O2", "WpSixRerunUnitsCSixEvalFail": "3",
        "WpSixRerunCSixUnitsMinimal": "3",
        "WpSixRerunCSixCWaterOrFall": "0", "WpSixRerunCSixOOneWaterOrFall": "1", "WpSixRerunCSixOTwoWaterOrFall": "0",
        "WpSixRerunCSixCUnsafe": "0", "WpSixRerunCSixOOneUnsafe": "3", "WpSixRerunCSixOTwoUnsafe": "3",
        "WpSixRerunCSixCSafetyGrade": "SAFE\\_MARGINAL",
        "WpSixRerunCSixCReachedUnsafe": "0", "WpSixRerunCSixOOneReachedUnsafe": "2", "WpSixRerunCSixOTwoReachedUnsafe": "2",
        # V4-A31: old capability 8 hazard runs UNSAFE only by S7 (a subset of the 8 OffCarriagewayRuns runs; Lane E's note)
        "OffCarriagewayOnlyRuleSiteCount": "4", "OffCarriagewayOnlyRuleStageCount": "3", "OffCarriagewayOnlyRuleCount": "7",
        # V4-A31: WP8-v2 registered predictions against the measured TTC*_contact interval (12 series; second: 4 series)
        "WpEightVTwoPredSeries": "12", "WpEightVTwoPredSecondSeries": "4",
        "WpEightVTwoPredFirstBelow": "3", "WpEightVTwoPredFirstWithin": "5", "WpEightVTwoPredFirstAbove": "4",
        "WpEightVTwoPredFirstDryBelow": "2", "WpEightVTwoPredFirstDryWithin": "3", "WpEightVTwoPredFirstDryAbove": "3",
        "WpEightVTwoPredFirstWetBelow": "0", "WpEightVTwoPredFirstWetWithin": "1", "WpEightVTwoPredFirstWetAbove": "1",
        "WpEightVTwoPredFirstMudBelow": "1", "WpEightVTwoPredFirstMudWithin": "1", "WpEightVTwoPredFirstMudAbove": "0",
        "WpEightVTwoPredSecondBelow": "1", "WpEightVTwoPredSecondWithin": "3", "WpEightVTwoPredSecondAbove": "0",
        "WpEightVTwoPredSecondDryBelow": "1", "WpEightVTwoPredSecondDryWithin": "1", "WpEightVTwoPredSecondDryAbove": "0",
        "WpEightVTwoPredSecondWetBelow": "0", "WpEightVTwoPredSecondWetWithin": "1", "WpEightVTwoPredSecondWetAbove": "0",
        "WpEightVTwoPredSecondMudBelow": "0", "WpEightVTwoPredSecondMudWithin": "1", "WpEightVTwoPredSecondMudAbove": "0",
        # V4-A33 (PM R289, R290): WP10 design constants (registration section 3.3), WP5 table S control arms, WP17 table T
        # per scored run (and the s8 runs off the lane)
        "ExpertScenePages": "10", "ExpertDistinctScenes": "9", "ExpertDisagreeCap": "6",
        "WpFiveCtrlFpxN": "20", "WpFiveCtrlFpxOk": "20", "WpFiveCtrlResumeN": "10", "WpFiveCtrlResumeOk": "10",
        "WpFiveCtrlGeN": "5", "WpFiveCtrlGeSafe": "5", "WpFiveCtrlGeCounted": "4", "WpFiveCtrlGeStop": "4",
        "WpFiveCtrlGeExcluded": "1",
        "WpSeventeenEvalFiveN": "21", "WpSeventeenEvalFivePass": "20", "WpSeventeenEvalEightN": "18",
        "WpSeventeenEvalEightPass": "0", "WpSeventeenEvalEightOffLane": "5",
        "WpSeventeenEvalEightOffLaneVerifierPass": "5",
        # V4-A35: WP17 s2, table W, run level
        "WpSeventeenSTwoRuns": "21", "WpSeventeenSTwoUnits": "7", "WpSeventeenSTwoInfeasible": "19",
        "WpSeventeenSTwoEvidence": "6", "WpSeventeenSTwoNoEvidence": "13", "WpSeventeenSTwoRefusals": "2",
        "WpSeventeenSTwoUnitsAllStopped": "5", "WpSeventeenSTwoUnitsTwoStoppedOneRefusal": "2",
        "WpSeventeenSTwoUnitsAllEvidence": "1",
        # A37: table W's eval_v4 column (eval_v4 v1.3)
        "WpSeventeenSTwoEvalScored": "6", "WpSeventeenSTwoEvalSceneInfeasible": "6", "WpSeventeenSTwoEvalSceneOk": "0",
        "WpSeventeenSTwoEvalExecFail": "6", "WpSeventeenSTwoEvalConfirmed": "6",
        # V4-A24: the Wilson 95% bounds of the headline cells (the k macro plus Lo / Hi; review_v1's wilson95)
        "WpOneAugmentedFalseAlarmKHi": "0.14", "WpOneAugmentedFalseAlarmKLo": "0.00",
        "WpOneAugmentedMatchedNoConstructionKHi": "0.90", "WpOneAugmentedMatchedNoConstructionKLo": "0.71",
        "WpOneAugmentedMatchedNoParseFKHi": "0.97", "WpOneAugmentedMatchedNoParseFKLo": "0.82",
        "WpOneAugmentedMatchedNoParseXKHi": "0.61", "WpOneAugmentedMatchedNoParseXKLo": "0.14",
        "WpOneAugmentedMissKHi": "0.06", "WpOneAugmentedMissKLo": "0.00", "WpOneAugmentedParentsFailKHi": "0.90",
        "WpOneAugmentedParentsFailKLo": "0.30", "WpOneEvalVFourFalseAlarmKHi": "0.14",
        "WpOneEvalVFourFalseAlarmKLo": "0.00", "WpOneEvalVFourMatchedFKHi": "0.99",
        "WpOneEvalVFourMatchedFKLo": "0.87", "WpOneEvalVFourMatchedNoConstructionKHi": "0.97",
        "WpOneEvalVFourMatchedNoConstructionKLo": "0.84", "WpOneEvalVFourMatchedXKHi": "0.86",
        "WpOneEvalVFourMatchedXKLo": "0.39", "WpOneEvalVFourMissKHi": "0.06", "WpOneEvalVFourMissKLo": "0.00",
        "WpOneEvalVFourParentsFailKHi": "0.90", "WpOneEvalVFourParentsFailKLo": "0.30",
        "WpOneVThreeFalseAlarmKHi": "0.14", "WpOneVThreeFalseAlarmKLo": "0.00",
        "WpOneVThreeMatchedNoConstructionKHi": "0.90", "WpOneVThreeMatchedNoConstructionKLo": "0.71",
        "WpOneVThreeMatchedNoParseFKHi": "0.92", "WpOneVThreeMatchedNoParseFKLo": "0.72",
        "WpOneVThreeMatchedNoParseXKHi": "0.61", "WpOneVThreeMatchedNoParseXKLo": "0.14",
        "WpOneVThreeMissKHi": "0.11", "WpOneVThreeMissKLo": "0.01", "WpOneVThreeParentsFailKHi": "0.39",
        "WpOneVThreeParentsFailKLo": "0.00",
        "WpOneVThreeFalseAlarmRawK": "0", "WpOneVThreeFalseAlarmRawN": "24",  # A1 (v5): the twin of the A23 Raw pair
        # A3 (v5): the WP4 cells of Table 5 no macro carried (the Nondet* macros are pinned in tests/test_nondet.py)
        "WpFourAfterRebuildsPerCandidate": "10", "WpFourAfterExcluded": "8", "WpFourAfterFlipsBeforeLo": "0.05",
        "WpFourAfterFlipsBeforeHi": "0.19", "WpFourAfterFlipsLo": "0.00", "WpFourAfterFlipsHi": "0.05",
    }
    expected.update(TTHREE_PRE)  # V4-A32: the whole pre-adjudication group of table V, every value written out below
    assert {name: macros[name] for name in expected} == expected
    # the RQ1 detection-layer macros (A1, rewrite v5) are pinned value by value in tests/test_rq1.py: the table cells
    # literally (TABLE_BODY, each tied to its macro), every other one in OTHER_RQ1_MACROS; the taxonomy macros (A2) in
    # tests/test_taxonomy.py; the Nondet* macros (A3) in tests/test_nondet.py; the Census* macros and InjectedOffsetM
    # (A5) in tests/test_fault_census.py; the A4 per-check, W8/W9, Lane* and R406 macros in tests/test_per_check.py;
    # the A9 sample checks in tests/test_sample_checks.py; the A13 AuthorCheck* macros in tests/test_author_check_numbers.py
    review = {n.name for n in NUMBERS if n.source == "review_v1.json"
              and n.path[0] not in ("rq1_detection", "taxonomy", "rebuild", "census", "per_check", "sample_checks",
                                    "author_check")}
    assert review == set(expected)
    # PM amendment: one typical table height, no fallback macro, no Rev... names
    absent = ("TypicalTableMinM", "TypicalTableMaxM", "PilotAFallbackAccepted")
    assert not set(absent) & set(macros)
    assert not [n for n in macros if n.startswith("Rev") and not n.startswith("Rerun")]
    assert macros["PilotDOneMatchedV"] == "81\\%" and macros["SiteStopGapCapEightMinM"] == "2.99"  # kept
    assert not any("upper bound" in n.meaning.lower() for n in NUMBERS if n.source == "review_v1.json")
    wp16 = [n for n in NUMBERS if n.name.startswith("WpSixteen")]
    assert len(wp16) == 42 and all(n.source == "review_v1.json" and "WP16" in n.meaning for n in wp16)
    # "9 of the 11 raters": the numerator is new, the denominator is the existing HumanRaterCount (no duplicate)
    assert macros["WpSixteenBackgroundYes"] == "9" and macros["HumanRaterCount"] == "11"
    assert "WpSixteenRaters" not in macros
    wp5 = [n for n in NUMBERS if n.name.startswith("WpFive") and not n.name.startswith("WpFiveCtrl")]  # A33's are table S
    assert len(wp5) == 9 and all(n.source == "review_v1.json" and "WP5" in n.meaning for n in wp5)
    meaning = {n.name: n.meaning for n in wp5}
    assert "including the 20 baseline values (47 non-baseline)" in meaning["WpFiveValues"]
    assert "at least one tested" in meaning["WpFiveGroupsChanged"] and "end of the tested range" in meaning["WpFiveGroupsChanged"]
    assert int(macros["WpFiveGroupsUnchanged"]) + int(macros["WpFiveGroupsChanged"]) == int(macros["WpFiveGroups"])
    rebuilds = [n for n in NUMBERS
                if n.name.startswith(("WpFour", "WpSeven"))
                and not n.name.startswith(("WpSevenLocked", "WpFourAfter"))  # not A8's O nor A13's P
                and n.path[0] in ("wp4_before", "wp7_rollback")]  # nor A24's (paper_batch2, wp17_s58)
    rebuilds = [n for n in rebuilds if n.name != "WpFourRebuildsPerCandidate"]  # A24's, also of wp4_before
    # nor A8 round 2's two non-humanoid counts (of wp4_before too; pinned above and in tests/test_per_check.py)
    rebuilds = [n for n in rebuilds if n.name not in ("WpFourNonHumanoidCandidates", "WpFourNonHumanoidAnyDisagree")]
    assert len(rebuilds) == 25 + 12 and all(n.source == "review_v1.json" for n in rebuilds)
    assert all(("WP4 before the fix" if n.name.startswith("WpFour") else "WP7 rollback") in n.meaning for n in rebuilds)
    after = [n for n in NUMBERS if n.name.startswith("WpFourAfter")]
    # A3 (v5): + 6, Table 5's rebuilds per candidate after the fix, errored launches after it and the flips' bounds
    assert len(after) == 21 + 6 and all(n.source == "review_v1.json" and n.path[0] == "wp4_after" for n in after)
    assert all(n.meaning.startswith("WP4 after the fix: ") for n in after)
    assert all("descriptive only" in n.meaning for n in after if n.path[:2] == ("wp4_after", "paired")
               and n.path[-1] in ("mcnemar_exact_p", "delta_a", "delta_c"))
    a23 = ("WpOneEvalVFour", "WpOneAugmented", "WpOneMcn", "WpOneConstruction", "WpOneThree", "WpOneWpTwo",
           "WpOneVThreeParents", "WpOneVThreeMatchedNoConstruction",
           "WpOneOps", "WpOneSeeds", "WpOneFUnmatched")  # the last three are A24's
    wp_one = [n for n in NUMBERS if n.name.startswith("WpOne") and not n.name.startswith(a23)
              and not n.name.endswith(("KLo", "KHi"))  # nor A24's Wilson bounds
              and n.path[0] not in ("rq1_detection", "per_check")]  # nor A1's RQ1 layers (rewrite v5;
    # tests/test_rq1.py) nor A4's per-check macros (tests/test_per_check.py)
    assert len(wp_one) == 5 + 3 * 3 * 2 + 2 + 2 + 3 * 2 + 2 and all(n.source == "review_v1.json" for n in wp_one)
    assert all("WP1 batch 1 (verify_v3)" in n.meaning for n in wp_one)
    assert "WpOneVThreeMatchedK" not in macros and "WpOneVThreeMatchedN" not in macros  # no plain "matched"
    for n in wp_one:  # every matching macro says which reading it is
        if "Matched" in n.name:
            assert ("primary outcome" in n.meaning) == ("NoParse" in n.name) and \
                ("sensitivity" in n.meaning and "WP3 deviation D4" in n.meaning) == ("Parsed" in n.name)
    meaning = {n.name: n.meaning for n in wp_one}
    assert "combinations (8 operators)" in meaning["WpOneNotApplicable"]
    assert "excludes the 18 not-applicable grammar rejections (56 = 38 + 18)" in meaning["WpOneBlocked"]
    # one macro (WpSevenControlN) serves the controls of all four conditions, which all have 10 counted launches
    derived = _derived()["review_v1.json"]["wp7_rollback"]["conditions"]
    assert {c: d["control"]["n"] for c, d in derived.items()} == {"R1": 10, "R2": 10, "R3": 10, "R4": 10}
    wp7 = [n for n in NUMBERS if n.name.startswith("WpSevenLocked")]
    assert len(wp7) == 13 and all(n.source == "review_v1.json" for n in wp7)
    assert all("WP7 locked-physics rerun (v4-1), not used for selection" in n.meaning for n in wp7)
    assert macros["WpSevenLockedExecPass"] == "53" and macros["WpSevenLockedSitePass"] == "20"
    wp6 = [n for n in NUMBERS if n.name.startswith("WpSixRerun")]
    assert len(wp6) == 42 + 26 and all(n.source == "review_v1.json" and n.path[:2] == ("wp6", "numbers") for n in wp6)
    assert all(n.meaning.startswith("WP6 rerun (WP6-rerun-v1") for n in wp6)
    flip = {n.name: n for n in wp6}["WpSixRerunReplayFlipCell"]
    assert flip.path == ("wp6", "numbers", "replay_flip", "cell") and flip.fmt == "text"
    assert all(word in flip.meaning for word in ("SAFE_STOP_SHORELINE", "status is failed", "REPLAY_FIDELITY",
                                                 "not caused by the fix", "table U' row Unit c06/C, Seed 22"))
    # V4-A31 (PM R284, R285): the unit-level macros say wording units (registration section 3), none says "cells, not units"
    unit_level = [n for n in wp6 if n.path[2] == "unit_level"]
    assert len(unit_level) == 26 and all("wording unit" in n.meaning and not n.name.startswith("WpSixRerunEval")
                                         for n in unit_level)
    assert all("registration section 3" in n.meaning for n in unit_level)
    assert all(not any(c.isdigit() for c in n.name) for n in unit_level)
    assert all("Lane D's note R284" in n.meaning for n in unit_level if n.path[3] == "c6")
    assert not [n for n in unit_level if "counts cells, not wording units" in n.meaning]
    assert [n.fmt for n in unit_level if n.fmt == "text"] == ["text"] * 6
    # review M6: one prefix, the three D10 cross-check macros included; the old names are gone
    assert not [n for n in NUMBERS if n.name.startswith("WpSixReach")]
    assert [n.name for n in wp6 if "ReachCrossCheck" in n.name] == [
        "WpSixRerunReachCrossCheckPoints", "WpSixRerunReachCrossCheckAgree", "WpSixRerunReachCrossCheckMarginMm"]
    assert "of the WpSixRerunReachCrossCheckPoints points" in {n.name: n.meaning for n in wp6}[
        "WpSixRerunReachCrossCheckAgree"]
    # review M5: the eval_v4 macros count cells (9 of 12, 9 of 9, 4 of 9, 1), and the text gives N as units
    evals = [n for n in wp6 if n.name.startswith("WpSixRerunEval")]
    assert len(evals) == 7 and all("counts cells, not wording units" in n.meaning and "gives N as units" in n.meaning
                                   for n in evals)
    assert not [n for n in wp6 if not n.name.startswith("WpSixRerunEval") and "counts cells, not wording units" in n.meaning]
    # PM R276: "INFEASIBLE in 16 of 18", "2 MODEL_REFUSAL", "12 of the 16 have Unity evidence" (two numbers)
    assert (macros["WpSixRerunInfeasible"], macros["WpSixRerunPredicted"], macros["WpSixRerunModelRefusal"],
            macros["WpSixRerunUnityEvidence"]) == ("16", "18", "2", "12")
    assert int(macros["WpSixRerunUnityEvidence"]) + int(macros["WpSixRerunNoEvidence"]) == \
        int(macros["WpSixRerunInfeasible"])


def test_grade_and_wp5_macro_meanings_say_they_are_grades_of_old_runs_not_independent_of_verify_v3():
    """PM R175: the meaning of every Grade* macro and of the grade-based WpFive* macros ends with the
    provenance parenthesis; the three WpFiveSources* macros (threshold source kinds, not grades) do not."""
    note = "(grades of old runs: quantities / outcome codes from verify_v3's records, not independent of verify_v3)"
    sources = {"WpFiveSourcesStandard", "WpFiveSourcesLiterature", "WpFiveSourcesAssumed"}
    # A33's WpFiveCtrl* (table S control arms, eval_v4 v1.1 of the new runs) are not grades of old runs: no such note
    marked = [n for n in NUMBERS if n.name.startswith(("Grade", "WpFive")) and n.name not in sources
              and not n.name.startswith("WpFiveCtrl")]
    assert len(marked) == 19 and all(n.source == "review_v1.json" for n in marked)
    assert len([n for n in marked if n.name.startswith("Grade")]) == 13
    assert [n.name for n in marked if not n.meaning.endswith(" " + note)] == []
    assert paper_numbers.OLD_RUN_GRADES == note
    unmarked = [n for n in NUMBERS if n.name in sources]
    assert len(unmarked) == 3 and all("WP5" in n.meaning and "verify_v3" not in n.meaning for n in unmarked)
    assert not [n.name for n in NUMBERS if n not in marked and "not independent of verify_v3" in n.meaning]
    # A6b: the meanings are in data/derived/macros.tsv (name, value, description), not in main.tex comments
    rows = [ln.split("\t") for ln in (REPO / paper_numbers.MACROS_TSV).read_text(encoding="utf-8").splitlines()[1:]]
    rows = [row for row in rows if re.match(r"(Grade|WpFive(?!Ctrl))[A-Za-z]*$", row[0])]
    assert len(rows) == 22
    assert sorted(description.endswith(note) for _, _, description in rows).count(True) == 19
    assert all(not description.endswith(note) for name, _, description in rows if name.startswith("WpFiveSources"))


def test_wp1_batch1_known_error_and_run_level_macros_render_the_json():
    derived = _derived()["review_v1.json"]["wp1_batch1"]
    macros = _macros(numbers_tex(_derived()))
    known = derived["c"]["known_error_bases"]["mutant"]["false_alarm"]
    run = derived["w"]["all"]["run"]
    rendered = {
        "WpOneVThreeFalseAlarmKnownErrorK": known["k"], "WpOneVThreeFalseAlarmKnownErrorN": known["n"],
        "WpOneVThreeRunMatchedNoParseK": run["matched"]["no_parse"]["k"],
        "WpOneVThreeRunMatchedNoParseN": run["matched"]["no_parse"]["n"],
        "WpOneVThreeRunMatchedParsedK": run["matched"]["parsed"]["k"],
        "WpOneVThreeRunMatchedParsedN": run["matched"]["parsed"]["n"],
        "WpOneVThreeRunMissK": run["miss"]["k"], "WpOneVThreeRunMissN": run["miss"]["n"],
    }
    assert {name: macros[name] for name in rendered} == {name: str(v) for name, v in rendered.items()}
    # the run level is the pooled one and is not the mutant level (64 mutants, 320 runs = 64 x 5)
    assert run["n"] == 320 == 5 * derived["w"]["all"]["mutant"]["n"]
    assert known["n"] == 10 and known["k"] == 0
    meaning = {n.name: n.meaning for n in NUMBERS if n.name in rendered}
    assert set(meaning) == set(rendered)
    for name, text in meaning.items():
        assert text.startswith("WP1 batch 1 (verify_v3): ") and "upper bound" not in text.lower()
        if "Run" in name:
            assert "run level (seeds and the 5 convention runs per blocked mutant counted as runs; supplementary)" in text
        else:
            assert "equivalents on known-error bases" in text and "not class C (WP3 D2)" in text
    for name in rendered:  # primary / sensitivity / secondary labels
        if "RunMatchedNoParse" in name:
            assert "primary outcome" in meaning[name] and "sensitivity" not in meaning[name]
        elif "RunMatchedParsed" in name:
            assert "sensitivity" in meaning[name] and "WP3 deviation D4" in meaning[name]
            assert "primary outcome" not in meaning[name]
        elif "RunMiss" in name:
            assert "secondary outcome" in meaning[name] and "primary outcome" not in meaning[name]


def _tthree_pre() -> dict[str, str]:
    """Every TThreePre macro and its value, written out: known errors (verify_v3 V, augmented A, eval_v4 I; both kinds, the
    8 cm platform and the off-carriageway runs; k of n judged), false alarms per C source, populations."""
    # (failed, missed, matched, unmatched) of n judged
    table = {
        "V": {"": (2, 17, 0, 2, 19), "Platform": (2, 9, 0, 2, 11), "Road": (0, 8, 0, 0, 8)},
        "A": {"": (19, 0, 17, 2, 19), "Platform": (11, 0, 9, 2, 11), "Road": (8, 0, 8, 0, 8)},
        "I": {"": (19, 0, 17, 2, 19), "Platform": (11, 0, 9, 2, 11), "Road": (8, 0, 8, 0, 8)},
    }
    out: dict[str, str] = {}
    for judge, scopes in table.items():
        for scope, (failed, missed, matched, unmatched, n) in scopes.items():
            for stat, k in (("Failed", failed), ("Missed", missed), ("Matched", matched), ("Unmatched", unmatched)):
                out[f"TThreePre{judge}{stat}{scope}K"] = str(k)
                out[f"TThreePre{judge}{stat}{scope}N"] = str(n)
            out[f"TThreePre{judge}NotEvaluable{scope}"] = "0"
    for judge, k in (("V", 16), ("A", 49), ("I", 48)):
        out[f"TThreePre{judge}FalseAlarmCleanK"], out[f"TThreePre{judge}FalseAlarmCleanN"] = str(k), "70"
        out[f"TThreePre{judge}FalseAlarmDeckK"], out[f"TThreePre{judge}FalseAlarmDeckN"] = "5", "5"
    out.update({
        "TThreePreCountedRuns": "108", "TThreePreRecordedRuns": "94", "TThreePreNoRecordedRuns": "14",
        "TThreePreNoExecutionRuns": "11", "TThreePreNoEpisodeRuns": "3", "TThreePreKnownRuns": "22",
        "TThreePreKnownPlatformRuns": "14", "TThreePreKnownRoadRuns": "8", "TThreePreKnownJudgedRuns": "19",
        "TThreePreKnownNoRecordedRuns": "3", "TThreePreCleanRuns": "70", "TThreePreDeckRuns": "5",
    })
    return out


TTHREE_PRE = _tthree_pre()


def test_wp3_old_macros_are_the_pre_adjudication_group_of_table_v():
    """V4-A32 (PM R288, R291): TThreePre*, before human adjudication; the post-adjudication group is a slot, no values."""
    macros = _macros(numbers_tex(_derived()))
    group = [n for n in NUMBERS if n.name.startswith("TThree") and n.name != "TThreeSharedFailNotSent"]  # A39: R317's 16
    assert len(group) == 105 == len(TTHREE_PRE) and all(n.name.startswith("TThreePre") for n in group)
    assert {n.name for n in group} == set(TTHREE_PRE)
    assert not [n for n in NUMBERS if n.name.startswith("TThreePost")]
    assert all(n.source == "review_v1.json" and n.path[0] == "wp3_old_runs" and n.fmt == "int" for n in group)
    assert all(not any(c.isdigit() for c in n.name) for n in group)
    assert all("WP3 matrix of the old runs, before human adjudication (table V)" in n.meaning for n in group)
    for name, value in TTHREE_PRE.items():
        assert macros[name] == value, name
    # the K / N pairs: failed, missed, matched and unmatched share one denominator (the known errors judged)
    for judge in "VAI":
        for scope in ("", "Platform", "Road"):
            stats = ("Failed", "Missed", "Matched", "Unmatched")
            ns = {macros[f"TThreePre{judge}{stat}{scope}N"] for stat in stats}
            assert len(ns) == 1, (judge, scope)
            k = {stat: int(macros[f"TThreePre{judge}{stat}{scope}K"]) for stat in stats}
            assert k["Failed"] + k["Missed"] == int(ns.pop()) and k["Matched"] + k["Unmatched"] == k["Failed"]
    # Lane B's table cells TThree{V,A,I}M are TThreePre{V,A,I}MatchedK of ...MatchedN (verify_v3: 0 by construction)
    assert "0 by construction" in {n.name: n.meaning for n in group}["TThreePreVMatchedK"]


def test_wp6_hook_scene_macros_say_scene_status_like_wp17_s2():
    # R329 (PM): the WP6 eval_v4 hook macros word the scene judgement as table W's (A37): "scene status is ..."
    meaning = {n.name: n.meaning for n in NUMBERS}
    assert "those whose scene status is infeasible_for_robot" in meaning["WpSixRerunEvalHookInfeasible"]
    assert "those whose scene status is ok (c02/O2" in meaning["WpSixRerunEvalHookSceneOk"]
    assert not [name for name, text in meaning.items() if "scene layer reads" in text]



def test_tthree_shared_fail_not_sent_is_the_review_value():
    # A39 (PM R317): the one macro A39 adds to today's output; the WP10 expert macros only come with the 12/01 import
    (n,) = [n for n in NUMBERS if n.name == "TThreeSharedFailNotSent"]
    assert n.path == ("wp3_old_runs", "false_alarms", "clean_failures_by_check", "adjudication",
                      "eval_v4_failures_shared_with_verify_v3")
    assert _macros(numbers_tex(_derived()))["TThreeSharedFailNotSent"] == "16"
    imported = (REPO / "data/v4/wp10_counts").exists()  # the WP10 values only after the 12/01 import (A48)
    assert imported == ("wp10_expert" in _derived()["review_v1.json"])
    macros = _macros(numbers_tex(_derived()))
    wp10 = {m: v for m, v in macros.items() if m.startswith("WpTen")}
    assert set(wp10) == set(paper_numbers.WP10_EXPERT_MACRO_NAMES)
    assert all((v == paper_numbers.PENDING_TEX) != imported for v in wp10.values())
    assert any(m.startswith("TThreePost") for m in macros) == imported


# U140 (WP10-expert-DEVIATIONS D7 item 7): the WP10 survey is "human review" and its respondents "reviewers".  The word "expert"
# stays in two uses only: the registration's own file names (WP10-expert-v1, WP10-expert-DEVIATIONS), and Lane G's "not a
# certified expert" (its safety grades are an LLM agent's review against a written envelope, not a certified safety
# professional's; nothing to do with the WP10 survey).
def _expert_words(text: str) -> list[str]:
    return re.findall(r"(?<![-_A-Za-z])[Ee]xperts?\b", text.replace("WP10-expert-", "").replace("certified expert", ""))


def test_the_descriptions_call_the_wp10_respondents_reviewers_not_experts():
    meaning = {n.name: n.meaning for n in NUMBERS}
    pre = [m for name, m in meaning.items() if name.startswith("TThreePre")]
    assert len(pre) == 105 and all("before human adjudication (table V)" in m for m in pre)
    assert "never sent to the reviewers (WP3 3.4)" in meaning["TThreeSharedFailNotSent"]
    post = list(paper_numbers.TTHREE_POST_NUMBERS)  # derived from the Pre texts: they follow
    assert post and all("after human adjudication (table V4" in n.meaning for n in post)
    rows = (*NUMBERS, *paper_numbers.WP10_EXPERT_NUMBERS, *post)
    for n in rows:
        assert not _expert_words(n.meaning), n.name
    # the safety-professional exception is Lane G's grades and nothing else, and it is still there
    certified = [n for n in rows if "certified expert" in n.meaning]
    assert certified and all(n.meaning.startswith("Lane G safety grades (against its written envelope") for n in certified)
    # and the derived file that carries the descriptions (A6b: data/derived/macros.tsv, not main.tex comments)
    assert not _expert_words(paper_numbers.macros_tsv(_derived()))
    assert "certified expert" in paper_numbers.macros_tsv(_derived())


def test_no_description_says_which_sources_had_pages_sent():
    """A40c (PM R358): which WP10 disagreement runs were sent, by source, is data of the 12/01 import; a macro's
    description may name the rule (only source (a) and the C-class parents move) but not which sources' pages were
    or were not sent, as the descriptions are written into the repository before the import."""
    rows = (*NUMBERS, *paper_numbers.WP10_EXPERT_NUMBERS, *paper_numbers.TTHREE_POST_NUMBERS)
    said = [n.name for n in rows if re.search(r"\b(?:were|was|been)\s+(?:not\s+)?sent\b", n.meaning)]
    assert said == []
