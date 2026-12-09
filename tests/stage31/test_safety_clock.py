"""The safety-event stream shares telemetry's clock (episode time, t = 0 at the episode start)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from scenelab.paths import repo_root

BUNDLE = Path(repo_root()) / "artifacts" / "stage31-safety-clock-c7-r1"
FRAME_SECONDS = 0.02


@pytest.mark.parametrize("episode", [".", "control", "forced_entry"])
def test_safety_events_end_with_the_telemetry_clock(episode: str) -> None:
    directory = BUNDLE / episode
    if not (directory / "safety_events.jsonl").is_file():
        pytest.skip("the retained safety-clock bundle is not in this checkout")
    safety_times = [
        float(row["t"])
        for row in map(json.loads, (directory / "safety_events.jsonl").read_text().splitlines())
        if row.get("type") == "safety_decision"
    ]
    with (directory / "telemetry" / "actors.csv").open(newline="", encoding="utf-8") as handle:
        telemetry_times = [float(row["t"]) for row in csv.DictReader(handle)]
    assert safety_times, "the episode wrote no safety decisions"
    # Controllers are stepped from the episode start, in 5 ms sub-steps: the first row is 0.005 s
    # after t = 0 and the last lands on the final telemetry frame.
    assert safety_times[0] == pytest.approx(0.005, abs=1e-6)
    assert max(telemetry_times) - safety_times[-1] < FRAME_SECONDS
    assert safety_times[-1] <= max(telemetry_times) + 1e-6
