"""S3-B18: EpisodeProtocol v2 sampling and the replay plumbing (DVC, DVC-heldout, Track R repair,
MA-1shot, the execution-matched sensitivity), on fake reports (no Unity, no model)."""

from __future__ import annotations

import math
import uuid
from collections.abc import Mapping

import pytest

from scenelab.contracts.v2.episode import (
    DVC_SEEDS,
    HELDOUT_SEEDS,
    EpisodeProtocolV2,
    make_episode_inputs_v2,
    seed_set,
)
from scenelab.contracts.v2.gates import GateReport
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.runs_v2.replay import (
    dvc,
    dvc_heldout,
    ma_1shot,
    replay_seeds,
    track_r_repair,
)
from tests.contracts_v2.conftest import load
from tests.runs_v2.support import fake_report
from tests.runs_v2.test_scheduler import scheduler

APT = SceneSpec.model_validate(load("scenes/apartment_canonical.json"))
YARD = SceneSpec.model_validate(load("scenes/street_yard_canonical.json"))


def _carving(spec: SceneSpec) -> SceneSpec:
    doc = spec.model_dump(mode="json")
    doc["objects"]["cart_01"]["nav"]["role"] = "obstacle_carving"
    return SceneSpec.model_validate(doc)


def _reports(spec: SceneSpec, seeds: tuple[int, ...]) -> dict[int, GateReport]:
    return {s: fake_report(spec, uuid.uuid4()) for s in seeds}


# --- episode protocol v2 --------------------------------------------------------------------------
def test_seed_sets() -> None:
    assert seed_set(0) == "in_loop"
    assert {seed_set(s) for s in DVC_SEEDS} == {"dvc"}
    assert {seed_set(s) for s in HELDOUT_SEEDS} == {"heldout"}
    with pytest.raises(ValueError):
        seed_set(7)
    assert replay_seeds("G") == (11, 22, 33, 44, 55, 66) and replay_seeds("R") == (11, 22, 33)


def test_in_loop_episodes_are_unperturbed() -> None:
    e = make_episode_inputs_v2(APT, 0)
    r = e.robots["jackal_0"]
    assert (r.lateral_m, r.yaw_deg, e.light_gain) == (0.0, 0.0, 1.0)
    assert set(e.mover_time_offsets_s) == {"cart_01", "door_01"} and set(
        e.mover_time_offsets_s.values()
    ) == {0.0}
    assert r.effective_spawn == APT.robots["jackal_0"].spawn


@pytest.mark.parametrize(
    ("seeds", "lat", "yaw", "gain", "dt"),
    [(DVC_SEEDS, 0.05, 3.0, 0.05, 0.25), (HELDOUT_SEEDS, 0.2, 10.0, 0.10, 1.0)],
)
def test_jitter_magnitudes(
    seeds: tuple[int, ...], lat: float, yaw: float, gain: float, dt: float
) -> None:
    for seed in seeds:
        e = make_episode_inputs_v2(APT, seed)
        r = e.robots["jackal_0"]
        assert abs(r.lateral_m) <= lat and abs(r.yaw_deg) <= yaw and abs(e.light_gain - 1) <= gain
        assert all(abs(v) <= dt for v in e.mover_time_offsets_s.values())
        # The offset is sideways: perpendicular to the spawn heading, and exactly |lateral| long.
        s, p = APT.robots["jackal_0"].spawn, r.effective_spawn.position
        dx, dz = p.x - s.position.x, p.z - s.position.z
        assert math.hypot(dx, dz) == pytest.approx(abs(r.lateral_m))
        h = (math.sin(math.radians(s.yaw_deg)), math.cos(math.radians(s.yaw_deg)))
        assert dx * h[0] + dz * h[1] == pytest.approx(0.0, abs=1e-12)


def test_sampling_is_deterministic_and_never_changes_the_candidate() -> None:
    before = APT.sha256()
    a, b = make_episode_inputs_v2(APT, 22), make_episode_inputs_v2(APT, 22)
    assert a.canonical_json() == b.canonical_json()
    assert a.spec_sha256 == before == APT.sha256()
    assert make_episode_inputs_v2(APT, 11).canonical_json() != a.canonical_json()


def test_seed_66_swaps_the_controller_and_the_heldout_camera_needs_promotion() -> None:
    assert make_episode_inputs_v2(YARD, 66).controller == "swapped"
    assert make_episode_inputs_v2(YARD, 44).controller == "reference"
    assert not make_episode_inputs_v2(YARD, 66).heldout_camera
    assert make_episode_inputs_v2(YARD, 66, dm1a_promoted=True).heldout_camera
    # seeds 44 and 55 are jitter only (05 §13), and no DVC seed has the camera
    assert not make_episode_inputs_v2(YARD, 44, dm1a_promoted=True).heldout_camera
    assert not make_episode_inputs_v2(YARD, 55, dm1a_promoted=True).heldout_camera
    assert not make_episode_inputs_v2(YARD, 22, dm1a_promoted=True).heldout_camera


def test_only_the_locked_protocol_is_accepted() -> None:
    with pytest.raises(ValueError, match="locked"):
        make_episode_inputs_v2(APT, 11, protocol=EpisodeProtocolV2(fixed_delta_s=0.01))


# --- DVC --------------------------------------------------------------------------------------------
def test_dvc_needs_every_hard_gate_on_every_seed() -> None:
    assert dvc(_reports(_carving(APT), DVC_SEEDS)).valid
    failing = _reports(_carving(APT), DVC_SEEDS)
    failing[22] = fake_report(APT, uuid.uuid4())  # one replay gets stuck behind the cart
    out = dvc(failing)
    assert not out.valid and out.per_seed == {11: True, 22: False, 33: True}
    missing = {11: failing[11], 33: failing[33]}
    assert dvc(missing).reason.startswith("replays missing")
    assert dvc({}, built=False).reason == "nothing built"


def test_dvc_heldout_components() -> None:
    reports: Mapping[int, GateReport] = {
        **_reports(_carving(APT), (44, 55)),
        66: fake_report(APT, uuid.uuid4()),
    }
    out = dvc_heldout(reports)
    assert out.jitter_only.valid and not out.controller_swap.valid and not out.overall.valid


def test_track_r_repair() -> None:
    good = _reports(_carving(APT), DVC_SEEDS)
    binary = track_r_repair(good, detecting_gate="H.dyn_stuck", band=None, protected_intact=True)
    assert binary.repaired
    assert not track_r_repair(
        good, detecting_gate="H.dyn_stuck", band=None, protected_intact=False
    ).repaired
    # A continuous detecting metric must be back inside the clean control's band on every seed.
    banded = track_r_repair(
        good, detecting_gate="H.dyn_stuck", band=(0.0, 0.5), protected_intact=True
    )
    assert banded.repaired and banded.metric_in_band
    outside = track_r_repair(
        good, detecting_gate="H.dyn_stuck", band=(0.1, 0.5), protected_intact=True
    )
    assert outside.dvc and not outside.repaired


# --- replay-only arms -----------------------------------------------------------------------------
def test_ma_1shot_is_the_round_0_leader() -> None:
    result = scheduler("MA").run()
    leader = ma_1shot(result)
    assert leader is not None and leader.kind == "root"
    # Every root fails the dynamic gate here, so the leader is the highest-Q_det root (no ranking).
    assert result.first_rank == []
