"""S3-B28: the template's C# ``StaticGates`` agrees with ``scenelab.contracts.v2.precheck`` (overlap, out of bounds, support, straight corridor).

``StaticGates.cs`` is a port of the Python pre-check that the builder's P3 runs on the bodies it built; the offline tool (``tools/SceneSpecV2Check``, command
``static-gates-batch``) compiles the same source, so CI compares its findings (code and pointer) with Python's on the canonical fixtures, the draft reference
apartment, the seeded defect specs and a few hundred seeded perturbations of them (objects moved, lifted, turned and re-supported, robots and their routes
moved, doors narrowed). The perturbations are drawn from a fixed seed; a case the schema refuses is skipped.
"""

from __future__ import annotations

import collections
import copy
import json
import random
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.precheck import precheck_errors
from scenelab.contracts.v2.scene import SceneSpec

REPO = Path(__file__).resolve().parents[2]
CATALOGUES = {
    "apartment_dev": REPO / "fixtures" / "v2" / "catalogues" / "apartment_dev.json",
    "street_yard_dev": REPO / "fixtures" / "v2" / "catalogues" / "street_yard_dev.json",
    "apartment_v1_draft": REPO / "catalogue" / "apartment_v1" / "catalogue.json",
}
SEED = 20261019
PERTURBATIONS_PER_BASE = 120

pytestmark = pytest.mark.dotnet


def _bases() -> list[tuple[str, str, dict[str, Any]]]:
    """(id, catalogue key, spec document) of every unperturbed scene the test starts from."""
    out: list[tuple[str, str, dict[str, Any]]] = []
    for path in sorted((REPO / "fixtures" / "v2" / "scenes").glob("*.json")):
        key = "street_yard_dev" if "yard" in path.name else "apartment_dev"
        out.append((path.stem, key, json.loads(path.read_text(encoding="utf-8"))))
    reference = REPO / "catalogue" / "apartment_v1" / "reference" / "scene.json"
    if reference.is_file() and CATALOGUES["apartment_v1_draft"].is_file():
        out.append(
            ("reference", "apartment_v1_draft", json.loads(reference.read_text(encoding="utf-8")))
        )
    for directory in sorted((REPO / "fixtures" / "v2" / "defects").glob("*-*")):
        if not directory.is_dir():
            continue
        key = "street_yard_dev" if directory.name.endswith("yard") else "apartment_dev"
        for name in ("seeded_root", "control"):
            path = directory / f"{name}.json"
            if path.is_file():
                out.append(
                    (f"{directory.name}-{name}", key, json.loads(path.read_text(encoding="utf-8")))
                )
    return out


def _jitter(rng: random.Random, value: float, spread: float) -> float:
    return round(value + rng.uniform(-spread, spread), 3)


def _perturb(rng: random.Random, doc: dict[str, Any]) -> dict[str, Any]:
    doc = copy.deepcopy(doc)
    objects = sorted(doc["objects"])
    robots = sorted(doc["robots"])
    shell = doc["shell"]
    for _ in range(rng.randint(1, 4)):
        move = rng.choice(["xz", "y", "yaw", "scale", "support", "robot", "route", "door"])
        if move in ("xz", "y", "yaw", "scale", "support") and objects:
            obj = doc["objects"][rng.choice(objects)]
            tr = obj["transform"]
            if move == "xz":
                tr["position"]["x"] = _jitter(rng, tr["position"]["x"], rng.choice([0.2, 1.0, 4.0]))
                tr["position"]["z"] = _jitter(rng, tr["position"]["z"], rng.choice([0.2, 1.0, 4.0]))
            elif move == "y":
                tr["position"]["y"] = round(
                    max(0.0, tr["position"]["y"] + rng.choice([-0.05, 0.005, 0.02, 0.3])), 3
                )
            elif move == "yaw":
                tr["yaw_deg"] = round(rng.uniform(0, 360), 1)
            elif move == "scale":
                tr["uniform_scale"] = round(rng.choice([0.5, 0.8, 1.5, 2.0]), 2)
            else:
                kind = rng.choice(["floor", "instance", "wall"])
                if kind == "instance":
                    obj["support"] = {"kind": "instance", "ref_id": rng.choice(objects)}
                elif kind == "wall" and shell.get("kind") == "room":
                    obj["support"] = {"kind": "wall", "ref_id": rng.choice(sorted(shell["rooms"]))}
                else:
                    obj["support"] = {"kind": "floor", "ref_id": None}
        elif move == "robot" and robots:
            spawn = doc["robots"][rng.choice(robots)]["spawn"]
            spawn["position"]["x"] = _jitter(
                rng, spawn["position"]["x"], rng.choice([0.3, 1.5, 5.0])
            )
            spawn["position"]["z"] = _jitter(
                rng, spawn["position"]["z"], rng.choice([0.3, 1.5, 5.0])
            )
            spawn["yaw_deg"] = round(rng.uniform(0, 360), 1)
        elif move == "route" and robots:
            robot = doc["robots"][rng.choice(robots)]
            targets = [*robot["waypoints"], robot["goal"]]
            point = rng.choice(targets)
            point["x"] = _jitter(rng, point["x"], rng.choice([0.3, 1.5, 6.0]))
            point["z"] = _jitter(rng, point["z"], rng.choice([0.3, 1.5, 6.0]))
        elif move == "door" and shell.get("kind") == "room" and shell.get("openings"):
            opening = shell["openings"][rng.choice(sorted(shell["openings"]))]
            opening["width_m"] = round(rng.choice([0.3, 0.45, 0.6, 0.9, 1.0, 1.3]), 2)
    return doc


