"""S3-B27: ``scripts/unity_v2_launch_compare.py`` on small synthetic episodes (what it reports for identical and for differing runs)."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

from scenelab.verify_v2.telemetry import COLUMNS

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "unity_v2_launch_compare.py"


def _episode(root: Path, *, chair_dx: float = 0.0, metric_us: int = 100) -> None:
    (root / "telemetry").mkdir(parents=True)
    (root / "trace").mkdir()
    header = ",".join(COLUMNS)
    rows = []
    for step in range(-2, 3):
        cells = {c: "" for c in COLUMNS}
        cells.update(
            {
                "step": str(step),
                "t": str(step * 0.02),
                "physics_steps": "1",
                "robot_x": "1.0",
                "metric_us": str(metric_us),
            }
        )
        rows.append(",".join(cells[c] for c in COLUMNS))
    (root / "telemetry" / "r.csv").write_text(
        header + "\n" + "\n".join(rows) + "\n", encoding="utf-8"
    )
    objects = [
        {
            "t": t,
            "id": "chair_01",
            "center": {"x": 5.5 + chair_dx * (t > 0), "y": 0.4, "z": 2.55},
            "half_extents": {"x": 0.2, "y": 0.4, "z": 0.2},
            "yaw_deg": 0.0,
        }
        for t in (-2.0, 0.0, 0.5)
    ]
    (root / "trace" / "objects.jsonl").write_text(
        "".join(json.dumps(o) + "\n" for o in objects), encoding="utf-8"
    )
    (root / "trace" / "navtrace.jsonl").write_text("", encoding="utf-8")
    (root / "trace" / "lights.jsonl").write_text("", encoding="utf-8")


def test_identical_launches_are_identical_whatever_the_cost_column_says(tmp_path: Path) -> None:
    for name, cost in (("a", 100), ("b", 250)):
        out = tmp_path / name
        _episode(out / "first_in_session", metric_us=cost)
        _episode(out / "episode", metric_us=cost)
    report_path = tmp_path / "r.json"
    runpy.run_path(str(SCRIPT))["main"](
        ["--a", str(tmp_path / "a"), "--b", str(tmp_path / "b"), "--out", str(report_path)]
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["fresh_launches_first_runs"]["identical"] is True
    assert report["first_vs_later_in_session_a"]["identical"] is True


def test_a_settled_chair_is_reported_with_its_difference(tmp_path: Path) -> None:
    _episode(tmp_path / "a" / "first_in_session", chair_dx=2e-5)
    _episode(tmp_path / "a" / "episode")
    _episode(tmp_path / "b" / "first_in_session", chair_dx=2e-5)
    report_path = tmp_path / "r.json"
    runpy.run_path(str(SCRIPT))["main"](
        ["--a", str(tmp_path / "a"), "--b", str(tmp_path / "b"), "--out", str(report_path)]
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["fresh_launches_first_runs"]["identical"] is True  # two first runs agree
    later = report["first_vs_later_in_session_a"]
    assert later["identical"] is False
    chair = later["trace"]["objects.jsonl"]["per_object"]["chair_01"]
    assert abs(chair["max_centre_difference_m"] - 2e-5) < 1e-12 and chair["first_t_s"] == 0.5
