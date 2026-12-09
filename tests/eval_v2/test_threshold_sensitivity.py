"""06 §6.3's thresholds varied (``eval_v2.threshold_sensitivity``; ``verify_episode(thresholds=...)``,
``UnityV2Executor.reverify_replays``): the override defaults to None and changes nothing; with it, only the named
gates move; the re-verification must reproduce the stored reports before any variant is reported."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from scenelab.contracts.v2.episode import DVC_SEEDS
from scenelab.contracts.v2.gates import GateReport
from scenelab.eval_v2.threshold_sensitivity import (
    PENETRATION_GATES,
    SelfCheckFailed,
    run_variants,
    variants,
)
from scenelab.runs_v2.record import RunRecordV2
from tests.eval_v2.test_analyze import G, R
from tests.eval_v2.test_sensitivities import analysis
from tests.runs_v2.test_record import edit, ma_record, replayed


def test_the_variants_are_the_preregistered_ones() -> None:
    table = variants()
    assert list(table) == [
        "all x0.5",
        "all x1.5",
        "penetration 0.005 m",
        "penetration 0.02 m",
        "shadow presence 0.5",
        "shadow presence 0.7",
    ]
    assert table["all x0.5"]["H.dyn_robot_penetration"] == pytest.approx(0.005)
    assert table["all x1.5"]["H.dyn_stuck"] == pytest.approx(4.5)
    assert set(table["penetration 0.02 m"]) == set(PENETRATION_GATES)
    assert "H.dyn_foot_penetration" not in table["penetration 0.005 m"]


# --- the verifier and the executor ------------------------------------------------------------------------------
def _replay(tmp_path: Path) -> tuple[Any, Any, dict[int, GateReport]]:
    """The recorded yard episode replayed on the DVC seeds through the executor (no Unity), as the derived tests do."""
    from scenelab.runs_v2.unity_exec import UnityV2Executor
    from tests.runs_v2.test_unity_exec import (
        CAT,
        CAT_PATH,
        GOAL,
        SPEC,
        no_lock,
        recorded_replay_suite,
    )

    execute = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_replay_suite=recorded_replay_suite,
        lock=no_lock([]),
    )
    cid = uuid.uuid4()
    episodes = execute.replay(SPEC, cid, DVC_SEEDS)
    return execute, cid, {s: e.report for s, e in episodes.items()}


def test_reverifying_without_an_override_reproduces_the_replay_reports_exactly(
    tmp_path: Path,
) -> None:
    from tests.runs_v2.test_unity_exec import SPEC

    execute, cid, stored = _replay(tmp_path)
    again = execute.reverify_replays(SPEC, cid, stored)
    assert {s: r.model_dump(mode="json") for s, r in again.items()} == {
        s: r.model_dump(mode="json") for s, r in stored.items()
    }
    empty = execute.reverify_replays(SPEC, cid, stored, thresholds={})
    assert empty == again


def test_an_override_moves_only_the_gates_it_names(tmp_path: Path) -> None:
    from tests.runs_v2.test_unity_exec import SPEC

    execute, cid, stored = _replay(tmp_path)
    tight = execute.reverify_replays(SPEC, cid, stored, thresholds={"H.dyn_stuck": 0.0})
    for seed, report in stored.items():
        before = {g.gate: g.model_dump(mode="json") for g in report.results}
        after = {g.gate: g.model_dump(mode="json") for g in tight[seed].results}
        changed = {gate for gate in before if before[gate] != after[gate]}
        assert changed == {"H.dyn_stuck"}
        assert after["H.dyn_stuck"]["threshold"] == 0.0


def test_dm1as_override_reads_the_probes_minimum_against_the_given_presence() -> None:
    from scenelab.verify_v2.shadows import CasterSample, ShadowVerdict
    from scenelab.verify_v2.verifier import verify_episode
    from tests.verify_v2.test_dm_verifier import OK_BUILD, family
    from tests.verify_v2.trace_support import kinematic_telemetry, kinematic_trace

    spec, goal, cat = family("street_yard")
    sample = CasterSample("f.png", "chase", 1.0, "jackal_0", "measured", 900, 1000, 0.55)
    shadows = ShadowVerdict(casters=[sample], required=["jackal_0"])
    common: dict[str, Any] = {
        "profile": goal.test_profile,
        "spec": spec,
        "goal": goal,
        "catalogue": cat,
        "trace": kinematic_trace(spec, cat),
        "telemetry": {sorted(spec.robots)[0]: kinematic_telemetry(spec, cat)},
        "build": OK_BUILD,
        "candidate_id": uuid.UUID(int=1),
        "episode_seed": 0,
        "worker_seconds": 1.0,
        "shadows": shadows,
    }

    def dm1a(**kw: Any) -> Any:
        return next(
            r for r in verify_episode(**common, **kw).results if r.gate == "H.dyn_shadow_presence"
        )

    assert dm1a() == dm1a(thresholds=None) == dm1a(thresholds={"H.dyn_stuck": 3.0})
    assert dm1a().passed is False and dm1a().subject_ids == [
        "jackal_0"
    ]  # 0.55 against the default 0.6
    low, high = (
        dm1a(thresholds={"H.dyn_shadow_presence": 0.5}),
        dm1a(thresholds={"H.dyn_shadow_presence": 0.7}),
    )
    assert (low.passed, low.subject_ids, low.hard) == (
        True,
        [],
        False,
    )  # soft: it cannot change DVC
    assert (high.passed, high.subject_ids) == (False, ["jackal_0"])


# --- the variants over runs, and the analysis -----------------------------------------------------------------------
def _run(cell: str, block: str, ok: bool) -> RunRecordV2:
    track = "G" if block in G else "R"
    seeds = (*DVC_SEEDS, 44, 55, 66) if track == "G" else DVC_SEEDS
    rec = replayed(ma_record(track), seeds, stuck=() if ok else (22,))
    return edit(rec, run_id=str(uuid.uuid4()), cell=cell, task_id=block)


def campaign() -> list[RunRecordV2]:
    """MA passes every block, every other cell fails it, with replays that say so."""
    runs = [_run("MA", b, True) for b in G + R]
    runs += [_run(c, b, False) for c in ("MA-static", "S*-struct", "S*") for b in G]
    runs += [_run(c, b, False) for c in ("S*-struct", "S*", "MA-verdict") for b in R]
    return runs


def fake_reverify(
    record: RunRecordV2, overrides: Mapping[str, float] | None
) -> dict[int, GateReport]:
    """The stored reports; at the 0.005 m penetration end MA's seed-22 replay fails ``H.static_penetration``
    (the synthetic reports carry it, not DM2a)."""
    stored = {s: record.replays[str(s)] for s in DVC_SEEDS}
    if (
        overrides is not None
        and overrides.get("H.dyn_robot_penetration") == 0.005
        and record.cell == "MA"
    ):
        report = stored[22]
        results = [
            r.model_copy(update={"passed": False}) if r.gate == "H.static_penetration" else r
            for r in report.results
        ]
        stored[22] = report.model_copy(update={"results": results})
    return stored


def test_run_variants_self_checks_then_recomputes_dvc_per_variant() -> None:
    runs = campaign()
    out = run_variants(runs, fake_reverify)
    ma = next(e for e in out["runs"] if e["cell"] == "MA")
    assert ma["dvc"]["penetration 0.005 m"] is False and ma["dvc"]["all x1.5"] is True
    assert "reproduced exactly" in out["self_check"] and out["notes"]

    def drifted(
        record: RunRecordV2, overrides: Mapping[str, float] | None
    ) -> dict[int, GateReport]:
        got = fake_reverify(record, overrides)
        got[11] = got[11].model_copy(update={"worker_seconds": got[11].worker_seconds + 1})
        return got

    with pytest.raises(SelfCheckFailed, match="does not reproduce"):
        run_variants(runs, drifted)


def test_the_analysis_reports_c1_and_c2_per_variant_and_needs_every_run() -> None:
    runs = campaign()
    data = run_variants(runs, fake_reverify)
    out = analysis(runs, threshold_sensitivity=data)["sensitivities"]["thresholds"]
    pen, base = out["variants"]["penetration 0.005 m"], out["variants"]["all x1.5"]
    assert base["dvc_flipped"] == 0 and base["c1"]["delta"] == 1.0
    assert (
        pen["dvc_flipped"] == len(G) + len(R) and pen["c1"]["delta"] == 0.0
    )  # MA loses every block
    assert pen["c2"]["n"] == len(G) + len(R) and "descriptive" in out["p_value_reading"]
    assert "not_run" in analysis(runs)["sensitivities"]["thresholds"]
    short = data | {"runs": data["runs"][1:]}
    with pytest.raises(ValueError, match="misses runs"):
        analysis(runs, threshold_sensitivity=short)


# --- the derived arms' stored replays (the manager, 25 Oct) ---------------------------------------------------------
@pytest.mark.slow  # four re-verifications of three recorded episodes
def test_the_self_check_reverifies_a_derived_arms_replays_and_catches_a_tampered_verdict(
    tmp_path: Path,
) -> None:
    """MA-1shot's replays, stored in their own job directory (``replays_MA-1shot``), are re-verified from their episodes
    like a run's; a derived record whose stored verdict was changed fails the self-check, and nothing is reported."""
    from scenelab.eval_v2.threshold_sensitivity import self_check_derived
    from scenelab.runs_v2.derived import DerivedRecordV2
    from scenelab.runs_v2.unity_exec import UnityV2Executor
    from tests.runs_v2.test_derived import one_shot
    from tests.runs_v2.test_unity_exec import (
        CAT,
        CAT_PATH,
        GOAL,
        SPEC,
        no_lock,
        recorded_replay_suite,
    )

    execute = UnityV2Executor(
        GOAL,
        CAT,
        CAT_PATH,
        tmp_path / "candidates",
        run_replay_suite=recorded_replay_suite,
        lock=no_lock([]),
    )
    cid = uuid.uuid4()
    episodes = execute.replay(SPEC, cid, DVC_SEEDS, job_name="replays_MA-1shot")
    stored = {str(s): e.report for s, e in episodes.items()}
    derived = one_shot(campaign()[0]).model_copy(update={"candidate_id": cid, "replays": stored})

    def reverify(d: DerivedRecordV2) -> dict[int, GateReport]:
        mine = {int(s): r for s, r in d.replays.items()}
        return execute.reverify_replays(SPEC, cid, mine, job_name=f"replays_{d.arm}")

    empty = derived.model_copy(update={"replays": {}, "candidate_id": None})
    assert self_check_derived([derived, empty], reverify) == {
        "reports": 3,
        "records": 1,
        "records_without_replays": 1,
    }
    results = [
        r.model_copy(update={"passed": not r.passed}) if r.hard and r.passed is not None else r
        for r in stored["22"].results
    ]
    flipped = stored["22"].model_copy(update={"results": results})
    tampered = derived.model_copy(update={"replays": {**stored, "22": flipped}})
    with pytest.raises(SelfCheckFailed, match=r"derived MA-1shot .* seed 22"):
        self_check_derived([tampered], reverify)
    runs = campaign()[:2]
    with pytest.raises(SelfCheckFailed, match="derived MA-1shot"):
        run_variants(runs, fake_reverify, [tampered], reverify)
    out = run_variants(runs, fake_reverify, [derived], reverify)
    assert out["derived_self_check"]["reports"] == 3 and "derived arms' 3" in out["self_check"]
    with pytest.raises(ValueError, match="reverify_derived"):
        run_variants(runs, fake_reverify, [derived])
    assert run_variants(runs, fake_reverify)["derived_self_check"] is None
