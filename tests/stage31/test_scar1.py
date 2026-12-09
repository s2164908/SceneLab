from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "stage31_scar1.py"
spec = importlib.util.spec_from_file_location("stage31_scar1", SCRIPT)
assert spec and spec.loader
scar1 = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scar1
spec.loader.exec_module(scar1)


def _line(label: str, speed: float, launch: int, decel: float, t_lat: float) -> str:
    return (
        f"S-CAR1_DECEL label={label} speed={speed:g} launch={launch} brake_target=6.5 v0={speed:g} "
        f"t_lat={t_lat} t_stop=3.0 mean_decel={decel} stop_distance={speed * speed / (2 * decel):.3f} max_slip=0.1"
    )


def test_a_cal_is_the_fifth_percentile_and_t_lat_the_largest() -> None:
    lines = [
        _line(
            "scar1",
            speed,
            launch,
            5.0 + 0.1 * launch + (0.05 if speed == 12 else 0),
            0.08 + 0.01 * launch,
        )
        for speed in (8, 10, 12)
        for launch in range(5)
    ]
    lines.append(_line("probe", 10, 0, 7.5, 0.05))
    result = scar1.derive(scar1.parse("\n".join(["noise", *lines, "more noise"])))
    assert result["trials"] == 15
    assert result["a_cal_m_s2"] == 5.0
    assert result["t_lat_s"] == pytest.approx(0.12)
    assert set(result["per_speed"]) == {"8", "10", "12"}
    assert len(result["probe"]) == 1


def test_fewer_than_fifteen_launches_is_refused() -> None:
    with pytest.raises(ValueError, match="15 launches"):
        scar1.derive(scar1.parse(_line("scar1", 8, 0, 5.0, 0.1)))


def test_the_results_xml_form_and_non_numeric_fields_parse() -> None:
    text = (
        "<output><![CDATA[S-CAR1_DECEL label=scar1 speed=8 launch=0 brake_target=6.5 v0=7.8 t_lat=0.025 "
        "t_stop=1.27 mean_decel=6.18 stop_distance=4.97 max_slip=0.226 grounded=True]]></output>"
    )
    rows = scar1.parse(text)
    assert (
        rows[0]["label"] == "scar1"
        and rows[0]["grounded"] == "True"
        and rows[0]["mean_decel"] == 6.18
    )


def test_the_perturbation_precheck_wants_an_applied_perturbation_and_a_profile_hash() -> None:
    spec = importlib.util.spec_from_file_location(
        "stage31_perturbation_precheck",
        Path(__file__).resolve().parents[2] / "scripts" / "stage31_perturbation_precheck.py",
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    digest = "a" * 64
    drawn = {"profile_sha256": digest, "entities": {"car": {"group": "actor"}}}
    assert module.check({"seed": 11}) is not None
    assert module.check({"perturbation": {**drawn, "entities": {}}}) is not None
    assert module.check({"perturbation": {"entities": drawn["entities"]}}) is not None
    # the block's hash must be the receipt's own
    assert module.check({"perturbation": drawn}) is not None
    assert module.check({"perturbation": drawn, "perturbation_profile_sha256": digest}) is None
