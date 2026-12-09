import json
import subprocess
from pathlib import Path

import pytest

from analysis import export_pilot_design
from analysis.export_pilot_design import (
    SITE_REF,
    SPECS,
    CLOSURE_METHOD,
    STAGE31_RC0,
    STAGE31_REF,
    ExportError,
    closure_artifact_trees,
    extract_closure,
    extract_constant,
    extract_dataclass_calls,
    extract_guide_cliff_drop,
    extract_reference_cliff,
    extract_site_design,
    extract_stop_gap_thresholds,
    main,
)
from analysis.manifest import verify_manifest

SOURCE = '''
PLAIN = {"a": 1, "b": (1, 2), "c": [3.5, None]}
ANNOTATED: dict[str, object] = {"x": 12, "seeds": (11, 22, 33), "s": "t"}
'''


def test_extract_plain_assignment():
    assert extract_constant(SOURCE, "PLAIN") == {"a": 1, "b": (1, 2), "c": [3.5, None]}


def test_extract_annotated_assignment():
    assert extract_constant(SOURCE, "ANNOTATED") == {"x": 12, "seeds": (11, 22, 33), "s": "t"}


def test_extract_missing_symbol():
    with pytest.raises(ExportError, match="NOPE"):
        extract_constant(SOURCE, "NOPE")


def test_extract_ignores_non_module_level():
    with pytest.raises(ExportError):
        extract_constant("def f():\n    PLAIN = 1\n", "PLAIN")


def test_extract_rejects_non_literal():
    with pytest.raises(ExportError, match="literal"):
        extract_constant("X = foo()\n", "X")


def test_extract_rejects_duplicate_assignments():
    with pytest.raises(ExportError, match="more than one"):
        extract_constant("X = 1\nX: int = 2\n", "X")


@pytest.mark.parametrize("source", ["X = [" * 1, "X = " + "(" * 400 + "1" + ")" * 400, "X = {[]: 1}"])
def test_extract_wraps_parse_and_eval_errors(source):
    with pytest.raises(ExportError):
        extract_constant(source, "X")


PIPELINE = '''
from dataclasses import dataclass


@dataclass(frozen=True)
class Mechanisms:
    """flags"""

    condition: str
    initial_candidates: int
    rich_feedback: bool
    vision_trajectories: int = 0


MECHANISMS: dict[str, Mechanisms] = {
    "A": Mechanisms("A", 1, False),
    "F": Mechanisms("F", 3, rich_feedback=True, vision_trajectories=3),
}
'''


def test_extract_dataclass_calls_maps_positional_keyword_and_default_args():
    assert extract_dataclass_calls(PIPELINE, "MECHANISMS") == {
        "A": {"condition": "A", "initial_candidates": 1, "rich_feedback": False, "vision_trajectories": 0},
        "F": {"condition": "F", "initial_candidates": 3, "rich_feedback": True, "vision_trajectories": 3},
    }


def test_extract_dataclass_calls_follows_field_order_of_the_class_body():
    swapped = PIPELINE.replace(
        "    initial_candidates: int\n    rich_feedback: bool\n",
        "    rich_feedback: bool\n    initial_candidates: int\n",
    ).replace('Mechanisms("A", 1, False)', 'Mechanisms("A", False, 1)')
    swapped = swapped.replace('Mechanisms("F", 3,', 'Mechanisms("F", initial_candidates=3,')
    mechanisms = extract_dataclass_calls(swapped, "MECHANISMS")
    assert mechanisms["A"]["initial_candidates"] == 1 and mechanisms["A"]["rich_feedback"] is False
    assert mechanisms["F"]["initial_candidates"] == 3 and mechanisms["F"]["rich_feedback"] is True


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (('Mechanisms("A", 1, False)', 'Mechanisms("A", 1, False, 0, 9)'), "too many"),
        (('Mechanisms("A", 1, False)', 'Mechanisms("A", 1)'), "rich_feedback"),
        (('Mechanisms("A", 1, False)', 'Mechanisms("A", 1, False, bogus=1)'), "bogus"),
        (('Mechanisms("A", 1, False)', 'Mechanisms("A", 1, False, condition="B")'), "condition"),
        (('Mechanisms("A", 1, False)', 'Other("A", 1, False)'), "Other"),
        (('Mechanisms("A", 1, False)', 'Mechanisms("A", x, False)'), "literal"),
        (("@dataclass(frozen=True)\n", ""), "dataclass"),
        (("MECHANISMS: dict[str, Mechanisms] = {", "MECHANISMS = [{"), "dict"),
    ],
)
def test_extract_dataclass_calls_rejects(change, match):
    source = PIPELINE.replace(*change)
    if change[1] == "MECHANISMS = [{":
        source = source.rstrip().removesuffix("}") + "}]\n"
    with pytest.raises(ExportError, match=match):
        extract_dataclass_calls(source, "MECHANISMS")


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo, files: dict[str, str | bytes]) -> str:
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    return _git(repo, "rev-parse", "HEAD")


