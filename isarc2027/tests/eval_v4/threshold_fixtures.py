"""A synthetic wp2_thresholds file for the sensitivity tests (not a test module).

It has the seven swept parameters at their registered values, the same types as the registered file (floats),
non-ASCII text, a list leaf and a nested object, and is written with the layout of the registered file."""

import json
from pathlib import Path

REAL_THRESHOLDS = Path("/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json")
REAL_REGISTRATION = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP2-sensitivity-v1.md")


def synthetic_thresholds() -> dict:
    return {
        "schema": "eval_v4/wp2_thresholds/v1",
        "version": "v1",
        "note": "synthetic copy — §3",
        "checks": {
            "W2-PEN": {"threshold": {"depth_max_m": 0.02}, "pending_review": False},
            "W2-FLOAT": {"threshold": {"gap_max_m": 0.02, "com_inside_support": True}, "pending_review": False},
            "W2-REST": {"threshold": {"displacement_max_m": 0.02, "final_speed_max_m_s": 0.05,
                                      "rotation_max_deg": 5.0}, "pending_review": False},
            "W2-WATER": {"threshold": {"below_ground_top_m": 0.05}, "pending_review": False},
            "W2-MINIMAL": {"threshold": {"position_tol_m": 0.001}, "pending_review": False},
            "W2-SIZE": {"threshold": {"table_top_height_m": [0.72, 0.76]}, "pending_review": False},
            "W2-REACH": {"constants": {"z_base_m": {"value": 0.2475, "pending_review": False}},
                         "worked_values": {"r_0.3985_pick_max_m": 0.18}},
        },
    }


def serialise(data: dict) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def write_synthetic(directory: Path, name: str = "wp2_thresholds.json", data: dict | None = None) -> Path:
    path = Path(directory) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(serialise(synthetic_thresholds() if data is None else data))
    return path
