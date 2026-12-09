"""The car's frozen stopping envelope: S-CAR1's a_cal and t_lat (``config/stage31_vehicle_envelope.json``).

The verifier recomputes the predicted-impact check of every step from these two numbers
(``d_stop = v * t_lat + v^2 / (2 * a_cal)``); the draft lock pins the file.  Without the envelope the
per-step predicate is absent, not true, so the Stage 3.1 verifier factory always loads it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from scenelab.paths import repo_root

ENVELOPE_PATH: Final = Path("config") / "stage31_vehicle_envelope.json"
ENVELOPE_SCHEMA: Final = "scenelab.stage31.vehicle-envelope/v1"


@dataclass(frozen=True)
class VehicleEnvelopeConfig:
    actor_id: str
    t_lat_s: float
    a_cal_m_s2: float


def load_vehicle_envelope(root: Path | None = None) -> VehicleEnvelopeConfig | None:
    """The committed envelope, or None while S-CAR1 has not been frozen."""
    path = (root or repo_root()) / ENVELOPE_PATH
    if not path.is_file():
        return None
    document: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema") != ENVELOPE_SCHEMA:
        raise ValueError(f"{path}: not a Stage 3.1 vehicle envelope")
    values: dict[str, float] = {}
    for key in ("t_lat_s", "a_cal_m_s2"):
        value = document.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
            raise ValueError(f"{path}: {key} must be a positive number")
        values[key] = float(value)
    actor_id = document.get("actor_id")
    if not isinstance(actor_id, str) or not actor_id:
        raise ValueError(f"{path}: actor_id is missing")
    return VehicleEnvelopeConfig(actor_id, values["t_lat_s"], values["a_cal_m_s2"])


def load_actor_envelopes(
    root: Path | None = None,
) -> dict[str, tuple[float, float, bool, float | None, float | None]]:
    """Every frozen stopping envelope by actor type: ``{actor_type: (t_lat_s, a_cal_m_s2, pending, speed_max, clamp_nm)}``.

    The car is the top-level record; other actor types (``humanoid_phys_v1``, ``jackal_arm_v1``)
    sit under ``actors`` and carry ``pending: true`` while they still use the shared default.
    """
    path = (root or repo_root()) / ENVELOPE_PATH
    if not path.is_file():
        return {}
    document: Any = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, tuple[float, float, bool, float | None, float | None]] = {}
    car = load_vehicle_envelope(root)
    if car is not None:
        out[car.actor_id] = (car.t_lat_s, car.a_cal_m_s2, False, None, None)
    actors = document.get("actors") if isinstance(document, dict) else None
    if isinstance(actors, dict):
        for actor_type, entry in actors.items():
            if not isinstance(entry, dict):
                raise ValueError(f"{path}: actors.{actor_type} is not an object")
            values = []
            for key in ("t_lat_s", "a_cal_m_s2"):
                value = entry.get(key)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
                    raise ValueError(f"{path}: actors.{actor_type}.{key} must be positive")
                values.append(float(value))
            raw_domain = entry.get("domain")
            domain: dict[str, Any] = raw_domain if isinstance(raw_domain, dict) else {}
            speed_max = domain.get("speed_max_m_s")
            clamp = domain.get("stabiliser_clamp_nm")
            out[actor_type] = (
                values[0],
                values[1],
                entry.get("pending") is True,
                float(speed_max) if isinstance(speed_max, (int, float)) else None,
                float(clamp) if isinstance(clamp, (int, float)) else None,
            )
    return out


__all__ = [
    "ENVELOPE_PATH",
    "VehicleEnvelopeConfig",
    "load_actor_envelopes",
    "load_vehicle_envelope",
]