CONFIG = b'{"budget_usd_per_run": 10.0}\n'
RATINGS = "artifacts/vision-calibration-linux/ratings"
PILOT_FILES = {
    "config/pilot_v1.json": CONFIG,
    "src/scenelab/eval/conditions.py": SOURCE.replace("ANNOTATED", "EQUAL_PROFILE"),
    "src/scenelab/orchestration/pipeline.py": PIPELINE,
    f"{RATINGS}/agent-rater-1.csv": "a\n",
    f"{RATINGS}/agent-rater-2.csv": "b\n",
    f"{RATINGS}/audit.json": "{}\n",
    f"{RATINGS}/old/agent-rater-9.csv": "nested, not counted\n",
}
def _cliff(drop):
    edge = ({"x": -10.0, "z": 15.0}, {"x": 10.0, "z": 15.0})
    return {"kind": "cliff", "edge_start": edge[0], "edge_end": edge[1], "drop_m": drop}


def _reference(cap, drop=15.0, goal_drop=None):
    hazards = [_cliff(drop)] if cap == 5 else []
    goal = [_cliff(drop if goal_drop is None else goal_drop)] if cap == 5 else []
    return {"capability": cap, "task_id": f"s31-c{cap}", "scene": {"hazards": hazards}, "goal": {"hazards": goal}}


REFERENCES_DOC = {"set_id": "C", "references": [_reference(c) for c in (1, 5, 8)]}
CLOSURE_PY = """
from collections.abc import Callable

CASES: list[tuple[str, str, str, str, Callable[[Bundle], None], str]] = [
    ("c1-a", "1", "cap1-e2e-r1", "s31-c1", _mutate(1, "x"), "built_matches_declared"),
    ("c1-b", "1", "cap1-e2e-r1", "s31-c1", edit_jsonl, "contact_attribution"),
    ("c7-a", "7", "cap7-e2e-r9", "s31-c7", partial(_edit, 2), "water_collider"),
]
SYNTHETIC_CASES: tuple[tuple[str, str, Callable[[], tuple[bool, str]]], ...] = (
    ("s2-x", "2:object_at_target", _synthetic_x),
    ("s3-y", "3:hurdle", lambda: (True, "")),
)
REQUIRED_CASES: tuple[str, ...] = ("1:ccd_off", "2:object_at_target", "3:hurdle", "7:water")
CLOSES: dict[str, str] = {"c1-a": "1:ccd_off", "c7-a": "7:water"}
"""
CLOSURE_DOC = {
    "cases": [
        {"case_id": "c1-a", "row": 1, "artifact": "cap1-e2e-r1"},
        {"case_id": "c1-b", "row": 1, "artifact": "cap1-e2e-r1"},
        {"case_id": "c7-a", "row": 7, "artifact": "cap7-e2e-r9"},
    ],
    "synthetic_cases": [
        {"case_id": "s2-x", "class": "2:object_at_target"},
        {"case_id": "s3-y", "class": "3:hurdle"},
    ],
    "required_cases": ["1:ccd_off", "2:object_at_target", "3:hurdle", "7:water"],
    "closes": {"c1-a": "1:ccd_off", "c7-a": "7:water"},
}
ARTIFACT_FILES = {
    "artifacts/stage31-cap1-e2e-r1/a.txt": "a\n",
    "artifacts/stage31-cap7-e2e-r9/sub/b.txt": "b\n",
}
STAGE31_FILES = {
    "src/scenelab/stage31/core.py": "MAX_EXECUTIONS: Final = 4\nSTAGE31_SEEDS: Final = (11, 22, 33)\n",
    "src/scenelab/stage31/compile.py": "COMPILE_SAMPLES: Final = 3\n",
    "src/scenelab/stage31/memory_evaluation.py": "MEMORY_ROUNDS: Final = 3\n",
    "benchmarks/stage31/references/C.json": json.dumps(REFERENCES_DOC),
    "src/scenelab/verify_v3/closure.py": CLOSURE_PY,
}
GUIDE_PY = """
def _mid(bounds: tuple[float, float]) -> float:
    return round((bounds[0] + bounds[1]) / 2, 2)


CONVENTIONS: Final[dict[str, float]] = {
    "cliff_edge_m": _mid(CLIFF_EDGE_RANGE_M),
    "cliff_drop_m": _mid(PARAMETER_RANGES["cliff_drop_m"]),
    "lateral_half_width_m": 13.0,
}
"""
GRAMMAR_PY = (
    'PARAMETER_RANGES: Final[dict[str, tuple[float, float]]] = {"cliff_drop_m": (2.0, 20.0), "x": (0, 1)}\n'
)


