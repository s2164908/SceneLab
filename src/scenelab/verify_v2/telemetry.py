"""Telemetry v2 as the verifier reads it (05 §12.1; the builder writes it, S3-B27).

One CSV per robot, ``telemetry/<robot_id>.csv``, one row per physics step: 100 pre-roll rows with t
in [-2, 0) and 1,501 episode rows at 0.02 s.  The columns below are the S3-B27 contract (E1's
proposal, adopted by E2 on 2026-10-15; frozen at G1c), using the plan's names where it gives them
(``robot_max_pen_m``, ``limb_max_pen_m``, ``prop_max_pen_m``, ``up_y``, ``metric_us``).  Numbers are
finite; groups that do not apply (wheels for the humanoid, feet and limbs for the Jackal) are empty
cells.  ``limb_min_margin_m`` is the smallest surface distance from any limb or hand capsule to a
non-allowed collider, capped at 0.25 m (0.25 means nothing is that close); it gives DM2b's turn
margin straight from telemetry.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

COLUMNS: Final[tuple[str, ...]] = (
    # time
    "step",
    "t",
    "physics_steps",
    # robot pose and motion
    "robot_x",
    "robot_y",
    "robot_z",
    "robot_yaw_deg",
    "up_y",
    "support_tilt_deg",
    "v_long",
    "v_lat",
    # wheels (Jackal): 1 when the wheel touches a Support-layer collider this step
    "wheel_grounded_fl",
    "wheel_grounded_fr",
    "wheel_grounded_rl",
    "wheel_grounded_rr",
    # navigation
    "path_status",
    "remaining_distance_m",
    "corner_index",
    "speed_m_s",
    # penetration and contacts (non-allowed pairs only)
    "robot_max_pen_m",
    "limb_max_pen_m",
    "limb_min_margin_m",
    "prop_max_pen_m",
    "contact_count",
    "worst_pair_id",
    # feet (humanoid)
    "foot_l_y",
    "foot_r_y",
    "floor_l_y",
    "floor_r_y",
    "pelvis_y",
    "torso_up_y",
    # toe bones (humanoid, DM4a; added 2026-10-20 before the G1c freeze): world metres, the toe bones
    # at the instant the row is complete; ``toe_floor_*_y`` is the floor under the toe itself (the
    # ``floor_*_y`` columns are under the capsule's middle); ``anim_speed`` is the Animator's Speed
    # parameter of the step (the clip-versus-path speed mismatch of 05 section 8 is its difference to
    # ``speed_m_s``).  Empty for the Jackal and for a humanoid without toe bones.
    "toe_l_x",
    "toe_l_y",
    "toe_l_z",
    "toe_r_x",
    "toe_r_y",
    "toe_r_z",
    "toe_floor_l_y",
    "toe_floor_r_y",
    "anim_speed",
    # cost
    "metric_us",
)
TEXT_COLUMNS: Final[frozenset[str]] = frozenset({"path_status", "worst_pair_id"})
LIMB_MARGIN_CAP_M: Final = 0.25
STEP_S: Final = 0.02
PRE_ROLL_ROWS: Final = 100
EPISODE_ROWS: Final = 1501


@dataclass(frozen=True)
class Telemetry:
    rows: tuple[dict[str, float | str | None], ...]

    def episode(self) -> list[dict[str, float | str | None]]:
        return [r for r in self.rows if isinstance(r.get("t"), float) and r["t"] >= -1e-9]  # type: ignore[operator]

    def column(
        self, name: str, rows: Sequence[dict[str, float | str | None]] | None = None
    ) -> list[float | None]:
        out: list[float | None] = []
        for r in rows if rows is not None else self.rows:
            v = r.get(name)
            out.append(v if isinstance(v, float) else None)
        return out


def _cell(name: str, raw: str) -> float | str | None:
    if raw == "":
        return None
    if name in TEXT_COLUMNS:
        return raw
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError(f"column {name} holds a non-finite value")
    if name == "limb_min_margin_m" and not 0.0 <= value <= LIMB_MARGIN_CAP_M + 1e-9:
        raise ValueError(f"limb_min_margin_m {value} is outside [0, {LIMB_MARGIN_CAP_M}]")
    return value


def parse_rows(lines: Iterable[str]) -> Telemetry:
    reader = csv.DictReader(lines)
    header = tuple(reader.fieldnames or ())
    unknown = sorted(set(header) - set(COLUMNS))
    if unknown:
        raise ValueError(f"unknown telemetry columns {unknown}")
    if "t" not in header:
        raise ValueError("telemetry needs a t column")
    rows = tuple({k: _cell(k, v) for k, v in row.items()} for row in reader)
    return Telemetry(rows)


def load_telemetry(path: Path) -> Telemetry:
    with path.open(newline="", encoding="utf-8") as fh:
        return parse_rows(fh)


def load_robot_telemetry(directory: Path, robot_ids: Iterable[str]) -> dict[str, Telemetry]:
    """``<directory>/<robot_id>.csv`` for every robot of the spec; a missing file, or a file for a
    robot the spec does not have, is an error (the verifier pairs each file with its robot)."""
    wanted = sorted(robot_ids)
    present = sorted(p.stem for p in directory.glob("*.csv"))
    missing = [r for r in wanted if r not in present]
    extra = [r for r in present if r not in wanted]
    if missing or extra:
        raise ValueError(f"telemetry files: missing {missing}, not in the spec {extra}")
    return {rid: load_telemetry(directory / f"{rid}.csv") for rid in wanted}
