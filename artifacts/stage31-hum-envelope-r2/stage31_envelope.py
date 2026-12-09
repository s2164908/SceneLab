#!/usr/bin/env python3
"""The one definition of an actor's frozen stopping envelope (a_cal, t_lat) and its validity domain.

    a_cal = the 5th percentile (nearest rank) of the per-run mean POST-LATENCY deceleration
    t_lat = the largest measured latency from the stop command to a 3 % speed drop

over a calibration set that covers the commanded-speed range the grammar allows for the actor.
The same function serves the car, the humanoid and the Jackal; each actor only brings an adapter
that turns its own run records into ``Run`` rows.  The envelope entry written here records the
validity domain (speed range, brake ramp, stabiliser clamp, ground) and cites the SHA-256 of the
input file and of this script; the verifier fails closed on a run outside the domain.

A run that fell makes the set unusable: the envelope describes upright stops.

    python3 scripts/stage31_envelope.py humanoid RUNS.json --ramp 2.0 --clamp-nm 80 --write ENTRY.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PERCENTILE = 0.05
END_SPEED_M_S = 0.1
LATENCY_DROP = 0.03
PRECISION = 3
RULE = (
    "a_cal: 5th percentile (nearest rank) of the per-run mean post-latency deceleration, "
    "(0.97 v_trigger - 0.1 m/s) / (t_stop - t_lat); t_lat: the largest latency to a 3 % speed "
    "drop; a_cal rounded down and t_lat rounded up to 3 decimals"
)


@dataclass(frozen=True)
class Run:
    speed_m_s: float
    latency_s: float
    stop_time_s: float
    fell: bool = False

    @property
    def mean_post_latency_decel(self) -> float:
        duration = self.stop_time_s - self.latency_s
        if duration <= 0:
            raise ValueError(f"run at {self.speed_m_s} m/s stops no later than its latency")
        return ((1.0 - LATENCY_DROP) * self.speed_m_s - END_SPEED_M_S) / duration


@dataclass(frozen=True)
class Calibration:
    a_cal_m_s2: float
    t_lat_s: float
    speed_min_m_s: float
    speed_max_m_s: float
    runs: int


def nearest_rank(values: Sequence[float], fraction: float) -> float:
    if not values:
        raise ValueError("no values")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def _floor(value: float) -> float:
    scale = 10**PRECISION
    return math.floor(value * scale + 1e-9) / scale


def _ceil(value: float) -> float:
    scale = 10**PRECISION
    return math.ceil(value * scale - 1e-9) / scale


def calibrate(runs: Sequence[Run]) -> Calibration:
    if not runs:
        raise ValueError("a calibration needs runs")
    if any(run.fell for run in runs):
        raise ValueError("a calibration set with a fall is not an envelope of upright stops")
    decels = [run.mean_post_latency_decel for run in runs]
    if any(value <= 0 for value in decels):
        raise ValueError("a run did not decelerate")
    return Calibration(
        a_cal_m_s2=_floor(nearest_rank(decels, PERCENTILE)),
        t_lat_s=_ceil(max(run.latency_s for run in runs)),
        speed_min_m_s=min(run.speed_m_s for run in runs),
        speed_max_m_s=max(run.speed_m_s for run in runs),
        runs=len(runs),
    )


def humanoid_runs(path: Path, *, ramp: float) -> list[Run]:
    """Lane B's S-HUM1 sweep: one record per stop; only the chosen brake ramp is in the domain."""
    records = json.loads(path.read_text(encoding="utf-8"))
    runs = []
    for record in records:
        name = str(record.get("name", ""))
        if not name.startswith(f"br{ramp:.1f}_"):
            continue
        runs.append(
            Run(
                speed_m_s=float(record["trigger_speed"]),
                latency_s=float(record["latency_s"]),
                stop_time_s=float(record["stop_time_s"]),
                fell=bool(record.get("fell")),
            )
        )
    return runs


def normalized_runs(path: Path) -> list[Run]:
    """``[{speed_m_s, latency_s, stop_time_s, fell}]`` for actors with their own adapters."""
    return [
        Run(
            speed_m_s=float(row["speed_m_s"]),
            latency_s=float(row["latency_s"]),
            stop_time_s=float(row["stop_time_s"]),
            fell=bool(row.get("fell")),
        )
        for row in json.loads(path.read_text(encoding="utf-8"))
    ]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def entry(
    actor_type: str,
    calibration: Calibration,
    *,
    source: Path,
    domain: dict[str, Any],
) -> dict[str, Any]:
    return {
        "a_cal_m_s2": calibration.a_cal_m_s2,
        "t_lat_s": calibration.t_lat_s,
        "pending": False,
        "actor_type": actor_type,
        "rule": RULE,
        "runs": calibration.runs,
        "domain": {
            "speed_min_m_s": round(calibration.speed_min_m_s, 3),
            "speed_max_m_s": round(calibration.speed_max_m_s, 3),
            **domain,
        },
        "source": str(source),
        "source_sha256": sha256_file(source),
        "script_sha256": sha256_file(Path(__file__)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("actor", choices=("humanoid", "normalized"))
    parser.add_argument("runs", type=Path)
    parser.add_argument("--actor-type", default="humanoid_phys_v1")
    parser.add_argument("--ramp", type=float, default=2.0)
    parser.add_argument("--clamp-nm", type=float, default=80.0)
    parser.add_argument("--ground", default="flat_box")
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.actor == "humanoid":
        runs = humanoid_runs(args.runs, ramp=args.ramp)
        domain: dict[str, Any] = {
            "brake_ramp_m_s2": args.ramp,
            "stabiliser_clamp_nm": args.clamp_nm,
            "ground": args.ground,
        }
    else:
        runs = normalized_runs(args.runs)
        domain = {"ground": args.ground}
    result = entry(args.actor_type, calibrate(runs), source=args.runs, domain=domain)
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.write:
        args.write.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