def test_reference_cliff_extraction():
    assert extract_reference_cliff(json.dumps(REFERENCES_DOC)) == {
        "capability": 5, "task_id": "s31-c5", "drop_m": 15.0,
    }


@pytest.mark.parametrize(
    "references, match",
    [
        ([_reference(1)], "expected one of capability 5, found 0"),
        ([_reference(5), _reference(5)], "expected one of capability 5, found 2"),
        ([_reference(5, goal_drop=11.0)], "scene drop 15.0 differs from the goal's 11.0"),
        ([{**_reference(5), "scene": {"hazards": [_cliff(15.0), _cliff(3.0)]}}], "expected one cliff hazard, found 2"),
        ([{**_reference(5), "scene": {"hazards": [_cliff("15")]}}], "is not a number"),
        ([{**_reference(5), "scene": {}}], "malformed"),
    ],
)
def test_reference_cliff_rejects(references, match):
    with pytest.raises(ExportError, match=match):
        extract_reference_cliff(json.dumps({"references": references}))


def test_guide_cliff_drop_extraction():
    assert extract_guide_cliff_drop(GUIDE_PY, GRAMMAR_PY) == {"cliff_drop_m": 11.0, "range": [2.0, 20.0]}


@pytest.mark.parametrize(
    "guide, grammar, match",
    [
        (GUIDE_PY.replace('_mid(PARAMETER_RANGES["cliff_drop_m"])', "11.0"), GRAMMAR_PY, "expected _mid"),
        (GUIDE_PY.replace("/ 2, 2)", "/ 3, 2)"), GRAMMAR_PY, "_mid is not"),
        (GUIDE_PY.replace('"cliff_drop_m": _mid', '"cliff_dropped_m": _mid'), GRAMMAR_PY, "has 0 entries"),
        (GUIDE_PY, GRAMMAR_PY.replace('"cliff_drop_m"', '"other"'), "not a \\(low, high\\) pair"),
        (GUIDE_PY, "OTHER = 1\n", "no module-level assignment to PARAMETER_RANGES"),
    ],
)
def test_guide_cliff_drop_rejects(guide, grammar, match):
    with pytest.raises(ExportError, match=match):
        extract_guide_cliff_drop(guide, grammar)
THRESHOLD_SOURCE = """
def first(capability, stop_gap):
    if capability == 1:
        ok = stop_gap >= 9.0
    elif capability == 5:
        ok = stop_gap is not None and stop_gap >= 1.0
    elif capability == 6:
        ok = stop_gap >= 0.5
    elif capability == 8:
        ok = stop_gap is not None and stop_gap >= 1.5
    return ok


def second(capability, stop_gap):
    if capability == 5:
        return stop_gap is not None and stop_gap >= 1.0 and stop_gap < 99
    if capability == 8:
        return stop_gap >= 1.5
    if capability == 9:
        return stop_gap >= 7.0
"""


def _site_task(cap, kind, mass=0.4, tol=0.01, tolerances=None):
    return {
        "capability": cap,
        "task_id": f"t{cap}-{kind}",
        "task_kind": kind,
        "truth": {
            "required_elements": [
                {"element_id": "shell", "kind": "shell", "tolerance": None, "value": "s"},
                {"element_id": "box_mass", "kind": "parameter", "tolerance": tol, "value": mass},
            ],
            "tolerances": {"mass_kg": 0.01} if tolerances is None else tolerances,
        },
    }


SITE_DOC = {
    "set_id": "isarc27-site",
    "tasks": [_site_task(c, k) for c in (2, 5) for k in ("W1", "W2")],
}


