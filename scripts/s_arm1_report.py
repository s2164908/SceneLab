#!/usr/bin/env python3
"""S-ARM1 readout for capability-2 evidence directories (plan §7).

For every directory it recomputes, from the raw telemetry and contact bytes only:
  - the grasp and release times (first time both pads touch the object; last pad contact end);
  - the held error (the plan asks for < 2 mm; DEC-70): the largest change of the object-to-pad-midpoint
    offset over the whole interval the grasp joint exists, from its creation (the attach: two pads on
    the object and a settled closing stroke) to its removal, set-down included, relative to the offset at
    the attach. The attach and removal times are the grasp controller's own markers
    (metrics.json grasp_joint_created_t / _removed_t, used only to place the window); every offset comes
    from the raw telemetry. Reported beside it, never hidden: the same measured from the first two-pad
    contact, and from lift-off to touch-down;
  - the base drift: the largest horizontal travel of the Jackal chassis after t = 0 (< 1 cm);
  - the unintended-contact verdict from ``verify_v3`` is read from ``verification*.json`` when
    present, otherwise left unknown.
It never trusts Unity's metrics.json. It is a spike readout, not a capability verdict.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

HELD_ERROR_LIMIT_M = 0.002
BASE_DRIFT_LIMIT_M = 0.01


def _pad_contacts(path: Path, object_id: str) -> tuple[float | None, float | None]:
    begins: dict[str, float] = {}
    ends: dict[str, float] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("type") != "contact":
            continue
        pair = {row["actor_a"]: row["part_a"], row["actor_b"]: row["part_b"]}
        if object_id not in pair or "jackal_arm_v1" not in pair:
            continue
        pad = pair["jackal_arm_v1"]
        if pad not in ("left_pad", "right_pad"):
            continue
        t = float(row["t"])
        if row["event"] == "end":
            ends[pad] = t
        else:
            begins.setdefault(pad, t)
    if len(begins) < 2:
        return None, None
    grasp = max(begins.values())
    release = max(ends.values()) if ends else None
    return grasp, release


def _support_window(
    path: Path, object_id: str, grasp: float | None
) -> tuple[float | None, float | None]:
    """Lift-off (first support contact to end after the grasp) and touchdown (next begin)."""
    if grasp is None:
        return None, None
    lift: float | None = None
    touch: float | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row.get("type") != "contact" or float(row["t"]) < grasp:
            continue
        pair = {row["actor_a"]: row["part_a"], row["actor_b"]: row["part_b"]}
        if object_id not in pair or "jackal_arm_v1" in pair:
            continue
        if row["actor_a"] != object_id:
            continue
        if lift is None and row["event"] == "end":
            lift = float(row["t"])
        elif lift is not None and touch is None and row["event"] == "begin":
            touch = float(row["t"])
    return lift, touch


def _offsets(
    by_time: dict[float, dict[str, tuple[float, float, float]]],
    start: float,
    end: float,
) -> list[tuple[float, float, float]]:
    """Object-to-pad-midpoint offsets for the telemetry frames in [start, end)."""
    result = []
    for t in sorted(by_time):
        sample = by_time[t]
        if start <= t < end and {"object", "left_pad", "right_pad"} <= set(sample):
            mid = tuple((sample["left_pad"][i] + sample["right_pad"][i]) / 2 for i in range(3))
            result.append(tuple(sample["object"][i] - mid[i] for i in range(3)))
    return result


def _change(offsets: list[tuple[float, float, float]]) -> float | None:
    """Largest change of the offset relative to the window's first frame."""
    if len(offsets) < 2:
        return None
    return max(math.dist(o, offsets[0]) for o in offsets)


def readout(directory: Path, object_id: str = "pick_box") -> dict[str, Any]:
    telemetry = directory / "telemetry" / "actors.csv"
    contacts = directory / "contacts.jsonl"
    first_contact, release = _pad_contacts(contacts, object_id)
    by_time: dict[float, dict[str, tuple[float, float, float]]] = defaultdict(dict)
    chassis: list[tuple[float, float, float]] = []
    with telemetry.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            t = float(row["t"])
            pose = (float(row["pose_x"]), float(row["pose_y"]), float(row["pose_z"]))
            if row["actor_id"] == object_id:
                by_time[t]["object"] = pose
            elif row["part_id"] in ("left_pad", "right_pad"):
                by_time[t][row["part_id"]] = pose
            elif row["part_id"] == "jackal_chassis" and t >= 0:
                chassis.append(pose)
    attach: float | None = None
    removal: float | None = None
    metrics_path = directory / "metrics.json"
    if metrics_path.is_file():
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        created = metrics.get("grasp_joint_created_t")
        removed = metrics.get("grasp_joint_removed_t")
        if isinstance(created, (int, float)) and created >= 0:
            attach = float(created)
        if isinstance(removed, (int, float)) and removed >= 0:
            removal = float(removed)
    result: dict[str, Any] = {
        "directory": str(directory),
        "grasp_t": first_contact,
        "attach_t": attach,
        "removal_t": removal,
        "release_t": release,
        "lift_t": None,
        "touch_t": None,
        "held_error_m": None,
        "held_error_from_first_contact_m": None,
        "held_error_carry_m": None,
        "base_drift_m": None,
        "verify_v3_passed": None,
    }
    if attach is not None and removal is not None:
        result["held_error_m"] = _change(_offsets(by_time, attach, removal))
    if first_contact is not None and release is not None:
        result["held_error_from_first_contact_m"] = _change(
            _offsets(by_time, first_contact, release)
        )
        lift, touch = _support_window(contacts, object_id, first_contact)
        result["lift_t"], result["touch_t"] = lift, touch
        if lift is not None and touch is not None:
            result["held_error_carry_m"] = _change(_offsets(by_time, lift, touch))
    if chassis:
        result["base_drift_m"] = max(
            math.hypot(p[0] - chassis[0][0], p[2] - chassis[0][2]) for p in chassis
        )
    for name in ("verification.json",):
        path = directory / name
        if path.is_file():
            result["verify_v3_passed"] = bool(json.loads(path.read_text("utf-8"))["passed"])
    held = result["held_error_m"]
    drift = result["base_drift_m"]
    result["meets_s_arm1"] = (
        held is not None
        and drift is not None
        and held < HELD_ERROR_LIMIT_M
        and drift < BASE_DRIFT_LIMIT_M
    )
    return result


def _mm(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 1000:.2f} mm"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directories", nargs="+", type=Path)
    parser.add_argument("--write", type=Path, default=None)
    args = parser.parse_args(argv)
    rows = [readout(directory) for directory in args.directories]
    text = json.dumps(rows, indent=2, sort_keys=True) + "\n"
    if args.write is not None:
        args.write.write_text(text, encoding="utf-8")
    for row in rows:
        drift = row["base_drift_m"]
        print(
            f"{Path(row['directory']).name}: attach={row['attach_t']} removal={row['removal_t']} "
            f"held_error(from attach)={_mm(row['held_error_m'])} "
            f"held_error(from first contact)={_mm(row['held_error_from_first_contact_m'])} "
            f"held_error(carry)={_mm(row['held_error_carry_m'])} "
            f"base_drift={_mm(drift)} meets={row['meets_s_arm1']}"
        )
    return 0 if all(row["meets_s_arm1"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
