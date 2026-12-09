"""S3-B31: the template's C# ``GateMirrors`` agree with the Python verifier's telemetry gates.

05 section 10.2: the PlayMode named tests mirror the Python dynamic gates, and where a test and its Python gate disagree the Python gate decides. ``GateMirrors.cs`` is
that mirror for goal arrival, stuck, robot penetration with contacts, feet in the floor and tip-over, with the thresholds of the same registry entry. The offline tool compiles
it (``SceneSpecV2Check gate-mirrors``); this runs both on the Jackal telemetry of the five fresh launches in ``artifacts/jackal-solver-r2`` and on seeded synthetic telemetry (stalls
around the stuck threshold, penetration and contact spikes, tilts and lifted wheels, sunk feet in the pre-roll and the episode, missing cells) and requires the same verdict, value and
first time in every gate.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.telemetry import COLUMNS, Telemetry, load_telemetry
from scenelab.verify_v2.verifier import TELEMETRY_GATES

REPO = Path(__file__).resolve().parents[2]
SPEC = REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json"
GATES = (
    "H.dyn_arrival",
    "H.dyn_stuck",
    "H.dyn_robot_penetration",
    "H.dyn_foot_penetration",
    "H.dyn_tipover",
)
SEED = 20261019
SYNTHETIC = 160

pytestmark = pytest.mark.dotnet


def _python(spec: SceneSpec, rid: str, tel: Telemetry) -> dict[str, dict[str, Any]]:
    defs = {g.gate: g for g in (*gates_for("room/jackal"), *gates_for("room/humanoid"))}
    out: dict[str, dict[str, Any]] = {}
    for gate in GATES:
        result = TELEMETRY_GATES[gate](defs[gate], spec, rid, tel)
        out[gate] = {"passed": result.passed, "value": result.value, "first_t": result.t_first_s}
    return out


def _compare(check: Any, spec_path: Path, spec: SceneSpec, rid: str, csv: Path) -> None:
    result = check("gate-mirrors", str(spec_path), rid, str(csv))
    assert result.returncode == 0, result.stderr
    csharp = json.loads(result.stdout)
    python = _python(spec, rid, load_telemetry(csv))
    for gate in GATES:
        assert csharp[gate]["passed"] == python[gate]["passed"], (
            csv.name,
            gate,
            csharp[gate],
            python[gate],
        )
        for key in ("value", "first_t"):
            a, b = csharp[gate][key], python[gate][key]
            assert (a is None) == (b is None) and (a is None or math.isclose(a, b, abs_tol=1e-6)), (
                csv.name,
                gate,
                key,
                csharp[gate],
                python[gate],
            )


def test_the_mirrors_agree_with_python_on_the_recorded_jackal_telemetry(check: Any) -> None:
    spec = SceneSpec.model_validate_json(SPEC.read_bytes())
    recorded = sorted(
        (REPO / "artifacts" / "jackal-solver-r2" / "runs").glob(
            "final-r*-apartment/first_in_session/telemetry/jackal_0.csv"
        )
    )
    assert len(recorded) == 5
    for csv in recorded:
        _compare(check, SPEC, spec, "jackal_0", csv)


def _synthetic(rng: random.Random, spec: SceneSpec, rid: str) -> list[str]:
    goal = spec.robots[rid].goal
    start = spec.robots[rid].spawn.position
    n = 1601
    steps = list(range(-100, n - 100))
    # the plan: a speed profile of moves and stalls (some stalls near the 3 s stuck threshold)
    speed: list[float] = []
    while len(speed) < n:
        if rng.random() < 0.45:
            speed += [rng.choice([0.0, 0.02, 0.049, 0.05, 0.3])] * rng.randint(20, 220)
        else:
            speed += [round(rng.uniform(0.2, 0.9), 3)] * rng.randint(30, 300)
    speed = speed[:n]
    dist = math.hypot(goal.x - start.x, goal.z - start.z)
    ux, uz = (goal.x - start.x) / dist, (goal.z - start.z) / dist
    travelled = 0.0
    reach = rng.choice([1.0, 1.0, 0.8])  # some robots stop short of the goal
    pos = []
    for i in range(n):
        if steps[i] >= 0:
            travelled = min(dist * reach, travelled + speed[i] * 0.02)
        pos.append((start.x + ux * travelled, start.z + uz * travelled))
    # spikes and episodes
    pen = [0.0] * n
    contacts = [0] * n
    for _ in range(rng.randint(0, 3)):
        i = rng.randrange(n)
        pen[i] = rng.choice([0.004, 0.0101, 0.02])
        if rng.random() < 0.4:
            contacts[i] = rng.randint(1, 3)
    up = [1.0] * n
    support = [0.0] * n
    grounded = [[1, 1, 1, 1] for _ in range(n)]
    for _ in range(rng.randint(0, 2)):
        i, length = rng.randrange(100, n), rng.choice([10, 25, 26, 60])
        tilt = rng.choice([20.0, 44.0, 46.0, 70.0])
        for j in range(i, min(n, i + length)):
            up[j] = math.cos(math.radians(tilt))
            if rng.random() < 0.3:
                support[j] = rng.choice([10.0, 20.0])
    for _ in range(rng.randint(0, 2)):
        i, length = rng.randrange(100, n), rng.choice([10, 25, 26, 60])
        for j in range(i, min(n, i + length)):
            grounded[j] = [1, 0, 0, 1]
    sink = [0.0] * n
    for _ in range(rng.randint(0, 2)):
        i, length = rng.randrange(0, n), rng.choice([5, 10, 11, 12, 40])
        depth = rng.choice([0.01, 0.0201, 0.05])
        for j in range(i, min(n, i + length)):
            sink[j] = depth
    has_feet = rng.random() < 0.5
    lines = [",".join(COLUMNS)]
    for i in range(n):
        cells = {c: "" for c in COLUMNS}
        t = round(steps[i] * 0.02, 6)
        cells.update(
            {"step": str(steps[i]), "t": repr(t), "physics_steps": "1", "path_status": "complete"}
        )
        if rng.random() > 0.01:
            cells["robot_x"], cells["robot_z"] = (
                repr(round(pos[i][0], 6)),
                repr(round(pos[i][1], 6)),
            )
        if rng.random() > 0.01:
            cells["speed_m_s"] = repr(speed[i])
        cells["robot_max_pen_m"] = repr(pen[i])
        cells["contact_count"] = str(contacts[i])
        cells["up_y"], cells["support_tilt_deg"] = repr(round(up[i], 6)), repr(support[i])
        for name, flag in zip(("fl", "fr", "rl", "rr"), grounded[i], strict=True):
            cells[f"wheel_grounded_{name}"] = str(flag)
        if has_feet:
            cells.update(
                {
                    "foot_l_y": repr(-sink[i]),
                    "foot_r_y": repr(-sink[i] / 2),
                    "floor_l_y": "0.0",
                    "floor_r_y": "0.0",
                }
            )
        lines.append(",".join(cells[c] for c in COLUMNS))
    return lines


def test_the_mirrors_agree_with_python_on_seeded_synthetic_telemetry(
    check: Any, tmp_path: Path
) -> None:
    spec = SceneSpec.model_validate_json(SPEC.read_bytes())
    rng = random.Random(SEED)
    verdicts: dict[str, set[bool | None]] = {gate: set() for gate in GATES}
    for k in range(SYNTHETIC):
        csv = tmp_path / f"synthetic_{k:03d}.csv"
        csv.write_text("\n".join(_synthetic(rng, spec, "jackal_0")) + "\n", encoding="utf-8")
        _compare(check, SPEC, spec, "jackal_0", csv)
        for gate, entry in _python(spec, "jackal_0", load_telemetry(csv)).items():
            verdicts[gate].add(entry["passed"])
    # the comparison has teeth: every gate both passes and fails somewhere in the sample
    for gate, seen in verdicts.items():
        assert seen == {True, False}, (gate, seen)


def test_the_episode_check_logs_a_mirror_that_disagrees_with_python() -> None:
    import importlib.util
    import sys

    module_spec = importlib.util.spec_from_file_location(
        "unity_v2_episode_check", REPO / "scripts" / "unity_v2_episode_check.py"
    )
    assert module_spec is not None and module_spec.loader is not None
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    spec = SceneSpec.model_validate_json(SPEC.read_bytes())
    csv = next(
        (REPO / "artifacts" / "jackal-solver-r2" / "runs").glob(
            "final-r1-apartment/first_in_session/telemetry/jackal_0.csv"
        )
    )
    telemetry = {"jackal_0": load_telemetry(csv)}
    unity = {"jackal_0": _python(spec, "jackal_0", telemetry["jackal_0"])}
    assert module.unity_gate_disagreements(unity, spec, telemetry, "room/jackal") == []
    unity["jackal_0"]["H.dyn_arrival"] = {
        **unity["jackal_0"]["H.dyn_arrival"],
        "passed": not unity["jackal_0"]["H.dyn_arrival"]["passed"],
    }
    unity["jackal_0"]["H.dyn_stuck"] = {**unity["jackal_0"]["H.dyn_stuck"], "value": 99.0}
    found = module.unity_gate_disagreements(unity, spec, telemetry, "room/jackal")
    assert [(d["robot"], d["gate"]) for d in found] == [
        ("jackal_0", "H.dyn_arrival"),
        ("jackal_0", "H.dyn_stuck"),
    ]