def _cases(tmp: Path) -> tuple[list[dict[str, str]], dict[str, list[tuple[str, str]]]]:
    """The batch manifest and, per case id, Python's findings as sorted (code, pointer) pairs."""
    catalogues = {
        key: Catalogue.model_validate_json(path.read_bytes())
        for key, path in CATALOGUES.items()
        if path.is_file()
    }
    rng = random.Random(SEED)
    manifest: list[dict[str, str]] = []
    expected: dict[str, list[tuple[str, str]]] = {}

    def add(case_id: str, key: str, doc: dict[str, Any]) -> None:
        try:
            spec = SceneSpec.model_validate(doc)
        except ValueError:
            return
        path = tmp / f"{case_id}.json"
        path.write_bytes(spec.canonical_json())
        errors = precheck_errors(spec, catalogues[key])
        expected[case_id] = sorted((e.code, e.pointer) for e in errors)
        manifest.append({"id": case_id, "spec": str(path), "catalogue": str(CATALOGUES[key])})

    for base_id, key, doc in _bases():
        add(base_id, key, doc)
        for n in range(PERTURBATIONS_PER_BASE):
            add(f"{base_id}-p{n:03d}", key, _perturb(rng, doc))
    return manifest, expected


def test_the_c_sharp_static_gates_find_what_the_python_precheck_finds(
    check: Any, tmp_path: Path
) -> None:
    manifest, expected = _cases(tmp_path)
    assert len(manifest) > 400, "too few cases to be a check"
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    result = check("static-gates-batch", str(manifest_path))
    assert result.returncode == 0, result.stderr
    reports = {}
    for line in result.stdout.splitlines():
        report = json.loads(line)
        reports[report["id"]] = sorted((f["code"], f["pointer"]) for f in report["findings"])
    assert set(reports) == set(expected)
    mismatches = {
        case: (expected[case], reports[case])
        for case in expected
        if reports[case] != expected[case]
    }
    assert mismatches == {}, (
        f"{len(mismatches)} of {len(expected)} cases differ; first: {next(iter(mismatches.items()))}"
    )
    # The comparison has teeth: every kind of finding occurs, and so does a clean scene.
    kinds = collections.Counter(code for findings in expected.values() for code, _ in findings)
    for code in ("overlap", "out_of_bounds", "support", "corridor"):
        assert kinds[code] >= 5, (code, kinds)
    assert sum(1 for findings in expected.values() if not findings) >= 20


def test_the_reference_apartment_has_no_static_finding(check: Any) -> None:
    reference = REPO / "catalogue" / "apartment_v1" / "reference" / "scene.json"
    if not reference.is_file():
        pytest.skip("the reference apartment is not committed")
    result = check("static-gates", str(reference), str(CATALOGUES["apartment_v1_draft"]))
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["findings"] == []


# --- scripts/unity_v2_static_gates_check.py: a Unity build's findings against Python's -------------------------------


def _checker() -> Any:
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "unity_v2_static_gates_check", REPO / "scripts" / "unity_v2_static_gates_check.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _phases(findings: list[dict[str, str]], mismatches: int = 0) -> dict[str, Any]:
    return {
        "phases": [
            {"phase": "P4"},
            {
                "phase": "P5",
                "values": {"static_findings": findings, "builder_placement_mismatches": mismatches},
                "counts": {"static_bodies_checked": 7},
            },
        ]
    }


def test_the_comparison_tool_agrees_on_equal_findings_and_flags_a_difference_or_a_mismatch() -> (
    None
):
    checker = _checker()
    catalogue = Catalogue.model_validate_json(CATALOGUES["apartment_dev"].read_bytes())
    scene = REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"
    doc = json.loads(scene.read_text(encoding="utf-8"))
    clean = SceneSpec.model_validate(doc)
    assert checker.compare(_phases([]), clean, catalogue)["agree"] is True
    doc["objects"][sorted(doc["objects"])[0]]["transform"]["position"]["y"] = 0.3
    lifted = SceneSpec.model_validate(doc)
    expected = [{"code": e.code, "pointer": e.pointer} for e in precheck_errors(lifted, catalogue)]
    assert expected, "the lift must be a finding"
    assert checker.compare(_phases(expected), lifted, catalogue)["agree"] is True
    assert checker.compare(_phases([]), lifted, catalogue)["agree"] is False
    assert checker.compare(_phases(expected, mismatches=1), lifted, catalogue)["agree"] is False
    with pytest.raises(ValueError, match="no static gates"):
        checker.unity_gates({"phases": [{"phase": "P5", "values": {}}]})
