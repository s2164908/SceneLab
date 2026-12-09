"""S3-B27: ``scripts/unity_v2_episode_check.py`` reads an episode directory the way Unity writes it.

The directory here is made from E1's kinematic test generator (``tests/verify_v2/trace_support.py``), in
the layout the PlayMode launch writes (``telemetry/<robot_id>.csv``, ``trace/*``, ``episode_receipt.json``),
so the script's plumbing is tested without Unity. A real episode is checked by the worker run that records
``artifacts/telemetry-v2-r*``; nothing here is evidence from the engine.
"""

from __future__ import annotations

import csv
import json
import runpy
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.telemetry import COLUMNS, Telemetry
from scenelab.verify_v2.traces import write_trace
from tests.contracts_v2.conftest import CATALOGUE_OF, load
from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "unity_v2_episode_check.py"


def _write_csv(tel: Telemetry, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in tel.rows:
            writer.writerow(["" if row.get(c) is None else row[c] for c in COLUMNS])


@pytest.mark.parametrize("name", ["apartment", "street_yard"])
def test_the_check_runs_the_verifier_on_an_episode_directory(
    name: str, tmp_path: Path, capsys: Any
) -> None:
    spec = SceneSpec.model_validate(load(f"scenes/{name}_canonical.json"))
    catalogue = Catalogue.model_validate(load(f"catalogues/{CATALOGUE_OF[name]}.json"))
    episode = tmp_path / "episode"
    (episode / "telemetry").mkdir(parents=True)
    write_trace(kinematic_trace(spec, catalogue), episode / "trace")
    _write_csv(
        kinematic_telemetry(spec, catalogue),
        episode / "telemetry" / f"{sorted(spec.robots)[0]}.csv",
    )
    (episode / "episode_receipt.json").write_text(
        json.dumps({"problems": [], "wall_seconds": 3.0}), encoding="utf-8"
    )
    out = tmp_path / "episode_check.json"
    main = runpy.run_path(str(SCRIPT))["main"]
    code = main(
        [
            "--episode", str(episode),
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / f"{name}_canonical.json"),
            "--goal", str(REPO / "fixtures" / "v2" / "goals" / f"{name}_canonical.json"),
            "--catalogue", str(REPO / "fixtures" / "v2" / "catalogues" / f"{CATALOGUE_OF[name]}.json"),
            "--out", str(out),
        ]
    )  # fmt: skip
    capsys.readouterr()
    assert code == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    (rid,) = report["robots"]
    robot = report["robots"][rid]
    assert robot["pre_roll_rows"] == 100 and robot["episode_rows"] == 1501
    assert robot["physics_steps_all_one"] is True
    assert report["trace_header_simulated"] is True  # E1's generator marks its traces as simulated
    assert report["gates"]["H.evidence_complete"]["passed"] is True


