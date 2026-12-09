"""DEC-79: the cap-1 expected apex follows the solver's own 5 ms step; the tolerance stays 10 mm."""

from __future__ import annotations

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3.physical import GRAVITY, discrete_rebound_apex, impulse_restitution

STEP = 0.005
ARTIFACTS = repo_root() / "artifacts"
RELEASE_SEEDS = tuple(f"stage31-cap1-release-seed{seed}-r1" for seed in (11, 22, 33))
OLDER = tuple(f"stage31-cap1-seed{seed}-int21" for seed in (11, 22, 33))


def test_the_weight_term_is_removed_from_the_step_impulse() -> None:
    # Seed 11 of D's cap-1 release runs: J = 4.981324 N s, m = 0.72 kg, v = 4.414502 m/s,
    # u = 2.454953 m/s.  J - m g dt = m (u + v) to the printed digits.
    kwargs = {"impulse_ns": 4.981324, "mass_kg": 0.72, "normal_speed_before": -4.414502}
    assert impulse_restitution(**kwargs, step_s=STEP) == pytest.approx(
        2.454953 / 4.414502, abs=1e-4
    )
    assert impulse_restitution(**kwargs) == pytest.approx(0.5672, abs=1e-4)


def test_the_phase_of_the_impact_in_the_step_is_part_of_the_expected_apex() -> None:
    u = 0.5561 * 4.4
    inside = discrete_rebound_apex(gap_m=-0.002, launch_speed_m_s=u, step_s=STEP)
    above = discrete_rebound_apex(gap_m=0.019, launch_speed_m_s=u, step_s=STEP)
    assert above - inside == pytest.approx(0.021)
    assert inside == pytest.approx(-0.002 + u * u / (2 * GRAVITY) + u * STEP / 2, abs=1e-3)


def _verify(name: str, mutate=None):
    from scenelab.verify_v3.closure import LEGACY_VERIFY, load_task
    from scenelab.verify_v3.mutations import Case, run_case

    source = ARTIFACTS / name
    if not (source / "job.json").is_file():
        pytest.skip(f"retained artifact {name} is not in this checkout")
    return run_case(
        Case("apex", 1, "apex", mutate or (lambda bundle: None)),
        source,
        load_task("s31-c1"),
        LEGACY_VERIFY,
    )


@pytest.mark.parametrize("name", [*RELEASE_SEEDS, *OLDER])
def test_expected_apex_matches_the_retained_bundles_within_a_millimetre(name: str) -> None:
    verification = _verify(name)
    assert verification.predicates["apex_matches_restitution"] is True
    assert abs(verification.metrics["apex_residual_m"]) < 0.0005


def test_an_apex_that_the_impulse_does_not_explain_still_fails() -> None:
    import csv

    def raise_the_rebound(bundle) -> None:
        # Lift every ball sample after the bounce by 25 mm: a rebound the impulse cannot explain.
        path = bundle.path("telemetry/actors.csv")
        rows = list(csv.DictReader(path.open()))
        for row in rows:
            if row["actor_id"] == "pvc_ball_v1" and float(row["t"]) > 0.5:
                row["pose_y"] = str(float(row["pose_y"]) + 0.025)
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    verification = _verify(RELEASE_SEEDS[0], raise_the_rebound)
    assert verification.predicates.get("apex_matches_restitution") is False