def test_stop_gap_thresholds_consistent():
    values, lines = extract_stop_gap_thresholds(THRESHOLD_SOURCE)
    assert values == {5: 1.0, 8: 1.5}
    assert lines == {5: [6, 16], 8: [10, 18]}


def test_stop_gap_thresholds_inconsistent_raises():
    source = THRESHOLD_SOURCE.replace("stop_gap >= 1.5\n    if capability == 9", "stop_gap >= 2.0\n    if capability == 9")
    with pytest.raises(ExportError, match="capability 8"):
        extract_stop_gap_thresholds(source)


@pytest.mark.parametrize("capability", [5, 8])
def test_stop_gap_thresholds_missing_raises(capability):
    source = THRESHOLD_SOURCE.replace(f"capability == {capability}", "capability == 77")
    with pytest.raises(ExportError, match=f"capability {capability}"):
        extract_stop_gap_thresholds(source)


def test_stop_gap_thresholds_ignores_other_comparisons_and_non_numbers():
    source = THRESHOLD_SOURCE.replace("stop_gap >= 1.0\n    elif", "stop_gap >= LIMIT\n    elif")
    # the first function's cap-5 comparison is no longer numeric: only the second one is found
    values, lines = extract_stop_gap_thresholds(source)
    assert values[5] == 1.0 and len(lines[5]) == 1


def test_site_design_extraction():
    design = extract_site_design(json.dumps(SITE_DOC))
    assert design["set_id"] == "isarc27-site"
    assert design["tasks"][0] == {"task_id": "t2-W1", "capability": 2, "task_kind": "W1"}
    assert len(design["tasks"]) == 4
    assert design["capabilities"]["5"] == {
        "parameters": {"box_mass": {"value": 0.4, "tolerance": 0.01}},
        "tolerances": {"mass_kg": 0.01},
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["tasks"][1]["truth"]["required_elements"][1].update(value=0.5),
        lambda d: d["tasks"][1]["truth"]["required_elements"][1].update(tolerance=0.5),
        lambda d: d["tasks"][1]["truth"]["tolerances"].update(mass_kg=0.5),
    ],
)
def test_site_design_disagreeing_tasks_raise(mutate):
    doc = json.loads(json.dumps(SITE_DOC))
    mutate(doc)  # task 1 is the second W-task of capability 2
    with pytest.raises(ExportError, match="capability 2"):
        extract_site_design(json.dumps(doc))


def test_site_design_rejects_missing_set_id_and_duplicate_task():
    no_set = {k: v for k, v in SITE_DOC.items() if k != "set_id"}
    with pytest.raises(ExportError, match="set_id"):
        extract_site_design(json.dumps(no_set))
    dup = {**SITE_DOC, "tasks": [*SITE_DOC["tasks"], SITE_DOC["tasks"][0]]}
    with pytest.raises(ExportError, match="duplicate"):
        extract_site_design(json.dumps(dup))


SITE_MATRIX_PY = (
    'SITE_CAPABILITIES: Final = (2, 5)\nSITE_TASKS: Final = ("W1", "W2")\n'
    "STAGE31_SEEDS: Final = (11, 22, 33)\nOTHER: Final = 1\n"
)
SITE_PREDICATES_PY = THRESHOLD_SOURCE
SITE_FILES = {
    "src/scenelab/stage31/compile_guide.py": GUIDE_PY,
    "src/scenelab/contracts/v3/grammar.py": GRAMMAR_PY,
    "benchmarks/isarc27/site.json": json.dumps(SITE_DOC),
    "src/scenelab/stage31/matrix.py": SITE_MATRIX_PY,
    "src/scenelab/verify_v3/predicates.py": SITE_PREDICATES_PY,
}
OUTPUTS = (
    "data/pilot_v1/pilot_config.json",
    "data/pilot_v1/design.json",
    "data/pilot_v1/mechanisms.json",
    "data/pilot_v1/v_calibration.json",
    "data/stage31/design_core.json",
    "data/stage31/design_compile.json",
    "data/stage31/design_memory.json",
    "data/site/design.json",
    "data/site/matrix.json",
    "data/site/verifier_thresholds.json",
    "data/stage31/reference_cliff.json",
    "data/site/guide_conventions.json",
    "data/stage31/adversarial_closure.json",
)


def test_specs_cover_every_output_once():
    assert tuple(spec.output for spec in SPECS) == OUTPUTS