def _run_check(tmp_path: Path, capsys: Any, *extra: str) -> dict[str, Any]:
    spec = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
    catalogue = Catalogue.model_validate(load(f"catalogues/{CATALOGUE_OF['apartment']}.json"))
    episode = tmp_path / "episode"
    (episode / "telemetry").mkdir(parents=True, exist_ok=True)
    write_trace(kinematic_trace(spec, catalogue), episode / "trace")
    _write_csv(
        kinematic_telemetry(spec, catalogue),
        episode / "telemetry" / f"{sorted(spec.robots)[0]}.csv",
    )
    (episode / "episode_receipt.json").write_text(
        json.dumps({"problems": [], "wall_seconds": 3.0}), encoding="utf-8"
    )
    out = tmp_path / "episode_check.json"
    main = runpy.run_path(str(SCRIPT))["main"]
    main(
        [
            "--episode", str(episode),
            "--spec", str(REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"),
            "--goal", str(REPO / "fixtures" / "v2" / "goals" / "apartment_canonical.json"),
            "--catalogue", str(REPO / "fixtures" / "v2" / "catalogues" / f"{CATALOGUE_OF['apartment']}.json"),
            "--out", str(out),
            *extra,
        ]
    )  # fmt: skip
    capsys.readouterr()
    result: dict[str, Any] = json.loads(out.read_text(encoding="utf-8"))
    return result


def test_the_editmode_gate_reads_the_suite_summary_and_says_when_it_assumes(
    tmp_path: Path, capsys: Any
) -> None:
    assumed = _run_check(tmp_path, capsys)
    assert assumed["gates"]["H.editmode_tests"]["passed"] is True
    assert assumed["editmode_tests"]["source"].startswith("assumed true")

    def summary(**editmode: Any) -> Path:
        path = tmp_path / "suite_summary.json"
        path.write_text(json.dumps({"editmode": editmode}), encoding="utf-8")
        return path

    good = dict(passed=True, executed=50, total=50, failed=[], missing=[])
    ok = _run_check(tmp_path, capsys, "--suite-summary", str(summary(**good)))
    assert ok["gates"]["H.editmode_tests"]["passed"] is True
    assert "50 of 50" in ok["editmode_tests"]["source"]
    for broken in (
        {**good, "passed": False, "failed": ["SceneLab.V2.EditModeTests.X.Y"]},
        {**good, "missing": ["NamedGateTests.Z"]},
        {**good, "executed": 49},
        {**good, "executed": 0, "total": 0},
        {},
    ):
        bad = _run_check(tmp_path, capsys, "--suite-summary", str(summary(**broken)))
        assert bad["gates"]["H.editmode_tests"]["passed"] is False, broken
        assert "H.editmode_tests" in bad["hard_failures"], broken


def test_the_episode_inputs_place_the_robots_for_the_static_penetration(
    tmp_path: Path, capsys: Any
) -> None:
    """A perturbed run's EpisodeInputsV2 moves the robot to its effective spawn for H.static_penetration;
    a nominal run's seed-only file leaves the spec's spawn.  LPI's metres and degrees are recorded."""
    from scenelab.contracts.v2.episode import make_episode_inputs_v2

    spec = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
    seed_only = tmp_path / "seed_only.json"
    seed_only.write_text(
        json.dumps({"seed": 11, "seed_set": "replay", "spec_sha256": spec.sha256()}),
        encoding="utf-8",
    )
    nominal = _run_check(tmp_path, capsys, "--episode-inputs", str(seed_only))
    assert nominal["gates"]["H.static_penetration"]["passed"] is True
    assert nominal["light_pose"] == {"sun": {"worst_m": 0.0, "worst_deg": 0.0}}
    # the cart_01 box is 0.6 m wide at x = 2.2: an effective spawn on top of it overlaps it
    inputs = make_episode_inputs_v2(spec, 11).model_dump(mode="json")
    inputs["robots"]["jackal_0"]["effective_spawn"]["position"].update(x=2.2, z=0.7)
    perturbed = tmp_path / "v2.json"
    perturbed.write_text(json.dumps(inputs), encoding="utf-8")
    moved = _run_check(tmp_path, capsys, "--episode-inputs", str(perturbed))
    assert moved["gates"]["H.static_penetration"]["passed"] is False
    assert moved["gates"]["H.static_penetration"]["value"] > 0.01


def test_the_urp_check_compares_the_receipt_with_the_spec() -> None:
    urp_check = runpy.run_path(str(SCRIPT))["urp_check"]
    spec = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
    want = spec.lighting.urp
    old, problems = urp_check({}, spec)
    assert problems == [] and old["applied"] is False and "before S3-B30 r5" in old["note"]
    applied = {
        "applied": True,
        "shadow_distance_m": want.shadow_distance_m,
        "cascade_count": want.cascade_count,
        "asset": "PC_RPAsset",
    }
    record, problems = urp_check({"urp": applied}, spec)
    assert problems == [] and record["run"] == {
        "shadow_distance_m": want.shadow_distance_m,
        "cascade_count": want.cascade_count,
    }
    _, problems = urp_check({"urp": {**applied, "shadow_distance_m": 50.0}}, spec)
    assert problems == [
        f"urp: shadow_distance_m applied 50.0, the spec says {want.shadow_distance_m}"
    ]
    _, problems = urp_check({"urp": {"applied": False, "problem": "urp: not URP"}}, spec)
    assert problems == ["urp: not URP"]
