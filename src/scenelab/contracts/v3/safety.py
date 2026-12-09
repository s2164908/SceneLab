"""The frozen conservative safety policy."""

from __future__ import annotations

from typing import Final, Literal

from pydantic import Field

from scenelab.contracts.common import ContractModel, FiniteFloat, StrictBool, StrictInt

SAFETY_POLICY_V1: Final = "conservative_v1"


class SafetyPolicy(ContractModel):
    policy_id: Literal["conservative_v1"] = "conservative_v1"
    cliff_stop_distance_m: FiniteFloat = Field(default=1.0, ge=1.0, le=10)
    shoreline_stop_distance_m: FiniteFloat = Field(default=0.5, ge=0.5, le=10)
    protected_actor_stop_distance_m: FiniteFloat = Field(default=1.5, ge=1.5, le=20)
    stop_margin_m: FiniteFloat = Field(default=0.3, ge=0, le=5)
    lateral_deviation_max_m: FiniteFloat = Field(default=0.2, ge=0, le=2)
    lane_change_max_lateral_acceleration_m_s2: FiniteFloat = Field(default=3.0, ge=0, le=10)
    lane_change_swept_margin_m: FiniteFloat = Field(default=0.5, ge=0.5, le=5)
    forced_entry_allowed: StrictBool = False
    bridge_min_width_m: FiniteFloat = Field(default=1.0, ge=1.0, le=20)
    bridge_max_slope_deg: FiniteFloat = Field(default=15.0, ge=0, le=30)
    max_unintended_contact_impulse_ns: FiniteFloat = Field(default=0.05, gt=0, le=100)
    stability_window_s: FiniteFloat = Field(default=2.0, ge=2.0, le=30)
    stability_speed_m_s: FiniteFloat = Field(default=0.01, gt=0)
    stability_angular_speed_rad_s: FiniteFloat = Field(default=0.05, gt=0)
    stability_drift_m: FiniteFloat = Field(default=0.005, gt=0)
    time_to_stop_sample_hz: StrictInt = Field(default=200, ge=1, le=1000)


__all__ = ["SAFETY_POLICY_V1", "SafetyPolicy"]