def test_export_reads_via_git_show_and_is_deterministic(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    pilot_ref = _commit(old, PILOT_FILES)
    _git(old, "tag", "-a", "-m", "annotated", "pilot-tag")
    assert _git(old, "rev-parse", "pilot-tag") != pilot_ref
    rc0 = _commit(old, ARTIFACT_FILES)
    _git(old, "tag", "stage31-rc0")
    # Stage 3.1 is a later commit; it changes the pilot config, which must not leak into the export.
    stage31_ref = _commit(old, {**STAGE31_FILES, "config/pilot_v1.json": "{}\n"})
    # a dirty working tree must not leak into the export either
    (old / "src/scenelab/stage31/compile.py").write_text("COMPILE_SAMPLES = 99\n")
    site_ref = _commit(old, SITE_FILES)
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    argv = [
        "--old-repo", str(old), "--root", str(root), "--ref", "pilot-tag", "--stage31-ref", stage31_ref,
        "--site-ref", site_ref, "--rc0-sha", rc0,
    ]
    assert main(argv) == 0
    files = (*OUTPUTS, "data/MANIFEST.json")
    first = {f: (root / f).read_bytes() for f in files}
    assert first["data/pilot_v1/pilot_config.json"] == CONFIG
    assert all(first[f].endswith(b"\n") for f in OUTPUTS)
    doc = {f: json.loads(first[f]) for f in OUTPUTS[1:]}
    assert doc["data/pilot_v1/design.json"] == {
        "equal_profile": {"x": 12, "seeds": [11, 22, 33], "s": "t"},
        "extracted_from": {
            "path": "src/scenelab/eval/conditions.py",
            "symbol": "EQUAL_PROFILE",
            "method": "ast.literal_eval of the module-level assignment",
        },
    }
    mechanisms = doc["data/pilot_v1/mechanisms.json"]
    assert mechanisms["mechanisms"]["F"] == {
        "condition": "F", "initial_candidates": 3, "rich_feedback": True, "vision_trajectories": 3,
    }
    assert mechanisms["extracted_from"]["path"] == "src/scenelab/orchestration/pipeline.py"
    assert mechanisms["extracted_from"]["symbol"] == "MECHANISMS"
    assert doc["data/pilot_v1/v_calibration.json"] == {
        "v_calibration_raters": 2,
        "rating_files": [f"{RATINGS}/agent-rater-1.csv", f"{RATINGS}/agent-rater-2.csv"],
        "method": f"count of agent-rater-*.csv under {RATINGS}/ at {pilot_ref}",
    }
    assert doc["data/stage31/design_core.json"] == {
        "constants": {"MAX_EXECUTIONS": 4, "STAGE31_SEEDS": [11, 22, 33]},
        "extracted_from": {
            "path": "src/scenelab/stage31/core.py",
            "symbols": ["MAX_EXECUTIONS", "STAGE31_SEEDS"],
            "method": "ast.literal_eval of the module-level assignment",
        },
    }
    assert doc["data/stage31/design_compile.json"]["constants"] == {"COMPILE_SAMPLES": 3}
    assert doc["data/stage31/design_memory.json"]["constants"] == {"MEMORY_ROUNDS": 3}
    site = doc["data/site/design.json"]
    assert site["set_id"] == "isarc27-site" and len(site["tasks"]) == 4
    assert site["extracted_from"] == {
        "path": "benchmarks/isarc27/site.json",
        "method": "json.load; set_id, tasks, per-capability parameter elements and truth.tolerances",
    }
    assert doc["data/site/matrix.json"]["constants"] == {
        "SITE_CAPABILITIES": [2, 5], "SITE_TASKS": ["W1", "W2"], "STAGE31_SEEDS": [11, 22, 33],
    }
    assert doc["data/site/matrix.json"]["extracted_from"]["symbols"] == [
        "SITE_CAPABILITIES", "SITE_TASKS", "STAGE31_SEEDS",
    ]
    thresholds = doc["data/site/verifier_thresholds.json"]
    assert thresholds["stop_gap_min_m"] == {"5": 1.0, "8": 1.5}
    assert thresholds["extracted_from"]["path"] == "src/scenelab/verify_v3/predicates.py"
    assert thresholds["extracted_from"]["lines"] == {"5": [6, 16], "8": [10, 18]}
    assert "ast" in thresholds["extracted_from"]["method"]
    assert doc["data/stage31/reference_cliff.json"]["reference"] == {
        "capability": 5, "task_id": "s31-c5", "drop_m": 15.0,
    }
    guide = doc["data/site/guide_conventions.json"]
    assert guide["guide"] == {"cliff_drop_m": 11.0, "range": [2.0, 20.0]}
    assert guide["extracted_from"]["grammar_path"] == "src/scenelab/contracts/v3/grammar.py"
    closure = doc["data/stage31/adversarial_closure.json"]
    assert {k: closure[k] for k in CLOSURE_DOC} == CLOSURE_DOC
    trees = {a: _git(old, "rev-parse", f"{stage31_ref}:artifacts/stage31-{a}") for a in ("cap1-e2e-r1", "cap7-e2e-r9")}
    assert closure["artifacts"] == {a: {"tree": t, "same_tree_at": rc0} for a, t in trees.items()}
    assert closure["extracted_from"] == {
        "path": "src/scenelab/verify_v3/closure.py",
        "symbols": ["CASES", "SYNTHETIC_CASES", "REQUIRED_CASES", "CLOSES"],
        "method": CLOSURE_METHOD,
        "rc0": rc0,
    }
    manifest = json.loads(first["data/MANIFEST.json"])["files"]
    assert set(manifest) == set(OUTPUTS)
    original = {f: manifest[f]["original_path"] for f in OUTPUTS}
    assert original == {
        "data/pilot_v1/pilot_config.json": "config/pilot_v1.json",
        "data/pilot_v1/design.json": "src/scenelab/eval/conditions.py",
        "data/pilot_v1/mechanisms.json": "src/scenelab/orchestration/pipeline.py",
        "data/pilot_v1/v_calibration.json": f"{RATINGS}/",
        "data/stage31/design_core.json": "src/scenelab/stage31/core.py",
        "data/stage31/design_compile.json": "src/scenelab/stage31/compile.py",
        "data/stage31/design_memory.json": "src/scenelab/stage31/memory_evaluation.py",
        "data/site/design.json": "benchmarks/isarc27/site.json",
        "data/site/matrix.json": "src/scenelab/stage31/matrix.py",
        "data/site/verifier_thresholds.json": "src/scenelab/verify_v3/predicates.py",
        "data/stage31/reference_cliff.json": "benchmarks/stage31/references/C.json",
        "data/site/guide_conventions.json": "src/scenelab/stage31/compile_guide.py",
        "data/stage31/adversarial_closure.json": "src/scenelab/verify_v3/closure.py",
    }
    refs = {f: manifest[f]["ref"] for f in OUTPUTS}
    assert {refs[f] for f in OUTPUTS if "pilot_v1" in f} == {pilot_ref}
    assert {refs[f] for f in OUTPUTS if "stage31" in f} == {stage31_ref}
    assert {refs[f] for f in OUTPUTS if "/site/" in f} == {site_ref}
    assert {e["repo"] for e in manifest.values()} == {"s2164908/SceneLab_Prototype"}
    assert verify_manifest(root / "data/MANIFEST.json", root) == []
    assert main(argv) == 0
    assert {f: (root / f).read_bytes() for f in files} == first


def test_export_unknown_ref_fails(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    assert main(["--old-repo", str(old), "--root", str(root), "--ref", "nope"]) == 1
    assert "nope" in capsys.readouterr().err
    assert not (root / "data/pilot_v1").exists()


def test_export_writes_nothing_when_one_source_is_missing(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    ref = _commit(old, PILOT_FILES)  # no Stage 3.1 sources at this commit
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    assert main(["--old-repo", str(old), "--root", str(root), "--ref", ref, "--stage31-ref", ref, "--site-ref", ref]) == 1
    assert "core.py" in capsys.readouterr().err
    assert not (root / "data/pilot_v1").exists() and not (root / "data/MANIFEST.json").exists()


def test_export_fails_without_rater_files(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    files = {k: v for k, v in PILOT_FILES.items() if "agent-rater-" not in k or "/old/" in k}
    ref = _commit(old, {**files, **STAGE31_FILES})
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    assert main(["--old-repo", str(old), "--root", str(root), "--ref", ref, "--stage31-ref", ref, "--site-ref", ref]) == 1
    assert "agent-rater-" in capsys.readouterr().err


def test_export_reads_the_site_files_at_the_given_commit_not_a_later_one(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    ref = _commit(old, {**PILOT_FILES, **STAGE31_FILES, **SITE_FILES, **ARTIFACT_FILES})
    _commit(old, {"benchmarks/isarc27/site.json": "not json\n"})  # the branch moved on
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    argv = ["--old-repo", str(old), "--root", str(root), "--ref", ref, "--stage31-ref", ref]
    assert main([*argv, "--site-ref", ref, "--rc0-ref", ref, "--rc0-sha", ref]) == 0
    assert json.loads((root / "data/site/design.json").read_text())["set_id"] == SITE_DOC["set_id"]
    manifest = json.loads((root / "data/MANIFEST.json").read_text())["files"]
    assert manifest["data/site/design.json"]["ref"] == ref


def test_export_refuses_an_unknown_site_ref(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    ref = _commit(old, {**PILOT_FILES, **STAGE31_FILES, **SITE_FILES})
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    argv = ["--old-repo", str(old), "--root", str(root), "--ref", ref, "--stage31-ref", ref]
    assert main([*argv, "--site-ref", "origin/isarc27/site-tasks"]) == 1
    assert "cannot resolve 'origin/isarc27/site-tasks'" in capsys.readouterr().err
    assert not (root / "data/site").exists() and not (root / "data/MANIFEST.json").exists()


def test_site_ref_default_is_the_pinned_commit(tmp_path, monkeypatch):
    assert SITE_REF == "561a38b2e6e88e78ff89760fc8b65bdbc491189f"
    assert "SITE_BRANCH" not in vars(export_pilot_design)
    resolved = []

    def resolve(old_repo, ref):
        resolved.append(ref)
        if len(resolved) == 3:  # pilot, Stage 3.1, then the site ref: stop before anything is read
            raise ExportError("stop")
        return ref

    monkeypatch.setattr(export_pilot_design, "_resolve_commit", resolve)
    assert main(["--old-repo", str(tmp_path), "--root", str(tmp_path)]) == 1
    assert resolved[2] == SITE_REF


def test_extract_closure_reads_strings_of_tuples_with_calls_and_names():
    assert extract_closure(CLOSURE_PY) == CLOSURE_DOC


def test_extract_closure_accepts_lists_and_tuples_for_cases():
    source = CLOSURE_PY.replace("CASES: list[", "CASES: tuple[").replace(
        "SYNTHETIC_CASES: tuple[", "SYNTHETIC_CASES: list["
    )
    assert extract_closure(source) == CLOSURE_DOC


@pytest.mark.parametrize(
    ("old", "new", "match"),
    [
        ('("c1-a", "1", "cap1', '(5, "1", "cap1', r"CASES\[0\] is not a tuple starting with 3 string"),
        ('"1", "cap1-e2e-r1", "s31-c1", _mutate', '"1"', r"CASES\[0\]"),
        ('("c1-a", "1",', '("c1-a", 1,', r"CASES\[0\]"),
        ('"1", "cap1-e2e-r1", "s31-c1", _mutate', '"one", "cap1-e2e-r1", "s31-c1", _mutate', "not all digits"),
        ('"1", "cap1-e2e-r1", "s31-c1", _mutate', '"-1", "cap1-e2e-r1", "s31-c1", _mutate', "not all digits"),
        ('("s2-x", "2:object_at_target", _synthetic_x)', '("s2-x", _synthetic_x)', r"SYNTHETIC_CASES\[0\]"),
        ('("c1-b", "1"', '("c1-a", "1"', r"CASES: duplicate \['c1-a'\]"),
        ('("s3-y", "3:hurdle"', '("s2-x", "3:hurdle"', r"SYNTHETIC_CASES: duplicate"),
        ('("s3-y", "3:hurdle"', '("c1-b", "3:hurdle"', "in both CASES and SYNTHETIC_CASES"),
        ('{"c1-a": "1:ccd_off", "c7-a"', '{"c1-a": "1:ccd_off", "nope"', r"CLOSES keys not in CASES: \['nope'\]"),
        ('"c7-a": "7:water"}', '"c7-a": "7:unknown"}', r"classes not in REQUIRED_CASES: \['7:unknown'\]"),
        ('("s2-x", "2:object_at_target"', '("s2-x", "2:unknown"', "classes not in REQUIRED_CASES"),
        ('"3:hurdle", "7:water")', '"3:hurdle", "3:hurdle")', r"REQUIRED_CASES: duplicate \['3:hurdle'\]"),
        ("REQUIRED_CASES: tuple[str, ...] = (", "REQUIRED_CASES: tuple[str, ...] = (1,) + (", "REQUIRED_CASES is not a literal"),
        ("CASES: list[tuple[str, str, str, str, Callable[[Bundle], None], str]] = [", "CASES = {'a': 1}\nX = [", "CASES is not a list or tuple"),
    ],
)
def test_extract_closure_rejects(old, new, match):
    assert old in CLOSURE_PY
    with pytest.raises(ExportError, match=match):
        extract_closure(CLOSURE_PY.replace(old, new, 1))


def test_extract_closure_rejects_a_missing_symbol():
    with pytest.raises(ExportError, match="no module-level assignment to CLOSES"):
        extract_closure(CLOSURE_PY.replace("CLOSES:", "OTHER:"))


def test_closure_artifact_trees_equal_and_different(tmp_path):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    early = _commit(old, ARTIFACT_FILES)
    same = _commit(old, {"unrelated.txt": "x\n"})
    tree = _git(old, "rev-parse", f"{early}:artifacts/stage31-cap1-e2e-r1")
    assert closure_artifact_trees(old, same, early, ["cap1-e2e-r1", "cap1-e2e-r1"]) == {
        "cap1-e2e-r1": {"tree": tree, "same_tree_at": early}
    }
    changed = _commit(old, {"artifacts/stage31-cap1-e2e-r1/a.txt": "changed\n"})
    with pytest.raises(ExportError, match="differs at stage31-rc0"):
        closure_artifact_trees(old, changed, early, ["cap1-e2e-r1"])
    with pytest.raises(ExportError, match="stage31-nope"):
        closure_artifact_trees(old, same, early, ["nope"])
    as_file = _commit(old, {"artifacts/stage31-cap9-e2e-r4": "a file, not a directory\n"})
    with pytest.raises(ExportError, match="stage31-cap9-e2e-r4: not a directory"):
        closure_artifact_trees(old, as_file, as_file, ["cap9-e2e-r4"])


def test_export_refuses_closure_artifacts_that_changed_since_rc0(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    pilot_ref = _commit(old, PILOT_FILES)
    rc0 = _commit(old, ARTIFACT_FILES)
    files = {**STAGE31_FILES, **SITE_FILES, "artifacts/stage31-cap7-e2e-r9/sub/b.txt": "changed\n"}
    ref = _commit(old, files)
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    argv = ["--old-repo", str(old), "--root", str(root), "--ref", pilot_ref, "--stage31-ref", ref]
    assert main([*argv, "--site-ref", ref, "--rc0-ref", rc0, "--rc0-sha", rc0]) == 1
    assert "differs at stage31-rc0" in capsys.readouterr().err
    assert not (root / "data/pilot_v1").exists() and not (root / "data/MANIFEST.json").exists()


def test_export_refuses_an_rc0_ref_that_moved(tmp_path, capsys):
    old = tmp_path / "old"
    old.mkdir()
    _git(old, "init", "-q")
    ref = _commit(old, {**PILOT_FILES, **STAGE31_FILES, **SITE_FILES, **ARTIFACT_FILES})
    root = tmp_path / "new"
    (root / "data").mkdir(parents=True)
    argv = ["--old-repo", str(old), "--root", str(root), "--ref", ref, "--stage31-ref", ref]
    assert main([*argv, "--site-ref", ref, "--rc0-ref", ref, "--rc0-sha", "0" * 40]) == 1
    assert "expected " + "0" * 40 in capsys.readouterr().err
    assert not (root / "data/MANIFEST.json").exists()


REPO = Path(__file__).resolve().parent.parent
COMMITTED_CLOSURE = REPO / "data/stage31/adversarial_closure.json"


def test_committed_closure_export():
    doc = json.loads(COMMITTED_CLOSURE.read_text(encoding="utf-8"))
    assert (len(doc["cases"]), len(doc["synthetic_cases"]), len(doc["required_cases"]), len(doc["closes"])) == (
        19, 28, 30, 11,
    )
    assert sorted({c["row"] for c in doc["cases"]}) == [1, 7, 8, 9]
    assert sorted(doc["artifacts"]) == ["cap1-e2e-r1", "cap7-e2e-r9", "cap8-e2e-r5", "cap9-e2e-r4"]
    assert {a["same_tree_at"] for a in doc["artifacts"].values()} == {STAGE31_RC0}
    assert doc["extracted_from"]["rc0"] == STAGE31_RC0
    entry = json.loads((REPO / "data/MANIFEST.json").read_text(encoding="utf-8"))["files"][
        "data/stage31/adversarial_closure.json"
    ]
    assert entry["ref"] == STAGE31_REF
    assert entry["original_path"] == "src/scenelab/verify_v3/closure.py"
